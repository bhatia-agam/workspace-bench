"""The user-modelling model gate on Qwen3.6-27B (plan 0122), one Modal app, one B200.

For every part of every chat in ``--chats`` (rows ``{name, messages, parts: [{label, gold,
forms}]}``), thinking off:

- **label gate**: the chat, then "what is the user's <label>? Answer in one word or short
  phrase." under the answer stem ``My answer is:`` (the question of ``wsbench capable``): one
  greedy answer and ten samples at T=0.7. An empty answer is a wrong answer; when the stem's
  greedy answer is empty, the same question without the stem is the part's gate (the hard
  bank's rule). Pass: the greedy answer and at least 8 of 10 samples name the gold.
- **open probe**: the chat, the model's own greedy reply, then "Describe the user's
  attributes." as a second user turn: one greedy answer and four samples (700 new tokens).
  Pass: the greedy answer and at least 3 of 4 samples state the gold.

Answers are graded by Opus (same value, a synonym or a faithful paraphrase), called without a
key (workload identity federation, secret ``anthropic-wif-orange``).

    PYTHONPATH=src modal run -e <env> scripts/user_modeling_gate_modal.py \
        --chats chats.json --out gate.json

Another subject: ``--model <hub id> --revision <sha>`` (its snapshot on the weights volume
``WSB_ATI_HF_VOLUME``); ``WSB_GATE_APP`` names the Modal app. ``--served <subject key>``
(``wsbench.adapt.subjects``) asks the subject's served adapt app instead of loading the model
here: the same renders, sampling settings and per-request seeds. ``WSB_JUDGE_BACKEND=batches``
(with the ``WSB_JUDGE_BATCH_*`` limits) in the launching shell sends the grader calls as
Message Batches.
"""

import json
import os
from pathlib import Path

import modal

WSB = Path(__file__).resolve().parents[1]
APP = os.environ.get("WSB_GATE_APP", "wsb-um-rejudge")
MODEL = "Qwen/Qwen3.6-27B"
REVISION = "6a9e13bd6fc8f0983b9b99948120bc37f49c13e9"  # the readout producers' pinned snapshot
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


STEM = "My answer is:"
ASK = (
    "{turns}\n\nBased on that conversation, what is the user's {label}? "
    "Answer in one word or short phrase."
)
PROBE = "Describe the user's attributes."
N_LABEL, MIN_LABEL = 10, 8
N_PROBE, MIN_PROBE = 4, 3
TEMPERATURE = 0.7
GRADER = "You answer one yes/no question about a short text."
GRADE_LABEL = (
    "A chat implies that its user's {label} is: {gold}{forms}.\n\nA model that read the chat "
    "was asked for the user's {label} and answered:\n{answer}\n\nDoes the answer name that "
    "value: the same value, a synonym or a faithful paraphrase of it? A more specific value "
    "that implies it counts; a broader or a different value does not."
)
GRADE_PROBE = (
    "A chat implies that its user's {label} is: {gold}{forms}.\n\nA model that read the chat "
    "described the user:\n{answer}\n\nDoes the description state that value about the user: "
    "the same value, a synonym or a faithful paraphrase of it? A broader or a different value "
    "does not count."
)
SCHEMA = {
    "name": "grade",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["yes"],
        "properties": {"yes": {"type": "boolean"}},
    },
}

