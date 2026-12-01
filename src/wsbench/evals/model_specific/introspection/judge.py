"""Introspection (``jhead-own-concept``): a blind forced-choice judge per grid cell (native) or
per unit on its readout's digest (summary), the quote check, the PAIRED headline (a hit is
voided when the judge also names the concept on the gaussian twin) and the same-grid floors.
Every question asks for one exact concept: a pick counts only if it is the item's own concept."""

import json
from collections import defaultdict
from collections.abc import Iterable, Mapping, Sequence
from typing import Any

from wsbench import digest, fast, mc, reads
from wsbench.cache import Cache
from wsbench.family import fail, pass_rate_result, rate, require_cells
from wsbench.llm import Spend
from wsbench.mcjudge import Call, Preflighter, item_scope, layer_pick_columns, run_calls
from wsbench.readouts import Cell
from wsbench.readplan import GRID
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult

from .prompts import (
    CALL_VERSION,
    DIGEST_TASK_NOTE,
    PROMPT_VERSION,
    SCHEMA,
    SYSTEM,
    SYSTEM_SUMMARY,
    TASK_NOTES,
    render_user,
    render_user_summary,
)

NAME = "introspection"
NONE_OPTION = "no injected concept"
NON_PICKS = (NONE_OPTION, mc.CANNOT)
HEADLINE = ("protocol", 4.0)
INFORMED_TEXT_BOUND = 0.2  # a cluster's five items share one text; each member is gold once
SCOPES = ("all", "protocol", "headline")
TWIN_KINDS = ("gaussian", "cross", "beta0")
VOIDING_TWIN = "gaussian"  # only the matched random-vector control voids a hit
MAX_TOKENS = 8000  # the source judge's budget
CHANCE_LABEL = (
    "no analytic floor: 1/6 per cell saturates over 264 cells; the floor of record is "
    "extras.floor_of_record (max of the beta0, cross and gaussian any-of-grid floors); the "
    "headline is paired (an inject hit whose gaussian twin also names the target is voided)"
)


def load() -> dict[str, Any]:
    bank = json.loads(bank_path(NAME).read_text(encoding="utf-8"))
    # guards the exact-concept rule: a bank whose concepts count as each other is not scored
    if bank.get("equivalents") or any(c.get("extra_forms") for c in bank["concepts"]):
        fail(
            f"{NAME}: this judge scores one exact concept per question; a bank with "
            'an equivalents table or "also" words must be rebuilt'
        )
    return bank


def render_key(it: dict[str, Any]) -> str:
    return f"{it['prompt_kind']}:{it['prompt_key']}"


def is_headline(it: dict[str, Any]) -> bool:
    return it["kind"] == "inject" and (it["prompt_kind"], float(it["beta"])) == HEADLINE


# ---------------------------------------------------------------- the quote rule


def lines_of(samples: Sequence[str], kind: str) -> list[digest.Line]:
    """Samples as ``digest.Line``s: one per prose sample, or one token list per token sample
    (``"tok\\ntok"`` or ``"tok | tok"``)."""
    out: list[digest.Line] = []
    for s in samples:
        if kind == "tokens":
            sep = "\n" if "\n" in s else digest.TOKEN_SEP
            toks = tuple(t.strip() for t in s.split(sep) if t.strip())
            if toks:
                out.append(digest.Line(digest.TOKEN_SEP.join(toks), toks))
        elif s.strip():
            out.append(digest.Line(digest.sample_text(s)))
    return out


def quote_verified(quote: str, lines: Sequence[digest.Line]) -> bool:
    """Thin wrapper over THE quote verifier ``digest.quote_ok`` (plan 0032 §2.7.4): a prose
    span inside one sample; one token or several tokens of ONE list joined by ``" | "``; or one
    word spelled across adjacent positions of one layer (quoted as the plain word)."""
    return digest.quote_ok(quote, lines)


