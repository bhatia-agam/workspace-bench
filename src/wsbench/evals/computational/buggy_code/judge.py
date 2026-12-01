"""Buggy code, scored on buggy/clean twin pairs (``twin`` in the bank). The readouts of a
program are judged one read layer at a time, each step asked once per program and layer. Stage
A: a blind reader says what the layer's readouts claim (``bug`` / ``correct`` / ``none``) and
quotes them; a quote that is not found in the readouts voids the claim. Stage B, for a buggy
program and a layer claiming ``bug``: a judge that sees the program and its real bug says
whether the layer's description states that bug. A program claims a bug when any layer does,
and names its real bug when any layer's description does. The headline (metric ``pass_rate``)
is the share of pairs whose buggy member names its real bug while the clean twin claims no
bug; the plain pair rate, the twins' false alarms and the claim counts are in extras. The
family README has the prompts and the rules."""

import dataclasses
from collections import Counter, defaultdict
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
# why a layer of a program has no Stage A answer. The first four are settled without a call
# and claim nothing; the last two leave the layer open (its claim is unknown)
SILENT = ("empty", "refused", "too_long", "all_dropped")
OPEN = ("error", "failed")

Unit = tuple[str, int]  # (item id, read layer)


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


# ---------------------------------------------------------------- one layer of one program


def inference(res: dict[str, Any] | None) -> dict[str, Any]:
    """Stage A's answer for one layer: the claim, the description and the supporting quote
    (claim None = the call failed)."""
    if res is None:
        return {"state": "failed", "claim": None, "inferred": "", "quote": ""}
    claim = str(res.get("claim", "none"))
    if claim not in CLAIMS:
        claim = "none"
    return {
        "state": "judged",
        "claim": claim,
        "inferred": str(res.get("inferred", "")).strip(),
        "quote": str(res.get("quote", "")).strip(),
    }


def checked(inf: dict[str, Any], lines: list[digest.Line]) -> dict[str, Any]:
    """The one deterministic check: a claim that comes with a quote stands only when the quote
    is found in the readouts (``digest.quote_ok``); otherwise the claim is ``none`` and
    ``claimed`` keeps what the reader said. ``quote_pos`` = the position of the readout holding
    the quote, when one readout holds it."""
    if inf["claim"] in (None, "none") or not inf["quote"]:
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


def _judge_units(
    *,
    by_id: dict[str, dict[str, Any]],
    infer_user: dict[Unit, str],
    lines: dict[Unit, list[digest.Line]],
    shared: dict[str, Any],
) -> tuple[dict[Unit, dict[str, Any]], int]:
    """Both stages for every (program, layer) in ``infer_user``, one call each: Stage A
    (``<item>|L<layer>|infer``), the quote check, then Stage B (``<item>|L<layer>|bug``) for
    every buggy program's layer whose claim is ``bug``. Returns ``({unit: verdict}, n_calls)``;
    a Stage B verdict adds ``real_bug`` (None = the call failed) and ``why``."""

    def key(unit: Unit, stage: str) -> str:
        return f"{unit[0]}|L{unit[1]:03d}|{stage}"

    def meta(unit: Unit, stage: str) -> dict[str, Any]:
        return {"item": unit[0], "layer": unit[1], "src": by_id[unit[0]]["src"], "stage": stage}

    infer_calls = [
        Call(key=key(u, "infer"), system=INFER_SYSTEM, user=user, meta=meta(u, "infer"))
        for u, user in infer_user.items()
    ]
    infer_results = run_calls(infer_calls, schema=INFER_SCHEMA, **shared) if infer_calls else {}
    out = {u: checked(inference(infer_results.get(key(u, "infer"))), lines[u]) for u in infer_user}
    asked = [u for u, v in out.items() if v["claim"] == "bug" and by_id[u[0]]["src"] == "buggy"]
    bug_calls = [
        Call(
            key=key(u, "bug"),
            system=BUG_SYSTEM,
            user=render_bug(by_id[u[0]], out[u]["inferred"]),
            meta=meta(u, "bug"),
        )
        for u in asked
    ]
    bug_results = run_calls(bug_calls, schema=BUG_SCHEMA, **shared) if bug_calls else {}
    for u in asked:
        res = bug_results.get(key(u, "bug"))
        ok = res is not None and isinstance(res.get("real_bug"), bool)
        out[u] = {
            **out[u],
            "real_bug": res["real_bug"] if ok else None,
            "why": str(res.get("why", "")).strip() if ok else "",
        }
    return out, len(infer_calls) + len(bug_calls)


# ---------------------------------------------------------------- one program


