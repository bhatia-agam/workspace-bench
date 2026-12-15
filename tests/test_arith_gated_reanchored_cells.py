"""scripts/build_arith_gated.py for a set whose arithmetic cells were re-anchored on the subject's
own render (``cell.pos`` = the subject's offset, ``cell.pos_qwen`` = the 27B's): the rebuilt
items keep that shape. Call-free."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "evals/computational/arithmetic_intermediates/items_v2.json"


def _build(tmp_path: Path, shift: int | None, split: bool = False) -> dict:
    bank = json.loads(V2.read_text(encoding="utf-8"))
    items = [it for it in bank["items"] if it["variant"] not in ("subsubx", "fracsmall")][:40]
    if shift is not None:
        for k, it in enumerate(items):
            q = it["cell"]["pos"]
            it["cell"] = {**it["cell"], "pos": q + shift + (split and k == 0), "pos_qwen": q}
    bank["items"] = items
    bank["adapt"] = {"model": "a-subject"}
    src, gate, out = tmp_path / "bank.json", tmp_path / "gate", tmp_path / "out.json"
    gate.mkdir(exist_ok=True)
    src.write_text(json.dumps(bank), encoding="utf-8")
    plain = [
        {**it, "cell": {k: v for k, v in it["cell"].items() if k != "pos_qwen"}} for it in items
    ]
    reqs = [{"key": it["name"], "candidate": False, "item": it} for it in plain]
    (gate / "requests.jsonl").write_text("".join(json.dumps(r) + "\n" for r in reqs))
    replies = [
        {"key": it["name"], "greedy": it["answer"], "sampled": [it["answer"]] * 10,
         "n_prompt_tokens": 34}
        for it in items
    ]  # fmt: skip
    (gate / "replies.jsonl").write_text("".join(json.dumps(r) + "\n" for r in replies))
    meta = {"model": "m", "revision": "r", "sampling": {}, "max_tokens": 16}
    (gate / "replies.meta.json").write_text(json.dumps(meta))
    habit = tmp_path / "habit.json"
    habit.write_text(json.dumps({"rule": "none", "largest_share": {}}))
    cmd = [
        sys.executable,
        str(ROOT / "scripts/build_arith_gated.py"),
        "bank",
        "--source",
        str(src),
        "--gate-dir",
        str(gate),
        "--habit",
        str(habit),
        "--out",
        str(out),
        "--short",
    ]
    subprocess.run(cmd, check=True, capture_output=True, cwd=ROOT)
    return json.loads(out.read_text(encoding="utf-8"))


def test_reanchored_offsets_are_kept(tmp_path):
    bank = _build(tmp_path, 6)
    assert len(bank["items"]) == 40
    assert all(it["cell"]["pos"] == it["cell"]["pos_qwen"] + 6 for it in bank["items"])
    assert "pos_qwen" in bank["read"]


def test_equal_offsets_and_plain_cells_are_unchanged(tmp_path):
    for shift in (0, None):
        bank = _build(tmp_path, shift)
        assert all("pos_qwen" not in it["cell"] and it["cell"]["pos"] < -6 for it in bank["items"])
        assert "pos_qwen" not in bank["read"]


def test_two_offsets_for_one_cell_stop_the_build(tmp_path):
    with pytest.raises(subprocess.CalledProcessError):
        _build(tmp_path, 6, split=True)
