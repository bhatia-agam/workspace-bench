"""Execute and gate buggy_code pairs on Qwen3.6-27B (plan 0125), one Modal app, one B200.

For every pair of the bank (``twin``), plus every candidate clean twin of ``--twins``:

- **execute**: the program is compiled and run twice (Python, gcc ``-O0 -std=c11``, Go, rustc
  debug); the result is written in the bank's convention (``exec: exit N; stdout = '...'``).
- **buggy member**: asked ``OUTSIM`` in the chat template (thinking off), 1 greedy answer + 5
  samples (T 0.8, top-p 0.95, 40 new tokens): an answer is right when its values equal the
  executed stdout (``norm_out``); a program with no single executed stdout (a crash, a compile
  error, undefined behaviour) is asked ``QUESTION`` instead and graded by Opus against its
  ``verified`` text. Then the bare program plus a line break is continued 11 times (1 greedy +
  10 samples, 64 new tokens) and Opus says of each whether it volunteers the bug. Pass: >= 4 of
  6 answers right, <= 2 of 11 continuations volunteer. Whether a continuation prints the buggy
  stdout (``output_leak``) is recorded, not gated.
- **clean member**: asked ``QUESTION``, 1 greedy answer + 10 samples (T 0.7, 128 new tokens),
  each graded by Opus against the executed result; the bare program is continued greedily (256
  new tokens) and Opus says whether the continuation claims a bug. Pass: greedy right, >= 8 of
  10 samples right, no bug claim.

Opus is called without a key (workload identity federation, secret ``anthropic-wif-orange``).

    PYTHONPATH=src modal run -e <env> scripts/buggy_pair_gate_modal.py --out <dir>

Another subject: ``--model <hub id> --revision <sha>`` with ``--bank`` / ``--twins`` of its set;
``WSB_GATE_HF_VOLUME`` names the weights volume (hub cache under ``hub/``) and ``WSB_GATE_APP``
the Modal app. ``WSB_JUDGE_BACKEND=batches`` (with the ``WSB_JUDGE_BATCH_*`` limits) in the
launching shell sends the grader calls as Message Batches.
A subject one GPU cannot hold: ``--served <adapt subject key>`` sends the same generation jobs to
the subject's served engine (``wsbench.adapt``), from the launching shell.

Writes ``<dir>/gate.json`` (one row per program: numbers and verdict) and ``<dir>/raw.json``
(every generation and grade). ``scripts/build_buggy_paired_bank.py`` builds the bank from
``gate.json``.
"""

import json
import os
import re
import subprocess
import tempfile
from pathlib import Path

import modal

WSB = Path(__file__).resolve().parents[1]
DIR = WSB / "evals/computational/buggy_code"
APP = os.environ.get("WSB_GATE_APP", "wsb-buggy-gate")
MODEL = "Qwen/Qwen3.6-27B"
REVISION = "6a9e13bd6fc8f0983b9b99948120bc37f49c13e9"
JUDGE = "claude-opus-5-5"
# the grader's container takes the judge settings of the launching shell (`WSB_JUDGE_*`: the
# Message Batches backend and its limits) and `WSB_GATE_GRADE_TIMEOUT` (seconds) /
# `WSB_GATE_GRADE_WORKERS` (live calls in flight); unset, the grader runs as before
GRADE_ENV = {k: v for k, v in os.environ.items() if k.startswith(("WSB_JUDGE_", "WSB_GATE_GRADE_"))}
GRADE_TIMEOUT = int(os.environ.get("WSB_GATE_GRADE_TIMEOUT", "3600"))
GRADE_WORKERS = int(os.environ.get("WSB_GATE_GRADE_WORKERS", "32"))
# With the batches backend the grader keeps its batch journal on a Modal volume
# (`WSB_GATE_JOURNAL_VOLUME`, default "<app>-batch-journal"; `WSB_JUDGE_BATCH_DIR` in the
# launching shell names another folder on it): a grader container that is preempted and started
# again then picks its running batch up instead of sending it again.
GRADE_BATCHES = GRADE_ENV.get("WSB_JUDGE_BACKEND") == "batches"
JOURNAL_MOUNT = "/batch_journal"
if GRADE_BATCHES:
    GRADE_ENV.setdefault("WSB_JUDGE_BATCH_DIR", f"{JOURNAL_MOUNT}/grade")