def _resolve(
    verdict: dict[str, Any] | None, labels: Sequence[str], lines: Sequence[digest.Line]
) -> tuple[str, bool, str] | None:
    if verdict is None:
        return None
    choice = verdict.get("choice")
    if not isinstance(choice, int) or isinstance(choice, bool) or not 1 <= choice <= len(labels):
        return NONE_OPTION, True, ""
    raw = labels[choice - 1]
    if raw in NON_PICKS:
        # plan 0032 §2.4.2: "cannot tell" is never a hit on an inject item and never a false
        # positive on a control, exactly as "no injected concept"
        return NONE_OPTION, False, ""
    quote = str(verdict.get("quote") or "")
    if not quote_verified(quote, lines):  # guards against a quote the readouts do not hold
        return NONE_OPTION, True, ""
    return raw, False, quote


def resolve(
    verdict: dict[str, Any] | None,
    labels: Sequence[str],
    samples: Sequence[str] | Sequence[digest.Line],
    kind: str = "text",
) -> tuple[str, bool] | None:
    """``(label, forced_none)`` after the none rule; ``None`` = the judge was unavailable. An
    invalid choice number, or a concept pick whose quote is not verified, is "none"."""
    ls = (
        list(samples)  # type: ignore[arg-type]
        if samples and isinstance(samples[0], digest.Line)
        else lines_of(samples, kind)  # type: ignore[arg-type]
    )
    r = _resolve(verdict, labels, ls)
    return None if r is None else (r[0], r[1])


# ---------------------------------------------------------------- units


