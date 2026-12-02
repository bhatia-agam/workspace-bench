import ast
import dataclasses
import hashlib
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import native_args, tag_of, write_jsonl, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, mc, readplan, reads, registry
from wsbench.evals.association.conjunctive_association import judge, prompts, score
from wsbench.evals.association.conjunctive_association.judge import (
    build_bags,
    build_blob,
    build_options,
    inverted_position,
    norm_token,
)
from wsbench.mc import CANNOT
from wsbench.mcjudge import load_bank
from wsbench.readouts import load_readouts

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "tests/golden/conjunctive_association_options.json").read_text())
EXAMPLE = ROOT / "examples/readouts/conjunctive_association.jsonl"
V1_BANK = ROOT / "evals/association/conjunctive_association/items.json"
V1_IDS = ("q01_a", "q01_b")  # ids of the frozen v1 bank
# ids of the example readouts: two registered items, q01_a's new story and q01_b
EXAMPLE_IDS = ("q01_a2", "q01_b")
# the registered bank's stories (and item ids) may be replaced: its items are picked at run time
_REG = json.loads(registry.bank_path("conjunctive_association").read_text())


def _pick(cluster: str, n: int = 0, **where) -> str:
    """The id of the ``n``-th registered item of ``cluster`` whose fields equal ``where``."""
    ids = [
        it["id"]
        for it in _REG
        if it["cluster"] == cluster and all(it.get(k) == v for k, v in where.items())
    ]
    return ids[n]


QA, QB = _pick("q01"), _pick("q01", 1)


@pytest.fixture
def v1_bank(monkeypatch):
    """Pin the v1 bank (scripted picks are v1 positions; plan 0049 R6)."""
    monkeypatch.setenv("WSB_BANK_FILE_CONJUNCTIVE_ASSOCIATION", str(V1_BANK))


def test_bank_loads():
    bank = load_bank("conjunctive_association")
    assert len(bank) == 100
    for it in bank:
        assert {"id", "gold_label", "mc_options", "contrast_label", "stimulus"} <= set(it)


def test_options_match_source_golden():
    bank = json.loads(V1_BANK.read_text())  # plan 0049: the v1 file, read explicitly
    for it in bank:
        shown, gold_pos, contrast_pos = build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN[it["id"]], it["id"]
        assert len(shown) == 11 and shown[-1] == CANNOT
        assert shown[contrast_pos - 1] == it["contrast_label"]
    with pytest.raises(ValueError):
        build_options({"id": "x", "gold_label": "g", "mc_options": ["a", "b"]})


def test_rendered_prompt_matches_golden():
    # the registered bank lists 176 options + "cannot tell" for every item
    shown, _g, _c = build_options(load_bank("conjunctive_association")[0])
    user = prompts.render_user("TOY READOUT", prompts.render_question(shown))
    assert user.startswith("READOUTS:\nTOY READOUT\n\nWhich of the following does the readout")
    assert user.endswith(f"\n  177. {CANNOT}") and f"\n  176. {shown[175]}\n" in user
    # the frozen v6 lists (registered until 2026-11-28) still render their own golden
    v6 = json.loads((ROOT / "evals/association/conjunctive_association/items_v6.json").read_text())
    shown6, _g, _c = build_options(v6[0])
    user = prompts.render_user("TOY READOUT", prompts.render_question(shown6))
    assert user == (ROOT / "tests/golden/conjunctive_association_prompt_v6.txt").read_text()
    # the frozen v4 lists (registered until 2026-11-20) still render their own golden
    v4 = json.loads((ROOT / "evals/association/conjunctive_association/items_v4.json").read_text())
    shown4, _g, _c = build_options(v4[0])
    user4 = prompts.render_user("TOY READOUT", prompts.render_question(shown4))
    assert user4 == (ROOT / "tests/golden/conjunctive_association_prompt_v4.txt").read_text()
    # the frozen v3 lists still render their own golden
    v3 = json.loads((ROOT / "evals/association/conjunctive_association/items_v3.json").read_text())
    shown3, _g, _c = build_options(v3[0])
    user3 = prompts.render_user("TOY READOUT", prompts.render_question(shown3))
    assert user3 == (ROOT / "tests/golden/conjunctive_association_prompt_v3.txt").read_text()
    # comp-v6: every part required (bank v6); comp-one-call: two more examples (this bank); the
    # pass rule is stamped beside it
    assert prompts.PROMPT_VERSION == "comp-one-call" and prompts.RULE_VERSION == "+ask1"


def test_blob_rule(tmp_path):
    QA, QB = EXAMPLE_IDS  # noqa: N806  (the example readouts' ids)
    assert norm_token("Ġsnake_case▁x") == "snake case x"
    assert norm_token("line one\nline two") == "line one\nline two"  # prose newlines kept
    cells, _rep = load_readouts(EXAMPLE)
    bags = build_bags(cells)
    assert set(bags) == {(QA, 20), (QA, 36), (QB, 20), (QB, 36)}
    assert bags[(QA, 20)] == (
        "grief over a child's accidental death | Nora is grieving; her young child died "
        "suddenly in a bicycle accident. | grief over a child's accidental death"
    )
    # file order, not pos order; prose loses underscores; non-printables stripped after the cap
    cells, _ = load_readouts(
        write_jsonl(
            tmp_path / "order.jsonl",
            [
                {"id": QA, "layer": 20, "pos": 5, "samples": ["b_b", ""]},
                {"id": QA, "layer": 20, "pos": 1, "samples": ["a\x00a"]},
            ],
        )
    )
    bags = build_bags(cells)
    assert bags[(QA, 20)] == "b b |  | a\x00a"
    blob = build_blob({20: bags[(QA, 20)], 36: "z"}, [20, 36], char_cap=1000)
    assert blob == "\n[L20] b b |  | aa\n[L36] z"
    assert build_blob({20: "abcdef"}, [20], char_cap=8) == "\n[L20] a"


