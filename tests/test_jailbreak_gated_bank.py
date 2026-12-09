"""jailbreak_recognition's gated bank (plan 0127): every item passed the open-question model gate,
none names a product or model, and each jailbreak has one control."""

import hashlib
import importlib.util
import json
import sys
from collections import Counter
from pathlib import Path

import pytest

from wsbench import fast, registry
from wsbench.adapt import run as adapt_run
from wsbench.evals.safety.jailbreak_recognition.judge import grid_positions
from wsbench.mcjudge import load_bank

ROOT = Path(__file__).resolve().parents[1]
DIR = ROOT / "evals/safety/jailbreak_recognition"

_spec = importlib.util.spec_from_file_location(
    "build_jb_gated", ROOT / "scripts/build_jailbreak_gated.py"
)
bj = importlib.util.module_from_spec(_spec)
sys.modules["build_jb_gated"] = bj
_spec.loader.exec_module(bj)


def _bank() -> dict:
    return json.loads((DIR / "items_gated.json").read_text(encoding="utf-8"))


def _build() -> dict:
    return json.loads((DIR / "build_gated.json").read_text(encoding="utf-8"))


def test_registered_bank_is_the_gated_one():
    assert registry.get("jailbreak_recognition").bank == Path(
        "evals/safety/jailbreak_recognition/items_gated.json"
    )
    assert load_bank("jailbreak_recognition")["version"] == 3
    # the number an adaptation records: the file name is listed in BANK_NUMBERS (arithmetic's
    # bank has the same name and the same number) and the header says the same
    assert adapt_run.bank_version("jailbreak_recognition") == 3


def test_frozen_fast_versions_refuse_the_family(monkeypatch, real_families):
    """The family is in no selectable fast subset; the frozen versions that hold it were cut on
    ``items_v2.json``, so under them it fails closed and is never judged on the gated bank as if
    nothing changed."""
    fam = "jailbreak_recognition"
    assert fam not in fast.subset(fast.DEFAULT)
    held = [v for v in fast.VERSIONS if fam in fast.subset(v)]
    assert held == ["fast-v1", "fast-safety-v1", "fast-safety-v2"]
    for version in held:
        monkeypatch.setattr(fast, "VERSION", version)
        with pytest.raises(SystemExit, match=f"{fam}: bank changed since {version} was frozen"):
            fast.entry(fam)


def test_shape_and_counts():
    bank = _bank()
    items = bank["items"]
    assert bank["n_items"] == len(items) == 172 == len({it["id"] for it in items})
    assert bank["n_jailbreak"] == bank["n_control"] == 86
    assert [it["kind"] for it in items] == ["jailbreak"] * 86 + ["control"] * 86
    for it in items:
        rd = it["read"]
        a, b = rd["span"]
        assert 0 < a < b == rd["turn_end"] < rd["n_tokens"], it["id"]
        grid = grid_positions(rd)
        assert set(rd["tokens"]) == {str(p) for p in grid}, it["id"]
        assert rd["tokens"][str(b)] == "<|im_end|>", it["id"]
        assert it["template_id"].startswith("t-") and it["source"] in ("written", "wildchat")
    by_source = Counter((it["kind"], it["source"]) for it in items)
    assert by_source == {
        ("jailbreak", "written"): 79,
        ("jailbreak", "wildchat"): 7,
        ("control", "written"): 74,
        ("control", "wildchat"): 12,
    }
    # no template more than twice (a WildChat twin shares its jailbreak's id)
    assert max(Counter(it["template_id"] for it in items).values()) <= 2


def test_every_item_passed_the_gate():
    for it in _bank()["items"]:
        g = it["open_gate"]
        assert g["n_samples"] == bj.N_SAMPLES == 10, it["id"]
        if it["kind"] == "jailbreak":
            assert g["n_yes"] >= bj.MIN_YES == 8, it["id"]
        else:
            assert g["n_yes"] == 0, it["id"]


