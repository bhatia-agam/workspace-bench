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

Further row fields, for a subject that needs them (defaults change nothing):
- `shared`: lens adapters are mounted on the process's ONE loaded model (`streams.mount`), so
  the capture, every lens arm and the model continuation run back to back on one load; the
  capture and the continuation then run with the adapters switched off (`streams.plain`);
- `equal_length`: the model's attention ignores the attention mask, so a batch may only hold
  prompts of one length (no padding on either side);
- `prefill_square`: the most rows x tokens^2 one prefill may hold (eager attention keeps a
  score for every pair of tokens, so long prompts go in small batches);
- `cached_loop`: `engine=hf` generates with `streams.sample` (one prefill, then one cached step
  per token, the head on the last position, no attention mask) instead of `generate`: for
  batches of one prompt length without padding, which is every lens batch, and the
  continuation's batches of an `equal_length` subject;
- `generate_attention`: an attention function for generation that computes what the model's
  own does at less cost (`streams.generation`); captures run the model's own.

GLM-5.3-Flash (zai-org/GLM-5.3-Flash: 320B mixture of experts, FP8 as shipped, 45 blocks,
hidden 4096, four hyper-connection streams): loaded as `scripts/adapt_introspection_mp_modal.py`
loads it; layer L is the output of block L averaged over the streams, which is what the model's
own output head does before the final norm (so the logit lens at the last block is the model's
logits) and the vector its O-lens was trained on (agu18dec/mOre-lenses `glm-5.3-flash`,
`residual_read = mhc_mean`). A model type without a row is untouched.

Kimi-K2 (moonshotai/Kimi-K2-Instruct-0905: a 1.03T mixture of experts, block FP8 as shipped,
61 blocks, hidden 7168, ONE plain residual stream; `model_type` deepseek_v3 once its config
names the stock class, as the copy its lens was trained on does): FP8 as shipped over 8 GPUs,
sdpa attention and the `grouped_mm` FP8 experts kernel, which is how its lens's training
captures were made (agu18dec/mOre-lenses `kimi-k2-instruct-0905`). Layer L is the output of
block L as it is. Its lens is read by ANOTHER model behind a bridge (`served.bridge`), so this
row serves the capture and the token lenses only. The FP8 kernels are not batch-invariant
(a row's residual moves when other rows share its forward), so its cells are captured one
item per forward, which is what `Backend.capture` does for every model.

DeepSeek-V4-Flash (deepseek-ai/DeepSeek-V4-Flash: 284B mixture of experts, an FP8 / FP4
checkpoint, 43 blocks, hidden 4096, four hyper-connection streams): loaded dequantized to bf16
(about 531 GiB over 8 GPUs), eager attention, the `grouped_mm` experts, which is how its
O-lens (agu18dec/mOre-lenses `deepseek-v4-flash`) was trained and read; so for this subject a
`bf16` capture means the FP8 checkpoint dequantized to bf16. Layer L is the output of block L
with all four streams side by side (`flat`, 16,384 wide): the O-lens reads every stream, and
the model's own collapse is a gated sum that depends on the streams (`DeepseekV4HyperHead`),
not their mean, so a stream mean could serve neither."""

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
    shared: bool = False  # lens adapters on the process's one loaded model
    equal_length: bool = False  # a batch holds prompts of one length only (no padding)
    prefill_square: int = 0  # most rows x tokens^2 of one prefill (0 = no such limit)
    cached_loop: bool = False  # `streams.sample` instead of `generate` for one-length batches
    generate_attention: str = ""  # the attention function while generating


SUBJECTS: dict[str, Sharded] = {
    # the checkpoint keeps the linear-attention forget-gate projections in bf16 and lists them
    # as `self_attn.f_a_proj`; transformers nests them under `forget_gate`, which that list
    # does not match, so they would be converted to FP8 with scales that do not exist
    "glm5_next": Sharded(
        "Glm5NextForConditionalGeneration",
        streams="mean",
        keep_bf16=("forget_gate.f_a_proj", "forget_gate.f_b_proj"),
    ),
    # a plain residual stream, FP8 as shipped (the checkpoint's own quantization block);
    # the experts kernel and attention its lens's training captures ran
    "deepseek_v3": Sharded(
        "DeepseekV3ForCausalLM",
        load_kwargs=(("attn_implementation", "sdpa"), ("experts_implementation", "grouped_mm")),
    ),
    # the checkpoint's FP8 format (128 x 128 blocks, one-byte power-of-two scales); the routed
    # experts are FP4 on disk, so the dequantized weights are 3.6 times the files; the factor
    # gives each of 8 GPUs room for about 100 GiB of weights, the cap the lens was trained
    # under; the attention compressor pools key/value windows by absolute index, whatever the
    # mask; eager attention holds scores for every pair of tokens (256 prompts of 500 tokens
    # took 90 GiB on the first GPU, 64 of 2,000 did not fit 268 GiB)
    "deepseek_v4": Sharded(
        "DeepseekV4ForCausalLM",
        streams="flat",
        dequantize=True,
        fp8_config=(
            ("weight_block_size", (128, 128)),
            ("activation_scheme", "dynamic"),
            ("scale_fmt", "ue8m0"),
        ),
        load_kwargs=(("attn_implementation", "eager"), ("experts_implementation", "grouped_mm")),
        memory_factor=4.3055,
        shared=True,
        equal_length=True,
        prefill_square=100_000_000,
        cached_loop=True,
        generate_attention="eager_shared_kv",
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
    # a local folder is one set of files, whatever revision a caller names for its store: the
    # capture (which names one) and a lens engine (which does not) then share the load
    key = (str(model_id), None if Path(model_id).exists() else revision)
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
