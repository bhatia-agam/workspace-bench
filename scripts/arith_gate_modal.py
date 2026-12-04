"""The arithmetic_intermediates model gate: Qwen3.6-27B's replies to the bare prompts, thinking
off, one greedy reply and ten sampled replies each (T=0.7, top_p=1.0, 16 new tokens), from the
readout producers' pinned snapshot on one Modal B200 with read-only weights.

Requests are written and replies graded by ``scripts/build_arith_gated.py`` (the gate rule lives
there); this script only generates.

    modal run -e agam scripts/arith_gate_modal.py --requests gate/requests.jsonl \
        --out gate/replies.jsonl

Another subject model: ``--model <hf id> --revision <sha>`` (its snapshot must be in the weights
volume ``WSB_ATI_HF_VOLUME``); ``WSB_GATE_APP`` names the Modal app.
"""

import json
import os
import time
from pathlib import Path

import modal

MODEL = "Qwen/Qwen3.6-27B"
REVISION = "6a9e13bd6fc8f0983b9b99948120bc37f49c13e9"  # the readout producers' pinned snapshot
HF_VOLUME = os.environ.get("WSB_ATI_HF_VOLUME", "jlens-hf-cache")
N_SAMPLED = 10
TEMPERATURE = 0.7
TOP_P = 1.0
MAX_TOKENS = 16

# The engine packages of the GPU image. A subject that a later release serves names its own in
# WSB_GATE_PIP (comma list; NVIDIA Dory: "vllm==0.33.0,huggingface_hub"); unset = the pinned stack.
GATE_PIP = [x for x in os.environ.get("WSB_GATE_PIP", "").split(",") if x] or [
    "vllm==0.31.0",
    "transformers==5.17.0",
    "huggingface_hub",
]
image = (  # ati_qwen_pinned_modal.py's recipe
    modal.Image.from_registry("nvidia/cuda:13.0.1-devel-ubuntu22.04", add_python="3.12")
    .pip_install(*GATE_PIP)
    .env(
        {
            "HF_HOME": "/hf",
            "HF_HUB_OFFLINE": "1",
            "VLLM_WORKER_MULTIPROC_METHOD": "spawn",
            "PYTHONUNBUFFERED": "1",
        }
    )
)
app = modal.App(os.environ.get("WSB_GATE_APP", "wsb-arith-gate"), image=image)
hf_vol = modal.Volume.from_name(HF_VOLUME)


@app.function(gpu="B200", volumes={"/hf": hf_vol.read_only()}, timeout=3600)
def reply(reqs: list[dict], revision: str, model: str = MODEL) -> dict:
    """``reqs`` rows: {key, prompt, seed}. One returned row per request: the greedy reply, the
    sampled replies and the prompt's rendered length in tokens."""
    t0 = time.time()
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

    def ids(prompt: str) -> list[int]:
        out = tok.apply_chat_template(
            [{"role": "user", "content": prompt}],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        return list(out["input_ids"] if hasattr(out, "keys") else out)

    prompts = [ids(r["prompt"]) for r in reqs]
    llm = LLM(
        model_dir,
        max_model_len=max(len(p) for p in prompts) + MAX_TOKENS + 16,
        gpu_memory_utilization=0.90,
        seed=0,
        enforce_eager=True,  # short replies: no compile / CUDA-graph capture
    )
    t_load = time.time() - t0
    inputs = [TokensPrompt(prompt_token_ids=p) for p in prompts]
    greedy = llm.generate(inputs, SamplingParams(n=1, temperature=0.0, max_tokens=MAX_TOKENS))
    sampled = llm.generate(
        inputs,
        [
            SamplingParams(
                n=N_SAMPLED,
                temperature=TEMPERATURE,
                top_p=TOP_P,
                max_tokens=MAX_TOKENS,
                seed=r["seed"],
            )
            for r in reqs
        ],
    )
    rows = [
        {
            "key": r["key"],
            "greedy": g.outputs[0].text,
            "sampled": [c.text for c in s.outputs],
            "n_prompt_tokens": len(p),
        }
        for r, p, g, s in zip(reqs, prompts, greedy, sampled, strict=True)
    ]
    return {
        "rows": rows,
        "render_tail": tok.decode(prompts[0][-8:]),
        "load_s": round(t_load, 1),
        "total_s": round(time.time() - t0, 1),
    }


@app.local_entrypoint()
def main(requests: str, out: str, revision: str = REVISION, model: str = MODEL) -> None:
    reqs = [json.loads(x) for x in Path(requests).read_text().splitlines() if x.strip()]
    res = reply.remote(reqs, revision, model)
    Path(out).write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in res["rows"]), encoding="utf-8"
    )
    meta = {
        "requests": len(reqs),
        "model": model,
        "revision": revision,
        "gpu": "B200",
        "sampling": {"n": N_SAMPLED, "temperature": TEMPERATURE, "top_p": TOP_P},
        "max_tokens": MAX_TOKENS,
        "render_tail": res["render_tail"],
        "load_s": res["load_s"],
        "total_s": res["total_s"],
    }
    Path(out).with_suffix(".meta.json").write_text(json.dumps(meta, indent=1), encoding="utf-8")
    print(json.dumps(meta), flush=True)
