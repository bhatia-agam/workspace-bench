"""The transformers engine: the lens bundle's model loaded in this process, each readout written
by `generate` with the cell's slot vector as an input embedding. For a subject no serving stack
loads: a looped model (NVIDIA Dory) is read through its unrolled view
(`produce.backend.unroll_looped`), where the lens's layer numbers are unrolled entries and a
`generate` is the plain 2-loop model. Sampling is HF's own (temperature, top-k, renormalise,
top-p), so `sampler="hf"` is what it does. Not seeded. `WSB_HF_BATCH`: rows per `generate`.

A lens whose READER is another model than the subject (`lens.json` "bridge": `served.bridge`):
the model loaded is the reader the bundle names under "weights", each stored cell of the
subject goes through the bundle's bridge to the reader's embedding width, and the plan's items
are located with the SUBJECT's tokenizer (the engine then has no `tok`; it decodes readouts
with the reader's own). `WSB_HF_CACHED_LOOP=1`: generate with `streams.sample` (one prefill,
then cached steps) for a model without a `sharded` row, as a row's `cached_loop` does."""

import os
import time
from collections.abc import Sequence
from contextlib import ExitStack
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
    import json

    import torch
    from transformers import AutoModelForCausalLM

    from wsbench.produce import sharded
    from wsbench.produce.backend import prepare_looped, unroll_looped

    # a bundle may name the subject's files instead of holding a copy (`lens.json` "weights":
    # scripts/unmerged_bundle.py, for a model of hundreds of GB)
    meta = Path(path) / "lens.json"
    weights = (
        str(json.loads(meta.read_text()).get("weights") or path) if meta.exists() else str(path)
    )
    subject = sharded.setting(weights)
    if subject is not None and subject.shared:  # lens adapters on the process's one loaded model
        from wsbench.produce import streams

        model = sharded.load(weights)
        if (Path(path) / ADAPTER).is_dir():
            model = streams.mount(model, Path(path) / ADAPTER)
        model.eval()
        return model
    if subject is not None:  # a subject spread over every visible GPU (`produce.sharded`)
        model = sharded.load(weights, fresh=True)  # the adapter is mounted on this copy
    else:
        prepare_looped(weights)
        model = AutoModelForCausalLM.from_pretrained(
            weights, dtype=torch.bfloat16, device_map=device
        )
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


def compacting() -> int:
    """`WSB_HF_COMPACT=<steps>`: rows that have ended leave the batch every that many steps
    (`generate_compact`). Unset or 0: plain `generate`, where an ended row is stepped (padded)
    until the batch's longest row ends."""
    return max(0, int(os.environ.get("WSB_HF_COMPACT", "0") or 0))


def generate_compact(
    model: Any,
    embeds: Any,
    plan: SamplingPlan,
    *,
    every: int,
    pad: int,
) -> list[list[int]]:
    """The new tokens of every row of ``embeds`` ([rows, prompt, d]; one prompt length, no
    padding), each ending with its stop token when it has one. The model is stepped with its
    key/value cache as `generate` steps it (the prompt once, then one token per forward), with
    the sampling of `sample_kwargs` (greedy: argmax; else temperature, top-k, renormalise,
    top-p, one multinomial draw); the rows that have ended are removed from the batch and from
    the cache every ``every`` steps. For a model whose step costs the same for an ended row as
    for a live one this reads a batch in the time of its tokens, not of rows x its longest row.
    A model that is not batch-invariant in 16-bit floats (Inkling-2) can give a live row other
    tokens after its neighbours left than plain `generate` would."""
    import inspect

    import torch

    from wsbench.produce.served.sampling import hf_top_k_top_p

    base = model.get_base_model() if hasattr(model, "get_base_model") else model
    cache_arg = (
        "past_key_values"
        if "past_key_values" in inspect.signature(base.forward).parameters
        else "cache"
    )
    n, width = embeds.shape[0], embeds.shape[1]
    device = embeds.device
    stop = torch.tensor(sorted(plan.stop_ids), device=device)
    out: list[list[int]] = [[] for _ in range(n)]
    live = torch.arange(n, device=device)  # batch row -> index into ``out``
    ids = torch.zeros(n, 0, dtype=torch.long, device=device)
    done = torch.zeros(n, dtype=torch.bool, device=device)
    cache: Any = None
    for step in range(plan.max_new):
        rows_now = ids.shape[0]
        mask = torch.ones(rows_now, width + step, dtype=torch.long, device=device)
        if step == 0:
            res = model(inputs_embeds=embeds, attention_mask=mask, use_cache=True, return_dict=True)
        else:
            res = model(
                input_ids=ids[:, -1:],
                attention_mask=mask,
                use_cache=True,
                return_dict=True,
                **{cache_arg: cache},
            )
        cache = next(
            v
            for v in (getattr(res, k, None) for k in ("past_key_values", "cache"))
            if v is not None
        )
        # a model spread over several GPUs returns its logits where its head sits
        scores = res.logits[:, -1, :].float().to(device)
        if plan.greedy:
            nxt = scores.argmax(dim=-1)
        else:
            if plan.temperature != 1.0:
                scores = scores / plan.temperature
            probs = torch.softmax(hf_top_k_top_p(scores, plan.top_k, plan.top_p), dim=-1)
            nxt = torch.multinomial(probs, num_samples=1).squeeze(1)
        nxt = torch.where(done, torch.full_like(nxt, pad), nxt)  # an ended row is fed the pad
        ids = torch.cat([ids, nxt[:, None]], dim=1)
        done = done | torch.isin(nxt, stop)
        last = step == plan.max_new - 1 or bool(done.all())
        if last or ((step + 1) % every == 0 and bool(done.any())):
            for o, row, fin in zip(live.tolist(), ids.tolist(), done.tolist(), strict=True):
                if fin:  # cut after its stop token (the pads after it are not its tokens)
                    end = next(i for i, t in enumerate(row) if t in plan.stop_ids)
                    out[o] = row[: end + 1]
                elif last:
                    out[o] = row
            if last:
                break
            keep = (~done).nonzero().squeeze(1)
            live, ids, done = live[keep], ids[keep], done[keep]
            select_rows(cache, keep, rows_now)
    return out