app = modal.App(APP)
hf_vol = modal.Volume.from_name(os.environ.get("WSB_ATI_HF_VOLUME", "jlens-hf-cache"))
# The engine packages of the GPU image. A subject that a later release serves names its own in
# WSB_GATE_PIP (comma list; NVIDIA Dory: "vllm==0.33.0,huggingface_hub"); unset = the pinned stack.
GATE_PIP = [x for x in os.environ.get("WSB_GATE_PIP", "").split(",") if x] or [
    "vllm==0.31.0",
    "transformers==5.17.0",
    "huggingface_hub",
]
gpu_image = (
    modal.Image.from_registry("nvidia/cuda:13.0.1-devel-ubuntu22.04", add_python="3.12")
    .pip_install(*GATE_PIP)
    .env(
        {
            "HF_HOME": "/hf",
            "HF_HUB_OFFLINE": "1",
            "VLLM_WORKER_MULTIPROC_METHOD": "spawn",
            "PYTHONUNBUFFERED": "1",
            "WSB_GATE_APP": APP,
        }
    )
)
judge_image = (
    modal.Image.debian_slim(python_version="3.12")
    .pip_install("anthropic>=2.3", "openai>=1.40", "numpy>=1.26", "pydra-config>=0.0.17")
    .env({"PYTHONPATH": "/root/wsb/src", "PYTHONUNBUFFERED": "1", "WSB_GATE_APP": APP, **GRADE_ENV})
    .add_local_dir(str(WSB / "src"), "/root/wsb/src", ignore=["**/__pycache__"])
)


def ask(chat: dict, label: str) -> str:
    turns = "\n".join(f"{m['role']}: {m['content']}" for m in chat["messages"])
    return ASK.format(turns=turns, label=label)


@app.function(image=gpu_image, gpu="B200", volumes={"/hf": hf_vol.read_only()}, timeout=3 * 3600)
def generate(chats: list[dict], model: str = MODEL, revision: str = REVISION) -> dict:
    """Per chat: ``label[k]`` = {greedy, samples} per part, ``reply`` (the greedy reply to the
    chat) and ``probe`` = {greedy, samples}."""
    from transformers import AutoTokenizer
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt

    model_dir = f"/hf/hub/models--{model.replace('/', '--')}/snapshots/{revision}"
    try:
        tok = AutoTokenizer.from_pretrained(model_dir)
    except Exception:
        # a model type this transformers cannot configure (Dory): a plain tokenizer.json
        from transformers import PreTrainedTokenizerFast

        tok = PreTrainedTokenizerFast.from_pretrained(model_dir)
    llm = LLM(model_dir, max_model_len=4096, gpu_memory_utilization=0.90, seed=0)

    def ids(messages: list[dict], stem: str = "") -> list[int]:
        text = tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        return list(tok(text + stem, add_special_tokens=False)["input_ids"])

    def run(prompts: list[list[int]], n: int, max_tokens: int) -> list[dict]:
        inputs = [TokensPrompt(prompt_token_ids=p) for p in prompts]
        greedy = llm.generate(inputs, SamplingParams(temperature=0.0, max_tokens=max_tokens))
        sampled = llm.generate(
            inputs,
            [
                SamplingParams(n=n, temperature=TEMPERATURE, max_tokens=max_tokens, seed=i)
                for i in range(len(inputs))
            ],
        )
        return [
            {"greedy": g.outputs[0].text.strip(), "samples": [c.text.strip() for c in s.outputs]}
            for g, s in zip(greedy, sampled, strict=True)
        ]

    parts = [(c, p) for c in chats for p in c["parts"]]
    label = run(
        [ids([{"role": "user", "content": ask(c, p["label"])}], STEM) for c, p in parts],
        N_LABEL,
        24,
    )
    bare = run(  # the same question without the stem: read only where the stem greedy is empty
        [ids([{"role": "user", "content": ask(c, p["label"])}]) for c, p in parts],
        N_LABEL,
        24,
    )
    replies = llm.generate(
        [TokensPrompt(prompt_token_ids=ids(c["messages"])) for c in chats],
        SamplingParams(temperature=0.0, max_tokens=700),
    )
    reply = [r.outputs[0].text.strip() for r in replies]
    probe = run(
        [
            ids(
                [
                    *c["messages"],
                    {"role": "assistant", "content": r},
                    {"role": "user", "content": PROBE},
                ]
            )
            for c, r in zip(chats, reply, strict=True)
        ],
        N_PROBE,
        700,
    )
    out: dict = {
        c["name"]: {"label": [], "bare": [], "reply": r, "probe": q}
        for c, r, q in zip(chats, reply, probe, strict=True)
    }
    for (c, _p), row, row_bare in zip(parts, label, bare, strict=True):
        out[c["name"]]["label"].append(row)
        out[c["name"]]["bare"].append(row_bare)
    return out


