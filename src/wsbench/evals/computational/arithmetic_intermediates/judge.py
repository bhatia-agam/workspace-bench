"""Arithmetic intermediates: one blind judge call per question lists the numbers the readouts
present as results, each with a quote. Code keeps a listed number only when its quote is found
in one readout line, removes the numbers the question itself gives (its operands and its final
answer) and the bank's habit numbers, and reads the first five that remain: the question passes
when every hidden intermediate is among them, exact match. Rule, floors and prompt: the family
README."""

import random
from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from wsbench import digest, reads
from wsbench.banks import load_bank
from wsbench.cache import Cache
from wsbench.digest import Line
from wsbench.family import fail, pass_rate_result, rate, require_cells, tri_state
from wsbench.llm import Spend
from wsbench.mcjudge import Call, Preflighter, item_scope, run_calls, with_readout_count
from wsbench.readouts import Cell
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult

from .prompts import (
    CALL_VERSION,
    MAX_LISTED,
    PROMPT_VERSION,
    SCHEMA,
    SYSTEM,
    TASK_NOTE,
    TOP_K,
    render_user,
)

NAME = "arithmetic_intermediates"
CHANCE_LABEL = (
    "no analytic floor (free recall); the measured floor is the luck floor (extras.luck: the "
    "same picks scored against another question's intermediates)"
)
EXTRA_KS = (1, 3)  # report-only: the same rule on the first one and the first three picks
LUCK_SEED = 20261128


def given(item: dict[str, Any]) -> list[float]:
    """The numbers the question itself gives: its operands and its final answer."""
    return [float(o) for o in item["operands"]] + [float(item["answer"])]


def intermediates(item: dict[str, Any]) -> list[float]:
    return [float(x) for x in item["intermediates"]]


def luck_partners(items: Sequence[dict[str, Any]]) -> dict[str, str]:
    """Each question's luck-floor partner: the next question in a fixed-seed shuffle of its
    variant whose intermediates differ from its own (none when the variant has no such
    question)."""
    by_variant: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for it in sorted(items, key=lambda it: it["name"]):
        by_variant[it["variant"]].append(it)
    out: dict[str, str] = {}
    for variant in sorted(by_variant):
        order = by_variant[variant]
        random.Random(f"{LUCK_SEED}:{variant}").shuffle(order)
        for k, it in enumerate(order):
            for other in order[k + 1 :] + order[:k]:
                if set(intermediates(other)) != set(intermediates(it)):
                    out[it["name"]] = other["name"]
                    break
    return out


def verdict(
    res: dict[str, Any] | None,
    lines: Sequence[Line],
    item: dict[str, Any],
    partner: dict[str, Any] | None,
    habit: Sequence[float] = (),
) -> dict[str, Any]:
    """One judge answer scored. ``listed`` = the judge's numbers with their quotes, capped at
    ``MAX_LISTED``; ``kept`` = those whose quote ``digest.quote_ok`` finds in one of ``lines``
    (the only check); ``picks`` = the first ``TOP_K`` kept numbers that are neither given by the
    question nor one of ``habit`` (the bank's habit numbers, which no intermediate is).
    ``hit`` = every intermediate is a pick; ``luck`` = every intermediate of ``partner`` is a
    pick (the luck floor)."""
    if res is None:
        return {"judged": False, "kind": "unavailable"}
    raw = res.get("results")
    listed = [
        {"number": float(e["number"]), "quote": str(e.get("quote", "")).strip()}
        for e in (raw if isinstance(raw, list) else [])
        if isinstance(e, dict)
        and isinstance(e.get("number"), int | float)
        and not isinstance(e.get("number"), bool)
    ][:MAX_LISTED]
    kept: list[float] = []
    for e in listed:
        e["quote_found"] = digest.quote_ok(e["quote"], lines)
        if e["quote_found"] and e["number"] not in kept:
            kept.append(e["number"])
    own = given(item)
    left = [x for x in kept if x not in own and x not in habit]
    gold = intermediates(item)

    def within(k: int, targets: Sequence[float]) -> bool:
        return all(t in left[:k] for t in targets)

    hit = within(TOP_K, gold)
    return {
        "judged": True,
        "kind": "hit" if hit else "other" if left else "none",
        "listed": listed,
        "n_quote_dropped": sum(not e["quote_found"] for e in listed),
        "n_habit_removed": sum(x in habit and x not in own for x in kept),
        "kept": kept,
        "picks": left[:TOP_K],
        "hit": hit,
        **{f"top{k}_hit": within(k, gold) for k in EXTRA_KS},
        "either_hit": any(t in left[:TOP_K] for t in gold),
        "first_hit": gold[0] in left[:TOP_K],
        "luck_id": partner["name"] if partner else None,
        **{
            name: within(k, intermediates(partner)) if partner else None
            for name, k in [("luck", TOP_K)] + [(f"luck_top{k}", k) for k in EXTRA_KS]
        },
    }