def select_rows(state: Any, keep: Any, n: int, _seen: set[int] | None = None) -> Any:
    """Keep the batch rows ``keep`` in every tensor of a key/value cache whose first dimension
    is the batch (``n`` rows), in place where the holder is an object, a list or a dict. A
    cache class may keep more per row than `Cache.batch_select_indices` knows of (Inkling-2:
    the state of its short convolutions and of each loop pass), so every tensor is visited."""
    import torch

    seen = _seen if _seen is not None else set()
    if torch.is_tensor(state):
        # (a model spread over several GPUs keeps each layer's state on that layer's device)
        return state[keep.to(state.device)] if state.dim() > 0 and state.shape[0] == n else state
    if id(state) in seen:
        return state
    if isinstance(state, list):
        seen.add(id(state))
        state[:] = [select_rows(v, keep, n, seen) for v in state]
        return state
    if isinstance(state, tuple):
        return tuple(select_rows(v, keep, n, seen) for v in state)
    if isinstance(state, dict):
        seen.add(id(state))
        for k in list(state):
            state[k] = select_rows(state[k], keep, n, seen)
        return state
    if hasattr(state, "__dict__") and not isinstance(state, type) and not callable(state):
        seen.add(id(state))
        for k, v in list(vars(state).items()):
            if k == "config" or isinstance(v, (str, int, float, bool, type(None))):
                continue
            new = select_rows(v, keep, n, seen)
            if new is not v:
                setattr(state, k, new)
    return state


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
        from wsbench.produce.served import bridge as bridge_mod

        bridge_mod.slot_check(bundle.meta, bundle.path)  # the card's slot token and neighbours
        # the tokenizer the readouts are decoded with: the bundle folder's (the model that
        # writes them). For a lens without a bridge that model is the subject, and the same
        # tokenizer locates the plan's items (`tok`). A reader behind a bridge is another
        # model: the plan is then located with the subject's own tokenizer (`tok` is None, so
        # `wsbench read` loads the one of `model=`), and only the readouts use the reader's
        self.out_tok = load_tokenizer(bundle.path)
        spec = bundle.meta.get("bridge")
        self.bridge = bridge_mod.Bridge(bundle.path, spec, device) if spec else None
        self.tok = None if self.bridge is not None else self.out_tok
        # a lens that reads several vectors per cell (`prompts[layer]["slots"]`: [[layer of the
        # vector, prompt index of its marker], ...]): the layers whose vectors `read_evals`
        # attaches to every cell as `cell.slots` (EMBEDDING = the token embedding)
        self.slot_layers = sorted(
            {
                int(v)
                for layer, p in bundle.meta["prompts"].items()
                for v, _ in p.get("slots", [])
                if int(v) != int(layer)  # the cell's own layer is the cell's stored vector
            }
        )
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
            if self.bridge is not None:
                width = int(self._model.get_input_embeddings().weight.shape[-1])
                if width != self.bridge.d_out:
                    raise ValueError(
                        f"the bridge writes {self.bridge.d_out}-wide vectors, the reader's "
                        f"embeddings are {width} wide"
                    )
            self.version = f"transformers {transformers.__version__}"
            x = self.stats.extra
            x["server_start_seconds"] = round(
                x.get("server_start_seconds", 0.0) + time.time() - t0, 1
            )
        return self._model

    def inject(self, model: Any, e: Any, vectors: Any, slot: int) -> Any:
        """Put each row's slot vector where the lens was trained to receive it, for the
        `generate` inside the returned context. The site is the bundle's (`lens.json`
        "inject", default "embedding": the slot token's input embedding is replaced, and a
        multi-stream model expands it to its streams itself). A lens trained with another
        site (a vector written into the streams at a block's input) adds its branch here and
        returns a context that holds its hook."""
        from contextlib import nullcontext

        site = str(self.bundle.meta.get("inject", "embedding"))
        if site == "block_input":
            # the vector goes into the hidden state at the input of decoder block
            # `inject_block` (every stream of a multi-stream subject), on the prefill; the
            # prompt itself is fed as token ids
            from wsbench.produce import streams
            from wsbench.produce.backend import Backend

            blocks = Backend(model=model, tokenizer=None, device=self.device, model_id="").blocks
            block = blocks[int(self.bundle.meta["inject_block"])]
            return streams.slot_write(block, slot, vectors, once=True)
        if site != "embedding":
            raise NotImplementedError(f"engine=hf has no injection site {site!r}")
        e[:, slot, :] = vectors.to(e.dtype)
        return nullcontext()

    def slot_vectors(self, h: Any, layer: int, norm: float) -> Any:
        """What is written at the slot for stored cells ``h`` ([rows, d]) of ``layer``:
        ``norm * unit(h)``, or for a lens with a bridge (`served.bridge`) the bridge's map of
        the cell into the reader's embedding width."""
        if self.bridge is not None:
            return self.bridge.vectors(h, layer, norm)
        unit = h / h.norm(dim=-1, keepdim=True).clamp_min(1e-9)
        return float(norm) * unit

    def decode(self, cells: list[Cell]) -> list[list[str]]:
        meta, k = self.bundle.meta, self.bundle.k
        unknown = sorted({c.layer for c in cells} - set(self.bundle.layers))
        if unknown and os.environ.get("WSB_HF_UNTRAINED_LAYERS") == "empty":
            # a plan layer the lens was never trained on (agentic_misalignment also plans the
            # last layer): its rows are written with an empty readout, the plan stays whole,
            # and the judge is given the trained layers (`layers=`)
            known = [i for i, c in enumerate(cells) if c.layer not in unknown]
            texts = self.decode([cells[i] for i in known])
            rows, out, toks = (
                self.tokens,
                [[""] * k for _ in cells],
                [[] for _ in range(len(cells) * k)],
            )
            for n, i in enumerate(known):
                out[i] = texts[n]
                toks[i * k : (i + 1) * k] = rows[n * k : (n + 1) * k]
            self.tokens = toks
            return out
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
        from wsbench.produce import sharded, streams

        # a lens whose vector does not enter as an embedding leaves the prompt as it is: it is
        # fed as token ids (a model with blocks routed by token id needs them), and the prompt
        # then comes back in front of `generate`'s new tokens. Its rows may share a batch
        # across layers when their prompts have one length, slot and norm (they differ in the
        # layer's number only), so a batch is full whatever the cells per layer
        by_ids = str(meta.get("inject", "embedding")) != "embedding"
        subject = sharded.SUBJECTS.get(
            str(getattr(getattr(model, "config", None), "model_type", ""))
        )
        # a subject whose row says so generates with `streams.sample` (one prefill + cached steps)
        loop = subject is not None and subject.cached_loop and streams.own_loop()
        # ... or any model, by setting (a reader that is no `sharded` subject has no row)
        loop = loop or (os.environ.get("WSB_HF_CACHED_LOOP") == "1" and streams.own_loop())

        def shape(layer: int) -> Any:
            q = meta["prompts"][str(layer)]
            return (len(q["ids"]), int(q["slot"]), float(q["norm"])) if by_ids else layer

        lo = 0
        while lo < len(rows):
            layer = cells[rows[lo][0]].layer
            hi = lo
            while (
                hi < len(rows)
                and hi - lo < self.batch
                and shape(cells[rows[hi][0]].layer) == shape(layer)
            ):
                hi += 1
            part = rows[lo:hi]
            p = meta["prompts"][str(layer)]
            ids = torch.tensor([p["ids"]], device=self.device)
            if by_ids:  # each row's own prompt
                each = [meta["prompts"][str(cells[ci].layer)]["ids"] for ci, _ in part]
                prompt_ids = torch.tensor(each, device=self.device)
            with torch.no_grad(), ExitStack() as held:
                # the subject's own attention function for generation, if its row names one
                held.enter_context(streams.generation(model))
                e = embed(ids).repeat(len(part), 1, 1)
                # one vector at one marker, or (a multi-vector lens) one per marker: the cell's
                # own layer is its stored vector, every other one comes from `cell.slots`
                for source, at in p.get("slots") or [[layer, p["slot"]]]:
                    h = torch.stack(
                        [
                            cells[ci].h if int(source) == layer else cells[ci].slots[int(source)]
                            for ci, _ in part
                        ]
                    )
                    h = h.float().to(self.device)
                    vectors = self.slot_vectors(h, int(source), float(p["norm"]))
                    held.enter_context(self.inject(model, e, vectors, int(at)))
                if loop:  # prompts of one length: one prefill, then cached steps
                    warp = (
                        None if plan.greedy else hf_filter(plan.temperature, plan.top_k, plan.top_p)
                    )
                    feed = {"ids": prompt_ids} if by_ids else {"embeds": e}
                    got = streams.sample(
                        model, max_new=plan.max_new, stop=stop, warp=warp, **feed
                    ).tolist()
                elif compacting() and not by_ids:
                    got = generate_compact(model, e, plan, every=compacting(), pad=stop[0])
                else:
                    new = model.generate(
                        **({"input_ids": prompt_ids} if by_ids else {"inputs_embeds": e}),
                        attention_mask=torch.ones(
                            len(part), ids.shape[1], device=self.device, dtype=torch.long
                        ),
                        **kwargs,
                    )
                    got = (new[:, ids.shape[1] :] if by_ids else new).tolist()
            for key, row in zip(part, got, strict=True):
                end = next((i for i, t in enumerate(row) if t in stop), None)
                tokens[key] = row if end is None else row[: end + 1]  # the stop token ends a row
            lo = hi
        ordered = [tokens[(ci, j)] for ci in range(len(cells)) for j in range(k)]
        self.tokens = ordered
        self.checks = token_checks(ordered, meta)
        prefix = list(meta["prefix_ids"])
        dec = self.out_tok.batch_decode([prefix + row for row in ordered], skip_special_tokens=True)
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
        # a comma list names several end tokens (a subject that ends a chat turn with a role
        # marker and never writes end-of-text); the first is the end-of-text token and the pad
        self.stop_ids = []
        for name in [t for t in end_of_text.split(",") if t]:
            eot = self.tok.convert_tokens_to_ids(name)
            if eot is None or eot == getattr(self.tok, "unk_token_id", None):
                raise ValueError(f"{self.model}: the tokenizer has no {name!r} token")
            self.stop_ids.append(int(eot))
        self.tokens: list[list[int]] = []
        self._model: Any = None
        from wsbench.produce import sharded

        subject = sharded.setting(str(self.model)) if self.model.exists() else None
        # one length per batch: `read` then splits the prompts over shards by length
        self.shard_by_length = subject is not None and subject.equal_length

    def decode(self, prompts: Sequence[Sequence[int]]) -> list[str]:
        import torch

        from wsbench.produce import sharded, streams

        if not prompts:
            return []
        if self._model is None:
            self._model = load_model(self.model, self.device)
        model = self._model
        # a subject whose attention ignores the mask (`sharded` `equal_length`): a batch holds
        # prompts of one length only, never a padded row
        subject = sharded.setting(str(self.model))
        equal = subject is not None and subject.equal_length
        loop = equal and subject.cached_loop and streams.own_loop()
        if subject is not None:
            self.device = sharded.input_device(model)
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
            if subject is not None and subject.prefill_square:  # a score per pair of tokens
                step = max(1, min(step, subject.prefill_square // (n * n)))
            part = order[lo : lo + step]
            # no row is padded by more than an eighth of its own length (16 tokens at least)
            limit = n if equal else len(prompts[part[0]]) + max(16, len(prompts[part[0]]) // 8)
            part = [i for i in part if len(prompts[i]) <= limit]
            width = len(prompts[part[-1]])
            rows = [[pad] * (width - len(prompts[i])) + list(prompts[i]) for i in part]
            mask = [[0] * (width - len(prompts[i])) + [1] * len(prompts[i]) for i in part]
            x = torch.tensor(rows, device=self.device)
            if loop:  # prompts of one length: one prefill, then cached steps
                warp = None if self.greedy else hf_filter(1.0, self.top_k, self.top_p)
                with torch.no_grad(), streams.plain(model), streams.generation(model):
                    new = streams.sample(
                        model, x, max_new=self.max_new_tokens, stop=self.stop_ids, warp=warp
                    )
                for i, tokens in zip(part, new.tolist(), strict=True):
                    out[i] = tokens
                lo += len(part)
                continue
            # the unmodified model: no lens adapter, also when one is mounted on a shared model
            with torch.no_grad(), streams.plain(model), streams.generation(model):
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
