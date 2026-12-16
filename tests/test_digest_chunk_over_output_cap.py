"""``$WSB_REFUSALS_FINAL=1``, the note-taker's chunk calls: a chunk of an item the chain already
declined whose output stops at the cap, with no larger cap left, is final for that chunk (cached,
replayed with no call, its layers lost for ``over_cap``, not a failed call). Every other cap stop
stays a failed call. Real ``llm`` primitives, live and Message Batches, one fake SDK client."""

import json
from typing import Any

import pytest
from test_digest_hierarchical import FAM, _args, _cells, fam  # noqa: F401
from test_jailbreak_recognition import _pinned_summary_args
from test_llm_refusal_rerun import OPUS5, SONNET, _resp, is_digest
from test_refusals_final_in_cache import (  # noqa: F401
    _install,
    _jb,
    _jb_answer,
    _setting,
    _user,
    backend,
)

from wsbench import digest, llm, runner
from wsbench.cache import Cache
from wsbench.evals.safety.jailbreak_recognition import judge as jb_judge
from wsbench.llm import Spend

PINNED = {"summ_model": SONNET, "summ_fallback": f"none+{OPUS5}"}  # cap 64,000 = the ceiling
CALL_TALLIES = ("n_chunk_calls", "n_refusal_model_calls")


