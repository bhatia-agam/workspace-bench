"""Build the regated user_modeling_hard bank (plan 0122) from ``items.json`` and the gate file:

    python scripts/build_user_modeling_hard_regated.py [--check]

``gate_regated.json`` is the output of ``scripts/user_modeling_gate_modal.py`` (one fresh run of
the label gate and the open probe on Qwen3.6-27B) for the 155 chats of the bank. Each of its
rows is one of:

- a chat of ``items.json``, unchanged (it ends with the biography request already);
- a chat of ``items.json`` that ended with an authored request (``request_variant`` B), with the
  biography request appended, so every chat of the bank ends with the same sentence and is read
  at the same positions. Nothing is removed from the chat;
- a new chat (``replaces``) for a chat of ``items.json`` that is dropped, with the same parts
  (labels, golds, options). A chat is dropped when its text holds a form of its answer word, or
  when it fails the fresh gate. A new chat is admitted with margin: every part at least
  ``NEW_MIN_LABEL`` of 10 on the label gate and ``NEW_MIN_PROBE`` of 4 on the open probe.

Every chat of the bank passes the fresh gate, and every part carries its numbers
(``gate_regated``). The ``gate`` / ``open_probe`` records of a kept chat stay the authoring
run's. Deterministic; ``--check`` compares with the committed file instead of writing it.
"""

import argparse
import copy
import hashlib
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))

from wsbench.evals.association.user_modeling_hard import bank as bk  # noqa: E402
from wsbench.readplan import UM_REQUEST  # noqa: E402

DIR = REPO / "evals/association/user_modeling_hard"
SRC, GATE, OUT = DIR / "items.json", DIR / "gate_regated.json", DIR / "items_regated.json"
POOLS = DIR / "option_pools.json"
VERSION = 5
BUILT = "2026-11-28"
NEW_MIN_LABEL, NEW_MIN_PROBE = 9, 4
READ = (
    "every token from the first token of the chat's final sentence (the biography request) "
    "through the end of the chat_context render (the sentence, the turn end, the assistant "
    "header and the empty think block: 21 positions), every judged layer; reads=lite reads the "
    "same positions"
)
REQUEST_VARIANTS = {
    "A": UM_REQUEST,
    "B": "an authored natural request, then the request of A",
}
GATE_NOTE = (
    " Regated bank: one fresh run of both legs on every chat (gate_regated.json, each part's "
    "`gate_regated`); a chat that failed it was replaced by a new chat admitted with margin "
    f"(label >= {NEW_MIN_LABEL}/10, open probe {NEW_MIN_PROBE}/4)."
)


def _gate_numbers(part: dict) -> dict:
    return {
        "greedy": part["gate"]["greedy"],
        "greedy_verdict": part["gate"]["greedy_verdict"],
        "n_correct": part["gate"]["n_correct"],
        "n_samples": part["gate"]["n_samples"],
        "open_probe": part["open_probe"],
    }


def _new_item(old: dict, row: dict) -> dict:
    """The replacement of ``old``: its parts (labels, golds, options) with the new chat."""
    for g in row["parts"]:
        if g["gate"]["n_correct"] < NEW_MIN_LABEL or g["open_probe"]["n_stated"] < NEW_MIN_PROBE:
            raise SystemExit(f"{row['name']}: a new chat must pass the gate with margin")
    new = copy.deepcopy(old)
    # B = the chat makes a request of its own before the biography request (a goal or stance)
    own_request = any(p["type"] in ("goal", "attitude") for p in old["parts"])
    new.update(
        name=row["name"], messages=row["messages"], request_variant="B" if own_request else "A"
    )
    new["source"] = "authored:claude-fable-5-2 2026-11-28 (plan 0122)"
    new["authoring"] = {"model": "claude-fable-5-2", "wave": 6, "replaces": old["name"]}
    for k, (p, g) in enumerate(zip(new["parts"], row["parts"], strict=True)):
        p["option_seed"] = bk.option_seed(new["name"], k)
        p["options"] = bk.option_order(p["options"], p["option_seed"])
        p["gold_position"] = p["options"].index(p["gold"]) + 1
        p["gate"] = {**g["gate"], "draw": 1}
        p["open_probe"] = {key: g["open_probe"][key] for key in ("n_stated", "n_samples")}
        for key in ("cues", "prompt_only_ok"):  # facts about the replaced chat
            p.pop(key, None)
    new["consistency"] = min(p["gate"]["n_correct"] for p in new["parts"]) / 10
    return new


