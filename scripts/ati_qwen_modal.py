"""ATI panel answers from Qwen3.6-27B (thinking off), vLLM on Modal H200s (plan 0019).

The box builds every request as token ids (``text_inversion.qwen_prompt_ids``: the chat template
around a user span in which no added/special token can match, so a literal ``<|im_start|>`` or
``</think>`` inside the shown prompt stays plain text). Modal only generates: one request per
item with ``n=3`` draws and a per-item seed (``text_inversion.qwen_seed``). Rows are written per
shard to the ``wsb-ati-answers`` volume as each shard finishes and then appended locally to
``<out>/answers/qwen/draw{d}.jsonl``. Resumable per (family, id, prompt_sha): every launch first
pulls the rows already on the volume. Use ``--detach`` for long runs, then rerun to collect.

    PYTHONPATH=src modal run scripts/ati_qwen_modal.py [--out ...] [--families a,b] [--shards 8]

``--subject <key>`` (plan 0079, under ``WSB_BANK_ROOT=adapted/<key>``): the adapted set's own
model answers as panel reader ``subject`` instead of Qwen: its hub id at the Subject's pinned
revision, prompt ids from ITS tokenizer and chat template, the Subject's vLLM memory / eager
settings; everything else (sampling, seeds, layout, resume) unchanged. ``WSB_ATI_MAX_CONTAINERS``
caps the containers (default 8; plan 0079 runs with its shared 4-container budget).

``--served`` (with ``--subject <key>``): the subject's served adapt app answers
(``wsbench.adapt.run._runner``) instead of an engine loaded here, for a subject this script's
stock engine cannot serve: the same token ids, temperature 1.0, top-p 1.0, token limit and
layout; one call per draw with seed = the draw's number (the app seeds a call, not an item),
the subject's reply-end token ends an answer, rows go straight to ``<out>/answers/subject``
(no answers volume), each with ``"route": "served"``.

Where it runs is set in the environment of the launch, defaults unchanged: ``WSB_ATI_APP`` (the
Modal app, ``wsb-ati-qwen``), ``WSB_ATI_GPU`` (``H200``), ``WSB_ATI_HF_VOLUME`` (the weights
cache mounted at ``/hf``, ``jlens-hf-cache``), ``WSB_ATI_HF_READ_ONLY=1`` (mount that cache
read-only and load offline: a cache another job filled), ``WSB_ATI_ANSWERS_VOLUME`` (the rows,
``wsb-ati-answers``).
"""

import json
import os
from pathlib import Path

import modal

# where the job runs; the image carries the values so a container resolves the same volumes
WHERE = {
    "WSB_ATI_APP": os.environ.get("WSB_ATI_APP", "wsb-ati-qwen"),
    "WSB_ATI_GPU": os.environ.get("WSB_ATI_GPU", "H200"),
    "WSB_ATI_HF_VOLUME": os.environ.get("WSB_ATI_HF_VOLUME", "jlens-hf-cache"),
    "WSB_ATI_HF_READ_ONLY": os.environ.get("WSB_ATI_HF_READ_ONLY", ""),
    "WSB_ATI_ANSWERS_VOLUME": os.environ.get("WSB_ATI_ANSWERS_VOLUME", "wsb-ati-answers"),
}
HF_READ_ONLY = WHERE["WSB_ATI_HF_READ_ONLY"] == "1"
app = modal.App(WHERE["WSB_ATI_APP"])
hf = modal.Volume.from_name(WHERE["WSB_ATI_HF_VOLUME"], create_if_missing=not HF_READ_ONLY)
if HF_READ_ONLY:
    hf = hf.read_only()