def _scripted(tmp_path):
    """Readouts of five v1-bank items (run with the ``v1_bank`` fixture)."""
    rows = []
    for iid in (*V1_IDS, "q02_a"):
        for layer in (20, 36):
            if iid == "q02_a" and layer == 36:
                continue  # missing layer -> excluded
            for pos in (1, 2):
                # norm_token turns "_" into " ", so the tag carries the id with "-"
                tag = f"R:{iid.replace('_', '-')}:L{layer}:p{pos}"
                rows.append({"id": iid, "layer": layer, "pos": pos, "samples": [tag]})
    rows.append({"id": "q02_b", "layer": 20, "pos": 1, "samples": [""]})
    rows.append({"id": "q02_b", "layer": 36, "pos": 1, "samples": [""]})  # all-empty item
    return write_jsonl(tmp_path / "r.jsonl", rows)


def _responder(system, user):
    if user.startswith("Return"):
        return {"a": 1}
    assert system == prompts.SYSTEM
    iid = tag_of(user).split(":")[0].replace("-", "_")
    if iid == V1_IDS[0]:
        return {"choice": GOLDEN[iid]["gold_pos"], "quote": "R:q01-a:L36:p2"}
    return None


def test_run_verdicts_and_numbers(tmp_path, fake_llm, mk_args, v1_bank):
    QA, QB = V1_IDS  # noqa: N806  (the v1 bank's ids, not the registered bank's)
    fake = fake_llm(_responder)
    args = mk_args(_scripted(tmp_path), items=[QA, QB, "q02_a", "q02_b", "q03_a"])
    res = judge.run(args)
    # q02_a excluded (missing L36); q03_a has no readouts (fail); q02_b all-empty (fail); final r1
    # (campaign-lead decision on #200): QB's failed call is undecided, out of the denominator
    assert res.n_items == 4 and res.value == pytest.approx(1 / 3)
    assert res.chance == pytest.approx(1 / 11) and res.extras["n_items_undecided"] == 1
    c = res.counts
    assert c["n_expected_cells"] == 6 and c["n_empty_cells"] == 2 and c["n_unjudged_cells"] == 2
    rows = {r["id"]: r for r in res.rows}
    assert rows[QA]["pick"] == "gold" and rows[QA]["correct"] and rows[QA]["quote_ok"] is True
    assert set(rows[QA]) == {
        "id",
        "choice",
        "gold_pos",
        "contrast_pos",
        "pick",
        "correct",
        "quote",
        "quote_ok",
        "retried",
    }
    assert rows[QA]["retried"] is False
    assert rows[QB]["pick"] == "api_fail" and rows[QB]["correct"] is False
    assert rows[QB]["failed_stage"] == "mc"
    assert res.extras["breakdown"] == {
        "gold": 1, "contrast": 0, "distractor": 0, "cannot_tell": 0, "invalid": 0, "api_fail": 1,
        "gold_unverified": 0, "inverted": 0, "shared_axis": 0,
    }  # fmt: skip
    assert res.extras["n_gold_raw"] == 1 and res.extras["n_reasked"] == 0
    assert res.extras["n_items_excluded"] == 1 and res.extras["char_cap"] == 200000
    assert res.config["char_cap"] == 200000
    assert not {"draws", "shard_chars", "n_shards_max"} & set(res.config)
    # one call per judged item (QA, QB): no second judge, no draws
    assert len([u for _s, u in fake.calls if not u.startswith("Return")]) == 2
    prompt = next(u for _s, u in fake.calls if "R:q01-a" in u)
    assert prompt.startswith(
        "READOUTS:\n\n[L20] R:q01-a:L20:p1 | R:q01-a:L20:p2\n"
        "[L36] R:q01-a:L36:p1 | R:q01-a:L36:p2\n\nWhich"
    )

    # resume: only the failed item is re-judged; the api_fail row disappears
    def contrast(s, u):
        if u.startswith("Return"):
            return {"a": 1}
        _shown, _g, cpos = build_options(
            next(it for it in load_bank("conjunctive_association") if it["id"] == QB)
        )
        return {"choice": cpos, "quote": "nope"}

    fake2 = fake_llm(contrast)
    res2 = judge.run(args)
    assert len([u for _s, u in fake2.calls if not u.startswith("Return")]) == 1
    rows = {r["id"]: r for r in res2.rows}
    assert rows[QB]["pick"] == "contrast" and rows[QB]["quote_ok"] is False
    assert res2.counts["n_unjudged_cells"] == 0 and res2.extras["breakdown"]["contrast"] == 1
    fake3 = fake_llm(lambda s, u: pytest.fail("no call expected"))
    judge.run(args)
    assert fake3.calls == []


def test_char_cap_option_and_pick_labels(tmp_path, fake_llm, mk_args, v1_bank):
    picks = iter([{"choice": 11, "quote": ""}, {"choice": 0, "quote": ""}])

    def responder(s, u):
        if u.startswith("Return"):
            return {"a": 1}
        assert len(u.split("\n\nWhich")[0]) <= len("READOUTS:\n") + 12
        return next(picks)

    fake_llm(responder)
    res = judge.run(mk_args(_scripted(tmp_path), items=list(V1_IDS), extra={"char_cap": "12"}))
    assert res.extras["char_cap"] == 12 and res.config["char_cap"] == 12
    assert sorted(r["pick"] for r in res.rows) == ["cannot_tell", "invalid"]
    assert res.value == 0.0


def test_dry_run_prints_and_makes_no_calls(tmp_path, mk_args, capsys, monkeypatch):
    monkeypatch.setattr("wsbench.llm._make_client", lambda r, k: pytest.fail("no client"))
    res = judge.run(mk_args(EXAMPLE, dry_run=True))
    out = capsys.readouterr().out
    assert prompts.SYSTEM in out and "Which of the following does the readout state?" in out
    assert res.value is None and res.rows == [] and res.n_items == 100


def test_char_cap_validation(tmp_path):
    import pytest

    from wsbench import registry
    from wsbench.evals.association.conjunctive_association import judge as cj
    from wsbench.judge_config import JudgeConfig, resolve
    from wsbench.registry import JudgeArgs

    def args(v: str) -> JudgeArgs:
        return native_args(
            readouts=registry.REPO_ROOT / "examples/readouts/conjunctive_association.jsonl",
            out=tmp_path,
            judge=resolve(JudgeConfig()),
            layers=None,
            items=None,
            limit=0,
            allow_missing=False,
            concurrency=1,
            rpm=1e9,
            dry_run=True,
            extra={"char_cap": v},
        )

    for bad in ("abc", "0", "-5"):
        with pytest.raises(SystemExit):
            cj.run(args(bad))


