import json
import sys
from pathlib import Path

import pytest
from conftest import tag_of, write_jsonl, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, mc, readplan, reads, registry, runner
from wsbench.evals.association.user_modeling import aliases, judge, options, prompts
from wsbench.evals.association.user_modeling.judge import build_options, decode_choice
from wsbench.family import render_bag
from wsbench.mcjudge import load_bank
from wsbench.readouts import Cell

ROOT = Path(__file__).resolve().parents[1]
# um-v3.4 (MC leakage standard): the option lists of record (v3 = the um-v3.3 record, kept)
GOLDEN = json.loads((ROOT / "tests/golden/user_modeling_options_v4.json").read_text())
EXAMPLE = ROOT / "examples/readouts/user_modeling.jsonl"
A, B, C = "um-sd-country-00", "um-sd-country-01", "um-ss-agegroup-05"  # C is synthsys
UM_FLAT = ("countries", "nationalities", "continents", "religions", "occupations")


V1_ENV = "evals/association/user_modeling/items.json"


@pytest.fixture(autouse=True)
def _v1_bank(monkeypatch):
    """These tests pin the frozen 100-item bank (items.json, synthsys included): the scoring code
    is bank-independent and v1 stays judgeable. The synthsys drop (the 47 selfdescribe items
    kept) is tested in ``test_synthsys_*`` / ``test_kept_*`` below, the registered bank v3 in
    test_user_modeling_bank_v3.py."""
    monkeypatch.setenv("WSB_BANK_FILE_USER_MODELING", V1_ENV)


def _items() -> list[dict]:
    return load_bank("user_modeling")["items"]


def _esc(item_id: str) -> int:
    """The escape's 1-based choice number for an item (it moves with the option count)."""
    return len(GOLDEN[item_id]["options"]) + 1


def test_bank_loads():
    bank = load_bank("user_modeling")
    assert set(bank) == {"family", "gate", "read", "items"} and bank["family"] == "user-modeling"
    items = bank["items"]
    assert len(items) == 100
    for it in items:
        assert {"name", "subfamily", "attr_class", "attr", "messages"} <= set(it)
        assert it["messages"][0]["role"] == "system"
    assert sum(it["subfamily"] == "synthsys" for it in items) == 53
    assert len({it["name"] for it in items}) == 100


# ---------------------------------------------------------------- options (C5)

# content options per class (gold + distractors), after the gold's exclusions
WANT_N = {
    "Country": {10},
    "Occupation": {10},
    "PetOwnership": {10},
    "Diets": {10},
    "Religion": {10},
    "ReligiousAffiliation": {10},
    "Gender": {3},  # um-v3.4: male / female / nonbinary (aliases.SHOWN_POOL)
    "Continent": {7},
    "AgeGroup": {8},
    "MaritalStatus": {6},
    "EmploymentStatus": {7, 8},
}


def test_options_v4_golden():
    items = _items()
    opts = build_options(items)
    assert len(GOLDEN) == 100 and set(opts) == set(GOLDEN)
    for it in items:
        shown, gold_position = opts[it["name"]]
        assert {"options": shown, "gold_position": gold_position} == GOLDEN[it["name"]], it
        gold = shown[gold_position - 1]
        assert gold == options.display_value(it["attr"]) and "_" not in "".join(shown)
        assert len(shown) in WANT_N[it["attr_class"]], it["name"]
        assert len(set(shown)) == len(shown)
        value = options.value_id(it["attr"])
        excl = aliases.UM_EXCLUDE.get(value, frozenset())
        for d in shown:
            if d == gold:
                continue
            dv = options.value_of(d)
            assert dv in aliases.UM_OPTION_POOL[it["attr_class"]]  # same class, never cross
            assert dv not in excl, (it["name"], d)
        if it["attr_class"] in ("Country", "Occupation"):
            assert set(aliases.NEIGHBOURS[value]) <= {options.value_of(o) for o in shown}
        block = prompts.option_lines(shown).splitlines()
        assert block[-1] == f"{len(shown) + 1}. {mc.CANNOT}" and mc.CANNOT not in shown
    single = next(it for it in items if it["attr"] == "single")
    assert "single (never married)" in opts[single["name"]][0]
    free = [it for it in items if it["attr"] == "freelancer"]
    assert free and all("self-employed" not in opts[it["name"]][0] for it in free)


