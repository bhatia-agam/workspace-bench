"""conjunctive_association scoring: item pass = the judge, asked once, picks the gold
description and its quote is found inside one readout statement."""

from collections.abc import Iterable, Sequence

from wsbench.mcjudge import is_subset
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult, bootstrap_ci, completeness

CHANCE_LABEL = (
    "uniform guessing: mean over items of 1 / n options shown, cannot tell included (177 on the "
    "registered bank); the item is asked once"
)

PICKS = (
    "gold",
    "contrast",
    "distractor",
    "cannot_tell",
    "invalid",
    "api_fail",
    "gold_unverified",  # gold pick whose quote is found inside no one readout statement
    "inverted",  # the gold's role-swapped twin
    "shared_axis",  # the gold with another value of the cluster's shared part
)
SUMMARY_PICKS = ("empty", "unsummarized")  # summary-mode rows that were never judged


def mean_chance(shown_lists: Iterable[Sequence[str]]) -> float:
    """Uniform guessing under the item rule (one ask): the mean over items of 1 / n_shown."""
    vals = [1 / len(s) for s in shown_lists]
    return sum(vals) / len(vals) if vals else 0.0


def score(
    args: JudgeArgs,
    items: list[dict],
    rows: list[dict],
    *,
    counts: dict,
    config: dict,
    n_items_excluded: int,
    chance: float,
    gate: dict,
    summary: dict | None = None,
    pinned: bool | None = None,
    undecided: set[str] | frozenset[str] = frozenset(),
) -> FamilyResult:
    """``summary`` (the digest's extras) marks a summary-mode run (plan 0020): ``n_empty`` /
    ``n_unjudged`` then count items, and ``pinned`` covers the digest too. ``gate`` carries
    ``n_gold_raw`` and ``n_reasked`` (``judge.gate_extras``)."""
    pinned = args.judge.pinned if pinned is None else pinned
    by_id = {v["id"]: v for v in rows}
    # an item whose call failed (pick api_fail) is undecided and leaves the denominator, as an
    # unserved digest does
    undecided = {
        it["id"]
        for it in items
        if it["id"] in undecided or by_id.get(it["id"], {}).get("pick") == "api_fail"
    }
    indicators = [
        1.0 if by_id.get(it["id"], {}).get("correct") else 0.0
        for it in items
        if it["id"] not in undecided
    ]
    n_items = len(items)
    breakdown = {p: sum(1 for v in rows if v["pick"] == p) for p in PICKS}
    extras = {
        "breakdown": breakdown,
        "char_cap": config["char_cap"],
        "n_items_excluded": n_items_excluded,
        **gate,
    }
    if summary is not None:
        for p in SUMMARY_PICKS:
            breakdown[p] = sum(1 for v in rows if v["pick"] == p)
        extras["summary"] = summary
    # audit F3: an unserved digest (a refusal, a collapse) is undecided, never a fail
    extras["n_items_decided"] = len(indicators)
    extras["n_items_undecided"] = n_items - len(indicators)
    extras["undecided_ids"] = sorted(undecided)
    return FamilyResult(
        family="conjunctive_association",
        metric="pass_rate",
        value=(sum(indicators) / len(indicators)) if indicators and not args.dry_run else None,
        ci95=bootstrap_ci(indicators) if indicators and not args.dry_run else None,
        n_items=n_items,
        higher_is_better=True,
        chance=chance,
        chance_label=CHANCE_LABEL,
        complete=completeness(
            pinned=pinned,
            subset=is_subset(args),
            n_expected=counts["n_expected_cells"],
            n_missing=0,
            n_unjudged=counts["n_unjudged_cells"],
            n_empty=counts["n_empty_cells"],
            n_items=n_items if summary is not None else None,
        )
        and not args.dry_run,
        pinned_instrument=pinned,
        config=config,
        counts=counts,
        extras=extras,
        rows=[] if args.dry_run else rows,
    )
