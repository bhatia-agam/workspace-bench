"""chain_intermediates, the habit-free bank (plan 0138): bank v3 with the 22 questions whose scored
intermediate is a habit number replaced by gated chains, every option list rebuilt without
habit numbers, and the quote-only summary verdict's stamp. No API calls."""

import hashlib
import importlib.util
import json
from collections import Counter
from pathlib import Path

import pytest

from wsbench import readplan, reads, registry
from wsbench.evals.computational.chain_intermediates import judge
from wsbench.evals.computational.chain_intermediates import options as mcopt
from wsbench.evals.computational.chain_intermediates import prompts as cp

REPO = Path(__file__).resolve().parents[1]
FAMILY = "chain_intermediates"
DIR = REPO / "evals/computational/chain_intermediates"
V3, BANK = DIR / "items_v3.json", DIR / "items_habit_free.json"
BANK_SHA = "46fcffcae97d7d2b04cb4ebc20bad9e0754c9ae5d8b01c67353bc278b35ca0ff"
PLAN_SHA = "8004ddb510dcb97360260994bef2e2894e7d042d99d40e957a269e6ef7099275"
PIN = "WSB_BANK_FILE_CHAIN_INTERMEDIATES"
HABIT = {0, 1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 12, 14, 15, 16, 17, 24, 25, 32, 42}


def _raw(p: Path) -> dict:
    return json.loads(p.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location(
        "build_chain_habit_free", REPO / "scripts/build_chain_habit_free.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(autouse=True)
def _registered(monkeypatch, real_families):
    monkeypatch.delenv(PIN, raising=False)


def test_the_bank_is_frozen_registered_and_passes_its_own_check(build):
    assert hashlib.sha256(BANK.read_bytes()).hexdigest() == BANK_SHA
    assert registry.FAMILIES[FAMILY].bank == Path(
        "evals/computational/chain_intermediates/items_habit_free.json"
    )
    assert registry.bank_path(FAMILY).name == "items_habit_free.json"
    assert build.check() == ""


def test_the_bank_is_v3_minus_the_habit_questions_plus_gated_chains(build):
    v3, bank = _raw(V3), _raw(BANK)
    assert mcopt.HABIT_NUMBERS == HABIT and build.HABIT == HABIT
    assert bank["version"] == 4 and bank["supersedes"] == "items_v3.json" and bank["n"] == 120
    gone = bank["selection"]["dropped_v3"]
    assert gone == build.dropped(v3["items"]) and len(gone) == 22
    assert gone["chain-v3-d2p-0095"] == [42]
    strip = lambda it: {k: v for k, v in it.items() if k != "mc"}  # noqa: E731
    kept = [it for it in v3["items"] if it["name"] not in gone]
    assert [strip(it) for it in bank["items"][:98]] == [strip(it) for it in kept]
    new = bank["items"][98:]
    assert len(new) == 22 and all(it["name"].startswith("chain-v4-") for it in new)
    earlier = {it["prompt"] for it in v3["items"]}
    assert not {it["prompt"] for it in new} & earlier
    # 20 depth-2 and 2 depth-3 questions went; no depth-3 candidate passed the gate and its
    # probes (0 of 120), so every new chain is depth 2
    depth = lambda items: dict(sorted(Counter(it["depth"] for it in items).items()))  # noqa: E731
    assert depth([it for it in v3["items"] if it["name"] in gone]) == {2: 20, 3: 2}
    assert depth(new) == {2: 22} and depth(bank["items"]) == {2: 115, 3: 5}
    assert sum(len(it["mc"]) for it in bank["items"]) == 125
    for it in new:
        assert not build.b3.violations(it) and it["gate"]["last"]["correct"] == 10
    # no question has a habit number as a scored intermediate, none is a wrong option
    for it in bank["items"]:
        assert not set(it["intermediates"]) & HABIT, it["name"]
        for s in it["mc"]:
            assert not set(s["options"]) & HABIT and not mcopt.check_slot(it, s), it["name"]
    ranks = Counter(mcopt.sorted_rank(s) for it in bank["items"] for s in it["mc"])
    assert max(ranks.values()) <= mcopt.MAX_RANK_SHARE * sum(ranks.values())


def test_the_bank_reads_its_own_plan(monkeypatch):
    rows = readplan.plan(FAMILY)
    assert [s.id for s in rows] == [it["name"] for it in _raw(BANK)["items"]]
    assert reads.plan_sha(FAMILY) == PLAN_SHA
    bank_rows = {r["id"]: r for r in (s.row() for s in rows)}
    monkeypatch.setenv(PIN, str(V3))
    v3_rows = {r["id"]: r for r in (s.row() for s in readplan.plan(FAMILY))}
    kept = [i for i in v3_rows if i in bank_rows]
    # the 98 kept rows equal bank v3's: their reads serve the habit-free bank
    assert len(kept) == 98 and all(v3_rows[i] == bank_rows[i] for i in kept)


def test_the_builder_never_draws_a_habit_number():
    item = {
        "name": "t", "start": 37, "answer": 46, "literals": [9, 37], "intermediates": [23],
        "distractors": [[24, 25, 22, 21]],
    }  # fmt: skip
    built = mcopt.build_mc([item, {**item, "name": "u", "intermediates": [29]}])
    for name in ("t", "u"):
        (slot,) = built[name]
        assert not set(slot["options"]) & HABIT
    assert mcopt.error_path(item, 0) == [22, 21]
    old = {"slot": 0, "gold": 23, "options": [23, 12, 22, 21, 26, 27, 28, 29]}
    assert mcopt.check_slot(item, old) == ["forbidden option(s) [12]"]
    assert mcopt.check_slot(item, old, habits=False) == []


def test_stamp():
    assert cp.GATE_VERSION == "quote-check" and cp.MC_CALL_VERSION == "chain-mc-2026-11-30"
    assert cp.INSTRUMENT_V2 == "chain-mc-2026-11-30+quote-check+start-op+key-ex2"
    assert cp.PROMPT_VERSION == cp.INSTRUMENT_V2 + "+bank-v4"
    assert registry.FAMILIES[FAMILY].judge.prompt_version == cp.PROMPT_VERSION
    assert judge.instrument() == cp.PROMPT_VERSION and judge.bank_tag() == "+bank-v4"
    # the native instrument (the ATI gate's) did not move
    assert cp.NATIVE_PROMPT_VERSION == "chain-free-2026-10-30"