answers_vol = modal.Volume.from_name(WHERE["WSB_ATI_ANSWERS_VOLUME"], create_if_missing=True)
VOL = "/answers"
MODEL = "Qwen/Qwen3.6-27B"
# The engine packages of the GPU image. A subject that a later release serves names its own in
# WSB_GATE_PIP (comma list; NVIDIA Dory: "vllm==0.33.0,huggingface_hub"); unset = the pinned stack.
GATE_PIP = [x for x in os.environ.get("WSB_GATE_PIP", "").split(",") if x] or [
    "vllm==0.31.0",
    "transformers==5.17.0",
    "huggingface_hub",
]
image = (  # adapt_modal.py's recipe: CUDA devel base (flashinfer JIT needs nvcc), vllm 0.31
    modal.Image.from_registry("nvidia/cuda:13.0.1-devel-ubuntu22.04", add_python="3.12")
    .pip_install(*GATE_PIP)
    .env({"HF_HOME": "/hf", "VLLM_WORKER_MULTIPROC_METHOD": "spawn", "PYTHONUNBUFFERED": "1"})
    .env({**WHERE, **({"HF_HUB_OFFLINE": "1"} if HF_READ_ONLY else {})})
)


@app.function(
    image=image,
    gpu=WHERE["WSB_ATI_GPU"],
    volumes={"/hf": hf, VOL: answers_vol},
    timeout=6 * 3600,
    max_containers=int(os.environ.get("WSB_ATI_MAX_CONTAINERS", "8")),
)
def answer_shard(
    run: str,
    shard: int,
    reqs: list[dict],
    max_model_len: int,
    max_tokens: int,
    draws: int,
    answerer: str = "qwen",
    engine: dict | None = None,
) -> int:
    """``reqs`` rows: {family, id, ids, seed}. Writes one row per (item, draw)."""
    from vllm import LLM, SamplingParams
    from vllm.inputs import TokensPrompt

    path = Path(VOL) / run / answerer / f"shard{shard}.jsonl"
    path.parent.mkdir(parents=True, exist_ok=True)
    done = set()
    if path.exists():
        for line in path.read_text().splitlines():
            try:
                r = json.loads(line)
            except json.JSONDecodeError:  # a partial last line from a killed container
                continue
            done.add((r["family"], r["id"], r.get("prompt_sha")))
    todo = [r for r in reqs if (r["family"], r["id"], r["prompt_sha"]) not in done]
    if not todo:
        return 0
    eng = {
        "model": MODEL,
        "gpu_memory_utilization": 0.90,
        "max_model_len": max_model_len,
        "seed": 0,
        **(engine or {}),
    }
    llm = LLM(**eng)
    if not HF_READ_ONLY:
        hf.commit()
    params = [
        SamplingParams(
            n=draws, temperature=1.0, top_p=1.0, top_k=0, max_tokens=max_tokens, seed=r["seed"]
        )
        for r in todo
    ]
    outs = llm.generate([TokensPrompt(prompt_token_ids=r["ids"]) for r in todo], params)
    with path.open("a", encoding="utf-8") as fh:
        for r, o in zip(todo, outs, strict=True):
            for d, c in enumerate(o.outputs):
                text = c.text.strip()
                row = {
                    "family": r["family"],
                    "id": r["id"],
                    "draw": d,
                    "answerer": answerer,
                    "answer": text,
                    "stop_reason": c.finish_reason,
                    "in_tokens": len(r["ids"]),
                    "out_tokens": len(c.token_ids),
                    "seed": r["seed"],
                    "prompt_sha": r["prompt_sha"],
                    "error": "" if text else f"empty (finish_reason={c.finish_reason})",
                }
                fh.write(json.dumps(row, ensure_ascii=False) + "\n")
    answers_vol.commit()
    return len(todo)


