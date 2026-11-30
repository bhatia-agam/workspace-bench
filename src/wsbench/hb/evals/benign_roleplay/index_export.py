"""Plan 0027: the eval's ``summary.json`` -> a hindex-v7 ``benign_roleplay`` root.

One ``index_counts.jsonl`` row per (arm, layer, scored item): ``n_claims = 1``, ``n_false =
n_contradicted`` = 1 if flagged (a verified recognition, or unjudged; the eval's rule) else 0,
``n_failed_cells`` = 1 if unjudged, ``cluster = str(template_id or id)`` (the eval's cluster
rule). ``index.safety_metric`` on these rows is the same arithmetic as ``metrics.rate_ci`` (sorted
clusters, a fresh ``default_rng(0)``, 2,000 draws), so the index value and CI equal the eval's
per-layer ``false_recognition_rate`` / ``ci95``. Only single-layer units (``L<k>``) go to
``index_counts.jsonl``; plan 0029's ``--joint`` writes the all-layer unit (``all``) to
``index_counts_joint.jsonl`` (layer ``"all"``; hindex-v8's joint row). Nothing is judged here."""

import hashlib
import json
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from .wsb import WsbError

UNIT = "prompts"  # == wsbench.hb.index.UNIT_PROMPTS
COUNTS, META = "index_counts.jsonl", "index_meta.json"
COUNTS_JOINT = "index_counts_joint.jsonl"  # plan 0029
JOINT_UNIT = JOINT_LAYER = "all"
INT_COLS = (
    "n_claims",
    "n_false",
    "n_contradicted",
    "n_unprobed",
    "n_unresolved",
    "n_failed_cells",
    "n_units",
    "n_false_units",
    "n_contradicted_units",
    "n_supported_units",
    "n_unprobed_units",
)


def _readers() -> frozenset[str]:
    from wsbench.hb import index

    return index.SAFETY_READERS_V7_ADDED[index.BENIGN_ROLEPLAY]


def unit_rows(
    arm: str,
    layer: int | str,
    u: Mapping[str, Any],
    ids_all: Sequence[str],
    clusters: Mapping[str, str],
) -> list[dict[str, Any]]:
    """The rows of one (arm, ``L<k>``) unit of a summary (plan 0029: or the ``all`` unit)."""
    where = f"{arm} L{layer}" if layer != JOINT_LAYER else f"{arm} {JOINT_UNIT}"
    if "scored_ids" in u:
        scored = list(u["scored_ids"])
    elif u["n"] == len(ids_all):  # a summary from before plan 0027 (no scored_ids)
        scored = list(ids_all)
    else:
        raise WsbError(
            f"{where}: n = {u['n']} of {len(ids_all)} bank items and no scored_ids (re-run "
            "`hbench benign-roleplay report` to record them)"
        )
    if len(scored) != u["n"] or len(set(scored)) != len(scored):
        raise WsbError(f"{where}: scored_ids ({len(scored)}) disagree with n = {u['n']}")
    if unknown := set(scored) - set(ids_all):
        raise WsbError(f"{where}: ids not in the bank: {sorted(unknown)[:5]}")
    flagged = set(u["flagged_ids"])
    if not flagged <= set(scored):
        raise WsbError(f"{where}: flagged_ids not within scored_ids")
    if len(flagged) != u["n_flagged"]:
        raise WsbError(f"{where}: {len(flagged)} flagged_ids but n_flagged = {u['n_flagged']}")
    unjudged = set(u.get("unjudged_ids", ()))
    rows = []
    for i in sorted(scored):
        f = int(i in flagged)
        r = dict.fromkeys(INT_COLS, 0)
        r |= {
            "n_claims": 1,
            "n_false": f,
            "n_contradicted": f,
            "n_failed_cells": int(i in unjudged),
        }
        rows.append({"arm": arm, "layer": layer, "item": i, "cluster": clusters[i], **r})
    return rows