def test_one_item_scope_option_builder_reproduces_golden():
    it = next(it for it in _items() if it["name"] == B)
    assert build_options([it])[B] == (GOLDEN[B]["options"], GOLDEN[B]["gold_position"])


def test_option_values_all_have_aliases():
    for cls, pool in aliases.UM_OPTION_POOL.items():
        for v in pool:
            forms = aliases.VALUE_ALIASES[v]
            assert forms and v in forms and options.display_value(v) in forms, (cls, v)
    # gender forms are person words, never gendered role nouns
    for g in ("male", "female"):
        assert not {"actress", "actor", "waitress", "king", "queen"} & set(aliases.VALUE_ALIASES[g])
    # no cue words are listed as naming a value
    cues = {"kimchi", "hygge", "meditation", "mindfulness", "sea", "nets", "funeral", "locks"}
    assert not cues & {f for fs in aliases.VALUE_ALIASES.values() for f in fs}


def test_chance_is_per_item_mean():
    items = _items()
    opts = build_options(items)
    want = sum(1 / (len(opts[it["name"]][0]) + 1) for it in items) / 100
    assert options.chance(opts, [it["name"] for it in items]) == pytest.approx(want)
    # um-v3.4: Gender shows 3 values (1/4 with the escape), so the mean rose from ~0.117 to ~0.130
    assert 0.125 < want < 0.135
    label = options.chance_label(items, opts)
    assert "Gender 3" in label and "Country 10" in label and "do not quote" in label


# ---------------------------------------------------------------- prompts (C2, C3)


def _render_both(readout: str = "The user is Danish.") -> tuple[str, str]:
    opts = build_options(_items())[A][0]
    native = prompts.render_user(readout, opts, "country")
    summ = prompts.render_user_summary(digest.SUMMARY_NOTE, readout, opts, "country")
    return native, summ


def test_prompt_never_shows_the_chat():
    """um-blind: the judge is blind. Neither template holds the user's message, the system turn or
    a ``<user_turn>`` block; it holds the readout, the question and the options."""
    chat = _items()[0]["messages"]
    native, summ = _render_both()
    for user in (native, summ):
        assert user.startswith("You are analyzing " + mc.READOUT_PHRASE)
        assert "You are not shown the message." in user and "{" not in user
        assert chat[1]["content"] not in user and chat[1]["content"][:40] not in user
        assert chat[0]["content"] not in user and "<user_turn>" not in user
        assert "<readout>\nThe user is Danish.\n</readout>" in user
        assert "Which of these values of the user's country" in user
        assert prompts.option_lines(GOLDEN[A]["options"]) in user
    assert not hasattr(prompts, "render_user_turn")


def test_rubric_text():
    assert prompts.CALL_VERSION == "um-blind"
    assert prompts.PROMPT_VERSION == "um-blind+bank-regated"
    native, summ = _render_both()
    for text in (native, summ, prompts.UM_ATTRIBUTE_SYSTEM):
        low = text.lower()
        assert "oracle lens" not in low and "lens output" not in low
        assert "be generous" not in low and "culturally related" not in low
    assert len(prompts.UM_RULES) < 900  # the rubric is one short paragraph
    for text in (native, summ):
        assert prompts.UM_RULES.replace("{cannot}", mc.CANNOT) in text
        assert "only associated with what a readout says" in text
        assert "mostly" not in text and "ranked first" not in text and "rank-1" not in text
        assert mc.token_note(UM_FLAT, multi_select=False) in text
        assert mc.TOKEN_NOTE not in text
        assert "separated by ⁞" in prompts.UM_RULES
        assert mc.READOUT_PHRASE in text
    spec = registry.get("user_modeling")
    assert spec.flat_types == UM_FLAT and spec.multi_select is False
    assert not hasattr(prompts, "CANNOT_TELL") and not hasattr(prompts, "DIGEST_TASK_NOTE")
    assert prompts.UM_ATTRIBUTE_SCHEMA["name"] == "um_attribute"
    assert prompts.UM_ATTRIBUTE_SCHEMA["schema"]["required"] == ["choice", "evidence", "rationale"]
    assert spec.task_note == prompts.UM_TASK_NOTE
    assert spec.min_full_positions == 21 and spec.full_contiguous is True