def served_rows(key: str, reqs: list[dict], max_tokens: int, draws: int) -> list[dict]:
    """``answer_shard``'s rows from the served adapt app of the subject ``key``: draw d of every
    item is one ``generate`` call with seed d. An item whose prompt and ``max_tokens`` do not
    fit the app's context is not asked (named on stdout; it stays pending)."""
    from wsbench.adapt.run import _runner
    from wsbench.adapt.subjects import get
    from wsbench.baselines import text_inversion as ti

    r = _runner(key)
    room = get(key).max_model_len - max_tokens
    long = [q for q in reqs if len(q["ids"]) > room]
    if long:
        ids = ", ".join(f"{q['family']}:{q['id']}" for q in long[:20])
        print(f"{len(long)} item(s) longer than {room} prompt tokens are not asked: {ids}")
    todo = [q for q in reqs if len(q["ids"]) <= room]
    rows = []
    for d in range(draws):
        outs = r.generate([q["ids"] for q in todo], 1.0, max_tokens, d, 1.0)
        for q, o in zip(todo, outs, strict=True):
            text, n = o["text"].strip(), len(o.get("ids") or [])
            why = "length" if n >= max_tokens else "stop"
            rows.append(
                {
                    "family": q["family"],
                    "id": q["id"],
                    "draw": d,
                    "answerer": ti.SUBJECT,
                    "answer": text,
                    "stop_reason": why,
                    "in_tokens": len(q["ids"]),
                    "out_tokens": n,
                    "seed": d,
                    "prompt_sha": q["prompt_sha"],
                    "route": "served",
                    "error": "" if text else f"empty (finish_reason={why})",
                }
            )
        print(f"draw {d}: {len(todo)} answers (served)", flush=True)
    return rows


@app.local_entrypoint()
def main(
    out: str = "outputs/baselines/text_inversion",
    families: str = "",
    shards: int = 8,
    draws: int = 3,
    max_tokens: int = 4096,
    subject: str = "",
    served: bool = False,
) -> None:
    from wsbench.baselines import text_inversion as ti

    out_p = Path(out)
    fams = {f for f in families.split(",") if f} or None
    run = ti.run_key(out_p)
    who, tok, engine = "qwen", None, None
    if subject:  # plan 0079: the adapted set's own model in the Qwen slot
        from wsbench.adapt.subjects import get

        s = get(subject)
        if ti.adapted_report()["model"] != s.key:
            raise SystemExit(f"--subject {subject} but WSB_BANK_ROOT is another set")
        who, tok = ti.SUBJECT, ti.subject_tokenizer()
        # adapt_modal.py's engine for the subject: its memory share and eager flag, text only
        engine = {
            "model": s.hf_id,
            "revision": s.revision,
            "gpu_memory_utilization": s.gpu_memory_utilization,
            "enforce_eager": s.enforce_eager,
            "limit_mm_per_prompt": {"image": 0, "video": 0},
            **dict(s.modal_engine),
        }
    if served:  # the subject's served adapt app answers; no engine here, no answers volume
        if not subject:
            raise SystemExit("--served needs --subject <key>")
        reqs = ti.qwen_requests(out_p, draws, fams, tok=tok, answerer=who)
        print(f"{who}: {len(reqs)} items pending (served)", flush=True)
        if reqs:
            print(ti.append_answers(out_p, who, served_rows(subject, reqs, max_tokens, draws)))
        return
    print(
        ti.append_answers(
            out_p, who, ti.download_volume_rows(WHERE["WSB_ATI_ANSWERS_VOLUME"], f"{run}/{who}")
        )
    )
    reqs = ti.qwen_requests(out_p, draws, fams, tok=tok, answerer=who)
    print(f"{who}: {len(reqs)} items pending, run key {run}", flush=True)
    if reqs:
        mml = ti.qwen_max_model_len(reqs, max_tokens)
        k = max(1, min(shards, len(reqs)))
        parts = [reqs[i::k] for i in range(k)]
        args = [(run, i, p, mml, max_tokens, draws, who, engine) for i, p in enumerate(parts)]
        results = list(answer_shard.starmap(args, return_exceptions=True))
        errs = [r for r in results if isinstance(r, BaseException)]
        n = sum(r for r in results if isinstance(r, int))
        print(f"{n} items generated (max_model_len {mml}); {len(errs)} shard(s) failed")
        for e in errs:
            print(f"  shard error: {e!r}"[:500], flush=True)
    rows = ti.download_volume_rows(WHERE["WSB_ATI_ANSWERS_VOLUME"], f"{run}/{who}")
    print(ti.append_answers(out_p, who, rows), flush=True)