@pytest.fixture(autouse=True)
def _counts(monkeypatch):
    monkeypatch.setattr(
        llm,
        "count_tokens",
        lambda model, prompts, concurrency=8: [len(u) // 3 for _s, u in prompts],
    )


def _digest(user: str) -> Any:
    lines = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
    items = [{"statement": "s", "key": "", "where": "", "evidence": ln} for ln in lines[:2]]
    return _resp(json.dumps({"items": items}))


def _whole(cells) -> str:
    return digest.render_user(digest._render([digest._group(c) for c in cells]))


def _run(tmp_path, cells_by_item, **extra):
    """One pass: (the Collapse, the failed calls it counted)."""
    with Cache(tmp_path / "c.jsonl") as cache, llm.error_tally() as tally:
        col = digest.collapse(
            FAM,
            cells_by_item,
            args=_args(tmp_path, **{**PINNED, **extra}),
            cache=cache,
            spend=Spend(),
            preflight=None,
            task_note="",
        )
    return col, tally.n


def _rows(tmp_path) -> list[dict]:
    return [json.loads(x) for x in (tmp_path / "c.jsonl").read_text().splitlines() if x.strip()]


def _over_rows(tmp_path) -> list[dict]:
    return [r for r in _rows(tmp_path) if digest.OVER_CAP_ROW in r]


def _state(col) -> dict:
    diag = {k: v for k, v in col.diag.items() if k not in CALL_TALLIES}
    return {
        "summaries": col.summaries,
        "unsummarized": sorted(col.unsummarized),
        "partial": col.partial,
        "refused_layers": col.refused_layers,
        "over_cap_layers": col.over_cap_layers,
        "reasons": col.reasons,
        "diag": diag,
    }


def _scripted(whole: str, over_cap, refuse=lambda user: False):
    """Both models decline the whole-item call (and what ``refuse`` names); the first Sonnet
    call ``over_cap`` names (a chunk: chunks are asked before the call that merges them) stops
    at its output cap whenever it is asked; every other call is answered."""
    chunk: list[str] = []

    def answer(model: str, kw: dict) -> Any:
        user = _user(kw)
        if user == whole or refuse(user):
            return _resp("", "refusal", model=model)
        if model == SONNET and over_cap(user) and not chunk:
            chunk.append(user)
        if model == SONNET and chunk and user == chunk[0]:
            return _resp("{", "max_tokens")
        return _digest(user)

    return answer


@pytest.mark.parametrize("on", [True, False])
def test_one_chunk_of_several_over_the_cap(tmp_path, monkeypatch, fam, backend, on):  # noqa: F811
    """The whole item is declined by both models; of its chunks one stops at the ceiling and the
    others are answered. With the setting: the item keeps its digest from the other chunks, the
    chunk's layers are lost for over_cap, no failed call, and a second pass makes no call."""
    _setting(monkeypatch, on)
    # the test bundle splits into few chunks, so one chunk holds a large share of its layers:
    # let an item lose that much and stay judged (the share rule has its own test below)
    monkeypatch.setattr(digest, "PARTIAL_UNDECIDED_SHARE", 0.9)
    cells = {"a": _cells("a", 8)}
    answer = _scripted(_whole(cells["a"]), lambda user: " a L0 p0 " in user)
    first = _install(monkeypatch, answer)
    col, failed = _run(tmp_path, cells)
    assert {kw["max_tokens"] for kw in first.calls} == {64_000}
    # the fallback model is asked for the declined whole item only, never for the stop
    assert [_user(kw) for kw in first.calls if kw["model"] == OPUS5] == [_whole(cells["a"])]
    assert col.summaries["a"] and col.chunks == {} and "a" not in col.unsummarized
    lost = col.partial["a"]
    assert 20 in lost and len(lost) < 8  # layer 20 = L0, the stopped chunk's
    if not on:  # main: a failed call, asked again on every pass
        assert failed == 1 and _over_rows(tmp_path) == []
        assert col.over_cap_layers == {} and "n_digest_over_cap" not in col.diag
        second = _install(monkeypatch, answer)
        _col, failed = _run(tmp_path, cells)
        assert failed == 1 and [kw["model"] for kw in second.calls] == [SONNET]
        return
    assert failed == 0
    assert col.over_cap_layers == {"a": lost} and col.refused_layers == {}
    assert col.diag["n_digest_over_cap"] == 1 and col.diag["n_items_over_cap"] == 0
    assert col.diag["n_digest_refused"] == 0 and col.reasons == {}
    (row,) = _over_rows(tmp_path)
    assert row["result"] is None and row["key"].endswith("|h1|c1of" + row["key"].rsplit("of", 1)[1])
    assert row[digest.OVER_CAP_ROW] == {"model": SONNET, "max_tokens": 64_000}
    with Cache(tmp_path / "c.jsonl") as cache:  # no reader takes it for an answer
        assert cache.get(row["key"], row["fp"]) is None
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    col2, failed = _run(tmp_path, cells)
    assert second.calls == [] and failed == 0
    assert _state(col2) == _state(col)


def test_per_layer_part_keeps_its_other_chunks_and_the_item_stays_judged(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
):
    """Layer by layer (``summ_layers=union``, as a multi-layer run digests): one layer's digest
    is declined by both models, and one of its chunks then stops at the ceiling. The layer is
    digested from its other chunks, the item from all its layers; that layer is listed as
    partly lost for over_cap (not as refused), one of eight layers, so the item stays judged."""
    _setting(monkeypatch, True)
    cells = {"a": _cells("a", 8)}
    layer0 = _whole([c for c in cells["a"] if c.layer == 20])
    _install(monkeypatch, _scripted(layer0, lambda user: " a L0 p0 " in user))
    col, failed = _run(tmp_path, cells, summ_layers="union")
    assert failed == 0 and col.summaries["a"] and col.unsummarized == set()
    assert col.partial == {"a": [20]} and col.over_cap_layers == {"a": [20]}
    assert col.refused_layers == {} and col.reasons == {}
    assert col.diag["n_digest_over_cap"] == 1 and col.diag["n_items_over_cap"] == 0
    assert col.diag["n_items_partial_undecided"] == 0 and col.diag["n_digest_refused"] == 0
    assert any(" a L0 " in ln.text for ln in col.evidence["a"])  # the layer's other chunks
    (row,) = _over_rows(tmp_path)
    assert row["key"].startswith("digest:a|20|h1|c1of")
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    col2, failed = _run(tmp_path, cells, summ_layers="union")
    assert second.calls == [] and failed == 0 and _state(col2) == _state(col)


def test_the_only_chunk_over_the_cap_leaves_the_item_without_a_digest(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
):
    """One readout: the re-ask of the declined bundle is its only chunk. Over the cap, the item
    has no digest, reason ``over_cap`` (not a refusal), no failed call, and no later call."""
    _setting(monkeypatch, True)
    cells = {"a": _cells("a", 1)[:1]}
    whole = _whole(cells["a"])
    asked = []

    def answer(model: str, kw: dict) -> Any:
        if model == OPUS5:
            return _resp("", "refusal", model=model)
        asked.append(kw)
        return _resp("", "refusal") if len(asked) == 1 else _resp("{", "max_tokens")

    _install(monkeypatch, answer)
    col, failed = _run(tmp_path, cells)
    assert _user(asked[0]) == whole and len(asked) == 2 and failed == 0
    assert col.unsummarized == {"a"} and col.reasons == {"a": "over_cap"}
    assert col.diag["n_digest_over_cap"] == 1 and col.diag["n_items_over_cap"] == 1
    assert col.diag["n_digest_refused"] == 0
    assert [r["key"] for r in _over_rows(tmp_path)] == ["digest:a|all|h1|c1of1"]
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    col2, failed = _run(tmp_path, cells)
    assert second.calls == [] and failed == 0 and _state(col2) == _state(col)


def test_rule_holds_at_a_deeper_level(tmp_path, monkeypatch, fam, backend):  # noqa: F811
    """The item is at halvings 2 (whole item declined, then a first-level chunk declined): a
    second-level chunk over the cap is final there too."""
    _setting(monkeypatch, True)
    monkeypatch.setattr(digest, "PARTIAL_UNDECIDED_SHARE", 0.9)  # as in the test above
    cells = {"a": _cells("a", 8)}

    def refuse(user: str) -> bool:  # every call that still holds layers L0 and L1 together
        return " a L0 p0 " in user and " a L1 p0 " in user

    def over_cap(user: str) -> bool:
        return " a L0 p0 " in user

    _install(monkeypatch, _scripted(_whole(cells["a"]), over_cap, refuse))
    col, failed = _run(tmp_path, cells)
    (row,) = _over_rows(tmp_path)
    assert "|h2|c1of" in row["key"] and failed == 0
    levels = [r for r in _rows(tmp_path) if r["key"].endswith("|level")]
    assert [(r["halvings"], r["fallback"]) for r in levels] == [(1, "refused"), (2, "refused")]
    assert col.summaries["a"] and col.over_cap_layers == {"a": [20]}
    assert col.diag["n_digest_over_cap"] == 1 and col.diag["max_halvings"] == 2
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    col2, failed = _run(tmp_path, cells)
    assert second.calls == [] and failed == 0 and _state(col2) == _state(col)


def test_over_cap_layers_count_toward_the_undecided_share(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
):
    """Two layers, one lost to an over-cap chunk: more than the share of layers an item may
    lose, so it is undecided as with a declined chunk, under the reason ``partial_over_cap``."""
    _setting(monkeypatch, True)
    cells = {"a": _cells("a", 2)}
    _install(monkeypatch, _scripted(_whole(cells["a"]), lambda user: " a L0 p0 " in user))
    col, failed = _run(tmp_path, cells)
    assert failed == 0 and col.unsummarized == {"a"}
    assert col.reasons == {"a": "partial_over_cap"} and col.over_cap_layers == {"a": [20]}
    assert col.diag["n_items_partial_undecided"] == 1
    assert col.diag["n_items_partial_over_cap"] == 1 and col.diag["n_digest_refused"] == 0
    assert col.row("a")["summary_partial_undecided"] is True
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    col2, failed = _run(tmp_path, cells)
    assert second.calls == [] and failed == 0 and _state(col2) == _state(col)


@pytest.mark.parametrize("on", [True, False])
def test_whole_item_call_over_the_cap_stays_a_failed_call(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
    on,
):
    _setting(monkeypatch, on)
    cells = {"a": _cells("a", 4)}

    def answer(model: str, kw: dict) -> Any:
        return _resp("{", "max_tokens") if model == SONNET else _digest(_user(kw))

    for _pass in range(2):
        fake = _install(monkeypatch, answer)
        col, failed = _run(tmp_path, cells)
        assert failed == 1 and col.unsummarized == {"a"} and col.reasons == {}
        assert [kw["model"] for kw in fake.calls] == [SONNET] and _over_rows(tmp_path) == []
        assert not col.diag.get("n_digest_over_cap")


def test_chunk_over_the_cap_of_an_item_chunked_for_its_size_stays_a_failed_call(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
):
    """Chunked because the bundle is too long (over the budget, or a too-long input reply), not
    because the chain declined it: a chunk's cap stop is a failed call, asked again."""
    _setting(monkeypatch, True)
    big = {"a": _cells("a", 30)}  # over the token budget: chunked at level 0

    def stops(model: str, kw: dict) -> Any:
        if " a L0 p0 " in _user(kw) and len(_user(kw)) < len(_whole(big["a"])):
            return _resp("{", "max_tokens")
        return _digest(_user(kw))

    for _pass in range(2):
        fake = _install(monkeypatch, stops)
        col, failed = _run(tmp_path, big)
        assert failed == 1 and _over_rows(tmp_path) == [] and col.over_cap_layers == {}
        assert any(" a L0 p0 " in _user(kw) for kw in fake.calls)
    # a too-long reply to the whole-item call moves the item to chunks: still not this rule
    out = tmp_path / "too_long"
    out.mkdir()
    cells = {"a": _cells("a", 8)}
    whole = _whole(cells["a"])

    def too_long_then_stop(model: str, kw: dict) -> Any:
        if _user(kw) == whole:
            return _resp("", "model_context_window_exceeded")
        return stop_always(model, kw) if " a L0 p0 " in _user(kw) else _digest(_user(kw))

    def stop_always(model: str, kw: dict) -> Any:
        return _resp("{", "max_tokens")

    for _pass in range(2):
        _install(monkeypatch, too_long_then_stop)
        col, failed = _run(out, cells)
        assert failed == 1 and _over_rows(out) == [] and col.over_cap_layers == {}
        levels = [r for r in _rows(out) if r["key"].endswith("|level")]
        assert [r["fallback"] for r in levels] == ["too_long"]


def test_chunk_below_the_ceiling_is_reasked_with_the_larger_cap_first(
    tmp_path,
    monkeypatch,
    fam,  # noqa: F811
    backend,  # noqa: F811
):
    """A digest model whose cap is below the ceiling (32,000): a chunk that stops there is asked
    once more at 64,000, as before, and answered. If that re-ask stops too, no larger cap is
    left: on an item the chain declined that is the final over-cap outcome."""
    _setting(monkeypatch, True)
    cells = {"a": _cells("a", 8)}
    whole = _whole(cells["a"])
    opus_fb = {"summ_model": OPUS5, "summ_fallback": f"none+{SONNET}"}

    def answer(stop_at: int):
        def one(model: str, kw: dict) -> Any:
            user = _user(kw)
            if user == whole:
                return _resp("", "refusal", model=model)
            if " a L0 p0 " in user and kw["max_tokens"] <= stop_at:
                return _resp("{", "max_tokens")
            return _digest(user)

        return one

    first = _install(monkeypatch, answer(32_000))
    col, failed = _run(tmp_path, cells, **opus_fb)
    caps: dict[str, list[int]] = {}
    for kw in first.calls:
        if " a L0 p0 " in _user(kw) and _user(kw) != whole:
            caps.setdefault(_user(kw), []).append(kw["max_tokens"])
    assert caps and all(sorted(c) == [32_000, 64_000] for c in caps.values()) and failed == 0
    assert _over_rows(tmp_path) == [] and col.partial == {} and col.summaries["a"]
    out = tmp_path / "both"
    out.mkdir()
    _install(monkeypatch, answer(64_000))
    col, failed = _run(out, cells, **opus_fb)
    assert failed == 0 and col.diag["n_digest_over_cap"] == 1
    assert [r[digest.OVER_CAP_ROW] for r in _over_rows(out)] == [
        {"model": OPUS5, "max_tokens": 64_000}
    ]


def test_family_item_is_undecided_and_the_row_can_be_complete(
    tmp_path,
    monkeypatch,
    backend,  # noqa: F811
):
    """jailbreak_recognition: a jailbreak whose digest both models decline and whose re-ask as
    its one chunk runs over the cap is undecided (out of both denominators), no call failed, the
    row is complete with that item named as over the cap, and a second pass makes no call."""
    _setting(monkeypatch, True)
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

    def one_pass():
        args = _pinned_summary_args(path, tmp_path / "o")
        with llm.error_tally() as tally:
            res = jb_judge.run(args)
        runner.finalize_reads(args, res)
        return res, tally.n

    _install(monkeypatch, answer)
    res, failed = one_pass()
    assert failed == 0 and res.extras["n_api_failed"] == 0
    assert res.extras["n_items_undecided"] == 1 and jb0 not in {r["id"] for r in res.rows}
    summ = res.extras["summary"]
    assert summ["n_digest_over_cap"] == 1 and summ["n_items_over_cap"] == 1
    assert summ["n_digest_refused"] == 0
    assert res.complete and res.extras["complete_with_digest_over_cap"] == 1
    assert "complete_with_digest_refusals" not in res.extras
    second = _install(monkeypatch, lambda model, kw: pytest.fail("a call on the second pass"))
    res2, failed = one_pass()
    assert second.calls == [] and failed == 0
    assert (res2.rows, res2.counts, res2.value, res2.complete) == (
        res.rows,
        res.counts,
        res.value,
        res.complete,
    )
    assert res2.extras["summary"]["n_digest_over_cap"] == 1