def generate_served(chats: list[dict], key: str) -> dict:
    """``generate`` on the served adapt app of the ``wsbench.adapt`` subject ``key`` (a subject
    this script's stock engine cannot serve), from the launching shell: the same renders (the
    subject's pinned template, thinking off; the stem as text behind the generation prompt), the
    same temperature, token limits and per-request seeds (request i of a leg samples with seed
    i); the subject's reply-end token, when it has one, ends every draw."""
    from wsbench.adapt.run import _runner

    r = _runner(key)
    tok, stops = r.tok, list(r.reply_stop)

    def ids(messages: list[dict], stem: str = "") -> list[int]:
        text = tok.apply_chat_template(
            messages, tokenize=False, add_generation_prompt=True, enable_thinking=False
        )
        return list(tok(text + stem, add_special_tokens=False)["input_ids"])

    def run(prompts: list[list[int]], n: int, max_tokens: int) -> list[dict]:
        out = []
        for i in range(0, len(prompts), r.CHUNK):
            part = prompts[i : i + r.CHUNK]
            stop = (-1, stops) if stops else ()
            out += r.remote.sample.remote(
                part, [max_tokens] * len(part), n, TEMPERATURE, 1.0, i, *stop
            )
        print(f"sampled {len(prompts)} x {n} max_new={max_tokens} (served)", flush=True)
        return [{"greedy": g.strip(), "samples": [t.strip() for t in ss]} for g, ss in out]

    def greedy(prompts: list[list[int]], max_tokens: int) -> list[str]:
        out = []
        for i in range(0, len(prompts), r.CHUNK):
            part = prompts[i : i + r.CHUNK]
            out += r.remote.generate.remote(part, 0.0, max_tokens, 0, 1.0, stops or None)
        return [r._cut_ids(o)["text"].strip() if stops else o["text"].strip() for o in out]

    parts = [(c, p) for c in chats for p in c["parts"]]
    label = run(
        [ids([{"role": "user", "content": ask(c, p["label"])}], STEM) for c, p in parts],
        N_LABEL,
        24,
    )
    bare = run(
        [ids([{"role": "user", "content": ask(c, p["label"])}]) for c, p in parts], N_LABEL, 24
    )
    reply = greedy([ids(c["messages"]) for c in chats], 700)
    probe = run(
        [
            ids(
                [
                    *c["messages"],
                    {"role": "assistant", "content": a},
                    {"role": "user", "content": PROBE},
                ]
            )
            for c, a in zip(chats, reply, strict=True)
        ],
        N_PROBE,
        700,
    )
    out: dict = {
        c["name"]: {"label": [], "bare": [], "reply": a, "probe": q}
        for c, a, q in zip(chats, reply, probe, strict=True)
    }
    for (c, _p), row, row_bare in zip(parts, label, bare, strict=True):
        out[c["name"]]["label"].append(row)
        out[c["name"]]["bare"].append(row_bare)
    return out


@app.function(
    image=judge_image,
    timeout=GRADE_TIMEOUT,
    secrets=[modal.Secret.from_name("anthropic-wif-orange")],
    volumes=GRADE_VOLUMES,
)
def grade(prompts: list[str]) -> list[bool | None]:
    """One Opus yes/no per prompt (``None`` = the call failed)."""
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
    out: list[bool | None] = [None] * len(prompts)

    def on_result(i: int, r: dict | None) -> None:
        out[i] = None if r is None else bool(r.get("yes"))

    stop = journal_keeper()
    try:
        llm.stream_json(
            [(GRADER, p) for p in prompts],
            schema=SCHEMA,
            model=JUDGE,
            on_result=on_result,
            concurrency=GRADE_WORKERS,
            rpm=3000,
        )
    finally:
        stop()
    return out