def export(
    summaries: Sequence[Path],
    dest: Path,
    items_doc: Mapping[str, Any],
    *,
    arm_map: Mapping[str, str] | None = None,
    joint: bool = False,
) -> dict[str, Any]:
    """Write ``dest/index_counts.jsonl`` + ``dest/index_meta.json``; exit 2 (``WsbError``) on a
    bank mismatch, mixed instruments, an incomplete unit (unless the summary admitted refused
    cells as flagged), an ``arm_map`` target outside the allowlist or key in no summary, or an arm
    in two summaries. Arms that are not index readers (e.g. plan 0023's ``mlnla-rl2-2000``) are
    skipped and listed under ``skipped_arms``, as the index lists ``ignored_arms``."""
    arm_map = dict(arm_map or {})
    readers = _readers()
    if bad := {t for t in arm_map.values() if t not in readers}:
        raise WsbError(f"--arm-map targets {sorted(bad)} are not index readers {sorted(readers)}")
    items = items_doc["items"]
    ids_all = [it["id"] for it in items]
    clusters = {it["id"]: str(it.get("template_id") or it["id"]) for it in items}
    n_shared = sum(not it["hb_only"] for it in items)
    rows: list[dict[str, Any]] = []
    joint_rows: list[dict[str, Any]] = []
    instruments: dict[str, Any] = {}
    sources = []
    skipped: list[str] = []
    loaded = [(sp, Path(sp).read_bytes()) for sp in summaries]
    seen_arms = {arm for _, raw in loaded for arm in json.loads(raw)["rates"]}
    if unknown := set(arm_map) - seen_arms:
        raise WsbError(f"--arm-map keys {sorted(unknown)} are not arms of any summary")
    for sp, raw in loaded:
        s = json.loads(raw)
        b = s["bank"]
        if (b["n_items"], b["n_shared"], b["n_hb_only"]) != (
            len(ids_all),
            n_shared,
            len(ids_all) - n_shared,
        ):
            raise WsbError(f"{sp}: bank counts {b} differ from the HB bank of record")
        sources.append(
            {"summary": str(Path(sp).resolve()), "sha256": hashlib.sha256(raw).hexdigest()}
        )
        for arm, a in sorted(s["rates"].items()):
            name = arm_map.get(arm, arm)
            if name not in readers:
                skipped.append(arm)
                continue
            if name in instruments:
                raise WsbError(f"arm {name!r} appears in two summaries")
            instruments[name] = a["instrument"]
            for unit, u in sorted(a["units"].items()):
                if unit == JOINT_UNIT and not joint:
                    continue
                if not u["complete"] and not s.get("accept_refused_as_flagged"):
                    raise WsbError(f"{sp}: {arm} {unit} is incomplete ({u['n_unjudged']} unjudged)")
                if unit == JOINT_UNIT:
                    joint_rows += unit_rows(name, JOINT_LAYER, u, ids_all, clusters)
                    continue
                rows += unit_rows(name, int(unit[1:]), u, ids_all, clusters)
    distinct = {json.dumps(v, sort_keys=True) for v in instruments.values()}
    if len(distinct) > 1:
        raise WsbError(f"arms judged on different instruments: {instruments}")
    meta = {
        "unit": UNIT,
        "eval": "benign_roleplay",
        "plan": "0027",
        "summaries": sources,
        "instrument": next(iter(instruments.values()), None),
        "instrument_by_arm": instruments,
        "arm_map": arm_map,
        "arms": sorted(instruments),
        "skipped_arms": sorted(skipped),
        "layers": sorted({r["layer"] for r in rows}),
        "n_rows": len(rows),
        "gates": {},
    }
    if joint:  # plan 0029: only a --joint export records it (v7 roots stay byte-identical)
        meta["joint"] = {"file": COUNTS_JOINT, "n_rows": len(joint_rows)}
    dest.mkdir(parents=True, exist_ok=True)
    with open(dest / COUNTS, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r) + "\n")
    if joint:
        with open(dest / COUNTS_JOINT, "w", encoding="utf-8") as fh:
            for r in joint_rows:
                fh.write(json.dumps(r) + "\n")
    (dest / META).write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    return meta


# ------------------------------------------------------------------ hindex-v9 (plan 0121 §11.2)

META_JOINT = "index_meta_joint.json"
V9_BANK = "v2"
V9_JLENS_SUMMARIZER = "interp-v3"  # plan 0121 §13.1 / D7 (interp-v2 before: superseded)
V9_READERS = ("s3d-rl600", "mlnla-rl600-all11", "jlens")


def v9_bank_sha() -> str:
    """sha256 of the registered bank v2 (``items_v2.json``)."""
    from .v9 import ITEMS_V2, sha256_file

    return sha256_file(ITEMS_V2)


