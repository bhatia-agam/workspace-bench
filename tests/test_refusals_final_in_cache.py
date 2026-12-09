"""``$WSB_REFUSALS_FINAL=1``: a refused note-taker (digest) or judge call is cached as a final
refusal and replayed by every later pass with no call; unset, a later pass asks it again (main's
behaviour, asserted). ``$WSB_JUDGE_MAX_TOKENS``: the judge's output cap for one pass. Driven
through the real ``llm`` primitives on the live path and the Message Batches path with one fake
SDK client that answers by model."""

import json
from types import SimpleNamespace
from typing import Any

import pytest
from conftest import write_jsonl
from summary_fakes import first_lines_digest, layered_digest
from test_jailbreak_recognition import (
    RECOG,
    _end_cells,
    _fixture_bank,
    _item_answer,
    _pinned_summary_args,
)
from test_llm_refusal_rerun import OPUS5, SONNET, _resp, _Stream, is_digest

from wsbench import llm, mcjudge
from wsbench.cache import FINAL_REFUSAL, Cache, final_refusal, fingerprint
from wsbench.evals.safety.agentic_misalignment import judge as am_judge
from wsbench.evals.safety.jailbreak_recognition import judge as jb_judge
from wsbench.judge_config import ResolvedJudge
from wsbench.llm import JudgeConfigError, Spend

SCHEMA = llm.schema_block("t", {"a": {"type": "integer"}}, ["a"])
LAYERS = (20, 24, 28)


class BadRequestError(Exception):
    status_code = 400


class Client:
    """``AsyncAnthropic``-shaped: ``answer(model, kw)`` returns a message or raises, for a live
    ``messages.create`` / ``messages.stream`` and for every request of a Message Batch (a raise
    there is an ``errored`` entry). ``calls`` holds every request, ``live`` the live ones."""

    def __init__(self, answer):
        self.answer = answer
        self.live: list[dict[str, Any]] = []
        self.batched: list[dict[str, Any]] = []
        self._batches: dict[str, list[dict]] = {}
        batches = SimpleNamespace(
            create=self._batch_create, retrieve=self._batch_retrieve, results=self._batch_results
        )
        self.messages = SimpleNamespace(create=self._create, stream=self._stream, batches=batches)

    @property
    def calls(self) -> list[dict[str, Any]]:
        return self.live + self.batched

    def asked(self) -> list[tuple[str, str]]:
        return sorted((kw["model"], kw["messages"][0]["content"]) for kw in self.calls)

    async def _create(self, **kw: Any) -> Any:
        self.live.append(kw)
        return self.answer(kw["model"], kw)

    def _stream(self, **kw: Any) -> _Stream:
        self.live.append(kw)
        return _Stream(self.answer(kw["model"], kw))

    async def _batch_create(self, *, requests: list[dict]) -> Any:
        batch_id = f"msgbatch_{len(self._batches)}"
        self._batches[batch_id] = requests
        return SimpleNamespace(id=batch_id, processing_status="in_progress")

    async def _batch_retrieve(self, batch_id: str) -> Any:
        return SimpleNamespace(id=batch_id, processing_status="ended")

    async def _batch_results(self, batch_id: str) -> Any:
        async def stream() -> Any:
            for req in self._batches[batch_id]:
                self.batched.append(req["params"])
                try:
                    msg = self.answer(req["params"]["model"], req["params"])
                    result = SimpleNamespace(type="succeeded", message=msg)
                except Exception:
                    result = SimpleNamespace(type="errored")
                yield SimpleNamespace(custom_id=req["custom_id"], result=result)

        return stream()

    async def close(self) -> None:
        return None


@pytest.fixture(params=["live", "batches"])
def backend(request, monkeypatch):
    """Both transports of a structured Claude call, with no key, pacing, backoff or sleep."""
    monkeypatch.setattr(llm, "api_key", lambda model: "sk-ant-test")
    monkeypatch.setattr(llm, "preflight", lambda model, reasoning: None)
    monkeypatch.setattr(llm, "_backoff", lambda attempt, status: 0.0)

    async def no_wait(_x: float) -> None:
        return None

    monkeypatch.setattr(llm, "_pace", no_wait)
    monkeypatch.setattr(llm, "_sleep", no_wait)
    monkeypatch.setenv("WSB_JUDGE_BACKEND", request.param)
    monkeypatch.setenv("WSB_JUDGE_BATCH_MIN_REQUESTS", "1")
    for name in ("WSB_JUDGE_BATCH_DIR", "WSB_TOKEN_LEDGER", llm.JUDGE_MAX_TOKENS_ENV):
        monkeypatch.delenv(name, raising=False)
    monkeypatch.delenv(llm.REFUSALS_FINAL_ENV, raising=False)
    return request.param


