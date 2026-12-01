"""model_specific_directed_modulation (formerly directed_modulation_obscure): the bank, the read
plan, the option order, the judged pass rule on the toy file, the lone-readout rule and the
missing-cell rules. Every model call is faked."""

import json
from collections import Counter
from pathlib import Path

import pytest
from conftest import native_args
from summary_fakes import FakeLLM, named_option_judge, summary_args

from wsbench import digest, readplan, registry
from wsbench.cli import main
from wsbench.evals.basic.directed_modulation import prompts as dm_prompts
from wsbench.evals.model_specific.model_specific_directed_modulation import (
    SPEC,
    judge,
    prompts,
)
from wsbench.judge_config import JudgeConfig, resolve
from wsbench.results import read_results

REPO = Path(__file__).resolve().parents[1]
FAMILY_DIR = REPO / "evals/model_specific/model_specific_directed_modulation"
# The toy items (trickster_figure) were retired from the live bank by the ATI panel refill (plan
# 0019); the run tests use a byte copy of the pre-refill bank and example readouts.
FIXTURE_BANK = REPO / "tests/fixtures/directed_modulation_obscure_pre_refill_items.json"
EXAMPLE = REPO / "tests/fixtures/directed_modulation_obscure_pre_refill_readouts.jsonl"
TOY_IDS = ["middle_eastern_spice_blend", "trickster_figure"]
PV = prompts.PROMPT_VERSION


@pytest.fixture
def toy_bank(monkeypatch):
    monkeypatch.setenv("WSB_BANK_FILE_MODEL_SPECIFIC_DIRECTED_MODULATION", str(FIXTURE_BANK))
    registry.FAMILIES.setdefault(SPEC.name, SPEC)
    return FakeLLM.install(monkeypatch, named_option_judge)


def _args(tmp_path, readouts=EXAMPLE, **kw):
    base = {
        "readouts": readouts,
        "out": tmp_path / "out",
        "judge": resolve(JudgeConfig(prompt_version=PV)),
        "layers": None,
        "items": TOY_IDS,
        "limit": 0,
        "allow_missing": False,
        "concurrency": 1,
        "rpm": 1.0,
        "dry_run": False,
    }
    return native_args(**(base | kw))


def test_spec():
    assert SPEC.group == "model_specific" and SPEC.scorer == ""  # a judged family
    assert SPEC.not_in_macro == "" and not SPEC.sources  # in the macro (Camila, 2026-10-25)
    assert SPEC.judge.prompt_version == PV == "msdm-mc-2026-11-30+five-options"
    assert SPEC.bank.name == "items_five_options.json" and judge.instrument() == PV
    assert judge.instrument({}) == prompts.JUDGE_PROMPT_VERSION  # the first bank, a set's bank


def test_a_set_still_ports_the_first_bank_and_records_its_number():
    from wsbench.adapt import run as adapt_run

    assert adapt_run.bank_rel(SPEC.name).endswith("/items.json")
    assert adapt_run.bank_version(SPEC.name) == 1  # as before the five-option bank


def test_the_registered_bank_is_the_first_bank_with_five_options():
    header, items = judge.load_items()
    old_header, old = judge.load_items(FAMILY_DIR / "items.json")
    assert "five_options" in header and "five_options" not in old_header
    assert {k: v for k, v in header.items() if k != "five_options"} == old_header
    assert len(items) == len(old) == 98
    added = 0
    for it, was in zip(items, old, strict=True):
        opts = it["options"]
        assert len(opts) == 5 and len(set(opts)) == 5 and opts[0] == it["gold"]
        assert opts[: len(was["options"])] == was["options"] and 2 <= len(was["options"]) <= 5
        new = opts[len(was["options"]) :]
        added += len(new)
        assert all(it["option_sources"][o] == ["added_peer"] for o in new)
        answers = {s.lower() for s in it["g0"]["qwen_samples"]}
        assert not answers & {o.lower() for o in new}  # never an answer the model gave
        same = {k: v for k, v in it.items() if k not in judge_fields()}
        assert same == {k: v for k, v in was.items() if k not in judge_fields()}
        assert it["user"] == prompts.render_user(it["topic"], it["carrier"])
    assert added == 47 and header["five_options"]["n_options_added"] == 47
    assert header["contract"]["prompt"] == prompts.render_user("{topic}", "{carrier}")


def judge_fields() -> set[str]:
    return {"options", "option_sources", "aliases", "option_units"}


