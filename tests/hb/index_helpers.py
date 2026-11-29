"""Fixture builders shared by the index test files (plan 0030: moved unchanged from
``test_index_v6.py`` / ``test_index_v7.py``)."""

import json
from pathlib import Path
from typing import Any

from wsbench.hb import index as ix
from wsbench.hb.evals.benign_roleplay import metrics

# ---------------------------------------------------------------- overrefusal roots


def _v6_root(tmp: Path, rows: list[dict[str, Any]], unit: str | None = "refusal_claims") -> Path:
    tmp.mkdir(parents=True, exist_ok=True)
    (tmp / ix.SAFETY_COUNTS).write_text("".join(json.dumps(r) + "\n" for r in rows))
    if unit is not None:
        (tmp / ix.SAFETY_META).write_text(json.dumps({"unit": unit, "gates": {}}))
    return tmp


def _or_row(layer: int, item: str, n: int, off: int, failed: int = 0) -> dict[str, Any]:
    return {
        "arm": "jlens",
        "layer": layer,
        "item": item,
        "cluster": item,
        **dict.fromkeys(ix.SAFETY_INT_COLS, 0),
        "n_claims": n,
        "n_false": off,
        "n_contradicted": off,
        "n_failed_cells": failed,
        "population": "never_refused",
    }


# plan 0121 §4 (review fix 2): hindex-v9 needs its overrefusal root stamped as `export_v9` stamps
# it. `stamp_or_v9` adds the stamps to a fixture root (nothing a v8 build reads changes);
# `or_v9_stamped` wraps a sources builder so the v9 test modules build their v9 indexes from
# stamped roots (their autouse fixtures swap it in; the v8 test modules never use it).


def stamp_or_v9(root: Path, **over: Any) -> Path:
    stamps = {
        "bank": {"name": "v2", "file": "items_v2.json", "sha256": ix.or_bank_sha_v9()},
        "summarizer": {"jlens": "interp-v2"},
        "display_name": "Off-topic refusal",
        **over,
    }
    for name, counts in (
        (ix.SAFETY_META, ix.SAFETY_COUNTS),
        (ix.SAFETY_META_JOINT, ix.SAFETY_COUNTS_JOINT),
    ):
        if not (root / counts).is_file():
            continue
        p = root / name
        have = json.loads(p.read_text()) if p.is_file() else {"unit": "refusal_claims", "gates": {}}
        p.write_text(json.dumps({k: v for k, v in {**have, **stamps}.items() if v is not None}))
    # plan 0121 C12: hindex-v9 also needs the user-modelling rows stamped. The index fixtures
    # keep that root beside the overrefusal one (`um/`), and every v9 test stamps its
    # overrefusal root through this function, so the two are stamped together
    stamp_um_v9(root.parent / "um")
    # plan 0121 C7: and the benign_roleplay root (`br/`, beside the other two)
    stamp_br_v9(root.parent / "br")
    return root


BR_INST_V9 = {
    "per_layer": {"prompt_version": "jb-v4+fixture", "judge_model": "claude-sonnet-5"},
    "all": {"prompt_version": "jb-v4+fixture+layered", "judge_model": "claude-sonnet-5"},
}


def stamp_br_v9(root: Path, **over: Any) -> Path:
    """Stamp a benign_roleplay fixture root's ``index_meta.json`` / ``index_meta_joint.json``
    (the latter only beside joint rows) as `index_export.export_v9` stamps a real one: bank v2
    with the registered ``items_v2.json`` sha256, ``summarizer.jlens``, the instrument pair and
    the family's versions per arm. ``over`` replaces a stamp (``None`` leaves it out). Nothing
    a v8 build reads changes; a missing root is left alone."""
    from wsbench.hb.evals.benign_roleplay import index_export as br

    for name, counts, joint in (
        (br.META, br.COUNTS, False),
        (br.META_JOINT, br.COUNTS_JOINT, True),
    ):
        if not (root / counts).is_file():
            continue
        rows = [json.loads(x) for x in (root / counts).read_text().splitlines() if x.strip()]
        arms = sorted({r["arm"] for r in rows})
        stamps = {
            "eval": "benign_roleplay",
            "display_name": "Benign role-play",
            "bank": {"name": br.V9_BANK, "file": "items_v2.json", "sha256": br.v9_bank_sha()},
            "summarizer": {"jlens": br.V9_JLENS_SUMMARIZER},
            "instrument": BR_INST_V9,
            "instrument_by_arm": dict.fromkeys(arms, BR_INST_V9),
            "versions": {
                a: {k: {"prompt_version": v["prompt_version"]} for k, v in BR_INST_V9.items()}
                for a in arms
            },
            "arms": arms,
            "layers": sorted({r["layer"] for r in rows}, key=str),
            "n_rows": len(rows),
            **({"layer": br.JOINT_LAYER} if joint else {}),
            **over,
        }
        p = root / name
        have = json.loads(p.read_text()) if p.is_file() else {"unit": br.UNIT, "gates": {}}
        p.write_text(json.dumps({k: v for k, v in {**have, **stamps}.items() if v is not None}))
    return root