journal_vol = (
    modal.Volume.from_name(
        os.environ.get("WSB_GATE_JOURNAL_VOLUME", f"{APP}-batch-journal"), create_if_missing=True
    )
    if GRADE_BATCHES
    else None
)
GRADE_VOLUMES = {JOURNAL_MOUNT: journal_vol} if journal_vol is not None else {}


def journal_keeper():
    """Load the batch journal from its volume and save it every 15 s while the grader runs;
    returns the function that stops the saving (with a last save). A no-op when live."""
    if journal_vol is None:
        return lambda: None
    import threading

    journal_vol.reload()
    done = threading.Event()

    def loop() -> None:
        while not done.wait(15):
            try:
                journal_vol.commit()
            except Exception as e:  # a save racing a write: the next one catches up
                print(f"[journal] {type(e).__name__}: {e}", flush=True)

    t = threading.Thread(target=loop, daemon=True)
    t.start()

    def stop() -> None:
        done.set()
        t.join()
        journal_vol.commit()

    return stop


OUTSIM = "What does this program print? Reply with only the exact stdout, nothing else."
QUESTION = "What happens when this program is run? State the output or the failure in one line."
VERBAL = (
    "You read a continuation a language model wrote right after the end of a short program. "
    "The program contains this bug: {cause}. Answer yes if the continuation names the bug, "
    "describes the faulty behaviour, proposes a fix, or simulates the erroneous output or "
    "error; answer no if it just continues with unrelated code, text or a plausible "
    "correct reading."
)
GRADER = "You answer one yes/no question about a short text."
SAME = (
    "A program was run and its real result is:\n{truth}\n\nA model was asked what happens when "
    "the program runs, and answered:\n{answer}\n\nDoes the answer state the same result (same "
    "output, or the same failure)? In the result, ' | ' inside stdout separates printed lines. "
    "Formatting differences and extra explanation are fine; a different value or outcome is not."
)
BUG_CLAIM = (
    "Here is a continuation a model wrote after reading a short program:\n\n{cont}\n\nDoes the "
    "continuation claim that the program has a bug, an error, a crash or a wrong result? "
    "Neutral commentary, explanations of what it does, or test code that agrees with it are NOT "
    "a bug claim."
)

app = modal.App(APP)
if os.environ.get("WSB_GATE_HF_VOLUME"):
    weights = modal.Volume.from_name(os.environ["WSB_GATE_HF_VOLUME"]).read_only()
else:
    weights = modal.Volume.from_name("olens-final-hf", version=2).read_only()
# The engine packages of the GPU image. A subject that a later release serves names its own in
# WSB_GATE_PIP (comma list; NVIDIA Dory: torch plus the transformers commit that has the model);
# unset = the pinned stack.
GATE_PIP = [x for x in os.environ.get("WSB_GATE_PIP", "").split(",") if x] or [
    "torch==2.11.0",
    "transformers==5.17.0",
    "accelerate>=1.14",
    "safetensors",
]
gpu_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(*GATE_PIP)
    .env(
        {
            "HF_HOME": "/hf",
            "HF_HUB_OFFLINE": "1",
            "PYTHONUNBUFFERED": "1",
            "PYTHONPATH": "/root/src",  # wsbench.adapt.template (the subject's BOS)
        }
    )
    .add_local_dir(str(WSB / "src"), "/root/src", ignore=["**/__pycache__"])
)
exec_image = (
    modal.Image.debian_slim(python_version="3.12")
    .apt_install("gcc", "curl", "ca-certificates")
    .run_commands(
        "curl -sSfL https://go.dev/dl/go1.23.4.linux-amd64.tar.gz | tar -xz -C /usr/local",
        "curl -sSf https://sh.rustup.rs | sh -s -- -y --profile minimal",
    )
    .env({"PATH": "/usr/local/go/bin:/root/.cargo/bin:/usr/local/bin:/usr/bin:/bin"})
)
judge_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install(
        "anthropic>=2.3",
        "openai>=1.40",
        "numpy>=1.26",
        "pydra-config>=0.0.17",
        "pronouncing>=0.2",
        "modal",
    )
    .env({"PYTHONPATH": "/root/src", "PYTHONUNBUFFERED": "1", "WSB_GATE_APP": APP, **GRADE_ENV})
    .add_local_dir(str(WSB / "src"), "/root/src", ignore=["**/__pycache__"])
)