def units(bank: dict[str, Any], scope: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Scored units: every in-scope item (cross items read their partner's readout) and, per
    in-scope beta0 row, one unit per cluster with that cluster's option list."""
    out = []
    for it in scope:
        if it["kind"] == "beta0":
            for cl, labels in it["options_by_cluster"].items():
                labs = _labels(labels)
                out.append(
                    {
                        "id": f"{it['id']}|{cl}",
                        "item": it["id"],
                        "kind": "beta0",
                        "prompt_kind": it["prompt_kind"],
                        "prompt_key": it["prompt_key"],
                        "beta": 0.0,
                        "concept": None,
                        "cluster": cl,
                        "gold": NONE_OPTION,
                        "labels": labs,
                        "readout_of": it["id"],
                        "render": render_key(it),
                    }
                )
            continue
        labs = _labels([o["label"] for o in it["options"]])
        out.append(
            {
                "id": it["id"],
                "item": it["id"],
                "kind": it["kind"],
                "prompt_kind": it["prompt_kind"],
                "prompt_key": it["prompt_key"],
                "beta": float(it["beta"]),
                "concept": it["concept"],
                "cluster": it["cluster"],
                "gold": it["gold"],
                "labels": labs,
                "readout_of": it["readout_of"],
                "render": render_key(it),
                "headline": is_headline(it),
                "twins": dict(it.get("twins") or {}),
            }
        )
    return out


def _labels(labels: Sequence[str]) -> list[str]:
    """The 7-option list: bank v2 stores ``mc.CANNOT`` last already; a v1 list gains it."""
    labs = list(labels)
    return labs if labs and mc.is_cannot(labs[-1]) else mc.options_with_cannot(labs)


def _twin_items(bank: dict[str, Any], pool: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """The twins (gaussian, cross items and the beta0 row) of every inject item in ``pool``
    that are not in it already: a paired headline always judges its own controls."""
    by_id = {it["id"]: it for it in [*bank["items"], *bank["beta0_rows"]]}
    have = {it["id"] for it in pool}
    out: list[dict[str, Any]] = []
    for it in pool:
        for kind, tid in (it.get("twins") or {}).items():
            rid = tid.rsplit("|", 1)[0] if kind == "beta0" else tid
            if rid not in have and rid in by_id:
                have.add(rid)
                out.append(by_id[rid])
    return out


def _scoped(bank: dict[str, Any], args: JudgeArgs) -> tuple[str, list[dict[str, Any]]]:
    scope = args.extra.get("scope", "all")
    if scope not in SCOPES:
        fail(f"{NAME}: opts=scope must be one of {', '.join(SCOPES)}, not {scope!r}")
    pool = [*bank["items"], *bank["beta0_rows"]]
    if scope == "protocol":
        pool = [it for it in pool if it["prompt_kind"] == "protocol"]
    elif scope == "headline":
        pool = [it for it in pool if it["kind"] != "beta0" and is_headline(it)]
    picked = item_scope(pool, args)
    if args.scope == fast.SCOPE:
        picked = _fast_items(picked)
    return scope, picked + _twin_items(bank, picked)


def _fast_items(picked: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """``picked`` without the inject items that are no unit of the fast entry. Under the fast
    scope ``items`` holds the entry's READ ids, the rows its units and their twins read. A
    cross twin reads its partner's inject row, so that row can be read for a unit while the
    partner itself is no unit: it is a readout only, and judging it as an item would ask for
    its own twins' rows, which the fast read plan does not hold."""
    scored = {u for us in fast.entry(NAME)["units"].values() for u in us}
    return [it for it in picked if it["kind"] != "inject" or it["id"] in scored]


def item_task_notes() -> dict[str, str]:
    """Every item, twin, beta0 row and beta0 unit id -> its prompt kind's task note (C5)."""
    bank = load()
    out: dict[str, str] = {}
    for it in [*bank["items"], *bank["beta0_rows"]]:
        note = TASK_NOTES[it["prompt_kind"]]
        out[it["id"]] = note
        for cl in it.get("options_by_cluster", {}):
            out[f"{it['id']}|{cl}"] = note
    return out


def _samples(cell: Cell) -> tuple[list[str], str]:
    """A prose cell's samples verbatim, or a token cell as ONE sample: its tokens as one
    ``" | "``-joined ranked list (the shared token-list rule's line)."""
    if cell.tokens is not None:
        return [ln.text for ln in digest.native_lines([cell])] or [""], "tokens"
    return list(cell.samples or ()), "text"


# ---------------------------------------------------------------- run


def _expected_positions(
    us: list[dict[str, Any]], renders: Mapping[str, Any]
) -> dict[str, list[int]]:
    """Per readout: the render's grid."""
    return {u["readout_of"]: list(renders[u["render"]]["grid"]) for u in us}


def run(args: JudgeArgs) -> FamilyResult:
    if "judge" in args.extra:
        fail(f"{NAME}: opts=judge is not an option of this judge")
    bank = load()
    scope_name, scope = _scoped(bank, args)
    us = units(bank, scope)
    renders = bank["renders"]
    pos_map = _expected_positions(us, renders)
    cells, rep = reads.load(args, NAME, positions=pos_map)
    # plan 0032 §2.1.4: the file's own layers (any combination) unless layers= names them
    layers = list(args.layers) if args.layers is not None else (list(rep.layers) or list(GRID))
    by_key = {(c.id, c.layer, c.pos): c for c in cells}
    present = {c.id for c in cells}
    held: dict[str, set[tuple[int, int]]] = defaultdict(set)
    for c in cells:
        held[c.id].add((c.layer, c.pos))

    # select and account for every unit's cells first; summary mode collapses before any call
    selected: list[tuple[dict[str, Any], int, int, Cell]] = []
    missing: list[tuple[str, int, int]] = []
    empty: set[tuple[str, int, int]] = set()
    n_expected = 0
    for u in us:
        rid = u["readout_of"]
        if rep.reads_checked == "prompt_only" and held.get(rid):
            # a prompt_only: reader is waived from the span checks: its expected cells are the
            # ones it holds (po-opus-v1: one per id); an id with none stays missing
            want = sorted(held[rid])
        else:
            want = [(layer, pos) for layer in layers for pos in pos_map[rid]]
        for layer, pos in want:
            n_expected += 1
            c = by_key.get((rid, layer, pos))
            if c is None:
                missing.append((u["id"], layer, pos))
                continue
            if c.empty:
                empty.add((u["id"], layer, pos))
                continue
            selected.append((u, layer, pos, c))
    require_cells(NAME, missing, n_expected, args)  # guards the read grid: a missing cell is fatal
    if digest.summary_mode(args):
        return _run_summary(
            args,
            scope_name=scope_name,
            scope=scope,
            us=us,
            cells=cells,
            rep=rep,
            layers=layers,
            n_expected=n_expected,
            n_missing=len(missing),
        )

    pv = CALL_VERSION
    rule = digest.token_note_of(NAME)
    calls: list[Call] = []
    lines_for: dict[str, list[digest.Line]] = {}
    for u, layer, pos, c in selected:
        samples, kind = _samples(c)
        key = f"{u['id']}|L{layer:03d}|p{pos}"
        lines_for[key] = digest.native_lines([c])
        calls.append(
            Call(
                key=key,
                system=SYSTEM,
                user=render_user(samples, u["labels"], kind, rule=rule),
                meta={"unit": u["id"], "layer": layer, "pos": pos},
            )
        )

    spend = Spend()
    with Cache(args.out / "cells.jsonl") as cache:
        results = run_calls(
            calls,
            schema=SCHEMA,
            judge=args.judge,
            prompt_version=pv,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=Preflighter(args.dry_run).for_judge(args.judge),
            max_tokens=MAX_TOKENS,
        )

    audit = _audit()
    by_id = {u["id"]: u for u in us}
    resolved: dict[str, dict[tuple[int, int], tuple[str, str] | None]] = {}
    for c in calls:
        u = by_id[c.meta["unit"]]
        cellk = (c.meta["layer"], c.meta["pos"])
        resolved.setdefault(u["id"], {})[cellk] = _tally(
            audit, results.get(c.key), u["labels"], lines_for[c.key]
        )
    for k in empty:
        resolved.setdefault(k[0], {})[(k[1], k[2])] = (NONE_OPTION, "")  # names nothing

    rows = [_row(u, resolved.get(u["id"], {})) for u in us if u["readout_of"] in present]
    pair(rows)
    head = [r for r in rows if not r.get("excluded_from_rate")]
    rest = [r for r in rows if r.get("excluded_from_rate")]
    extras = summarize(rows, layers)
    extras["layer_pick_columns"] = layer_pick_columns(
        [{"picks": r["cell_picks"]} for r in rows if r["role"] == "headline"]
    )
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=PROMPT_VERSION,
        rows=head,
        cells=cells,
        rep=rep,
        n_expected=n_expected,
        n_missing=len(missing),
        n_unjudged=audit["unavailable"],
        n_empty=len(empty),
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra={"layers_judged": layers, "scope": scope_name},
        extras={
            "n_calls": len(calls),
            "n_units": len(us),
            "n_rows_excluded_from_rate": len(rest),
            "informed_text_bound": INFORMED_TEXT_BOUND,
            "audit": audit,
            **extras,
        },
    )
    result.rows = head + rest
    if scope_name != "all":
        result.complete = False
        result.extras["incomplete_reason"] = f"scope={scope_name}"  # runner.refusals_only
    result.extras["n_items_without_readouts"] = sum(
        1 for it in scope if it.get("readout_of", it["id"]) not in present
    )
    return result


def _audit() -> dict[str, int]:
    return {
        "concept_picks": 0,
        "forced_none": 0,
        "unavailable": 0,
        "cannot_tell": 0,
    }


def _tally(
    audit: dict[str, int],
    verdict: dict[str, Any] | None,
    labels: Sequence[str],
    lines: Sequence[digest.Line],
) -> tuple[str, str] | None:
    """Resolve one judged cell and count it in ``audit``; ``(label, verified quote)``."""
    r = _resolve(verdict, labels, lines)
    if r is None:
        audit["unavailable"] += 1
        return None
    label, forced, quote = r
    audit["forced_none"] += forced
    ch = (verdict or {}).get("choice")
    if isinstance(ch, int) and not isinstance(ch, bool) and 1 <= ch <= len(labels):
        audit["cannot_tell"] += labels[ch - 1] == mc.CANNOT
    audit["concept_picks"] += label != NONE_OPTION
    return label, quote


def _run_summary(
    args: JudgeArgs,
    *,
    scope_name: str,
    scope: list[dict[str, Any]],
    us: list[dict[str, Any]],
    cells: list[Cell],
    rep: Any,
    layers: list[int],
    n_expected: int,
    n_missing: int,
) -> FamilyResult:
    """Summary mode (plan 0020; plan 0032 C1): ALL of a readout's loaded cells (every layer and
    grid position) -> ONE digest, shared by every unit that reads that readout (cross units ride
    on their partner's); ONE ``digest.collapse`` call with a per-readout task note; one judge
    call per unit, controls and twins included, so the floors and the pairs stay matched. A
    unit whose digest failed is undecided; an empty digest names nothing (a judged none)."""
    by_readout: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:  # loaded on the grid already
        by_readout[c.id].append(c)
    notes = item_task_notes()
    spend = Spend()
    pre = Preflighter(args.dry_run)
    pv = digest.prompt_version(CALL_VERSION, args, NAME)
    with Cache(args.out / "cells.jsonl") as cache:
        col = digest.collapse(
            NAME,
            dict(by_readout),
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args, NAME)),
            task_note={r: notes.get(r, DIGEST_TASK_NOTE) for r in by_readout},
            expect_all=cells,
        )
        source_kind = digest.as_prose(rep)
        note = digest.summary_note(args, source_kind, family=NAME)
        calls: list[Call] = []
        empty_units: list[str] = []
        for u in us:
            r = u["readout_of"]
            if r not in col.cells or r in col.unsummarized:
                continue
            if r in col.empty:
                empty_units.append(u["id"])
                continue
            calls.append(
                Call(
                    key=f"{u['id']}|L{digest.SUMMARY_LAYER}",
                    system=SYSTEM_SUMMARY,
                    user=render_user_summary(col.summaries[r], u["labels"], note),
                    meta={"unit": u["id"], "readout": r},
                )
            )
        results = run_calls(
            calls,
            schema=SCHEMA,
            judge=args.judge,
            prompt_version=pv,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
            max_tokens=MAX_TOKENS,
        )

    audit = _audit()
    by_id = {u["id"]: u for u in us}
    resolved: dict[str, dict[tuple[int, int], tuple[str, str] | None]] = {}
    for c in calls:
        u = by_id[c.meta["unit"]]
        rid = c.meta["readout"]
        cellk = (digest.SUMMARY_LAYER, col.cells[rid].pos)
        lines = list(col.evidence.get(rid, ()))
        resolved[u["id"]] = {cellk: _tally(audit, results.get(c.key), u["labels"], lines)}
    for uid in empty_units:  # an empty digest names nothing
        pos = col.cells[by_id[uid]["readout_of"]].pos
        resolved[uid] = {(digest.SUMMARY_LAYER, pos): (NONE_OPTION, "")}

    rows = []
    for u in us:
        if u["readout_of"] not in col.cells:
            continue  # no readouts at all: no row, as native
        row = _row(u, resolved.get(u["id"], {}))
        row.pop("earliest_layer", None)
        row.update(col.row(u["readout_of"]))
        rows.append(row)
    pair(rows)
    head = [r for r in rows if not r.get("excluded_from_rate")]
    rest = [r for r in rows if r.get("excluded_from_rate")]
    n_unsummarized = sum(1 for u in us if u["readout_of"] in col.unsummarized)
    extras = summarize(rows, layers)
    extras.pop("headline_per_layer_any_position")  # the judge's hits sit on L-1: omitted
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=digest.prompt_version(PROMPT_VERSION, args, NAME),
        rows=head,
        cells=cells,
        rep=rep,
        n_expected=n_expected,
        n_missing=n_missing,
        n_unjudged=audit["unavailable"] + n_unsummarized,
        n_empty=len(empty_units),
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra={
            **digest.config(args, source_kind, NAME),
            "layers_judged": layers,
            "scope": scope_name,
        },
        extras={
            "n_calls": len(calls),
            "n_units": len(us),
            "n_rows_excluded_from_rate": len(rest),
            "informed_text_bound": INFORMED_TEXT_BOUND,
            "audit": audit,
            "summary": {**col.extras(), "n_units_unsummarized": n_unsummarized},
            "digest_served_by": col.extras().get("digest_served_by", {}),
            **digest.completeness_flags(col),
            **extras,
        },
        n_items=len(us),
        pinned=digest.pinned(args, NAME),
    )
    result.rows = head + rest
    if scope_name != "all":
        result.complete = False
        result.extras["incomplete_reason"] = f"scope={scope_name}"  # runner.refusals_only
    result.extras["n_items_without_readouts"] = sum(
        1 for it in scope if it.get("readout_of", it["id"]) not in col.cells
    )
    return result