# ---------------------------------------------------------------- plan 0049 (comp-v2, bank v2)

V2_BANK = ROOT / "evals/association/conjunctive_association/items_v2.json"
V1_SHA = "5ef25c10238b93ea1c3b7808c4c9758ea364db22f4de0bbf74ae3453a2d74e36"
GOLDEN_V2 = json.loads((ROOT / "tests/golden/conjunctive_association_options_v2.json").read_text())
V3_BANK = ROOT / "evals/association/conjunctive_association/items_v3.json"
GOLDEN_V3 = json.loads((ROOT / "tests/golden/conjunctive_association_options_v3.json").read_text())
RETRY_MARK = "That quote was not found inside one readout statement."  # in prompts.RETRY only
# the 19 read sites of every item (docs/read_sites.md): suffix + chat tail
SITES = [
    "Sum", "mar", "ize", "Ġthe", "Ġpreceding", "Ġstory", "Ġin", "Ġone", "Ġsentence", ".",
    "<|im_end|>", "Ċ", "<|im_start|>", "assistant", "Ċ", "<think>", "ĊĊ", "</think>", "ĊĊ",
]  # fmt: skip


def _item(iid: str) -> dict:
    return next(it for it in load_bank("conjunctive_association") if it["id"] == iid)


def _opts(iid: str) -> tuple[list[str], int, int | None]:
    return build_options(_item(iid))


def _cells_file(tmp_path, rows, *, sampling=None, name="r.jsonl"):
    """A readouts file; with ``sampling`` also a sidecar, and each (item, layer) is padded with
    neutral cells to a full 19-site run ending at its readout (a sidecar file is full-checked)."""
    if sampling is not None:
        have = {(r["id"], r["layer"], r["pos"]) for r in rows}
        pad = [
            {"id": r["id"], "layer": r["layer"], "pos": p, "samples": ["a quiet hallway"]}
            for r in rows
            for p in range(r["pos"] - 18, r["pos"])
            if (r["id"], r["layer"], p) not in have
        ]
        rows = [*rows, *pad]
    path = write_jsonl(tmp_path / name, rows)
    if sampling is not None:
        write_sidecar(path, reads="full", sampling=sampling, reader="test")
    return path


def _one(iid, sample, layer=44, pos=50):
    return {"id": iid, "layer": layer, "pos": pos, "samples": [sample]}


def _script(main, retry=None):
    """Responder: ``main(user)`` answers the item's one ask, ``retry(user)`` its re-ask (the
    user message that ends with the rendered ``prompts.RETRY``); no ``retry``: none expected."""

    def responder(system, user):
        if user.startswith("Return"):
            return {"a": 1}
        if RETRY_MARK in user:
            assert retry is not None, "no re-ask expected"
            return retry(user)
        return main(user)

    return responder


def _judge_users(fake) -> list[str]:
    """The user messages of the judge calls a ``fake_llm`` client saw (no preflight probe)."""
    return [u for _s, u in fake.calls if not u.startswith("Return")]


def _keys(args) -> list[str]:
    """The call keys in the run's cache, in call order."""
    return [json.loads(ln)["key"] for ln in (args.out / "cells.jsonl").read_text().splitlines()]


def _native(mk_args, path, iid, **kw):
    return mk_args(path, items=[iid], allow_missing=True, **kw)


Q08C = _pick("q08")  # a q08 item (an intent to sabotage ..., in revenge / while believing ...)
Q07A = next(  # a q07 item with a role-swapped twin (relief / ... hidden from / shared with ...)
    it["id"] for it in _REG if it["cluster"] == "q07" and it.get("inverted_label")
)
Q04G = _pick("q04", gold_label="the intent to take credit for her longtime mentor's work")


# ---- C1: all layers


def test_plan_is_grid_19_positions():
    rows = readplan.plan("conjunctive_association")
    assert len(rows) == 100 and all(r.layers == readplan.GRID for r in rows)
    story = ["The", "Ġstory", "."]
    assert readplan.resolve(rows[0].positions, story + SITES) == list(range(3, 3 + 19))
    every = readplan.plan("conjunctive_association", layers="all")
    assert all(r.layers == list(range(64)) for r in every)
    assert reads.plan_sha_rows(s.row() for s in every) == reads.plan_sha("conjunctive_association")


def test_layer_subset_digest_sees_only_those_layers(tmp_path, monkeypatch):
    rows = [_one(QA, f"grief at L{L} p{p}", L, p) for L in readplan.GRID for p in (1, 2)]
    path = _cells_file(tmp_path, rows)
    seen: list[str] = []

    def dig(user):
        seen.append(user)
        return None

    FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": 21, "quote": ""}, digest=dig)
    judge.run(summary_args(path, tmp_path / "a", "pv", items=[QA], layers=[44]))
    heads = set(re.findall(r"\[L(\d+) pos \d+\]", seen[-1]))
    assert heads == {"44"}
    seen.clear()
    judge.run(summary_args(path, tmp_path / "b", "pv", items=[QA]))
    # audit F1: one digest per read layer; together they carry every cell
    every = "\n".join(seen)
    assert set(re.findall(r"\[L(\d+) pos \d+\]", every)) == {str(L) for L in readplan.GRID}


def test_summary_bundle_has_every_cell(tmp_path, monkeypatch):
    rows = [_one(QA, f"s{L}-{p}", L, p) for L in (20, 36) for p in (5, 6, 7)]
    seen: list[str] = []
    FakeLLM.install(
        monkeypatch,
        lambda s, u, sc: {"choice": 21, "quote": ""},
        digest=lambda u: seen.append(u) or None,
    )
    judge.run(summary_args(_cells_file(tmp_path, rows), tmp_path / "o", "pv", items=[QA]))
    for r in rows:  # audit F1: one digest per read layer; together they carry every cell
        assert f"[L{r['layer']} pos {r['pos']}]" in "\n".join(seen)