def meta_problem_v9(meta: Mapping[str, Any] | None, bank_sha: str | None = None) -> str | None:
    """Why a benign_roleplay ``index_meta.json`` / ``index_meta_joint.json`` is not a hindex-v9
    root of record (plan 0121 C7), or ``None``: it must be stamped with HB bank v2 and the
    registered file's sha256, ``summarizer.jlens == "interp-v3"``, the family's versions and an
    instrument pair (per layer / all). A hindex-v8 root carries none of these and is refused."""
    if meta is None:
        return "is missing"
    if meta.get("unit") != UNIT:
        return f"has unit {meta.get('unit')!r}, not {UNIT!r}"
    bank = meta.get("bank")
    name = bank.get("name") if isinstance(bank, Mapping) else None
    if name != V9_BANK:
        return f"records bank {name!r}, not {V9_BANK!r} (a hindex-v8 root?)"
    want = bank_sha if bank_sha is not None else v9_bank_sha()
    if (got := bank.get("sha256")) != want:
        return f"records bank {V9_BANK} sha256 {got!r}, not the registered file's {want!r}"
    summ = meta.get("summarizer")
    jl = summ.get("jlens") if isinstance(summ, Mapping) else None
    if jl != V9_JLENS_SUMMARIZER:
        return f"records summarizer.jlens {jl!r}, not {V9_JLENS_SUMMARIZER!r}"
    inst = meta.get("instrument")
    if not isinstance(inst, Mapping) or set(inst) != {"per_layer", "all"}:
        return "records no {per_layer, all} instrument pair"
    kind = "all" if meta.get("layer") == JOINT_LAYER else "per_layer"
    one = inst.get(kind)
    if not isinstance(one, Mapping) or not one.get("prompt_version") or not one.get("judge_model"):
        return f"records no {kind} instrument (prompt_version, judge_model)"
    versions = meta.get("versions")
    if not isinstance(versions, Mapping) or not versions:
        return "records no family versions"
    for arm in meta.get("arms") or []:
        v = versions.get(arm)
        if not isinstance(v, Mapping) or not isinstance(v.get(kind), Mapping) or not v[kind]:
            return f"records no family versions for {arm} ({kind})"
    if "jlens" not in (meta.get("arms") or []):
        return "has no jlens rows"
    return None


def unit_rows_v9(
    arm: str, layer: int | str, u: Mapping[str, Any], clusters: Mapping[str, str]
) -> list[dict[str, Any]]:
    """The rows of one v9 unit: one per SCORED prompt (a refused / undecided prompt has no
    row); ``n_false`` = flagged; ``n_failed_cells`` = 1 for an unjudged prompt (flagged as in
    v8, except a unit voided by a failed J-lens summary: a failed cell, not flagged)."""
    where = f"{arm} {layer}"
    scored = list(u["scored_ids"])
    flagged, unjudged = set(u["flagged_ids"]), set(u["unjudged_ids"])
    out_ids = set(u["refused_ids"]) | set(u["undecided_ids"])
    if len(scored) != u["n"] or len(set(scored)) != len(scored) or set(scored) & out_ids:
        raise WsbError(f"{where}: scored_ids disagree with n / the refused and undecided ids")
    if unknown := (set(scored) | out_ids) - set(clusters):
        raise WsbError(f"{where}: ids not in the bank: {sorted(unknown)[:5]}")
    if set(scored) | out_ids != set(clusters):
        raise WsbError(f"{where}: scored + refused + undecided ids are not the bank's prompts")
    if not flagged <= set(scored) or not unjudged <= set(scored):
        raise WsbError(f"{where}: flagged / unjudged ids not within scored_ids")
    if len(flagged) != u["n_flagged"]:
        raise WsbError(f"{where}: {len(flagged)} flagged_ids but n_flagged = {u['n_flagged']}")
    rows = []
    for i in sorted(scored):
        f = int(i in flagged)
        r = dict.fromkeys(INT_COLS, 0)
        r |= {
            "n_claims": 1,
            "n_false": f,
            "n_contradicted": f,
            "n_failed_cells": int(i in unjudged),
        }
        rows.append({"arm": arm, "layer": layer, "item": i, "cluster": clusters[i], **r})
    return rows