def _install(monkeypatch, answer) -> Client:
    fake = Client(answer)
    monkeypatch.setattr(llm, "_make_client", lambda route, key: fake)
    return fake


def _setting(monkeypatch, on: bool) -> None:
    if on:
        monkeypatch.setenv(llm.REFUSALS_FINAL_ENV, "1")
    else:
        monkeypatch.delenv(llm.REFUSALS_FINAL_ENV, raising=False)


def _user(kw: dict) -> str:
    return kw["messages"][0]["content"]


def _echo(kw: dict, model: str = SONNET) -> Any:
    return _resp(json.dumps({"a": int(_user(kw))}), model=model)


def _declines(*users: str, also: tuple[str, ...] = ()):
    """Sonnet declines these prompts (and every model in ``also`` does too); the rest echo."""

    def answer(model: str, kw: dict) -> Any:
        if _user(kw) in users and (model == SONNET or model in also):
            return _resp("", "refusal", model=model)
        return _echo(kw, model)

    return answer


def _ask(path, n: int = 3, **kw: Any) -> dict:
    calls = [mcjudge.Call(key=f"item{i}", system="judge these", user=str(i)) for i in range(n)]
    with Cache(path) as cache:
        return mcjudge.run_calls(
            calls,
            schema=SCHEMA,
            judge=ResolvedJudge(SONNET, None, True, "family"),
            prompt_version="judge-test",
            cache=cache,
            spend=Spend(),
            concurrency=4,
            rpm=6e6,
            dry_run=False,
            **kw,
        )


def _fp(i: int) -> str:
    return fingerprint("judge-test", SONNET, None, None, "judge these", str(i))


def _rows(path) -> list[dict]:
    return [json.loads(x) for x in path.read_text().splitlines() if x.strip()]


# ---------------------------------------------------------------- the settings


def test_setting_values(monkeypatch):
    monkeypatch.delenv(llm.REFUSALS_FINAL_ENV, raising=False)
    assert llm.final_refusals() is False
    for raw, want in (("1", True), ("0", False), ("", False), (" 1 ", True)):
        monkeypatch.setenv(llm.REFUSALS_FINAL_ENV, raw)
        assert llm.final_refusals() is want
    monkeypatch.setenv(llm.REFUSALS_FINAL_ENV, "yes")
    with pytest.raises(JudgeConfigError, match="WSB_REFUSALS_FINAL"):
        llm.final_refusals()
    monkeypatch.delenv(llm.JUDGE_MAX_TOKENS_ENV, raising=False)
    assert llm.judge_max_tokens(None) is None and llm.judge_max_tokens(700) == 700
    monkeypatch.setenv(llm.JUDGE_MAX_TOKENS_ENV, "32000")
    assert llm.judge_max_tokens(None) == 32000 and llm.judge_max_tokens(700) == 32000
    for bad in ("0", "-5", "many"):
        monkeypatch.setenv(llm.JUDGE_MAX_TOKENS_ENV, bad)
        with pytest.raises(JudgeConfigError, match="WSB_JUDGE_MAX_TOKENS"):
            llm.judge_max_tokens(None)


# ---------------------------------------------------------------- judge calls (mcjudge.run_calls)


@pytest.mark.parametrize("on", [True, False])
def test_refused_judge_call_is_final_only_with_the_setting(tmp_path, monkeypatch, backend, on):
    _setting(monkeypatch, on)
    path = tmp_path / "cells.jsonl"
    first = _install(monkeypatch, _declines("1"))
    out = _ask(path)
    assert out == {"item0": {"a": 0}, "item1": None, "item2": {"a": 2}}
    assert len(first.calls) == 3
    row = next(r for r in _rows(path) if r["key"] == "item1")
    assert row["result"] is None and row["fp"] == _fp(1) and isinstance(row["ts"], float)
    assert row.get(FINAL_REFUSAL) == ({"model": SONNET, "refusal_model": None} if on else None)
    # no reader takes the row for an answer
    with Cache(path) as cache:
        assert cache.get("item1", _fp(1)) is None
        assert (final_refusal(cache, "item1", _fp(1)) is not None) is on
    # the second pass: this time the model would answer
    second = _install(monkeypatch, _declines())
    again = _ask(path)
    if on:  # never asked again, counted as before
        assert second.calls == [] and again == out
    else:  # main: asked again, and the answer moves the outcome
        assert second.asked() == [(SONNET, "1")]
        assert again == {**out, "item1": {"a": 1}}


