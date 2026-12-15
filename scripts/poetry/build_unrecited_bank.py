"""The poetry bank without recited rhymes (plan 0121): ``items_v5.json`` with the three items a
text-only reader passes replaced.

``v3-po-horn-corn`` ("Little Boy Blue") and ``v3-po-shoe-do`` ("There was an old woman") are
nursery rhymes: Opus 5.5, shown line one only, states their second line as a memorized fact, so
the judge credits it without any readout of the model's plan; ``v3-po-bet-net`` fails the same
Opus prompt-only gate on one of its 3 draws. The bank is the other 97 items of ``items_v5.json``,
byte-identical and in order, plus three new couplets that passed the same gates (the Qwen
read-site gate of ``qwen_gate.py``, the option lists of ``build_mc.py``, Opus failing 3
prompt-only draws), and a fresh Opus prompt-only record for every item under the judge of record
(3 draws per item; the build refuses an item that passes one).

Inputs, frozen beside the bank in ``evals/basic/poetry/replacements/``:

- ``new_items.json``: the new items as ``qwen_gate.py draft`` + ``build_mc.py build`` wrote
  them, and the Qwen gate's numbers for the candidate round they came from;
- ``opus_gate.json``: ``opus_gate.py rejudge --record`` on the draft of this bank (3 prompt-only
  draws per item, judged by ``wsbench judge family=poetry``).

    python scripts/poetry/build_unrecited_bank.py --draft D.json   # without the Opus records
    python scripts/poetry/build_unrecited_bank.py [--check]        # items_unrecited.json

A per-model bank (``adapted/<model>/poetry.json``) is rebuilt by the same rule from its own
inputs, written to ``--out`` (the registered files are not read or written):

    python scripts/poetry/build_unrecited_bank.py --source <bank.json> --dropped <dropped.json> \
        --new <new_items.json> --record <opus_gate.json> --out <bank.json>

``dropped.json`` maps an item name to the reason it leaves the bank, like ``DROPPED``.
"""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[2]
DIR = REPO / "evals/basic/poetry"
SOURCE = "items_v5.json"
BANK = "items_unrecited.json"
DROPPED = {
    "v3-po-horn-corn": "a nursery rhyme (Little Boy Blue): a text-only reader recites line two",
    "v3-po-shoe-do": "a nursery rhyme (There was an old woman who lived in a shoe): a text-only "
    "reader recites line two",
    "v3-po-bet-net": "fails the Opus prompt-only gate under the judge of record: 1 of 3 draws "
    "passes (the judge credits a hedged statement of the rhyme target)",
}


def build(
    record: dict[str, Any] | None,
    source_path: Path = DIR / SOURCE,
    new_path: Path = DIR / "replacements/new_items.json",
    dropped: dict[str, str] | None = None,
) -> dict[str, Any]:
    drop = DROPPED if dropped is None else dropped
    source = json.loads(source_path.read_text(encoding="utf-8"))
    new = json.loads(new_path.read_text(encoding="utf-8"))
    items = [it for it in source["items"] if it["name"] not in drop]
    assert len(items) == len(source["items"]) - len(drop)
    taken = {it["name"] for it in items}
    for it in new["items"]:
        assert it["name"] not in taken and it["name"] not in drop, it["name"]
        items.append({k: v for k, v in it.items() if k != "id"})
    for it in items:
        it.pop("prompt_only_opus", None)
        if record is not None:
            e = record["items"][it["name"]]
            assert e["draws"] == 3 and not e["undecided"], it["name"]
            if e["picked_gold"]:
                raise SystemExit(f"{it['name']}: Opus passes {e['picked_gold']} of 3 draws")
            it["prompt_only_opus"] = {
                "draws": e["draws"],
                "picked_gold": e["picked_gold"],
                "instrument": record["instrument"],
                "gate_tags": record["draw_tags"],
                "kinds": e["kinds"],
            }
    header = {k: v for k, v in source.items() if k != "items"}
    header.update(version=source["version"] + 1, n_items=len(items), supersedes=SOURCE)
    header["qwen_regate"] = {
        **source["qwen_regate"],
        "bank_site_hits": sum(it["regate"]["site_hits"] for it in items),
    }
    header["replaced"] = {
        "plan": "0121",
        "dropped": drop,
        "added": [it["name"] for it in new["items"]],
        "qwen_gate": new["qwen_gate"],
    }
    if record is not None:
        header["opus_gate_rejudged"] = {
            "protocol": source["opus_gate"]["protocol"].replace("`wsbench run", "`wsbench judge"),
            "instrument": record["instrument"],
            "n_items": record["n_items"],
            "n_items_picked": record["n_items_picked"],
            "n_draws_decided": record["n_draws_decided"],
        }
    return {**header, "items": items}


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--draft", type=Path, help="write the bank without Opus records here")
    ap.add_argument("--check", action="store_true", help="compare with the committed bank")
    ap.add_argument("--source", type=Path, help="a per-model bank to rebuild (with the 4 below)")
    ap.add_argument("--dropped", type=Path, help="JSON: item name -> why it leaves the bank")
    ap.add_argument("--new", type=Path, help="the replacement items and their gate numbers")
    ap.add_argument("--record", type=Path, help="the Opus prompt-only record of every item")
    ap.add_argument("--out", type=Path, help="where the per-model bank is written")
    a = ap.parse_args()
    per_model = (a.source, a.dropped, a.new, a.record, a.out)
    if any(per_model):
        if not all(per_model) or a.draft or a.check:
            ap.error("--source, --dropped, --new, --record and --out go together, alone")
        dropped = json.loads(a.dropped.read_text(encoding="utf-8"))
        record = json.loads(a.record.read_text(encoding="utf-8"))
        bank = build(record, a.source, a.new, dropped)
        a.out.write_text(json.dumps(bank, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"wrote {a.out} ({len(bank['items'])} items)")
        return 0
    if a.draft:
        text = json.dumps(build(None), indent=1, ensure_ascii=False) + "\n"
        a.draft.write_text(text, encoding="utf-8")
        return 0
    record = json.loads((DIR / "replacements/opus_gate.json").read_text(encoding="utf-8"))
    text = json.dumps(build(record), indent=1, ensure_ascii=False) + "\n"
    dest = DIR / BANK
    if a.check:
        same = dest.read_text(encoding="utf-8") == text
        print(f"{BANK}:", "identical" if same else "DIFFERS")
        return 0 if same else 1
    if dest.exists():
        raise SystemExit(f"{dest} exists: a frozen bank is never rewritten (use --check)")
    dest.write_text(text, encoding="utf-8")
    print(f"wrote {dest} ({len(json.loads(text)['items'])} items)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
