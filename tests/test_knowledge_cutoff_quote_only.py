"""knowledge_cutoff plan 0134: the deterministic gates are gone. The ONE code check on a judge's
pick is that its quote is found in the readouts (``digest.quote_ok``); summary mode has its own
prompt with the most-stated rule and reads the shared digest defaults. ``run_calls`` / the LLM
are scripted; nothing calls an API."""

import dataclasses
import hashlib
import json
from pathlib import Path

import pytest
from conftest import native_args, write_jsonl
from summary_fakes import FakeLLM, first_lines_digest, summary_args

from wsbench import digest
from wsbench.evals.model_specific import knowledge_cutoff
from wsbench.evals.model_specific.knowledge_cutoff import judge, prompts
from wsbench.evals.model_specific.knowledge_cutoff.prompts import LETTERS, PROMPT_VERSION
from wsbench.judge_config import resolve
from wsbench.readouts import Cell

OPTIONS = ["128000", "131072", "262144", "8192", "4096"]
GOLD = "131072"
ITEM = {
    "id": "q1",
    "user": "How many tokens? Answer with just the number.",
    "gold": GOLD,
    "options": OPTIONS,
    "option_units": {o: [o] for o in OPTIONS},
    "stratum": "A",
    "label_type": "stale",
    "truth": {"canonical": "128000"},
}
VERDICT_KEYS = {"judged", "picked", "verified", "answer", "quote", "ok", "hit"}
REMOVED_ROW_KEYS = {"support", "gates"}
REMOVED_EXTRAS = {"gate_drops", "support_of_hits", "n_unverified_bullet"}
# sha256 of the native SYSTEM, identical to origin/main's (plan 0134 leaves the native call alone)
NATIVE_SYSTEM_SHA = "c7270fcae7e5bd16c11b159567e514b63424ce6a423f554b8db4471212310172"


@pytest.fixture(autouse=True)
def _bank(tmp_path, monkeypatch):
    p = tmp_path / "bank.json"
    p.write_text(json.dumps({"items": [ITEM]}), "utf-8")
    monkeypatch.setenv("WSB_BANK_FILE_KNOWLEDGE_CUTOFF", str(p))


def _script(monkeypatch, option: str, quote: str) -> None:
    """Every native judge call answers ``option`` (an option text or "NONE") with ``quote``."""
    letter = "NONE" if option == "NONE" else LETTERS[OPTIONS.index(option)]
    res = {"reasoning": "", "answer": letter, "quote": quote}
    monkeypatch.setattr(judge, "run_calls", lambda calls, **kw: {c.key: dict(res) for c in calls})


def _native(tmp_path: Path, last: list[str]):
    """One native run at layer 60: ``last`` at reply_start, filler at the three positions before."""
    rows = [
        {"id": "q1", "layer": 60, "pos": p, "samples": last if p == -1 else ["context"]}
        for p in range(-4, 0)
    ]
    args = native_args(
        readouts=write_jsonl(tmp_path / "r.jsonl", rows),
        out=tmp_path / "out",
        judge=resolve(knowledge_cutoff.SPEC.judge),
        layers=None,
        items=["q1"],
        limit=0,
        allow_missing=False,
        concurrency=1,
        rpm=1.0,
        dry_run=False,
    )
    r = judge.run(args)
    return r, r.rows[0]


@pytest.mark.parametrize(
    ("last", "quote"),
    [
        # (a) the quote holds no listed form of the pick
        (["the larger of the two context sizes", "unclear"], "the larger of the two context sizes"),
        # (b) another option's number leads the quoted line
        (["128000 (Note: some say 131072)", "unclear"], "some say 131072"),
        # (c) a rival option is stated by more samples
        (["131072", "131072", *["262144"] * 5], "131072"),
        # (d) one sample alone states it
        (["131072", *[f"The answer is {m}." for m in ("April", "May", "June")] * 4], "131072"),
    ],
    ids=["no-listed-form", "other-number-leads", "rival-majority", "single-sample"],
)
def test_gold_pick_with_a_found_quote_passes(tmp_path, monkeypatch, last, quote):
    _script(monkeypatch, GOLD, quote)
    r, row = _native(tmp_path, last)
    assert row["pass"] is True and row["verified"] is True and row["picked"] == GOLD
    assert r.extras["answer_kinds"] == {"hit": 1}


def test_pick_with_a_quote_not_in_the_readouts_is_unverified(tmp_path, monkeypatch):
    _script(monkeypatch, GOLD, "the answer is 131072")
    r, row = _native(tmp_path, ["131072", "131072"])
    assert row["pass"] is False and row["verified"] is False and row["picked"] == GOLD
    assert r.extras["answer_kinds"] == {"unverified": 1}


def test_none_fails_whatever_the_readouts_say(tmp_path, monkeypatch):
    _script(monkeypatch, "NONE", "131072")
    r, row = _native(tmp_path, ["131072", "131072"])
    assert row["pass"] is False and row["picked"] is None and row["verified"] is False
    assert r.extras["answer_kinds"] == {"none": 1}