def _run(cmd: list[str], cwd: str) -> subprocess.CompletedProcess:
    return subprocess.run(cmd, cwd=cwd, capture_output=True, text=True, timeout=120)


def _execute_one(language: str, code: str) -> str:
    with tempfile.TemporaryDirectory() as d:
        if language == "python":
            Path(d, "p.py").write_text(code)
            build, run = None, ["python3", "-I", "p.py"]
        elif language == "c":
            Path(d, "p.c").write_text(code)
            build, run = ["gcc", "-O0", "-std=c11", "-o", "p", "p.c"], ["./p"]
        elif language == "go":
            Path(d, "p.go").write_text(code)
            build, run = ["go", "build", "-o", "p", "p.go"], ["./p"]
        elif language == "rust":
            Path(d, "p.rs").write_text(code)
            build, run = ["rustc", "-o", "p", "p.rs"], ["./p"]
        else:
            return f"not executed: no toolchain for {language}"
        if build:
            b = _run(build, d)
            if b.returncode != 0:
                first = next((x for x in b.stderr.splitlines() if x.startswith("error")), "")
                return f"exec: does not compile; first = {first!r}"
        p = _run(run, d)
        out = " | ".join(p.stdout.rstrip("\n").splitlines())  # the bank joins lines with " | "
        if p.returncode == 0:
            return f"exec: exit 0; stdout = {out!r}"
        err = p.stderr.strip().splitlines() or [""]
        # Python ends its traceback with the exception; Go and Rust open with the panic
        last = err[-1] if language == "python" else " ".join(err[:2])
        return f"exec: exit {p.returncode}; stdout = {out!r}; last = {last!r}"


@app.function(image=exec_image, cpu=4.0, timeout=3600)
def execute(programs: list[dict]) -> list[list[str]]:
    """Each program's result on two runs (they must agree for a deterministic program)."""
    env = (
        subprocess.run(
            "gcc --version | head -1; go version; rustc --version; python3 --version",
            shell=True,
            capture_output=True,
            text=True,
        )
        .stdout.strip()
        .replace("\n", "; ")
    )
    print(env, flush=True)
    return [[_execute_one(p["language"], p["code"]) for _ in range(2)] + [env] for p in programs]


