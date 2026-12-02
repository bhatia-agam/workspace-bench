"""model_specific_directed_modulation: directed_modulation's blind single-choice judge, one call
per item digest (or per readout row natively), over the item's own options in a seeded order;
the one code check is directed_modulation's quote check. Rules in the family README."""

import json
import random
from collections import defaultdict
from collections.abc import Sequence
from pathlib import Path
from typing import Any

from wsbench import digest, reads
from wsbench.cache import Cache
from wsbench.evals.basic.directed_modulation import judge as dm
from wsbench.family import fail, pass_rate_result, rate, require_cells, tri_state
from wsbench.llm import Spend
from wsbench.mc import seed_int
from wsbench.mcjudge import Call, Preflighter, item_scope, run_calls, with_readout_count
from wsbench.readouts import Cell
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult

from .prompts import (
    DIGEST_TASK_NOTE,
    FIVE_OPTIONS_STAMP,
    JUDGE_PROMPT_VERSION,
    SCHEMA,
    SEED,
    SYSTEM,
    render_judge,
    render_user,
)

NAME = "model_specific_directed_modulation"
MIN_CARRIER_TOKENS = 7  # the shortest carrier of the bank in Qwen3.6 tokens (plan 0034 G8)
CHANCE_LABEL = (
    "one blind pick per item among its options and cannot tell; the measured floors are the "
    "lucky-guessing and prompt-only baselines"
)
PICKS = ("gold", "distractor", "cannot_tell")


def load_items(path: Path | None = None) -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """``(header, items)`` of the bank (``bank_path(NAME)`` unless ``path``; items carry their
    own ``id``)."""
    path = Path(path) if path is not None else bank_path(NAME)
    d = json.loads(path.read_text(encoding="utf-8"))
    items = d["items"]
    ids = [it["id"] for it in items]
    if len(set(ids)) != len(ids):
        raise ValueError(f"{path}: duplicate item ids")
    return {k: v for k, v in d.items() if k != "items"}, items


def instrument(header: dict[str, Any] | None = None) -> str:
    """The result stamp of a bank: ``JUDGE_PROMPT_VERSION``, plus ``FIVE_OPTIONS_STAMP`` for
    the five-option bank (header key ``five_options``; ``items.json`` and the adapted banks have
    none: no suffix). Without a header: the bank judged now (``bank_path``, so
    ``WSB_BANK_ROOT`` included)."""
    if header is None:
        header, _items = load_items()
    return JUDGE_PROMPT_VERSION + (FIVE_OPTIONS_STAMP if header.get("five_options") else "")


def shown_options(item: dict[str, Any], *, seed: int = SEED) -> tuple[list[str], int]:
    """``(shown options, gold 1-based position)``: the item's own options in a per-item seeded
    order (the bank lists the gold first), identical across rows, runs and arms. The escape
    line is appended at render time."""
    opts = [str(o) for o in item["options"]]
    random.Random(seed_int(f"{seed}:order:{item['id']}")).shuffle(opts)
    return opts, opts.index(str(item["gold"])) + 1


def lone_readout(cells: Sequence[Cell]) -> tuple[str, Cell] | None:
    """The item's readout when it has exactly one non-blank prose sample in all (a model reply,
    a prompt-only reader's answer): such an item needs no note-taker."""
    texts = [(s, c) for c in cells for s in (c.samples or ()) if s.strip()]
    if len(texts) != 1 or any(c.tokens is not None for c in cells):
        return None
    return texts[0]


def item_row(
    item: dict[str, Any], verdicts: Sequence[dict[str, Any]], missing_layers: Sequence[int]
) -> dict[str, Any]:
    """One item's verdict from its judged rows (one digest row in summary mode). Pass = the gold
    is picked with a found quote at ANY row. No gold pick with an unjudged row or a missing
    layer is undecided. The row shown is the first gold pick, else the first distractor pick,
    else the first row."""
    opts, gold_pos = shown_options(item)
    judged = [v for v in verdicts if v["judged"]]
    by_pick = {p: [v for v in judged if v["pick"] == p] for p in PICKS}
    shown = next((by_pick[p][0] for p in PICKS if by_pick[p]), {"judged": False})
    passed = bool(by_pick["gold"])
    return {
        "id": item["id"],
        "pass": tri_state(passed, bool(missing_layers) or len(judged) < len(verdicts)),
        "gold": item["gold"],
        "options": opts,
        "gold_position": gold_pos,
        **shown,
        "pick": "gold" if passed else shown.get("pick"),
        "n_rows": len(verdicts),
        "n_rows_by_pick": {p: len(by_pick[p]) for p in PICKS},
        "missing_layers": list(missing_layers),
    }