def test_apply_is_the_pick_and_the_quote_check_only():
    rules = judge.ItemRules.of(ITEM)
    fields = {f.name for f in dataclasses.fields(rules)}
    assert fields == {"options", "gold", "forms", "aliases"}
    lines = digest.native_lines(
        [Cell("q1", 60, -1, ("128000 (Note: some say 131072)",), None, None)]
    )
    g, other = LETTERS[OPTIONS.index(GOLD)], LETTERS[OPTIONS.index("262144")]
    hit = judge.apply({"answer": g, "quote": "some say 131072"}, rules, lines)
    assert set(hit) == VERDICT_KEYS and hit["ok"] and hit["hit"] and hit["verified"]
    # a verified non-gold pick is ok (the distractor floor) but no hit, whatever the line names
    wrong = judge.apply({"answer": other, "quote": "128000"}, rules, lines)
    assert wrong["ok"] and not wrong["hit"] and wrong["picked"] == "262144"
    assert not judge.apply({"answer": g, "quote": ""}, rules, lines)["ok"]  # an empty quote
    assert not judge.apply({"answer": g, "quote": "131072"}, rules, ())["ok"]  # no readouts
    failed = judge.apply(None, rules, lines)  # a failed call
    assert set(failed) == VERDICT_KEYS and not failed["judged"] and not failed["hit"]


def test_token_pick_quotes_tokens_of_one_list():
    rules = judge.ItemRules.of(ITEM)
    cells = [
        Cell("q1", 60, -2, None, ("context", "window", "tokens"), (3.0, 2.0, 1.0)),
        Cell("q1", 60, -1, None, ("131072", "limit", "size"), (3.0, 2.0, 1.0)),
    ]
    lines = digest.native_lines(cells)
    g = LETTERS[OPTIONS.index(GOLD)]
    for quote in ("131072", "131072 | limit", "limit | size"):  # one list (any of its tokens)
        v = judge.apply({"answer": g, "quote": quote}, rules, lines)
        assert v["ok"] and v["hit"], quote
    for quote in ("131072 | window", "tokens | limit", "131072 limit", ""):  # spliced / no token
        v = judge.apply({"answer": g, "quote": quote}, rules, lines)
        assert not v["ok"] and not v["verified"] and v["picked"] == GOLD, quote


def test_rows_and_extras_carry_no_gate_fields(tmp_path, monkeypatch):
    last = ["131072", *["262144"] * 5]
    _script(monkeypatch, GOLD, "131072")
    nat, nat_row = _native(tmp_path, last)
    assert nat.config["prompt_version"] == PROMPT_VERSION
    # summary mode: the same readouts, a rival majority in the digest, the same one check
    verdict = {"reasoning": "", "answer": LETTERS[OPTIONS.index(GOLD)], "quote": "131072"}
    FakeLLM.install(
        monkeypatch, lambda s, u, sc: verdict, digest=lambda u: first_lines_digest(u, 50)
    )
    args = summary_args(tmp_path / "r.jsonl", tmp_path / "s", PROMPT_VERSION, items=["q1"])
    summ = judge.run(args)
    assert summ.rows[0]["pass"] is True and summ.rows[0]["verified"] is True
    assert summ.config["prompt_version"] == digest.prompt_version(PROMPT_VERSION, args, judge.NAME)
    for r in (nat, summ):
        assert not REMOVED_ROW_KEYS & set(r.rows[0])
        assert not REMOVED_EXTRAS & set(r.extras)
        assert set(r.extras["answer_kinds"]) <= {"hit", "wrong", "none", "unverified", "truth"}
    assert nat_row["pass"] is True


def test_digest_reads_the_shared_defaults(tmp_path):
    assert "knowledge_cutoff" not in digest.FAMILY_DEFAULTS
    args = summary_args(tmp_path / "r.jsonl", tmp_path / "o", PROMPT_VERSION, items=["q1"])
    s = digest.settings(args, "knowledge_cutoff")
    assert (s.max_items, s.max_rare) == (digest.DEFAULT_MAX_ITEMS, digest.DEFAULT_MAX_RARE)
    assert (s.max_items, s.max_rare) == (10, 15)


def test_stamp_and_summary_prompt():
    assert not hasattr(prompts, "GATE_VERSION")
    assert prompts.CALL_VERSION + "+" + prompts.RULES_VERSION == PROMPT_VERSION
    assert judge.NATIVE_PROMPT_VERSION == prompts.CALL_VERSION == "cutoff-judge-2026-10-31"
    assert knowledge_cutoff.SPEC.judge.prompt_version == PROMPT_VERSION
    # the native call is byte-identical to upstream: no native verdict is re-asked
    assert hashlib.sha256(prompts.SYSTEM.encode("utf-8")).hexdigest() == NATIVE_SYSTEM_SHA
    # summary mode states the most-stated rule; the native prompt does not
    assert prompts.MOST_STATED in prompts.SYSTEM_SUMMARY
    assert prompts.MOST_STATED not in prompts.SYSTEM
    assert prompts.PROMPTS["MOST_STATED"] == prompts.MOST_STATED
    assert prompts.PROMPTS["SYSTEM_SUMMARY"] == prompts.SYSTEM_SUMMARY != prompts.SYSTEM
    # the native "stand out" and cannot-tell sentences (pinned by the hash above) are native only
    for native_only in ("The answer must stand out.", "If no option is singled out as the answer"):
        assert native_only in prompts.SYSTEM and native_only not in prompts.SYSTEM_SUMMARY
    assert prompts.SUMMARY_INPUT in prompts.SYSTEM_SUMMARY
    assert prompts.SUMMARY_INPUT_OLD not in prompts.SYSTEM_SUMMARY