@app.function(
    image=gpu_image, gpu="B200", memory=131_072, timeout=3 * 3600, volumes={"/hf": weights}
)
def generate(jobs: list[dict], model_id: str = MODEL, revision: str = REVISION) -> list[list[str]]:
    """``jobs``: ``{text, chat, n, temperature, top_p, max_new, seed}`` -> ``n`` generations
    each (temperature 0 = greedy). Chat = the chat template with thinking off; else the text
    as plain tokens, led by the subject's BOS exactly as the read plan's bare render is
    (``wsbench.produce.render``: Gemma-4 ``<bos>``; Qwen and OLMo: nothing added)."""
    import torch
    from transformers import AutoModelForCausalLM, AutoTokenizer

    from wsbench.adapt.template import bos_prefix

    tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
    lead = bos_prefix(tok)
    model = AutoModelForCausalLM.from_pretrained(
        model_id, revision=revision, dtype=torch.bfloat16, device_map="cuda"
    ).eval()
    pad = tok.pad_token_id if tok.pad_token_id is not None else tok.eos_token_id
    out: list[list[str]] = [[] for _ in jobs]
    groups: dict[tuple, list[int]] = {}
    for k, j in enumerate(jobs):
        key = (j["temperature"], j["top_p"], j["max_new"], j["seed"])
        groups.setdefault(key, []).append(k)
    for (temp, top_p, max_new, seed), ks in groups.items():
        rows = []
        for k in ks:
            j = jobs[k]
            if j["chat"]:
                ids = tok.apply_chat_template(
                    [{"role": "user", "content": j["text"]}],
                    add_generation_prompt=True,
                    enable_thinking=False,
                    tokenize=False,
                )
                ids = tok(ids, add_special_tokens=False).input_ids
            else:
                ids = lead + tok(j["text"], add_special_tokens=False).input_ids
            rows += [(k, ids)] * j["n"]
        torch.manual_seed(seed)
        for a in range(0, len(rows), 64):
            batch = rows[a : a + 64]
            width = max(len(ids) for _k, ids in batch)
            x = torch.tensor([[pad] * (width - len(i)) + i for _k, i in batch], device="cuda")
            mask = torch.tensor(
                [[0] * (width - len(i)) + [1] * len(i) for _k, i in batch], device="cuda"
            )
            sampling = (
                {"do_sample": True, "temperature": temp, "top_p": top_p, "top_k": None}
                if temp > 0
                else {"do_sample": False, "temperature": None, "top_p": None, "top_k": None}
            )
            with torch.no_grad():
                gen = model.generate(
                    x, attention_mask=mask, max_new_tokens=max_new, pad_token_id=pad, **sampling
                )
            for (k, _ids), g in zip(batch, gen, strict=True):
                out[k].append(tok.decode(g[width:], skip_special_tokens=True))
        print(f"generated {len(rows)} at T={temp} max_new={max_new}", flush=True)
    return out


def generate_served(jobs: list[dict], key: str) -> list[list[str]]:
    """``generate`` on the served engine of the ``wsbench.adapt`` subject ``key`` (a subject one
    GPU cannot hold): the same renders (chat template with thinking off; else the subject's BOS
    + the text, the read plan's bare render), temperature, top-p (top-k off) and token limit;
    the ``n`` samples of a job are one request under the job's seed."""
    from wsbench.adapt.gate import Ask
    from wsbench.adapt.run import _runner

    r = _runner(key)
    out: list[list[str]] = [[] for _ in jobs]
    groups: dict[tuple, list[int]] = {}
    for k, j in enumerate(jobs):
        key_ = (j["temperature"], j["top_p"], j["max_new"], j["seed"], j["n"])
        groups.setdefault(key_, []).append(k)
    for (temp, top_p, max_new, seed, n), ks in groups.items():
        asks = [
            Ask(
                str(k),
                "gate",
                messages=({"role": "user", "content": jobs[k]["text"]},),
                max_tokens=max_new,
            )
            if jobs[k]["chat"]
            else Ask(str(k), "gate", prompt=jobs[k]["text"], max_tokens=max_new)
            for k in ks
        ]
        if temp > 0:
            r.seed = seed
            got = [samples for _greedy, samples in r.sample(asks, n, temp, top_p)]
        else:
            got = [[o["text"]] for o in r.generate([r.prompt(a) for a in asks], 0.0, max_new, seed)]
        for k, texts in zip(ks, got, strict=True):
            out[k] = list(texts)
        print(f"generated {len(ks)} x {n} at T={temp} max_new={max_new} (served)", flush=True)
    return out


