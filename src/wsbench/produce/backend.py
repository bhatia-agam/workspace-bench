"""The probed model: load once, capture the residual stream at chosen blocks and positions.
A benchmark layer L is the output of decoder block ``model.layers[L]`` (the residual stream after
that block), the convention every bank was captured with."""

from collections.abc import Iterator, Sequence
from contextlib import contextmanager, nullcontext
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


@dataclass
class Backend:
    """A causal LM with its tokenizer. ``capture`` returns ``{layer: [n_pos, d]}`` fp32 CPU
    tensors for the requested positions; ``blocks`` is the decoder block list."""

    model: Any
    tokenizer: Any
    device: str
    model_id: str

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

        tok = load_tokenizer(model_id, revision)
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

        store: dict[int, Any] = {}
        handles = []
        want = torch.tensor(positions, dtype=torch.long)

        def make(layer: int):
            def hook(_mod, _inp, out):
                h = out[0] if isinstance(out, tuple) else out
                store[layer] = h[0, want.to(h.device), :].detach().float().cpu()

            return hook

        blocks = self.blocks
        for layer in layers:
            if not 0 <= layer < len(blocks):
                raise ValueError(f"layer {layer} out of range for a {len(blocks)}-block model")
            handles.append(blocks[layer].register_forward_hook(make(layer)))
        # a verbalizer's adapter may be mounted on this model; the probed model is always the base
        plain = (
            self.model.disable_adapter()
            if hasattr(self.model, "disable_adapter")
            else nullcontext()
        )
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
