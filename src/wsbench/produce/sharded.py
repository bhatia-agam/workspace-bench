"""Subjects that do not fit one GPU, and subjects whose blocks carry several residual streams.

One row of `SUBJECTS` per model type (`config.json` `model_type`) says how such a model is
loaded and how a block output becomes the ONE vector per (layer, position) the benchmark
stores and every lens reads:

- `model_class`: the stock transformers class; the model is spread over every visible GPU
  with whole blocks per GPU (`device_map="auto"`), weights as shipped unless `dequantize`;
- `streams`: how a block output `[batch, tokens, streams, hidden]` is stored: `mean` (the
  mean over the streams, one `hidden`-wide vector) or `flat` (all streams, stream after
  stream, one `streams * hidden`-wide vector); empty = the model has a plain
  `[batch, tokens, hidden]` residual. The setting follows what the subject's lenses were
  trained on. `head_vector` turns a stored cell into what the model's final norm takes (the
  logit lens): a `mean` cell is used as it is ONLY where the model's own collapse is the
  unweighted mean (GLM-5.3-Flash: `Glm5NextTextHyperHead`); a `flat` cell goes through the
  model's own collapse module (`hc_head`), whatever that computes;
- `keep_bf16`: module names added to the checkpoint's own list of modules that are not
  quantized (a checkpoint whose list misses a name transformers gives the module);
- `dequantize`: load the FP8 weights dequantized to bf16 instead of as shipped; `fp8_config`
  holds further arguments of transformers' `FineGrainedFP8Config` for that load (the
  checkpoint's scale format, its block size);
- `load_kwargs`: further `from_pretrained` arguments (an experts implementation, an attention
  implementation);
- `memory_factor`: bytes in memory per byte on disk, for the per-GPU spread (0 = 1 as shipped,
  2 dequantized; a checkpoint with 4-bit experts dequantized needs more).

`load` keeps the loaded model for the life of the process (one load per process for capture
and the token lenses); `load(fresh=True)` gives a caller that mounts an adapter its own copy.

GLM-5.3-Flash (zai-org/GLM-5.3-Flash: 320B mixture of experts, FP8 as shipped, 45 blocks,
hidden 4096, four hyper-connection streams): loaded as `scripts/adapt_introspection_mp_modal.py`
loads it; layer L is the output of block L averaged over the streams, which is what the model's
own output head does before the final norm (so the logit lens at the last block is the model's
logits) and the vector its O-lens was trained on (agu18dec/mOre-lenses `glm-5.3-flash`,
`residual_read = mhc_mean`). A model type without a row is untouched."""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any


@dataclass(frozen=True)
class Sharded:
    model_class: str
    streams: str = ""  # "" (one residual stream) | "mean" | "flat"
    keep_bf16: tuple[str, ...] = ()
    dequantize: bool = False
    fp8_config: tuple[tuple[str, Any], ...] = ()
    load_kwargs: tuple[tuple[str, Any], ...] = ()
    memory_factor: float = 0.0


SUBJECTS: dict[str, Sharded] = {
    # the checkpoint keeps the linear-attention forget-gate projections in bf16 and lists them
    # as `self_attn.f_a_proj`; transformers nests them under `forget_gate`, which that list
    # does not match, so they would be converted to FP8 with scales that do not exist
    "glm5_next": Sharded(
        "Glm5NextForConditionalGeneration",
        streams="mean",
        keep_bf16=("forget_gate.f_a_proj", "forget_gate.f_b_proj"),
    ),
}
STREAMS = ("", "mean", "flat")


def _config_file(model_id: str, revision: str | None) -> Path | None:
    local = Path(model_id) / "config.json"
    if local.exists():
        return local
    try:
        from huggingface_hub import hf_hub_download

        return Path(hf_hub_download(model_id, "config.json", revision=revision))
    except Exception:
        return None


def setting(model_id: str, revision: str | None = None) -> Sharded | None:
    """The `SUBJECTS` row of ``model_id`` (a hub id or a folder), or None."""
    path = _config_file(model_id, revision)
    if path is None:
        return None
    try:
        return SUBJECTS.get(json.loads(path.read_text()).get("model_type"))
    except (OSError, ValueError):
        return None


def wants(model_id: str, revision: str | None = None) -> bool:
    """Whether ``model_id`` is a model this module loads."""
    return setting(model_id, revision) is not None


_LOADED: dict[tuple[str, str | None], Any] = {}


def load(model_id: str, revision: str | None = None, *, fresh: bool = False) -> Any:
    """The model on every visible GPU with bf16 activations, loaded once per process
    (``fresh``: a load of the caller's own, not kept). Refuses a load that leaves a parameter
    unfilled (it would run on random values)."""
    key = (str(model_id), revision)
    if not fresh and key in _LOADED:
        return _LOADED[key]
    model = _load(model_id, revision)
    if not fresh:
        _LOADED[key] = model
    return model