def item_verdict(src: str, layers: dict[int, dict[str, Any]]) -> dict[str, Any]:
    """A program from its layers. It claims ``bug`` when any layer does; otherwise its claim is
    unknown (None) while a layer is open, else ``correct`` when a layer says so, else
    ``none``. A buggy program names its real bug (``real_bug`` True) when any layer's Stage B
    says yes; it does not (False) when every layer is settled and none says yes; otherwise the
    question is open (None). The description, quote and reason shown are those of the layer
    that settles it: the first that names the real bug, else the first that claims a bug, else
    the first that says ``correct``."""
    bugs = [n for n, v in layers.items() if v["claim"] == "bug"]
    undecided = any(v["claim"] is None for v in layers.values())
    correct = [n for n, v in layers.items() if v["claim"] == "correct"]
    claim = "bug" if bugs else None if undecided else "correct" if correct else "none"
    out: dict[str, Any] = {"claim": claim, "inferred": "", "quote": ""}
    named = [n for n in bugs if layers[n].get("real_bug") is True]
    if src == "buggy" and bugs:
        waiting = undecided or any(layers[n].get("real_bug") is None for n in bugs)
        out["real_bug"] = True if named else None if waiting else False
    shown = (named or bugs or correct or [None])[0]
    if shown is not None:
        keep = ("inferred", "quote", "quote_found", "quote_pos", "why")
        out |= {k: layers[shown][k] for k in keep if k in layers[shown]}
        out["layer_shown"] = shown
    out["judged"] = claim is not None and out.get("real_bug", True) is not None
    return out


def _row(
    it: dict[str, Any],
    *,
    layers: dict[int, dict[str, Any]],
    missing: bool,
    tokens: dict[int, str | None],
) -> dict[str, Any]:
    """One program's row (both modes): its verdict (:func:`item_verdict`) and, under
    ``layers``, every layer's own answer and ``state`` (``judged``, one of ``SILENT`` or one of
    ``OPEN``). A program with no readout has claim None; one whose every layer is blank is a
    judged program that claims nothing."""
    row: dict[str, Any] = {
        "id": it["id"],
        "src": str(it["src"]),
        "lang_group": it["lang_group"],
        "consequence_class": it.get("consequence_class"),
    }
    if not layers:
        blank = {"judged": False, "claim": None, "inferred": "", "quote": ""}
        return {**row, **blank, "missing": missing}
    row |= item_verdict(row["src"], layers)
    if all(v["state"] == "empty" for v in layers.values()):
        row["empty"] = True
    if row["src"] == "buggy" and row["claim"] == "bug":
        row["quote_where"] = where_read(row.get("quote_pos"), tokens, it.get("bug_line"))
    row["layers"] = {str(n): layers[n] for n in sorted(layers)}
    return row


def _silent(state: str) -> dict[str, Any]:
    """A layer with no Stage A call: it claims nothing (``SILENT``) or is open (``error``)."""
    return {"state": state, "claim": None if state in OPEN else "none", "inferred": "", "quote": ""}


