"""What a lens of a multi-stream subject needs beyond `produce.sharded` (which loads such a
subject and says how a block output becomes one cell): DeepSeek-V4, whose O-lens reads the
FLAT cell (all streams side by side, stream after stream) and receives it in the streams at a
block's input.

- `slot_write`: the slot vector written into the hidden state at the input of a decoder block,
  on the prefill (the lens's injection site; the engine's `inject` branch `block_input`);
- `mean`: the mean over the streams of a flat cell (what a Jacobian lens fitted on the stream
  mean reads);
- `mount` / `plain`: several lens adapters on one loaded model (`sharded` loads a `shared`
  subject once per process), and the model without any of them: the capture and the model
  continuation always run the base model;
- `save_head` / `load_head`: the head path alone (stream collapse, final norm, unembedding) in
  a small folder, so the token lenses over stored cells need no decoder block;
- `sample`: generation for prompts of one length without padding (every batch of this
  subject), as one prefill and cached steps;
- `generation`: the attention function a subject generates with (`sharded` row field
  `generate_attention`). DeepSeek-V4 has 64 query heads over ONE shared key/value head, and
  transformers' eager attention copies that head 64 times at every block and every step;
  `shared_kv_attention` computes the same products without the copies. Captures always run
  the stock function.
Nothing here runs for a model without a row in `sharded.SUBJECTS`.
"""

import hashlib
import json
import shutil
from collections.abc import Callable, Iterator
from contextlib import AbstractContextManager, contextmanager, nullcontext
from pathlib import Path
from types import SimpleNamespace
from typing import Any

HEAD_FILE = "head.safetensors"  # a folder holding this is a subject's head path alone
TOKENIZER_FILES = (
    "tokenizer.json",
    "tokenizer_config.json",
    "special_tokens_map.json",
    "chat_template.jinja",
)

_PEFT: dict[int, Any] = {}  # id(a loaded model) -> the PeftModel that wraps it


def mean(h: Any, width: int) -> Any:
    """The mean over the streams of a flat cell: ``[..., streams * width]`` -> ``[..., width]``."""
    return h.reshape(*h.shape[:-1], -1, width).mean(dim=-2)


@contextmanager
def slot_write(
    block: Any, slot: int, vectors: Any, *, once: bool = False
) -> Iterator[dict[str, int]]:
    """While inside, every forward of ``block`` whose input holds position ``slot`` has its
    hidden state there replaced by ``vectors`` (one row per batch row; a flat ``streams * d``
    row is written as the block's ``[streams, d]`` state). With a key/value cache only the
    prefill holds the slot position, so the decode steps pass unchanged. Yields a dict whose
    ``writes`` counts the forwards that were written; ``once``: leaving the context after any
    other number of writes than one is an error (a `generate` writes on its one prefill)."""
    seen = {"writes": 0}

    def hook(_mod: Any, args: tuple[Any, ...], kwargs: dict[str, Any]) -> Any:
        hs = args[0] if args else kwargs["hidden_states"]
        if hs.shape[1] <= slot:
            return None
        hs = hs.clone()
        hs[:, slot] = vectors.reshape(hs[:, slot].shape).to(hs.device, hs.dtype)
        seen["writes"] += 1
        if args:
            return (hs, *args[1:]), kwargs
        return args, {**kwargs, "hidden_states": hs}

    handle = block.register_forward_pre_hook(hook, with_kwargs=True)
    try:
        yield seen
    finally:
        handle.remove()
    if once and seen["writes"] != 1:
        raise RuntimeError(
            f"the slot vector was written on {seen['writes']} forwards of a generate call, "
            "not on its one prefill"
        )


# ---------------------------------------------------------------- attention while generating

SHARED_KV = "eager_shared_kv"


def shared_kv_attention(
    module: Any,
    query: Any,
    key: Any,
    value: Any,
    attention_mask: Any,
    scaling: float,
    dropout: float = 0.0,
    **kwargs: Any,
) -> tuple[Any, Any]:
    """transformers' eager attention of a model with per-head sinks (`module.sinks`) whose
    key/value tensors have ONE head shared by every query head: the same scores, softmax with
    the sink and weighted sum, with the query heads folded into the query axis of one batched
    product, so the key/value head is never repeated per query head. Any other shape is not
    this function's: it is refused."""
    import torch
    from torch.nn import functional as nnf

    b, heads, q, d = query.shape
    if key.shape[1] != 1 or value.shape[1] != 1:
        raise ValueError(f"{SHARED_KV}: needs one shared key/value head, got {tuple(key.shape)}")
    scores = torch.bmm(query.reshape(b, heads * q, d), key[:, 0].transpose(1, 2))
    scores = scores.view(b, heads, q, -1) * scaling
    if attention_mask is not None:
        scores = scores + attention_mask
    sinks = module.sinks.reshape(1, -1, 1, 1).expand(b, -1, q, -1)
    logits = torch.cat([scores, sinks], dim=-1)
    logits = logits - logits.max(dim=-1, keepdim=True).values
    probs = nnf.softmax(logits, dim=-1, dtype=logits.dtype)[..., :-1]  # the sink is dropped
    weights = nnf.dropout(probs, p=dropout, training=module.training).to(value.dtype)
    out = torch.bmm(weights.reshape(b, heads * q, -1), value[:, 0]).view(b, heads, q, d)
    return out.transpose(1, 2).contiguous(), weights