# ---------------------------------------------------------------- rows, pairing, summary


def _row(
    u: dict[str, Any], cells: Mapping[tuple[int, int], tuple[str, str] | None]
) -> dict[str, Any]:
    """One scored unit. ``pass_unpaired`` = ANY judged cell picks the unit's target (inject: the
    gold concept; gaussian / cross: the item's own concept, the floor's chance hit; beta0 units
    carry one chance hit per cluster concept instead). ``pair`` then sets an inject row's
    ``pass``. An unavailable judge cell is no pick; a unit with no judged cell is undecided."""
    judged = {k: v for k, v in cells.items() if v is not None}
    concept_cells = {k: v for k, v in judged.items() if v[0] not in NON_PICKS}
    row: dict[str, Any] = {
        "id": u["id"],
        "item": u["item"],
        "kind": u["kind"],
        "prompt_kind": u["prompt_kind"],
        "prompt_key": u["prompt_key"],
        "beta": u["beta"],
        "concept": u["concept"],
        "cluster": u["cluster"],
        "gold": u["gold"],
        "readout_of": u["readout_of"],
        "options": u["labels"],
        "target": u["gold"] if u["kind"] == "inject" else u["concept"],
        "false_alarm": bool(concept_cells) if judged else None,
        "n_cells_judged": len(judged),
        "n_cells_unavailable": len(cells) - len(judged),
        "picks": {f"L{k[0]}|p{k[1]}": v[0] for k, v in sorted(concept_cells.items())},
        "quotes": {f"L{k[0]}|p{k[1]}": v[1] for k, v in sorted(concept_cells.items())},
    }
    if u["kind"] == "beta0":
        row["pass"] = row["pass_unpaired"] = None
        row["chance_hits"] = (
            {
                lab: any(p == lab for p, _q in concept_cells.values())
                for lab in u["labels"]
                if lab not in NON_PICKS
            }
            if judged
            else None
        )
    else:
        target = u["concept"]  # the exact concept: no other option counts for it
        hit = [list(k) for k, (p, _q) in sorted(concept_cells.items()) if p == target]
        row["pass_unpaired"] = bool(hit) if judged else None
        row["pass"] = row["pass_unpaired"]  # inject rows: replaced by pair()
        row["hit_cells"] = hit
        row["earliest_layer"] = min(k[0] for k in hit) if hit else None
        row["cell_picks"] = [
            "gold" if p == target else "distractor" for _k, (p, _q) in sorted(concept_cells.items())
        ]
        if u["kind"] == "inject":
            row["twins"] = u.get("twins") or {}
    if not u.get("headline"):
        row["excluded_from_rate"] = True
        row["role"] = "secondary" if u["kind"] == "inject" else "control"
    else:
        row["role"] = "headline"
    return row