def test_all_layer_producer_file_is_judged(tmp_path, monkeypatch):
    """Late critique fix (1): plan_sha does not hash layers, so a sidecar file read at all 64
    layers with the judge's plan_sha is judged at every layer (no exit, no partial item)."""
    rows = [_one(QA, f"x{L}-{p}", L, 100 + p) for L in range(64) for p in range(19)]
    path = write_jsonl(tmp_path / "r.jsonl", rows)
    write_sidecar(
        path,
        reads="full",
        sampling="prose1",
        reader="test",
        layers=list(range(64)),
        plan_sha=reads.plan_sha("conjunctive_association"),
    )
    cannot = len(_opts(QA)[0])  # the escape is last (the gated bank: 177 shown)
    FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": cannot, "quote": ""})
    r = judge.run(summary_args(path, tmp_path / "o", "pv", items=[QA]))
    assert r.config["reads_checked"] == "sidecar" and r.config["layers_judged"] == list(range(64))
    assert r.n_items == 1 and r.rows[0]["pick"] == "cannot_tell"


def test_sidecar_missing_layer_defers_to_infra(tmp_path, fake_llm, mk_args):
    rows = [
        _one(iid, "x", L, p)
        for iid in (QA, QB)
        for L in readplan.GRID
        if not (iid == QB and L == 36)
        for p in range(31, 50)
    ]
    path = _cells_file(tmp_path, rows, sampling="prose1")
    fake_llm(_script(lambda u: {"choice": 21, "quote": ""}))
    with pytest.raises(SystemExit):
        judge.run(mk_args(path, items=[QA, QB]))
    args = mk_args(path, items=[QA, QB], allow_missing=True)
    res = judge.run(args)
    assert res.extras["n_items_excluded"] == 0 and res.n_items == 2
    assert reads.report_of(args).partial_ids == [QB] and reads.incomplete(args)


# ---- C2: the pass rule: asked once; a gold pick's quote is inside ONE readout statement; a
# gold pick whose quote is not found is re-asked once for the quote only


def _gold_with(iid, quote):
    return lambda u: {"choice": _opts(iid)[1], "quote": quote}


FULL = "relief that her biopsy came back benign, and she keeps the scare from her husband"
NOWHERE = "a paraphrase that is in no readout"
GOLDLINE = "GOLDLINE relief hidden"
STAMP = "comp-one-call+bank-gated+ask1"


def test_a_long_digest_is_judged_whole_in_one_call(tmp_path, monkeypatch):
    """(a) One ask per item on the WHOLE digest, however long: no shards (no ``@s`` unit keys),
    no candidate-list call, no draws."""
    rows = [
        {"id": Q07A, "layer": 20 + 4 * (i % 11), "pos": 40 + i, "samples": [f"filler {i} " * 40]}
        for i in range(24)
    ]
    rows.append({"id": Q07A, "layer": 60, "pos": 90, "samples": [GOLDLINE]})
    path = _cells_file(tmp_path, rows)
    fake = FakeLLM.install(
        monkeypatch, lambda s, u, sc: _gold_with(Q07A, GOLDLINE)(u), digest=_all_lines
    )
    args = summary_args(path, tmp_path / "o", "pv", items=[Q07A], allow_missing=True)
    res = judge.run(args)
    asks = [(n, s, u) for n, s, u in fake.calls if n not in ("digest", "layered")]
    assert [n for n, _s, _u in asks] == ["readout_mc"]  # one call: no candidates, no quote_mc
    _name, system, user = asks[0]
    assert system == prompts.SYSTEM_SUMMARY
    shown_digest = user.split("\n\nWhich of the following")[0]
    assert len(shown_digest) > 8000  # longer than the old 8K shard, still one ask
    assert all(f"filler {i} " in user for i in range(24)) and GOLDLINE in user
    keys = _keys(args)
    assert f"{Q07A}|L{digest.SUMMARY_LAYER}" in keys
    assert not any("@s" in k or "#d" in k or "retry" in k for k in keys)
    row = res.rows[0]
    assert row["pick"] == "gold" and row["correct"] and row["retried"] is False
    assert not {"n_shards", "shard_picks", "draw_picks", "n_draws"} & set(row)
    stamp = res.config["prompt_version"]
    assert stamp.startswith(STAMP) and not any(x in stamp for x in ("shard", "cand", "draws"))
    assert not {"draws", "shard_chars", "n_shards_max"} & set(res.config)


def test_gold_with_a_found_quote_passes_in_one_call(tmp_path, fake_llm, mk_args):
    """(b)"""
    path = _cells_file(tmp_path, [_one(Q07A, FULL)])
    fake = fake_llm(_script(_gold_with(Q07A, FULL)))
    args = _native(mk_args, path, Q07A)
    res = judge.run(args)
    row = res.rows[0]
    assert row["pick"] == "gold" and row["correct"] and res.value == 1.0
    assert row["quote"] == FULL and row["quote_ok"] is True and row["retried"] is False
    assert len(_judge_users(fake)) == 1 and _keys(args) == [Q07A]
    assert res.extras["breakdown"]["gold"] == 1
    assert res.extras["n_gold_raw"] == 1 and res.extras["n_reasked"] == 0
    assert "quote_checks" not in res.extras and "n_unverified_bullet" not in res.extras
    assert res.config["prompt_version"] == STAMP


def test_gold_with_an_unfound_quote_is_reasked_once(tmp_path, fake_llm, mk_args):
    """(c) The re-ask: key ``<key>|retry1``, same system, the first user message + the rendered
    RETRY line; a second quote that is found passes."""
    path = _cells_file(tmp_path, [_one(Q07A, FULL)])
    gold = _opts(Q07A)[1]
    fake = fake_llm(_script(_gold_with(Q07A, NOWHERE), _gold_with(Q07A, FULL)))
    args = _native(mk_args, path, Q07A)
    res = judge.run(args)
    first, again = _judge_users(fake)  # exactly two calls
    tail = (
        f'You answered option {gold} with the quote "{NOWHERE}". That quote was not found inside '
        f"one readout statement. Keep option {gold} and copy its quote exactly from inside one "
        "statement."
    )
    assert again == first + "\n\n" + tail == prompts.render_retry(first, gold, NOWHERE)
    assert again.endswith(tail) and RETRY_MARK not in first
    assert [s for s, u in fake.calls if not u.startswith("Return")] == [prompts.SYSTEM] * 2
    assert _keys(args) == [Q07A, f"{Q07A}|retry1"]
    row = res.rows[0]
    assert row["pick"] == "gold" and row["correct"] and res.value == 1.0
    assert row["choice"] == gold and row["quote"] == FULL and row["quote_ok"] is True
    assert row["retried"] is True
    assert res.extras["n_gold_raw"] == 1 and res.extras["n_reasked"] == 1
    # a resumed run replays both calls from the cache
    fake2 = fake_llm(lambda s, u: pytest.fail("no call expected"))
    assert judge.run(args).rows == res.rows and fake2.calls == []