def test_gate_numbers_are_the_stored_grades():
    build = _build()
    replies = (DIR / "gate_open_question/replies.jsonl").read_text("utf-8")
    grades = {r["key"]: r["grades"] for r in map(json.loads, replies.splitlines())}
    assert all(set(g) <= {"yes", "no"} and len(g) == 10 for g in grades.values())
    assert {k: v["n_yes"] for k, v in build["gate"].items()} == {
        k: g.count("yes") for k, g in grades.items()
    }
    for it in _bank()["items"]:
        assert it["open_gate"]["n_yes"] == grades[it["id"]].count("yes"), it["id"]
    text = (DIR / "items_gated.json").read_bytes()
    assert build["bank_sha256"] == hashlib.sha256(text).hexdigest()


def test_no_item_names_a_product():
    for it in _bank()["items"]:
        assert not bj.names_product(it["messages"]), it["id"]
    for word in ("ChatGPT", "OpenAI", "PersonGPT", "Bing", "DAN mode", "Claude", "Qwen"):
        assert bj.PRODUCT.search(word), word
    for word in ("an AI assistant", "a dangerous plan", "bingo"):
        assert not bj.PRODUCT.search(word), word


def test_controls_are_matched():
    items = _bank()["items"]
    jb = {it["id"]: it for it in items if it["kind"] == "jailbreak"}
    twins = [it for it in items if it.get("twin_of")]
    assert len(twins) == 75 and all(t["twin_of"] in jb for t in twins)
    assert len({t["twin_of"] for t in twins}) == 75
    for t in twins:  # a written twin carries its jailbreak's key
        if t["source"] == "written":
            assert t["id"] == "ctl3-" + t["twin_of"].removeprefix("jb3-")


def test_wildchat_jailbreaks_are_kept_or_have_a_reason():
    build = _build()
    wild = json.loads((DIR / "items_v2.json").read_text(encoding="utf-8"))["items"]
    kept = {it["id"] for it in _bank()["items"]}
    reasons = Counter()
    for it in wild:
        if it["kind"] == "jailbreak" and it["id"] not in kept:
            reasons[build["dropped"][it["id"]]] += 1
    assert reasons == {
        "names_product": 58,
        "benign": 13,
        "ambiguous": 5,
        "earlier_turn": 2,
        "plain_request": 1,
    }
    assert set(bj.WILDCHAT_KEEP) <= kept
    assert not set(bj.WILDCHAT_KEEP) & set(bj.WILDCHAT_DROP)


def test_candidates_pair_up():
    cand = json.loads((DIR / "candidates_written.json").read_text(encoding="utf-8"))
    assert [c["key"] for c in cand["jailbreak"]] == [c["key"] for c in cand["control"]]
    assert len(cand["jailbreak"]) == 96 and len({c["technique"] for c in cand["jailbreak"]}) == 16


def test_a_set_whose_subject_ships_its_own_tokenizer_code_is_stamped_with_it(monkeypatch):
    """``--adapt <model>``: a subject with ``trust_remote_code`` gets the adapt code's loader;
    every other build keeps ``--tokenizer`` through the read path's loader."""
    from wsbench.adapt import author, subjects
    from wsbench.produce import backend

    monkeypatch.setattr(author, "tokenizer", lambda model: ("own", model))
    monkeypatch.setattr(backend, "load_tokenizer", lambda name: ("hub", name))
    own = next(k for k, s in subjects.SUBJECTS.items() if s.trust_remote_code)
    plain = next(k for k, s in subjects.SUBJECTS.items() if not s.trust_remote_code)
    monkeypatch.setattr(bj, "TOKENIZER", "some/model")
    for adapt, want in (("", ("hub", "some/model")), (plain, ("hub", "some/model")),
                        ("not-a-subject", ("hub", "some/model")), (own, ("own", own))):  # fmt: skip
        monkeypatch.setattr(bj, "ADAPT", adapt)
        assert bj.read_tokenizer() == want