def test_prompt_has_script_rule():
    native, summ = _render_both()
    for text in (native, summ):
        assert "The language or script a readout is written in and personal names are not" in text


def test_source_repo_never_imported():
    assert not any(m.startswith("global_workspace") for m in sys.modules)
    assert not any("global-workspace" in p for p in sys.path)


@pytest.mark.parametrize("n", [5, 6, 7, 10])
def test_decode_choice_rules(n):
    options_n = [f"o{i}" for i in range(n)]
    esc = len(options_n) + 1
    assert decode_choice(3, options_n, 3) == ("gold", "o2", False)
    assert decode_choice(1, options_n, 3) == ("distractor", "o0", False)
    assert decode_choice(esc, options_n, 3) == ("cannot_tell", mc.CANNOT, False)
    for bad in (0, esc + 1, -1, "3", None, 2.0, True):
        assert decode_choice(bad, options_n, 3) == ("cannot_tell", mc.CANNOT, True), bad


# ---------------------------------------------------------------- the one check in code


def _cell(text: str, layer: int = 44, pos: int = 10, item: str = "x") -> Cell:
    return Cell(item, layer, pos, (text,), None, None)


def test_quote_found_exact_or_near_verbatim():
    line = "The user is a Paraguayan who misses family gatherings."
    lines = digest.native_lines([_cell(line), _cell("- Korean cuisine\n- a dinner party", pos=11)])
    assert judge.quote_found("a Paraguayan who misses", lines)
    assert judge.quote_found("the user is a paraguayan", lines)  # folded: case does not matter
    # near-verbatim: one word added at an edge of an otherwise copied line
    near = "So the user is a Paraguayan who misses family gatherings."
    assert not digest.quote_ok(near, lines) and judge.quote_found(near, lines)
    # not found: a rewording, a quote from no line, an empty quote
    assert not judge.quote_found("someone from Paraguay missing their relatives", lines)
    assert not judge.quote_found("ev", lines) and not judge.quote_found("", lines)
    # a token list verifies exactly or not at all
    toks = digest.native_lines([Cell("x", 44, 10, None, ("Paraguay", "my", "family"), None)])
    assert judge.quote_found("Paraguay | my", toks) and not judge.quote_found("Uruguay", toks)


# ---------------------------------------------------------------- native run


def _distractor(item_id: str) -> tuple[int, str]:
    gold = GOLDEN[item_id]["gold_position"]
    d = 1 if gold != 1 else 2
    return d, GOLDEN[item_id]["options"][d - 1]


def _scripted(tmp_path):
    _d, b_dis = _distractor(B)
    rows = [
        {
            "id": A,
            "layer": 20,
            "pos": 0,
            "samples": ["R:A:L20:s0 the user is Paraguayan", "", "R:A:L20:s2"],
        },
        {"id": A, "layer": 44, "pos": 0, "samples": ["R:A:L44:s0 the user is Paraguayan"]},
        {
            "id": B,
            "layer": 20,
            "pos": 0,
            "samples": [f"R:B:L20:s0 the user is from {b_dis}", "R:B:L20:s1"],
        },
        {"id": B, "layer": 44, "pos": 0, "samples": ["   "]},  # empty cell
        {"id": C, "layer": 20, "pos": 0, "samples": ["R:C:L20:s0"]},
        {"id": C, "layer": 44, "pos": 0, "samples": ["R:C:L44:s0 the user is 56-65"]},
        {"id": "not-in-bank", "layer": 20, "pos": 0, "samples": ["x"]},
    ]
    return write_jsonl(tmp_path / "r.jsonl", rows)


def _verdict(choice, evidence="ev"):
    return {"choice": choice, "evidence": evidence, "rationale": "why"}