@contextmanager
def generation(model: Any) -> Iterator[str]:
    """While inside, ``model`` runs the attention function its `sharded` row names for
    generation (`generate_attention`); nothing changes for a model without one, or with
    `WSB_STOCK_ATTENTION=1` (the stock function, for comparison). Yields the name in use
    ("" for the stock function)."""
    import os

    from . import sharded

    config = getattr(model, "config", None)
    row = sharded.SUBJECTS.get(str(getattr(config, "model_type", "")))
    name = row.generate_attention if row is not None else ""
    if not name or os.environ.get("WSB_STOCK_ATTENTION") == "1":
        yield ""
        return
    # the model stays on its "eager" setting (masks and caches are built for it); only the
    # function its attention blocks call for that setting is replaced, in the model's own module
    import sys

    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    module = sys.modules[type(base).__module__]
    before = module.eager_attention_forward
    module.eager_attention_forward = ATTENTION[name]
    try:
        yield name
    finally:
        module.eager_attention_forward = before


ATTENTION = {SHARED_KV: shared_kv_attention}


def sample(
    model: Any,
    ids: Any = None,
    *,
    embeds: Any = None,
    max_new: int,
    stop: list[int],
    warp: Any = None,
) -> Any:
    """New tokens for a batch of prompts of ONE length, no padding, given as token ``ids`` or
    as input ``embeds``: one prefill, then one cached step per token, the head on the last
    position only where the model's forward takes ``logits_to_keep``. ``warp``: a logits
    processor (`hf_engine.hf_filter`: temperature, top-k, renormalise, top-p), then one
    multinomial draw per row, as `generate` samples; None = argmax. A row that has emitted a
    stop token is padded with ``stop[0]``; the loop ends when every row has; no row leaves the
    batch on the way (a model whose 16-bit forward depends on the batch size keeps one batch
    size per call). No attention mask is passed: nothing is padded. What `generate` computes
    for such a batch, without its per-step mask and bookkeeping, which on DeepSeek-V4 spread
    over 8 GPUs cost five times the model's own step and far more memory per row. A subject
    turns it on with the `sharded` row field `cached_loop`; `WSB_HF_GENERATE=1` makes the
    callers use `generate` instead, for comparison."""
    import inspect

    import torch

    first = ids if ids is not None else embeds
    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    names = inspect.signature(base.forward).parameters
    cache_arg = "past_key_values" if "past_key_values" in names else "cache"
    keep = {"logits_to_keep": 1} if "logits_to_keep" in names else {}
    stops = torch.tensor(stop, device=first.device)
    done = torch.zeros(first.shape[0], dtype=torch.bool, device=first.device)
    prompt = {"input_ids": ids} if ids is not None else {"inputs_embeds": embeds}
    out = model(**prompt, use_cache=True, **keep)
    ids = first  # only its device is used below
    rows = []
    for step in range(max_new):
        scores = out.logits[:, -1].float().to(ids.device)
        if warp is None:
            nxt = scores.argmax(dim=-1)
        else:
            probs = torch.softmax(warp(None, scores), dim=-1)
            nxt = torch.multinomial(probs, num_samples=1).squeeze(1)
        nxt = torch.where(done, stops[0], nxt)
        rows.append(nxt)
        done = done | torch.isin(nxt, stops)
        if bool(done.all()) or step == max_new - 1:
            break
        cache = next(
            v
            for v in (getattr(out, k, None) for k in ("past_key_values", "cache"))
            if v is not None
        )
        out = model(input_ids=nxt[:, None], use_cache=True, **{cache_arg: cache}, **keep)
    return torch.stack(rows, dim=1)


def own_loop() -> bool:
    """Whether callers sample with `sample` (default) or with `generate` (`WSB_HF_GENERATE=1`)."""
    import os

    return os.environ.get("WSB_HF_GENERATE") != "1"


# ---------------------------------------------------------------- adapters on one loaded model


def mount(model: Any, adapter: str | Path) -> Any:
    """``model`` with the PEFT adapter folder ``adapter`` active, unmerged. A model that is
    loaded once per process keeps one PeftModel: a second lens's adapter is added beside the
    first and made the active one, so two lenses are read with one model load."""
    from peft import PeftModel

    key = str(Path(adapter).resolve())
    name = "lens_" + hashlib.sha256(key.encode()).hexdigest()[:12]
    peft = _PEFT.get(id(model))
    if peft is None:
        peft = PeftModel.from_pretrained(model, key, adapter_name=name)
        _PEFT[id(model)] = peft
    elif name not in peft.peft_config:
        peft.load_adapter(key, adapter_name=name)
    peft.set_adapter(name)
    peft.eval()
    return peft