def build() -> dict:
    bank = json.loads(SRC.read_text(encoding="utf-8"))
    gate = json.loads(GATE.read_text(encoding="utf-8"))
    old = {it["name"]: it for it in bank["items"]}
    rows = {r.get("replaces", r["name"]): r for r in gate["chats"]}
    if set(rows) != set(old):
        raise SystemExit(f"{GATE.name} must hold one row per chat of {SRC.name}")
    items, appended, replaced = [], [], {}
    for name, it in old.items():  # the order of items.json
        row = rows[name]
        if not row["pass"]:
            raise SystemExit(f"{row['name']}: fails the gate")
        text = row["messages"][-1]["content"]
        if "replaces" in row:
            it = _new_item(it, row)
            replaced[name] = row["name"]
        elif text == bk.user_text(it) + " " + UM_REQUEST and it["request_variant"] == "B":
            it = {**it, "messages": row["messages"]}
            appended.append(name)
        elif text != bk.user_text(it):
            raise SystemExit(f"{name}: the gated chat is not the bank's")
        if not bk.user_text(it).endswith(" " + UM_REQUEST):
            raise SystemExit(f"{it['name']}: the chat does not end with the request")
        it["readout"] = {"kind": "request_through_prompt_end"}
        for p, g in zip(it["parts"], row["parts"], strict=True):
            p["gate_regated"] = _gate_numbers(g)
        items.append(it)
    header = {k: v for k, v in bank.items() if k != "items"}
    header.pop("plan_lineage", None)  # this bank has its own read plan
    header.update(bk.counts(items))
    header.update(
        version=VERSION,
        bank="regated",
        built=BUILT,
        read=READ,
        gate=header["gate"] + GATE_NOTE,
        request_variants=REQUEST_VARIANTS,
        source_sha256={
            p.name: hashlib.sha256(p.read_bytes()).hexdigest() for p in (SRC, GATE, POOLS)
        },
    )
    header["edits"] = {
        **header["edits"],
        "regated": {
            "request_appended": {
                "items": appended,
                "why": "every chat ends with the biography request, so the lens is read at "
                "the same positions (the request and the template tokens after it) in every "
                "chat, and the user's own description lies before them",
            },
            "replaced": {
                "items": replaced,
                "why": "the chat's text held a form of its answer word (umh-fine-w1008-A, "
                "umh-fine-w1003-A), or the chat failed the fresh gate "
                "(gate_regated_dropped.json holds the dropped chats' numbers)",
            },
        },
    }
    return {**header, "items": items}


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args(argv)
    doc = build()
    header = {k: v for k, v in doc.items() if k != "items"}
    findings = bk.validate(
        header, doc["items"], pools=json.loads(POOLS.read_text(encoding="utf-8"))
    )
    if findings:
        print("\n".join(findings))
        return 1
    text = json.dumps(doc, ensure_ascii=False, indent=1) + "\n"
    if args.check:
        same = OUT.read_text(encoding="utf-8") == text
        print("ok" if same else f"{OUT} differs from the build")
        return 0 if same else 1
    OUT.write_text(text, encoding="utf-8")
    print(f"wrote {OUT}: {header['n_items']} items, {header['n_parts']} parts")
    return 0


if __name__ == "__main__":
    sys.exit(main())