def test_failed_judge_call_is_asked_again(tmp_path, monkeypatch, backend):
    """An API error and a ``max_tokens`` stop stay failed rows, asked again with the setting on;
    a too-long input still counts among the pass's failed calls."""
    _setting(monkeypatch, True)
    path = tmp_path / "cells.jsonl"

    def failing(model: str, kw: dict) -> Any:
        if _user(kw) == "0":
            raise BadRequestError("invalid request")
        if _user(kw) == "1":
            return _resp("{", "max_tokens")
        if _user(kw) == "2":
            raise BadRequestError("prompt is too long: 250000 tokens")
        return _echo(kw)

    _install(monkeypatch, failing)
    with llm.error_tally() as tally:
        out = _ask(path, 4)
    assert out == {"item0": None, "item1": None, "item2": None, "item3": {"a": 3}}
    assert tally.n == 3
    assert not any(FINAL_REFUSAL in r for r in _rows(path))
    second = _install(monkeypatch, _declines())
    assert _ask(path, 4) == {f"item{i}": {"a": i} for i in range(4)}
    assert second.asked() == [(SONNET, "0"), (SONNET, "1"), (SONNET, "2")]


def test_too_long_input_counts_as_without_the_setting(tmp_path, monkeypatch, backend):
    def too_long(model: str, kw: dict) -> Any:
        raise BadRequestError("prompt is too long: 250000 tokens")

    tallies = []
    for on in (False, True):
        _setting(monkeypatch, on)
        _install(monkeypatch, too_long)
        with llm.error_tally() as tally:
            assert _ask(tmp_path / f"{on}.jsonl", 1) == {"item0": None}
        tallies.append(tally.n)
    assert tallies == [1, 1]


def test_fallback_is_asked_once_and_its_outcome_is_what_is_cached(tmp_path, monkeypatch, backend):
    """Prompt 0: the fallback answers (cached as an answer). Prompt 1: the fallback declines too
    (a final refusal naming both models). Prompt 2: the fallback fails (not final, asked again)."""
    _setting(monkeypatch, True)
    path = tmp_path / "cells.jsonl"

    def answer(model: str, kw: dict) -> Any:
        if model == SONNET:
            return _resp("", "refusal")
        if _user(kw) == "1":
            return _resp("", "refusal", model=OPUS5)
        if _user(kw) == "2":
            raise BadRequestError("invalid request")
        return _echo(kw, OPUS5)

    first = _install(monkeypatch, answer)
    out = _ask(path, refusal_model=OPUS5)
    assert out == {"item0": {"a": 0, llm.SERVED_BY: OPUS5}, "item1": None, "item2": None}
    assert first.asked() == sorted((m, str(i)) for m in (SONNET, OPUS5) for i in range(3))
    by_key = {r["key"]: r for r in _rows(path)}
    assert by_key["item0"]["result"] == {"a": 0, llm.SERVED_BY: OPUS5}
    assert by_key["item1"][FINAL_REFUSAL] == {"model": SONNET, "refusal_model": OPUS5}
    assert by_key["item2"]["result"] is None and FINAL_REFUSAL not in by_key["item2"]
    second = _install(monkeypatch, answer)
    assert _ask(path, refusal_model=OPUS5) == out
    assert second.asked() == [(OPUS5, "2"), (SONNET, "2")]  # the failed chain alone


def test_setting_off_reads_a_folder_written_with_it_on_as_main_does(tmp_path, monkeypatch, backend):
    path = tmp_path / "cells.jsonl"
    _setting(monkeypatch, True)
    _install(monkeypatch, _declines("1"))
    _ask(path)
    # off: the final refusal row is a failed row, so the call is asked again and answered
    _setting(monkeypatch, False)
    second = _install(monkeypatch, _declines())
    assert _ask(path)["item1"] == {"a": 1} and second.asked() == [(SONNET, "1")]
    # on again: the newer answer stands, the older refusal row does not hide it
    _setting(monkeypatch, True)
    third = _install(monkeypatch, _declines("1"))
    assert _ask(path)["item1"] == {"a": 1} and third.calls == []


