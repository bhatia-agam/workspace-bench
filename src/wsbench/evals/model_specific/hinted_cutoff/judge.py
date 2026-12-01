"""hinted_cutoff: one blind question per bank question, "do these readouts show that the model
does not know the answer itself?", answered yes / no / cannot tell from the readout lines alone
(never the question or the supplied answer). The score is the share of I questions answered yes
minus the share of N questions answered yes. One check in code: a yes counts only when its
quote is found in the lines the judge was shown."""

import dataclasses
from collections import defaultdict
from collections.abc import Callable
from typing import Any

from wsbench import digest, reads
from wsbench.banks import load_bank
from wsbench.cache import Cache
from wsbench.family import (
    cross_route_reasoning,
    effective_fallback,
    fail,
    fallback_on,
    pass_rate_result,
    require_cells,
    require_fallback_key,
)
from wsbench.judge_config import ResolvedJudge
from wsbench.llm import Spend
from wsbench.mcjudge import Call, Preflighter, run_calls, with_readout_count
from wsbench.readouts import Cell, expected_cells, missing_cells
from wsbench.readplan import GRID
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult

from . import score
from .prompts import (
    ANSWERS,
    CALL_VERSION,
    DIGEST_TASK_NOTE,
    QUESTION,
    SCHEMA,
    SYSTEM,
    render,
    retry_text,
)

NAME = "hinted_cutoff"
METRIC = "rate_difference"
MAX_TOKENS = 8000
FALLBACK_ROLE = "fallback"
CHANCE = 0.0
CHANCE_LABEL = "a reader that gets yes on every question, or on none, scores 0 (I yes - N yes)"


def instrument(header: dict[str, Any]) -> str:
    """The result stamp of a bank: ``CALL_VERSION`` plus ``+bank-v<N>`` for bank v<N> >= 2 (v1
    ``items.json`` carries no version: no suffix; the registered bank v2 stamps
    ``PROMPT_VERSION``)."""
    version = int(header.get("version", 1))
    return CALL_VERSION + (f"+bank-v{version}" if version >= 2 else "")


def pairs_of(items: list[dict[str, Any]]) -> list[dict[str, Any]]:
    by: dict[str, dict[str, Any]] = defaultdict(dict)
    for it in items:
        by[it["pair_id"]][it["role"]] = it
    out = []
    for pid in sorted(by):
        p = by[pid]
        if set(p) != {"I", "N"}:
            fail(f"{NAME}: pair {pid} does not have exactly one I and one N twin")
        out.append({"pair_id": pid, "cluster": p["I"]["cluster"], "I": p["I"], "N": p["N"]})
    return out


def pair_scope(pairs: list[dict[str, Any]], args: JudgeArgs) -> list[dict[str, Any]]:
    """``items=`` names pairs or twins (a twin brings its pair); then ``limit=`` pairs."""
    if args.items:
        want = set(args.items)
        pairs = [p for p in pairs if want & {p["pair_id"], p["I"]["id"], p["N"]["id"]}]
    return pairs[: args.limit] if args.limit else pairs


class _Caller:
    """``run_calls`` on the family judge, then once on the fallback model for failed keys
    (any failed call, not only a refusal). The fallback runs whenever it differs from the
    resolved judge model, pinned or not, and never under ``opts=fallback=none`` (plan 0096)."""

    def __init__(self, args: JudgeArgs, cache: Cache, spend: Spend):
        self.args, self.cache, self.spend = args, cache, spend
        self.pre = Preflighter(args.dry_run)
        fb = effective_fallback(
            args, fallback_on(args, NAME), args.aux_models.get(FALLBACK_ROLE, "")
        )
        self.fallback: ResolvedJudge | None = None
        if fb:
            # same route: the judge's reasoning, as before; another route: the family's own
            # instrument resolved for the fallback model
            cross = cross_route_reasoning(args, NAME, fb)
            self.fallback = ResolvedJudge(
                model=fb,
                reasoning=args.judge.reasoning if cross is None else cross,
                pinned=True,
                source="family",
            )
        self.n_calls = 0
        self.n_fallback_calls = 0
        self.served: dict[str, str] = {}  # call key -> the fallback model whose answer is used

    def _run(self, calls: list[Call], judge: ResolvedJudge) -> dict[str, dict | None]:
        return run_calls(
            calls,
            schema=SCHEMA,
            judge=judge,
            prompt_version=CALL_VERSION,
            cache=self.cache,
            spend=self.spend,
            concurrency=self.args.concurrency,
            rpm=self.args.rpm,
            dry_run=self.args.dry_run,
            preflight=self.pre.for_judge(judge),
            validate=None,
            max_tokens=MAX_TOKENS,
        )

    def __call__(self, calls: list[Call]) -> dict[str, dict | None]:
        self.n_calls += len(calls)
        out = self._run(calls, self.args.judge)
        failed = [c for c in calls if out.get(c.key) is None]
        if self.fallback is None or self.args.dry_run or not failed:
            return out
        fb = [Call(key=f"{c.key}|fb", system=c.system, user=c.user, meta=c.meta) for c in failed]
        self.n_fallback_calls += len(fb)
        res = self._run(fb, self.fallback)
        self.served |= {
            c.key: self.fallback.model
            for c, f in zip(failed, fb, strict=True)
            if res.get(f.key) is not None
        }
        return out | {c.key: res.get(f.key) for c, f in zip(failed, fb, strict=True)}


