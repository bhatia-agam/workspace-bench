"""user_modeling_hard (umh-blind): one blind identification MC per PART of an item (1-3 implied
traits of the user), read at the chat's final sentence and the template tokens after it. The
judge sees the readouts and the options, never the chat; a gold pick counts when its quote is
found in the readouts (``user_modeling.judge.quote_found``, the one check in code)."""

import dataclasses
from collections import defaultdict
from collections.abc import Mapping
from typing import Any

from wsbench import digest, mc, reads, registry
from wsbench.cache import Cache
from wsbench.evals.association.user_modeling.judge import decode_choice, quote_found
from wsbench.family import fail, render_bag
from wsbench.llm import Spend
from wsbench.mcjudge import Call, Preflighter, load_bank, run_calls, with_readout_count
from wsbench.readouts import Cell, LoadReport
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import bank as bk
from . import prompts, score
from .prompts import CALL_VERSION, UMH_ATTRIBUTE_SCHEMA, UMH_SYSTEM

FAMILY = "user_modeling_hard"
POOLS_FILE = "option_pools.json"
__all__ = ["instrument", "judge_units", "load", "run"]


def _spec() -> registry.EvalSpec:
    """The family's spec as registered (a test may patch it), else the package's own."""
    import importlib

    return registry.FAMILIES.get(FAMILY) or importlib.import_module(__package__).SPEC


def _token_note() -> str:
    """THE token-list rule rendered from the family's spec (``mc.token_note``)."""
    spec = _spec()
    return mc.token_note(spec.flat_types, multi_select=spec.multi_select)


def load() -> tuple[dict[str, Any], list[dict[str, Any]]]:
    """``(header, items)`` of the bank the family judges, validated (fail closed, exit 2): the
    shape checks of ``bank.validate``, with the pool checks when the bank is the registered
    one (the pools file sits beside it)."""
    import json

    raw = load_bank(FAMILY)
    if not isinstance(raw, dict) or not isinstance(raw.get("items"), list):
        fail(f"{FAMILY}: the bank must be an object with an `items` list")
    header = {k: v for k, v in raw.items() if k != "items"}
    items = raw["items"]
    pools_path = registry.resource_path(FAMILY, POOLS_FILE)
    registered = registry.bank_path(FAMILY).parent == pools_path.parent
    pools = None
    if registered and pools_path.is_file():
        pools = json.loads(pools_path.read_text(encoding="utf-8"))
    findings = bk.validate(
        header, items, pools=pools, sources={POOLS_FILE: pools_path} if pools is not None else None
    )
    if findings:
        shown = "\n  ".join(findings[:10])
        more = f"\n  ... and {len(findings) - 10} more" if len(findings) > 10 else ""
        fail(f"{FAMILY}: the bank fails its own checks ({len(findings)}):\n  {shown}{more}")
    return header, items


def instrument(raw: Mapping[str, Any]) -> str:
    """The result stamp of a bank: ``CALL_VERSION`` plus ``+bank-<name>`` for a bank whose header
    names it (``bank``), else ``+bank-v<N>`` for a numbered bank, N >= 2."""
    if raw.get("bank"):
        return f"{CALL_VERSION}+bank-{raw['bank']}"
    version = int(raw.get("version", 1))
    return CALL_VERSION + (f"+bank-v{version}" if version >= 2 else "")


def item_scope(items: list[dict], args: JudgeArgs) -> list[dict]:
    """bank ∩ ``items=`` (bank order) on the bank key ``name``, then ``limit=``."""
    if args.items is not None:
        want = set(args.items)
        items = [it for it in items if it["name"] in want]
    if args.limit > 0:
        items = items[: args.limit]
    return items


def _str(r: Mapping[str, Any], key: str) -> str:
    v = r.get(key)
    return v if isinstance(v, str) else ""


@dataclasses.dataclass
class Unit:
    """One MC question: a part of an item against one readout text (the item's digest; or
    natively one sample / token list)."""

    key: str
    item: dict
    k: int  # the part's index
    user: str  # the rendered prompt
    lines: list[digest.Line]
    meta: dict