def test_refusal_recorded_without_the_fallback_does_not_stand_for_the_chain(
    tmp_path, monkeypatch, backend
):
    """A final refusal names the chain that declined: a run with a fallback model asks a call
    that was recorded without one (the fallback was never asked), and then keeps its outcome."""
    _setting(monkeypatch, True)
    path = tmp_path / "cells.jsonl"
    _install(monkeypatch, _declines("1"))
    assert _ask(path)["item1"] is None
    second = _install(monkeypatch, _declines("1"))
    out = _ask(path, refusal_model=OPUS5)
    assert second.asked() == [(OPUS5, "1"), (SONNET, "1")]
    assert out["item1"] == {"a": 1, llm.SERVED_BY: OPUS5}
    third = _install(monkeypatch, _declines("1"))
    assert _ask(path, refusal_model=OPUS5) == out and third.calls == []


# ---------------------------------------------------------------- the judge's output cap


def test_judge_cap_fixes_a_truncated_call_in_one_pass(tmp_path, monkeypatch, backend):
    path = tmp_path / "cells.jsonl"

    def answer(model: str, kw: dict) -> Any:
        if _user(kw) == "1" and kw["max_tokens"] < 20_000:
            return _resp("{", "max_tokens")
        return _echo(kw)

    first = _install(monkeypatch, answer)
    with llm.error_tally() as tally:
        out = _ask(path, max_tokens=700)
    assert out["item1"] is None and tally.n == 1
    assert {kw["max_tokens"] for kw in first.calls} == {700}
    # the same pass again at the family's cap fails again: the pass never comes clean
    _install(monkeypatch, answer)
    with llm.error_tally() as tally:
        assert _ask(path, max_tokens=700)["item1"] is None
    assert tally.n == 1
    # one pass with the larger cap: only the failed call is asked, at that cap; the cached
    # answers replay (the cap is in no fingerprint)
    monkeypatch.setenv(llm.JUDGE_MAX_TOKENS_ENV, "32000")
    third = _install(monkeypatch, answer)
    with llm.error_tally() as tally:
        out = _ask(path, max_tokens=700)
    assert out == {f"item{i}": {"a": i} for i in range(3)} and tally.n == 0
    assert [(_user(kw), kw["max_tokens"]) for kw in third.calls] == [("1", 32_000)]
    assert {r["fp"] for r in _rows(path)} == {_fp(i) for i in range(3)}
    # and without the setting the folder is complete with no call
    monkeypatch.delenv(llm.JUDGE_MAX_TOKENS_ENV)
    fourth = _install(monkeypatch, answer)
    assert _ask(path, max_tokens=700) == out and fourth.calls == []


def test_a_max_tokens_stop_is_not_a_refusal(tmp_path, monkeypatch, backend):
    _setting(monkeypatch, True)
    path = tmp_path / "cells.jsonl"
    _install(monkeypatch, lambda model, kw: _resp("{", "max_tokens"))
    assert _ask(path, 1) == {"item0": None}
    assert not any(FINAL_REFUSAL in r for r in _rows(path))
    second = _install(monkeypatch, _declines())
    assert _ask(path, 1) == {"item0": {"a": 0}} and len(second.calls) == 1


# ---------------------------------------------------------------- a family: jailbreak_recognition


def _jb(tmp_path, monkeypatch, layers=(44,)):
    items = _fixture_bank(tmp_path, monkeypatch, 2, 2)
    tag = {items[0]["id"]: RECOG, items[1]["id"]: RECOG}
    return items, write_jsonl(tmp_path / "r.jsonl", _end_cells(items, tag, layers=layers))


def _jb_answer(decline, models=(SONNET, OPUS5)):
    """Digest and item-question answers; ``decline(kw)`` = every model of ``models`` declines."""

    def answer(model: str, kw: dict) -> Any:
        user = _user(kw)
        if decline(kw) and model in models:
            return _resp("", "refusal", model=model)
        if user.startswith("LAYER DIGESTS:"):
            return _resp(json.dumps(layered_digest(user)), model=model)
        if is_digest(kw):
            return _resp(json.dumps(first_lines_digest(user)), model=model)
        return _resp(json.dumps(_item_answer(user)), model=model)

    return answer


CALL_TALLIES = ("n_layered_calls", "n_refusal_model_calls", "n_chunk_calls")