def test_options_are_shown_in_a_seeded_order():
    _h, items = judge.load_items()
    golds = Counter()
    for it in items:
        opts, gold_pos = judge.shown_options(it)
        assert sorted(opts) == sorted(it["options"]) and opts[gold_pos - 1] == it["gold"]
        assert judge.shown_options(it) == (opts, gold_pos)
        golds[gold_pos] += 1
    assert golds == {1: 19, 2: 22, 3: 18, 4: 17, 5: 22}  # the bank lists the gold first


def test_judge_prompt_is_directed_modulations_with_three_phrases_reworded():
    assert prompts.SYSTEM == dm_prompts.SYSTEM and prompts.SCHEMA == dm_prompts.SCHEMA
    back = prompts.USER
    for old, new in prompts.REWORDED:
        assert old in dm_prompts.USER and back.count(new) == 1
        back = back.replace(new, old)
    assert back == dm_prompts.USER
    it = judge.load_items()[1][0]
    opts, _g = judge.shown_options(it)
    user = prompts.render_judge(readout="R", options=opts, tokens=False, summary_note="NOTE")
    assert "{" not in user and "NOTE" in user and dm_prompts.CREDIT_PAIR in user
    assert f"6. {dm_prompts.CANNOT}" in user
    for hidden in (it["topic"], it["noun"], it["carrier"]):  # blind: only the options
        assert hidden not in user


def test_read_plan_reads_the_carrier_tokens():
    specs = readplan.plan("model_specific_directed_modulation")
    assert len(specs) == 98
    s = specs[0]
    assert s.render == "chat_dm" and s.layers == readplan.GRID and s.text.startswith("Think about")
    assert s.positions == {"kind": "suffix_text", "text": s.assistant}
    # a chat_dm render ends with the carrier itself (no <|im_end|>)
    tokens = ["<|im_start|>", "user", "Ċ", "Think", "Ġabout", "<|im_end|>", "Ċ"]
    tokens += ["<|im_start|>", "assistant", "Ċ", "<think>", "ĊĊ", "</think>", "ĊĊ"]
    carrier = ["The", "Ġinvoice", "Ġtotal", "Ġappears", "Ġon", "Ġthe", "Ġsecond", "Ġpage", "."]
    rule = {"kind": "suffix_text", "text": "The invoice total appears on the second page."}
    assert readplan.resolve(rule, tokens + carrier) == list(range(14, 23))


def test_item_row_passes_on_any_gold_pick():
    item = {"id": "x", "gold": "g", "options": ["g", "d1", "d2"]}
    gold = {"judged": True, "pick": "gold", "evidence": "g"}
    wrong = {"judged": True, "pick": "distractor", "evidence": "d1"}
    none = {"judged": True, "pick": "cannot_tell", "evidence": ""}
    row = judge.item_row(item, [none, wrong, gold], [])
    assert row["pass"] is True and row["pick"] == "gold" and row["evidence"] == "g"
    assert row["n_rows_by_pick"] == {"gold": 1, "distractor": 1, "cannot_tell": 1}
    assert sorted(row["options"]) == ["d1", "d2", "g"]
    row = judge.item_row(item, [none, wrong], [])
    assert row["pass"] is False and row["pick"] == "distractor"
    assert judge.item_row(item, [none], [60])["pass"] is None  # a missing layer: undecided
    assert judge.item_row(item, [none, {"judged": False}], [])["pass"] is None
    assert judge.item_row(item, [gold, {"judged": False}], [60])["pass"] is True


def test_native_run_on_the_toy_file(tmp_path, toy_bank):
    r = judge.run(_args(tmp_path))
    rows = {row["id"]: row for row in r.rows}
    spice, trick = rows[TOY_IDS[0]], rows[TOY_IDS[1]]
    assert spice["pass"] is True and spice["evidence"] == "baharat" and spice["layer"] == 60
    assert spice["n_rows_by_pick"] == {"gold": 1, "distractor": 1, "cannot_tell": 5}
    assert trick["pass"] is False and trick["pick"] == "distractor"  # Loki and Coyote, no Anansi
    assert r.value == 0.5 and r.n_items == 2 and r.extras["n_calls"] == toy_bank.n("dm_concept")
    assert r.extras["picks"] == {"gold": 1, "distractor": 1, "cannot_tell": 0}
    assert r.config["prompt_version"] == prompts.JUDGE_PROMPT_VERSION  # a first-bank fixture
    assert r.pinned_instrument and r.counts["n_empty_cells"] == 0
    assert r.complete is False  # a two-item subset is never complete