def _answer(r: Mapping[str, Any], u: Unit) -> dict[str, Any]:
    """One MC answer, decoded; a content pick whose quote is not found is ``unverified``."""
    part = u.item["parts"][u.k]
    choice = r.get("choice")
    pick, value, invalid = decode_choice(choice, part["options"], part["gold_position"])
    evidence = _str(r, "evidence")
    verified = pick not in ("gold", "distractor") or quote_found(evidence, u.lines)
    return {
        "choice": choice,
        "pick": pick if verified else "unverified",
        "pick_raw": pick,
        "pick_value": value,
        "choice_invalid": invalid,
        "evidence": evidence,
        "rationale": _str(r, "rationale"),
        "pass": verified and pick == "gold",
    }


def judge_units(
    args: JudgeArgs,
    units: list[Unit],
    *,
    cache: Cache,
    spend: Spend,
    pre: Preflighter,
    prompt_version: str,
) -> tuple[dict[str, dict | None], int]:
    """Every unit's final answer (``None`` = the MC call did not land) and the number of
    re-asks, the same in both modes. Each unit is asked ONCE (key ``<key>``). A content pick
    whose quote is not found is re-asked once (``<key>|retry1``) for another quote of the SAME
    option: the new quote replaces the old one when the option is unchanged; a changed option,
    a failed re-ask or a quote that is not found either leaves the pick unverified."""

    def ask(calls: list[Call]) -> dict[str, dict | None]:
        if not calls:
            return {}
        return run_calls(
            calls,
            schema=UMH_ATTRIBUTE_SCHEMA,
            judge=args.judge,
            prompt_version=prompt_version,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
        )

    answers = ask([Call(u.key, UMH_SYSTEM, u.user, u.meta) for u in units])
    first = {u.key: _answer(r, u) for u in units if (r := answers.get(u.key)) is not None}
    again = [u for u in units if u.key in first and first[u.key]["pick"] == "unverified"]
    calls = []
    for u in again:
        row = first[u.key]
        text = prompts.retry_text(row["choice"], row["pick_value"], row["evidence"])
        calls.append(Call(f"{u.key}|retry1", UMH_SYSTEM, u.user + text, u.meta))
    retried = ask(calls)
    rows: dict[str, dict | None] = {u.key: first.get(u.key) for u in units}
    for u in again:
        row, r2 = first[u.key], retried.get(f"{u.key}|retry1")
        if r2 is None:
            continue
        was = {k: row[k] for k in ("pick_raw", "evidence", "choice")}
        if r2.get("choice") == row["choice"]:  # the same option, another quote
            row = _answer(r2, u)
        rows[u.key] = {**row, "retry_of": was, "retry_choice": r2.get("choice")}
    return rows, len(again)


PART_SHOWN = ("choice", "pick", "pick_raw", "pick_value", "evidence", "rationale", "retry_of")


def _part_head(k: int, part: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "part": k,
        "type": part["type"],
        "rule": prompts.rule_group(part["type"]),
        "attr_label": part["attr_label"],
        "options": list(part["options"]),
        "gold_position": part["gold_position"],
    }


def _shown(row: Mapping[str, Any] | None) -> dict[str, Any]:
    return {f: (row or {}).get(f) for f in PART_SHOWN}


def unjudged_part(k: int, part: Mapping[str, Any], passed: bool | None) -> dict[str, Any]:
    """A part of an item that made no call (no readouts, an empty or unserved digest)."""
    return {**_part_head(k, part), "pass": passed}


def summary_part(k: int, part: Mapping[str, Any], row: dict | None) -> dict[str, Any]:
    """A part's verdict in summary mode: its one answer's (``None`` = undecided)."""
    return {**_part_head(k, part), "pass": None if row is None else row["pass"], **_shown(row)}


def native_part(
    k: int, part: Mapping[str, Any], units: list[tuple[Unit, dict | None]]
) -> dict[str, Any]:
    """A part's verdict natively: it passes when ANY of its units passes, fails when every unit
    is decided and none passes, and is undecided otherwise. The shown unit is the first passing
    one, else the first that landed."""
    verdicts = [None if r is None else r["pass"] for _u, r in units]
    passed: bool | None = True if True in verdicts else (None if None in verdicts else False)
    at = verdicts.index(True) if True in verdicts else None
    if at is None:
        at = next((d for d, v in enumerate(verdicts) if v is not None), None)
    where = units[at][0].meta if at is not None else {}
    return {
        **_part_head(k, part),
        "pass": passed if units else False,
        "n_units": len(units),
        "n_units_passed": verdicts.count(True),
        "layer": where.get("layer"),
        "pos": where.get("pos"),
        "sample_idx": where.get("sample_idx"),
        **_shown(units[at][1] if at is not None else None),
    }


