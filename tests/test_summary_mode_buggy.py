"""Summary mode on buggy_code: a program's readouts at one layer -> that layer's digest -> Stage
A on the digest (asked once per layer) -> the quote check against the digest's evidence lines ->
the yes/no Stage B; layer states mirror native; the pair rule on top."""

import json
from pathlib import Path

import pytest
from summary_fakes import FakeLLM, digest_lines, summary_args

from wsbench import digest, registry
from wsbench.banks import load_bank
from wsbench.evals.computational.buggy_code import judge
from wsbench.evals.computational.buggy_code import prompts as bp

REPO = Path(__file__).resolve().parents[1]
EX = REPO / "examples/readouts/buggy_code.jsonl"
BUGGY, CLEAN = "py-inclusive-day-count", "py-clean-nights"  # the toy file's pair
SAID = "# Output: 4 (wrong: one night too many, it should be 3)"
SUFFIX = f"+{digest.DIGEST_PROMPT_VERSION}-task-extractive+{digest.SUMMARY_JUDGE_VERSION}"


@pytest.fixture(autouse=True)
def _registered(monkeypatch, real_families):
    monkeypatch.delenv("WSB_BANK_FILE_BUGGY_CODE", raising=False)


def _native(path: Path, out: Path, **kw):
    return summary_args(path, out, bp.PROMPT_VERSION, extra={"aggregate": "native"}, **kw)


def _summary(path: Path, out: Path, **kw):
    return summary_args(path, out, bp.PROMPT_VERSION, **kw)


def _every_line(user: str) -> dict:
    """A fake digest that keeps every distinct sample, quoted whole."""
    lines = dict.fromkeys(ln[2:] for ln in user.splitlines() if ln.startswith("- "))
    return {
        "items": [{"statement": f"S{i}", "where": "", "evidence": ln} for i, ln in enumerate(lines)]
    }


def _judge(system: str, user: str, schema: dict) -> dict:
    if schema["name"] == "inferred_bug":
        assert system == bp.INFER_SYSTEM
        if "(wrong:" in user:
            return {"claim": "bug", "inferred": "one night too many", "quote": SAID}
        return {"claim": "correct", "inferred": "prints 3", "quote": "# Output: 3"}
    assert schema["name"] == "real_bug" and system == bp.BUG_SYSTEM
    return {"real_bug": True, "why": "the extra night is the bug"}


def test_one_digest_and_one_call_per_stage(tmp_path, monkeypatch):
    FakeLLM.install(monkeypatch, _judge, digest=_every_line)
    native = judge.run(_native(EX, tmp_path / "n", items=[BUGGY], allow_missing=True))
    fake = FakeLLM.install(monkeypatch, _judge, digest=_every_line)
    r = judge.run(_summary(EX, tmp_path / "s", items=[BUGGY], allow_missing=True))
    # the pair (items= pulls the twin in): one digest and one Stage A call each, one Stage B
    assert fake.n("digest") == 2 and fake.n("inferred_bug") == 2 and fake.n("real_bug") == 1
    assert r.config["aggregate"] == "summary"
    assert r.config["prompt_version"] == bp.PROMPT_VERSION + SUFFIX
    assert r.config["layers_judged"] == native.config["layers_judged"] == [60]
    assert r.metric == native.metric == "pass_rate" and r.value == native.value == 1.0
    assert r.n_items == 1 and set(r.counts) == set(native.counts)
    rows = {x["id"]: x for x in r.rows}
    assert all(x["layer"] == digest.SUMMARY_LAYER for x in r.rows)
    b = rows[BUGGY]
    assert b["layers"]["60"]["state"] == "judged" and b["summary"].startswith("[layer 60]\n")
    assert b["claim"] == "bug" and b["real_bug"] is True and b["layer_shown"] == 60
    assert b["quote_found"] and b["quote_where"] == "at" and b["real_bug_hit"] is True
    assert rows[CLEAN]["claim"] == "correct" and "real_bug" not in rows[CLEAN]
    assert r.extras["quote_where"] == {"before": 0, "at": 1, "after": 0, "unknown": 0}
    # Stage A reads the digest under the note, never the native k-samples header
    infer = [u for n, _s, u in fake.calls if n == "inferred_bug"]
    assert all(u.startswith(digest.SUMMARY_NOTE + "\n\nreadout digest:\n") for u in infer)
    assert all("readout samples (k=" not in u and digest_lines(u) for u in infer)
    # Stage B is the same message as native for the same description
    by_id = {it["id"]: it for it in load_bank(registry.bank_path("buggy_code"))[1]}
    (asked,) = [u for n, _s, u in fake.calls if n == "real_bug"]
    assert asked == bp.render_bug(by_id[BUGGY], "one night too many")
    keys = [
        json.loads(x)["key"]
        for x in (tmp_path / "s" / "cells.jsonl").read_text().splitlines()
        if x.strip()
    ]
    assert keys.count(f"{b['id']}|L060|infer") == 1 and keys.count(f"{b['id']}|L060|bug") == 1
    assert r.extras["layer_states"] == {"units": {"judged": 2}, "programs": {"full": 2}}