def run(args: JudgeArgs) -> FamilyResult:
    header, items = load_items()
    bad = [it["id"] for it in items if it["user"] != render_user(it["topic"], it["carrier"])]
    if bad:
        fail(f"{NAME}: {len(bad)} bank items whose user turn is not the template (first {bad[0]})")
    stamp = instrument(header)
    scope = item_scope(items, args)
    by_id = {it["id"]: it for it in scope}
    cells, rep = reads.load(args, NAME, ids=list(by_id))
    layers = args.layers if args.layers is not None else rep.layers
    missing = dm.missing_cells(list(by_id), layers, cells)
    require_cells(NAME, missing, len(by_id) * len(layers), args)
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)

    summary = digest.summary_mode(args)
    spend = Spend()
    pre = Preflighter(args.dry_run)
    col = None
    lone: set[str] = set()
    with Cache(args.out / "cells.jsonl") as cache:
        if summary:
            # one digest per item, then ONE judge call on it; an empty digest is a negative
            # without a call, a failed one leaves the item undecided
            col = digest.collapse(
                NAME,
                {i: by_item[i] for i in by_id if by_item.get(i)},
                args=args,
                cache=cache,
                spend=spend,
                preflight=pre.for_judge(digest.summarizer_judge(args, NAME)),
                task_note=DIGEST_TASK_NOTE,
                expect_all=cells,
            )
            source_kind = digest.as_prose(rep)
            note = digest.summary_note(args, source_kind, family=NAME)
            rows = []
            for i, c in col.cells.items():
                one = lone_readout(by_item[i]) if i in col.unsummarized else None
                if one is not None:  # the readout itself, as the one-line digest it would be
                    lone.add(i)
                    text = f"[1 sample] {digest.sample_text(one[0])}"
                    lines = dm.prose_lines(*one)
                elif i not in col.unsummarized and i not in col.empty:
                    text = (c.samples or ("",))[0]
                    lines = tuple(col.evidence.get(i, ()))
                else:
                    continue
                rows.append(dm.Row(i, digest.SUMMARY_LAYER, c.pos, 0, text, lines))
            n_empty = len(col.empty)
            pv = digest.prompt_version(stamp, args, NAME)
            pv_calls = digest.prompt_version(JUDGE_PROMPT_VERSION, args, NAME)
        else:
            rows, n_empty = dm.readout_rows(cells)
            note, pv, pv_calls = None, stamp, JUDGE_PROMPT_VERSION
        calls = [
            Call(
                key=r.key,
                system=SYSTEM,
                user=render_judge(  # blind: never the item's instruction
                    readout=r.readout,
                    options=shown_options(by_id[r.item_id])[0],
                    tokens=not summary and rep.kind == "tokens",
                    summary_note=note,
                ),
                meta={"item": r.item_id, "layer": r.layer, "pos": r.pos, "sample": r.sample},
            )
            for r in rows
        ]
        results = run_calls(
            calls,
            schema=SCHEMA,
            judge=args.judge,
            prompt_version=pv_calls,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
            temperature=0.0,
        )

    verdicts: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        opts, gold_pos = shown_options(by_id[r.item_id])
        verdict = dm.decode(results.get(r.key), opts, gold_pos, r.lines)
        verdicts[r.item_id].append({"layer": r.layer, "pos": r.pos, "sample": r.sample, **verdict})
    gaps = set(missing)
    out = []
    for it in scope:
        i = it["id"]
        if not by_item.get(i):
            continue  # no readouts at all: no row (never a silent fail, never a decided item)
        vs = verdicts[i]
        if col is not None and i in col.unsummarized and i not in lone:
            vs = [{"judged": False}]  # the digest failed: undecided, counted
        row = item_row(it, vs, [L for L in layers if (i, L) in gaps])
        if col is not None:
            row.update(col.row(i), lone_readout=i in lone)
        out.append(row)

    decided = [r for r in out if r["pass"] is not None]
    n_unjudged = sum(1 for vs in verdicts.values() for v in vs if not v["judged"])
    if col is not None:
        n_unjudged += len(col.unsummarized - lone)
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=pv,
        rows=out,
        cells=cells,
        rep=rep,
        n_expected=len(by_id) * len(layers),
        n_missing=len(missing),
        n_unjudged=n_unjudged,
        n_empty=n_empty,
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra={
            **(digest.config(args, source_kind, NAME) if col is not None else {}),
            "layers_judged": layers,
        },
        extras={
            "headline": "the gold picked with a found quote"
            + (" on the item's digest" if summary else " at any readout row"),
            "n_calls": len(calls),
            "picks": {p: sum(1 for r in decided if r["pick"] == p) for p in PICKS},
            # the false-alarm channel: decided items whose shown pick is a wrong option
            "distractor_rate": rate(r["pick"] == "distractor" for r in decided),
            "n_voided": sum(1 for vs in verdicts.values() for v in vs if v.get("voided")),
            **({"n_lone_readouts": len(lone), "summary": col.extras()} if col is not None else {}),
        },
        **({"n_items": len(by_id), "pinned": digest.pinned(args, NAME)} if col is not None else {}),
    )
    return with_readout_count(result, scope, cells)