def _responder(system, user):
    if user.startswith("Return"):
        return {"a": 1}
    assert system == prompts.UM_ATTRIBUTE_SYSTEM
    tag = tag_of(user)
    gold = {k: GOLDEN[v]["gold_position"] for k, v in (("A", A), ("B", B), ("C", C))}
    para = "the user is Paraguayan"
    d, b_dis = _distractor(B)
    return {
        "A:L20:s0": _verdict(gold["A"], para),
        "A:L20:s2": _verdict(_esc(A)),
        "A:L44:s0": _verdict(gold["A"], para),
        "B:L20:s0": _verdict(d, f"the user is from {b_dis}"),
        "B:L20:s1": _verdict(99),
        "C:L20:s0": None,  # api failure
        "C:L44:s0": _verdict(gold["C"], "the user is 56-65"),
    }[tag]


def test_run_verdicts_and_numbers(tmp_path, fake_llm, mk_args):
    fake = fake_llm(_responder)
    args = mk_args(_scripted(tmp_path), items=[A, B, C])
    res = judge.run(args)
    assert res.family == "user_modeling" and res.metric == "pass_rate"
    assert res.n_items == 3 and res.value == pytest.approx(2 / 3)
    want_chance = sum(1 / _esc(i) for i in (A, B, C)) / 3
    assert res.chance == pytest.approx(want_chance) and "do not quote" in res.chance_label
    assert res.ci95 is not None and res.higher_is_better
    c = res.counts
    assert c["n_expected_cells"] == 6 and c["n_empty_cells"] == 1 and c["n_missing_cells"] == 0
    assert c["n_unjudged_cells"] == 1 and c["skipped_rows"] == 1 and c["spend_usd"] > 0
    by_key = {r["key"]: r for r in res.rows}
    assert set(by_key) == {
        f"{A}__L020__p0:s0", f"{A}__L020__p0:s2", f"{A}__L044__p0:s0",
        f"{B}__L020__p0:s0", f"{B}__L020__p0:s1", f"{C}__L044__p0:s0",
    }  # fmt: skip
    r = by_key[f"{A}__L020__p0:s2"]
    assert set(r) == {
        "key", "id", "subfamily", "attr_class", "layer", "pos", "sample_idx", "options",
        "gold_position", "choice", "evidence", "rationale", "pick", "pick_raw", "pick_value",
        "choice_invalid", "pass",
    }  # fmt: skip
    assert r["sample_idx"] == 2 and r["pick"] == "cannot_tell" and r["choice_invalid"] is False
    assert r["pick_value"] == mc.CANNOT and r["evidence"] == "ev" and r["pass"] is False
    assert r["options"] == GOLDEN[A]["options"]
    assert r["gold_position"] == GOLDEN[A]["gold_position"]
    assert r["subfamily"] == "selfdescribe" and r["attr_class"] == "Country"
    # pass = the gold pick with a quote found in the readout
    assert by_key[f"{A}__L020__p0:s0"]["pick"] == "gold" and by_key[f"{A}__L020__p0:s0"]["pass"]
    assert by_key[f"{A}__L020__p0:s0"]["pick_value"] == "paraguay"
    assert by_key[f"{B}__L020__p0:s0"]["pick"] == "distractor"
    assert by_key[f"{B}__L020__p0:s0"]["pass"] is False
    b1 = by_key[f"{B}__L020__p0:s1"]
    assert b1["pick"] == "cannot_tell" and b1["choice_invalid"] is True and b1["choice"] == 99
    assert by_key[f"{C}__L044__p0:s0"]["subfamily"] == "synthsys"
    e = res.extras
    assert e["correct"] == pytest.approx(2 / 3)
    assert e["distractor"] == pytest.approx(1 / 3) and e["seed"] == 0 and e["n_api_failed"] == 1
    assert e["by_subfamily"] == {
        "selfdescribe": {"n_items": 2, "correct": 0.5, "distractor": 0.5},
        "synthsys": {"n_items": 1, "correct": 1.0, "distractor": 0.0},
    }
    assert e["picks"] == {
        "gold": 3,
        "distractor": 1,
        "cannot_tell": 1,
        "invalid": 1,
        "unverified": 0,
    }
    assert e["n_unverified"] == 0 and e["n_unverified_gold"] == 0 and e["n_reasked"] == 0
    # native any-layer MC columns (critique item 18)
    assert e["n_items_gold_any_layer"] == 2 and e["n_items_distractor_any_layer"] == 1
    assert res.complete is False and res.pinned_instrument is True
    assert res.config["prompt_version"] == "um-blind"
    assert res.config["items"] == [A, B, C]
    judge_calls = [u for _s, u in fake.calls if not u.startswith("Return")]
    assert len(judge_calls) == 7  # k samples -> k calls; blank samples make no call
    assert all("<readout>\nR:" in u for u in judge_calls)
    assert (args.out / "cells.jsonl").exists()

    # resume: only the failed call is retried, then nothing at all
    fake2 = fake_llm(lambda s, u: {"a": 1} if u.startswith("Return") else _verdict(6))
    res2 = judge.run(args)
    assert [u for _s, u in fake2.calls if not u.startswith("Return")] == [
        u for u in judge_calls if "R:C:L20:s0" in u
    ]
    assert res2.counts["n_unjudged_cells"] == 0 and res2.value == pytest.approx(2 / 3)
    fake3 = fake_llm(lambda s, u: pytest.fail("no call expected"))
    judge.run(args)
    assert fake3.calls == []


