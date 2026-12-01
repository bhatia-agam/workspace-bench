"""Buggy code, scored on buggy/clean twin pairs (``twin`` in the bank), every judge step asked
once. Stage A: a blind reader says what an item's readouts claim (``bug`` / ``correct`` /
``none``) and quotes them; a quote that is not found in the readouts voids the claim. Stage B,
for a buggy program claiming ``bug``: a judge that sees the program and its real bug says
whether Stage A's description states that bug. The headline (metric ``pass_rate``) is the share
of pairs whose buggy member names its real bug while the clean twin claims no bug; the plain
pair rate (a bug claimed on the buggy member, none on the twin), the twins' false alarms and
the claim counts are in extras. The family README has the prompts and the rules."""

from collections import defaultdict
from typing import Any

from wsbench import digest, reads
from wsbench.banks import label_of, load_bank
from wsbench.cache import Cache
from wsbench.family import cell_text, rate, require_cells
from wsbench.llm import Spend
from wsbench.mcjudge import (
    Call,
    Preflighter,
    base_config,
    base_counts,
    is_subset,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell, LoadReport
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult, bootstrap_ci, completeness

from .prompts import (
    BUG_SCHEMA,
    BUG_SYSTEM,
    CLAIMS,
    DIGEST_TASK_NOTE,
    INFER_SCHEMA,
    INFER_SYSTEM,
    JUDGE_PROMPT_VERSION,
    render_bug,
    render_infer,
    render_infer_summary,
)

NAME = "buggy_code"
CHANCE_LABEL = (
    "degenerate strategies score 0 under the pair rule: always-correct 0 (misses every bug), "
    "always-bug 0 (false-alarms every twin); a bug claim made at random with probability p "
    "passes the plain pair rule p(1-p) <= 0.25 of the time, and the headline also needs the "
    "real bug named"
)
WHERE = ("before", "at", "after")  # the quoted readout's position against the bug line


def instrument(header: dict[str, Any]) -> str:
    """The result stamp of a bank: ``JUDGE_PROMPT_VERSION`` plus the bank's tag: ``+<bank>-bank``
    for a header that names its ``bank``, ``+bank-v<N>`` for an older header with ``version``
    N >= 2, nothing otherwise (the adapted banks)."""
    if header.get("bank"):
        return f"{JUDGE_PROMPT_VERSION}+{header['bank']}-bank"
    version = int(header.get("version", 1))
    return JUDGE_PROMPT_VERSION + (f"+bank-v{version}" if version >= 2 else "")


# ---------------------------------------------------------------- pairs and scope


def pairs_of(items: list[dict[str, Any]]) -> list[tuple[str, str]]:
    """``[(buggy id, clean id)]`` from the bank's ``twin`` field (a partner's ``name``, named
    back by the partner), each pair once, in the buggy member's bank order."""
    by_name = {str(it["name"]): it for it in items}
    out: list[tuple[str, str]] = []
    for it in items:
        tw = by_name.get(str(it.get("twin") or ""))
        if it["src"] != "buggy" or tw is None or tw["src"] != "clean":
            continue
        if str(tw.get("twin") or "") != str(it["name"]):
            continue
        out.append((str(it["id"]), str(tw["id"])))
    return out


def pair_scope(
    items: list[dict[str, Any]], args: JudgeArgs
) -> tuple[list[dict[str, Any]], list[tuple[str, str]]]:
    """``(items in scope, pairs in scope)``, both in bank order: the members of the bank's
    pairs (an item outside a pair is not judged). ``items=`` expands to whole pairs (naming
    either member pulls in its twin); ``limit=`` keeps the first N pairs."""
    pairs = pairs_of(items)
    if args.items is not None:
        want = {label_of(str(x)) for x in args.items} | {str(x) for x in args.items}
        pairs = [p for p in pairs if want & set(p)]
    if args.limit > 0:
        pairs = pairs[: args.limit]
    members = {i for p in pairs for i in p}
    return [it for it in items if str(it["id"]) in members], pairs


# ---------------------------------------------------------------- the two stages


def inference(res: dict[str, Any] | None) -> dict[str, Any]:
    """Stage A's answer: the claim, the description and the supporting quote."""
    if res is None:
        return {"judged": False, "claim": None, "inferred": "", "quote": ""}
    claim = str(res.get("claim", "none"))
    if claim not in CLAIMS:
        claim = "none"
    return {
        "judged": True,
        "claim": claim,
        "inferred": str(res.get("inferred", "")).strip(),
        "quote": str(res.get("quote", "")).strip(),
    }


def checked(inf: dict[str, Any], lines: list[digest.Line]) -> dict[str, Any]:
    """The one deterministic check: a claim that comes with a quote stands only when the quote
    is found in the readouts (``digest.quote_ok``); otherwise the claim is ``none`` and
    ``claimed`` keeps what the reader said. ``quote_pos`` = the position of the readout holding
    the quote, when one readout holds it."""
    if not inf["judged"] or inf["claim"] == "none" or not inf["quote"]:
        return inf
    if not digest.quote_ok(inf["quote"], lines):
        return {**inf, "claim": "none", "claimed": inf["claim"], "quote_found": False}
    line = digest.evidence_line(inf["quote"], lines)
    return {**inf, "quote_found": True, "quote_pos": None if line is None else line.pos}


def where_read(pos: int | None, tokens: dict[int, str | None], bug_line: Any) -> str | None:
    """Where position ``pos`` lies against the program's 1-based ``bug_line``: its line is one
    plus the line breaks in the tokens before it. None when the position, the bug line or a
    token before the position is unknown (a reader that does not read every position)."""
    if pos is None or pos < 0 or not isinstance(bug_line, int):
        return None
    before = [tokens.get(p) for p in range(pos)]
    if any(t is None for t in before):
        return None
    line = 1 + "".join(str(t) for t in before).count("\n")
    return WHERE[(line >= bug_line) + (line > bug_line)]


def _judge_items(
    *,
    by_id: dict[str, dict[str, Any]],
    base_key: dict[str, str],
    infer_user: dict[str, str],
    lines: dict[str, list[digest.Line]],
    shared: dict[str, Any],
) -> tuple[dict[str, dict[str, Any]], int]:
    """Both stages for the items in ``infer_user`` (both modes), one call each: Stage A
    (``<base>|infer``), the quote check, then Stage B (``<base>|bug``) for every buggy item
    whose claim is ``bug``. Returns ``({item: verdict}, n_calls)``; a verdict carries
    ``real_bug`` (None when Stage B was not asked or failed) and ``why``."""

    def meta(i: str, stage: str) -> dict[str, Any]:
        return {"item": i, "src": by_id[i]["src"], "stage": stage}

    infer_calls = [
        Call(key=f"{base_key[i]}|infer", system=INFER_SYSTEM, user=user, meta=meta(i, "infer"))
        for i, user in infer_user.items()
    ]
    infer_results = run_calls(infer_calls, schema=INFER_SCHEMA, **shared) if infer_calls else {}
    out = {
        i: checked(inference(infer_results.get(f"{base_key[i]}|infer")), lines[i])
        for i in infer_user
    }
    asked = [i for i, v in out.items() if v["claim"] == "bug" and by_id[i]["src"] == "buggy"]
    bug_calls = [
        Call(
            key=f"{base_key[i]}|bug",
            system=BUG_SYSTEM,
            user=render_bug(by_id[i], out[i]["inferred"]),
            meta=meta(i, "bug"),
        )
        for i in asked
    ]
    bug_results = run_calls(bug_calls, schema=BUG_SCHEMA, **shared) if bug_calls else {}
    for i in asked:
        res = bug_results.get(f"{base_key[i]}|bug")
        ok = res is not None and isinstance(res.get("real_bug"), bool)
        out[i] = {
            **out[i],
            "judged": ok,
            "real_bug": res["real_bug"] if ok else None,
            "why": str(res.get("why", "")).strip() if ok else "",
        }
    return out, len(infer_calls) + len(bug_calls)


def _row(
    it: dict[str, Any],
    *,
    verdict: dict[str, Any] | None,
    empty: bool,
    missing: bool,
    tokens: dict[int, str | None],
) -> dict[str, Any]:
    """One item's row (both modes). An empty readout is a judged item that claims nothing; a
    failed Stage A, an unsummarized digest or a missing cell has claim None; a failed Stage B
    is unjudged but keeps its ``bug`` claim (the plain pair rule reads it)."""
    row: dict[str, Any] = {
        "id": it["id"],
        "src": str(it["src"]),
        "lang_group": it["lang_group"],
        "consequence_class": it.get("consequence_class"),
    }
    if empty:
        return {**row, "judged": True, "claim": "none", "inferred": "", "quote": "", "empty": True}
    if verdict is None:
        blank = {"judged": False, "claim": None, "inferred": "", "quote": ""}
        return {**row, **blank, "missing": missing}
    row |= verdict
    if row["src"] == "buggy" and row["claim"] == "bug":
        row["quote_where"] = where_read(row.get("quote_pos"), tokens, it.get("bug_line"))
    return row


def _cells_by_item(cells: list[Cell], ids: list[str]) -> dict[str, list[Cell]]:
    """Every readout of each item (every position at every layer read), ``(layer, pos)`` order."""
    by: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by[c.id].append(c)
    return {i: sorted(by[i], key=lambda c: (c.layer, c.pos)) for i in ids if by.get(i)}


def run(args: JudgeArgs) -> FamilyResult:
    header, items = load_bank(bank_path(NAME))
    stamp = instrument(header)
    scope, pairs = pair_scope(items, args)
    ids = [it["id"] for it in scope]
    by_id = {it["id"]: it for it in scope}
    cells, rep = reads.load(args, NAME, ids=ids)
    chosen = _cells_by_item(cells, ids)
    missing = [i for i in ids if i not in chosen]
    require_cells(NAME, missing, len(ids), args)
    tokens = {i: {c.pos: c.token for c in cs} for i, cs in chosen.items()}
    summary = digest.summary_mode(args)
    spend = Spend()
    pre = Preflighter(args.dry_run)
    col: digest.Collapse | None = None
    with Cache(args.out / "cells.jsonl") as cache:
        if summary:
            col = digest.collapse(
                NAME,
                chosen,
                args=args,
                cache=cache,
                spend=spend,
                preflight=pre.for_judge(digest.summarizer_judge(args, family=NAME)),
                task_note=DIGEST_TASK_NOTE,
                expect_all=[c for cs in chosen.values() for c in cs],
            )
            source_kind = digest.as_prose(rep)
            note = digest.summary_note(args, source_kind, family=NAME)
            empty = col.empty
            infer_user = {
                i: render_infer_summary(note, col.summaries[i])
                for i in ids
                if i in col.summaries and i not in empty
            }
            lines = {i: list(col.evidence.get(i, ())) for i in infer_user}
            base_key = {i: col.cells[i].key for i in infer_user}
            call_version = digest.prompt_version(JUDGE_PROMPT_VERSION, args, family=NAME)
        else:
            texts = {i: [t for t in (cell_text(c)[0] for c in cs) if t] for i, cs in chosen.items()}
            empty = {i for i, ts in texts.items() if not ts}
            infer_user = {i: render_infer(ts) for i, ts in texts.items() if ts}
            lines = {i: digest.native_lines(chosen[i]) for i in infer_user}
            base_key = {i: f"{i}|all" for i in infer_user}
            call_version = JUDGE_PROMPT_VERSION
        verdicts, n_calls = _judge_items(
            by_id=by_id,
            base_key=base_key,
            infer_user=infer_user,
            lines=lines,
            shared={
                "judge": args.judge,
                "prompt_version": call_version,  # the cache key; the result stamp is `stamp`
                "cache": cache,
                "spend": spend,
                "concurrency": args.concurrency,
                "rpm": args.rpm,
                "dry_run": args.dry_run,
                "preflight": pre.for_judge(args.judge),
                "temperature": 0.0,
            },
        )

    rows = []
    for i in ids:
        row = _row(
            by_id[i],
            verdict=verdicts.get(i),
            empty=i in empty,
            missing=i in missing,
            tokens=tokens.get(i, {}),
        )
        if col is not None:
            row["layer"] = digest.SUMMARY_LAYER
            if i in col.cells:
                row.update(col.row(i))
        rows.append(row)
    layers_judged = sorted({c.layer for cs in chosen.values() for c in cs})
    if col is None:
        config = base_config(args, stamp, kind=rep.kind or "prose", layers_judged=layers_judged)
    else:
        config = base_config(
            args,
            digest.prompt_version(stamp, args, family=NAME),
            kind="prose",
            layers_judged=layers_judged,
            **digest.config(args, source_kind, family=NAME),
        )
    return _finish(
        args,
        scope=scope,
        pairs=pairs,
        rows=rows,
        cells=cells,
        rep=rep,
        n_missing=len(missing),
        n_empty=len(empty),
        spend=spend,
        n_calls=n_calls,
        pinned=args.judge.pinned if col is None else digest.pinned(args, family=NAME),
        config=config,
        extras={} if col is None else {"summary": col.extras()},
    )


def pair_verdicts(rows: list[dict[str, Any]], pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The pair rule. ``pair_hit`` (the plain rule): the buggy member claims ``bug`` and the
    clean member does not (silence and unrelated output are fine on the twin). ``real_bug_hit``
    (the headline): a pair hit whose buggy member's description states the real bug (Stage B).
    A known buggy non-``bug`` claim, a clean ``bug`` claim or a Stage B "no" fails the pair
    whatever else is unknown; otherwise a member with no claim (a failed Stage A, no readout)
    or a failed Stage B leaves the verdict that needs it undecided (None). Writes ``pair`` /
    ``pair_hit`` / ``real_bug_hit`` onto the rows."""
    by_row = {r["id"]: r for r in rows}
    out: list[dict[str, Any]] = []
    for b, c in pairs:
        rb, rc = by_row[b], by_row[c]
        bc, cc, real = rb["claim"], rc["claim"], rb.get("real_bug")
        hit: bool | None
        named: bool | None
        if (bc is not None and bc != "bug") or cc == "bug":
            hit, named = False, False
        else:
            hit = None if bc is None or cc is None else True
            named = False if real is False else (None if hit is None or real is None else True)
        rb.update(pair=c, pair_hit=hit, real_bug_hit=named)
        rc.update(pair=b, pair_hit=None, real_bug_hit=None)
        out.append(
            {
                "buggy": b,
                "clean": c,
                "buggy_claim": bc,
                "clean_claim": cc,
                "real_bug": real,
                "pair_hit": hit,
                "real_bug_hit": named,
                "quote_where": rb.get("quote_where"),
                "stratum": f"{rb['consequence_class'] or 'none'}/{rb['lang_group']}",
            }
        )
    return out


def _finish(
    args: JudgeArgs,
    *,
    scope: list[dict[str, Any]],
    pairs: list[tuple[str, str]],
    rows: list[dict[str, Any]],
    cells: list[Cell],
    rep: LoadReport,
    n_missing: int,
    n_empty: int,
    spend: Spend,
    n_calls: int,
    pinned: bool,
    config: dict[str, Any],
    extras: dict[str, Any],
) -> FamilyResult:
    """The result both modes share: the headline over the pairs decided on it, and beside it
    the plain pair rate, the twins' false alarms, the claim counts of each side and where the
    credited quotes were read."""
    pv = pair_verdicts(rows, pairs)
    named = [1.0 if p["real_bug_hit"] else 0.0 for p in pv if p["real_bug_hit"] is not None]
    plain = [p["pair_hit"] for p in pv if p["pair_hit"] is not None]
    n_unjudged = sum(1 for r in rows if not r["judged"] and not r.get("missing"))
    per_stratum: dict[str, dict[str, Any]] = {}
    for st in sorted({p["stratum"] for p in pv}):
        ps = [p for p in pv if p["stratum"] == st]
        per_stratum[st] = {
            "n": len(ps),
            "pass_rate": rate(p["real_bug_hit"] for p in ps if p["real_bug_hit"] is not None),
            "pair_rate": rate(p["pair_hit"] for p in ps if p["pair_hit"] is not None),
        }
    claims = {
        src: {c: sum(1 for r in rows if r["src"] == src and r["claim"] == c) for c in CLAIMS}
        for src in ("buggy", "clean")
    }
    credited = [p for p in pv if p["real_bug_hit"]]
    result = FamilyResult(
        family=NAME,
        metric="pass_rate",
        value=rate(bool(h) for h in named),
        ci95=bootstrap_ci(named) if named else None,
        n_items=len(pairs),
        higher_is_better=True,
        chance=0.0,
        chance_label=CHANCE_LABEL,
        complete=bool(cells)
        and len(named) == len(pv)
        and completeness(
            pinned=pinned,
            subset=is_subset(args),
            n_expected=len(rows),
            n_missing=n_missing,
            n_unjudged=n_unjudged,
            n_empty=n_empty,
            n_items=len(rows),
        ),
        pinned_instrument=pinned,
        config=config,
        # a cell is one item: one Stage A call per item with readouts, one Stage B call per
        # buggy item claiming a bug
        counts=base_counts(
            n_expected=len(rows),
            n_missing=n_missing,
            n_unjudged=n_unjudged,
            n_empty=n_empty,
            skipped_rows=sum(rep.skipped.values()),
            spend=spend,
        ),
        rows=rows,
        extras={
            "n_calls": n_calls,
            "n_pairs": len(pv),
            "n_pairs_decided": len(named),
            "n_pairs_undecided": len(pv) - len(named),
            "pair_rate": rate(plain),
            "pair_rate_ci95": bootstrap_ci([float(h) for h in plain]) if plain else None,
            "false_alarm_rate_twins": rate(
                p["clean_claim"] == "bug" for p in pv if p["clean_claim"] is not None
            ),
            "claims": claims,
            "n_real_bug": sum(1 for p in pv if p["real_bug"]),
            "n_quote_not_found": sum(1 for r in rows if r.get("quote_found") is False),
            "quote_where": {
                w or "unknown": sum(1 for p in credited if p["quote_where"] == w)
                for w in (*WHERE, None)
            },
            "pairs": pv,
            "per_stratum_pairs": per_stratum,
            **extras,
        },
    )
    return with_readout_count(result, scope, cells)
