"""association (bank v2, plan 0039; judge of plan 0123): one 8-way MC (+ cannot tell) per item
over a digest of every read cell (summary mode, the default) or per (item, layer) (native,
``opts=aggregate=native``, the ATI gate instrument). The judge is asked once, and reads the
note-taker's digest as it is: no line is added with knowledge of the options.

An item passes when the judge picks the gold and its quote is found in a readout line
(``digest.quote_ok``, the one deterministic check). A gold pick whose quote is not found is
re-asked once (key ``<key>|retry1``) for the quote only: the option stays the first answer's.
A second miss is ``gold_unverified`` (fail); a failed call is undecided."""

from collections import defaultdict
from collections.abc import Sequence
from typing import Any

from wsbench import digest, mc, reads, registry
from wsbench.banks import load_bank
from wsbench.cache import Cache
from wsbench.family import fail, pass_rate_result, require_cells, tri_state
from wsbench.llm import Spend
from wsbench.mcjudge import (
    Call,
    Preflighter,
    choice_of,
    item_scope,
    layer_pick_columns,
    quote_of,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import prompts
from .prompts import ASSOC_SEED, CALL_VERSION, CHANCE, PROMPT_VERSION

FAMILY = "association"
CHANCE_LABEL = "1/8: a forced guess among the 8 substantive options (cannot tell excluded)"


def load_items() -> list[dict[str, Any]]:
    """The registered bank (``registry.bank_path``). Every item needs its ``mc`` block: an
    adapted bank authored before bank v2 fails loudly instead of being judged without options."""
    _header, items = load_bank(registry.bank_path(FAMILY))
    bad = [it["id"] for it in items if not isinstance(it.get("mc"), dict)]
    if bad:
        fail(
            f"association: {len(bad)} item(s) have no mc options (e.g. {bad[:3]}); re-adapt: "
            "no mc options (bank v2 needs mc.gold / mc.aliases / mc.distractors)"
        )
    return items


def build_options(it: dict[str, Any]) -> tuple[list[str], int]:
    """(shown options incl. cannot tell LAST, gold 1-based position). The substantive options are
    shuffled with the item's seed first; the escape is appended by ``mc.options_with_cannot``."""
    m = it["mc"]
    opts = list(dict.fromkeys([m["gold"], *m["distractors"]]))
    shown = mc.options_with_cannot(mc.seeded_shuffle(opts, f"{ASSOC_SEED}:{it['id']}"))
    return shown, shown.index(m["gold"]) + 1


# ---------------------------------------------------------------- calls


def _render_blocks(lines: Sequence[digest.Line]) -> str:
    by: dict[str, list[str]] = defaultdict(list)
    order: list[str] = []
    for ln in lines:
        if ln.where not in by:
            order.append(ln.where)
        by[ln.where].append(ln.text)
    return "\n\n".join(w + "\n" + "\n".join(f"- {t}" for t in by[w]) for w in order)


class Unit:
    """One judged unit: an item's digest (summary) or one (item, layer) (native)."""

    def __init__(
        self,
        key: str,
        it: dict[str, Any],
        system: str,
        user: str,
        lines: Sequence[digest.Line],
        layer: int,
    ):
        self.key = key
        self.it = it
        self.system = system
        self.user = user
        self.lines = list(lines)
        self.layer = layer
        self.shown, self.gold_pos = build_options(it)

    def call(self, key: str | None = None, user: str | None = None) -> Call:
        return Call(
            key or self.key,
            self.system,
            user or self.user,
            {"id": self.it["id"], "gold_pos": self.gold_pos, "n_shown": len(self.shown)},
        )


def _run(
    calls: list[Call], *, args: JudgeArgs, pv: str, cache: Cache, spend: Spend, pre: Preflighter
) -> dict[str, dict | None]:
    if not calls:
        return {}
    return run_calls(
        calls,
        schema=prompts.SCHEMA,
        judge=args.judge,
        prompt_version=pv,
        cache=cache,
        spend=spend,
        concurrency=args.concurrency,
        rpm=args.rpm,
        dry_run=args.dry_run,
        preflight=pre.for_judge(args.judge),
    )


def judge_units(
    units: list[Unit], *, args: JudgeArgs, pv: str, cache: Cache, spend: Spend, pre: Preflighter
) -> dict[str, dict[str, Any]]:
    """key -> the unit's verdict (``pick``, ``outcome``, ``pass`` tri-state, quote fields). One
    MC call per unit, then one re-ask of each gold pick whose quote is in no readout line; the
    re-ask may change the quote, never the option."""
    first = _run([u.call() for u in units], args=args, pv=pv, cache=cache, spend=spend, pre=pre)
    if args.dry_run:
        return {}

    def picked(u: Unit) -> str:
        r = first.get(u.key)
        return mc.classify(choice_of(r), u.gold_pos, len(u.shown)) if r is not None else "api_fail"

    retry = [
        u
        for u in units
        if picked(u) == "gold" and not digest.quote_ok(quote_of(first.get(u.key)), u.lines)
    ]
    retried = _run(
        [u.call(f"{u.key}|retry1", prompts.render_retry(u.user)) for u in retry],
        args=args, pv=pv, cache=cache, spend=spend, pre=pre,
    )  # fmt: skip
    again = {u.key for u in retry}
    out: dict[str, dict[str, Any]] = {}
    for u in units:
        r = first.get(u.key)
        pick = picked(u)
        quote = quote_of(r)
        failed = "mc" if r is None else ""
        if u.key in again:
            r2 = retried.get(f"{u.key}|retry1")
            if r2 is None:
                pick, failed = "api_fail", "retry"
            else:
                quote = quote_of(r2)
        ok = digest.quote_ok(quote, u.lines)
        outcome = pick if pick != "gold" else ("gold" if ok else "gold_unverified")
        out[u.key] = {
            "choice": choice_of(r),
            "gold_pos": u.gold_pos,
            "pick": pick,
            "quote": quote,
            "quote_ok": ok,
            "retried": u.key in again,
            "failed_stage": failed,
            "outcome": outcome,
            "pass": None if pick == "api_fail" else outcome == "gold",
        }
    return out


def gate_extras(verdicts: Sequence[dict[str, Any]]) -> dict[str, Any]:
    outcomes = [v["outcome"] for v in verdicts]
    return {
        "n_gold": outcomes.count("gold"),
        "n_gold_unverified": outcomes.count("gold_unverified"),
        "n_retried": sum(1 for v in verdicts if v.get("retried")),
        "n_distractor": outcomes.count("distractor"),
        "n_cannot_tell": outcomes.count("cannot_tell"),
    }


def summary_note(args: JudgeArgs, source_kind: str | None) -> str:
    """The judge-side note of a digest, plus the family's token note for token readouts."""
    note = digest.summary_note(args, None, FAMILY)
    return note + "\n" + prompts.TOKEN_NOTE if source_kind == "tokens" else note


# ---------------------------------------------------------------- run


def run(args: JudgeArgs) -> FamilyResult:
    items = load_items()
    scope = item_scope(items, args)
    ids = [it["id"] for it in scope]
    cells, rep = reads.load(args, FAMILY, ids=ids)
    layers = args.layers if args.layers is not None else rep.layers
    groups: dict[tuple[str, int], list[Cell]] = defaultdict(list)
    for c in cells:
        groups[(c.id, c.layer)].append(c)
    prompt_only = reads.is_prompt_only(rep.reader)
    expected = [(i, layer) for i in ids for layer in layers]
    missing = [] if prompt_only else [k for k in expected if k not in groups]
    require_cells(FAMILY, missing, len(expected), args)
    if digest.summary_mode(args):
        return _run_summary(args, scope, ids, cells, rep, len(expected), missing)
    return _run_native(args, scope, ids, cells, rep, layers, groups, missing)


def _run_summary(
    args: JudgeArgs,
    scope: list[dict[str, Any]],
    ids: list[str],
    cells: list[Cell],
    rep: Any,
    n_expected: int,
    missing: list[tuple[str, int]],
) -> FamilyResult:
    """Every loaded cell of an item (all read positions x all requested layers) -> one digest
    (``expect_all``: none may be dropped) -> one MC call -> the quote check."""
    spec = registry.FAMILIES.get(FAMILY)
    task_note = spec.task_note if spec is not None else prompts.DIGEST_TASK_NOTE
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)
    partial = {i for i, _layer in missing}
    pv = digest.prompt_version(CALL_VERSION, args, FAMILY)  # the calls; the stamp adds the gate
    spend = Spend()
    pre = Preflighter(args.dry_run)
    item_of = {it["id"]: it for it in scope}
    with Cache(args.out / "cells.jsonl") as cache:
        present = {i: by_item[i] for i in ids if by_item.get(i)}
        col = digest.collapse(
            FAMILY,
            present,
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args, FAMILY)),
            task_note=task_note,
            expect_all=[c for c in cells if c.id in present],
        )
        source_kind = digest.as_prose(rep)
        note = summary_note(args, source_kind)
        units = []
        for i in present:
            if i in col.unsummarized or i in col.empty:
                continue
            shown, _g = build_options(item_of[i])
            text = (col.cells[i].samples or ("",))[0]
            units.append(
                Unit(
                    f"{i}|L{digest.SUMMARY_LAYER}",
                    item_of[i],
                    prompts.SYSTEM_SUMMARY,
                    prompts.render_summary(note, text, shown),
                    col.evidence.get(i, ()),
                    digest.SUMMARY_LAYER,
                )
            )
        verdicts = judge_units(units, args=args, pv=pv, cache=cache, spend=spend, pre=pre)
    rows: list[dict[str, Any]] = []
    for i in ids:
        it = item_of[i]
        shown, gold_pos = build_options(it)
        row: dict[str, Any] = {"id": i, "gold": it["mc"]["gold"], "gold_pos": gold_pos}
        if i not in present:
            row.update(pick="missing", outcome="missing", **{"pass": None})
        elif i in col.empty:
            row.update(pick="empty", outcome="empty", **{"pass": False})
        elif i in col.unsummarized:
            row.update(pick="unsummarized", outcome="unsummarized")
            row["pass"] = None
        else:
            v = verdicts.get(f"{i}|L{digest.SUMMARY_LAYER}")
            if v is None:  # dry run
                row.update(pick="unjudged", outcome="unjudged", **{"pass": None})
            else:
                row.update(v)
                if i in partial and row["pass"] is False:
                    row["pass"] = None  # a missing layer leaves a non-pass undecided
        if i in col.cells:
            row.update(col.row(i))
        rows.append(row)
    judged = list(verdicts.values())
    n_api = sum(1 for v in judged if v["outcome"] == "api_fail")
    extras = {
        **gate_extras(judged),
        "n_calls": len(units),
        "summary": col.extras(),
        "n_readouts_in": col.diag.get("n_readouts_in", 0),
        "n_readouts_bundled": col.diag.get("n_readouts_bundled", 0),
    }
    result = pass_rate_result(
        name=FAMILY,
        args=args,
        prompt_version=digest.prompt_version(PROMPT_VERSION, args, FAMILY),
        rows=rows,
        cells=cells,
        rep=rep,
        n_expected=n_expected,
        n_missing=len(missing),
        n_unjudged=len(col.unsummarized) + n_api,
        n_empty=len(col.empty),
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra={**digest.config(args, source_kind, FAMILY), "layers_judged": args.layers},
        extras=extras,
        n_items=len(ids),
        pinned=digest.pinned(args, FAMILY),
    )
    result.chance = CHANCE
    return with_readout_count(result, scope, cells)


