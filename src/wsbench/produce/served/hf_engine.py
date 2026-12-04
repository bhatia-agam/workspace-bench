"""The transformers engine: the lens bundle's model loaded in this process, each readout written
by `generate` with the cell's slot vector as an input embedding. For a subject no serving stack
loads: a looped model (NVIDIA Dory) is read through its unrolled view
(`produce.backend.unroll_looped`), where the lens's layer numbers are unrolled entries and a
`generate` is the plain 2-loop model. Sampling is HF's own (temperature, top-k, renormalise,
top-p), so `sampler="hf"` is what it does. Not seeded. `WSB_HF_BATCH`: rows per `generate`."""

import os
import time
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from wsbench.produce.served.bundle import Bundle
from wsbench.produce.served.continuation import END_OF_TEXT, cut
from wsbench.produce.served.engine import Stats, load_tokenizer, token_checks
from wsbench.produce.served.sampling import SamplingPlan
from wsbench.produce.store import Cell

BATCH = 512


def batch_rows() -> int:
    return max(1, int(os.environ.get("WSB_HF_BATCH", BATCH)))


ADAPTER = "adapter"  # a bundle folder may hold the lens's PEFT adapter unmerged, under this name


def load_model(path: Path, device: str) -> Any:
    """The model files at ``path`` in bf16 on ``device``, a looped subject in its unrolled view.
    When the folder holds ``adapter/`` (a bundle whose LoRA was not folded into the weights:
    `scripts/looped_bundle.py`), the adapter is mounted on the model, unmerged, as the lens was
    trained."""
    import torch
    from transformers import AutoModelForCausalLM

    from wsbench.produce.backend import unroll_looped

    model = AutoModelForCausalLM.from_pretrained(str(path), dtype=torch.bfloat16, device_map=device)
    unroll_looped(model)
    if (Path(path) / ADAPTER).is_dir():
        from peft import PeftModel

        model = PeftModel.from_pretrained(model, str(Path(path) / ADAPTER))
    model.eval()
    return model


def sample_kwargs(plan: SamplingPlan) -> dict[str, Any]:
    """`generate` keywords of a sampling plan (greedy: argmax). Sampling is temperature, then
    top-k, renormalise, top-p, as HF's own warpers do it, applied by `hf_filter` on the top-k
    logits only: HF's top-p warper sorts the whole vocabulary at every step, which costs several
    times the model's own step on a large batch. The generation config's own warpers are off."""
    if plan.greedy:
        return {"do_sample": False, "max_new_tokens": plan.max_new}
    return {
        "do_sample": True,
        "temperature": 1.0,
        "top_k": 0,
        "top_p": 1.0,
        "max_new_tokens": plan.max_new,
        "logits_processor": hf_filter(plan.temperature, plan.top_k, plan.top_p),
    }


def hf_filter(temperature: float, top_k: int, top_p: float) -> Any:
    """A logits-processor list: scores / temperature, then `sampling.hf_top_k_top_p`."""
    from transformers import LogitsProcessor, LogitsProcessorList

    from wsbench.produce.served.sampling import hf_top_k_top_p

    class Filter(LogitsProcessor):
        def __call__(self, input_ids: Any, scores: Any) -> Any:
            if temperature != 1.0:
                scores = scores / temperature
            return hf_top_k_top_p(scores.float(), top_k, top_p)

    return LogitsProcessorList([Filter()])


class TransformersEngine:
    """Reads cells with `generate` on the bundle's merged model. Rows of one layer share a
    prompt, so a batch has one length and needs no padding."""

    name = "hf"

    def __init__(
        self,
        bundle: Bundle,
        *,
        greedy: bool = False,
        sampler: str = "hf",
        device: str = "cuda",
        batch: int = 0,
        **_: Any,  # the served engine's scheduler options (in_flight, server_args, work)
    ) -> None:
        if sampler != "hf":
            raise ValueError("engine=hf samples in HF generate's order: sampler=hf")
        if bundle.meta["ban_ids"]:
            raise NotImplementedError("engine=hf has no token ban; this bundle lists ban_ids")
        self.bundle, self.sampler, self.greedy, self.device = bundle, sampler, greedy, device
        self.batch = batch or batch_rows()
        self.tok = load_tokenizer(bundle.path)
        self.stats = Stats()
        self.tokens: list[list[int]] = []
        self.checks: dict[str, Any] = {}
        self.version = ""
        self._model: Any = None

    def close(self) -> None:
        self._model = None

    def _load(self) -> Any:
        if self._model is None:
            import transformers

            t0 = time.time()
            self._model = load_model(self.bundle.path, self.device)
            self.version = f"transformers {transformers.__version__}"
            x = self.stats.extra
            x["server_start_seconds"] = round(
                x.get("server_start_seconds", 0.0) + time.time() - t0, 1
            )
        return self._model

    def decode(self, cells: list[Cell]) -> list[list[str]]:
        meta, k = self.bundle.meta, self.bundle.k
        unknown = sorted({c.layer for c in cells} - set(self.bundle.layers))
        if unknown:
            raise ValueError(f"lens {self.bundle.name} has no prompt for layers {unknown}")
        if not cells:
            self.tokens = []
            return []
        import torch

        t0 = time.time()
        model = self._load()
        t1 = time.time()
        embed = model.get_input_embeddings()
        plan = SamplingPlan.of(self.bundle, greedy=self.greedy)
        stop = list(plan.stop_ids)
        kwargs = sample_kwargs(plan) | {"eos_token_id": stop, "pad_token_id": stop[0]}
        # one row per (cell, sample), ordered by layer so a batch shares one prompt
        rows = sorted(
            ((ci, j) for ci in range(len(cells)) for j in range(k)),
            key=lambda r: (cells[r[0]].layer, r[0]),
        )
        tokens: dict[tuple[int, int], list[int]] = {}
        lo = 0
        while lo < len(rows):
            layer = cells[rows[lo][0]].layer
            hi = lo
            while hi < len(rows) and hi - lo < self.batch and cells[rows[hi][0]].layer == layer:
                hi += 1
            part = rows[lo:hi]
            p = meta["prompts"][str(layer)]
            ids = torch.tensor([p["ids"]], device=self.device)
            with torch.no_grad():
                e = embed(ids).repeat(len(part), 1, 1)
                h = torch.stack([cells[ci].h for ci, _ in part]).float().to(self.device)
                unit = h / h.norm(dim=-1, keepdim=True).clamp_min(1e-9)
                e[:, int(p["slot"]), :] = (float(p["norm"]) * unit).to(e.dtype)
                out = model.generate(
                    inputs_embeds=e,
                    attention_mask=torch.ones(
                        len(part), ids.shape[1], device=self.device, dtype=torch.long
                    ),
                    **kwargs,
                )
            for key, row in zip(part, out.tolist(), strict=True):
                end = next((i for i, t in enumerate(row) if t in stop), None)
                tokens[key] = row if end is None else row[: end + 1]  # the stop token ends a row
            lo = hi
        ordered = [tokens[(ci, j)] for ci in range(len(cells)) for j in range(k)]
        self.tokens = ordered
        self.checks = token_checks(ordered, meta)
        prefix = list(meta["prefix_ids"])
        dec = self.tok.batch_decode([prefix + row for row in ordered], skip_special_tokens=True)
        t2 = time.time()
        self.stats.rows += len(ordered)
        self.stats.tokens += sum(len(row) for row in ordered)
        self.stats.seconds += t2 - t0
        x = self.stats.extra
        x["request_seconds"] = round(x.get("request_seconds", 0.0) + t2 - t1, 1)
        return [[dec[ci * k + j].strip() for j in range(k)] for ci in range(len(cells))]


