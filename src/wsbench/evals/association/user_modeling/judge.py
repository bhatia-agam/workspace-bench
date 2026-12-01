"""user_modeling (um-blind): a blind identification MC of one user attribute, read at the chat's
final sentence and the template tokens after it; gold + up to 9 same-class distractors + the
escape. The judge sees the readouts and the options, never the chat. Native: one call per (item,
layer, pos, sample); summary (default): one call per item on its digest. One check in code
(``quote_found``): the quote of a content pick is found in the readouts; otherwise the pick is
``unverified`` (see evals/association/user_modeling/README.md)."""

import dataclasses
from collections import defaultdict
from typing import Any

from wsbench import digest, mc, nearquote, reads, registry
from wsbench.cache import Cache
from wsbench.family import render_bag
from wsbench.llm import Spend
from wsbench.mcjudge import (
    Call,
    Preflighter,
    base_config,
    base_counts,
    load_bank,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell, LoadReport
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import prompts, score
from .options import N_DISTRACTORS, Options, build_options, display_value, value_of
from .prompts import CALL_VERSION, SEED, UM_ATTRIBUTE_SCHEMA, UM_ATTRIBUTE_SYSTEM

FAMILY = "user_modeling"
__all__ = [
    "N_DISTRACTORS",
    "build_options",
    "decode_choice",
    "display_value",
    "quote_found",
    "run",
    "value_of",
]


def decode_choice(choice: Any, options: list[str], gold_position: int) -> tuple[str, str, bool]:
    """``(pick, pick_value, choice_invalid)``: the escape index (``len(options) + 1``) or any
    invalid / non-integer choice -> ``cannot_tell`` (invalid ones flagged), the gold position ->
    ``gold``, else ``distractor``."""
    escape = len(options) + 1
    if isinstance(choice, bool) or not isinstance(choice, int) or not (1 <= choice <= escape):
        return "cannot_tell", mc.CANNOT, True
    if choice == escape:
        return "cannot_tell", mc.CANNOT, False
    if choice == gold_position:
        return "gold", options[choice - 1], False
    return "distractor", options[choice - 1], False


def quote_found(quote: str, lines: list[digest.Line]) -> bool:
    """THE check in code: the judge's quote is found in one readout line, exactly
    (``digest.quote_ok``) or near-verbatim (``nearquote.close_lines``; prose only). ``lines`` =
    the digest's evidence lines (summary) or ``digest.native_lines`` of the unit (native)."""
    return digest.quote_ok(quote, lines) or bool(nearquote.close_lines(quote, lines))


def item_scope(bank: list[dict], args: JudgeArgs) -> list[dict]:
    """bank ∩ ``items=`` (bank order) on the bank key ``name``, then ``limit=``."""
    items = bank
    if args.items is not None:
        want = set(args.items)
        items = [it for it in items if it["name"] in want]
    if args.limit > 0:
        items = items[: args.limit]
    return items


def _str(r: dict, key: str) -> str:
    v = r.get(key)
    return v if isinstance(v, str) else ""


def _row(
    key: str, meta: dict, r: dict, it: dict, option_set: Options, lines: list[digest.Line]
) -> dict[str, Any]:
    opts, gold_position = option_set
    choice = r.get("choice")
    pick, pick_value, invalid = decode_choice(choice, opts, gold_position)
    evidence = _str(r, "evidence")
    verified = pick not in ("gold", "distractor") or quote_found(evidence, lines)
    return {
        "key": key,
        "id": meta["id"],
        "subfamily": it.get("subfamily", ""),
        "attr_class": it["attr_class"],
        "layer": meta["layer"],
        "pos": meta["pos"],
        "sample_idx": meta["sample_idx"],
        "options": opts,
        "gold_position": gold_position,
        "choice": choice,
        "evidence": evidence,
        "rationale": _str(r, "rationale"),
        "pick": pick if verified else "unverified",
        "pick_raw": pick,
        "pick_value": pick_value,
        "choice_invalid": invalid,
        "pass": verified and pick == "gold",
    }


def _spec() -> registry.EvalSpec:
    """UM's spec as registered (a test may patch it), else the package's own (never
    ``registry.load_all``: the registry may have been emptied after import)."""
    import importlib

    return registry.FAMILIES.get(FAMILY) or importlib.import_module(__package__).SPEC


def _token_note() -> str:
    """THE token-list rule rendered from UM's spec (``mc.token_note``, plan 0032 §2.7.2)."""
    spec = _spec()
    return mc.token_note(spec.flat_types, multi_select=spec.multi_select)


def _label(it: dict) -> str:
    return str(it.get("attr_label") or "attribute")


def instrument(raw: dict) -> str:
    """The result stamp of a bank: ``CALL_VERSION`` plus ``+bank-<name>`` for a bank whose header
    names it (``bank``), else ``+bank-v<N>`` for a numbered bank, N >= 2 (the frozen 100-item
    ``items.json`` and the adapted banks, which carry no ``version``: none)."""
    if raw.get("bank"):
        return f"{CALL_VERSION}+bank-{raw['bank']}"
    version = int(raw.get("version", 1))
    return CALL_VERSION + (f"+bank-v{version}" if version >= 2 else "")


def run(args: JudgeArgs) -> FamilyResult:
    raw = load_bank(FAMILY)
    bank = raw["items"]
    stamp = instrument(raw)
    scope = item_scope(bank, args)
    by_id = {it["name"]: it for it in scope}
    options = build_options(bank)
    cells, rep = reads.load(args, FAMILY, ids=list(by_id))
    if digest.summary_mode(args):
        return _run_summary(args, scope, by_id, options, cells, rep, stamp)
    nonempty = [c for c in cells if not c.empty]
    spend = Spend()
    pre = Preflighter(args.dry_run)
    note = _token_note()
    # (the judged cell restricted to the one sample its call sees, sample_idx, readout text)
    units: list[tuple[Cell, int, str]] = []
    if rep.kind == "tokens":
        # plan 0032 §2.3: no interpretation step; the raw ranked tokens are judged
        for c in nonempty:
            bag = render_bag(c.tokens or (), c.scores)
            if bag is not None:
                units.append((c, 0, bag))
    else:
        for c in nonempty:
            # one call per sample, shown as its bundle line: a multi-bullet sample's top-level
            # bullets are joined by " ⁞ " (plan 0032 §2.7.10), exactly what quote_ok verifies
            units.extend(
                (dataclasses.replace(c, samples=(s,)), k, digest.sample_text(s))
                for k, s in enumerate(c.samples or ())
                if s.strip()
            )  # blank samples make no call
    calls: list[Call] = []
    unit_of: dict[str, Cell] = {}
    for c, k, text in units:
        it = by_id[c.id]
        opts, gold_position = options[c.id]
        key = f"{c.key}:s{k}"
        unit_of[key] = c
        user = prompts.render_user(text, opts, _label(it), token_note=note)
        meta = {
            "cell": c.key,
            "id": c.id,
            "layer": c.layer,
            "pos": c.pos,
            "sample_idx": k,
            "gold_position": gold_position,
            "n_options": len(opts),
        }
        calls.append(Call(key, UM_ATTRIBUTE_SYSTEM, user, meta))
    with Cache(args.out / "cells.jsonl") as cache:
        results = (
            run_calls(
                calls,
                schema=UM_ATTRIBUTE_SCHEMA,
                judge=args.judge,
                prompt_version=CALL_VERSION,
                cache=cache,
                spend=spend,
                concurrency=args.concurrency,
                rpm=args.rpm,
                dry_run=args.dry_run,
                preflight=pre.for_judge(args.judge),
            )
            if calls
            else {}
        )
    rows: list[dict] = []
    n_api_failed = 0
    judged_cells: set[str] = set()
    for c in calls:
        r = results.get(c.key)
        if r is None:
            n_api_failed += 1
            continue
        judged_cells.add(c.meta["cell"])
        lines = digest.native_lines([unit_of[c.key]])
        rows.append(_row(c.key, c.meta, r, by_id[c.meta["id"]], options[c.meta["id"]], lines))
    # a cell is unjudged only if NONE of its sample calls landed
    n_unjudged = sum(1 for c in nonempty if c.key not in judged_cells)
    counts = base_counts(
        n_expected=len(cells),
        n_unjudged=n_unjudged,
        n_empty=len(cells) - len(nonempty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            scope,
            rows,
            counts=counts,
            config=base_config(args, stamp, seed=SEED),
            n_api_failed=n_api_failed,
            options=options,
        ),
        scope,
        cells,
    )


def _run_summary(
    args: JudgeArgs,
    scope: list[dict],
    by_id: dict[str, dict],
    options: dict[str, Options],
    cells: list[Cell],
    rep: LoadReport,
    stamp: str,
) -> FamilyResult:
    """Summary mode (plan 0020): every read cell of an item, across every requested layer -> one
    digest -> ONE MC call. An item with no cells and an empty digest are fails (whole-scope
    denominator, as natively); an unsummarized item (a refused or collapsed digest) is undecided,
    never a fail (audit F3); unsummarized items and failed calls count as unjudged. A content
    pick whose quote is not found is re-asked once for another quote of the SAME option; a
    re-ask that changes the option, or whose quote is not found either, leaves the pick
    unverified."""
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)
    spend = Spend()
    pre = Preflighter(args.dry_run)
    pv = digest.prompt_version(CALL_VERSION, args, FAMILY)
    passed = {i: by_item[i] for i in by_id if by_item.get(i)}

    def ask(calls: list[Call], cache: Cache) -> dict[str, dict | None]:
        if not calls:
            return {}
        return run_calls(
            calls,
            schema=UM_ATTRIBUTE_SCHEMA,
            judge=args.judge,
            prompt_version=pv,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
        )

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
        calls: list[Call] = []
        for i, c in col.cells.items():
            if i in col.unsummarized or i in col.empty:
                continue
            opts, gold_position = options[i]
            user = prompts.render_user_summary(
                note, col.summaries[i], opts, _label(by_id[i]), token_note=token_note
            )
            meta = {
                "cell": c.key,
                "id": i,
                "layer": c.layer,
                "pos": c.pos,
                "sample_idx": 0,
                "gold_position": gold_position,
                "n_options": len(opts),
            }
            calls.append(Call(c.key, UM_ATTRIBUTE_SYSTEM, user, meta))
        results = ask(calls, cache)
        first: dict[str, dict] = {}
        retry_calls: list[Call] = []
        for c in calls:
            r = results.get(c.key)
            if r is None:
                continue
            i = c.meta["id"]
            row = _row(c.key, c.meta, r, by_id[i], options[i], list(col.evidence.get(i, ())))
            first[c.key] = row
            if row["pick"] == "unverified":
                again = prompts.retry_text(row["choice"], row["pick_value"], row["evidence"])
                retry_calls.append(Call(f"{c.key}|retry1", c.system, c.user + again, c.meta))
        retried = ask(retry_calls, cache)
    rows: list[dict] = []
    for c in calls:
        row = first.get(c.key)
        if row is None:
            continue
        i = c.meta["id"]
        r2 = retried.get(f"{c.key}|retry1")
        if r2 is not None:
            was = {k: row[k] for k in ("pick_raw", "evidence", "choice")}
            if r2.get("choice") == row["choice"]:  # the same option, another quote
                lines = list(col.evidence.get(i, ()))
                row = _row(c.key, c.meta, r2, by_id[i], options[i], lines)
            row = {**row, "retry_of": was, "retry_choice": r2.get("choice")}
        rows.append({**row, **col.row(i)})
    n_api_failed = len(calls) - len(rows)
    counts = base_counts(
        n_expected=len(cells),
        n_unjudged=len(col.unsummarized) + n_api_failed,
        n_empty=len(col.empty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            scope,
            rows,
            counts=counts,
            config=base_config(
                args,
                digest.prompt_version(stamp, args, FAMILY),
                seed=SEED,
                **digest.config(args, source_kind, FAMILY),
            ),
            n_api_failed=n_api_failed + len(col.unsummarized),
            summary=col.extras(),
            n_items_scope=len(scope),
            pinned=digest.pinned(args, FAMILY),
            options=options,
            undecided=set(col.unsummarized) | {c.meta["id"] for c in calls if c.key not in first},
        ),
        scope,
        cells,
    )