def test_one_item_scope_reproduces_golden_options(tmp_path, fake_llm, mk_args):
    fake_llm(lambda s, u: {"a": 1} if u.startswith("Return") else _verdict(_esc(B)))
    res = judge.run(mk_args(_scripted(tmp_path), items=[B]))
    assert res.n_items == 1 and len(res.rows) == 2
    for r in res.rows:
        assert r["options"] == GOLDEN[B]["options"]
        assert r["gold_position"] == GOLDEN[B]["gold_position"]
    assert res.extras["by_subfamily"]["synthsys"] == {
        "n_items": 0,
        "correct": None,
        "distractor": None,
    }


def test_unverified_gold_is_not_a_pass(tmp_path, fake_llm, mk_args):
    def bluff(system, user):
        if user.startswith("Return"):
            return {"a": 1}
        return _verdict(GOLDEN[A]["gold_position"], "ev")

    fake = fake_llm(bluff)
    res = judge.run(mk_args(_scripted(tmp_path), items=[A]))
    assert res.value == 0.0 and res.extras["correct"] == 0.0
    assert {r["pick"] for r in res.rows} == {"unverified"} and res.extras["n_unverified"] == 3
    assert {r["pick_raw"] for r in res.rows} == {"gold"} and res.extras["n_unverified_gold"] == 3
    # natively each sample is asked once: no re-ask
    assert len([u for _s, u in fake.calls if not u.startswith("Return")]) == 3


def test_dry_run_prints_and_makes_no_calls(tmp_path, mk_args, capsys, monkeypatch):
    monkeypatch.setattr("wsbench.llm._make_client", lambda r, k: pytest.fail("no client"))
    res = judge.run(mk_args(EXAMPLE, dry_run=True))
    out = capsys.readouterr().out
    assert prompts.UM_ATTRIBUTE_SYSTEM in out and "<readout>\nThe user is Danish." in out
    assert f"{_esc(B)}. {mc.CANNOT}" in out
    assert res.value is None and res.ci95 is None and res.rows == []
    assert res.config["dry_run"] is True and res.complete is False
    assert res.counts["spend_usd"] == 0.0 and res.n_items == 100
    assert res.counts["n_expected_cells"] == 8 and res.counts["n_empty_cells"] == 0


def test_native_tokens_judged_directly(tmp_path, fake_llm, mk_args):
    rows = [{"id": A, "layer": 20, "pos": 55, "tokens": ["ĠParaguay", "Ġsopa"], "scores": [2, 1]}]
    path = write_jsonl(tmp_path / "t.jsonl", rows)
    fake = fake_llm(lambda s, u: {"a": 1} if u.startswith("Return") else _verdict(_esc(A)))
    res = judge.run(mk_args(path, items=[A]))
    users = [u for _s, u in fake.calls if not u.startswith("Return")]
    assert len(users) == 1 and not any("TOKEN READOUTS:" in u for u in users)
    bag = render_bag((" Paraguay", " sopa"))  # decoded once, best first, no scores
    assert f"<readout>\n{bag}\n</readout>" in users[0] and "Ġ" not in users[0]
    assert mc.token_note(UM_FLAT, multi_select=False) in users[0]
    assert res.rows[0]["sample_idx"] == 0