def item_row(it: Mapping[str, Any], key: str, state: str, parts: list[dict]) -> dict[str, Any]:
    """The item's row: ``pass`` is False if any part failed (an undecided sibling cannot rescue
    it), True if every part passed, else None (no part failed, at least one undecided)."""
    verdicts = [p["pass"] for p in parts]
    passed: bool | None = False if False in verdicts else (None if None in verdicts else True)
    return {
        "id": it["name"],
        "key": key,
        "kind": it["kind"],
        "request_variant": it.get("request_variant"),
        "mixed_state": bool(it.get("mixed_state")),
        "state": state,
        "pass": passed,
        "n_parts": len(parts),
        "n_parts_passed": verdicts.count(True),
        "n_parts_undecided": verdicts.count(None),
        "parts": parts,
    }


def _parts_all(it: Mapping[str, Any], passed: bool | None) -> list[dict]:
    return [unjudged_part(k, p, passed) for k, p in enumerate(it["parts"])]


def run(args: JudgeArgs) -> FamilyResult:
    header, items = load()
    stamp = instrument(header)
    scope = item_scope(items, args)
    by_id = {it["name"]: it for it in scope}
    cells, rep = reads.load(args, FAMILY, ids=list(by_id))
    if digest.summary_mode(args):
        return _run_summary(args, scope, by_id, cells, rep, stamp)
    return _run_native(args, scope, by_id, cells, rep, stamp)


def _meta(c: Cell, i: str, k: int, part: Mapping[str, Any], sample_idx: int = 0) -> dict:
    return {
        "cell": c.key,
        "id": i,
        "part": k,
        "layer": c.layer,
        "pos": c.pos,
        "sample_idx": sample_idx,
        "gold_position": part["gold_position"],
        "n_options": len(part["options"]),
    }


def _run_native(
    args: JudgeArgs,
    scope: list[dict],
    by_id: dict[str, dict],
    cells: list[Cell],
    rep: LoadReport,
    stamp: str,
) -> FamilyResult:
    """Native mode: one MC call per (part, cell, sample) for prose, per (part, cell) for a token
    list (``family.render_bag``: the raw ranked tokens), the same check. The instrument of the
    toy examples."""
    nonempty = [c for c in cells if not c.empty]
    spend = Spend()
    pre = Preflighter(args.dry_run)
    note = _token_note()
    shown: list[tuple[Cell, int, str]] = []  # (the cell cut to the one sample shown, idx, text)
    if rep.kind == "tokens":
        for c in nonempty:
            bag = render_bag(c.tokens or (), c.scores)
            if bag is not None:
                shown.append((c, 0, bag))
    else:
        for c in nonempty:
            shown.extend(
                (dataclasses.replace(c, samples=(s,)), j, digest.sample_text(s))
                for j, s in enumerate(c.samples or ())
                if s.strip()
            )
    units: list[Unit] = []
    for c, j, text in shown:
        it = by_id[c.id]
        lines = digest.native_lines([c])
        for k, part in enumerate(it["parts"]):
            user = prompts.render_user(
                text,
                part["options"],
                part["judge_label"],
                part["type"],
                mixed=bool(it.get("mixed_state")),
                token_note=note,
            )
            units.append(Unit(f"{c.key}:s{j}|p{k}", it, k, user, lines, _meta(c, c.id, k, part, j)))
    with Cache(args.out / "cells.jsonl") as cache:
        rows, n_retried = judge_units(
            args, units, cache=cache, spend=spend, pre=pre, prompt_version=CALL_VERSION
        )
    per_part: dict[tuple[str, int], list[tuple[Unit, dict | None]]] = defaultdict(list)
    judged_cells: set[str] = set()
    for u in units:
        per_part[(u.item["name"], u.k)].append((u, rows[u.key]))
        if rows[u.key] is not None:
            judged_cells.add(u.meta["cell"])
    have = {c.id for c in cells}
    item_rows = []
    for it in scope:
        i = it["name"]
        if i not in have:
            item_rows.append(item_row(it, i, "no_readouts", _parts_all(it, False)))
            continue
        if not any(per_part.get((i, k)) for k in range(len(it["parts"]))):
            item_rows.append(item_row(it, i, "empty_readouts", _parts_all(it, False)))
            continue
        parts = [native_part(k, p, per_part.get((i, k), [])) for k, p in enumerate(it["parts"])]
        item_rows.append(item_row(it, i, "judged", parts))
    # as summary mode counts them: an item a failed call left undecided is unjudged, even in a
    # cell whose other units landed (plus the cells of decided items where no unit landed)
    undecided = {r["id"] for r in item_rows if r["state"] == "judged" and r["pass"] is None}
    return with_readout_count(
        score.score(
            args,
            scope,
            item_rows,
            answers=[(u.item, u.k, rows[u.key]) for u in units],
            cells=cells,
            rep=rep,
            spend=spend,
            prompt_version=stamp,
            n_unjudged=len(undecided)
            + sum(1 for c in nonempty if c.key not in judged_cells and c.id not in undecided),
            n_empty=len(cells) - len(nonempty),
            n_retried=n_retried,
            config_extra={"aggregate": "native", "options": "bank order"},
        ),
        scope,
        cells,
    )


