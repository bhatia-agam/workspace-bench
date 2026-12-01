"""buggy_code's paired bank (plan 0125): pairs only, every pair gated on Qwen3.6-27B in one
run, each kept item its source record plus the gate numbers; read at every token; stamped
+paired-bank. The older banks stay frozen with their last-token read plan. No API calls."""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from wsbench import readplan, reads, registry
from wsbench.banks import load_bank
from wsbench.evals.computational.buggy_code import judge
from wsbench.evals.computational.buggy_code import prompts as bp

REPO = Path(__file__).resolve().parents[1]
DIR = REPO / "evals/computational/buggy_code"
FIRST, SOURCE, PAIRED = DIR / "items.json", DIR / "items_v2.json", DIR / "items_paired.json"
PLAN_SHA_SOURCE = "4f3419aa2798700524635d3546c9f47f447d2b70747659537457b90ab034a126"
PLAN_SHA_PAIRED = "08c1b04049a2426c642d4dc8bf44a89ac63690649801be22fe8a550ea6143829"


def _raw(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture(autouse=True)
def _registered(monkeypatch, real_families):
    monkeypatch.delenv("WSB_BANK_FILE_BUGGY_CODE", raising=False)


def test_the_bank_is_built_from_its_source_and_the_gate_run():
    script = REPO / "scripts/build_buggy_paired_bank.py"
    done = subprocess.run([sys.executable, str(script), "--check"], capture_output=True)
    assert done.returncode == 0, done.stdout
    bank = _raw(PAIRED)
    assert bank["bank"] == "paired" and bank["supersedes"] == "items_v2.json"
    assert registry.FAMILIES["buggy_code"].bank == Path(
        "evals/computational/buggy_code/items_paired.json"
    )
    assert len(_raw(FIRST)["items"]) == 63 and len(_raw(SOURCE)["items"]) == 143  # frozen


def test_pairs_only_and_every_pair_gated():
    bank = _raw(PAIRED)
    items = bank["items"]
    info = bank["build"]
    assert len(items) == info["n_items"] == 118 and info["n_pairs"] == 59
    assert len({it["name"] for it in items}) == 118
    assert len(judge.pairs_of(load_bank(PAIRED)[1])) == 59
    for b, c in zip(items[::2], items[1::2], strict=True):  # a buggy program, then its twin
        assert b["src"] == "buggy" and c["src"] == "clean", b["name"]
        assert b["twin"] == c["name"] and c["twin"] == b["name"]
        assert b["lang_group"] == c["lang_group"] and b["cause"] and isinstance(b["bug_line"], int)
        gb, gc = b["pair_gate"], c["pair_gate"]
        assert gb["pass"] and gc["pass"]
        right, asked = map(int, gb["answers_right"].split("/"))
        told, of = map(int, gb["volunteers"].split("/"))
        assert right >= 4 and asked == 6 and told <= 2 and of == 11
        ok, n = map(int, gc["samples_right"].split("/"))
        assert gc["greedy_right"] and ok >= 8 and n == 10 and gc["bug_claim"] is False
        assert gb["executed"] != gc["executed"]  # the bug changes what the program does
        assert c["verified"].startswith("exec: ") or not gc["executed"].startswith("not executed")
    # the source's 64 pairs = 59 kept + 5 dropped on a gate; its 15 unpaired items are gone
    assert len(info["dropped_pairs"]) == 5 and len(info["dropped_unpaired"]) == 15
    assert all(not d["buggy"]["pass"] for d in info["dropped_pairs"])


def test_kept_items_are_their_source_records():
    source = {it["name"]: it for it in _raw(SOURCE)["items"]}
    bank = _raw(PAIRED)
    new = {r["new"]: r for r in bank["build"]["replaced_twins"]}
    retwinned = {r["pair"] for r in new.values()}
    assert sorted(new) == ["c-off-by-one-clean", "py-accumulator-reset-in-loop-clean"]
    for it in bank["items"]:
        rest = {k: v for k, v in it.items() if k != "pair_gate"}
        if it["name"] in new:  # the buggy program with only the bug fixed, executed in the gate
            buggy = source[it["twin"]]["code"].split("\n")
            clean = it["code"].split("\n")
            assert len(buggy) == len(clean), it["name"]
            assert sum(a != b for a, b in zip(buggy, clean, strict=True)) <= 2, it["name"]
            assert it["verified"] == it["pair_gate"]["executed"]
        elif it["name"] in retwinned:
            assert {**rest, "twin": source[it["name"]]["twin"]} == source[it["name"]]
        else:
            assert rest == source[it["name"]], it["name"]


def test_the_bank_is_read_at_every_token(monkeypatch):
    rows = readplan.plan("buggy_code")
    assert [s.id for s in rows] == [it["id"] for it in load_bank(PAIRED)[1]]
    assert reads.plan_sha("buggy_code") == PLAN_SHA_PAIRED
    for s in rows:
        assert s.render == "bare" and s.positions == {"kind": "all"}
        assert s.layers == readplan.GRID
    spec = registry.FAMILIES["buggy_code"]
    assert spec.min_full_positions == 30 and spec.full_contiguous
    # the older banks keep the read they were frozen with: the last token
    monkeypatch.setenv("WSB_BANK_FILE_BUGGY_CODE", str(SOURCE))
    assert reads.plan_sha("buggy_code") == PLAN_SHA_SOURCE
    assert all(s.positions == {"kind": "final_token"} for s in readplan.plan("buggy_code"))


def test_stamp_by_bank():
    assert registry.FAMILIES["buggy_code"].judge.prompt_version == bp.PROMPT_VERSION
    assert bp.PROMPT_VERSION == "buggy-realbug-2026-11-27+paired-bank"
    assert bp.PROMPT_VERSION == bp.JUDGE_PROMPT_VERSION + "+paired-bank"
    assert judge.instrument(_raw(PAIRED)) == bp.PROMPT_VERSION
    assert judge.instrument(_raw(SOURCE)) == bp.JUDGE_PROMPT_VERSION + "+bank-v2"
    assert judge.instrument(_raw(FIRST)) == bp.JUDGE_PROMPT_VERSION  # no tag: no suffix
