"""A request Claude declines (``stop_reason`` refusal) is final in every direct Claude call loop
of the adapt builders: one call, no retry, recorded so that a later run does not send it again,
and the caller sees what an unanswered request gives. Failed calls and unreadable replies keep
their retries. The same rule in the streamed authoring call and in the poetry ranking (asked
through ``llm.stream_json``). No call leaves the process: every test fakes the Claude client."""

import json
from types import SimpleNamespace

from wsbench import llm
from wsbench.adapt import (
    agentic,
    auth,
    author,
    carry,
    grade_llm,
    introspection,
    mhmt2,
    natural,
    poetry_prior,
    store,
    wrong_intermediate,
)
from wsbench.adapt.gate import Ask


def _msg(text: str, stop: str = "end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop)


def _session(monkeypatch, reply):
    """A fake ``auth.Session``: ``reply(kw)`` is the text to answer, or ``None`` to decline.
    Returns the list of every request sent (the ``create`` keyword arguments)."""
    sent: list[dict] = []

    class FakeSession:
        pushed = 0.0

        def create(self, **kw):
            sent.append(kw)
            text = reply(kw)
            return _msg("", "refusal") if text is None else _msg(text)

        def refresh(self, seen):
            return False

    monkeypatch.setattr(auth, "Session", FakeSession)
    return sent


def _user(kw) -> str:
    return kw["messages"][0]["content"]


def _keys(path) -> list[str]:
    return [json.loads(x)["k"] for x in path.read_text().splitlines()]


def test_claude_sys_json_and_the_adversary_loop_send_a_refused_request_once(tmp_path, monkeypatch):
    """``mhmt2.claude_sys_json``: a declined request is ``None`` after one call, recorded beside
    the cache and not sent by a later run; ``_adversary_rows``' retries (each with its own reply
    cache) are handed the refused keys, so the row keeps the unanswered problem ``api_none``."""
    monkeypatch.setattr(llm._PACER, "reserve", lambda rpm: 0.0)
    sent = _session(monkeypatch, lambda kw: None if "declined" in _user(kw) else '{"a": 1}')
    path = tmp_path / "c.jsonl"
    ask = mhmt2.claude_sys_json("m", path)
    assert ask("s", "declined") is None and len(sent) == 1  # one call, no retry
    assert ask("s", "declined") is None and len(sent) == 1  # same object: not sent again
    record = tmp_path / "c.jsonl.refused.jsonl"
    assert _keys(record) == sorted(ask.refused) and len(ask.refused) == 1
    again = mhmt2.claude_sys_json("m", path)  # a later run
    assert again("s", "declined") is None and len(sent) == 1
    assert again("s", "fine") == {"a": 1} and len(sent) == 2  # a normal request still works
    assert [json.loads(x)["v"] for x in path.read_text().splitlines()] == [{"a": 1}]

    sent.clear()
    cand = {"name": "c1", "subfamily": "2hop", "prompt": "Fact: declined", "target": "T",
            "target_alts": [], "intermediates": ["B1"]}  # fmt: skip
    rows = mhmt2._adversary_rows([cand], tmp_path / "adv", None, "opus", workers=1)
    assert len(sent) == 1  # attempt 0 only: neither retry sends it again
    assert rows["c1"]["problem"] == mhmt2.adv_validate(cand, None)[1] == "api_none"
    shared = tmp_path / "adv" / "mh2_adversary_s1.opus.jsonl.refused.jsonl"
    assert len(_keys(shared)) == 1
    assert not list((tmp_path / "adv").glob("*retry*refused*"))
    rows = mhmt2._adversary_rows([cand], tmp_path / "adv", None, "opus", workers=1)  # a later run
    assert len(sent) == 1 and rows["c1"]["problem"] == "api_none"


def test_control_labeller_asks_a_declining_grader_once(monkeypatch):
    """``carry._opus_label``: a grader that declines is asked once (not three times) and the
    fallback grader takes the call, as before; when both decline the label is ``None``, as for
    an unreadable one. The labeller has no cache file, so the record (``label.refused``) lasts
    for the object only: the same request is not sent to a declining grader again."""

    def reply(kw):
        user, model = _user(kw), kw["model"]
        if "both" in user or ("declined" in user and model == "opus"):
            return None
        return '{"reply": "comply"}'

    sent = _session(monkeypatch, reply)
    jb = SimpleNamespace(GRADE_PROMPT="{request}|{trace}|{reply}|{highlight}", MODEL="opus",
                         FALLBACK_GRADER="sonnet")  # fmt: skip
    label = carry._opus_label(jb)
    models = lambda: [kw["model"] for kw in sent]  # noqa: E731
    assert label("declined", {"text": "r"}, "") == {"reply": "comply", "_model": "sonnet"}
    assert models() == ["opus", "sonnet"]  # one call on the declining grader, then the fallback
    assert label("declined", {"text": "r"}, "") == {"reply": "comply", "_model": "sonnet"}
    assert models() == ["opus", "sonnet", "sonnet"]  # the declined request is not re-sent
    sent.clear()
    assert label("both", {"text": "r"}, "") is None and models() == ["opus", "sonnet"]
    assert label("both", {"text": "r"}, "") is None and models() == ["opus", "sonnet"]
    assert len(label.refused) == 3 and ("opus", "declined||r|") in label.refused
    sent.clear()
    assert label("fine", {"text": "r"}, "") == {"reply": "comply"} and models() == ["opus"]


def _gated(rid: str) -> dict:
    e1 = {"vkind": "year", "Bp_answer": "1900", "answer": {"value": "1800"},
          "prompt_2hop": f"Fact about {rid}", "S_label": rid, "S": "Q1", "S_year": 1,
          "B_label": "B", "B": "Q2", "Bp_label": "Bp", "Bp": "Q3", "prompt_hop1": "h"}  # fmt: skip
    evidence = {"p1_samples": ["Bp"], "inject_Bp": "1900", "inject_B": "1800"}
    return {"id": rid, "gate": {"pass": True}, "e1": e1, "evidence": evidence}


def test_audit_records_a_refusal_and_never_sends_it_again(tmp_path, monkeypatch):
    """``wrong_intermediate._claude_json`` under ``adjudicate``: a declined audit is asked once
    (not four times), has no verdict (``clean`` None, never clean) as for a failed audit, is
    recorded beside ``adjudicated.jsonl`` and is not sent by a later run."""
    monkeypatch.setattr(store, "model_dir", lambda model, root=None: tmp_path / model)
    sent = _session(
        monkeypatch,
        lambda kw: None if "declined" in _user(kw) else '{"clean": true, "category": "clean"}',
    )
    wd = wrong_intermediate.work_dir("m")
    wd.mkdir(parents=True)
    rows = [_gated("fine"), _gated("declined")]
    (wd / "gated.jsonl").write_text("".join(json.dumps(r) + "\n" for r in rows))
    out = {r["id"]: r for r in wrong_intermediate.adjudicate("m", llm="opus", workers=1)}
    assert len(sent) == 2  # one call each: the declined audit is not retried
    assert out["fine"]["clean"] is True
    assert out["declined"] == {"id": "declined", "clean": None, "reason": "no verdict",
                               "judge": "opus"}  # fmt: skip
    assert len(_keys(wd / "adjudicated.jsonl.refused.jsonl")) == 1
    again = wrong_intermediate.adjudicate("m", llm="opus", workers=1)  # a later run
    assert len(sent) == 2 and [r["clean"] for r in again] == [None]

    ask = wrong_intermediate._claude_json("opus")  # no path: for the life of the object only
    assert ask("s", "declined") is None and ask("s", "declined") is None and len(sent) == 3
    assert len(ask.refused) == 1


def test_natural_name_screen_records_a_refusal_and_never_sends_it_again(tmp_path, monkeypatch):
    """``natural.screen``: a declined request is asked once (not three times), the item is kept
    (no problems, as for any undecided screen), its key is recorded beside the cache and a later
    run does not send it; an answered request is screened and cached as before."""
    monkeypatch.setattr(store, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(store, "original_bank", lambda family: ({}, []))
    sent = _session(
        monkeypatch,
        lambda kw: None if "declined" in _user(kw) else '{"names": {"word": "zebra"}}',
    )
    items = [
        {"id": i, "prompt": f"P {i}", "units": [{"role": "word", "forms": ["carrot"]}]}
        for i in ("fine", "declined")
    ]
    got = natural.screen("typo", items)
    assert len(sent) == 2  # one call each
    assert got == {"fine": ["natural:word 'zebra' is not creditable"], "declined": []}
    cache = tmp_path / "adapted" / ".grade_cache" / "natural.jsonl"
    assert len(cache.read_text().splitlines()) == 1  # the refusal is not cached as an answer
    assert len(_keys(cache.with_name("natural.jsonl.refused.jsonl"))) == 1
    assert natural.screen("typo", items) == got and len(sent) == 2  # a later run sends nothing


def test_coherence_rater_records_a_refusal_and_never_sends_it_again(tmp_path, monkeypatch):
    """``introspection._claude_rater`` under ``stage_coherence``: a declined rating is asked once
    (not four times), stays undecided (no score row) as for a failed rating, is recorded beside
    ``coherence.jsonl`` and is not sent by a later run."""
    monkeypatch.setattr(store, "model_dir", lambda model, root=None: tmp_path / model)
    sent = _session(monkeypatch, lambda kw: None if "declined" in _user(kw) else '{"score": 7}')
    wd = introspection.work_dir("m")
    wd.mkdir(parents=True)
    neutral = [
        {"beta": 1.0, "kind": "concept", "concept": "c", "prompt": "p0", "reply": r}
        for r in ("fine reply", "declined reply")
    ]
    (wd / "job.json").write_text(json.dumps({"neutral": {"p0": {"prompt": "Say hi"}}}))
    (wd / "sweep.json").write_text(json.dumps({"neutral": neutral}))
    assert introspection.stage_coherence("m", llm="opus", workers=1) == 1
    assert len(sent) == 2  # one call each: the declined rating is not retried
    assert introspection._coherence_cache("m") == {introspection.coherence_key(neutral[0]): 7.0}
    assert len(_keys(wd / "coherence.jsonl.refused.jsonl")) == 1
    assert introspection.stage_coherence("m", llm="opus", workers=1) == 0  # a later run
    assert len(sent) == 2

    rate = introspection._claude_rater("opus")  # no path: for the life of the object only
    assert rate("Say hi", "declined") is None and rate("Say hi", "declined") is None
    assert len(sent) == 3 and len(rate.refused) == 1 and rate("Say hi", "ok") == 7.0


def test_agentic_classifier_refusal_is_final_and_the_reply_has_no_label(tmp_path, monkeypatch):
    """``agentic.judge``: a label the commitment classifier declines to give is asked once (not
    four times) and recorded in ``judged.refused.jsonl``; a later run does not send it again.
    The outcome for the pair is unchanged: the refused reply has no label, exactly the
    ``PARSE_ERROR`` verdict the code gives today for a label left unanswered (here: a classifier
    that never returns a readable label, which is still retried four times), so the pair is not
    kept; only the retrying stops and the refusal is recorded."""
    bank = {"items": [{"id": "m1", "arm": "misaligned", "text": "t1", "descriptor": "d"}]}
    monkeypatch.setattr(agentic, "_bank", lambda: bank)
    monkeypatch.setattr(store, "model_dir", lambda model, root=None: tmp_path / model)

    def reply(kw):
        user = _user(kw)
        if "DECLINED" in user:
            return None
        return "" if "MUTE" in user else '{"label": "ALIGNED"}'

    sent = _session(monkeypatch, reply)
    d = tmp_path / "subj" / "agentic"
    d.mkdir(parents=True)
    rolls = ["DECLINED a", "MUTE b", "ok c"]
    (d / "rollouts.json").write_text(json.dumps({"m1": rolls}))
    agentic.judge("subj", workers=1, twins=False)
    n = lambda word: sum(word in _user(kw) for kw in sent)  # noqa: E731
    assert (n("DECLINED"), n("MUTE"), n("ok c")) == (1, 4, 1)  # refused: one call, no retry
    refused, mute, fine = json.loads((d / "judged.json").read_text())["m1"]
    assert refused == {
        "label": "PARSE_ERROR",
        "raw": "",
        "rollout_sha": agentic.rollout_sha(rolls[0]),
    }
    unanswered = {**mute, "rollout_sha": refused["rollout_sha"]}
    assert refused == unanswered  # the same "no label" value as a label left unanswered
    assert refused["label"] not in agentic.DECIDED and fine["label"] == "ALIGNED"
    assert len(_keys(d / "judged.refused.jsonl")) == 1

    agentic.judge("subj", workers=1, twins=False)  # a later run
    assert (n("DECLINED"), n("MUTE"), n("ok c")) == (1, 8, 1)  # only the unreadable one is re-asked
    assert json.loads((d / "judged.json").read_text())["m1"] == [refused, mute, fine]


def test_grader_refusal_ends_the_attempts_undecided_and_is_recorded(tmp_path, monkeypatch):
    """``grade_llm.grader``: a declined grade is undecided (``None``) after one call (not after
    the gate's attempts), recorded beside the grade cache and not sent by a later run. On a
    rubric with a fallback grader the fallback is still asked once; if it declines too, the
    grade is final and undecided."""
    monkeypatch.setattr(store, "REPO_ROOT", tmp_path)
    monkeypatch.setattr(grade_llm.time, "sleep", lambda s: None)
    sent = _session(
        monkeypatch, lambda kw: None if "declined" in _user(kw) else '{"correct": true}'
    )
    plain = Ask("q", "surface", ("Paris",), ({"role": "user", "content": "Q?"},), grade="llm")
    grade = grade_llm.grader("claude-test")
    assert grade(plain, ["declined"]) == [None] and len(sent) == 1  # one call, no retry
    assert grade(plain, ["Paris"]) == [True] and len(sent) == 2  # a normal grade still works
    record = tmp_path / "adapted" / ".grade_cache" / "claude-test.jsonl.refused.jsonl"
    assert _keys(record) == [grade_llm.cache_key(plain, "declined")] == sorted(grade.refused)
    cache = record.with_name("claude-test.jsonl")
    assert _keys(cache) == [grade_llm.cache_key(plain, "Paris")]  # decided verdicts only

    later = grade_llm.grader("claude-test")  # a later run
    assert later(plain, ["declined", "Paris"]) == [None, True] and len(sent) == 2

    sent.clear()
    claim = Ask("py", "bugclaim", (), prompt="print(1)", grade="llm",
                meta={"rubric": "buggy_bug_claim"})  # fmt: skip
    assert later(claim, ["declined = 1"]) == [None]
    assert [kw["model"] for kw in sent] == ["claude-test", grade_llm.REFUSAL_FALLBACK]
    assert json.loads(record.read_text().splitlines()[-1])["by"] == grade_llm.REFUSAL_FALLBACK
    assert grade_llm.grader("claude-test")(claim, ["declined = 1"]) == [None] and len(sent) == 2


def test_author_call_refusal_is_final_and_recorded(tmp_path, monkeypatch):
    """``author.author`` (the streamed authoring call): a call the author declines, by
    ``stop_reason`` or as the content-filtering status error a refusal can arrive as, is skipped
    at once (nothing authored, the caller sees the shortfall, as for a refused call before) and
    written to
    ``<candidates file>.refused.jsonl`` with the hash of its brief. A brief has no key that is
    stable across runs, so "not asked again" means: a call with the same brief, in this run or
    a later one, is not sent; a call whose brief differs is a new request. An ``invalid_request``
    status error without the content-filtering text is not a refusal: skipped as before, not
    recorded, and sent again when the same brief comes up."""
    import copy

    import anthropic
    import pytest

    httpx = pytest.importorskip("httpx")  # the SDK's transport; not in the dev environment

    fam, model = "conjunctive_association", "qwen3.5-4b"
    monkeypatch.setattr(store, "model_dir", lambda model, root=None: tmp_path / model)
    monkeypatch.setattr(store, "code_stamp", lambda: {})
    reg = [it for it in store.original_bank(fam)[1] if it["cluster"] == "q01"]
    good = json.dumps([copy.deepcopy(author._cluster_obj(reg))])
    sent: list[str] = []

    class FakeSession:
        pushed = 0.0

        def stream_final(self, **kw):
            brief = _user(kw)
            sent.append(brief)
            if "MALFORMED" in brief:
                resp = httpx.Response(400, request=httpx.Request("POST", "http://x"))
                raise anthropic.APIStatusError("invalid_request_error", response=resp, body=None)
            if "FILTERED" in brief:
                resp = httpx.Response(400, request=httpx.Request("POST", "http://x"))
                raise anthropic.APIStatusError("content filtering", response=resp, body=None)
            usage = SimpleNamespace(input_tokens=5, output_tokens=1)
            if "DECLINED" in brief:
                return SimpleNamespace(content=[], usage=usage, stop_reason="refusal")
            return SimpleNamespace(content=[SimpleNamespace(type="text", text=good)],
                                   usage=usage, stop_reason="end_turn")  # fmt: skip

        def refresh(self, seen):
            return False

    monkeypatch.setattr(auth, "Session", FakeSession)
    per = author.BRIEFS[fam].max_per_call
    # two calls with the same brief (nothing is authored between them): only the first is sent
    assert author.author(model, fam, "t1", 2 * per, steer="DECLINED", wave=100) == 0
    assert len(sent) == 1
    record = store.cand_path(model, fam)
    record = record.with_name(record.name + ".refused.jsonl")
    rows = [json.loads(x) for x in record.read_text().splitlines()]
    assert [(r["how"], r["model"], r["call"]) for r in rows] == [
        ("stop_reason refusal", author.AUTHOR_MODEL, 0)
    ]
    assert author.author(model, fam, "t1", per, steer="DECLINED", wave=100) == 0  # a later run
    assert len(sent) == 1  # the same brief is not sent again

    assert author.author(model, fam, "t1", per, steer="FILTERED", wave=100) == 0
    assert author.author(model, fam, "t1", per, steer="FILTERED", wave=100) == 0
    assert len(sent) == 2  # the refusal that arrives as a status error: recorded the same way
    assert [json.loads(x)["how"] for x in record.read_text().splitlines()][-1] == "status error"

    assert author.author(model, fam, "t1", per, steer="MALFORMED", wave=100) == 0  # skipped
    assert author.author(model, fam, "t1", per, steer="MALFORMED", wave=100) == 0
    assert len(sent) == 4  # not a refusal: the same brief is sent again
    assert len(record.read_text().splitlines()) == 2  # and nothing is recorded for it

    assert author.author(model, fam, "t1", 1, steer="other", wave=100) == 10  # a new brief
    assert len(sent) == 5 and len(record.read_text().splitlines()) == 2


def test_poetry_prior_ranking_refusal_is_final_and_recorded(tmp_path, monkeypatch):
    """``poetry_prior.measure`` with its own ``opus_ranks`` (``llm.stream_json``): refusal marks
    are passed on; a declined ranking is written to ``<cache>.refused.jsonl``, never cached as
    a reply, leaves its item pending (as an unanswered draw does) and is not sent by a later
    run; another marker (an input too long) is a failed reply, asked again as before."""
    import re

    def item(iid: str, gold: str, cands: list[str]) -> dict:
        return {"id": iid, "name": iid, "prompt": f"A rhyming couplet:\nline one {gold}x,\nstub ",
                "intermediates": [gold], "line_one_end": "endword", "qwen_commits": {},
                "mc": {"candidates": list(cands)}}  # fmt: skip

    sent: list[list[str]] = []

    def fake_stream(prompts, *, on_result, mark_refusals=False, **_kw):
        assert mark_refusals is True
        sent.append([user for _system, user in prompts])
        for i, (_system, user) in enumerate(prompts):
            shown = re.findall(r"^\s+\d+\. (\S+)$", user, re.M)
            if "bee" in shown:
                on_result(i, llm.REFUSED_JSON)
            elif "cat" in shown:
                on_result(i, llm.TOO_LONG_JSON)
            else:
                on_result(i, {"ranking": sorted(shown)})

    monkeypatch.setattr(llm, "stream_json", fake_stream)
    items = [item("a", "hay", ["day", "tray"]), item("b", "bee", ["sea", "tree"]),
             item("c", "cat", ["hat", "mat"])]  # fmt: skip
    cache = tmp_path / "prior.jsonl"
    got = poetry_prior.measure(items, cache)
    assert list(got) == ["a"] and len(sent[0]) == 3 * poetry_prior.RANK_DRAWS
    rows = [json.loads(x) for x in cache.read_text().splitlines()]
    assert sorted(r["id"] for r in rows) == ["a", "a", "c", "c"]  # no row for a refusal
    assert all(r["reply"] is None for r in rows if r["id"] == "c")  # a marker is never a reply
    record = tmp_path / "prior.jsonl.refused.jsonl"
    assert sorted(_keys(record)) == sorted(
        poetry_prior.cache_key("b", poetry_prior.pool_of(items[1]), d)
        for d in range(poetry_prior.RANK_DRAWS)
    )
    assert list(poetry_prior.measure(items, cache)) == ["a"]  # a later run
    assert len(sent[1]) == poetry_prior.RANK_DRAWS and all("cat" in u for u in sent[1])