def plain(model: Any) -> AbstractContextManager[Any]:
    """A context in which ``model`` runs without any lens adapter: the probed model is always
    the base model, also when a lens's adapter is mounted on it (`mount`)."""
    owner = _PEFT.get(id(model), model)
    if hasattr(owner, "disable_adapter"):
        return owner.disable_adapter()  # type: ignore[no-any-return]
    return nullcontext()


# ---------------------------------------------------------------- the head path alone


def _deepseek_v4_head(config: Any) -> tuple[Any, Any]:
    from transformers.models.deepseek_v4 import modeling_deepseek_v4 as m

    return m.DeepseekV4HyperHead(config), m.DeepseekV4RMSNorm(
        config.hidden_size, eps=config.rms_norm_eps
    )


def _deepseek_v3_head(config: Any) -> tuple[Any, Any]:
    from transformers.models.deepseek_v3 import modeling_deepseek_v3 as m

    # one plain residual stream: no collapse module, the final norm alone
    return None, m.DeepseekV3RMSNorm(config.hidden_size, eps=config.rms_norm_eps)


# config.json `model_type` -> fresh (stream collapse, final norm) modules of that model class;
# the collapse is None for a subject with one plain residual stream
HEAD_MODULES: dict[str, Callable[[Any], tuple[Any, Any]]] = {
    "deepseek_v4": _deepseek_v4_head,
    "deepseek_v3": _deepseek_v3_head,
}


class Head:
    """A subject's head path without its decoder blocks: the stream collapse, the final norm
    and the unembedding, laid out where `produce.Backend` and `sharded.head_vector` look for
    them. Enough for the token lenses over stored cells; it cannot capture."""

    def __init__(self, config: Any, collapse: Any, norm: Any, unembed: Any, streams: str) -> None:
        self.config, self.streams = config, streams
        self.model = SimpleNamespace(hc_head=collapse, norm=norm, layers=[])
        self._out = SimpleNamespace(weight=unembed)

    def get_output_embeddings(self) -> Any:
        return self._out

    def modules(self) -> list[Any]:
        return [self.model]

    def eval(self) -> "Head":
        return self


def is_head(folder: str | Path) -> bool:
    return (Path(folder) / HEAD_FILE).is_file()


def save_head(model: Any, folder: str | Path, files: str | Path | None = None) -> Path:
    """Write the head path of a loaded `sharded` ``model`` to ``folder``: `head.safetensors`
    (the collapse module's tensors when the model has several streams, the final norm's
    tensors and the unembedding, each in its own dtype) and the model's config.json; ``files``:
    a folder whose tokenizer files are copied
    beside them. `produce.Backend.load(folder)` then gives a backend for the token lenses."""
    from safetensors.torch import save_file

    from . import sharded
    from .backend import Backend

    b = Backend(model=model, tokenizer=None, device="cpu", model_id="")
    row = sharded.SUBJECTS.get(str(getattr(model.config, "model_type", "")))
    tensors = {}
    if row is None or row.streams:  # several streams: the model's own collapse module
        mod = sharded.collapse_module(model)
        tensors = {f"collapse.{k}": v.detach().cpu() for k, v in mod.state_dict().items()}
    tensors |= {f"norm.{k}": v.detach().cpu() for k, v in b.final_norm.state_dict().items()}
    tensors["unembed"] = b.unembed.detach().cpu()
    folder = Path(folder)
    folder.mkdir(parents=True, exist_ok=True)
    cfg = model.config.to_dict()
    cfg.pop("quantization_config", None)  # the head's tensors are saved dequantised
    (folder / "config.json").write_text(json.dumps(cfg), encoding="utf-8")
    if files is not None:
        for name in TOKENIZER_FILES:
            if (Path(files) / name).is_file():
                shutil.copy2(Path(files) / name, folder / name)
    tmp = folder / f"{HEAD_FILE}.tmp"
    save_file({k: v.contiguous() for k, v in tensors.items()}, str(tmp))
    tmp.replace(folder / HEAD_FILE)  # written last: a folder with it is complete
    return folder


def load_head(folder: str | Path, device: str = "cuda") -> Head:
    """The head path saved by `save_head`, on ``device``, each tensor in its saved dtype."""
    from safetensors.torch import load_file
    from transformers import AutoConfig

    from . import sharded

    folder = Path(folder)
    config = AutoConfig.from_pretrained(str(folder))
    build = HEAD_MODULES.get(str(config.model_type))
    row = sharded.SUBJECTS.get(str(config.model_type))
    if build is None or row is None:
        raise ValueError(f"{folder}: no head modules known for model type {config.model_type!r}")
    collapse, norm = build(config)
    tensors = load_file(str(folder / HEAD_FILE))
    for prefix, mod in (("collapse.", collapse), ("norm.", norm)):
        if mod is None:  # one plain residual stream: nothing to collapse
            continue
        state = {k[len(prefix) :]: v for k, v in tensors.items() if k.startswith(prefix)}
        mod.load_state_dict(state, strict=True)
        for key, p in mod.named_parameters():
            p.data = p.data.to(state[key].dtype)
        mod.to(device).eval()
        for p in mod.parameters():
            p.requires_grad_(False)
    return Head(config, collapse, norm, tensors["unembed"].to(device), row.streams)