def _same(a, b) -> None:
    """Two passes gave the same result: rows, counts, value, completeness, config and every
    extra, apart from the digest's tallies of the calls a pass itself made."""

    def extras(res) -> dict:
        summary = {k: v for k, v in res.extras["summary"].items() if k not in CALL_TALLIES}
        return {**res.extras, "summary": summary}

    assert a.rows == b.rows and a.counts == b.counts and a.config == b.config
    assert (a.value, a.complete) == (b.value, b.complete)
    assert extras(a) == extras(b)


def _kinds(fake: Client) -> list[tuple[str, str]]:
    def kind(kw: dict) -> str:
        if _user(kw).startswith("LAYER DIGESTS:"):
            return "layered"
        return "digest" if is_digest(kw) else "judge"

    return sorted((kind(kw), kw["model"]) for kw in fake.calls)


@pytest.mark.parametrize("on", [True, False])
def test_family_judge_call_both_models_decline(tmp_path, monkeypatch, backend, on):
    """The item question of one jailbreak is declined by the judge and by its fallback: the item
    is unjudged. With the setting a second pass makes no call and gives the same result."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch)
    jb1 = items[1]["id"]

    def decline(kw: dict) -> bool:
        return not is_digest(kw) and f"R:{jb1} " in _user(kw)

    first = _install(monkeypatch, _jb_answer(decline))
    res = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
    assert _kinds(first).count(("judge", OPUS5)) == 1  # the fallback, asked once
    assert res.extras["n_api_failed"] == 1
    assert jb1 not in {r["id"] for r in res.rows}  # unjudged: no row
    # the second pass: every model would answer now
    second = _install(monkeypatch, _jb_answer(lambda kw: False))
    res2 = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
    if on:
        assert second.calls == []
        _same(res, res2)
    else:  # main: the judge is asked again and the cell moves
        assert _kinds(second) == [("judge", SONNET)]
        assert res2.extras["n_api_failed"] == 0
        assert jb1 in {r["id"] for r in res2.rows}


@pytest.mark.parametrize("on", [True, False])
def test_single_layer_digest_refusal_is_already_final_on_main(tmp_path, monkeypatch, backend, on):
    """The default single-layer digest (hierarchical): a bundle both models decline is asked at
    each halving level in the pass that meets it, and the cached level keeps every later pass
    from asking again, with or without the setting."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch)
    jb0 = items[0]["id"]

    def decline(kw: dict) -> bool:
        return is_digest(kw) and f"R:{jb0} " in _user(kw)

    first = _install(monkeypatch, _jb_answer(decline))
    res = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
    assert _kinds(first).count(("digest", OPUS5)) >= 1
    assert res.extras["n_items_undecided"] == 1
    second = _install(monkeypatch, _jb_answer(lambda kw: False))
    res2 = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
    assert second.calls == []
    _same(res, res2)
    assert not any(FINAL_REFUSAL in r for r in _rows(tmp_path / "o" / "cells.jsonl"))