def _run_native(
    args: JudgeArgs,
    scope: list[dict[str, Any]],
    ids: list[str],
    cells: list[Cell],
    rep: Any,
    layers: list[int],
    groups: dict[tuple[str, int], list[Cell]],
    missing: list[tuple[str, int]],
) -> FamilyResult:
    """One MC call per (item, layer) over every position at that layer; the item passes if any
    layer passes (the ATI rule). ``layer_pick_columns`` beside the number."""
    pv = CALL_VERSION
    note = prompts.TOKEN_NOTE if rep.kind == "tokens" else prompts.NATIVE_NOTE_PROSE
    item_of = {it["id"]: it for it in scope}
    spend = Spend()
    pre = Preflighter(args.dry_run)
    units: list[Unit] = []
    n_empty = 0
    for i in ids:
        for layer in layers:
            cs = groups.get((i, layer))
            if not cs:
                continue
            lines = digest.native_lines(cs)
            if not lines:
                n_empty += 1
                continue
            shown, _g = build_options(item_of[i])
            units.append(
                Unit(
                    f"{i}|L{layer}",
                    item_of[i],
                    prompts.SYSTEM_NATIVE,
                    prompts.render_native(note, _render_blocks(lines), shown),
                    lines,
                    layer,
                )
            )
    with Cache(args.out / "cells.jsonl") as cache:
        verdicts = judge_units(units, args=args, pv=pv, cache=cache, spend=spend, pre=pre)
    rows: list[dict[str, Any]] = []
    for i in ids:
        it = item_of[i]
        _shown, gold_pos = build_options(it)
        per: dict[str, dict[str, Any]] = {}
        passed = undecided = False
        n_missing = 0
        for layer in layers:
            v = verdicts.get(f"{i}|L{layer}")
            if (i, layer) not in groups:
                n_missing += 1
                continue
            if v is None:  # an all-blank cell (counted in n_empty) or a dry run
                undecided = undecided or args.dry_run
                continue
            per[str(layer)] = v
            passed = passed or v["pass"] is True
            undecided = undecided or v["pass"] is None
        passing = [int(L) for L, v in per.items() if v["pass"]]
        rows.append(
            {
                "id": i,
                "gold": it["mc"]["gold"],
                "gold_pos": gold_pos,
                "pass": tri_state(passed, undecided or n_missing > 0 or not per),
                "earliest_layer": min(passing) if passing else None,
                "n_missing": n_missing,
                "layers": per,
            }
        )
    judged = list(verdicts.values())
    n_api = sum(1 for v in judged if v["outcome"] == "api_fail")
    extras = {
        **gate_extras(judged),
        **layer_pick_columns(rows),
        "n_calls": len(units),
    }
    result = pass_rate_result(
        name=FAMILY,
        args=args,
        prompt_version=PROMPT_VERSION,
        rows=rows,
        cells=cells,
        rep=rep,
        n_expected=len(ids) * len(layers),
        n_missing=len(missing),
        n_unjudged=n_api,
        n_empty=n_empty,
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra={"layers_judged": layers},
        extras=extras,
    )
    result.chance = CHANCE
    return with_readout_count(result, scope, cells)