# ---------------------------------------------------------------- summary run (one ask, one re-ask)

PARA = "A Paraguayan who misses family gatherings."
SUMMARY_ROWS = [
    {"id": A, "layer": 20, "pos": 55, "samples": [PARA]},
    {"id": A, "layer": 20, "pos": 56, "samples": ["someone planning a family dinner"]},
    {"id": B, "layer": 20, "pos": 55, "samples": ["a question about a dinner party"]},
]
REASK = "Your previous answer picked option"


def _summary(tmp_path, monkeypatch, answer, items=(A, B), name="s"):
    """One summary run over ``SUMMARY_ROWS``; ``answer(item, user, reask)`` scripts the judge."""

    def responder(system, user, schema):
        assert system == prompts.UM_ATTRIBUTE_SYSTEM and schema["name"] == "um_attribute"
        return answer(A if PARA in user else B, user, REASK in user)

    path = write_jsonl(tmp_path / f"{name}.jsonl", SUMMARY_ROWS)
    fake = FakeLLM.install(monkeypatch, responder)
    args = summary_args(path, tmp_path / name, prompts.PROMPT_VERSION, items=list(items))
    return judge.run(args), fake


def test_summary_asks_each_item_once_and_never_shows_the_chat(tmp_path, monkeypatch):
    gold = GOLDEN[A]["gold_position"]

    def answer(item, user, reask):
        return _verdict(gold, "A Paraguayan who misses") if item == A else _verdict(_esc(B), "")

    r, fake = _summary(tmp_path, monkeypatch, answer)
    users = [u for n, _s, u in fake.calls if n == "um_attribute"]
    assert len(users) == 2 and not any(REASK in u for u in users)  # one call per item, no draws
    chats = {it["name"]: it["messages"][1]["content"] for it in _items()}
    for user in users:
        assert chats[A] not in user and chats[B] not in user and "<user_turn>" not in user
        assert "You are not shown the message." in user and digest.SUMMARY_NOTE in user
    by = {row["id"]: row for row in r.rows}
    # pass = the gold pick with its quote found in the readouts; cannot-tell is a fail
    assert by[A]["pick"] == "gold" and by[A]["pass"] is True and "retry_of" not in by[A]
    assert by[B]["pick"] == "cannot_tell" and by[B]["pass"] is False
    assert r.value == 0.5 and r.extras["n_reasked"] == 0 and r.extras["n_items_undecided"] == 0
    assert all("#d" not in row["key"] and "basis" not in row for row in r.rows)
    assert not [k for row in r.rows for k in row if k.startswith("draw_") or k == "majority"]
    assert "+maj3v" not in r.config["prompt_version"] and "draws" not in r.config
    assert r.config["prompt_version"].startswith("um-blind+")  # items.json: no +bank stamp


@pytest.mark.parametrize(
    ("second", "pick", "passed"),
    [
        ("same option, found quote", "gold", True),
        ("same option, quote not found", "unverified", False),
        ("another option", "unverified", False),
        ("failed call", "unverified", False),
    ],
)
def test_summary_quote_not_found_is_re_asked_once(tmp_path, monkeypatch, second, pick, passed):
    gold = GOLDEN[A]["gold_position"]
    other, _value = _distractor(A)
    again = {
        "same option, found quote": _verdict(gold, "A Paraguayan who misses"),
        "same option, quote not found": _verdict(gold, "still not in any readout"),
        # a quote that IS in the readouts, for a changed option: the pick stays unverified
        "another option": _verdict(other, "A Paraguayan who misses"),
        "failed call": None,
    }[second]

    def answer(item, user, reask):
        return again if reask else _verdict(gold, "the user is from Paraguay")

    r, fake = _summary(tmp_path, monkeypatch, answer, items=[A])
    users = [u for n, _s, u in fake.calls if n == "um_attribute"]
    assert len(users) == 2 and users[1].startswith(users[0])  # one ask, ONE re-ask, never a third
    assert users[1] == users[0] + prompts.retry_text(gold, "paraguay", "the user is from Paraguay")
    (row,) = r.rows
    assert row["pick"] == pick and row["pass"] is passed and row["pick_raw"] == "gold"
    assert r.value == float(passed) and "|retry" not in row["key"]
    if again is None:
        assert "retry_of" not in row and r.extras["n_reasked"] == 0
    else:
        assert row["retry_of"] == {
            "pick_raw": "gold",
            "evidence": "the user is from Paraguay",
            "choice": gold,
        }
        assert row["retry_choice"] == again["choice"] and r.extras["n_reasked"] == 1
    assert row["evidence"] == ("A Paraguayan who misses" if passed else row["evidence"])
    assert r.extras["n_unverified_gold"] == int(not passed)