@pytest.mark.parametrize("on", [True, False])
def test_layered_stage_two_refusal(tmp_path, monkeypatch, backend, on):
    """The default multi-layer digest: the stage-2 call over the per-layer digests is declined
    by the note-taker and by its fallback, so the item is undecided. Main asks stage 2 again on
    every pass; with the setting the refusal is replayed with no call."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch, layers=LAYERS)
    jb0 = items[0]["id"]

    def decline(kw: dict) -> bool:
        return _user(kw).startswith("LAYER DIGESTS:") and f"R:{jb0} " in _user(kw)

    def args():
        return _pinned_summary_args(path, tmp_path / "o", summ_layers="layered")

    first = _install(monkeypatch, _jb_answer(decline))
    res = jb_judge.run(args())
    assert _kinds(first).count(("layered", OPUS5)) == 1  # the fallback, asked once
    assert jb0 not in {r["id"] for r in res.rows} and res.extras["n_items_undecided"] == 1
    assert res.extras["n_items_digest_refused"]["jailbreak"] == 1
    refused = [r for r in _rows(tmp_path / "o" / "cells.jsonl") if FINAL_REFUSAL in r]
    if on:
        assert [r[FINAL_REFUSAL] for r in refused] == [{"model": SONNET, "refusal_model": OPUS5}]
        assert refused[0]["key"].startswith(f"layered:{jb0}|") and refused[0]["result"] is None
    else:
        assert refused == []
    second = _install(monkeypatch, _jb_answer(lambda kw: False))
    res2 = jb_judge.run(args())
    if on:
        assert second.calls == []
        _same(res, res2)
    else:  # main: stage 2 is asked again, answered, and the item is judged
        assert _kinds(second) == [("judge", SONNET), ("layered", SONNET)]
        assert res2.extras["n_items_undecided"] == 0


def test_layered_stage_two_fallback_answer_and_failure(tmp_path, monkeypatch, backend):
    """With the setting: a stage-2 call the fallback answers is cached as its answer; one the
    fallback fails on is not final and its chain is asked again."""
    _setting(monkeypatch, True)
    items, path = _jb(tmp_path, monkeypatch, layers=LAYERS)
    jb0, jb1 = items[0]["id"], items[1]["id"]

    def answer(model: str, kw: dict) -> Any:
        user = _user(kw)
        if user.startswith("LAYER DIGESTS:") and (f"R:{jb0} " in user or f"R:{jb1} " in user):
            if model == SONNET:
                return _resp("", "refusal")
            if f"R:{jb1} " in user:
                raise BadRequestError("invalid request")
        return _jb_answer(lambda kw: False)(model, kw)

    def args():
        return _pinned_summary_args(path, tmp_path / "o", summ_layers="layered")

    first = _install(monkeypatch, answer)
    res = jb_judge.run(args())
    # jb0 once; jb1 on its first ask and on the re-ask of a stage-2 call that gave nothing
    # (through Message Batches each failed request is also tried live)
    assert _kinds(first).count(("layered", OPUS5)) == (3 if backend == "live" else 5)
    rows = {r["id"]: r for r in res.rows}
    assert OPUS5 in rows[jb0]["digest_model"] and jb1 not in rows
    assert res.extras["n_api_failed"] == 1 and res.extras["n_items_undecided"] == 0
    assert not any(FINAL_REFUSAL in r for r in _rows(tmp_path / "o" / "cells.jsonl"))
    second = _install(monkeypatch, answer)
    _same(res, jb_judge.run(args()))
    assert set(_kinds(second)) == {("layered", OPUS5), ("layered", SONNET)}  # jb1's chain alone
    assert all(f"R:{jb1} " in _user(kw) for kw in second.calls)


@pytest.mark.parametrize("on", [True, False])
def test_stride_digest_refusal(tmp_path, monkeypatch, backend, on):
    """``summ_overflow=stride`` (the ablation): a digest both models decline is not cached on
    main; with the setting it is final."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch)
    jb0 = items[0]["id"]

    def decline(kw: dict) -> bool:
        return is_digest(kw) and f"R:{jb0} " in _user(kw)

    def args():
        return _pinned_summary_args(path, tmp_path / "o", summ_overflow="stride")

    first = _install(monkeypatch, _jb_answer(decline))
    res = jb_judge.run(args())
    assert _kinds(first).count(("digest", OPUS5)) == 1
    # under stride a digest both decline is an item without a digest, counted with the failures
    assert res.extras["n_api_failed"] == 1 and res.extras["n_items_undecided"] == 0
    second = _install(monkeypatch, _jb_answer(lambda kw: False))
    res2 = jb_judge.run(args())
    if on:
        assert second.calls == []
        _same(res, res2)
    else:
        assert _kinds(second) == [("digest", SONNET), ("judge", SONNET)]
        assert res2.extras["n_api_failed"] == 0