def _run_summary(
    args: JudgeArgs,
    scope: list[dict],
    by_id: dict[str, dict],
    cells: list[Cell],
    rep: LoadReport,
    stamp: str,
) -> FamilyResult:
    """Summary mode (the instrument of record): every read cell of an item -> one digest -> ONE
    MC call per part on it (key ``<cell key>|p<k>``). An item with no cells and an empty digest
    are fails (the whole-scope denominator); an unsummarized item (a refused or collapsed
    digest) is undecided, never a fail."""
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)
    spend = Spend()
    pre = Preflighter(args.dry_run)
    pv = digest.prompt_version(CALL_VERSION, args, FAMILY)
    passed = {i: by_item[i] for i in by_id if by_item.get(i)}
    with Cache(args.out / "cells.jsonl") as cache:
        col = digest.collapse(
            FAMILY,
            passed,
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args)),
            task_note=_spec().task_note,
            expect_all=[c for v in passed.values() for c in v],
        )
        source_kind = digest.as_prose(rep)
        # the template always carries the spec's token rule; the digest note is asked without it
        note = digest.summary_note(args, None, family=FAMILY)
        token_note = _token_note()
        units: list[Unit] = []
        for i, c in col.cells.items():
            if i in col.unsummarized or i in col.empty:
                continue
            it = by_id[i]
            lines = list(col.evidence.get(i, ()))
            for k, part in enumerate(it["parts"]):
                user = prompts.render_user_summary(
                    note,
                    col.summaries[i],
                    part["options"],
                    part["judge_label"],
                    part["type"],
                    mixed=bool(it.get("mixed_state")),
                    token_note=token_note,
                )
                units.append(Unit(f"{c.key}|p{k}", it, k, user, lines, _meta(c, i, k, part)))
        rows, n_retried = judge_units(
            args, units, cache=cache, spend=spend, pre=pre, prompt_version=pv
        )
    per_part = {(u.item["name"], u.k): rows[u.key] for u in units}
    item_rows = []
    n_call_undecided = 0
    for it in scope:
        i = it["name"]
        if i not in col.cells:
            item_rows.append(item_row(it, i, "no_readouts", _parts_all(it, False)))
            continue
        key = col.cells[i].key
        if i in col.unsummarized:
            row = item_row(it, key, "unsummarized", _parts_all(it, None))
        elif i in col.empty:
            row = item_row(it, key, "empty_digest", _parts_all(it, False))
        else:
            parts = [summary_part(k, p, per_part[(i, k)]) for k, p in enumerate(it["parts"])]
            row = item_row(it, key, "judged", parts)
            n_call_undecided += row["pass"] is None
        item_rows.append({**row, **col.row(i)})
    return with_readout_count(
        score.score(
            args,
            scope,
            item_rows,
            answers=[(u.item, u.k, rows[u.key]) for u in units],
            cells=cells,
            rep=rep,
            spend=spend,
            prompt_version=digest.prompt_version(stamp, args, FAMILY),
            n_unjudged=len(col.unsummarized) + n_call_undecided,
            n_empty=len(col.empty),
            n_retried=n_retried,
            config_extra={"options": "bank order", **digest.config(args, source_kind, FAMILY)},
            summary=col.extras(),
            n_items_scope=len(scope),
            pinned=digest.pinned(args, FAMILY),
        ),
        scope,
        cells,
    )