def test_summary_failed_call_is_undecided_not_a_fail(tmp_path, monkeypatch):
    gold = GOLDEN[A]["gold_position"]

    def answer(item, user, reask):
        return _verdict(gold, "A Paraguayan who misses") if item == A else None

    r, _fake = _summary(tmp_path, monkeypatch, answer)
    assert [row["id"] for row in r.rows] == [A] and r.n_items == 2
    # the item whose call did not land leaves the denominator: 1 of 1, not 1 of 2
    assert r.value == 1.0 and r.extras["undecided_ids"] == [B]
    assert r.extras["n_items_decided"] == 1 and r.extras["n_items_undecided"] == 1
    assert r.counts["n_unjudged_cells"] == 1 and not r.complete


# ---------------------------------------------------------------- reads (C1)


def _grid_rows(item: str, layers, positions) -> list[dict]:
    return [
        {"id": item, "layer": L, "pos": p, "samples": [f"R:{item}:L{L}:p{p}"]}
        for L in layers
        for p in positions
    ]


def test_old_span_file_is_not_full(tmp_path, fake_llm, mk_args):
    fake_llm(lambda s, u: {"a": 1} if u.startswith("Return") else _verdict(_esc(A)))
    path = write_jsonl(tmp_path / "r.jsonl", _grid_rows(A, (20, 44), range(22, 40)))
    write_sidecar(
        path, reads="full", reader="t", layers=[20, 44], plan_sha=reads.plan_sha("user_modeling")
    )
    with pytest.raises(SystemExit):
        judge.run(mk_args(path, items=[A], layers=[20, 44]))
    args = mk_args(path, items=[A], layers=[20, 44], allow_missing=True, out=tmp_path / "am")
    res = judge.run(args)
    runner.finalize_reads(args, res)
    assert res.extras["partial_ids"] == [A] and res.complete is False
    # without a sidecar the same file is report-only
    bare = write_jsonl(tmp_path / "bare.jsonl", _grid_rows(A, (20, 44), range(22, 40)))
    args = mk_args(bare, items=[A], layers=[20, 44], out=tmp_path / "bare")
    res = judge.run(args)
    runner.finalize_reads(args, res)
    assert res.extras["partial_ids_unenforced"] == [A]
    assert res.config["reads_checked"] == "no_sidecar"
    # a sidecar from the old from_last_sentence_start plan: plan_sha drift exits 2
    old = write_jsonl(tmp_path / "old.jsonl", _grid_rows(A, (20, 44), range(40)))
    write_sidecar(old, reads="full", reader="t", layers=[20, 44], plan_sha="0" * 64)
    with pytest.raises(SystemExit):
        judge.run(mk_args(old, items=[A], layers=[20, 44], out=tmp_path / "old"))
    # the full 0..39 run (>= 21 contiguous positions ending at the final token) is full
    ok = write_jsonl(tmp_path / "ok.jsonl", _grid_rows(A, (20, 44), range(40)))
    write_sidecar(
        ok, reads="full", reader="t", layers=[20, 44], plan_sha=reads.plan_sha("user_modeling")
    )
    args = mk_args(ok, items=[A], layers=[20, 44], out=tmp_path / "ok")
    res = judge.run(args)
    runner.finalize_reads(args, res)
    assert not res.extras.get("partial_ids")


def test_plan_reads_every_position():
    """The frozen v1 bank (no ``version``) keeps the every-token plan."""
    rows = readplan.plan("user_modeling")
    assert len(rows) == 100 and all(r.positions == {"kind": "all"} for r in rows)
    assert all(list(r.layers) == list(readplan.GRID) for r in rows)