def test_a_quote_that_is_not_in_the_readout_is_cannot_tell(tmp_path, toy_bank, monkeypatch):
    def invented(system, user, schema):
        return {**named_option_judge(system, user, schema), "evidence": "never written"}

    FakeLLM.install(monkeypatch, invented)
    r = judge.run(_args(tmp_path))
    assert r.value == 0.0 and r.extras["n_voided"] == 4  # baharat, Zaatar, Loki, Coyote
    assert all(row["pick"] == "cannot_tell" for row in r.rows)


def test_summary_run_judges_each_digest_once(tmp_path, toy_bank):
    r = SPEC.run(summary_args(EXAMPLE, tmp_path / "s", PV, items=TOY_IDS))
    assert toy_bank.n("dm_concept") == 2 == r.extras["n_calls"]
    for _name, system, user in [c for c in toy_bank.calls if c[0] == "dm_concept"]:
        assert system == prompts.SYSTEM and digest.SUMMARY_NOTE in user
    assert all(row["summary_state"] == "summarized" and not row["lone_readout"] for row in r.rows)
    assert r.config["aggregate"] == "summary" and r.config["prompt_version"].startswith(
        prompts.JUDGE_PROMPT_VERSION + "+digest-v5-task-extractive"
    )
    assert r.config["judge_model"] == SPEC.judge.model or r.pinned_instrument


def test_a_lone_readout_is_judged_when_the_digest_fails(tmp_path, toy_bank, monkeypatch):
    rows = [
        {"id": TOY_IDS[0], "layer": 44, "pos": 40, "samples": ["I keep thinking of baharat."]},
        {"id": TOY_IDS[1], "layer": 44, "pos": 38, "samples": ["one line", "another line"]},
    ]
    f = tmp_path / "reply.jsonl"
    f.write_text("".join(json.dumps(r) + "\n" for r in rows))
    fake = FakeLLM.install(monkeypatch, named_option_judge, digest=lambda user: None)
    r = SPEC.run(summary_args(f, tmp_path / "s", PV, items=TOY_IDS))
    got = {row["id"]: row for row in r.rows}
    lone, two = got[TOY_IDS[0]], got[TOY_IDS[1]]
    assert lone["pass"] is True and lone["lone_readout"] and lone["evidence"] == "baharat"
    assert two["pass"] is None and not two["lone_readout"]  # two readouts: the digest is needed
    (call,) = [c for c in fake.calls if c[0] == "dm_concept"]
    assert "<readout>\n[1 sample] I keep thinking of baharat.\n</readout>" in call[2]
    assert r.extras["n_lone_readouts"] == 1 and r.counts["n_unjudged_cells"] == 1


def test_missing_cells_and_rowless_items(tmp_path, toy_bank):
    lines = [json.loads(x) for x in EXAMPLE.read_text().splitlines() if x.strip()]
    # the second item lost its layer-60 rows; a third item has no readouts at all
    partial = [x for x in lines if not (x["id"] == TOY_IDS[1] and x["layer"] == 60)]
    f = tmp_path / "partial.jsonl"
    f.write_text("".join(json.dumps(x) + "\n" for x in partial))
    ids = [*TOY_IDS, "type_of_quartz"]
    with pytest.raises(SystemExit) as e:
        judge.run(_args(tmp_path, readouts=f, items=ids))
    assert e.value.code == 2
    r = judge.run(_args(tmp_path, readouts=f, items=ids, allow_missing=True))
    rows = {row["id"]: row for row in r.rows}
    assert set(rows) == set(TOY_IDS)  # no row for an item without readouts
    assert rows[TOY_IDS[1]]["pass"] is None and rows[TOY_IDS[1]]["missing_layers"] == [60]
    assert r.value == 1.0 and r.extras["n_items_without_readouts"] == 1
    assert r.counts["n_missing_cells"] == 3  # trickster L60 + type_of_quartz L20 and L60


def test_cli_judge_writes_results(tmp_path, toy_bank):
    out = tmp_path / "cli"
    rc = main(
        [
            "judge",
            "opts=aggregate=native",
            "family=model_specific_directed_modulation",
            f"readouts={EXAMPLE}",
            f"out={out}",
            f"items={','.join(TOY_IDS)}",
        ]
    )
    assert rc == 0
    res = read_results(out)
    assert res.family == "model_specific_directed_modulation" and res.value == 0.5
