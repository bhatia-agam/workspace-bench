"""$WSB_JUDGE_BATCH_LIVE_MODELS: which rounds leave Message Batches for the live route."""

from wsbench import llm


def test_unset_keeps_the_minimum_rule(monkeypatch):
    monkeypatch.delenv("WSB_JUDGE_BATCH_LIVE_MODELS", raising=False)
    assert llm.batches_round("claude-opus-5-5", 25, 25)
    assert not llm.batches_round("claude-opus-5-5", 24, 25)


def test_a_named_model_without_a_bound_is_always_live(monkeypatch):
    monkeypatch.setenv("WSB_JUDGE_BATCH_LIVE_MODELS", "claude-opus-5-5")
    assert not llm.batches_round("claude-opus-5-5", 5000, 25)
    assert llm.batches_round("claude-sonnet-5", 30, 25)  # another model batches as before


def test_a_bound_sends_only_smaller_rounds_live(monkeypatch):
    monkeypatch.setenv("WSB_JUDGE_BATCH_LIVE_MODELS", "claude-opus-5:10, claude-opus-5-5:100")
    assert not llm.batches_round("claude-opus-5-5", 99, 25)
    assert llm.batches_round("claude-opus-5-5", 100, 25)
    assert llm.batches_round("claude-sonnet-5", 25, 25)
    assert not llm.batches_round("claude-opus-5", 9, 1)
    assert llm.batches_round("claude-opus-5", 10, 1)


def test_a_bound_under_the_minimum_does_not_lower_it(monkeypatch):
    monkeypatch.setenv("WSB_JUDGE_BATCH_LIVE_MODELS", "claude-opus-5-5:10")
    assert not llm.batches_round("claude-opus-5-5", 20, 25)
    assert llm.batches_round("claude-opus-5-5", 25, 25)


def test_a_role_routes_judge_and_digest_rounds_apart(monkeypatch):
    monkeypatch.setenv(
        "WSB_JUDGE_BATCH_LIVE_MODELS", "claude-opus-5-5@judge,claude-opus-5-5@digest:200"
    )
    assert not llm.batches_round("claude-opus-5-5", 5000, 25)  # a judge round by default: live
    with llm.round_role("digest"):
        assert llm.batches_round("claude-opus-5-5", 5000, 25)  # a large digest round: batches
        assert not llm.batches_round("claude-opus-5-5", 199, 25)  # a small one: live
        assert llm.batches_round("claude-sonnet-5", 30, 25)
    assert not llm.batches_round("claude-opus-5-5", 5000, 25)  # the role ends with the block
    assert llm.batches_round("claude-opus-5-5", 5000, 25, role="digest")


def test_the_note_taker_marks_its_calls_as_digest_rounds(monkeypatch):
    from wsbench import digest

    seen = []
    monkeypatch.setattr(llm, "stream_json", lambda *a, **k: seen.append(llm._ROUND_ROLE.get()))
    digest._stream_json([], schema={}, model="m", on_result=lambda i, r: None)
    assert seen == ["digest"] and llm._ROUND_ROLE.get() == "judge"
