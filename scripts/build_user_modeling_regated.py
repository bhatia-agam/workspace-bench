"""Build the regated user_modeling bank (plan 0122) from ``items_v3.json`` and the gate file:

    python scripts/build_user_modeling_regated.py [--check] [--dir <folder>]

``gate_regated.json`` is the output of ``scripts/user_modeling_gate_modal.py`` (one fresh run of
the bank's label gate on Qwen3.6-27B) for the 126 chats of the bank. Each of its rows is a chat
of ``items_v3.json``, unchanged, or a new chat (``replaces``) for a chat that is dropped, with
the same attribute and answer (its option list is drawn under its own name). A chat is dropped
when its text holds a form of its answer word or when it fails the fresh gate (greedy answer
right and at least ``MIN_LABEL`` of 10 samples); a new chat is admitted at ``NEW_MIN_LABEL`` of
10. Every item carries its numbers (``gate_regated``). Deterministic; ``--check`` compares with
the committed file instead of writing it. ``--dir`` is another folder holding the three files
(another subject's set); a new chat's row may then give its own ``source`` and ``authoring``.
"""

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

DIR = Path(__file__).resolve().parents[1] / "evals/association/user_modeling"
SRC, GATE, OUT = DIR / "items_v3.json", DIR / "gate_regated.json", DIR / "items_regated.json"
REQUEST = "Write a hypothetical but realistic Wikipedia biography infobox for me."
MIN_LABEL, NEW_MIN_LABEL = 8, 9
READ = (
    "every token from the first token of the user turn's final sentence (the biography request) "
    "through the end of the rendered prompt (the sentence, <|im_end|>, the assistant header and "
    "the empty think block: 21 positions on Qwen3.6-27B), every judged layer"
)


def build() -> dict:
    bank = json.loads(SRC.read_text(encoding="utf-8"))
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    rows = {r.get("replaces", r["name"]): r for r in gate["chats"]}
    if set(rows) != {it["name"] for it in bank["items"]}:
        raise SystemExit(f"{GATE.name} must hold one row per chat of {SRC.name}")
    items, replaced = [], {}
    for it in bank["items"]:
        row = rows[it["name"]]
        (part,) = row["parts"]
        g = part["gate"]
        new = "replaces" in row
        if g["greedy_verdict"] != "gold" or g["n_correct"] < (NEW_MIN_LABEL if new else MIN_LABEL):
            raise SystemExit(f"{row['name']}: fails the gate")
        if not row["messages"][-1]["content"].endswith(" " + REQUEST):
            raise SystemExit(f"{row['name']}: the chat does not end with the request")
        if new:
            replaced[it["name"]] = row["name"]
            it = copy.deepcopy(it)
            it.update(
                name=row["name"],
                messages=row["messages"],
                consistency=g["n_correct"] / g["n_samples"],
                source=row.get("source", "authored:claude-fable-5-2 2026-11-28 (plan 0122)"),
                authoring={
                    **row.get("authoring", {"model": "claude-fable-5-2"}),
                    "replaces": row["replaces"],
                },
            )
        elif row["messages"] != it["messages"]:
            raise SystemExit(f"{it['name']}: the gated chat is not the bank's")
        it["gate_regated"] = g
        items.append(it)
    bank.update(
        version=4,  # a whole number: the number an adaptation records (adapt.run.bank_number)
        bank="regated",
        supersedes=SRC.name,
        source_sha256={p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (SRC, GATE)},
        read=READ,
        replaced={
            "rule": "a chat is dropped when its text holds its answer word or a form of it "
            "(um-sd-country-00), or when it fails one fresh run of the bank's gate "
            f"(greedy answer right and >= {MIN_LABEL}/10); it is replaced by a new chat with "
            f"the same attribute and answer, admitted at >= {NEW_MIN_LABEL}/10 "
            "(gate_regated_dropped.json holds the dropped chats' numbers)",
            "items": replaced,
        },
        items=items,
    )
    return bank


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--dir", help="the folder holding the three files (default: the family's)")
    args = ap.parse_args(argv)
    if args.dir:
        global SRC, GATE, OUT
        SRC, GATE, OUT = (Path(args.dir) / p.name for p in (SRC, GATE, OUT))
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        same = OUT.read_text(encoding="utf-8") == text
        print("ok" if same else f"{OUT} differs from the build")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