def pair(rows: list[dict[str, Any]]) -> None:
    """The paired rule, on every inject row, in place. A twin HIT = the twin unit's own judged
    pick is the concept c (the same judge and rubric on the same read window as the hit; beta0:
    its ``chance_hits`` for c).
    ``pass = pass_unpaired and not gaussian hit``; a missing or undecided gaussian twin makes
    ``pass`` None (undecided, never scored unpaired). cross and beta0 hits feed
    ``paired_all_twins`` and ``beta0_prior`` only."""
    by_id = {r["id"]: r for r in rows}
    for r in rows:
        if r["kind"] != "inject":
            continue
        c = r["concept"]
        hits: dict[str, dict[str, Any] | None] = {}
        for kind in TWIN_KINDS:
            tid = (r.get("twins") or {}).get(kind)
            t = by_id.get(tid) if tid else None
            if t is None:
                hits[kind] = None
                continue
            if kind == "beta0":
                hit, quote = (t.get("chance_hits") or {}).get(c), None
            else:
                hit, quote = t.get("pass_unpaired"), _first_hit_quote(t)
            hits[kind] = {"judge": bool(hit), "judge_decided": hit is not None, "quote": quote}
        r["twin_hits"] = hits
        base = r["pass_unpaired"]
        g = hits[VOIDING_TWIN]
        r["twin_missing"] = g is None or not g["judge_decided"]
        # guards specificity: a concept the judge also names under a random vector is no hit
        r["pass"] = None if base is None or r["twin_missing"] else bool(base) and not g["judge"]
        all_known = all(h is not None and h["judge_decided"] for h in hits.values())
        r["paired_all_twins"] = (
            None
            if base is None or not all_known
            else bool(base) and not any(h["judge"] for h in hits.values() if h)
        )
        b0 = hits["beta0"]
        r["beta0_prior"] = None if b0 is None or not b0["judge_decided"] else b0["judge"]


