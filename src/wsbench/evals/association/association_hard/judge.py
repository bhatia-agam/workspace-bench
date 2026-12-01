"""association_hard (plan 0108; judge of plan 0123): one 8-way MC (+ cannot tell) per item over
a digest of every read cell (summary mode, the default), or one MC per (item, layer) (native).
The judge is asked once, and reads the note-taker's digest as it is: no line is added with
knowledge of the options. Options are frozen in the bank and shown in bank order.

An item passes when the judge picks the gold and its quote is found in a readout line
(``digest.quote_ok``, the one deterministic check). A gold pick whose quote is not found is
re-asked once (key ``<key>|retry1``) for the quote only: the option stays the first answer's.
A second miss is ``gold_unverified`` (fail); a failed call is undecided."""

from collections import defaultdict
from collections.abc import Mapping, Sequence
from typing import Any

from wsbench import digest, mc, reads, registry
from wsbench.banks import load_bank
from wsbench.cache import Cache
from wsbench.family import fail, pass_rate_result, rate, require_cells, tri_state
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
from wsbench.multitoken.family import merge_forms
from wsbench.readouts import Cell
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import bank as bk
from . import prompts
from .prompts import CALL_VERSION, CHANCE, GATE_VERSION

FAMILY = "association_hard"
CHANCE_LABEL = (
    "1/8: a forced guess among the 8 substantive options (cannot tell excluded); 1/6 on the "
    "complex kinds for a reader who never picks a bare head"
)


def load_items() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """``(header, items)`` of the registered bank (``registry.bank_path``); fails closed when
    the bank does not pass its own checks."""
    header, items = load_bank(registry.bank_path(FAMILY))
    findings = bk.validate(header, items)
    if findings:
        shown = "\n  ".join(findings[:10])
        more = f"\n  ... and {len(findings) - 10} more" if len(findings) > 10 else ""
        fail(f"{FAMILY}: the bank fails its own checks ({len(findings)}):\n  {shown}{more}")
    return header, items


def instrument(header: Mapping[str, Any]) -> str:
    """The result stamp of a bank: the call version, the gate version and ``+bank-v<N>`` for
    bank v<N> >= 2 (``PROMPT_VERSION`` for the registered bank)."""
    version = int(header.get("version", 1))
    stamp = f"{CALL_VERSION}+{GATE_VERSION}"
    return stamp + (f"+bank-v{version}" if version >= 2 else "")


def shown_options(it: Mapping[str, Any]) -> tuple[list[str], int]:
    """(the options as shown: bank order, cannot tell LAST; the gold's 1-based position)."""
    return mc.options_with_cannot(it["mc"]["options"]), int(it["mc"]["gold_position"])


def concepts(items: Sequence[Mapping[str, Any]]) -> list[list[str]]:
    """The concepts of ``items``, one entry (its forms) each: every item's gold with its
    accepted forms and every distractor with its own; entries that share a form are one
    concept. The builder freezes this list into the bank header (``concepts``); the bank's own
    checks compare the two. The judge does not read it."""
    raw: list[list[str]] = []
    for it in items:
        raw.append(bk.gold_forms(it))
        raw += [bk.distractor_forms(it, d) for d in it["mc"]["distractors"]]
    return merge_forms(raw)


# ---------------------------------------------------------------- calls


def _render_blocks(lines: Sequence[digest.Line]) -> str:
    by: dict[str, list[str]] = defaultdict(list)
    for ln in lines:
        by[ln.where].append(ln.text)
    return "\n\n".join(w + "\n" + "\n".join(f"- {t}" for t in ts) for w, ts in by.items())


class Unit:
    """One MC question: an item's digest (summary), or one (item, layer) (native)."""

    def __init__(
        self, key: str, it: Mapping[str, Any], system: str, user: str, lines: Sequence[digest.Line]
    ):
        self.key = key
        self.it = it
        self.system = system
        self.user = user
        self.lines = list(lines)
        self.shown, self.gold_pos = shown_options(it)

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


def role_of(it: Mapping[str, Any], option: str | None) -> str:
    """What a picked option is for its item: ``gold`` | ``bare_head`` | ``sibling`` (another
    cell of the gold's grid) | ``other`` (any other distractor) | ``none`` (no option picked)."""
    m = it["mc"]
    if option is None:
        return "none"
    if option == m["gold"]:
        return "gold"
    grid = m.get("grid")
    if grid and option in grid["heads"]:
        return "bare_head"
    return "sibling" if grid and option in grid["cells"] else "other"


def judge_units(
    units: list[Unit], *, args: JudgeArgs, pv: str, cache: Cache, spend: Spend, pre: Preflighter
) -> dict[str, dict[str, Any]]:
    """key -> the unit's verdict (``pick``, ``picked``, ``role``, ``outcome``, tri-state
    ``pass``, quote fields). One MC call per unit, then one re-ask of each gold pick whose quote
    is in no readout line; the re-ask may change the quote, never the option."""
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
        choice = choice_of(r)
        option = u.shown[choice - 1] if pick in ("gold", "distractor") else None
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
            "choice": choice,
            "pick": pick,
            "picked": option,
            "role": role_of(u.it, option),
            "quote": quote,
            "quote_ok": ok,
            "retried": u.key in again,
            "failed_stage": failed,
            "outcome": outcome,
            "pass": None if pick == "api_fail" else outcome == "gold",
        }
    return out