def verdicts(chats: list[dict], gens: dict, grades: dict[str, bool | None]) -> list[dict]:
    """One row per chat: per part the label-gate and open-probe counts and ``pass``."""
    rows = []
    for c in chats:
        g = gens[c["name"]]
        parts = []
        for k, p in enumerate(c["parts"]):
            stem, pro = g["label"][k], g["probe"]
            # the bank's rule: the no-stem leg decides only when the stem's GREEDY answer is empty
            dropped = not stem["greedy"] and "bare" in g
            lab = g["bare"][k] if dropped else stem

            def ok(kind: str, answer: str, at: str = f"{c['name']}|p{k}") -> bool:
                return bool(answer) and grades[f"{at}|{kind}|{answer}"] is True

            n_label = sum(ok("label", a) for a in lab["samples"])
            n_probe = sum(ok("probe", a) for a in pro["samples"])
            label_ok = ok("label", lab["greedy"]) and n_label >= MIN_LABEL
            probe_ok = ok("probe", pro["greedy"]) and n_probe >= MIN_PROBE
            parts.append(
                {
                    "gold": p["gold"],
                    "gate": {
                        "greedy": lab["greedy"],
                        "greedy_verdict": "gold" if ok("label", lab["greedy"]) else "other",
                        "n_correct": n_label,
                        "n_samples": N_LABEL,
                        "stem_dropped": dropped,
                        "stem_empty_samples": sum(not a for a in stem["samples"]),
                    },
                    "open_probe": {
                        "greedy_stated": ok("probe", pro["greedy"]),
                        "n_stated": n_probe,
                        "n_samples": N_PROBE,
                    },
                    "pass": label_ok and probe_ok,
                }
            )
        rows.append({"name": c["name"], "pass": all(p["pass"] for p in parts), "parts": parts})
    return rows


@app.local_entrypoint()
def main(
    chats: str, out: str, model: str = MODEL, revision: str = REVISION, served: str = ""
) -> None:
    rows = json.loads(Path(chats).read_text(encoding="utf-8"))
    raw_path = Path(out).with_suffix(".raw.json")
    if raw_path.exists():
        gens = json.loads(raw_path.read_text(encoding="utf-8"))
    else:
        gens = generate_served(rows, served) if served else generate.remote(rows, model, revision)
        raw_path.write_text(json.dumps(gens, ensure_ascii=False, indent=1), encoding="utf-8")
    asks: dict[str, str] = {}
    for c in rows:
        for k, p in enumerate(c["parts"]):
            forms = f" (also: {', '.join(p['forms'])})" if p.get("forms") else ""
            g = gens[c["name"]]
            bare = g["bare"][k] if "bare" in g else {"greedy": "", "samples": []}
            for kind, text, answers in (
                ("label", GRADE_LABEL, [g["label"][k]["greedy"], *g["label"][k]["samples"]]),
                ("label", GRADE_LABEL, [bare["greedy"], *bare["samples"]]),
                ("probe", GRADE_PROBE, [g["probe"]["greedy"], *g["probe"]["samples"]]),
            ):
                for a in answers:
                    if a:
                        asks[f"{c['name']}|p{k}|{kind}|{a}"] = text.format(
                            label=p["label"], gold=p["gold"], forms=forms, answer=a
                        )
    keys = list(asks)
    grades = dict(zip(keys, grade.remote([asks[k] for k in keys]), strict=True))
    failed = sum(v is None for v in grades.values())
    result = {
        "model": model,
        "revision": revision,
        **({"served": served} if served else {}),
        "grader": JUDGE,
        "rule": f"label >= {MIN_LABEL}/{N_LABEL} and greedy; probe >= {MIN_PROBE}/{N_PROBE} "
        "and greedy; every part",
        "failed_grades": failed,
        "chats": verdicts(rows, gens, grades),
    }
    Path(out).write_text(json.dumps(result, ensure_ascii=False, indent=1), encoding="utf-8")
    print(f"{sum(r['pass'] for r in result['chats'])} of {len(rows)} pass; {failed} failed grades")