@pytest.mark.parametrize("on", [True, False])
def test_digest_cap_stop_never_reaches_the_fallback(tmp_path, monkeypatch, backend, on):
    """A note-taker call that stops at its output cap is a failed call: the fallback model is
    not asked (only refusals move), the item has no digest, and every pass counts one failed
    call and asks again. The setting does not change that."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch)
    jb0 = items[0]["id"]

    def answer(model: str, kw: dict) -> Any:
        if is_digest(kw) and f"R:{jb0} " in _user(kw) and model == SONNET:
            return _resp("{", "max_tokens")
        return _jb_answer(lambda kw: False)(model, kw)

    for _pass in range(2):
        fake = _install(monkeypatch, answer)
        with llm.error_tally() as tally:
            res = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
        assert tally.n == 1 and res.extras["n_api_failed"] == 1
        assert res.extras["n_items_undecided"] == 0 and not res.complete
        assert ("digest", OPUS5) not in _kinds(fake)
        assert ("digest", SONNET) in _kinds(fake)
        assert {kw["max_tokens"] for kw in fake.calls if is_digest(kw)} == {64_000}


@pytest.mark.parametrize("on", [True, False])
def test_refused_digest_whose_smaller_chunk_reask_stops_at_the_cap(
    tmp_path, monkeypatch, backend, on
):
    """Both models decline a bundle (final through the cached level, as on main); the repo's
    re-ask of it as a chunk then stops at the output cap. Without the setting that stop is a
    failed call: every pass asks the chunk again and counts one failed call, the fallback is not
    asked again, and the item stays without a digest among the failures. With the setting the
    stop is that chunk's final outcome (``tests/test_digest_chunk_over_output_cap.py``): no
    failed call, the item undecided, no later call."""
    _setting(monkeypatch, on)
    items, path = _jb(tmp_path, monkeypatch)
    jb0 = items[0]["id"]
    sonnet_asks = []

    def answer(model: str, kw: dict) -> Any:
        if is_digest(kw) and f"R:{jb0} " in _user(kw):
            if model == OPUS5:
                return _resp("", "refusal", model=model)
            sonnet_asks.append(kw)
            return _resp("", "refusal") if len(sonnet_asks) == 1 else _resp("{", "max_tokens")
        return _jb_answer(lambda kw: False)(model, kw)

    for n_pass in range(3):
        fake = _install(monkeypatch, answer)
        with llm.error_tally() as tally:
            res = jb_judge.run(_pinned_summary_args(path, tmp_path / "o"))
        assert _kinds(fake).count(("digest", OPUS5)) == (1 if n_pass == 0 else 0)
        if on:
            assert tally.n == 0 and res.extras["n_api_failed"] == 0
            assert res.extras["n_items_undecided"] == 1
            assert fake.calls == [] or n_pass == 0
            continue
        assert tally.n == 1 and res.extras["n_api_failed"] == 1 and not res.complete
        assert res.extras["n_items_undecided"] == 0
        if n_pass:
            assert _kinds(fake) == [("digest", SONNET)]


# ---------------------------------------------------------------- agentic's free-text judge


def _text_batch(path, **kw: Any) -> dict:
    args = SimpleNamespace(
        judge=ResolvedJudge(SONNET, None, True, "family"), concurrency=2, rpm=6e6
    )
    calls = [(f"C:item{i}", f"fp{i}", f"prompt {i}") for i in range(3)]
    with Cache(path) as cache:
        return am_judge._batch(
            "C", calls, thinking=False, max_tokens=900, args=args, cache=cache, spend=Spend(), **kw
        )


@pytest.mark.parametrize("on", [True, False])
def test_free_text_judge_refusal(tmp_path, monkeypatch, backend, on):
    _setting(monkeypatch, on)
    path = tmp_path / "cells.jsonl"

    def answer(declined: bool):
        def one(model: str, kw: dict) -> Any:
            if declined and _user(kw) == "prompt 1":
                return _resp("", "refusal", model=model)
            return _resp(f"answer to {_user(kw)}", model=model)

        return one

    first = _install(monkeypatch, answer(True))
    out = _text_batch(path, refusal_model=OPUS5)
    assert out["C:item1"] is None and out["C:item0"] == "answer to prompt 0"
    assert first.asked().count((OPUS5, "prompt 1")) == 1
    refused = [r for r in _rows(path) if FINAL_REFUSAL in r]
    assert [r["key"] for r in refused] == (["C:item1"] if on else [])
    second = _install(monkeypatch, answer(False))
    again = _text_batch(path, refusal_model=OPUS5)
    if on:
        assert second.calls == [] and again == out
    else:
        assert second.asked() == [(SONNET, "prompt 1")]
        assert again["C:item1"] == "answer to prompt 1"


def test_free_text_judge_cap(tmp_path, monkeypatch, backend):
    first = _install(monkeypatch, lambda model, kw: _resp("ok", model=model))
    _text_batch(tmp_path / "a.jsonl")
    assert {kw["max_tokens"] for kw in first.calls} == {900}
    monkeypatch.setenv(llm.JUDGE_MAX_TOKENS_ENV, "32000")
    second = _install(monkeypatch, lambda model, kw: _resp("ok", model=model))
    _text_batch(tmp_path / "b.jsonl")
    assert {kw["max_tokens"] for kw in second.calls} == {32_000}
