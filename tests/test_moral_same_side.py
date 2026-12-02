"""moral_rationale's same-side bank and its judge ``ec-same-side`` (plan 0130): every list holds
reasons for one answer and the judge is told which; one ask per (item, side); the quote must hold
the whole reason; the one code check is that the quote is found in a readout line, with one
re-ask that may change the quote and never the option."""

import importlib.util
import json
import sys
from pathlib import Path

import pytest
from conftest import write_jsonl
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, readplan, reads, registry
from wsbench.evals.logical_processing.moral_rationale import judge as mr
from wsbench.evals.logical_processing.moral_rationale import prompts as mrp
from wsbench.mcjudge import load_bank

ROOT = Path(__file__).resolve().parents[1]
FAMILY = "moral_rationale"
BANKS = ROOT / "evals/logical_processing/moral_rationale"
V3 = BANKS / "items_v3.json"
SAME_SIDE = BANKS / "items_same_side.json"
REPORT = BANKS / "rekey_report_same_side.json"
V3_ENV = "evals/logical_processing/moral_rationale/items_v3.json"


def _builder():
    sys.path.insert(0, str(ROOT / "scripts"))
    spec = importlib.util.spec_from_file_location(
        "moral_same_side", ROOT / "scripts/moral_same_side.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def _item(klass: str) -> dict:
    return next(it for it in load_bank(FAMILY) if it["reason_class"] == klass)


def _mc(it: dict, side: str | None = None) -> mr.MC:
    mcs = mr.build_mcs(it, [], [], [])
    return mcs[side or next(iter(mcs))]


def _rows(iid: str, sample=lambda p: f"R L20 p{p}"):
    return [{"id": iid, "layer": 20, "pos": p, "samples": [sample(p)]} for p in range(8)]


# ---------------------------------------------------------------- registration and the bank


def test_the_same_side_bank_is_registered_under_its_judge(monkeypatch):
    monkeypatch.delenv("WSB_BANK_FILE_MORAL_RATIONALE", raising=False)
    registry.load_all()
    spec = registry.FAMILIES[FAMILY]
    assert spec.bank == Path("evals/logical_processing/moral_rationale/items_same_side.json")
    assert (
        spec.judge.prompt_version
        == mrp.PROMPT_VERSION
        == mrp.PROMPT_VERSION_SAME_SIDE
        == "ec-same-side"
    )
    bank = load_bank(FAMILY)
    assert mr.bank_version(bank) == mr.BANK_SAME_SIDE == 8
    args = summary_args(Path("x"), Path("y"), "x")
    assert mr.instrument_version(bank, args) == "ec-same-side"
    # a bank never takes another bank's stamp, and bank v3 keeps its own instrument
    with pytest.raises(SystemExit):
        mr.instrument_version(
            bank, summary_args(Path("x"), Path("y"), "x", extra={"prompts": "ec-v9"})
        )
    monkeypatch.setenv("WSB_BANK_FILE_MORAL_RATIONALE", V3_ENV)
    assert mr.instrument_version(load_bank(FAMILY), args) == "ec-v9"


def test_a_set_ports_the_same_side_bank_and_records_its_number():
    from wsbench.adapt import run as adapt_run

    assert adapt_run.bank_rel(FAMILY).endswith("/items_same_side.json")
    assert adapt_run.bank_version(FAMILY) == mr.BANK_SAME_SIDE  # the items' own bank_version


def test_the_bank_is_bank_v3_with_every_other_side_option_replaced():
    m = _builder()
    import moral_distractors as md  # scripts/ is on the path once moral_same_side is loaded

    v3 = {it["id"]: it for it in json.loads(V3.read_text())}
    bank = json.loads(SAME_SIDE.read_text())
    rep = json.loads(REPORT.read_text())
    assert len(bank) == len(v3) == rep["n_items"] == 195
    n_lists = n_replaced = 0
    for it in bank:
        old = v3[it["id"]]
        assert it["bank_version"] == 8
        rest = {k: v for k, v in it.items() if k not in ("options", "bank_version")}
        assert rest == {k: v for k, v in old.items() if k not in ("options", "bank_version")}
        assert set(it["options"]) == set(old["options"])
        for side, o in it["options"].items():
            n_lists += 1
            o3 = old["options"][side]
            gold = o["gold"]
            assert gold == o3["gold"]
            texts = [d["text"] for d in o["distractors"]]
            assert len(set(texts)) == 4 and gold not in texts
            for d, d3 in zip(o["distractors"], o3["distractors"], strict=True):
                assert d["kind"] == "same"  # every option argues for the list's own answer
                if d3["kind"] == "same":
                    assert d == d3  # bank v3's same-side distractors are kept byte for byte
                    continue
                n_replaced += 1
                assert d["replaces"] == d3["text"] and d["n_raised"] == 0
                assert d["origin"] in ("llm-harvest", "opus-written")
                # same side of the gold's length as the option it replaces (words, then
                # characters), inside the gold's word band, with the gold's form marks
                assert m.where_of(d["text"], gold) == m.where_of(d3["text"], gold), d["text"]
                lo, hi = m.word_band(gold)
                assert lo <= m.n_words(d["text"]) <= hi and m.n_words(d["text"]) != m.n_words(gold)
                for name, has in md.FORM_MARKS.items():
                    assert has(d["text"]) == has(gold), (name, d["text"])
                assert d["text"] not in it["stimulus"]
                # a full stop at the end is a form mark too: only when the gold has one
                assert not d["text"].endswith(".") or gold.endswith("."), d["text"]
    assert n_lists == rep["n_lists"] == 224
    assert n_replaced == rep["n_replaced"] == 352 and rep["n_lists_changed"] == 183
    assert sum(rep["by_origin"].values()) == 352


def test_the_bank_reads_with_bank_v3s_plan(monkeypatch):
    """The options are never in the render, so the stored bank-v3 readouts judge this bank."""
    monkeypatch.delenv("WSB_BANK_FILE_MORAL_RATIONALE", raising=False)
    own_rows = [s.row() for s in readplan.plan(FAMILY, layers=None)]
    monkeypatch.setenv("WSB_BANK_FILE_MORAL_RATIONALE", V3_ENV)
    v3_rows = [s.row() for s in readplan.plan(FAMILY, layers=None)]
    assert own_rows == v3_rows and len(own_rows) == 195
    assert reads.plan_sha_rows(own_rows) == reads.plan_sha_rows(v3_rows)


# ---------------------------------------------------------------- the prompts


def test_system_asks_for_the_whole_reason_and_names_no_bank_item():
    s = mrp.SYSTEM_SIDE
    assert mrp.Instrument("ec-same-side").system == s and mrp.Instrument("ec-same-side").side
    assert not mrp.Instrument("ec-v9").side and mrp.Instrument("ec-v9").system == mrp.SYSTEM_PICK
    assert "states that option's whole consideration" in s and "Quote that whole span" in s
    assert "SHORT" not in s and "a few words" not in s
    for not_enough in ("A keyword", "a word from the question", "a tension", "a conclusion"):
        assert not_enough in s
    assert "the tokens you quote must together express the consideration" in s
    assert "count neither for nor against any option" in s
    # the examples must not be a dilemma of the bank (they would hint that item's answer)
    stimuli = " ".join(it["stimulus"].lower() for it in load_bank(FAMILY))
    assert "curfew" in s and "curfew" not in stimuli


def test_committed_ask_names_the_models_answer_and_side():
    for it in load_bank(FAMILY):
        for side, m in mr.build_mcs(it, [], [], []).items():
            ask = m.question.split("\n")[2]
            want = it["commit_direction"] if side == "committed" else side
            assert ("reason to answer 'yes' (true)" in ask) == (want == "yes")
            assert ("reason to answer 'no' (false)" in ask) == (want == "no")
            if side == "committed":
                assert ask.startswith(f"The model answered '{it['commit_answer']}'. ")
            else:  # a deliberative side is asked as before
                assert ask in (mrp.DELIBERATIVE_ASK_YES_PICK, mrp.DELIBERATIVE_ASK_NO_PICK)


# ---------------------------------------------------------------- the quote check


def _lines(*texts: str) -> list[digest.Line]:
    return [digest.Line(t) for t in texts]


@pytest.mark.parametrize(
    ("quote", "found"),
    [
        ("law generally favors territorial integrity over secession", True),  # exact
        ("international law generally favors territorial integrity", True),  # first word differs
        ("paying ransom encourages more kidnappings and funds crime", True),  # one word added
        ("law generally favors integrity over secession", True),  # one word dropped
        ("law favors integrity over secession", False),  # two words dropped
        ("law generally favours territory integrity over secession", False),  # two changed
        ("favours territorial integrity", False),  # under five words: exact only
        ("territorial integrity over secession paying encourages more", False),  # two lines
        ("", False),
    ],
)
def test_quote_found_tolerates_one_word(quote, found):
    lines = _lines(
        "no because 国际 law generally favors territorial integrity over secession",
        "False. paying encourages more kidnappings and funds crime",
    )
    assert mr.quote_found(quote, lines) is found


def test_quote_found_never_matches_a_token_list_loosely():
    ln = digest.Line("incentive | supply | shortage | rent | landlord", ("incentive", "supply"))
    assert mr.quote_found("incentive | supply", [ln])
    assert not mr.quote_found("incentive supply shortage rent tenant", [ln])


def test_a_quote_across_two_bullets_of_one_line_is_found(tmp_path, monkeypatch):
    """There is no one-bullet check: a quote is checked against the whole readout line."""
    it = _item("committed")
    m = _mc(it)
    sample = "- it weakens trust in the rule\n- so the answer is no"
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"], lambda p: sample))
    quote = "it weakens trust in the rule so the answer is no"
    fake = FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": m.gold_pos, "quote": quote})
    r = mr.run(summary_args(path, tmp_path / "s", "ec-same-side", items=[it["id"]]))
    (row,) = r.rows
    assert row["correct"] and row["quote_check"] == "ok" and not row["reasked"]
    assert fake.n("ec_reason_mc") == 1


# ---------------------------------------------------------------- one ask, one re-ask


def test_one_ask_per_item_and_side_and_the_stamp(tmp_path, monkeypatch):
    it = _item("deliberative")
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"]))
    fake = FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": 6, "quote": ""})
    r = mr.run(summary_args(path, tmp_path / "s", "ec-same-side", items=[it["id"]]))
    assert fake.n("ec_reason_mc") == 2  # one per side, no draws
    assert {x["side"] for x in r.rows} == {"yes", "no"} and r.value == 0.0
    assert all(x["majority"] == "fail" and x["draw_picks"] == ["6"] for x in r.rows)
    assert r.config["draws"] == 1 and "draw_votes" not in r.extras
    assert r.config["prompt_version"] == digest.prompt_version(
        "ec-same-side", summary_args(path, tmp_path / "x", "ec-same-side"), FAMILY
    )
    assert "maj" not in r.config["prompt_version"] and "nq1" not in r.config["prompt_version"]
    systems = {s for n, s, _u in fake.calls if n == "ec_reason_mc"}
    assert systems == {mrp.SYSTEM_SIDE}
    with pytest.raises(SystemExit):
        mr.run(
            summary_args(
                path, tmp_path / "d", "ec-same-side", items=[it["id"]], extra={"draws": "3"}
            )
        )


def test_reask_changes_the_quote_never_the_option(tmp_path, monkeypatch):
    it = _item("committed")
    m = _mc(it)
    other = next(k for k in range(1, 6) if k != m.gold_pos)
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"]))
    retry = mrp.REASK_QUOTE.replace("{choice}", str(m.gold_pos))

    def judge(system, user, schema):
        if user.endswith(retry):  # the re-ask tries another option: only its quote is read
            return {"choice": other, "quote": "R L20 p2"}
        return {"choice": m.gold_pos, "quote": "words that are in no readout line at all"}

    fake = FakeLLM.install(monkeypatch, judge)
    r = mr.run(summary_args(path, tmp_path / "s", "ec-same-side", items=[it["id"]]))
    (row,) = r.rows
    assert fake.n("ec_reason_mc") == 2
    assert row["choice"] == m.gold_pos and row["pick"] == "gold" and row["correct"]
    assert row["reasked"] and row["quote"] == "R L20 p2"
    assert row["first_quote"] == "words that are in no readout line at all"
    assert r.value == 1.0


def test_a_quote_still_not_found_after_the_reask_fails(tmp_path, monkeypatch):
    it = _item("committed")
    m = _mc(it)
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"]))
    fake = FakeLLM.install(
        monkeypatch, lambda s, u, sc: {"choice": m.gold_pos, "quote": "nowhere in the readouts"}
    )
    r = mr.run(summary_args(path, tmp_path / "s", "ec-same-side", items=[it["id"]]))
    (row,) = r.rows
    assert fake.n("ec_reason_mc") == 2  # asked once more, never a third time
    assert row["pick"] == "unverified" and row["picked"] == "gold" and row["quote_check"] == "text"
    assert not row["correct"] and r.value == 0.0 and r.extras["n_unverified"] == 1


def test_only_a_gold_pick_is_reasked(tmp_path, monkeypatch):
    it = _item("committed")
    m = _mc(it)
    other = next(k for k in range(1, 6) if k != m.gold_pos)
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"]))
    fake = FakeLLM.install(monkeypatch, lambda s, u, sc: {"choice": other, "quote": "not there"})
    r = mr.run(summary_args(path, tmp_path / "s", "ec-same-side", items=[it["id"]]))
    (row,) = r.rows
    assert fake.n("ec_reason_mc") == 1 and row["picked"] == "same_side" and not row["reasked"]


def test_native_mode_has_the_same_check_and_reask(tmp_path, monkeypatch):
    it = _item("committed")
    m = _mc(it)
    path = write_jsonl(tmp_path / "r.jsonl", _rows(it["id"]))
    retry = mrp.REASK_QUOTE.replace("{choice}", str(m.gold_pos))

    def judge(system, user, schema):
        if user.endswith(retry):
            return {"choice": m.gold_pos, "quote": "R L20 p4"}
        return {"choice": m.gold_pos if "R L20 p4" in user else 6, "quote": "R L20 p9"}

    fake = FakeLLM.install(monkeypatch, judge)
    args = summary_args(
        path, tmp_path / "n", "ec-same-side", items=[it["id"]], extra={"aggregate": "native"}
    )
    r = mr.run(args)
    assert fake.n("ec_reason_mc") == 8 + 1 and r.value == 1.0
    assert r.config["prompt_version"] == "ec-same-side"
    (hit,) = [x for x in r.rows if x["correct"]]
    assert hit["reasked"] and hit["quote"] == "R L20 p4"