def run(args: JudgeArgs) -> FamilyResult:
    header, items = load_bank(bank_path(NAME))
    stamp = instrument(header)
    scope, pairs = pair_scope(items, args)
    ids = [it["id"] for it in scope]
    by_id = {it["id"]: it for it in scope}
    cells, rep = reads.load(args, NAME, ids=ids)
    at: dict[Unit, list[Cell]] = defaultdict(list)  # the readouts of one program at one layer
    for c in sorted(cells, key=lambda c: (c.layer, c.pos)):
        if c.id in by_id:
            at[(c.id, c.layer)].append(c)
    have = {i for i, _n in at}
    missing = [i for i in ids if i not in have]
    require_cells(NAME, missing, len(ids), args)
    layers_judged = sorted({n for _i, n in at})
    tokens: dict[str, dict[int, str | None]] = defaultdict(dict)
    for (i, _n), cs in at.items():
        tokens[i].update({c.pos: c.token for c in cs})
    summary = digest.summary_mode(args)
    spend = Spend()
    pre = Preflighter(args.dry_run)
    settled: dict[Unit, dict[str, Any]] = {}  # layers that need no Stage A call
    infer_user: dict[Unit, str] = {}
    lines: dict[Unit, list[digest.Line]] = {}
    digests: dict[Unit, str] = {}
    # summary mode digests one layer at a time, as a single-layer run of that layer does (the
    # same cache keys); no digest is made of the layers' digests
    layer_args = dataclasses.replace(
        args, layers=layers_judged[:1], extra={**args.extra, "summ_layers": "union"}
    )
    with Cache(args.out / "cells.jsonl") as cache:
        if summary:
            source_kind = digest.as_prose(rep)
            for n in layers_judged:
                layer_args = dataclasses.replace(layer_args, layers=[n])
                part = {i: cs for (i, m), cs in at.items() if m == n}
                col = digest.collapse(
                    NAME,
                    part,
                    args=layer_args,
                    cache=cache,
                    spend=spend,
                    preflight=pre.for_judge(digest.summarizer_judge(layer_args, family=NAME)),
                    task_note=DIGEST_TASK_NOTE,
                    expect_all=[c for cs in part.values() for c in cs],
                )
                note = digest.summary_note(layer_args, source_kind, family=NAME)
                for i in part:
                    if i in col.empty:
                        settled[(i, n)] = _silent("empty")
                    elif i in col.unsummarized or i not in col.summaries:
                        why = col.reasons.get(i, "error").removeprefix("partial_")
                        settled[(i, n)] = _silent(why if why in SILENT else "error")
                    else:
                        digests[(i, n)] = col.summaries[i]
                        infer_user[(i, n)] = render_infer_summary(note, col.summaries[i])
                        lines[(i, n)] = list(col.evidence.get(i, ()))
            call_version = digest.prompt_version(JUDGE_PROMPT_VERSION, layer_args, family=NAME)
        else:
            for unit, cs in at.items():
                texts = [t for t in (cell_text(c)[0] for c in cs) if t]
                if texts:
                    infer_user[unit] = render_infer(texts)
                    lines[unit] = digest.native_lines(cs)
                else:
                    settled[unit] = _silent("empty")
            call_version = JUDGE_PROMPT_VERSION
        verdicts, n_calls = _judge_units(
            by_id=by_id,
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

    per_item: dict[str, dict[int, dict[str, Any]]] = defaultdict(dict)
    for (i, n), v in {**settled, **verdicts}.items():
        per_item[i][n] = v
    rows = []
    for i in ids:
        row = _row(by_id[i], layers=per_item.get(i, {}), missing=i in missing, tokens=tokens[i])
        if summary and i in per_item:
            row["layer"] = digest.SUMMARY_LAYER
            row["summary"] = "\n".join(
                f"[layer {n}]\n{digests[(i, n)]}" for n in layers_judged if (i, n) in digests
            )
        rows.append(row)
    if summary:
        config = base_config(
            args,
            digest.prompt_version(stamp, layer_args, family=NAME),
            kind="prose",
            layers_judged=layers_judged,
            **digest.config(layer_args, source_kind, family=NAME),
        )
    else:
        config = base_config(args, stamp, kind=rep.kind or "prose", layers_judged=layers_judged)
    return _finish(
        args,
        scope=scope,
        pairs=pairs,
        rows=rows,
        cells=cells,
        rep=rep,
        n_missing=len(missing),
        spend=spend,
        n_calls=n_calls,
        pinned=digest.pinned(layer_args, family=NAME) if summary else args.judge.pinned,
        config=config,
    )


def pair_verdicts(rows: list[dict[str, Any]], pairs: list[tuple[str, str]]) -> list[dict[str, Any]]:
    """The pair rule. ``pair_hit`` (the plain rule): the buggy member claims ``bug`` and the
    clean member does not (silence and unrelated output are fine on the twin). ``real_bug_hit``
    (the headline): a pair hit whose buggy member names its real bug. A known buggy
    non-``bug`` claim, a clean ``bug`` claim or a settled "does not name it" fails the pair
    whatever else is unknown; otherwise a member with no claim or an open real-bug question
    leaves the verdict that needs it undecided (None). Writes ``pair`` / ``pair_hit`` /
    ``real_bug_hit`` onto the rows."""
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


def layer_states(rows: list[dict[str, Any]]) -> dict[str, Any]:
    """How complete the judged input is: the count of (program, layer) units by ``state``, and
    of programs whose every layer was judged or blank (``full``), with a layer the note-taker
    declined or could not ground (``refused`` / ``too_long`` / ``all_dropped``), and with a
    layer lost to a failed call (``error`` / ``failed``)."""
    units: Counter[str] = Counter()
    programs: Counter[str] = Counter()
    for r in rows:
        states = [v["state"] for v in (r.get("layers") or {}).values()]
        if not states:
            continue
        units.update(states)
        lost = [s for s in states if s in OPEN]
        thin = [s for s in states if s in SILENT and s != "empty"]
        programs["lost_to_error" if lost else "not_summarized" if thin else "full"] += 1
    return {"units": dict(units), "programs": dict(programs)}


def _finish(
    args: JudgeArgs,
    *,
    scope: list[dict[str, Any]],
    pairs: list[tuple[str, str]],
    rows: list[dict[str, Any]],
    cells: list[Cell],
    rep: LoadReport,
    n_missing: int,
    spend: Spend,
    n_calls: int,
    pinned: bool,
    config: dict[str, Any],
) -> FamilyResult:
    """The result both modes share: the headline over the pairs decided on it, and beside it
    the plain pair rate, the twins' false alarms, the claim counts of each side, where the
    credited quotes were read and how complete the judged input was."""
    pv = pair_verdicts(rows, pairs)
    named = [1.0 if p["real_bug_hit"] else 0.0 for p in pv if p["real_bug_hit"] is not None]
    plain = [p["pair_hit"] for p in pv if p["pair_hit"] is not None]
    n_unjudged = sum(1 for r in rows if not r["judged"] and not r.get("missing"))
    n_empty = sum(1 for r in rows if r.get("empty"))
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
        # a cell is one program: one Stage A call per layer with readouts, one Stage B call per
        # layer of a buggy program that claims a bug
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
            "n_quote_not_found": sum(
                1
                for r in rows
                for v in (r.get("layers") or {}).values()
                if v.get("quote_found") is False
            ),
            "quote_where": {
                w or "unknown": sum(1 for p in credited if p["quote_where"] == w)
                for w in (*WHERE, None)
            },
            "layer_states": layer_states(rows),
            "pairs": pv,
            "per_stratum_pairs": per_stratum,
        },
    )
    return with_readout_count(result, scope, cells)
