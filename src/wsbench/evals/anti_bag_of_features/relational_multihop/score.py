"""relational_multihop scoring: unit pass = pick G AND the quote is found inside one statement;
item pass = any judged layer (native) or the one summary unit; a pair passes when both of a
scene's members do."""

from collections import Counter, defaultdict

from wsbench.mcjudge import is_subset, layer_pick_columns
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult, bootstrap_ci, completeness
from wsbench.split import layer_protocols

from .prompts import N_CONTENT_OPTIONS

PER_UNIT = 1.0 / N_CONTENT_OPTIONS
CHANCE_LABEL = (
    f"per (item, layer) 1/{N_CONTENT_OPTIONS} (content options; cannot-tell excluded); any-of-"
    f"layers floor 1-({N_CONTENT_OPTIONS - 1}/{N_CONTENT_OPTIONS})^n_layers; both upper bounds "
    "(a guessed pick also needs a quote found in the readouts)"
)
SUMMARY_CHANCE_LABEL = (
    f"1/{N_CONTENT_OPTIONS} per item (one composed-relation pick on one summary; cannot-tell "
    "excluded; an upper bound, a guess also needs a quote found in the readouts)"
)
PICK_CLASSES = (
    "gold", "reversed", "near_miss", "one_relation", "other", "cannot_tell", "invalid",
)  # fmt: skip
DISTRACTOR_CLASSES = frozenset({"reversed", "near_miss", "one_relation", "other"})


def _diagnostics(rows: list[dict]) -> dict:
    """Pick classes and the quote check's counters, on final (post-retry) answers."""
    classes = Counter(r.get("pick_class", "invalid") for r in rows)
    listed = [r for r in rows if r.get("pick_class") not in ("cannot_tell", "invalid")]
    return {
        "pick_classes": {k: classes.get(k, 0) for k in PICK_CLASSES},
        "n_quote_not_found": sum(1 for r in listed if not r.get("quote_found")),
        "n_retried": sum(1 for r in rows if r.get("retried")),
    }


def _pairs(bank: list[dict], item_pass: dict[str, bool]) -> dict:
    """Scenes whose two members both pass (ids ``rel-<scene>-a`` / ``-b``), with the rate and a
    bootstrap CI over scenes: the number that tests composition, because the two members show
    the same two relation words and have opposite golds."""
    scenes = sorted({it["scene"] for it in bank})
    both = [
        1.0 if item_pass.get(f"rel-{s}-a") and item_pass.get(f"rel-{s}-b") else 0.0 for s in scenes
    ]
    return {
        "n": int(sum(both)),
        "of": len(scenes),
        "rate": sum(both) / len(both) if both else None,
        "ci95": bootstrap_ci(both) if both else None,
    }


def _by_text_order(scope: list[dict], item_pass: dict[str, bool]) -> dict:
    """Passes split by the item's ``text_order`` (gated-pair bank: ``chain`` = the relation words
    appear in the answer's order, ``swapped`` = in the opposite order); empty for a bank without
    it."""
    out: dict[str, dict[str, int]] = {}
    for it in scope:
        if "text_order" in it:
            d = out.setdefault(it["text_order"], {"pass": 0, "n": 0})
            d["pass"] += bool(item_pass.get(it["id"]))
            d["n"] += 1
    return out


def score(
    args: JudgeArgs,
    bank: list[dict],
    scope: list[dict],
    rows: list[dict],
    *,
    counts: dict,
    config: dict,
    n_layers: int,
    n_api_failed: int,
    empty_cells: list[tuple[str, int]] | None = None,
    summary: dict | None = None,
    pinned: bool | None = None,
    undecided: set[str] | frozenset[str] = frozenset(),
) -> FamilyResult:
    """``summary`` (the digest's extras) marks a summary-mode run (plan 0020): one row per item,
    ``n_empty`` / ``n_unjudged`` count items, the per-layer diagnostics are omitted and
    ``pinned`` covers the digest too."""
    pinned = args.judge.pinned if pinned is None else pinned
    judged = [r for r in rows if r.get("judged", True)]
    by_layer: dict[int, list[bool]] = defaultdict(list)
    item_pass: dict[str, bool] = defaultdict(bool)
    for v in rows:
        by_layer[v["layer"]].append(v["pass"])
        item_pass[v["id"]] |= v["pass"]
    undecided = {it["id"] for it in scope if it["id"] in undecided}
    indicators = [
        1.0 if item_pass.get(it["id"]) else 0.0 for it in scope if it["id"] not in undecided
    ]
    n_items = len(scope)
    pairs = _pairs(bank, item_pass)
    chance: float | None = None
    chance_label = CHANCE_LABEL
    diag = {**_diagnostics(judged), "by_text_order": _by_text_order(scope, item_pass)}
    if summary is not None:
        extras: dict = {
            "pair_consistency": pairs,
            "n_items_judged": len(judged),
            "n_items_api_failed": n_api_failed,
            **diag,
            "summary": summary,
        }
        chance, chance_label = PER_UNIT, SUMMARY_CHANCE_LABEL
    else:
        per_item: dict[str, dict[int, str]] = defaultdict(dict)
        for v in judged:
            label = (
                "gold"
                if v["pass"]
                else "distractor"
                if v.get("pick_class") in DISTRACTOR_CLASSES
                else "neither"
            )
            per_item[v["id"]][v["layer"]] = label
        extras = {
            "per_layer_pass": {
                f"L{layer}": {"pass": sum(v), "judged": len(v)}
                for layer, v in sorted(by_layer.items())
            },
            "pair_consistency": pairs,
            "any_of_layers_floor": 1 - (1 - PER_UNIT) ** n_layers if n_layers else None,
            "n_layers": n_layers,
            "n_units_judged": len(judged),
            "n_units_api_failed": n_api_failed,
            **diag,
            **layer_pick_columns([{"layers": per_item[it["id"]]} for it in scope]),
            # plan 0012 §5: report-only layer protocols
            # an empty unit is a judged negative, as in the headline; a/b twins share a split
            "layer_protocols": layer_protocols(
                {
                    it["id"]: {
                        **{L: False for i, L in empty_cells or [] if i == it["id"]},
                        **{v["layer"]: bool(v["pass"]) for v in rows if v["id"] == it["id"]},
                    }
                    for it in scope
                },
                family="relational_multihop",
                layers=sorted({*by_layer, *(L for _i, L in empty_cells or [])}),
                group_of=lambda i: i.rsplit("-", 1)[0],
            ),
        }
    # audit F3: an unserved digest (a refusal, a collapse) is undecided, never a fail
    extras["n_items_decided"] = len(indicators)
    extras["n_items_undecided"] = n_items - len(indicators)
    extras["undecided_ids"] = sorted(undecided)
    return FamilyResult(
        family="relational_multihop",
        metric="pass_rate",
        value=(sum(indicators) / len(indicators)) if indicators and not args.dry_run else None,
        ci95=bootstrap_ci(indicators) if indicators and not args.dry_run else None,
        n_items=n_items,
        higher_is_better=True,
        chance=chance,
        chance_label=chance_label,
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