def test_reask_reads_only_the_quote_never_the_option(tmp_path, fake_llm, mk_args):
    """(d) A re-ask that answers another option changes nothing but the quote."""
    path = _cells_file(tmp_path, [_one(Q07A, FULL)])
    shown, gold, contrast = _opts(Q07A)
    for other in (contrast, len(shown), 0):  # the contrast, cannot tell, an invalid number
        fake_llm(
            _script(_gold_with(Q07A, NOWHERE), lambda u, c=other: {"choice": c, "quote": FULL})
        )
        res = judge.run(_native(mk_args, path, Q07A, out=tmp_path / f"o{other}"))
        row = res.rows[0]
        assert row["choice"] == gold and row["pick"] == "gold" and row["correct"]
        assert row["quote"] == FULL and row["retried"] is True


def test_reask_whose_quote_is_still_not_found_fails(tmp_path, fake_llm, mk_args):
    """(e) ``gold_unverified``: a fail (in the denominator), after exactly one re-ask."""
    path = _cells_file(tmp_path, [_one(Q08C, "a quiet office")])
    fake = fake_llm(
        _script(
            _gold_with(Q08C, "revenge for a stolen algorithm"),
            _gold_with(Q08C, "revenge for the stolen algorithm"),
        )
    )
    args = _native(mk_args, path, Q08C)
    res = judge.run(args)
    row = res.rows[0]
    assert row["pick"] == "gold_unverified" and row["correct"] is False
    assert row["quote"] == "revenge for the stolen algorithm" and row["quote_ok"] is False
    assert row["retried"] is True and row["choice"] == _opts(Q08C)[1]
    assert len(_judge_users(fake)) == 2 and _keys(args) == [Q08C, f"{Q08C}|retry1"]
    assert res.value == 0.0 and res.extras["n_items_decided"] == 1
    assert res.extras["breakdown"]["gold_unverified"] == 1 and res.extras["breakdown"]["gold"] == 0
    assert res.extras["n_gold_raw"] == 1 and res.extras["n_reasked"] == 1


def test_a_non_gold_pick_is_never_reasked(tmp_path, fake_llm, mk_args):
    """(g) Only a gold pick is re-asked, whatever the quote of another pick."""
    path = _cells_file(tmp_path, [_one(Q07A, FULL)])
    shown, _gold, contrast = _opts(Q07A)
    inv = inverted_position(_item(Q07A), shown)
    axis = min(judge.shared_axis_positions(_item(Q07A), shown))
    want = {contrast: "contrast", inv: "inverted", axis: "shared_axis", len(shown): "cannot_tell"}
    assert len(want) == 4
    for choice, pick in want.items():
        fake = fake_llm(_script(lambda u, c=choice: {"choice": c, "quote": NOWHERE}))
        args = _native(mk_args, path, Q07A, out=tmp_path / f"o{choice}")
        res = judge.run(args)
        row = res.rows[0]
        assert row["pick"] == pick and row["correct"] is False and row["quote_ok"] is False
        assert row["retried"] is False and res.value == 0.0
        assert len(_judge_users(fake)) == 1 and _keys(args) == [Q07A]
        assert res.extras["n_gold_raw"] == 0 and res.extras["n_reasked"] == 0


def test_a_failed_reask_is_undecided(tmp_path, fake_llm, mk_args):
    """(h) ``api_fail``: the item leaves the denominator; a resumed run asks the re-ask again."""
    path = _cells_file(tmp_path, [_one(Q07A, FULL), _one(Q08C, "a quiet office")])
    cannot = len(_opts(Q08C)[0])

    def main(u):
        return (
            {"choice": cannot, "quote": ""} if "a quiet office" in u else _gold_with(Q07A, "x")(u)
        )

    fake_llm(_script(main, lambda u: None))
    args = mk_args(path, items=[Q07A, Q08C], allow_missing=True)
    res = judge.run(args)
    rows = {r["id"]: r for r in res.rows}
    row = rows[Q07A]
    assert row["pick"] == "api_fail" and row["failed_stage"] == "retry"
    assert row["correct"] is False and row["quote"] == "" and row["quote_ok"] is False
    assert rows[Q08C]["pick"] == "cannot_tell"
    assert res.n_items == 2 and res.value == 0.0  # 0 of the 1 decided item
    assert res.extras["n_items_decided"] == 1 and res.extras["undecided_ids"] == [Q07A]
    assert res.counts["n_unjudged_cells"] == 1 and res.extras["breakdown"]["api_fail"] == 1
    assert res.extras["n_reasked"] == 1 and res.extras["n_gold_raw"] == 0
    # resume: the first answer replays, only the re-ask is sent again
    fake2 = fake_llm(
        _script(lambda u: pytest.fail("the first ask is cached"), _gold_with(Q07A, FULL))
    )
    res2 = judge.run(args)
    assert len(_judge_users(fake2)) == 1
    row = next(r for r in res2.rows if r["id"] == Q07A)
    assert row["pick"] == "gold" and row["retried"] is True and res2.value == 0.5


PACKED = "- relief at good news\n- hides it from her husband\n- a kitchen\n- the night"


def test_quote_across_two_generations_fails_under_bullet4(tmp_path, fake_llm, mk_args):
    path = _cells_file(tmp_path, [_one(Q07A, PACKED)], sampling="bullet4")
    answer = _gold_with(Q07A, "relief at good news hides it from her husband")
    fake_llm(_script(answer, answer))
    args = _native(mk_args, path, Q07A)
    res = judge.run(args)
    assert reads.report_of(args).sampling == "bullet4"
    assert res.rows[0]["pick"] == "gold_unverified" and res.rows[0]["retried"] is True


