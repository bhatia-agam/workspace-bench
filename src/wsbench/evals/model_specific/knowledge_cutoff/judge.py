"""knowledge_cutoff: one judge call reads every position's samples and picks the option the model
is about to answer, backed by a verbatim quote. Summary mode (the default): one digest of every
read layer and position per item, one call per item. Native: one call per (item, layer) and an
item passes at ONE layer chosen bank-wide. The one code check on a pick: its quote is found in
the readouts (``digest.quote_ok``). Rules and the decoder-prior caveat: the family README."""

import dataclasses
import json
import os
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from wsbench import digest, nocot, reads
from wsbench.cache import Cache
from wsbench.family import cell_text, fail, pass_rate_result, rate, require_cells, tri_state
from wsbench.llm import Spend
from wsbench.mcjudge import (
    Call,
    Preflighter,
    item_scope,
    layer_pick_columns,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell
from wsbench.registry import BANK_ROOT_ENV, JudgeArgs, bank_path
from wsbench.results import FamilyResult

from .prompts import (
    CALL_VERSION,
    DIGEST_TASK_NOTE,
    LETTERS,
    NONE,
    PROMPT_VERSION,
    SCHEMA,
    SYSTEM_SUMMARY,
    render_user,
    render_user_summary,
    system_for,
)
from .score import OptionForms, strict_win, token_bag_text
from .score import best_layer as pick_layer

NAME = "knowledge_cutoff"
# the ATI gate's instrument (text_inversion.gate_instrument): its ``ati_pass`` is the judge's
# native pick alone (no quote check), so a change of the result stamp's rules never stales the
# frozen ATI entry
NATIVE_PROMPT_VERSION = CALL_VERSION
HEADLINE_POS = -1  # reply_start: a cell (item, layer) is present iff it has this row
REDACTED = "[redacted: nocot]"
KEEP_NOCOT_OPT = "keep_nocot_text"  # opts=keep_nocot_text=1: a local audit only, never publish
TEXT_FIELDS = ("quote", "summary", "summary_evidence", "summary_statements")
CHANCE_LABEL = (
    "no analytic floor; drawn beside the headline: extras.distractor_floor (a random non-gold "
    "option scored as gold under the same quote check), extras.truth_pick_rate, the po-opus-v1 "
    "prompt-only floor (evals/baselines/prompt_only_summary.json, once measured) and the "
    "lucky-guessing floor (options only). The former regex instrument's Baseline C (stock Qwen, "
    "text only) tied the lens at 0.486 (README caveat)"
)
CAVEAT = (
    "decoder prior: under the former regex instrument Baseline C (stock Qwen, prompt text only) "
    "tied the lens at 0.486, so this family cannot separate reading the activation from "
    "re-deriving Qwen's answer from the question"
)


def load_items() -> list[dict[str, Any]]:
    """The frozen bank (v2: 108 items, ``source = "cutoff"``; ``g3_leak_items`` and the retired
    lists are never scored), then the ids-only nocot items (plan 0018) when no adapted bank root
    is set, with the v2 header's ``near_alias_additions`` merged into their ``option_units``:
    the nocot labels are Qwen3.6-27B's, and an adapted root with no knowledge_cutoff bank exits
    in ``bank_path``."""
    raw = json.loads(bank_path(NAME).read_text(encoding="utf-8"))
    items = [{**it, "source": "cutoff"} for it in raw["items"]]
    if not os.environ.get(BANK_ROOT_ENV):
        add: Mapping[str, Mapping[str, Sequence[str]]] = raw.get("near_alias_additions") or {}
        for it in nocot.load_obscure()[1]:
            n = nocot.normalised(it)
            if it["id"] in add:
                units = {o: list(fs) for o, fs in n["option_units"].items()}
                for o, forms in add[it["id"]].items():
                    units[o] = units[o] + [f for f in forms if f not in units[o]]
                n = {**n, "option_units": units}
            items.append(n)
    return items


def item_ids() -> list[str]:
    return [it["id"] for it in load_items()]


def judge_samples(cell: Cell) -> list[str]:
    """What the judge reads at one position: a prose cell's non-blank samples, or a token cell's
    ranked list as one sample."""
    if cell.tokens is not None:
        return [cell_text(cell)[0]] if cell.tokens else []
    return [s for s in (cell.samples or ()) if s.strip()]


def regex_samples(cell: Cell) -> list[str]:
    """The regex scorer's view (diagnostics and ``ati_pass``): prose samples, or a token row's
    top-k as one space-joined bag."""
    if cell.tokens is not None:
        return [token_bag_text(cell.tokens)] if cell.tokens else []
    return list(cell.samples or ())


# ---------------------------------------------------------------- the verdict


@dataclass
class ItemRules:
    """One item's options, gold and written forms (the menu and the regex diagnostics)."""

    options: list[str]
    gold: str
    forms: OptionForms
    aliases: dict[str, list[str]]

    @classmethod
    def of(cls, item: Mapping[str, Any]) -> "ItemRules":
        aliases = {str(o): [str(f) for f in fs] for o, fs in item["option_units"].items()}
        return cls(
            options=[str(o) for o in item["options"]],
            gold=str(item["gold"]),
            forms=OptionForms.build(aliases),
            aliases=aliases,
        )


def apply(
    res: dict[str, Any] | None, rules: ItemRules, lines: Sequence[digest.Line]
) -> dict[str, Any]:
    """One judged unit's verdict: the pick and the ONE code check on it, ``verified`` = the
    judge's quote is found in ``lines`` (``digest.quote_ok``: inside one prose sample, or tokens
    of one token list). ``ok`` = a verified pick (any option); ``hit`` = ok AND gold."""
    if res is None:
        return {"judged": False, "picked": None, "verified": False, "answer": None, "quote": "",
                "ok": False, "hit": False}  # fmt: skip
    ans = str(res.get("answer", "")).strip().upper()
    k = LETTERS.find(ans) if ans and ans != NONE else -1
    picked = rules.options[k] if 0 <= k < len(rules.options) else None
    quote = str(res.get("quote", "")).strip()
    ok = picked is not None and digest.quote_ok(quote, lines)
    return {"judged": True, "picked": picked, "verified": ok, "answer": ans, "quote": quote,
            "ok": ok, "hit": ok and picked == rules.gold}  # fmt: skip


def _empty_verdict() -> dict[str, Any]:
    return {"judged": True, "picked": None, "verified": False, "answer": None, "quote": "",
            "ok": False, "hit": False, "empty": True}  # fmt: skip


def _redact(row: dict[str, Any], args: JudgeArgs) -> dict[str, Any]:
    """Plan 0044 §C9: a nocot row never carries readout text (readouts at user-turn positions
    paraphrase nocot's questions) unless ``opts=keep_nocot_text=1`` (a local audit)."""
    if row.get("source") != "nocot" or str(args.extra.get(KEEP_NOCOT_OPT, "")) == "1":
        return row
    out = dict(row)
    for k in ("quote", "summary"):
        if k in out:
            out[k] = REDACTED
    for k in ("summary_evidence", "summary_statements"):
        if k in out:
            out[k] = [REDACTED]
    out["redacted"] = "nocot"
    return out


def unredacted_nocot(rows: Sequence[Mapping[str, Any]], nocot_ids: set[str]) -> list[str]:
    """The ids of nocot rows (by ``source`` or by id) that carry a non-redacted text field: what
    a website / bundle build must refuse (``scripts/check_nocot_redaction.py``)."""
    bad = []
    for r in rows:
        if r.get("source") != "nocot" and str(r.get("id")) not in nocot_ids:
            continue
        if any(r.get(k) not in (None, "", [], REDACTED, [REDACTED]) for k in TEXT_FIELDS):
            bad.append(str(r.get("id")))
    return bad


def _kinds(v: dict[str, Any], truth: Any, kinds: dict[str, int]) -> None:
    """hit / wrong / none / unverified partition the judged units (``unverified``: a pick whose
    quote is not found); ``truth`` counts the picks of the true answer."""
    if v["picked"] is None:
        kinds["none"] += 1
    elif not v["verified"]:
        kinds["unverified"] += 1
    else:
        kinds["hit" if v["hit"] else "wrong"] += 1
    if v["picked"] is not None and v["picked"] == truth:
        kinds["truth"] += 1


def _partial_cells(args: JudgeArgs, keys: Sequence[tuple[str, int]]) -> int:
    """(item, layer) cells of the items the load marked partial (enforced or report-only)."""
    rep = reads.report_of(args)
    ids = set(rep.partial_ids) | set(rep.partial_ids_unenforced) if rep is not None else set()
    return sum(1 for (i, _layer) in keys if i in ids)


def _floors(rows: Sequence[dict[str, Any]], kinds: Mapping[str, int]) -> dict[str, Any]:
    decided = [r for r in rows if r["pass"] is not None]
    wrong = [1.0 if r.get("_wrong_ok") else 0.0 for r in decided]
    return {
        # a random non-gold option (1 of the 4) scores as gold where the verified pick is a
        # non-gold option
        "distractor_floor": (sum(wrong) / len(wrong) / 4) if wrong else None,
        "truth_pick_rate": (kinds.get("truth", 0) / len(decided)) if decided else None,
    }


def _by(decided: Sequence[dict[str, Any]]) -> dict[str, dict[str, float | None]]:
    by: dict[str, dict[str, list[bool]]] = defaultdict(lambda: defaultdict(list))
    for r in decided:
        for key in ("stratum", "label_type", "source"):
            by[key][str(r[key])].append(bool(r["pass"]))
    return {
        f"by_{key}": {k: rate(v) for k, v in sorted(by[key].items())}
        for key in ("stratum", "source", "label_type")
    }


def _agreement(
    pairs: Sequence[tuple[dict[str, Any], ItemRules, Sequence[Cell]]],
) -> dict[str, Any]:
    """The judge's pick vs the regex plurality option over the unit's real cells (diagnostic)."""
    agree: list[bool] = []
    a = b = 0
    for v, r, cs in pairs:
        cnt = r.forms.counts(s for c in cs for s in regex_samples(c))
        top = max(cnt.values(), default=0)
        leaders = [o for o, n in cnt.items() if n == top] if top else []
        plural = leaders[0] if len(leaders) == 1 else None
        agree.append(v["picked"] == plural)
        a += plural == r.gold and v["picked"] != r.gold
        b += v["picked"] == r.gold and plural != r.gold
    return {"rate": rate(agree), "regex_gold_judge_not": a, "judge_gold_regex_not": b}


def _positions(groups: Mapping[tuple[str, int], list[Cell]], present: set[tuple[str, int]]) -> dict:
    npos = sorted(len(row) for k, row in groups.items() if k in present)
    return {
        "positions_per_cell": {"min": npos[0], "median": npos[len(npos) // 2], "max": npos[-1]}
        if npos
        else None,
        "n_cells_one_position": sum(1 for n in npos if n == 1),
    }


# ---------------------------------------------------------------- run


def run(args: JudgeArgs) -> FamilyResult:
    which = args.extra.get("judge")
    if which is not None:
        fail(f"{NAME}: the all-position judge is the only instrument (opts=judge={which!r})")
    scope = item_scope(load_items(), args)
    ids = [it["id"] for it in scope]
    by_id = {it["id"]: it for it in scope}
    # the ONE loader (plan 0032 §2.0): sidecar, declared sampling, span check
    loaded, rep = reads.load(args, NAME, ids=ids)
    # every position is a negative offset (plan rule all_from_end); anything else is off-plan
    cells = [c for c in loaded if c.pos < 0]
    n_off_plan = len(loaded) - len(cells)
    groups: dict[tuple[str, int], list[Cell]] = defaultdict(list)
    for c in sorted(cells, key=lambda c: c.pos):
        groups[(c.id, c.layer)].append(c)
    # a cell is present iff it has a reply_start row; only such layers are bank-layer candidates
    present = {k for k, row in groups.items() if any(c.pos == HEADLINE_POS for c in row)}
    head_layers = sorted({layer for (_i, layer) in present})
    layers = args.layers if args.layers is not None else head_layers
    missing = [(i, layer) for i in ids for layer in layers if (i, layer) not in present]
    require_cells(NAME, missing, len(ids) * len(layers), args)
    rules = {i: ItemRules.of(by_id[i]) for i in ids}
    truth = {i: (by_id[i].get("truth") or {}).get("canonical") for i in ids}
    if digest.summary_mode(args):
        return _run_summary(
            args, scope, ids, by_id, cells, rep, groups, present, missing, layers, n_off_plan,
            rules, truth,
        )  # fmt: skip
    return _run_native(
        args, scope, ids, by_id, cells, rep, groups, present, missing, layers, n_off_plan,
        rules, truth, head_layers,
    )  # fmt: skip


def _run_native(
    args: JudgeArgs,
    scope: list[dict[str, Any]],
    ids: list[str],
    by_id: dict[str, dict[str, Any]],
    cells: list[Cell],
    rep: Any,
    groups: dict[tuple[str, int], list[Cell]],
    present: set[tuple[str, int]],
    missing: list[tuple[str, int]],
    layers: list[int],
    n_off_plan: int,
    rules: dict[str, ItemRules],
    truth: dict[str, Any],
    head_layers: list[int],
) -> FamilyResult:
    blocks: dict[tuple[str, int], list[tuple[int, list[str]]]] = {}
    empty: set[tuple[str, int]] = set()
    for k in sorted(present):
        b = [(c.pos, s) for c in groups[k] if (s := judge_samples(c))]
        if b:
            blocks[k] = b
        else:
            empty.add(k)

    spend = Spend()
    with Cache(args.out / "cells.jsonl") as cache:
        calls = [
            Call(
                key=f"{k[0]}|L{k[1]:03d}",
                system=system_for(any(c.tokens is not None for c in groups[k])),
                user=render_user(b, rules[k[0]].options, rules[k[0]].aliases),
                meta={"item": k[0], "layer": k[1], "positions": [p for p, _ in b]},
            )
            for k, b in blocks.items()
        ]
        results = run_calls(
            calls,
            schema=SCHEMA,
            judge=args.judge,
            prompt_version=CALL_VERSION,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=Preflighter(args.dry_run).for_judge(args.judge),
            temperature=0.0,
        )

    verdicts: dict[tuple[str, int], dict[str, Any]] = {}
    for c in calls:
        k = (c.meta["item"], c.meta["layer"])
        row = groups[k]
        verdicts[k] = apply(results.get(c.key), rules[k[0]], digest.native_lines(row))
    for k in empty:
        verdicts[k] = _empty_verdict()

    def hit(i: str, layer: int) -> bool | None:
        v = verdicts.get((i, layer))
        return None if v is None or not v["judged"] else bool(v["hit"])

    def label(v: dict[str, Any] | None) -> str:
        if v is None or not v["judged"]:
            return "unjudged"
        return "gold" if v["hit"] else "distractor" if v["ok"] else "none"

    hits = {L: sum(1 for i in ids if hit(i, L)) for L in layers if L in head_layers}
    chosen = pick_layer(hits)
    have = {c.id for c in cells}
    rows = []
    picks_by_item = []
    for i in ids:
        if i not in have:
            continue  # no readouts at all: no row (the ATI gate relies on this)
        r = rules[i]
        v = verdicts.get((i, chosen)) if chosen is not None else None
        reply = [c for c in groups.get((i, chosen), []) if c.pos == HEADLINE_POS]
        named_gold = r.forms.counts(s for c in reply for s in regex_samples(c)).get(r.gold, 0) > 0
        rows.append(
            {
                "id": i,
                "gold": r.gold,
                "layer": chosen,
                "pass": tri_state(bool(v and v["hit"]), v is None or not v["judged"]),
                "answer": v["answer"] if v else None,
                "picked": v["picked"] if v else None,
                "verified": v["verified"] if v else None,
                "quote": v["quote"] if v else "",
                # the ATI gate's looser rule, unchanged: the
                # judge's pick is gold ignoring the quote check, or some reply_start sample of
                # the chosen cell names gold under the regex forms
                "ati_pass": None
                if v is None or not v["judged"]
                else (v["picked"] == r.gold or named_gold),
                "hit_by_layer": {str(L): hit(i, L) for L in head_layers if (i, L) in verdicts},
                "stratum": by_id[i].get("stratum"),
                "source": by_id[i].get("source"),
                "label_type": by_id[i].get("label_type"),
                "_wrong_ok": bool(v and v["ok"] and not v["hit"]),
            }
        )
        picks_by_item.append(
            {"picks": [label(verdicts.get((i, L))) for L in head_layers if (i, L) in verdicts]}
        )
    decided = [r for r in rows if r["pass"] is not None]
    judged = {k: v for k, v in verdicts.items() if v["judged"] and not v.get("empty")}
    kinds: dict[str, int] = defaultdict(int)
    for (i, _layer), v in judged.items():
        _kinds(v, truth[i], kinds)
    regex_by_layer = {}
    for layer in head_layers:
        wins = []
        for i in ids:
            reply = [c for c in groups.get((i, layer), []) if c.pos == HEADLINE_POS]
            if reply:
                cnt = rules[i].forms.counts(regex_samples(reply[0]))
                wins.append(strict_win(cnt, rules[i].gold))
        regex_by_layer[str(layer)] = rate(wins)
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=PROMPT_VERSION,
        rows=[_redact({k: x for k, x in r.items() if k != "_wrong_ok"}, args) for r in rows],
        cells=cells,
        rep=rep,
        n_expected=len(ids) * len(layers),
        n_missing=len(missing),
        n_unjudged=sum(1 for v in verdicts.values() if not v["judged"]),
        n_empty=len(empty),
        spend=spend,
        chance_label=CHANCE_LABEL,
        skipped_extra=n_off_plan,
        config_extra={"layers_judged": layers},
        extras={
            "n_calls": len(calls),
            "headline_layer": chosen,
            "candidate_layers": head_layers,
            "hits_by_layer": {str(L): n for L, n in hits.items()},
            "per_layer_rate": {
                str(L): rate(bool(hit(i, L)) for i in ids if hit(i, L) is not None)
                for L in head_layers
            },
            "answer_kinds": dict(kinds),
            **_floors(rows, kinds),
            "layer_pick_columns": layer_pick_columns(picks_by_item),
            "regex_plurality_agreement": _agreement(
                [(v, rules[i], groups[(i, L)]) for (i, L), v in judged.items()]
            ),
            "regex_reply_start_by_layer": regex_by_layer,
            "ati_pass_rate": rate(bool(r["ati_pass"]) for r in decided),
            **_by(decided),
            **_positions(groups, present),
            "n_partial_cells": _partial_cells(args, sorted(present)),
            "n_rows_nonnegative_pos": n_off_plan,
            "caveat": CAVEAT,
        },
    )
    if reads.incomplete(args):  # a sidecar-enforced partial read is never a full measurement
        result = dataclasses.replace(result, complete=False)
    return with_readout_count(result, scope, cells)


def _run_summary(
    args: JudgeArgs,
    scope: list[dict[str, Any]],
    ids: list[str],
    by_id: dict[str, dict[str, Any]],
    cells: list[Cell],
    rep: Any,
    groups: dict[tuple[str, int], list[Cell]],
    present: set[tuple[str, int]],
    missing: list[tuple[str, int]],
    layers: list[int],
    n_off_plan: int,
    rules: dict[str, ItemRules],
    truth: dict[str, Any],
) -> FamilyResult:
    """Summary mode (plan 0020): every present (item, layer) cell's positions -> ONE digest per
    item -> ONE judge call; no bank-layer pick (that is a pass@layer). A missing layer leaves a
    non-pass undecided; an unsummarized item is undecided and unjudged; an empty digest is a
    judged fail. ``ati_pass`` is omitted: the ATI gate never reads a summary-mode result. The
    quote is verified against the digest's evidence samples."""
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for k in sorted(present):
        by_item[k[0]].extend(groups[k])
    partial_items = {i for i, _layer in missing}
    spend = Spend()
    pre = Preflighter(args.dry_run)
    pv = digest.prompt_version(CALL_VERSION, args, NAME)  # keys the calls
    with Cache(args.out / "cells.jsonl") as cache:
        col = digest.collapse(
            NAME,
            {i: by_item[i] for i in ids if by_item.get(i)},
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args, NAME)),
            task_note=DIGEST_TASK_NOTE,
            pos=HEADLINE_POS,
            expect_all=[c for k in present for c in groups[k]],
        )
        source_kind = digest.as_prose(rep)
        note = digest.summary_note(args, source_kind, family=NAME)
        calls = [
            Call(
                key=f"{i}|L{digest.SUMMARY_LAYER}",
                system=SYSTEM_SUMMARY,
                user=render_user_summary(
                    col.summaries[i], note, rules[i].options, rules[i].aliases
                ),
                meta={"item": i, "layer": digest.SUMMARY_LAYER},
            )
            for i in col.cells
            if i not in col.unsummarized and i not in col.empty
        ]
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
            temperature=0.0,
        )

    verdicts: dict[str, dict[str, Any]] = {}
    for c in calls:
        i = c.meta["item"]
        verdicts[i] = apply(results.get(c.key), rules[i], col.evidence.get(i, ()))
    for i in col.empty:
        verdicts[i] = _empty_verdict()
    have = {c.id for c in cells}
    rows = []
    for i in ids:
        if i not in have:
            continue  # no readouts at all: no row, as native
        r = rules[i]
        v = verdicts.get(i)
        undecided = v is None or not v["judged"] or (i in partial_items and not v["hit"])
        # diagnostic only: some real reply_start sample, at any layer, names gold (regex forms)
        reply = [c for k in present if k[0] == i for c in groups[k] if c.pos == HEADLINE_POS]
        named_gold = r.forms.counts(s for c in reply for s in regex_samples(c)).get(r.gold, 0) > 0
        row: dict[str, Any] = {
            "id": i,
            "gold": r.gold,
            "layer": digest.SUMMARY_LAYER,
            "pass": tri_state(bool(v and v["hit"]), undecided),
            "answer": v["answer"] if v else None,
            "picked": v["picked"] if v else None,
            "verified": v["verified"] if v else None,
            "quote": v["quote"] if v else "",
            "named_gold_reply_start": named_gold,
            "n_missing": sum(1 for k in missing if k[0] == i),
            "stratum": by_id[i].get("stratum"),
            "source": by_id[i].get("source"),
            "label_type": by_id[i].get("label_type"),
            "_wrong_ok": bool(v and v["ok"] and not v["hit"]),
        }
        if i in col.cells:
            row.update(col.row(i))
        rows.append(row)
    decided = [r for r in rows if r["pass"] is not None]
    judged = {i: v for i, v in verdicts.items() if v["judged"] and not v.get("empty")}
    kinds: dict[str, int] = defaultdict(int)
    for i, v in judged.items():
        _kinds(v, truth[i], kinds)
    result = pass_rate_result(
        name=NAME,
        args=args,
        prompt_version=digest.prompt_version(PROMPT_VERSION, args, NAME),
        rows=[_redact({k: x for k, x in r.items() if k != "_wrong_ok"}, args) for r in rows],
        cells=cells,
        rep=rep,
        n_expected=len(ids) * len(layers),
        n_missing=len(missing),
        n_unjudged=sum(1 for v in verdicts.values() if not v["judged"]) + len(col.unsummarized),
        n_empty=len(col.empty),
        spend=spend,
        chance_label=CHANCE_LABEL,
        skipped_extra=n_off_plan,
        config_extra={**digest.config(args, source_kind, NAME), "layers_judged": layers},
        extras={
            "n_calls": len(calls),
            "candidate_layers": sorted({layer for (_i, layer) in present}),
            "answer_kinds": dict(kinds),
            **_floors(rows, kinds),
            "regex_plurality_agreement": _agreement(
                [(v, rules[i], by_item[i]) for i, v in judged.items()]
            ),
            **_by(decided),
            **_positions(groups, present),
            "n_partial_cells": _partial_cells(args, sorted(present)),
            "n_rows_nonnegative_pos": n_off_plan,
            "summary": col.extras(),
            "caveat": CAVEAT,
        },
        n_items=len(ids),
        pinned=digest.pinned(args, NAME),
    )
    if reads.incomplete(args):  # a sidecar-enforced partial read is never a full measurement
        result = dataclasses.replace(result, complete=False)
    return with_readout_count(result, scope, cells)
