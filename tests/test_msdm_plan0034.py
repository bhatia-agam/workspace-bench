"""model_specific_directed_modulation, plan 0034 (Camila's "Directed modulation obscure" section,
O1-O2, and G8): the rename, the control arms and the full carrier span."""

import hashlib
import json
import subprocess
import sys
from pathlib import Path

import pytest

from wsbench import readplan, reads, registry
from wsbench.baselines import text_inversion as ti
from wsbench.evals.model_specific import model_specific_directed_modulation as pkg
from wsbench.evals.model_specific.model_specific_directed_modulation import controls, judge, prompts

REPO = Path(__file__).resolve().parents[1]
NAME = "model_specific_directed_modulation"
BANK = registry.family_root(NAME) / "items.json"


@pytest.fixture(autouse=True)
def _registered(real_families):
    return real_families


# ---------------------------------------------------------------- O1 rename


def test_both_old_names_resolve_and_ati_entry_valid():
    for old in ("dm_category_default", "directed_modulation_obscure"):
        assert registry.canonical(old) == NAME
    assert sorted(registry.legacy_names(NAME)) == [
        "directed_modulation_obscure",
        "dm_category_default",
    ]
    spec = registry.get(NAME)
    assert spec.title == "Model-specific directed modulation" and spec.group == "model_specific"
    assert NAME in ti.CRAFTED
    entry = ti.subset_entry(NAME)
    # gated again under the judge on the five-option bank, by two readers (plan 0132): the entry
    # of the rename (its `renamed_from` restamp) is replaced
    assert len(entry["ids"]) == 58 and entry["bank_sha"] == ti.bank_fingerprint(NAME)
    assert entry["panel"] == "panel-qwen-opus" and entry["instrument"] == prompts.PROMPT_VERSION
    assert ti.subset_entry("directed_modulation_obscure") == entry
    frozen = json.loads(ti.FROZEN.read_text("utf-8"))
    assert "directed_modulation_obscure" not in frozen and "dm_category_default" not in frozen


def test_bank_byte_identical_after_the_move():
    header = json.loads(BANK.read_text("utf-8"))
    assert header["family"] == "dm_category_default" and len(header["items"]) == 98
    assert hashlib.sha256(BANK.read_bytes()).hexdigest().startswith("b905301248d3")


# ---------------------------------------------------------------- O2 every arm, new items


def test_dmo_control_arm_rows_differ_only_in_prompt():
    plan = {s.id: s for s in readplan.plan(NAME)}
    for arm in controls.ARMS:
        rows = controls.control_rows(arm)
        assert [r.id for r in rows] == list(plan)
        for r in rows:
            p = plan[r.id]
            a, b = r.row(), p.row()
            assert {k: v for k, v in a.items() if k != "text"} == {
                k: v for k, v in b.items() if k != "text"
            }
            assert a["text"] != b["text"] and a["text"].endswith(b["text"].split(" Now ", 1)[1])
            if arm == "nothink":
                assert "Think about" not in a["text"]
            else:
                assert "Alice's" in a["text"] and "your" not in a["text"].split(" Now ")[0]


@pytest.mark.parametrize("arm", controls.ARMS)
def test_dmo_control_plan_file_matches_rows(arm, tmp_path):
    out = tmp_path / f"plan-dmo-{arm}"
    r = subprocess.run(
        [
            sys.executable,
            str(REPO / "scripts/dmo_control_plan.py"),
            "--arm",
            arm,
            "--out",
            str(out),
        ],
        capture_output=True,
        text=True,
        cwd=REPO,
    )
    assert r.returncode == 0, r.stderr
    got = [json.loads(x) for x in (out / f"{NAME}.jsonl").read_text("utf-8").splitlines()]
    want = [s.row() for s in controls.control_rows(arm)]
    assert got == want
    assert reads.plan_sha_rows(got) != reads.plan_sha(NAME)  # a full-sidecar merge is refused


# ---------------------------------------------------------------- G8


def test_dmo_full_span():
    assert pkg.SPEC.min_full_positions == judge.MIN_CARRIER_TOKENS == 7
    assert pkg.SPEC.full_contiguous is True
    assert pkg.SPEC.task_note == prompts.DIGEST_TASK_NOTE