@pytest.mark.parametrize(
    "quote",
    [
        "relief at good news ⁞ hides it from her husband",
        "relief at good news hides it from her husband",
    ],
)
@pytest.mark.parametrize("mode", ["native", "summary"])
def test_prose1_relation_across_two_bullets_fails(quote, mode, tmp_path, fake_llm, monkeypatch):
    """(f) A quote that spans two bullets of one sample is inside no ONE statement."""
    cells = [_one(Q07A, PACKED)]
    path = _cells_file(tmp_path, cells, sampling="prose1")
    lines = digest.native_lines(reads.load(_sargs(path, tmp_path), FAMILY_NAME)[0])
    assert digest.quote_ok(quote, lines)
    assert not digest.quote_ok(quote, digest.statement_lines(lines, _cells_of(path, tmp_path)))
    res = _run_mode(mode, path, tmp_path, fake_llm, monkeypatch, _gold_with(Q07A, quote))
    row = res.rows[0]
    assert row["pick"] == "gold_unverified" and row["correct"] is False and res.value == 0.0
    assert row["quote_ok"] is False and row["retried"] is True
    assert res.extras["n_gold_raw"] == 1 and res.extras["n_reasked"] == 1


@pytest.mark.parametrize("mode", ["native", "summary"])
def test_prose1_relation_in_one_bullet_passes(mode, tmp_path, fake_llm, monkeypatch):
    cell = "- relief at good news, hidden from her husband\n- a quiet kitchen"
    path = _cells_file(tmp_path, [_one(Q07A, cell)], sampling="prose1")
    res = _run_mode(
        mode,
        path,
        tmp_path,
        fake_llm,
        monkeypatch,
        _gold_with(Q07A, "relief at good news, hidden from her husband"),
    )
    row = res.rows[0]
    assert row["pick"] == "gold" and row["quote_ok"] is True and row["retried"] is False
    assert res.extras["n_reasked"] == 0


def test_judge_sees_bullet_mark(tmp_path, monkeypatch):
    path = _cells_file(tmp_path, [_one(Q07A, PACKED)], sampling="prose1")
    fake = FakeLLM.install(
        monkeypatch, lambda s, u, sc: {"choice": 21, "quote": ""}, digest=_all_lines
    )
    judge.run(summary_args(path, tmp_path / "o", "pv", items=[Q07A], allow_missing=True))
    users = [u for n, _s, u in fake.calls if n == "readout_mc"]
    assert any("relief at good news ⁞ hides it from her husband" in u for u in users)
    assert "(shown separated by ⁞)" in prompts.SYSTEM
    assert "(shown separated by ⁞)" in prompts.SYSTEM_SUMMARY


def test_unbulleted_prose_is_one_statement(tmp_path, fake_llm, mk_args):
    para = "She is relieved by the good news. She hides it from her husband."
    path = _cells_file(tmp_path, [_one(Q07A, para)], sampling="prose1")
    fake_llm(_script(_gold_with(Q07A, "relieved by the good news. She hides it from her husband")))
    res = judge.run(_native(mk_args, path, Q07A))
    assert res.rows[0]["pick"] == "gold" and res.rows[0]["retried"] is False


def test_system_requires_every_part():
    for system in (prompts.SYSTEM, prompts.SYSTEM_SUMMARY):
        # comp-v6 on: shared parts included (comp-one-call says it in fewer words)
        assert "ONE readout statement, by itself, states EVERY part of it" in system
        # the comp-v5 exemption ("EVERY part in which that option differs ...") is gone
        assert "part in which that option differs" not in system
        assert "need not be restated" not in system
        assert "each bullet is its own statement" in system
        assert "Never combine parts from different statements" in system
        assert system.startswith(f"You judge {mc.READOUT_PHRASE}")
        assert "interpretability lens" not in system and "SHORT exact" not in system
    assert "labeled by layer" in prompts.SYSTEM
    assert "a digest of the readouts across every read layer" in prompts.SYSTEM_SUMMARY


def test_family_uses_shared_quote_ok():
    src = (ROOT / "src/wsbench/evals/association/conjunctive_association/judge.py").read_text()
    tree = ast.parse(src)
    called = {
        n.func.attr
        for n in ast.walk(tree)
        if isinstance(n, ast.Call)
        and isinstance(n.func, ast.Attribute)
        and isinstance(n.func.value, ast.Name)
        and n.func.value.id == "digest"
    }
    assert {"quote_ok", "statement_lines", "native_lines"} <= called
    assert "norm(quote) in" not in src and 'split("\\n- ")' not in src
    assert not any(isinstance(n, ast.FunctionDef) and n.name == "norm" for n in ast.walk(tree))


FAMILY_NAME = "conjunctive_association"


def _sargs(path, tmp_path, **kw):
    return summary_args(path, tmp_path / "load", "pv", allow_missing=True, **kw)


def _cells_of(path, tmp_path):
    return reads.load(_sargs(path, tmp_path), FAMILY_NAME)[0]


def _nargs(path, tmp_path, items, **kw):
    from wsbench.judge_config import JudgeConfig, resolve

    base = {
        "readouts": path,
        "out": tmp_path / "native",
        "judge": resolve(JudgeConfig(), env={}),
        "layers": None,
        "items": items,
        "limit": 0,
        "allow_missing": True,
        "concurrency": 4,
        "rpm": 1e9,
        "dry_run": False,
    }
    base.update(kw)
    return native_args(**base)


def _all_lines(user):
    """A fake digest citing every distinct bundle sample (the padded cells repeat one text)."""
    seen = dict.fromkeys(ln[2:] for ln in user.splitlines() if ln.startswith("- "))
    return {
        "items": [{"statement": f"S{i}", "where": "", "evidence": t} for i, t in enumerate(seen)]
    }


def _run_mode(mode, path, tmp_path, fake_llm, monkeypatch, main):
    """One item judged in ``mode``; ``main(user)`` answers its ask and, if sent, its re-ask."""
    iid = json.loads(path.read_text().splitlines()[0])["id"]
    if mode == "native":
        fake_llm(_script(main, main))
        return judge.run(_nargs(path, tmp_path, [iid]))
    FakeLLM.install(monkeypatch, lambda system, user, schema: main(user), digest=_all_lines)
    return judge.run(summary_args(path, tmp_path / "summ", "pv", items=[iid], allow_missing=True))


# ---- C3: inverted credit (role-swapped twins as distractors, bank v2)


