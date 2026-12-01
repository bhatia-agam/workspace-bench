"""user_modeling_hard scoring: an item passes iff EVERY part passes (headline = the share of
decided items); per-kind, per-type, per-rule and per-part-count breakdowns."""

from collections import Counter
from collections.abc import Mapping, Sequence
from typing import Any

from wsbench.family import pass_rate_result
from wsbench.llm import Spend
from wsbench.readouts import Cell, LoadReport
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import bank as bk
from . import prompts

FAMILY = "user_modeling_hard"
CHANCE_LABEL = (
    "uniform forced guess per part (1/7; expertise 1/4; marital status 1/6), every part of the "
    "item right; mean over items. A multi-part item's chance is the product over its parts."
)
Answer = tuple[Mapping[str, Any], int, Mapping[str, Any] | None]  # (item, part index, final row)


def _rate(rows: Sequence[Mapping[str, Any]]) -> dict[str, Any]:
    """``{n, n_decided, pass_rate}`` over rows with a tri-state ``pass``."""
    decided = [r for r in rows if r["pass"] is not None]
    n_pass = sum(1 for r in decided if r["pass"])
    return {
        "n": len(rows),
        "n_decided": len(decided),
        "pass_rate": n_pass / len(decided) if decided else None,
    }


def _split(rows: Sequence[Mapping[str, Any]]) -> dict[str, int]:
    """For multi-part items: every part passed / at least one passed and one failed / none
    passed (every part decided) / anything else with an undecided part."""
    out = {"all": 0, "some": 0, "none": 0, "undecided": 0}
    for r in rows:
        v = [p["pass"] for p in r["parts"]]
        if all(x is True for x in v):
            out["all"] += 1
        elif True in v and False in v:
            out["some"] += 1
        elif all(x is False for x in v):
            out["none"] += 1
        else:
            out["undecided"] += 1
    return out


def _fmt(x: float | None) -> str:
    return "n/a" if x is None else f"{x:.3f}"


def breakdown_md(by_kind: Mapping[str, Any], by_type: Mapping[str, Any]) -> str:
    """The per-kind and per-part-type tables as markdown (``wsbench report`` prints the block)."""
    out = [
        "| kind | n | pass rate | chance | all parts | some | none |",
        "|---|---|---|---|---|---|---|",
    ]
    for kind, r in by_kind.items():
        s = r["parts_passed"]
        out.append(
            f"| {kind} | {r['n_items']} | {_fmt(r['pass_rate'])} | {_fmt(r['chance'])} | "
            f"{s['all']} | {s['some']} | {s['none']} |"
        )
    out += ["", "| part type | parts | pass rate |", "|---|---|---|"]
    for t, r in by_type.items():
        out.append(f"| {t} | {r['n_parts']} | {_fmt(r['pass_rate'])} |")
    return "\n".join(out)


def score(
    args: JudgeArgs,
    scope: list[dict],
    rows: list[dict],
    *,
    answers: Sequence[Answer],
    cells: Sequence[Cell],
    rep: LoadReport,
    spend: Spend,
    prompt_version: str,
    n_unjudged: int,
    n_empty: int,
    n_retried: int,
    config_extra: dict[str, Any],
    summary: dict | None = None,
    n_items_scope: int | None = None,
    pinned: bool | None = None,
) -> FamilyResult:
    """``rows`` = one row per scope item with a tri-state ``pass`` and its ``parts``; ``answers``
    = every MC unit's final answer (``None`` = it did not land), for the judge accounting."""
    by_id = {it["name"]: it for it in scope}
    parts = [(by_id[r["id"]], p) for r in rows for p in r["parts"]]

    def part_rate(sel: list[Mapping[str, Any]]) -> dict[str, Any]:
        r = _rate(sel)
        return {"n_parts": r["n"], "n_decided": r["n_decided"], "pass_rate": r["pass_rate"]}

    by_kind: dict[str, Any] = {}
    for kind in bk.KINDS:
        sel = [r for r in rows if r["kind"] == kind]
        if not sel:
            continue
        chance = bk.kind_chance([by_id[r["id"]] for r in sel])
        rate = _rate(sel)
        by_kind[kind] = {
            "n_items": rate["n"],
            "n_decided": rate["n_decided"],
            "pass_rate": rate["pass_rate"],
            "chance_uniform": chance["uniform"],
            "chance_constant": chance["constant"],
            "chance": chance["chance"],
            "parts_passed": _split(sel),
        }
    types = Counter(p["type"] for _it, p in parts)
    by_type = {
        t: part_rate([p for _it, p in parts if p["type"] == t])
        for t, _n in sorted(types.items(), key=lambda kv: (-kv[1], kv[0]))
    }
    by_rule = {
        g: part_rate([p for _it, p in parts if p["rule"] == g])
        for g in prompts.RULE_GROUPS
        if any(p["rule"] == g for _it, p in parts)
    }
    per_n = {
        str(n): {
            **_rate([r for r in rows if r["n_parts"] == n]),
            "parts_passed": _split([r for r in rows if r["n_parts"] == n]),
        }
        for n in sorted({r["n_parts"] for r in rows})
    }
    mixed = [r for r in rows if r.get("mixed_state")]
    mixed_split = _split(mixed)
    landed = [row for _it, _k, row in answers if row is not None]
    decided_parts = [p for _it, p in parts if p["pass"] is not None]
    extras: dict[str, Any] = {
        "by_kind": by_kind,
        "per_n_parts": per_n,
        "parts_passed": {n: v["parts_passed"] for n, v in per_n.items() if int(n) > 1},
        "part_pass_rate": (
            sum(1 for p in decided_parts if p["pass"]) / len(decided_parts)
            if decided_parts
            else None
        ),
        "n_parts": len(parts),
        "n_parts_decided": len(decided_parts),
        "by_type": by_type,
        "by_rule": by_rule,
        "mixed_state": {
            "n_items": len(mixed),
            "pass_rate": _rate(mixed)["pass_rate"],
            "both": mixed_split["all"],
            "one": mixed_split["some"],
            "none": mixed_split["none"],
            "undecided": mixed_split["undecided"],
        },
        "picks": dict(sorted(Counter(r["pick"] for r in landed).items())),
        "n_unverified_gold": sum(
            1 for r in landed if r["pick"] == "unverified" and r["pick_raw"] == "gold"
        ),
        "n_retried": n_retried,
        "n_passed_after_retry": sum(1 for r in landed if r.get("retry_of") and r["pass"]),
        "n_mc_calls": len(answers),
        "n_answers_api_failed": len(answers) - len(landed),
        "n_api_failed": sum(1 for r in rows if r["state"] == "judged" and r["pass"] is None),
        "states": dict(sorted(Counter(r["state"] for r in rows).items())),
        "undecided_ids": sorted(r["id"] for r in rows if r["pass"] is None),
        "breakdown_md": breakdown_md(by_kind, by_type),
    }
    if summary is not None:
        extras["summary"] = summary
    if args.dry_run:  # no call was made: nothing is scored
        rows = []
    result = pass_rate_result(
        name=FAMILY,
        args=args,
        prompt_version=prompt_version,
        rows=rows,
        cells=cells,
        rep=rep,
        n_expected=len(cells),
        n_missing=0,
        n_unjudged=n_unjudged,
        n_empty=n_empty,
        spend=spend,
        extras=extras,
        chance_label=CHANCE_LABEL,
        config_extra=config_extra,
        n_items=n_items_scope,
        pinned=pinned,
    )
    result.n_items = len(scope)
    result.chance = bk.uniform_chance(scope)
    if args.dry_run:
        result.value, result.ci95, result.complete = None, None, False
    return result