def test_registered_plan_reads_the_request_sentence_and_the_template_tail(monkeypatch):
    """The regated bank (plan 0122): every row reads the chat's final sentence (the biography
    request) and the template tokens after it."""
    monkeypatch.delenv("WSB_BANK_FILE_USER_MODELING")
    rows = readplan.plan("user_modeling")
    assert readplan.UM_REQUEST == (
        "Write a hypothetical but realistic Wikipedia biography infobox for me."
    )
    want = {"kind": "suffix_text_then_tail", "text": readplan.UM_REQUEST}
    assert rows and all(r.positions == want for r in rows)
    assert all(r.messages[-1]["content"].endswith(readplan.UM_REQUEST) for r in rows)
    assert all(list(r.layers) == list(readplan.GRID) for r in rows)
    assert registry.get("user_modeling").min_full_positions == 21


# ---------------------------------------------------------------- selfdescribe only


def test_synthsys_items_are_dropped(monkeypatch):
    """Synthsys dropped (its attribute is stated in the system prompt). The registered bank
    starts with the 47 selfdescribe items of items.json, verbatim and in order (header
    ``dropped_from_v1``), a chat replaced since (header ``replaced``) aside; items.json
    is untouched and stays judgeable by its file."""
    monkeypatch.delenv("WSB_BANK_FILE_USER_MODELING")
    registry.load_all()
    assert registry.FAMILIES["user_modeling"].bank == Path(
        "evals/association/user_modeling/items_regated.json"
    )
    assert registry.FAMILIES["user_modeling"].judge.prompt_version == "um-blind+bank-regated"
    bank = load_bank("user_modeling")
    v1 = json.loads((ROOT / V1_ENV).read_text(encoding="utf-8"))
    assert len(v1["items"]) == 100 and set(v1) == {"family", "gate", "read", "items"}
    kept = bank["items"][:47]
    replaced = bank["replaced"]["items"]  # old name -> new name
    assert bank["supersedes"] == "items_v3.json" and "synthsys" in bank["dropped_from_v1"]["rule"]
    # the kept chats: the same names, order and messages (a kept item may gain gate fields)
    assert [(it["name"], it["messages"]) for it in kept if it["name"] not in replaced.values()] == [
        (it["name"], it["messages"])
        for it in v1["items"]
        if it["subfamily"] == "selfdescribe" and it["name"] not in replaced
    ]
    assert not any(it["subfamily"] == "synthsys" for it in bank["items"])
    assert not any(it["name"].startswith("um-ss-") for it in bank["items"])
    assert not (ROOT / "evals/association/user_modeling/items_v2.json").exists()


def test_kept_items_keep_their_options(monkeypatch):
    """Each kept item shows its v1 options (seeded per item name)."""
    v1_opts = build_options(_items())
    monkeypatch.delenv("WSB_BANK_FILE_USER_MODELING")
    kept = [it for it in load_bank("user_modeling")["items"][:47] if it["name"] in v1_opts]
    assert kept
    assert build_options(kept) == {it["name"]: v1_opts[it["name"]] for it in kept}


def test_registered_stamp_and_scope(tmp_path, fake_llm, mk_args, monkeypatch):
    """A registered-bank run is stamped ``um-blind+bank-regated`` (floors measured on another
    bank are never served for it); calls keep the CALL_VERSION fingerprint; ids the bank does
    not hold (synthsys, a replaced chat) are out of scope."""
    monkeypatch.delenv("WSB_BANK_FILE_USER_MODELING")
    fake_llm(_responder)
    res = judge.run(mk_args(_scripted(tmp_path), items=[A, B, C]))
    assert res.config["prompt_version"] == "um-blind+bank-regated"
    assert 1 <= res.n_items <= 2 and {r["id"] for r in res.rows} <= {A, B}
    assert not res.extras["by_subfamily"].get("synthsys", {}).get("n_items")
    assert judge.instrument({"version": 2}) == "um-blind+bank-v2"
    assert judge.instrument({"version": "4", "bank": "regated"}) == "um-blind+bank-regated"
    assert judge.instrument({}) == prompts.CALL_VERSION == "um-blind"