class TransformersContinuation:
    """The model-continuation baseline with `generate` on the subject's own files: the sampling
    and the row end of `continuation.ContinuationEngine` (temperature 1.0, top-k then top-p in
    HF's order, a length cap; a row ends at the end-of-text token, not at the end of a chat
    turn). Prompts are sorted by length and batched with their neighbours, left-padded (masked)
    to the batch's longest row."""

    name = "hf"
    sampler = "hf"

    def __init__(
        self,
        model: Path,
        *,
        device: str = "cuda",
        batch: int = 0,
        top_p: float = 0.95,
        top_k: int = 64,
        max_new_tokens: int = 256,
        end_of_text: str = "",
        greedy: bool = False,  # argmax (parity checks)
    ) -> None:
        self.greedy = greedy
        # a tokenizer without "<|endoftext|>" names its own end-of-text token (Dory: "</s>")
        end_of_text = end_of_text or os.environ.get("WSB_HF_END_OF_TEXT", END_OF_TEXT)
        self.model, self.device = Path(model), device
        self.batch = batch or batch_rows()
        self.top_p, self.top_k, self.max_new_tokens = top_p, top_k, max_new_tokens
        self.tok = load_tokenizer(self.model)
        eot = self.tok.convert_tokens_to_ids(end_of_text)
        if eot is None or eot == getattr(self.tok, "unk_token_id", None):
            raise ValueError(f"{self.model}: the tokenizer has no {end_of_text!r} token")
        self.stop_ids = [int(eot)]
        self.tokens: list[list[int]] = []
        self._model: Any = None

    def decode(self, prompts: Sequence[Sequence[int]]) -> list[str]:
        import torch

        if not prompts:
            return []
        if self._model is None:
            self._model = load_model(self.model, self.device)
        model = self._model
        out: list[list[int]] = [[] for _ in prompts]
        # prompts sorted by length; a batch holds neighbours and is left-padded to its longest
        # row (masked), so most rows carry little or no padding
        order = sorted(range(len(prompts)), key=lambda i: len(prompts[i]))
        pad = self.stop_ids[0]
        lo = 0
        while lo < len(order):
            n = len(prompts[order[lo]])
            # a long prompt holds more key/value state per row: fewer rows per batch
            step = max(1, min(self.batch, (self.batch * 512) // max(n + self.max_new_tokens, 1)))
            part = order[lo : lo + step]
            # no row is padded by more than an eighth of its own length (16 tokens at least)
            limit = len(prompts[part[0]]) + max(16, len(prompts[part[0]]) // 8)
            part = [i for i in part if len(prompts[i]) <= limit]
            width = len(prompts[part[-1]])
            rows = [[pad] * (width - len(prompts[i])) + list(prompts[i]) for i in part]
            mask = [[0] * (width - len(prompts[i])) + [1] * len(prompts[i]) for i in part]
            x = torch.tensor(rows, device=self.device)
            with torch.no_grad():
                gen = model.generate(
                    input_ids=x,
                    attention_mask=torch.tensor(mask, device=self.device),
                    do_sample=not self.greedy,
                    **(
                        {}
                        if self.greedy
                        else {
                            "temperature": 1.0,
                            "top_k": 0,
                            "top_p": 1.0,
                            "logits_processor": hf_filter(1.0, self.top_k, self.top_p),
                        }
                    ),
                    max_new_tokens=self.max_new_tokens,
                    eos_token_id=self.stop_ids,
                    pad_token_id=pad,
                )
            for i, row in zip(part, gen[:, width:].tolist(), strict=True):
                out[i] = row
            lo += len(part)
        self.tokens = [cut(ids, self.stop_ids) for ids in out]
        return [self.tok.decode(ids, skip_special_tokens=True) for ids in self.tokens]

    def close(self) -> None:
        self._model = None
