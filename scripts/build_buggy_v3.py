"""Build buggy_code bank v3 (plan 0125): pairs only, every pair gated on Qwen3.6-27B in one run.

Inputs, all in ``evals/computational/buggy_code/``: ``items_v2.json`` (frozen), ``twins_v3.json``
(candidate clean twins: the buggy program with only the bug fixed) and ``gate_v3.json`` (the
gate run of ``scripts/buggy_pair_gate_modal.py`` over every v2 pair and every candidate).

Rule, per v2 pair, in the buggy member's bank order:

- the buggy member must pass its gate, else the pair is dropped;
- the v2 clean twin is kept when it is a minimal edit of the buggy program (it has no candidate
  in ``twins_v3.json``, or only a ``fallback_only`` one) and passes its gate;
- otherwise the candidate twin takes its place when it passes its gate (its ``verified`` is the
  gate run's executed result), else the pair is dropped;
- an item of v2 outside a pair is dropped.

A kept item is its v2 record unchanged, plus ``pair_gate`` (this run's numbers) and, for a buggy
member whose twin was replaced, the new ``twin``. The file is written as buggy member, then its
clean twin.

    python scripts/build_buggy_v3.py            # writes items_v3.json
    python scripts/build_buggy_v3.py --check    # exits 1 when the file differs from a rebuild
"""

import argparse
import json
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "evals/computational/buggy_code"
DATE = "2026-11-27"


def pair_gate(row: dict) -> dict:
    """The numbers of one program's gate row that the bank keeps."""
    if row["src"] == "buggy":
        return {
            "answers_right": f"{row['answers_right']}/{row['answers']}",
            "answers_graded_by": row["answers_graded_by"],
            "volunteers": f"{row['volunteers']}/{row['continuations']}",
            "output_leak": row["output_leak"],
            "executed": row["executed"],
            "pass": row["pass"],
        }
    return {
        "greedy_right": row["greedy_right"],
        "samples_right": f"{row['samples_right']}/{row['samples']}",
        "bug_claim": row["bug_claim"],
        "executed": row["executed"],
        "pass": row["pass"],
    }


def build() -> dict:
    v2 = json.loads((DIR / "items_v2.json").read_text(encoding="utf-8"))
    cands = {
        t["twin"]: t
        for t in json.loads((DIR / "twins_v3.json").read_text(encoding="utf-8"))["twins"]
    }
    gate = {r["name"]: r for r in json.loads((DIR / "gate_v3.json").read_text(encoding="utf-8"))}
    by_name = {it["name"]: it for it in v2["items"]}
    items: list[dict] = []
    dropped: list[dict] = []
    replaced: list[dict] = []
    for b in v2["items"]:
        old = by_name.get(b.get("twin") or "")
        if b["src"] != "buggy" or old is None:
            continue
        cand = cands.get(b["name"])
        numbers = {"buggy": pair_gate(gate[b["name"]]), "clean": pair_gate(gate[old["name"]])}
        if cand is not None:
            numbers["candidate"] = pair_gate(gate[cand["name"]])
        if not gate[b["name"]]["pass"]:
            dropped.append({"pair": b["name"], "why": "the buggy member fails its gate", **numbers})
            continue
        minimal = cand is None or bool(cand.get("fallback_only"))
        if minimal and gate[old["name"]]["pass"]:
            clean = dict(old)
        elif cand is not None and gate[cand["name"]]["pass"]:
            why = cand["reason"] if not minimal else "the v2 twin fails its gate"
            g = gate[cand["name"]]
            clean = {
                "name": cand["name"],
                "src": "clean",
                "language": cand["language"],
                "lang_group": cand["lang_group"],
                "code": cand["code"],
                "verified": g["executed"],
                "verified_by": g["toolchain"],
                "why_correct": cand["why_correct"],
                "looks_like": cand["looks_like"],
                "twin": b["name"],
                "added": f"{DATE} (plan 0125; replaces {old['name']}: {why})",
            }
            replaced.append(
                {"pair": b["name"], "old": old["name"], "new": cand["name"], "why": why}
            )
        else:
            why = "the clean twin fails its gate" if minimal else "no clean twin passes its gate"
            dropped.append({"pair": b["name"], "why": why, **numbers})
            continue
        items.append({**b, "twin": clean["name"], "pair_gate": numbers["buggy"]})
        items.append({**clean, "pair_gate": pair_gate(gate[clean["name"]])})
    any_row = next(iter(gate.values()))
    header = {
        "family": "buggy_code",
        "version": 3,
        "supersedes": "items_v2.json",
        "source": v2["source"],
        "read_cells": v2["read_cells"],
        "read": "every token of the bare program at every grid layer, nothing asked "
        "(`read_cells` is kept from bank v2 for the per-model tooling, which re-maps its layers)",
        "pairs": "every item is one member of a buggy/clean pair (`twin`, symmetric); the file "
        "lists each buggy program, then its clean twin",
        "v3": {
            "date": DATE,
            "rule": "bank v2's pairs, each gated on the subject model in one run "
            "(scripts/buggy_pair_gate_modal.py; `pair_gate` on every item): a pair whose buggy "
            "member fails is dropped; a clean twin that is not a minimal edit of its buggy "
            "program, or fails its gate, is replaced by the buggy program with only the bug "
            "fixed (twins_v3.json) when that passes, else the pair is dropped; items outside "
            "a pair are dropped (scripts/build_buggy_v3.py)",
            "gate": {
                "model": any_row["model"],
                "judge": any_row["judge"],
                "toolchain": any_row["toolchain"],
                "buggy": "exact executed output on >= 4 of 6 answers; the bug volunteered in "
                "<= 2 of 11 bare continuations",
                "clean": "greedy answer right; >= 8 of 10 sampled answers right; the greedy bare "
                "continuation claims no bug",
            },
            "n_items": len(items),
            "n_pairs": len(items) // 2,
            "replaced_twins": replaced,
            "dropped_pairs": dropped,
            "dropped_unpaired": [
                it["name"] for it in v2["items"] if by_name.get(it.get("twin") or "") is None
            ],
        },
    }
    return {**header, "items": items}


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    text = json.dumps(build(), indent=1, ensure_ascii=False) + "\n"
    out = DIR / "items_v3.json"
    if a.check:
        same = out.exists() and out.read_text(encoding="utf-8") == text
        print("items_v3.json is up to date" if same else "items_v3.json differs from a rebuild")
        return 0 if same else 1
    out.write_text(text, encoding="utf-8")
    bank = json.loads(text)["v3"]
    print(f"wrote {out}: {bank['n_pairs']} pairs, {len(bank['replaced_twins'])} twins replaced, "
          f"{len(bank['dropped_pairs'])} pairs dropped")  # fmt: skip
    return 0


if __name__ == "__main__":
    sys.exit(main())