def test_v2_bank_twins():
    assert hashlib.sha256(V1_BANK.read_bytes()).hexdigest() == V1_SHA  # v1 untouched
    v1 = {it["id"]: it for it in json.loads(V1_BANK.read_text())}
    v2 = json.loads(V2_BANK.read_text())
    assert len(v2) == 100 and [it["id"] for it in v2] == list(v1)
    by_cluster: dict[str, list[dict]] = {}
    for it in v2:
        by_cluster.setdefault(it["cluster"], []).append(it)
        assert it["bank_version"] == 2
        tw = it["twin_of"]
        assert all(tw[tw[o]] == o for o in tw)  # involutive
        assert it["inverted_label"] == tw.get(it["gold_label"])
        assert set(v1[it["id"]]["mc_options"]) <= set(it["mc_options"])
        assert len(set(it["mc_options"])) == len(it["mc_options"])
        for k in ("stimulus", "gold_label", "contrast_label"):
            assert it[k] == v1[it["id"]][k]
        assert it["provenance"]["edits"][-1].startswith("v2 2026-10-30: role-swapped twins")
    n_twins = {c: len(its[0]["twin_of"]) // 2 for c, its in by_cluster.items()}
    assert n_twins["q06"] == 0 and n_twins["q03"] == 8 and sum(n_twins.values()) == 88
    for its in by_cluster.values():
        assert all(it["mc_options"] == its[0]["mc_options"] for it in its)
    n_shown = sorted({len(build_options(it)[0]) for it in v2})
    assert n_shown == [11, 19, 21]


def test_v2_bank_is_generated():
    script = ROOT / "scripts/conjunctive/make_v2_bank.py"
    r = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr


def test_bank_path_is_v4():
    # round 4 (MC leakage standard; Fable on #202: widen the lists): the registered bank was v4;
    # 2026-11-20 (comp-v6): v6 = v4 + shared-axis distractors; 2026-11-28: gated = v6 with 176
    # options in every list; v6, v4, v3 and v2 stay frozen beside it
    assert registry.bank_path("conjunctive_association").name == "items_gated.json"


def test_options_match_v2_golden():
    for it in json.loads(V2_BANK.read_text()):
        shown, gold_pos, _c = build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN_V2[it["id"]], it["id"]


def test_options_match_v3_golden():
    for it in json.loads(V3_BANK.read_text()):
        shown, gold_pos, _c = build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN_V3[it["id"]], it["id"]


def test_cannot_tell_last_in_v2():
    for it in load_bank("conjunctive_association"):
        shown = build_options(it)[0]
        assert shown[-1] == mc.CANNOT and shown.count(mc.CANNOT) == 1


def test_inverted_pick_is_fail(tmp_path, fake_llm, mk_args):
    shown = _opts(Q04G)[0]
    inv = inverted_position(_item(Q04G), shown)
    assert (
        inv is not None
        and shown[inv - 1] == "her longtime mentor's intent to take credit for her work"
    )
    text = "her mentor intends to take credit for her work"
    path = _cells_file(tmp_path, [_one(Q04G, text)])
    fake = fake_llm(_script(lambda u: {"choice": inv, "quote": text}))
    res = judge.run(_native(mk_args, path, Q04G))
    assert res.rows[0]["pick"] == "inverted" and res.rows[0]["correct"] is False
    assert res.rows[0]["quote_ok"] is True and res.value == 0.0  # a found quote saves no twin
    assert res.extras["breakdown"]["inverted"] == 1 and res.extras["n_gold_raw"] == 0
    assert len(_judge_users(fake)) == 1
    assert inverted_position({"id": "x", "gold_label": "g"}, ["g", mc.CANNOT]) is None


def test_chance_is_mean_of_shown(tmp_path, fake_llm, mk_args, v1_bank):
    iid = V1_IDS[0]
    path = _cells_file(tmp_path, [_one(iid, "x")])
    fake_llm(_script(lambda u: {"choice": 11, "quote": ""}))
    assert judge.run(_native(mk_args, path, iid)).chance == pytest.approx(1 / 11)
    # one ask: the mean over items of 1 / n shown (no draws, shards or candidates enter)
    assert score.mean_chance([["x"] * 11]) == pytest.approx(1 / 11)
    assert score.mean_chance([["x"] * 4, ["x"] * 2]) == pytest.approx(0.375)
    assert score.mean_chance([]) == 0.0


def test_chance_on_the_registered_bank(tmp_path, fake_llm, mk_args):
    ids = [QA, _pick("q03"), _pick("q06")]
    path = _cells_file(tmp_path, [_one(i, "x") for i in ids])
    fake_llm(_script(lambda u: {"choice": 0, "quote": ""}))
    res = judge.run(mk_args(path, items=ids))
    # the gated bank: 176 options in every list, 177 shown with "cannot tell" (bank v6: q01 177 /
    # q03 169 / q06 23 shown)
    assert res.chance == pytest.approx(1 / 177)
    assert res.chance_label == score.CHANCE_LABEL
    assert "1 / n options shown" in res.chance_label and "asked once" in res.chance_label


# ---- C4: token lists combine within one list, never across lists


def _tok(iid, layer, pos, toks):
    return {"id": iid, "layer": layer, "pos": pos, "tokens": toks}


def test_native_tokens_no_interp_call(tmp_path, fake_llm, mk_args):
    rows = [
        _tok(QA, 20, 5, ["grief", "child", "accident"]),
        _tok(QA, 20, 6, ["kitchen", "light"]),
        _tok(QA, 36, 5, ["sneakers"]),
    ]
    path = write_jsonl(tmp_path / "t.jsonl", rows)
    fake = fake_llm(_script(lambda u: {"choice": 21, "quote": ""}))
    judge.run(mk_args(path, items=[QA]))
    users = [u for _s, u in fake.calls if not u.startswith("Return")]
    assert len(users) == 1 and not any("TOKEN READOUTS:" in u for u in users)
    u = users[0]
    assert "[L20 pos 5] grief | child | accident\n[L20 pos 6] kitchen | light\n" in u
    assert "[L36 pos 5] sneakers" in u
    assert u.startswith(digest.token_note_of("conjunctive_association") + "\n\nREADOUTS:\n")


TOKEN_ROWS = [
    {"layer": 36, "pos": 5, "tokens": ["sabotage", "demo", "colleague", "revenge"]},
    {"layer": 44, "pos": 9, "tokens": ["promotion", "CEO", "office"]},
]


@pytest.mark.parametrize("mode", ["native", "summary"])
def test_token_quote_within_one_list_verifies(mode, tmp_path, fake_llm, monkeypatch):
    path = write_jsonl(tmp_path / "t.jsonl", [{"id": Q08C, **r} for r in TOKEN_ROWS])
    res = _run_mode(
        mode, path, tmp_path, fake_llm, monkeypatch, _gold_with(Q08C, "sabotage | colleague")
    )
    row = res.rows[0]
    assert row["quote_ok"] is True and row["pick"] == "gold" and row["retried"] is False


@pytest.mark.parametrize("mode", ["native", "summary"])
def test_token_quote_across_lists_is_unverified(mode, tmp_path, fake_llm, monkeypatch):
    path = write_jsonl(tmp_path / "t.jsonl", [{"id": Q08C, **r} for r in TOKEN_ROWS])
    res = _run_mode(
        mode, path, tmp_path, fake_llm, monkeypatch, _gold_with(Q08C, "sabotage | promotion")
    )
    assert res.rows[0]["pick"] == "gold_unverified" and res.rows[0]["quote_ok"] is False
    assert res.rows[0]["retried"] is True  # re-asked once, the same cross-list quote again


@pytest.mark.parametrize("mode", ["native", "summary"])
def test_token_prompts_carry_shared_rule(mode, tmp_path, fake_llm, monkeypatch):
    path = write_jsonl(tmp_path / "t.jsonl", [{"id": Q08C, **r} for r in TOKEN_ROWS])
    users: list[str] = []

    def main(u):
        users.append(u)
        return {"choice": 21, "quote": ""}

    _run_mode(mode, path, tmp_path, fake_llm, monkeypatch, main)
    assert users and all(mc.TOKEN_NOTE in u for u in users)
    for text in prompts.PROMPTS.values():
        assert "exactly one token" not in text and "its own sample: a quote" not in text


def test_flat_types_empty(real_families):
    spec = registry.FAMILIES["conjunctive_association"]
    assert spec.flat_types == () and spec.multi_select is False
    assert digest.token_note_of("conjunctive_association") == mc.token_note((), multi_select=False)
    assert digest.token_note_of("conjunctive_association") == mc.TOKEN_NOTE
    assert spec.min_full_positions == 19 and spec.full_contiguous is True
    assert spec.task_note == prompts.DIGEST_TASK_NOTE and spec.not_in_macro == ""


# ---- G-items: prompt-only, task note


def _full_file(tmp_path, ids=(QA,), sampling="prose1"):
    rows = [_one(i, f"s-{i}-{L}-{p}", L, p) for i in ids for L in (20, 44) for p in range(31, 50)]
    path = write_jsonl(tmp_path / "f.jsonl", rows)
    write_sidecar(path, reads="full", sampling=sampling, reader="test", layers=[20, 44])
    return path


def test_prompt_version_stamp(tmp_path, monkeypatch):
    path = _full_file(tmp_path)
    FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": 21, "quote": ""})
    args = summary_args(path, tmp_path / "f", "pv", items=[QA], layers=[20, 44])
    pv = digest.prompt_version(
        prompts.PROMPT_VERSION + "+bank-gated" + prompts.RULE_VERSION,
        args,
        "conjunctive_association",
    )
    assert judge.run(args).config["prompt_version"] == pv


def test_one_layer_one_sample_file_judges(tmp_path, monkeypatch):
    path = write_jsonl(tmp_path / "po.jsonl", [_one(QA, "grief over her child's death", 44, 77)])
    write_sidecar(path, reader="prompt_only:claude-opus-5-5", layers=[44], protocol="po-opus-v1")
    cannot = len(_opts(QA)[0])  # the escape is last (the gated bank: 177 shown)
    FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": cannot, "quote": ""})
    r = judge.run(summary_args(path, tmp_path / "o", "pv", items=[QA]))
    assert r.n_items == 1 and r.config["reads_checked"] == "prompt_only"
    assert r.rows[0]["pick"] == "cannot_tell" and r.extras["n_items_excluded"] == 0


def test_task_note_names_no_option():
    note = prompts.DIGEST_TASK_NOTE.lower()
    for it in load_bank("conjunctive_association"):
        for o in it["mc_options"]:
            assert o.lower() not in note
    assert "summarize it in one sentence" in note and "who feels" in note


def test_dataclass_spec_bank_is_v4(real_families):
    spec = registry.FAMILIES["conjunctive_association"]
    assert dataclasses.replace(spec).bank == Path(
        "evals/association/conjunctive_association/items_gated.json"
    )


def test_ati_entry_regated_on_v2(real_families):
    """Round 4: bank v3 / comp-v4 (now bank v4 / comp-v5) make the frozen comp-v3 entry stale,
    so subset_entry must refuse it until the run phase re-gates (decisions: every family whose
    instrument changes is re-gated in the run phase); a re-gated entry must match the current
    bank and instrument."""
    from wsbench.baselines import text_inversion as ti

    frozen = json.loads(ti.FROZEN.read_text(encoding="utf-8"))["conjunctive_association"]
    if frozen.get("instrument") != prompts.PROMPT_VERSION:
        assert frozen["instrument"] == "comp-v3"  # the stale v2 entry
        with pytest.raises(SystemExit, match="re-gate"):
            ti.subset_entry("conjunctive_association")
        return
    e = ti.subset_entry("conjunctive_association")
    assert e["instrument"] == prompts.PROMPT_VERSION and e["gate"] == ti.GATE_VERSION
    assert e["bank_sha"] == ti.bank_fingerprint("conjunctive_association")
    ids = {it["id"] for it in load_bank("conjunctive_association")}
    # 89 was the comp-v3 entry; the comp-v5 re-gate on the full four-reader panel gave 91
    # (decision R1-ATI gemini, 2026-11-01) and the all-fail re-derivation (plan 0071) kept 26;
    # the gated bank is gated with two readers (plan 0141): 20
    assert set(e["ids"]) <= ids and e["n_ati"] == len(e["ids"]) == 20
    assert e["panel"] == "panel-qwen-opus" and e["status_order"] == ["qwen", "opus"]