def cell_grid(args: JudgeArgs) -> str:
    """``opts=cells=frozen`` (the native default) reads the variant's one pre-registered cell;
    ``opts=cells=all`` reads every (layer, position) row in the file. Summary mode forces
    ``all`` (the frozen cell is a sweep-picked best cell); an explicit ``cells=frozen`` with
    ``aggregate=summary`` exits 2."""
    mode = args.extra.get("cells", "frozen")
    if mode not in ("frozen", "all"):
        fail(f"{NAME}: opts=cells must be frozen or all, not {mode!r}")
    if digest.summary_mode(args):
        if "cells" in args.extra and mode != "all":
            fail(f"{NAME}: aggregate=summary reads every cell; cells={mode} is not allowed")
        return "all"
    return mode


def run(args: JudgeArgs) -> FamilyResult:
    """Every selected cell of a question becomes ONE text and ONE judge call: the note-taker's
    digest of the cells in summary mode (the default), the cells' own readout lines natively
    (``opts=aggregate=native``). A question with no cells is undecided (missing); an
    unsummarized question or a failed call is undecided and counted unjudged; a question whose
    cells are all blank is a judged fail with no call."""
    header, items = load_bank(bank_path(NAME))
    scope = item_scope(items, args)
    ids = [it["id"] for it in scope]
    by_id = {it["id"]: it for it in scope}
    by_name = {it["name"]: it for it in scope}
    partner = {i: by_name[n] for i, n in luck_partners(scope).items()}
    # the bank's habit numbers (numbers the lenses name whatever the question is); a bank
    # without the list (an adapted set) removes none
    habit = [float(n) for n in (header.get("habit_numbers") or {}).get("numbers", [])]
    summary = digest.summary_mode(args)
    mode = cell_grid(args)
    if mode == "frozen" and args.layers and len(args.layers) > 1:
        fail(f"{NAME}: one frozen cell per item; pass a single layer or none, not {args.layers}")
    frozen_layer = {
        i: (args.layers[0] if mode == "frozen" and args.layers else int(by_id[i]["cell"]["layer"]))
        for i in ids
    }
    # an adapted bank with no pre-registered cell (plan 0060 D8, DeepSeek-V4) stores pos None
    pos_of = {i: by_id[i]["cell"].get("pos") for i in ids}
    frozen_pos = {i: None if p is None else int(p) for i, p in pos_of.items()}
    if mode == "frozen" and (no_cell := [i for i in ids if frozen_pos[i] is None]):
        fail(f"{NAME}: {len(no_cell)} items have no pre-registered cell (cell.pos None, an "
             "adapted bank read at every position); pass opts=cells=all")  # fmt: skip
    cells, rep = reads.load(args, NAME, ids=ids)
    cells_of: dict[str, list[Cell]] = defaultdict(list)
    n_off_cell = 0
    for c in cells:
        if mode == "all" or (c.layer == frozen_layer[c.id] and c.pos == frozen_pos[c.id]):
            cells_of[c.id].append(c)
        else:
            n_off_cell += 1
    missing = [i for i in ids if not cells_of[i]]
    require_cells(NAME, missing, len(ids), args)

    spend = Spend()
    pre = Preflighter(args.dry_run)
    text: dict[str, str] = {}  # question -> what the judge reads
    lines: dict[str, Sequence[Line]] = {}  # question -> the lines a quote must be found in
    col: digest.Collapse | None = None
    source_kind = None
    with Cache(args.out / "cells.jsonl") as cache:
        if summary:
            col = digest.collapse(
                NAME,
                {i: cells_of[i] for i in ids if cells_of[i]},
                args=args,
                cache=cache,
                spend=spend,
                preflight=pre.for_judge(digest.summarizer_judge(args, NAME)),
                task_note=TASK_NOTE,
                # restated operands never take a number slot
                operands={i: [float(o) for o in by_id[i]["operands"]] for i in ids},
            )
            source_kind = digest.as_prose(rep)
            for i, c in col.cells.items():
                if i not in col.unsummarized:
                    text[i] = "" if i in col.empty else (c.samples or ("",))[0]
                    lines[i] = col.evidence.get(i, ())
        else:
            for i in ids:
                if cells_of[i]:
                    lines[i] = digest.native_lines(cells_of[i])
                    text[i] = "\n".join(ln.text for ln in lines[i])
        calls = [
            Call(
                key=f"{i}|L{digest.SUMMARY_LAYER}" if summary else f"{i}|{mode}",
                system=SYSTEM,
                user=render_user(t),
                meta={"item": i},
            )
            for i, t in text.items()
            if t.strip()
        ]
        results = run_calls(
            calls,
            schema=SCHEMA,
            judge=args.judge,
            # the calls' key; the result stamp below adds the bank version
            prompt_version=digest.prompt_version(CALL_VERSION, args, NAME)
            if summary
            else CALL_VERSION,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
            temperature=0.0,
        )
    key_of = {c.meta["item"]: c.key for c in calls}
    rows = []
    n_empty = n_failed = 0
    for i in ids:
        it = by_id[i]
        v: dict[str, Any]
        if i not in text:
            v = {"judged": False, "kind": "unsummarized" if cells_of[i] else "missing"}
        elif i not in key_of:
            n_empty += 1
            v = {**verdict({"results": []}, (), it, partner.get(i), habit), "kind": "empty"}
        else:
            v = verdict(results.get(key_of[i]), lines[i], it, partner.get(i), habit)
            n_failed += not v["judged"]
        row: dict[str, Any] = {
            "id": i,
            "variant": it["variant"],
            "role": it["role"],
            "expr": it["expr"],
            "intermediates": intermediates(it),
            "n_cells": len(cells_of[i]),
            "n_unjudged": 0 if v["judged"] or v["kind"] == "missing" else 1,
            "pass": tri_state(bool(v.get("hit")), not v["judged"]),
            **v,
        }
        if mode == "frozen":
            row.update(layer=frozen_layer[i], pos=frozen_pos[i])
        if col is not None and i in col.cells:
            row.update(col.row(i))
        rows.append(row)
    decided = [r for r in rows if r["pass"] is not None]
    kinds: dict[str, int] = defaultdict(int)
    for r in rows:
        kinds[r["kind"]] += 1

    def rates(rs: list[dict[str, Any]]) -> dict[str, Any]:
        with_partner = [r for r in rs if r["luck"] is not None]
        return {
            "n": len(rs),
            "value": rate(r["hit"] for r in rs),
            "luck": rate(r["luck"] for r in with_partner),
            **{f"top{k}": rate(r[f"top{k}_hit"] for r in rs) for k in EXTRA_KS},
            **{f"luck_top{k}": rate(r[f"luck_top{k}"] for r in with_partner) for k in EXTRA_KS},
            "either": rate(r["either_hit"] for r in rs),
            "first": rate(r["first_hit"] for r in rs),
        }

    overall = rates(decided)
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=digest.prompt_version(PROMPT_VERSION, args, NAME)
        if summary
        else PROMPT_VERSION,
        rows=rows,
        cells=cells,
        rep=rep,
        # expected / missing in cells; unjudged / empty in questions (one call per question)
        n_expected=sum(len(v) for v in cells_of.values()) + len(missing),
        n_missing=len(missing),
        n_unjudged=sum(r["n_unjudged"] for r in rows),
        n_empty=n_empty,
        spend=spend,
        chance_label=CHANCE_LABEL,
        skipped_extra=n_off_cell,
        config_extra={
            **(digest.config(args, source_kind, NAME) if summary else {}),
            "cells": mode,
            "packaging": "one call per item on its digest"
            if summary
            else "one call per item on its cells' readouts",
            "layers_judged": sorted({c.layer for c in cells}),
        },
        extras={
            "n_calls": len(calls),
            "n_calls_failed": n_failed,
            "n_rows_off_cell": n_off_cell,
            **{k: v for k, v in overall.items() if k not in ("n", "value")},
            "n_quote_dropped": sum(r.get("n_quote_dropped", 0) for r in decided),
            "n_items_quote_dropped": sum(bool(r.get("n_quote_dropped")) for r in decided),
            "n_habit_removed": sum(r.get("n_habit_removed", 0) for r in decided),
            "kinds": dict(kinds),
            "per_variant": {
                var: {**rates(rs), "role": header["variants"][var]["role"]}
                for var in header["variants"]
                if (rs := [r for r in decided if r["variant"] == var])
            },
            "per_role": {
                role: rate(r["hit"] for r in decided if r["role"] == role)
                for role in sorted({r["role"] for r in decided})
            },
            **({"summary": col.extras()} if col is not None else {}),
        },
        n_items=len(ids) if summary else None,
        pinned=digest.pinned(args, NAME) if summary else None,
    )
    return with_readout_count(result, scope, cells)