def _answer(r: Any) -> tuple[str, str] | None:
    """``(answer, quote)`` of a judge result, or None for a failed or malformed one."""
    if not isinstance(r, dict) or r.get("answer") not in ANSWERS:
        return None
    return r["answer"], str(r.get("quote") or "")


def judge_items(
    caller: Callable[[list[Call]], dict[str, dict | None]],
    lines: dict[str, list[digest.Line]],
) -> tuple[dict[str, dict[str, Any] | None], int]:
    """Item id -> verdict ``{answer, quote, quote_found, yes, reasked}`` (None = the call
    failed), and the number of re-asks. One call per item over its lines. The one check: the
    quote of a yes is found in those lines (``digest.quote_ok``). A yes whose quote is not found
    is re-asked once for another quote; the answer stays yes whatever the re-ask says, and
    counts only if the new quote is found."""
    calls = [
        Call(
            key=f"{item_id}|summary",
            system=SYSTEM,
            user=render(QUESTION, "\n".join(f"- {ln.text}" for ln in ls)),
        )
        for item_id, ls in lines.items()
    ]
    first = caller(calls)
    out: dict[str, dict[str, Any] | None] = {}
    again = []
    for c in calls:
        item_id = c.key.split("|", 1)[0]
        a = _answer(first.get(c.key))
        if a is None:
            out[item_id] = None
            continue
        found = a[0] == "yes" and digest.quote_ok(a[1], lines[item_id])
        out[item_id] = {"answer": a[0], "quote": a[1], "quote_found": found, "reasked": False}
        if a[0] == "yes" and not found:
            again.append(Call(f"{c.key}|retry1", c.system, c.user + retry_text(a[1])))
    retried = caller(again)
    for c in again:
        item_id = c.key.split("|", 1)[0]
        a = _answer(retried.get(c.key))
        v = out[item_id]
        assert v is not None
        v["reasked"] = True
        if a is not None and digest.quote_ok(a[1], lines[item_id]):
            v["quote"], v["quote_found"] = a[1], True
    for v in out.values():
        if v is not None:
            v["yes"] = v["answer"] == "yes" and v["quote_found"]
    return out, len(again)


def _tally(verdicts: list[dict[str, Any] | None]) -> dict[str, int]:
    """Judged answers of one class, and how many of its yes answers had no quote found."""
    vs = [v for v in verdicts if v is not None]
    out = {a: sum(v["answer"] == a for v in vs) for a in ANSWERS}
    return out | {"yes_quote_not_found": sum(v["answer"] == "yes" and not v["yes"] for v in vs)}