def _load(model_id: str, revision: str | None = None) -> Any:
    import torch
    import transformers
    from transformers import AutoConfig

    row = setting(model_id, revision)
    if row is None:
        raise ValueError(f"{model_id}: no row in wsbench.produce.sharded.SUBJECTS")
    kw: dict[str, Any] = {}
    cfg = AutoConfig.from_pretrained(model_id, revision=revision)
    if row.dequantize:
        from transformers import FineGrainedFP8Config

        kw["quantization_config"] = FineGrainedFP8Config(dequantize=True, **dict(row.fp8_config))
    elif row.keep_bf16:
        qc = cfg.quantization_config
        qc["modules_to_not_convert"] = [*qc["modules_to_not_convert"], *row.keep_bf16]
    index = _config_file(model_id, revision)
    assert index is not None
    total = int(
        json.loads(index.with_name("model.safetensors.index.json").read_text())["metadata"][
            "total_size"
        ]
    )
    # one byte per weight on disk; two in memory when dequantized, unless the row says more
    total = int(total * (row.memory_factor or (2.0 if row.dequantize else 1.0)))
    n = max(1, torch.cuda.device_count())
    per = int(total / n * 1.15) + (8 << 30)  # an even spread, head and embeddings included
    cap = torch.cuda.get_device_properties(0).total_memory - (24 << 30)
    model, info = getattr(transformers, row.model_class).from_pretrained(
        model_id,
        config=cfg,
        revision=revision,
        dtype=torch.bfloat16,
        device_map="auto",
        max_memory={i: min(per, cap) for i in range(n)},
        output_loading_info=True,
        **kw,
        **dict(row.load_kwargs),
    )
    bad = {
        k: sorted(info.get(k) or []) for k in ("missing_keys", "mismatched_keys", "unexpected_keys")
    }
    if any(bad.values()):
        raise SystemExit(
            f"{model_id}: the load left parameters unfilled: { {k: v[:8] for k, v in bad.items()} }"
        )
    model.eval()
    for p in model.parameters():
        p.requires_grad_(False)
    token_sequential_with_kernels(model)
    return model


def token_sequential_with_kernels(model: Any) -> int:
    """With the `flash-linear-attention` package installed, transformers runs a cache-less
    forward of the linear-attention blocks on that package's chunk kernel, which lets later
    tokens move earlier positions inside a chunk (`wsbench.adapt.introspection_ops.set_kda_mode`).
    The forward is then put in the token-sequential mode, which is causal by construction and
    is the model's own cached decode step. Without the package transformers' own torch chunk
    path runs, which is causal as shipped, and nothing is changed. Returns the blocks switched
    (0 for a model without such blocks)."""
    import importlib.util

    if importlib.util.find_spec("fla") is None:
        return 0
    from wsbench.adapt.introspection_ops import set_kda_mode

    return set_kda_mode(model, "fused_recurrent")


def input_device(model: Any) -> str:
    """Where token ids and input embeddings go: the device of the embedding table."""
    return str(model.get_input_embeddings().weight.device)


def one_vector(h: Any, streams: str) -> Any:
    """A block output ``[..., streams, hidden]`` as one vector per position under the subject's
    `streams` setting: ``[..., hidden]`` (`mean`) or ``[..., streams * hidden]`` (`flat`, stream
    after stream). With the empty setting ``h`` is a plain residual and is returned unchanged."""
    if streams not in STREAMS:
        raise ValueError(f"streams is one of {STREAMS}, got {streams!r}")
    if streams == "mean":
        return h.mean(dim=-2)
    if streams == "flat":
        return h.flatten(-2)
    return h


def collapse_module(model: Any) -> Any:
    """The module that turns the residual streams into the final norm's input (`hc_head`)."""
    for m in model.modules():
        head = getattr(m, "hc_head", None)
        if head is not None:
            return head
    raise AttributeError("no hc_head on this model")


def head_vector(model: Any, h: Any, streams: str) -> Any:
    """A stored cell ``[hidden]`` or ``[streams * hidden]`` as the input of the model's final
    norm. `flat`: the model's own collapse of the streams. Otherwise ``h`` itself (for `mean`
    that is right only for a model whose collapse is the unweighted mean; see the module text)."""
    if streams != "flat":
        return h
    head = collapse_module(model)
    width = int(model.get_output_embeddings().weight.shape[-1])
    where = next((p.device for p in head.parameters()), h.device)
    x = h.to(where).reshape(1, 1, -1, width)  # [batch, tokens, streams, hidden]
    return head(x)[0, 0]
