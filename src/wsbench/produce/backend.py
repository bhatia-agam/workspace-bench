"""The probed model: load once, capture the residual stream at chosen blocks and positions.
A benchmark layer L is the output of decoder block ``model.layers[L]`` (the residual stream after
that block), the convention every bank was captured with."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager
from dataclasses import dataclass
from typing import Any, Self

DEFAULT_MODEL = "Qwen/Qwen3.6-27B"
# the revision the banks were built on; the residual store and the published residuals use it
DEFAULT_REVISION = "6a9e13bd6fc8f0983b9b99948120bc37f49c13e9"


def float32_forward(model: Any) -> None:
    """Make every forward of ``model`` run in float32 with transformers' own torch versions of
    the linear-attention operations: the configuration of the published residuals, which is
    reproducible on one GPU model. The weights are cast here because some transformers
    releases keep the checkpoint's 16-bit dtype whatever ``from_pretrained`` is asked for; the
    operations are set here because an installed kernel package would otherwise replace them."""
    import sys

    model.float()
    for module in model.modules():
        if hasattr(module, "chunk_gated_delta_rule"):
            modeling = sys.modules[type(module).__module__]
            module.chunk_gated_delta_rule = modeling.torch_chunk_gated_delta_rule
            module.causal_conv1d_fn = None


def load_tokenizer(model_id: str, revision: str | None = None) -> Any:
    """The model's tokenizer. A model type this transformers release cannot configure (NVIDIA
    Dory: not in a release yet) has no ``AutoTokenizer`` route; its tokenizer is a plain
    ``tokenizer.json``, loaded as ``wsbench.adapt.subjects.load_tokenizer`` does."""
    from transformers import AutoTokenizer

    own = _remote_code_subject(model_id, revision)
    if own is not None:
        # a subject whose tokenizer is remote code (Kimi: tiktoken): its own tokenizer, never the
        # fallback below, which would silently CONVERT the repo's tiktoken file into a tokenizer
        # that splits contractions and possessives the model keeps whole
        from wsbench.adapt import subjects

        tok = subjects.load_tokenizer(own.hf_id, own.revision, trust_remote_code=True)
        return pinned_template(tok, model_id, revision)
    try:
        tok = AutoTokenizer.from_pretrained(model_id, revision=revision)
    except Exception:
        from transformers import PreTrainedTokenizerFast

        tok = PreTrainedTokenizerFast.from_pretrained(model_id, revision=revision)
    return pinned_template(tok, model_id, revision)


def _remote_code_subject(model_id: str, revision: str | None = None) -> Any:
    """The registered subject ``model_id`` names by its hub id, when that subject's tokenizer is
    remote code (``Subject.trust_remote_code``); else None (a local folder, any other model)."""
    from wsbench.adapt import subjects

    subject = subjects.subject_for(model_id, revision) or subjects.subject_for(model_id)
    return subject if subject is not None and subject.trust_remote_code else None


def pinned_template(tok: Any, model_id: str, revision: str | None = None) -> Any:
    """``tok`` with the chat template its registered subject pins, when it pins one
    (``Subject.chat_template``: Inkling-2-Mini's hub template has no thinking-off mode, so its
    set was gated, planned and read on a pinned no-think template). The subject is the one a
    per-model set names (``WSB_BANK_ROOT``'s folder), else the one registered for ``model_id``
    at ``revision``. A subject without a pinned template, and any other model, is unchanged."""
    import os
    from pathlib import Path

    from wsbench.adapt import subjects

    root = os.environ.get("WSB_BANK_ROOT", "")
    subject = subjects.SUBJECTS.get(Path(root).name) if root else None
    subject = subject or subjects.subject_for(model_id, revision)
    if subject is not None and subject.chat_template:
        tok.chat_template = Path(subject.chat_template).read_text(encoding="utf-8")
    return tok


def unroll_looped(model: Any) -> Any:
    """A looped subject (NVIDIA Dory) rewritten in place into its unrolled view, so that
    ``model.layers[L]`` is unrolled entry L, the layer numbering of its per-model set and of its
    O-lens (``looped.unroll`` of agu18dec/mOre-lenses ``dory-4b/code``, which must be importable;
    exits and reader loops as ``wsbench.adapt.introspection``). A forward or ``generate`` still
    equals the plain 2-loop model. Any other model is returned unchanged."""
    if getattr(getattr(model, "config", None), "model_type", "") != "dory":
        return model
    import looped  # mOre-lenses dory-4b/code (looped.py, loop_layout.py)

    from wsbench.adapt.introspection import LOOP_EXITS, READER_LOOPS

    return looped.unroll(model, exits=LOOP_EXITS, reader_loops=READER_LOOPS)


def prepare_looped(model_id: str, revision: str | None = None) -> None:
    """Before a load: a looped subject whose unrolled view is installed on the loader. Thinking
    Machines Inkling-2 (``model_type`` "inkling2_loop"): ``looped_inkling.install`` of
    agu18dec/mOre-lenses ``inkling-2-mini/code`` (which must be importable) makes every load of
    the checkpoint in this process the unrolled view, one entry per block visit (6 input blocks,
    the 12 loop blocks once per pass, 6 output blocks), lets ``AutoModelForCausalLM`` load the
    multimodal checkpoint, and makes a PEFT adapter load exact; the O-lens adapters are keyed on
    that view. Any other model: nothing happens."""
    from transformers import PretrainedConfig

    try:
        config, _ = PretrainedConfig.get_config_dict(model_id, revision=revision)
    except Exception:
        return
    if config.get("model_type") != "inkling2_loop":
        return
    import looped_inkling  # mOre-lenses inkling-2-mini/code (looped_inkling.py, loop_layout.py)

    loop = (config.get("text_config") or {}).get("loop_config") or {}
    n = int((config.get("text_config") or {}).get("num_hidden_layers", 24))
    start, end = int(loop.get("core_start", 6)), int(loop.get("core_end", 18))
    looped_inkling.install((start, end - start, n - end), int(loop.get("num_passes", 3)))


EMBEDDING = -1  # `capture` layer number of the input embedding (a multi-vector lens's `emb` slot)


@dataclass
class Backend:
    """A causal LM with its tokenizer. ``capture`` returns ``{layer: [n_pos, d]}`` fp32 CPU
    tensors for the requested positions; ``blocks`` is the decoder block list."""

    model: Any
    tokenizer: Any
    device: str
    model_id: str
    streams: str = ""  # how several residual streams become one vector (`produce.sharded`)

    @classmethod
    def load(
        cls,
        model_id: str = DEFAULT_MODEL,
        *,
        device: str = "cuda",
        dtype: str = "bfloat16",
        revision: str | None = None,
    ) -> Self:
        import torch
        from transformers import AutoModelForCausalLM

        from wsbench.produce import sharded, streams

        tok = load_tokenizer(model_id, revision)
        if streams.is_head(model_id):  # a subject's saved head path: token lenses, no blocks
            head = streams.load_head(model_id, device)
            return cls(
                model=head, tokenizer=tok, device=device, model_id=model_id, streams=head.streams
            )
        row = sharded.setting(model_id, revision)
        if row is not None:  # a subject spread over every visible GPU (`produce.sharded`)
            if dtype != "bfloat16":
                raise SystemExit(
                    f"{model_id}: loaded over several GPUs with bf16 activations only (dtype=bf16)"
                )
            model = sharded.load(model_id, revision)
            return cls(
                model=model,
                tokenizer=tok,
                device=sharded.input_device(model),
                model_id=model_id,
                streams=row.streams,
            )
        prepare_looped(model_id, revision)
        model = AutoModelForCausalLM.from_pretrained(
            model_id, dtype=getattr(torch, dtype), device_map=device, revision=revision
        )
        unroll_looped(model)  # a looped subject: block L = unrolled entry L
        if dtype == "float32":
            float32_forward(model)
        model.eval()
        return cls(model=model, tokenizer=tok, device=device, model_id=model_id)

    @property
    def blocks(self) -> Any:
        m = self.model
        for path in (
            "model.layers",
            "model.language_model.layers",
            "base_model.model.model.layers",
            "base_model.model.model.language_model.layers",
        ):
            obj = m
            try:
                for part in path.split("."):
                    obj = getattr(obj, part)
                return obj
            except AttributeError:
                continue
        raise AttributeError("decoder blocks not found on this model")

    @property
    def n_layers(self) -> int:
        return len(self.blocks)

    @property
    def unembed(self) -> Any:
        """The output embedding as one matrix: ``x @ unembed.T`` is the head's logits. A head
        with a learned per-token logit scale (Dory's ``DoryLMHead``: ``(W x) * logit_scale *
        logit_scale_factor``) has that scale folded into its rows; any other head is its
        weight, as before."""
        head = self.model.get_output_embeddings()
        scale = getattr(head, "logit_scale", None)
        if scale is None:
            return head.weight
        factor = float(getattr(head, "logit_scale_factor", 1.0))
        return head.weight.float() * (scale.float() * factor)[:, None]

    @property
    def final_norm(self) -> Any:
        m = self.model
        for path in ("model.norm", "model.language_model.norm", "base_model.model.model.norm"):
            obj = m
            try:
                for part in path.split("."):
                    obj = getattr(obj, part)
                return obj
            except AttributeError:
                continue
        raise AttributeError("final norm not found on this model")

    @contextmanager
    def steered(
        self, layer: int, positions: Sequence[int], vector: Any, beta: float
    ) -> Iterator[None]:
        """A dose injection for every forward inside the block (plan 0045 §2.3, the
        introspection bank's recipe): on the OUTPUT residual of decoder block ``layer``, at each
        absolute ``positions`` index, ``h <- h + beta * ||h|| * v / ||v||`` (computed in fp32,
        written back in the residual's dtype). Removed on exit, even if the body raises.
        A forward shorter than the inject span is left unsteered (the cached decode steps after
        a full prefill); if EVERY forward inside the block was, one warning goes to stderr on
        exit (a chunked prefill would otherwise run unsteered in silence, issue #289)."""
        import sys

        import torch

        v = torch.as_tensor(vector, dtype=torch.float32).flatten()
        n = float(v.norm())
        if not n > 0:
            raise ValueError("steering vector has zero norm")
        unit = v / n
        idx = torch.as_tensor(list(positions), dtype=torch.long)
        blocks = self.blocks
        if not 0 <= layer < len(blocks):
            raise ValueError(f"inject layer {layer} out of range for a {len(blocks)}-block model")

        seen = {"forwards": 0, "skipped": 0}

        def hook(_mod: Any, _inp: Any, out: Any) -> Any:
            h = out[0] if isinstance(out, tuple) else out
            seen["forwards"] += 1
            if h.shape[1] <= int(idx.max()):
                seen["skipped"] += 1
                return out
            i = idx.to(h.device)
            x = h[:, i].float()
            u = unit.to(h.device)
            h[:, i] = (x + beta * x.norm(dim=-1, keepdim=True) * u).to(h.dtype)
            return out

        handle = blocks[layer].register_forward_hook(hook)
        try:
            yield
        finally:
            handle.remove()
            if seen["forwards"] and seen["skipped"] == seen["forwards"]:
                print(
                    f"warning: steering at block {layer} was never applied: all "
                    f"{seen['forwards']} forward(s) were shorter than the inject span "
                    f"(last position {int(idx.max())})",
                    file=sys.stderr,
                )

    def capture(self, ids: list[int], layers: list[int], positions: list[int]) -> dict[int, Any]:
        """One forward pass; the residual stream after each requested block, at ``positions``."""
        import torch

        from wsbench.produce import streams
        from wsbench.produce.sharded import one_vector

        if isinstance(self.model, streams.Head):
            raise RuntimeError(
                f"{self.model_id} holds the subject's head path only (token lenses over stored "
                "cells); capture the missing cells with the model itself: `wsbench capture`"
            )
        store: dict[int, Any] = {}
        handles = []
        want = torch.tensor(positions, dtype=torch.long)

        def make(layer: int):
            def hook(_mod, _inp, out):
                h = out[0] if isinstance(out, tuple) else out
                h = h[0, want.to(h.device)].detach().float()
                if h.dim() != (3 if self.streams else 2):
                    got = tuple(out[0].shape) if isinstance(out, tuple) else tuple(out.shape)
                    raise RuntimeError(
                        f"block {layer} returned {got}"
                        f" with streams={self.streams!r}: see wsbench.produce.sharded.SUBJECTS"
                    )
                # a subject with several residual streams per block: one vector per position
                # under its own setting (`produce.sharded`)
                store[layer] = (one_vector(h, self.streams) if self.streams else h).cpu()

            return hook

        blocks = self.blocks
        for layer in layers:
            if layer == EMBEDDING:  # the token embedding the first block reads
                embed = self.model.get_input_embeddings()
                handles.append(embed.register_forward_hook(make(layer)))
                continue
            if not 0 <= layer < len(blocks):
                raise ValueError(f"layer {layer} out of range for a {len(blocks)}-block model")
            handles.append(blocks[layer].register_forward_hook(make(layer)))
        # a verbalizer's adapter may be mounted on this model (also on a model that is loaded
        # once per process: `streams.mount`); the probed model is always the base
        plain = streams.plain(self.model)
        try:
            with torch.no_grad(), plain:
                x = torch.tensor([ids], device=self.device)
                try:
                    self.model(x, logits_to_keep=1)  # the hooks want the residual, not the head
                except TypeError:
                    self.model(x)
        finally:
            for h in handles:
                h.remove()
        return store