def test_quote_must_be_in_the_digest_evidence(tmp_path, monkeypatch):
    def invents(system: str, user: str, schema: dict) -> dict:
        r = _judge(system, user, schema)
        return {**r, "quote": "the loop is off by one"} if r.get("claim") == "bug" else r

    fake = FakeLLM.install(monkeypatch, invents, digest=_every_line)
    r = judge.run(_summary(EX, tmp_path / "s", items=[BUGGY], allow_missing=True))
    b = {x["id"]: x for x in r.rows}[BUGGY]
    layer = b["layers"]["60"]
    assert b["claim"] == "none" and layer["claimed"] == "bug" and layer["quote_found"] is False
    assert fake.n("real_bug") == 0 and r.value == 0.0 and r.extras["n_quote_not_found"] == 1


def test_empty_digest_is_silent(tmp_path, monkeypatch):
    fake = FakeLLM.install(monkeypatch, _judge, digest=lambda u: {"items": []})
    r = judge.run(_summary(EX, tmp_path / "s", items=[BUGGY], allow_missing=True))
    assert fake.n("inferred_bug") == 0 and fake.n("real_bug") == 0
    for x in r.rows:
        assert x["judged"] and x["empty"] and x["claim"] == "none"
        assert x["layers"]["60"]["state"] == "empty"
    assert r.counts["n_empty_cells"] == 2 and r.counts["n_unjudged_cells"] == 0
    assert r.value == 0.0  # a silent buggy member fails its pair


def test_unsummarized_item_is_unjudged(tmp_path, monkeypatch):
    fake = FakeLLM.install(monkeypatch, _judge, digest=lambda u: None)
    r = judge.run(_summary(EX, tmp_path / "s", items=[BUGGY], allow_missing=True))
    assert fake.n("inferred_bug") == 0
    for x in r.rows:
        assert not x["judged"] and x["claim"] is None and "missing" not in x
        assert x["layers"]["60"]["state"] == "error"
    assert r.extras["layer_states"]["programs"] == {"lost_to_error": 2}
    assert r.counts["n_unjudged_cells"] == 2 and r.value is None and r.complete is False
    assert r.extras["n_pairs_undecided"] == 1


def test_failed_stage_b_and_a_missing_item(tmp_path, monkeypatch):
    def flaky(system: str, user: str, schema: dict) -> dict | None:
        return None if schema["name"] == "real_bug" else _judge(system, user, schema)

    FakeLLM.install(monkeypatch, flaky, digest=_every_line)
    items = load_bank(registry.bank_path("buggy_code"))[1]
    other = next(b for b, _c in judge.pairs_of(items) if b != BUGGY)
    r = judge.run(_summary(EX, tmp_path / "s", items=[BUGGY, other], allow_missing=True))
    rows = {x["id"]: x for x in r.rows}
    assert rows[BUGGY]["claim"] == "bug" and not rows[BUGGY]["judged"]  # Stage B failed
    assert rows[BUGGY]["pair_hit"] is True and rows[BUGGY]["real_bug_hit"] is None
    assert rows[other]["missing"] and "layers" not in rows[other]
    assert r.counts["n_missing_cells"] == 2 and r.counts["n_unjudged_cells"] == 1
    with pytest.raises(SystemExit):
        judge.run(_summary(EX, tmp_path / "s2", items=[BUGGY, other]))


def test_pinned_follows_digest(tmp_path, monkeypatch):
    FakeLLM.install(monkeypatch, _judge, digest=_every_line)
    a = _summary(EX, tmp_path / "s", items=[BUGGY], allow_missing=True)
    assert judge.run(a).pinned_instrument == digest.pinned(a, family="buggy_code")
    b = _summary(
        EX, tmp_path / "s2", items=[BUGGY], allow_missing=True, extra={"summ_effort": "low"}
    )
    r2 = judge.run(b)
    assert r2.pinned_instrument is False and r2.config["summarizer"]["reasoning"] == {
        "anthropic_effort": "low"
    }
