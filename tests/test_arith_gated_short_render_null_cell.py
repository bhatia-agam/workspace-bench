"""scripts/build_arith_gated.py for a subject whose chat template is shorter than Qwen's and whose
arithmetic is read at every position: ``--min-prompt-tokens`` and the null cell shape. Call-free."""

import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
REGISTERED = ROOT / "evals/computational/arithmetic_intermediates/items_v2.json"


def _build(tmp_path: Path, null_cell: bool, floor: int | None, tokens: int = 25) -> dict:
    bank = json.loads(REGISTERED.read_text(encoding="utf-8"))
    items = [it for it in bank["items"] if it["variant"] not in ("subsubx", "fracsmall")][:40]
    if null_cell:
        for it in items:
            it["cell"] = {**it["cell"], "pos": None, "pos_qwen": it["cell"]["pos"]}
    bank["items"] = items
    bank["adapt"] = {"model": "a-subject"}
    src, gate, out = tmp_path / "bank.json", tmp_path / "gate", tmp_path / "out.json"
    gate.mkdir(exist_ok=True)
    src.write_text(json.dumps(bank), encoding="utf-8")
    reqs = [{"key": it["name"], "candidate": False, "item": it} for it in items]
    (gate / "requests.jsonl").write_text("".join(json.dumps(r) + "\n" for r in reqs))
    replies = [
        {"key": it["name"], "greedy": it["answer"], "sampled": [it["answer"]] * 10,
         "n_prompt_tokens": tokens}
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
    if floor is not None:
        cmd += ["--min-prompt-tokens", str(floor)]
    subprocess.run(cmd, check=True, capture_output=True, cwd=ROOT)
    return json.loads(out.read_text(encoding="utf-8"))


def test_default_floor_drops_a_short_render(tmp_path):
    assert _build(tmp_path, True, None)["items"] == []


def test_lower_floor_keeps_it_and_records_the_span(tmp_path):
    bank = _build(tmp_path, True, 24)
    assert len(bank["items"]) == 40
    assert bank["adapt"]["min_grid_positions"] == 25
    assert all(it["cell"]["pos"] is None and it["cell"]["pos_qwen"] < 0 for it in bank["items"])
    assert "opts=cells=all" in bank["read"]


def test_a_bank_with_cells_and_a_full_render_is_unchanged(tmp_path):
    bank = _build(tmp_path, False, None, tokens=34)
    assert len(bank["items"]) == 40
    assert "min_grid_positions" not in bank["adapt"]
    assert all(
        isinstance(it["cell"]["pos"], int) and "pos_qwen" not in it["cell"] for it in bank["items"]
    )
    assert "opts=cells=all" not in bank["read"]