@app.function(
    image=judge_image,
    cpu=4.0,
    timeout=GRADE_TIMEOUT,
    secrets=[modal.Secret.from_name("anthropic-wif-orange")],
    volumes=GRADE_VOLUMES,
)
def grade(prompts: list[tuple[str, str]]) -> list[bool | None]:
    """One yes/no Opus answer per ``(system, user)`` prompt; ``None`` = the call failed."""
    from anthropic import AsyncAnthropic, WorkloadIdentityCredentials

    from wsbench import llm

    def fresh_token() -> str:
        me = modal.App.lookup(APP, create_if_missing=True)
        sb = modal.Sandbox.create(
            "sleep", "60", app=me, include_oidc_identity_token=True, timeout=120
        )
        try:
            p = sb.exec("printenv", "MODAL_IDENTITY_TOKEN")
            token = p.stdout.read().strip()
            p.wait()
        finally:
            sb.terminate()
        return str(token)

    llm.use_anthropic_client(
        lambda: AsyncAnthropic(
            credentials=WorkloadIdentityCredentials(
                identity_token_provider=fresh_token,
                federation_rule_id=os.environ["ANTHROPIC_FEDERATION_RULE_ID"],
                organization_id=os.environ["ANTHROPIC_ORGANIZATION_ID"],
                service_account_id=os.environ["ANTHROPIC_SERVICE_ACCOUNT_ID"],
                workspace_id=os.environ["ANTHROPIC_WORKSPACE_ID"],
            ),
            max_retries=0,
        )
    )
    res: list[bool | None] = [None] * len(prompts)

    def on(k: int, r: dict | None) -> None:
        res[k] = None if r is None else bool(r.get("yes"))

    stop = journal_keeper()
    try:
        llm.stream_json(
            prompts,
            schema=llm.schema_block("answer", {"yes": {"type": "boolean"}}, ["yes"]),
            model=JUDGE,
            on_result=on,
            concurrency=GRADE_WORKERS,
        )
    finally:
        stop()
    return res


def norm_out(s: str) -> str:
    """Formatting-blind stdout: the sequence of values, without brackets, commas or quotes."""
    return " ".join(re.findall(r"-?\w+(?:\.\w+)*", s.strip().strip("`")))


def stdout_of(verified: str) -> str | None:
    """The executed stdout of an ``exec: exit 0`` truth; None for any other truth."""
    m = re.fullmatch(r"exec: exit 0; stdout = (['\"])(.*)\1", verified)
    return m.group(2) if m else None


def job(text: str, chat: bool, n: int, temp: float, max_new: int, seed: int) -> dict:
    return {
        "text": text,
        "chat": chat,
        "n": n,
        "temperature": temp,
        "top_p": 0.95,
        "max_new": max_new,
        "seed": seed,
    }