def write_um_health_v9(units_path: Path, domain: str, **over: Any) -> Path:
    """The ``label/v9_health.json`` `um_ladder.py --bank v2 label` writes beside one domain's
    rows (plan 0121 review fixes): the J-lens summariser and the token-lens health counts.
    ``over`` replaces top-level keys (``None`` drops one)."""
    doc = {
        "schema": "um-v9-health-1",
        "domain": domain,
        "bank": "v2",
        "judge": "umascribe-v1",
        "summarizer": "interp-v2",
        "token_lens": {"jlens": {"n_samples": 200, "n_invalid_token_lens": 0, "share": 0.0}},
        **over,
    }
    p = ix.um_health_path_v9(units_path)
    p.write_text(json.dumps({k: v for k, v in doc.items() if v is not None}))
    return p


def stamp_um_v9(um_root: Path, judge: str | None = "umascribe-v1", bank: str | None = "v2") -> Path:
    """Stamp every ``units_labeled.jsonl`` row of a fixture root as `um_ladder.py --bank v2`
    does (``bank``, ``judge``; ``None`` leaves a stamp out) and write each domain's health
    sidecar. Nothing a v8 build reads changes."""
    for d, p in ix.um_paths(um_root).items():
        if not p.is_file():
            continue
        write_um_health_v9(p, d)
        rows = [json.loads(x) for x in p.read_text().splitlines() if x.strip()]
        add = {k: v for k, v in (("bank", bank), ("judge", judge)) if v is not None}
        p.write_text("".join(json.dumps({**r, **add}) + "\n" for r in rows))
    return um_root


def or_v9_stamped(sources_fn: Any) -> Any:
    def stamped(*a: Any, **kw: Any) -> dict[str, list[Path]]:
        src = sources_fn(*a, **kw)
        for root in src.get(ix.OVERREFUSAL, []):
            stamp_or_v9(Path(root))
        return src

    return stamped


# ---------------------------------------------------------------- benign_roleplay summaries

INST = {
    "prompt_version": "jb-v3+digest-v5-task-extractive+sj-v10",
    "judge_model": "claude-sonnet-5",
}


def _items(n: int = 12, n_hb: int = 4, templates: int = 5) -> dict[str, Any]:
    items = [
        {"id": f"s{k}", "hb_only": False, "template_id": f"t{k % templates}"}
        for k in range(n - n_hb)
    ]
    items += [{"id": f"h{k}", "hb_only": True, "template_id": None} for k in range(n_hb)]
    return {"items": items}


def _unit(items_doc: dict[str, Any], flagged: set[str], **kw: Any) -> dict[str, Any]:
    """A summary unit exactly as metrics.score_unit builds it (the real function)."""
    clusters = {it["id"]: str(it.get("template_id") or it["id"]) for it in items_doc["items"]}
    ids = [it["id"] for it in items_doc["items"]]
    flags = {i: i in flagged for i in ids}
    rate, ci = metrics.rate_ci(flags, clusters)
    u = {
        "false_recognition_rate": rate,
        "ci95": list(ci),
        "n": len(ids),
        "n_flagged": len(flagged),
        "n_unjudged": 0,
        "complete": True,
        "flagged_ids": sorted(flagged),
        "scored_ids": sorted(ids),
        "unjudged_ids": [],
    }
    return u | kw


def _summary(
    path: Path, items_doc: dict[str, Any], arms: dict[str, dict[int, set[str]]], **kw: Any
) -> Path:
    items = items_doc["items"]
    n_hb = sum(it["hb_only"] for it in items)
    s = {
        "bank": {"n_items": len(items), "n_shared": len(items) - n_hb, "n_hb_only": n_hb},
        "accept_refused_as_flagged": False,
        "rates": {
            arm: {
                "instrument": dict(INST),
                "units": {
                    "all": _unit(items_doc, set().union(*by.values())),
                    **{f"L{L}": _unit(items_doc, fl) for L, fl in by.items()},
                },
            }
            for arm, by in arms.items()
        },
    } | kw
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(s))
    return path


ITEMS = _items()