def gate_extras(verdicts: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    outcomes = [v["outcome"] for v in verdicts]
    return {
        "n_gold": outcomes.count("gold"),
        "n_gold_unverified": outcomes.count("gold_unverified"),
        "n_retried": sum(1 for v in verdicts if v.get("retried")),
        "n_distractor": outcomes.count("distractor"),
        "n_cannot_tell": outcomes.count("cannot_tell"),
    }


def _split(rows: Sequence[Mapping[str, Any]], key: str) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for value in sorted({r[key] for r in rows}):
        decided = [r for r in rows if r[key] == value and r["pass"] is not None]
        out[value] = {
            "n": len(decided),
            "passed": sum(1 for r in decided if r["pass"]),
            "rate": rate(r["pass"] for r in decided),
        }
    return out


def score_extras(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """The family's breakdowns over the item rows (summary mode)."""
    decided = [r for r in rows if r["pass"] is not None]
    by_kind = _split(rows, "kind")
    cx = [r for r in decided if r["kind"] != "obscure"]
    head = [r["id"] for r in cx if r.get("role") == "bare_head"]
    sib = [r["id"] for r in cx if r.get("role") == "sibling"]
    value = rate(r["pass"] for r in decided)

    def f(x: float | None) -> str:
        return "n/a" if x is None else f"{x:.3f}"

    lines = [
        "| association_hard | n | passed | rate |",
        "|---|---|---|---|",
        *[f"| {k} | {d['n']} | {d['passed']} | {f(d['rate'])} |" for k, d in by_kind.items()],
        "",
        f"pass rate {f(value)}",
        f"complex items whose pick is the bare head: {len(head)} of {len(cx)}; "
        f"another cell of the grid: {len(sib)} of {len(cx)}",
    ]
    return {
        "by_kind": by_kind,
        "by_lang": _split(rows, "lang"),
        "picked_bare_head": head,
        "picked_sibling": sib,
        "breakdown_md": "\n".join(lines),
    }


def summary_note(args: JudgeArgs, source_kind: str | None) -> str:
    """The judge-side note of a digest, plus the family's token note for token readouts."""
    note = digest.summary_note(args, None, FAMILY)
    return note + "\n" + prompts.TOKEN_NOTE if source_kind == "tokens" else note


# ---------------------------------------------------------------- run


def run(args: JudgeArgs) -> FamilyResult:
    header, items = load_items()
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
    stamp = instrument(header)
    if digest.summary_mode(args):
        return _run_summary(args, scope, ids, cells, rep, len(expected), missing, stamp)
    return _run_native(args, scope, ids, cells, rep, layers, groups, missing, stamp)


def _base_row(it: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "id": it["id"],
        "gold": it["mc"]["gold"],
        "gold_pos": int(it["mc"]["gold_position"]),
        "kind": it["kind"],
        "lang": it["lang"],
    }


def _run_summary(
    args: JudgeArgs,
    scope: list[dict[str, Any]],
    ids: list[str],
    cells: list[Cell],
    rep: Any,
    n_expected: int,
    missing: list[tuple[str, int]],
    stamp: str,
) -> FamilyResult:
    """Every loaded cell of an item -> one digest -> one MC call -> the quote check."""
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
            shown, _g = shown_options(item_of[i])
            text = (col.cells[i].samples or ("",))[0]
            user = prompts.render_summary(note, text, shown)
            key = f"{i}|L{digest.SUMMARY_LAYER}"
            units.append(
                Unit(key, item_of[i], prompts.SYSTEM_SUMMARY, user, col.evidence.get(i, ()))
            )
        verdicts = judge_units(units, args=args, pv=pv, cache=cache, spend=spend, pre=pre)
    rows: list[dict[str, Any]] = []
    for i in ids:
        row = _base_row(item_of[i])
        if i not in present:
            row.update(outcome="missing", **{"pass": None})
        elif i in col.empty:
            row.update(outcome="empty", **{"pass": False})
        elif i in col.unsummarized:
            row.update(outcome="unsummarized", **{"pass": None})
        elif not verdicts:  # dry run
            row.update(outcome="unjudged", **{"pass": None})
        else:
            row.update(verdicts[f"{i}|L{digest.SUMMARY_LAYER}"])
            if i in partial and row["pass"] is False:
                row["pass"] = None  # a missing layer leaves a non-pass undecided
        if i in col.cells:
            row.update(col.row(i))
        rows.append(row)
    judged = list(verdicts.values())
    n_api = sum(1 for v in judged if v["outcome"] == "api_fail")
    extras = {
        **gate_extras(judged),
        **score_extras(rows),
        "n_calls": len(units),
        "summary": col.extras(),
        "n_readouts_in": col.diag.get("n_readouts_in", 0),
        "n_readouts_bundled": col.diag.get("n_readouts_bundled", 0),
    }
    result = pass_rate_result(
        name=FAMILY,
        args=args,
        prompt_version=digest.prompt_version(stamp, args, FAMILY),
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
    stamp: str,
) -> FamilyResult:
    """One MC call per (item, layer) over every position at that layer; the item passes if any
    layer passes."""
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
            shown, _g = shown_options(item_of[i])
            user = prompts.render_native(note, _render_blocks(lines), shown)
            units.append(Unit(f"{i}|L{layer}", item_of[i], prompts.SYSTEM_NATIVE, user, lines))
    with Cache(args.out / "cells.jsonl") as cache:
        verdicts = judge_units(units, args=args, pv=CALL_VERSION, cache=cache, spend=spend, pre=pre)
    rows: list[dict[str, Any]] = []
    for i in ids:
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
                **_base_row(item_of[i]),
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
        "by_kind": _split(rows, "kind"),
        "by_lang": _split(rows, "lang"),
        "n_calls": len(units),
    }
    result = pass_rate_result(
        name=FAMILY,
        args=args,
        prompt_version=stamp,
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