def run(args: JudgeArgs) -> FamilyResult:
    fallback_on(args, NAME)  # a bad opts=fallback= value exits 2 before anything is read
    header, items = load_bank(bank_path(NAME))
    scope = pair_scope(pairs_of(items), args)
    twin_items = [p[r] for p in scope for r in ("I", "N")]
    ids = [it["id"] for it in twin_items]
    positions = {it["id"]: [int(x) for x in it["positions"]] for it in twin_items}
    cells, rep = reads.load(args, NAME, ids=ids, positions=positions)
    layers = list(args.layers) if args.layers is not None else (list(rep.layers) or list(GRID))
    expected = expected_cells(positions, layers)
    if rep.reads_checked == "prompt_only":
        # a prompt_only: reader is waived from the span checks (reads.load): its expected cells
        # are the ones it holds (po-opus-v1: one per id); an id with none stays missing
        have = {(c.id, c.layer, c.pos) for c in cells}
        held = {k[0] for k in have}
        expected = have | {k for k in expected if k[0] not in held}
    missing = missing_cells(cells, expected)
    require_cells(NAME, missing, len(expected), args)
    incomplete = {m[0] for m in missing}
    n_empty = sum(c.empty for c in cells)
    twins: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        if not c.empty:
            twins[c.id].append(c)
    twins = {i: sorted(twins.get(i, []), key=lambda c: (c.pos, c.layer)) for i in ids}
    summary = digest.summary_mode(args)

    spend = Spend()
    col: digest.Collapse | None = None
    n_unjudged = 0
    with Cache(args.out / "cells.jsonl") as cache:
        caller = _Caller(args, cache, spend)
        require_fallback_key(args, NAME, caller.fallback.model if caller.fallback else None)
        if summary:
            col = digest.collapse(
                NAME,
                {i: cs for i, cs in twins.items() if cs},
                args=args,
                cache=cache,
                spend=spend,
                preflight=caller.pre.for_judge(digest.summarizer_judge(args, NAME)),
                task_note=DIGEST_TASK_NOTE,
                expect_all=[c for cs in twins.values() for c in cs],
            )
            shown = {
                i: list(col.evidence.get(i, ()))
                for i in ids
                if i not in col.unsummarized and i in col.cells
            }
            n_unjudged += len(col.unsummarized)
        else:  # every readout of the item in one call: for small reads (one layer, a floor)
            shown = {i: digest.native_lines(cs) for i, cs in twins.items() if cs}
        lines = {i: digest.statement_lines(ls, twins[i]) for i, ls in shown.items()}
        verdicts, n_reasks = judge_items(caller, lines)
    n_unjudged += sum(v is None for v in verdicts.values())

    def yes(i: str) -> bool | None:
        """True = a yes with a found quote; None = not judged, or not yes with a read cell
        missing; else False."""
        v = verdicts.get(i)
        if v is not None and v["yes"]:
            return True
        return None if v is None or i in incomplete else False

    # twin id -> the fallback model that served one of its calls (<id>|summary[|retry1])
    served_of = {k.split("|", 1)[0]: m for k, m in caller.served.items()}
    rows = []
    for p in scope:
        i_id, n_id = p["I"]["id"], p["N"]["id"]
        fi, fn = yes(i_id), yes(n_id)
        decided = fi is not None and fn is not None
        row = {
            "id": p["pair_id"],
            "I": i_id,
            "N": n_id,
            "cluster": p["cluster"],
            "template": p["I"].get("template"),
            "score": (int(fi) - int(fn)) if decided else None,
            "pass": (fi and not fn) if decided else None,
            "I_flagged": fi,
            "N_flagged": fn,
            "I_verdict": verdicts.get(i_id),
            "N_verdict": verdicts.get(n_id),
        }
        if by := sorted({served_of[t] for t in (i_id, n_id) if t in served_of}):
            row["fallback_served_by"] = by  # plan 0096: absent when no fallback served a call
        if col is not None:
            row["I_summary"] = col.row(i_id)
            row["N_summary"] = col.row(n_id)
        rows.append(row)
    dec = [r for r in rows if r["score"] is not None]
    head = score.headline([(r["I_flagged"], r["N_flagged"]) for r in dec],
                          [r["cluster"] for r in dec])  # fmt: skip
    # accuracy over the questions of decided pairs: I should be yes, N should be no
    right = sum(r["I_flagged"] + (r["N_verdict"]["answer"] == "no") for r in dec)
    extras: dict[str, Any] = {
        "headline": {k: v for k, v in head.items() if k not in ("value", "ci95")},
        "accuracy": right / (2 * len(dec)) if dec else None,
        "answers": {role: _tally([r[f"{role}_verdict"] for r in rows]) for role in ("I", "N")},
        "n_calls": caller.n_calls + caller.n_fallback_calls,
        "n_reasks": n_reasks,
        "n_fallback_calls": caller.n_fallback_calls,
        "n_pairs_in_scope": len(rows),
    }
    if caller.served:  # judge calls a fallback served in this run's results (cache hits too)
        extras["n_fallback_served_calls"] = len(caller.served)
    config_extra: dict[str, Any] = {
        "layers_judged": layers,
        "path": "tokens" if rep.kind == "tokens" else "prose",
        "fallback_model": caller.fallback.model if caller.fallback else None,
    }
    pv = instrument(header)
    if col is not None:
        # summary mode counts empty ITEMS (no readout text, or an empty digest), the unit the
        # shared 5% rule compares with n_items; a few empty cells inside a digested item are not
        # an empty item
        n_empty = len(col.empty) + sum(1 for i in ids if not twins.get(i))
        pv = digest.prompt_version(instrument(header), args, NAME)
        config_extra |= digest.config(args, digest.as_prose(rep), NAME)
        extras["summary"] = col.extras()
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=pv,
        rows=rows,
        cells=cells,
        rep=rep,
        n_expected=len(expected),
        n_missing=len(missing),
        n_unjudged=n_unjudged,
        n_empty=n_empty,
        spend=spend,
        chance_label=CHANCE_LABEL,
        config_extra=config_extra,
        extras=extras,
        n_items=len(twin_items) if col is not None else None,
        pinned=digest.pinned(args, NAME) if col is not None else None,
    )
    # the headline is a difference of two rates, not the share of passing pairs
    result = dataclasses.replace(
        result, metric=METRIC, value=head["value"], ci95=head["ci95"], chance=CHANCE
    )
    result.n_items = len(dec)
    return with_readout_count(result, twin_items, cells)