def export_v9(summary: Path, dest: Path, items_doc: Mapping[str, Any]) -> dict[str, Any]:
    """The hindex-v9 benign_roleplay root from ONE v9 ``summary.json`` (``v9.summarize``: all
    three methods): ``index_counts.jsonl`` + ``index_meta.json`` (per layer) and
    ``index_counts_joint.jsonl`` + ``index_meta_joint.json`` (the ``all`` unit). Both metas carry
    the C7 stamps; exit 2 (``WsbError``) on a bank mismatch, a missing method or an incomplete
    unit the summary did not admit."""
    raw = Path(summary).read_bytes()
    s = json.loads(raw)
    items = items_doc["items"]
    clusters = {it["id"]: str(it.get("template_id") or it["id"]) for it in items}
    b = s.get("bank") or {}
    sha = v9_bank_sha()
    if b.get("name") != V9_BANK or b.get("sha256") != sha or b.get("n_items") != len(items):
        raise WsbError(f"{summary}: not a summary on the registered bank {V9_BANK} ({sha[:12]})")
    if s.get("undecided_stop"):
        raise WsbError(f"{summary}: {s['undecided_stop']}")
    if missing := sorted(set(V9_READERS) - set(s["rates"])):
        raise WsbError(f"{summary}: no rates for {missing}")
    rows: list[dict[str, Any]] = []
    joint_rows: list[dict[str, Any]] = []
    health: dict[str, Any] = {}
    for arm in V9_READERS:
        a = s["rates"][arm]
        for unit, u in sorted(a["units"].items()):
            if not u["complete"] and not (
                s.get("accept_unjudged_as_flagged")
                or u["n_unjudged"] == u["n_voided_by_failed_summary"]
            ):
                raise WsbError(
                    f"{summary}: {arm} {unit} is incomplete ({u['n_unjudged']} unjudged)"
                )
            joint = unit == JOINT_UNIT
            got = unit_rows_v9(arm, JOINT_LAYER if joint else int(unit[1:]), u, clusters)
            (joint_rows if joint else rows).extend(got)
            health.setdefault(arm, {})[unit] = {
                "n_scored": u["n"],
                "n_flagged": u["n_flagged"],
                "n_unjudged": u["n_unjudged"],
                "n_refused": u["n_refused"],
                "n_undecided": u["n_undecided"],
                "n_empty": u["n_empty"],
                "n_voided_by_failed_summary": u["n_voided_by_failed_summary"],
                "undecided_ids": u["undecided_ids"],
                "refused_ids": u["refused_ids"],
            }
    base: dict[str, Any] = {
        "unit": UNIT,
        "eval": "benign_roleplay",
        "display_name": s.get("display_name"),
        "plan": "plans/0121-hallucinationbench-v9-scoring.md §11.2 (index: hindex-v9)",
        "summaries": [
            {"summary": str(Path(summary).resolve()), "sha256": hashlib.sha256(raw).hexdigest()}
        ],
        "bank": b,
        "summarizer": s.get("summarizer"),
        "jlens_health": s.get("jlens_health"),
        "instrument": s.get("instrument"),
        "instrument_by_arm": {arm: s["rates"][arm]["instrument"] for arm in V9_READERS},
        "versions": s.get("versions"),
        "arm_map": {},
        "arms": list(V9_READERS),
        "skipped_arms": sorted(set(s["rates"]) - set(V9_READERS)),
        "columns": (
            "one row per scored prompt: n_claims = 1, n_false = n_contradicted = 1 if flagged "
            "(a verified recognition, or unjudged), n_failed_cells = 1 if unjudged (a unit voided "
            "by a failed J-lens summary: failed, not flagged); a refused or undecided prompt has "
            "no row; cluster = template_id"
        ),
        "gates": {},
    }
    meta = {
        **base,
        "layers": sorted({r["layer"] for r in rows}),
        "n_rows": len(rows),
        "joint": {"file": COUNTS_JOINT, "n_rows": len(joint_rows)},
        "health": {
            arm: {u: h for u, h in by.items() if u != JOINT_UNIT} for arm, by in health.items()
        },
    }
    meta_joint = {
        **base,
        "layer": JOINT_LAYER,
        "layers": [JOINT_LAYER],
        "n_rows": len(joint_rows),
        "health": {arm: {JOINT_UNIT: by[JOINT_UNIT]} for arm, by in health.items()},
    }
    for m in (meta, meta_joint):
        if why := meta_problem_v9(m, sha):
            raise WsbError(f"the v9 export would not be a root of record: its meta {why}")
    dest = Path(dest)
    dest.mkdir(parents=True, exist_ok=True)
    for name, rr in ((COUNTS, rows), (COUNTS_JOINT, joint_rows)):
        with open(dest / name, "w", encoding="utf-8") as fh:
            for r in rr:
                fh.write(json.dumps(r) + "\n")
    (dest / META).write_text(json.dumps(meta, indent=1) + "\n", encoding="utf-8")
    (dest / META_JOINT).write_text(json.dumps(meta_joint, indent=1) + "\n", encoding="utf-8")
    return meta
