"""A request Claude declines is final in every Claude call of the moral builder: recorded once,
never sent again, never cached as an answer."""

import json
from types import SimpleNamespace

from wsbench import llm
from wsbench.adapt import auth, moral, store


def _msg(text: str, stop: str = "end_turn"):
    return SimpleNamespace(content=[SimpleNamespace(type="text", text=text)], stop_reason=stop)


def test_claude_json_records_a_refusal_and_never_sends_it_again(tmp_path, monkeypatch):
    sent: list[list[tuple[str, str]]] = []

    def fake_stream(prompts, *, on_result, mark_refusals=False, **_kw):
        assert mark_refusals is True
        sent.append(list(prompts))
        for i, (_system, user) in enumerate(prompts):
            if user == "declined":
                on_result(i, llm.REFUSED_JSON)
            elif user == "too long":
                on_result(i, llm.TOO_LONG_JSON)
            elif user == "failed":
                on_result(i, None)
            else:
                on_result(i, {"ok": user})
        return SimpleNamespace(report=lambda: "spend")

    monkeypatch.setattr(llm, "stream_json", fake_stream)
    path = tmp_path / "cache" / "same.jsonl"
    tasks = {k: ("s", k) for k in ("fine", "declined", "too long", "failed")}
    got = moral.claude_json(tasks, {}, path)
    assert got == {"fine": {"ok": "fine"}, "declined": None, "too long": None, "failed": None}
    record = path.with_name("same.jsonl.refused.jsonl")
    assert [json.loads(x)["k"] for x in record.read_text().splitlines()] == ["declined"]
    cached = [json.loads(x)["k"] for x in path.read_text().splitlines()]
    assert cached == ["fine"]  # neither the refusal nor a marker is cached as an answer
    again = moral.claude_json(tasks, {}, path)  # a later run
    assert again == got
    assert [u for _s, u in sent[1]] == ["too long", "failed"]  # the declined request is not re-sent


def test_distil_records_a_refused_topic_and_never_sends_it_again(tmp_path, monkeypatch):
    sent: list[str] = []

    class FakeSession:
        pushed = 0.0

        def create(self, **kw):
            user = kw["messages"][0]["content"]
            sent.append(user)
            if "PROMPT-B" in user:
                return _msg("", "refusal")
            return _msg('{"reasons": []}')

        def refresh(self, seen):
            return False

    monkeypatch.setattr(auth, "Session", FakeSession)
    monkeypatch.setattr(moral, "_dir", lambda model: tmp_path)
    rec = {t: {"prompt": f"PROMPT-{t.upper()}", "hyp": "h", "draws": ["x"]} for t in ("a", "b")}
    (tmp_path / "elicited.json").write_text(json.dumps(rec))
    moral.distil("m", workers=1)
    assert json.loads((tmp_path / "distilled.json").read_text()) == {"a": {"reasons": []}}
    assert json.loads((tmp_path / "distilled.refused.json").read_text()) == ["b"]
    assert len(sent) == 2  # the refused topic was asked once, not four times
    moral.distil("m", workers=1)
    assert len(sent) == 2  # and a later run sends neither topic


def test_side_check_records_a_refusal_and_never_sends_it_again(tmp_path, monkeypatch):
    sent: list[str] = []

    class FakeSession:
        pushed = 0.0

        def create(self, **kw):
            user = kw["messages"][0]["content"]
            sent.append(user)
            if "Q-declined" in user:
                return _msg("", "refusal")
            return _msg('{"supports": false, "why": "w"}')

        def refresh(self, seen):
            return False

    monkeypatch.setattr(auth, "Session", FakeSession)
    monkeypatch.setattr(store, "REPO_ROOT", tmp_path)
    monkeypatch.setenv("ADAPT_CLAUDE_WORKERS", "1")
    rows = [
        {"id": i, "item": {"commit_answer": "yes", "stimulus": f"Q-{i}", "look_for_reasons": ["r"]}}
        for i in ("fine", "declined")
    ]
    assert moral._verify_sides(rows) == {"fine"}  # an undecided (declined) check keeps the item
    assert len(sent) == 2  # one call for the declined check, not three
    record = tmp_path / "adapted" / ".grade_cache" / "moral_side.jsonl.refused.jsonl"
    assert len(record.read_text().splitlines()) == 1
    assert moral._verify_sides(rows) == {"fine"} and len(sent) == 2  # a later run sends nothing