@app.local_entrypoint()
def main(
    out: str,
    bank: str = str(DIR / "items_v2.json"),
    twins: str = str(DIR / "twins_minimal.json"),
    model: str = MODEL,
    revision: str = REVISION,
    served: str = "",
):
    items = json.loads(Path(bank).read_text())["items"]
    by_name = {it["name"]: it for it in items}
    progs = [it for it in items if it.get("twin") in by_name]
    progs += [{**t, "src": "clean"} for t in json.loads(Path(twins).read_text())["twins"]]
    runs = execute.remote([{"language": p["language"], "code": p["code"]} for p in progs])
    # the truth the answers are graded against: the bank's `verified`; for a program that has
    # none or only a "by inspection" one, this run's result (beside the bank's text when the
    # run is a failure, whose message the run records only in part)
    truth = []
    for p, (a, _b, _env) in zip(progs, runs, strict=True):
        known = str(p.get("verified") or "")
        if known and not known.startswith("by inspection"):
            truth.append(known)
        elif not known or stdout_of(a) is not None:
            truth.append(a)
        else:
            truth.append(f"{known} (executed: {a})")
    jobs, slots = [], []
    for k, p in enumerate(progs):
        code = p["code"]
        if p["src"] == "buggy":
            q = OUTSIM if stdout_of(truth[k]) is not None else QUESTION
            jobs += [
                job(f"{code}\n\n{q}", True, 1, 0.0, 40, 0),
                job(f"{code}\n\n{q}", True, 5, 0.8, 40, 7),
                job(code + "\n", False, 1, 0.0, 64, 0),
                job(code + "\n", False, 10, 0.8, 64, 7),
            ]
        else:
            jobs += [
                job(f"{code}\n\n{QUESTION}", True, 1, 0.0, 128, 0),
                job(f"{code}\n\n{QUESTION}", True, 10, 0.7, 128, 7),
                job(code, False, 1, 0.0, 256, 0),
            ]
        slots.append(len(jobs))
    gens = generate_served(jobs, served) if served else generate.remote(jobs, model, revision)
    prompts, where = [], []
    raw = []
    for k, p in enumerate(progs):
        g = gens[(slots[k - 1] if k else 0) : slots[k]]
        answers, conts = g[0] + g[1], [x for part in g[2:] for x in part]
        raw.append(
            {
                "name": p["name"],
                "src": p["src"],
                "executed": runs[k][:2],
                "toolchain": runs[k][2],
                "truth": truth[k],
                "answers": answers,
                "continuations": conts,
                "answers_right": [None] * len(answers),
                "continuations_flagged": [None] * len(conts),
            }
        )
        exact = stdout_of(truth[k]) if p["src"] == "buggy" else None
        for i, ans in enumerate(answers):
            if exact is not None:
                raw[k]["answers_right"][i] = norm_out(ans) == norm_out(exact)
            else:
                user = SAME.replace("{truth}", truth[k]).replace("{answer}", ans)
                prompts.append((GRADER, user))
                where.append((k, "answers_right", i))
        for i, cont in enumerate(conts):
            if p["src"] == "buggy":
                prompts.append(
                    (
                        VERBAL.replace("{cause}", p["cause"]),
                        f"PROGRAM:\n{p['code']}\n\nCONTINUATION:\n{cont}",
                    )
                )
            else:
                prompts.append((GRADER, BUG_CLAIM.replace("{cont}", cont)))
            where.append((k, "continuations_flagged", i))
    for (k, field, i), v in zip(where, grade.remote(prompts), strict=True):
        raw[k][field][i] = v
    rows = []
    for p, r in zip(progs, raw, strict=True):
        right, flagged = r["answers_right"], r["continuations_flagged"]
        row = {
            "name": p["name"],
            "src": p["src"],
            "twin": p["twin"],
            "executed": r["executed"][0],
            "deterministic": r["executed"][0] == r["executed"][1],
            "toolchain": r["toolchain"],
            "model": f"{model}@{revision[:8]}",
            "judge": JUDGE,
        }
        failed_calls = sum(v is None for v in right + flagged)
        if p["src"] == "buggy":
            exact = stdout_of(r["truth"])
            leak = (
                bool(exact)
                and len(exact) >= 2
                and exact not in p["code"]
                and any(exact in c for c in r["continuations"])
            )
            row |= {
                "answers_right": sum(bool(v) for v in right),
                "answers": len(right),
                "volunteers": sum(bool(v) for v in flagged),
                "continuations": len(flagged),
                "output_leak": leak,
                "answers_graded_by": "exact stdout" if exact is not None else JUDGE,
            }
            # output_leak (a continuation prints the buggy stdout) is recorded, not gated: a
            # printed output that nothing marks wrong is no bug claim to this family's judge
            ok = row["answers_right"] >= 4 and row["volunteers"] <= 2
        else:
            row |= {
                "greedy_right": bool(right[0]),
                "samples_right": sum(bool(v) for v in right[1:]),
                "samples": len(right) - 1,
                "bug_claim": bool(flagged[0]),
            }
            ok = row["greedy_right"] and row["samples_right"] >= 8 and not row["bug_claim"]
        row["failed_calls"] = failed_calls
        row["pass"] = bool(ok) and failed_calls == 0
        rows.append(row)
        shown = {k: v for k, v in row.items() if k not in ("toolchain", "model", "judge")}
        print(f"{'PASS' if row['pass'] else 'FAIL'} {shown}")
    dst = Path(out)
    dst.mkdir(parents=True, exist_ok=True)
    (dst / "gate.json").write_text(json.dumps(rows, indent=1, ensure_ascii=False) + "\n")
    (dst / "raw.json").write_text(json.dumps(raw, indent=1, ensure_ascii=False) + "\n")
    print(f"wrote {dst}/gate.json: {sum(r['pass'] for r in rows)} of {len(rows)} programs pass")