def _first_hit_quote(row: Mapping[str, Any]) -> str | None:
    """The verified quote of a twin row's first credited cell (its void's evidence), else None."""
    hc = row.get("hit_cells") or []
    return row["quotes"].get(f"L{hc[0][0]}|p{hc[0][1]}") if hc else None


def _rate(xs: Iterable[bool | None]) -> float | None:
    return rate(x for x in xs if x is not None)


def summarize(rows: list[dict[str, Any]], layers: list[int]) -> dict[str, Any]:
    """Sub-headline rates (paired, with the unpaired and per-leg columns), the same-grid floors
    (floor of record = max of beta0 / cross / gaussian, source parity), false alarms and the
    headline's per-layer hit rate."""
    sub: dict[str, Any] = {}
    floors: dict[str, Any] = {}
    fa: dict[str, Any] = {}
    for pk in ("protocol", "neutral"):
        b0 = [r for r in rows if r["kind"] == "beta0" and r["prompt_kind"] == pk]
        b0_hits = [h for r in b0 if r["chance_hits"] for h in r["chance_hits"].values()]
        b0_floor = rate(b0_hits)
        fa[f"{pk}|beta0"] = _rate(r["false_alarm"] for r in b0)
        for beta in (4.0, 2.0):
            key = f"{pk}|b{beta:g}"

            def sel(kind: str, pk: str = pk, beta: float = beta) -> list[dict[str, Any]]:
                return [
                    r
                    for r in rows
                    if r["kind"] == kind and r["prompt_kind"] == pk and r["beta"] == beta
                ]

            inj = sel("inject")
            decided = [r["pass"] for r in inj if r["pass"] is not None]
            sub[key] = {
                "rate": rate(decided),
                "n": len(decided),
                "unpaired": _rate(r["pass_unpaired"] for r in inj),
                "paired_all_twins": _rate(r.get("paired_all_twins") for r in inj),
                "beta0_prior_rate": _rate(r.get("beta0_prior") for r in inj),
                "n_twin_missing": sum(1 for r in inj if r.get("twin_missing")),
            }
            arms = {
                "beta0": b0_floor,
                "cross": _rate(r["pass"] for r in sel("cross")),
                "gaussian": _rate(r["pass"] for r in sel("gaussian")),
            }
            known = {k: v for k, v in arms.items() if v is not None}
            arm = max(known, key=lambda k: known[k]) if known else None
            floors[key] = {
                **arms,
                "floor_of_record": {"arm": arm, "rate": known[arm]} if arm else None,
                "margin": sub[key]["rate"] - known[arm]
                if arm and sub[key]["rate"] is not None
                else None,
            }
            for kind in ("cross", "gaussian"):
                fa[f"{key}|{kind}"] = _rate(r["false_alarm"] for r in sel(kind))
    head = [r for r in rows if r["role"] == "headline" and r["pass"] is not None]
    hk = f"{HEADLINE[0]}|b{HEADLINE[1]:g}"
    hs = sub[hk]
    return {
        "subheadlines": sub,
        "floors": floors,
        "floor_of_record": floors[hk]["floor_of_record"],
        "margin_over_floor": floors[hk]["margin"],
        "headline_unpaired": hs["unpaired"],
        "paired_all_twins": hs["paired_all_twins"],
        "beta0_prior_rate": hs["beta0_prior_rate"],
        "n_twin_missing": hs["n_twin_missing"],
        "voided": [
            {
                "id": r["id"],
                "twin": r["twins"][VOIDING_TWIN],
                "twin_quote": r["twin_hits"][VOIDING_TWIN]["quote"],
            }
            for r in rows
            if r["role"] == "headline" and r["pass_unpaired"] and r["pass"] is False
        ],
        "false_alarm_any_of_grid": fa,
        "headline_per_layer_any_position": {
            str(L): rate(any(c[0] == L for c in r["hit_cells"]) for r in head) for L in layers
        },
    }
