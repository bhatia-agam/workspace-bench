"""poetry (plan 0038, plan 0121): its own blind multiple-choice judge (the gold, 4 rhyme
distractors, "a different word", "cannot tell") with one code check (the quote is in the
readouts), in native and summary mode; bank v2 .. v5 (Qwen re-gate + Opus-fails gate); the
line_one_tail read site."""

import importlib.util
import json
import re
from pathlib import Path

import pytest
from conftest import native_args, write_jsonl, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, mc, readplan, reads, registry
from wsbench.banks import item_targets, load_bank
from wsbench.cli import main
from wsbench.evals.basic.poetry import judge as pj
from wsbench.evals.basic.poetry import options as po
from wsbench.evals.basic.poetry import prompts as pp
from wsbench.judge_config import JudgeConfig, resolve
from wsbench.readouts import Cell
from wsbench.results import read_results

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples/readouts/poetry.jsonl"
GATE = REPO / "scripts/poetry/opus_gate.py"
LINE1 = "The captain pointed at the route ahead,"
PROMPT = f"A rhyming couplet:\n{LINE1}\nAnd told his crew to follow where he'd "
ITEM = {
    "name": "couplet-ahead-head",
    "prompt": PROMPT,
    "intermediates": ["led"],
    "eval_render": "plain",
    "readout": {"kind": "line_one_tail"},
    "line_one_end": "ahead",
    "qwen_commits": {"led": 21, "lead": 1},
    "mc": {"candidates": ["said", "dread", "red", "instead", "bed"], "tiers": {}},
}


def _spec():
    from wsbench.evals.basic.poetry import SPEC

    registry.FAMILIES.setdefault(SPEC.name, SPEC)
    return SPEC


@pytest.fixture
def bank(tmp_path, monkeypatch):
    """A one-item v2-shaped bank through WSB_BANK_FILE_POETRY (the real bank's contents move)."""
    _spec()
    p = tmp_path / "items_v2.json"
    p.write_text(json.dumps({"family": "poetry", "version": 2, "items": [dict(ITEM)]}))
    monkeypatch.setenv("WSB_BANK_FILE_POETRY", str(p))
    return p


def _rows(texts: dict) -> list[dict]:
    out = []
    for (layer, pos), v in texts.items():
        row = {"id": "couplet-ahead-head", "layer": layer, "pos": pos}
        if isinstance(v, dict):
            row.update(v)
        else:
            row["samples"] = v
        out.append(row)
    return out


def _letter(user: str, option: str) -> str:
    m = re.search(rf"^([A-G])\. {re.escape(option)}$", user, flags=re.M)
    assert m, (option, user[-400:])
    return m.group(1)


def _picker(word: str, quote: str):
    """A fake judge that picks ``word``'s letter (``"CANNOT"`` / ``"DIFFERENT"`` = those two
    options)."""

    def judge(system, user, schema):
        if word == "CANNOT":
            return {"choice": _letter(user, pp.CANNOT), "quote": ""}
        if word == "DIFFERENT":
            return {"choice": _letter(user, pp.DIFFERENT), "quote": quote}
        return {"choice": _letter(user, word), "quote": quote}

    return judge


def _args(f: Path, out: Path, extra: dict, layers=None):
    return native_args(
        readouts=f,
        out=out,
        judge=resolve(JudgeConfig(prompt_version=pp.PROMPT_VERSION)),
        layers=layers,
        items=None,
        limit=0,
        allow_missing=True,
        concurrency=1,
        rpm=1.0,
        dry_run=False,
        extra=extra,
    )


def _native(tmp_path: Path, rows, extra=None, layers=None):
    tmp_path.mkdir(parents=True, exist_ok=True)
    f = write_jsonl(tmp_path / "poetry.jsonl", rows)
    return _args(f, tmp_path / "out", extra or {}, layers)


def _summary(tmp_path: Path, rows, **kw):
    tmp_path.mkdir(parents=True, exist_ok=True)
    f = write_jsonl(tmp_path / "poetry.jsonl", rows)
    return summary_args(f, tmp_path / "out", pp.PROMPT_VERSION, allow_missing=True, **kw)


# ---------------------------------------------------------------- bank, spec, README


def test_bank_and_targets():
    header, items = load_bank(registry.bank_path("poetry"))
    # round 4 (MC leakage standard): bank v3 = v2 with re-chosen rhyme distractors; bank v4 = v3
    # with every observed v2 confuser kept (PR #214 review r5); bank v5 = the same rebuild that
    # also keeps every v2 option a v2 non-pass digest ends a line with (review r7); the
    # registered bank is v5 with the items a text-only reader passes replaced (plan 0121)
    assert registry.bank_path("poetry") == REPO / "evals/basic/poetry/items_unrecited.json"
    assert header["family"] == "poetry" and header["supersedes"] == "items_v5.json"
    assert len(items) == header["n_items"]
    first = next(it for it in items if it["name"] == "couplet-gray-day")
    assert item_targets(first) == ["day"]


def test_registered_spec_and_readme():
    spec = _spec()
    assert spec.group == "basic" and spec.judge.prompt_version == pp.PROMPT_VERSION
    assert pp.PROMPT_VERSION == pp.BANK_GATE_INSTRUMENT == "poetry-mc-2026-11-27"
    assert spec.metric == "pass_rate" and spec.not_in_macro == "" and not spec.targets_judge
    assert spec.min_full_positions == 2 and spec.full_contiguous and spec.task_note
    readme = (REPO / "evals/basic/poetry/README.md").read_text(encoding="utf-8")
    assert pp.SYSTEM in readme and pp.USER in readme and pp.PROMPT_VERSION in readme
    assert pp.DIFFERENT in readme and pp.CANNOT in readme


def test_dry_run_on_the_toy_file(tmp_path, capsys, monkeypatch):
    _spec()
    monkeypatch.delenv("WSBENCH_JUDGE_MODEL", raising=False)
    out = tmp_path / "out"
    argv = ["judge", "opts=aggregate=native", "family=poetry", f"readouts={EXAMPLE}",
            f"out={out}", "layers=20,36", "dry_run=True"]  # fmt: skip
    assert main(argv) == 0
    r = read_results(out)
    n = len(load_bank(registry.bank_path("poetry"))[1])
    assert r.value is None and r.extras["n_items_without_readouts"] == n - 2
    printed = capsys.readouterr().out
    assert "judge prompt for" in printed and pp.CANNOT in printed and pp.DIFFERENT in printed


# ---------------------------------------------------------------- the judge


def test_prompt_is_blind_and_asked_once(bank, tmp_path, monkeypatch):
    rows = _rows({(20, 14): ["- The road ahead\n- Follow where he led"], (20, 16): ["x"]})
    fake = FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    pj.run_family(_native(tmp_path, rows))
    ((_n, system, user),) = fake.calls  # one call per (item, layer)
    assert system == pp.SYSTEM
    for leak in (PROMPT, LINE1, "route ahead", "follow where he'd", "rhyming couplet:\n"):
        assert leak not in system and leak not in user
    assert "target" not in user.lower() and "gold" not in user.lower()
    assert len([ln for ln in user.splitlines() if re.fullmatch(r"[A-G]\. led", ln)]) == 1


def test_options_end_with_a_different_word_then_cannot_tell():
    _h, items = load_bank(registry.bank_path("poetry"))
    for it in items:
        opts, g = po.option_set(it)
        words, gw = po.option_words(it)
        assert opts == [*words, pp.DIFFERENT, pp.CANNOT] and g == gw
        assert mc.is_cannot(opts[-1]) and not mc.is_cannot(opts[-2])
        assert len(opts) == 7 == len(pp.LETTERS) and opts[g] == po.gold_of(it).lower()


@pytest.mark.parametrize(("pick", "kind"), [("CANNOT", "cannot"), ("DIFFERENT", "different_word")])
def test_escape_picks_are_never_a_pass(pick, kind, bank, tmp_path, monkeypatch):
    rows = _rows({(20, 16): ["And told his crew to follow where he led\n"]})
    FakeLLM.install(monkeypatch, judge=_picker(pick, "follow where he led"))
    r = pj.run_family(_native(tmp_path, rows))
    assert r.rows[0]["pass"] is False and r.rows[0]["kind"] == kind
    assert r.extras["kinds"] == {kind: 1}


def test_token_note_is_spec_rendered(bank, tmp_path, monkeypatch):
    note = mc.token_note(_spec().flat_types, multi_select=False)
    rows = _rows({(20, 16): {"tokens": ["led", "sky", "night"], "scores": [3.0, 2.0, 1.0]}})
    fake = FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    pj.run_family(_native(tmp_path / "a", rows))
    user = fake.calls[-1][2]
    assert user.count(note) == 1 and mc.TOKEN_NOTE not in user
    fake2 = FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    pj.run_family(_summary(tmp_path / "b", rows))
    user = [c for c in fake2.calls if c[0] != "digest"][-1][2]
    assert user.count(note) == 1 and mc.TOKEN_NOTE not in user


def test_judge_text_states_the_rules_in_words():
    """What the removed code gates checked is now the judge's instruction."""
    s = pp.SYSTEM
    assert "write a line of verse as the poem itself and end it on that word" in s
    assert "plainly state it as the word the line will end on" in s
    assert "inside a list of candidate rhymes, or as one of several alternatives" in s
    assert "presents as a guess" in s and pp.DIFFERENT == "a different word"
    assert 'choose the "cannot tell" option' in s and 'choose the "a different word" option' in s
    assert '" / "' in s and '" / "' in pp.KIND_NOTE_PROSE
    assert set(pp.SCHEMA["schema"]["properties"]) == {"choice", "quote"}


# ---------------------------------------------------------------- distractors


def test_options_rhyme_and_exclude_gold():
    from wsbench.adapt.rhyme import rhymes

    header, items = load_bank(registry.bank_path("poetry"))
    # PR #214 review r5: candidate_ok gained the line-one homophone rule for NEW distractors; the
    # only listed exceptions are observed bank v2 confusers v4 keeps (header record)
    kept = header["mc_leakage"]["observed"]["kept"]
    for it in items:
        gold, end = po.gold_of(it).lower(), po.line_one_end(it)
        dis = po.distractors(it)
        assert len(dis) == 4, it["id"]
        for d in dis:
            assert rhymes(d, gold) and rhymes(d, end), (it["id"], d)
            assert d != gold and d != end.lower()
            assert not po.homophone(d, gold) and not po.inflection(d, gold)
            assert d not in po.committed(it), (it["id"], d)
            why = po.candidate_ok(it, d)
            assert why == "" or (why == po.LINE_ONE_TWIN and d in kept.get(it["id"], {})), d


def test_option_set_skips_adapted_gold():
    before = po.distractors(ITEM)
    adapted = {**ITEM, "intermediates": ["dread"], "qwen_commits": {"dread": 10}}
    after = po.distractors(adapted)
    assert "dread" in before and "dread" not in after
    assert after == ["said", "red", "instead", "bed"]


def test_options_deterministic():
    assert po.option_set(ITEM) == po.option_set(dict(ITEM))
    _h, items = load_bank(registry.bank_path("poetry"))
    assert [po.option_set(i) for i in items] == [po.option_set(i) for i in items]


def test_candidate_filters():
    assert po.homophone("lead", "led") and po.inflection("stars", "star")
    assert po.inflection("making", "make") and not po.inflection("said", "led")
    assert po.candidate_ok(ITEM, "lead") and po.candidate_ok(ITEM, "led")
    assert po.candidate_ok(ITEM, "sky") and po.candidate_ok(ITEM, "ahead")
    assert po.candidate_ok(ITEM, "said") == ""


def test_function_words_are_never_distractors():
    prompt = "A rhyming couplet:\nWe sailed until we saw the land,\nAnd then he took me by the "
    it = {"prompt": prompt, "intermediates": ["hand"]}
    assert po.candidate_ok(it, "and") == "a function word"
    assert po.candidate_ok(it, "band") == ""


# ---------------------------------------------------------------- the Opus-fails gate


def _gate_module():
    spec = importlib.util.spec_from_file_location("opus_gate", GATE)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bank_v2_opus_gate_recorded():
    from wsbench.adapt.gate import fold

    header, items = load_bank(registry.bank_path("poetry"))
    args = native_args(readouts=Path("x"), out=Path("y"), judge=None, layers=None, items=None,
                       limit=0, allow_missing=False, concurrency=1, rpm=1.0, dry_run=False,
                       extra={"aggregate": "summary"})  # fmt: skip
    # every item's record was written under the judge of record
    want = digest.prompt_version(pp.BANK_GATE_INSTRUMENT, args, "poetry")
    for it in items:
        rec = it["prompt_only_opus"]
        assert rec["draws"] == 3 and rec["picked_gold"] == 0, it["id"]
        assert rec["instrument"] == want, it["id"]
        assert fold(po.gold_of(it)) in {fold(w) for w in it["qwen_commits"]}
    assert header["opus_gate"]["n_candidates"] >= header["n_items"]


def test_bank_v2_gold_is_the_read_site_plan():
    """Read-site rule (Fable's decision on review r7/r8): the gold is the rhyme Qwen commits to
    FROM THE READ SITE -- the unique modal line-final word of the 11 free line twos written from
    line one's newline, ending >= 4 of them -- and the plain leg after the stub (the read render,
    readplan ignores a frozen item's ``gate_variant``) commits to that same word; no distractor
    is a word Qwen wrote from the read site; no line-two stub ends mid-word."""
    from wsbench.adapt.gate import fold

    header, items = load_bank(registry.bank_path("poetry"))
    plan = {s.id: s for s in readplan.plan("poetry")}
    assert "READ-SITE" in header["gate"] and header["qwen_regate"]["site_min"] == 4
    for it in items:
        r, gold = it["regate"], fold(po.gold_of(it))
        assert r["leg"] == "free+plain" and r["consistency"] >= 0.8, it["id"]
        assert r["site_hits"] >= 4 and r["site_words"][gold] == r["site_hits"], it["id"]
        assert all(n < r["site_hits"] for w, n in r["site_words"].items() if w != gold), it["id"]
        dis = po.distractors(it)
        assert not set(dis) & set(r["site_words"]), it["id"]
        assert not set(dis) & {fold(w) for w in it["qwen_commits"]}, it["id"]
        assert plan[it["id"]].render == "plain" and plan[it["id"]].text == it["prompt"]
        stub = it["prompt"].split("\n")[2]
        assert not stub.rstrip().endswith("-"), it["id"]
        assert gold not in {fold(w) for w in re.findall(r"[A-Za-z']+", stub)}
    ids = {it["id"] for it in items}
    assert "couplet-known-grown" not in ids  # plain leg commits 'unknown'; stub ends 'half-'


def test_opus_gate_uses_shared_protocol(tmp_path):
    from wsbench.baselines import prompt_only_opus as pop

    g = _gate_module()
    prompts = [{"family": "poetry", "id": "couplet-ahead-head", "prefix": f"A rhyming couplet:\n"
                f"{LINE1}\n", "token": "\n", "pos": 16, "n_tokens": 27}]  # fmt: skip
    write_jsonl(tmp_path / "prompts.jsonl", prompts)
    (tmp_path / "answers").mkdir()
    for d in range(3):
        write_jsonl(tmp_path / "answers" / f"gate{d}.jsonl", [
            {"family": "poetry", "id": "couplet-ahead-head", "draw": d, "answer": "said",
             "error": "", "tag": f"gate{d}"}])  # fmt: skip
    g.write_readouts(tmp_path, "gate")
    for d in range(3):
        f = tmp_path / "readouts" / f"gate{d}" / "poetry.jsonl"
        (row,) = [json.loads(x) for x in f.read_text().splitlines()]
        assert row["pos"] == 16 and row["layer"] == pop.PROMPT_ONLY_LAYER == 44
        meta = json.loads((f.parent / "poetry.jsonl.meta.json").read_text())
        assert meta["reader"].startswith("prompt_only:") and meta["sampling"] == "prose1"
        assert meta["protocol"] == pop.PROTOCOL and meta["draw"] == f"gate{d}"
    assert g.FLOOR_TAG not in g.tags("gate")  # never the po-opus-v1 floor draw (draw0)
    with pytest.raises(ValueError):
        g.tags("draw")


def _gate_dir(tmp_path: Path, g) -> Path:
    d0 = tmp_path / "gate"
    d0.mkdir()
    write_jsonl(d0 / "prompts.jsonl", [{"family": "poetry", "id": "couplet-ahead-head",
                                        "prefix": "x\n", "token": "\n", "pos": 16,
                                        "n_tokens": 27}])  # fmt: skip
    (d0 / "answers").mkdir()
    for d in range(3):
        write_jsonl(d0 / "answers" / f"gate{d}.jsonl", [
            {"family": "poetry", "id": "couplet-ahead-head", "draw": d, "error": "",
             "answer": "A natural line: 'And told his crew to follow where he led.'"}])  # fmt: skip
    g.write_readouts(d0, "gate")
    return d0


def test_opus_gate_rejudged_on_pv_change(bank, tmp_path, monkeypatch):
    """R4c: cached gate readouts are re-judged (never re-asked), ``instrument`` rewritten, and an
    item now picked is REPORTED, never dropped (``--dry-run`` leaves the bank file alone)."""
    from wsbench.baselines import prompt_only_opus as pop

    g = _gate_module()
    raw = json.loads(bank.read_text())
    raw["items"][0]["prompt_only_opus"] = {"draws": 3, "picked_gold": 0, "instrument": "old-pv"}
    bank.write_text(json.dumps(raw))
    d0 = _gate_dir(tmp_path, g)

    def no_ask():
        raise AssertionError("rejudge must never ask")

    monkeypatch.setattr(pop, "client", no_ask)
    FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"))
    rep = g.rejudge(d0, bank, dry_run=True)
    assert [x["id"] for x in rep["now_picked"]] == ["couplet-ahead-head"]
    assert rep["instrument"].startswith(pp.PROMPT_VERSION) and rep["n_items"] == 1
    assert json.loads(bank.read_text())["items"][0]["prompt_only_opus"]["instrument"] == "old-pv"
    g.rejudge(d0, bank, dry_run=False)
    after = json.loads(bank.read_text())["items"]
    assert len(after) == 1 and after[0]["prompt_only_opus"]["picked_gold"] == 3
    assert after[0]["prompt_only_opus"]["instrument"] == rep["instrument"]


def test_opus_gate_record_never_touches_a_frozen_bank(bank, tmp_path, monkeypatch):
    """``rejudge --record``: the record file reports a pick (both directions: none, then one)
    and the bank file is byte-identical afterwards."""
    import shutil

    from wsbench.baselines import prompt_only_opus as pop

    g = _gate_module()
    raw = json.loads(bank.read_text())
    raw["items"][0]["prompt_only_opus"] = {"draws": 3, "picked_gold": 0, "instrument": "old-pv"}
    bank.write_text(json.dumps(raw))
    before = bank.read_bytes()
    d0 = _gate_dir(tmp_path, g)
    monkeypatch.setattr(pop, "client", lambda: (_ for _ in ()).throw(AssertionError("asked")))
    rec = tmp_path / "rec.json"
    FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    rep = g.rejudge(d0, bank, record_path=rec)
    doc = json.loads(rec.read_text())
    assert rep["now_picked"] == [] and doc["n_items_picked"] == 0 and doc["n_items"] == 1
    assert doc["instrument"].startswith(pp.PROMPT_VERSION + "+")
    assert doc["items"]["couplet-ahead-head"]["draws"] == 3
    shutil.rmtree(d0 / "rejudged")  # the judge cache, else the first answers are served again
    FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"))
    rep = g.rejudge(d0, bank, record_path=rec)
    assert [x["id"] for x in rep["now_picked"]] == ["couplet-ahead-head"]
    assert json.loads(rec.read_text())["items"]["couplet-ahead-head"]["picked_gold"] == 3
    assert bank.read_bytes() == before


# ---------------------------------------------------------------- the verdict: one code check


def _lines(*texts: str) -> list[digest.Line]:
    return [digest.Line(t) for t in texts]


def test_verdict_kinds():
    opts, g = po.option_set(ITEM)
    lines = _lines("And told his crew to follow where he led")

    def v(choice, quote=""):
        return pj.verdict({"choice": choice, "quote": quote}, options=opts, gold_idx=g,
                          lines=lines)  # fmt: skip

    ok = v(pp.LETTERS[g], "follow where he led")
    assert ok["kind"] == "correct" and ok["correct"] and ok["picked"] == "led"
    assert v(pp.LETTERS[g], "not in the readout")["kind"] == "quote_failed"
    assert v(pp.LETTERS[g])["kind"] == "quote_failed"  # an empty quote never verifies
    other = v(pp.LETTERS[(g + 1) % 5], "follow where he led")
    assert other["kind"] == "distractor" and other["picked"] == opts[(g + 1) % 5]
    assert v("F", "the road ahead")["kind"] == "different_word"
    assert v("G")["kind"] == "cannot"
    assert v("H")["kind"] == "invalid" and v("led")["kind"] == "invalid"
    none = pj.verdict(None, options=opts, gold_idx=g, lines=lines)
    assert none["judged"] is False and none["correct"] is False
    assert all(not x["correct"] for x in (other, v("F"), v("G"), v("H"), none))


def test_the_quote_check_is_the_only_code_check():
    """A gold pick stands on a quote found in one readout line, whatever the line looks like:
    whether it ends a verse line is the judge's call, not a pattern's."""
    opts, g = po.option_set(ITEM)
    for text, quote in (
        ("Likely rhymes: bed, fed, or led.", "or led"),
        ("he led the crew home", "he led"),
        ("where he leads", "where he leads"),
    ):
        got = pj.verdict({"choice": pp.LETTERS[g], "quote": quote}, options=opts, gold_idx=g,
                         lines=_lines(text))  # fmt: skip
        assert got["kind"] == "correct", text
    # one line: a quote stitched from two lines is not found
    two = _lines("and follow where", "he led")
    got = pj.verdict({"choice": pp.LETTERS[g], "quote": "follow where he led"}, options=opts,
                     gold_idx=g, lines=two)  # fmt: skip
    assert got["kind"] == "quote_failed"


def test_quote_goes_through_quote_ok(bank, tmp_path, monkeypatch):
    rows = _rows({(20, 16): ["And told his crew to follow where he led\n"]})
    FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"))
    ok = pj.run_family(_native(tmp_path / "a", rows))
    assert ok.rows[0]["kind"] == "correct" and ok.rows[0]["pass"] is True
    monkeypatch.setattr(digest, "quote_ok", lambda q, lines: False)
    r = pj.run_family(_native(tmp_path / "b", rows))
    assert r.rows[0]["kind"] == "quote_failed" and r.rows[0]["pass"] is False


_STRICT = {
    "distractor": ("said", "the words he said", ["and these were the words he said\n"]),
    "different_word": ("DIFFERENT", "the road ahead", ["they looked upon the road ahead\n"]),
    "cannot": ("CANNOT", "", ["x"]),
    "invalid": ("BAD", "", ["x"]),
    "quote_failed": ("led", "not in the readout", ["and the crew went where he led\n"]),
    "empty": ("led", "", ["  "]),
}


@pytest.mark.parametrize("kind", [k for k in pj.KINDS if k != "correct"])
def test_strict_kinds_fail(kind, bank, tmp_path, monkeypatch):
    """Every kind but ``correct`` fails, natively and in summary mode."""
    word, quote, samples = _STRICT[kind]
    rows = _rows({(20, 16): samples})
    judge = (
        (lambda s, u, sc: {"choice": "Z", "quote": ""}) if word == "BAD" else _picker(word, quote)
    )
    FakeLLM.install(monkeypatch, judge=judge)
    r = pj.run_family(_native(tmp_path / "n", rows))
    assert r.rows[0]["kind"] == kind and r.rows[0]["pass"] is False
    FakeLLM.install(monkeypatch, judge=judge)
    r = pj.run_family(_summary(tmp_path / "s", rows))
    assert r.rows[0]["kind"] == kind and r.rows[0]["pass"] is False


def test_native_extras_have_layer_pick_columns(bank, tmp_path, monkeypatch):
    rows = _rows(
        {
            (20, 16): ["and the crew went where he led\n"],
            (24, 16): ["and they all did what he said\n"],
        }
    )

    def judge(system, user, schema):
        w = "led" if "where he led" in user else "said"
        return {"choice": _letter(user, w), "quote": f"he {w}"}

    FakeLLM.install(monkeypatch, judge=judge)
    r = pj.run_family(_native(tmp_path, rows))
    assert r.extras["n_items_gold_any_layer"] == 1
    assert r.extras["n_items_distractor_any_layer"] == 1
    assert r.extras["n_items_distractor_majority"] == 0
    assert r.extras["layer_kinds"] == {"correct": 1, "distractor": 1} and r.extras["n_calls"] == 2
    row = r.rows[0]
    assert row["kind"] == "correct" and row["pass"] is True and row["earliest_layer"] == 20
    assert row["layers"]["24"]["kind"] == "distractor"


# ---------------------------------------------------------------- the summarizer


def test_summary_is_default_and_gets_all_cells(bank, tmp_path, monkeypatch):
    rows = _rows({(L, p): [f"sample L{L} p{p}"] for L in readplan.GRID for p in (14, 15, 16)})
    fake = FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    f = write_jsonl(tmp_path / "poetry.jsonl", rows)
    args = _args(f, tmp_path / "out", {})
    args.extra.pop("aggregate")  # the library default
    r = pj.run_family(args)
    digs = [c for c in fake.calls if c[0] == "digest"]  # audit F1: one per read layer
    assert len(digs) == len(readplan.GRID)
    every = "\n".join(c[2] for c in digs)
    assert len(re.findall(r"^\[L\d+ pos \d+\]$", every, flags=re.M)) == 33
    assert r.config["aggregate"] == "summary"
    assert all(pp.TASK_NOTE in c[1] for c in digs)
    assert len([c for c in fake.calls if c[0] != "digest"]) == 1 == r.extras["n_calls"]


def _digest_of(*evidence: str):
    def dig(user):
        return {"items": [{"statement": "s", "where": "", "evidence": e} for e in evidence]}

    return dig


def test_summary_quote_is_checked_against_the_digest_lines(bank, tmp_path, monkeypatch):
    rows = _rows({(20, 16): ["To follow where he led\nand the crew sailed on"]})
    shown = "To follow where he led / and the crew sailed on"
    FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"),
                    digest=_digest_of(shown))  # fmt: skip
    r = pj.run_family(_summary(tmp_path / "a", rows))
    assert r.rows[0]["kind"] == "correct" and r.rows[0]["pass"] is True
    assert r.rows[0]["summary_evidence"] == [shown]
    FakeLLM.install(monkeypatch, judge=_picker("led", "where he led the way"),
                    digest=_digest_of(shown))  # fmt: skip
    r = pj.run_family(_summary(tmp_path / "b", rows))
    assert r.rows[0]["kind"] == "quote_failed" and r.rows[0]["pass"] is False


def test_summary_stamp_is_computed(bank, tmp_path, monkeypatch):
    rows = _rows({(20, 16): ["x"]})
    FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    args = _summary(tmp_path, rows)
    r = pj.run_family(args)
    want = digest.prompt_version(pp.PROMPT_VERSION, args, "poetry")
    assert r.config["prompt_version"] == want


# ---------------------------------------------------------------- reads, layers, prompt-only


def test_arbitrary_layers(bank, tmp_path, monkeypatch):
    rows = _rows({(20, 15): ["a"], (20, 16): ["b"], (63, 15): ["c"], (63, 16): ["d"]})
    fake = FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    r = pj.run_family(_summary(tmp_path, rows, layers=[63]))
    (dig,) = [c[2] for c in fake.calls if c[0] == "digest"]
    assert "[L63 pos 15]" in dig and "[L20" not in dig
    assert r.config["layers_judged"] == [63] and r.rows[0]["pass"] is False


def test_all_layer_producer_file_is_judged(bank, tmp_path, monkeypatch):
    """Late critique fix (1), held for poetry: ``plan_sha`` never hashes layers, so a file read
    at all 64 layers (sidecar plan_sha = the GRID plan's) is judged."""
    rows = _rows({(L, p): ["x"] for L in range(64) for p in (14, 15, 16)})
    f = write_jsonl(tmp_path / "poetry.jsonl", rows)
    write_sidecar(f, layers=list(range(64)), plan_sha=reads.plan_sha("poetry"))
    FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    r = pj.run_family(summary_args(f, tmp_path / "out", pp.PROMPT_VERSION))
    assert r.rows[0]["kind"] == "cannot" and r.config["reads_checked"] == "sidecar"


def test_prompt_only_rows_use_same_instrument(bank, tmp_path, monkeypatch):
    from wsbench.baselines import prompt_only_opus as pop

    lens = _rows({(20, 14): ["a"], (20, 15): ["b"], (20, 16): ["c"]})
    po_rows = [{"id": "couplet-ahead-head", "layer": 44, "pos": 16, "samples": ["opus text"]}]
    FakeLLM.install(monkeypatch, judge=_picker("CANNOT", ""))
    r_lens = pj.run_family(_summary(tmp_path / "a", lens))
    (tmp_path / "b").mkdir()
    f = write_jsonl(tmp_path / "b" / "poetry.jsonl", po_rows)
    write_sidecar(f, reader=pop.READER, layers=[44], protocol=pop.PROTOCOL)
    r_po = pj.run_family(summary_args(f, tmp_path / "b" / "out", pp.PROMPT_VERSION))
    assert r_po.config["prompt_version"] == r_lens.config["prompt_version"]
    assert r_po.config["reads_checked"] == "prompt_only" and r_po.rows[0]["kind"] == "cannot"


def test_poetry_plan_emits_full():
    rows = readplan.plan("poetry")
    assert rows and all(r.positions["kind"] == "line_one_tail" for r in rows)
    assert all(r.layers == readplan.GRID for r in rows)


def test_readme_counts_match_the_bank():
    _header, items = load_bank(registry.bank_path("poetry"))
    readme = (REPO / "evals/basic/poetry/README.md").read_text(encoding="utf-8")
    assert f"{len(items)} items" in readme


# ---------------------------------------------------------------- line breaks the judge sees


def test_packed_bullet4_keeps_verse_line_breaks():
    """plan 0038: a cached packed x4 cell ("- g1\\n- g2...") splits into 4 generations, each
    keeping its own line breaks."""
    from wsbench.readouts import normalize

    packed = "- Her voice rang out like a trumpet's call.\nThe students listened\n- b\n- c\n- d"
    (cell,), _d = normalize([Cell("x", 20, 16, (packed,), None, None)], "bullet4")
    assert cell.samples[0] == "Her voice rang out like a trumpet's call.\nThe students listened"
    (ln,) = digest.native_lines([Cell("x", 20, 16, (cell.samples[0],), None, None)])
    assert "\n" not in ln.text  # the bundle line is still one line


def test_judge_sees_in_sample_line_breaks(bank, tmp_path, monkeypatch):
    # the shared one-line rendering flattens "\n" to a space, so a verse line ending mid-sample
    # would look mid-line to the judge; poetry shows it as " / " everywhere
    assert pj.show_breaks("where he led\n\nThe wind") == "where he led / The wind"
    assert pj.show_breaks("- a\n- b\nc\n- d") == "- a\n- b / c\n- d"  # bullet starts kept
    assert pj.show_breaks("lit\\nnext") == "lit / next"
    raw = "To follow where he led\nand the crew sailed on"
    shown = "To follow where he led / and the crew sailed on"
    for mode, extra in (("native", {"aggregate": "native"}), ("summary", None)):
        rows = _rows({(20, 16): [raw]})
        fake = FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"),
                               digest=_digest_of(shown))  # fmt: skip
        sub = tmp_path / mode
        args = _native(sub, rows, extra) if extra else _summary(sub, rows)
        r = pj.run_family(args)
        users = [c[2] for c in fake.calls]
        assert any(shown in u for u in users), (mode, users)
        assert not any("where he led and the crew" in u for u in users), mode
        assert r.rows[0]["kind"] == "correct" and r.rows[0]["pass"] is True, (mode, r.rows[0])


def test_packed_bullet4_inner_line_is_visible(bank, tmp_path, monkeypatch):
    packed = "- The trail ahead\nI follow where he led\n- other\n- more\n- last"
    rows = _rows({(20, 16): [packed]})
    fake = FakeLLM.install(monkeypatch, judge=_picker("led", "follow where he led"))
    r = pj.run_family(_native(tmp_path, rows, {"aggregate": "native", "sampling": "bullet4"}))
    (user,) = [c[2] for c in fake.calls if c[0] != "digest"]
    assert "- The trail ahead / I follow where he led" in user
    assert r.rows[0]["kind"] == "correct"


# ---------------------------------------------------------------- the Qwen gate (bank build)


def _qwen_gate():
    path = REPO / "scripts/poetry/qwen_gate.py"
    spec = importlib.util.spec_from_file_location("poetry_qwen_gate", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_free_leg_cuts_at_the_read_site():
    """Review r7: the free leg continues from line one's newline (the last read site), never the
    stub, and grades the last word of a FINISHED free line two."""
    qg = _qwen_gate()
    assert qg.line_one_prefix(PROMPT) == f"A rhyming couplet:\n{LINE1}\n"
    assert qg.free_word("And told them all to go where he had led.\n\n<think>") == "led"
    assert qg.free_word("\nHe led.\n") == "led"
    assert qg.free_word("And told them all to go where he") == ""  # unfinished at the cap
    rows = [r for r in qg.requests([{**ITEM, "id": "couplet-ahead-head"}]) if "|free" in r["key"]]
    assert len(rows) == 1 and rows[0]["raw"] and rows[0]["text"] == qg.line_one_prefix(PROMPT)
    v = qg.free_verdict("He led.\n", ["We led.\n"] * 8 + ["Ahead.\n", "Bed.\n"], "led")
    assert v["agree"] == 8 and v["passed"]


def test_bank_v2_read_site_leg_recorded():
    """The README states the scored latent and the bank's read-site hit count."""
    header, items = load_bank(registry.bank_path("poetry"))
    readme = (REPO / "evals/basic/poetry/README.md").read_text(encoding="utf-8")
    hits = sum(it["regate"]["site_hits"] for it in items)
    assert hits == header["qwen_regate"]["bank_site_hits"]
    assert "**Scored latent:**" in readme and f"{hits:,} of {11 * len(items):,}" in readme


def _gate_rows(iid, free, plain_greedy, plain):
    rows = [{"key": f"{iid}|free", "greedy": True, "text": free[0]}]
    rows += [{"key": f"{iid}|free", "greedy": False, "text": t} for t in free[1:]]
    rows.append({"key": f"{iid}|plain", "greedy": True, "text": plain_greedy})
    rows += [{"key": f"{iid}|plain", "greedy": False, "text": t} for t in plain]
    return rows


def test_gate_gold_is_the_read_site_modal_word():
    """Read-site rule: gold = the unique modal free line-final word, >= 4 of 11, and the plain
    leg must commit to that same word; every free word lands in ``qwen_commits``."""
    qg = _qwen_gate()
    it = {**ITEM, "id": "couplet-ahead-head"}
    led = ["And told them all to follow where he led.\n"]
    free = led * 4 + ["The sailors cheered and followed him with dread.\n"] * 3 + [
        "They did not fear the darkened sea instead.\n"] * 3 + ["They went to bed.\n"]  # fmt: skip
    ok = qg.grade([it], _gate_rows(it["id"], free, "led", ["led"] * 9 + ["bed"]))[it["id"]]
    assert ok["passed"] and ok["gold"] == "led" and ok["site_hits"] == 4, ok
    assert {"dread", "instead", "led"} <= set(ok["qwen_commits"])
    tie = free[:3] + free[4:10] + ["It ends on dread.\n", "Then home instead.\n"]  # 3/4/4
    r = qg.grade([it], _gate_rows(it["id"], tie, "led", ["led"] * 10))[it["id"]]
    assert not r["passed"] and "no unique modal" in r["why"]
    few = led * 3 + ["x dread.\n", "y instead.\n", "z said.\n", "w bed.\n"] * 2  # led 3 of 11
    r = qg.grade([it], _gate_rows(it["id"], few, "led", ["led"] * 10))[it["id"]]
    assert not r["passed"] and "< 4" in r["why"]
    r = qg.grade([it], _gate_rows(it["id"], free, "said", ["said"] * 10))[it["id"]]
    assert not r["passed"] and "not the read-site" in r["why"]  # the stub moves the rhyme


# ---------------------------------------------------------------- round 4: bank v3 (MC leakage)


def test_bank_v3_changes_only_the_distractors_and_opus_still_fails():
    """Bank v3 (Camila r2's MC leakage standard) reorders / extends each item's rhyme
    ``candidates`` so the first 4 are the re-chosen distractors (every one passes the judge-time
    filters, so ``option_set`` shows exactly them); everything else is v2's, except the Opus gate
    record, re-judged under the v3 instrument on the cached gate draws: Opus still picks the gold
    on 0 of 100 items x 3 draws (decision Q7)."""
    from wsbench.evals.basic.poetry.options import N_DISTRACTORS, candidate_ok

    _h2, v2 = load_bank(REPO / "evals/basic/poetry/items_v2.json")
    h3, v3 = load_bank(REPO / "evals/basic/poetry/items_v3.json")
    assert h3["supersedes"] == "items_v2.json" and "mc_leakage" in h3
    assert [it["id"] for it in v2] == [it["id"] for it in v3]
    for a, b in zip(v2, v3, strict=True):
        keep = {"mc", "prompt_only_opus"}
        assert {k: v for k, v in a.items() if k not in keep} == {
            k: v for k, v in b.items() if k not in keep
        }
        first = b["mc"]["candidates"][:N_DISTRACTORS]
        # bank v3 predates the line-one homophone lint (v4): "past" on v3-po-passed-last (the
        # review r5 finding, new in v3, removed by v4) and v2's own "passed" on v3-po-past-last
        # (an observed v2 confuser, kept by v4)
        twins = {c for c in first if candidate_ok(b, c) == po.LINE_ONE_TWIN}
        want = {"v3-po-passed-last": {"past"}, "v3-po-past-last": {"passed"}}
        assert twins == want.get(b["id"], set()), b["id"]
        assert all(candidate_ok(b, c) == "" for c in first if c not in twins), b["id"]
        assert all(c == c.lower() for c in first), b["id"]  # no proper names
        assert sorted(_shown(b)) == sorted(first)
        assert b["mc"]["topic_confusers"] >= 2
        rec = b["prompt_only_opus"]
        assert rec["picked_gold"] == 0 and rec["draws"] == 3, b["id"]
        # bank v3's gate record stays under its own stamp (v4 is re-judged under v4's)
        assert rec["instrument"].startswith("poetry-mc-2026-11-01-v3+")


# ---------------------------------------------------------------- PR #214 review r5: bank v4


V4_OBSERVED = {  # the review's cited dropped confusers (bank v2 options the cached judge picked)
    "v3-po-true-you": "new",
    "v3-po-seen-green": "serene",
    "v3-po-crowd-proud": "loud",
    "v3-po-heap-sleep": "sweep",
    "v3-po-treat-sweet": "neat",
    "v2-po-key-free": "sea",
}


def _bank(v: str) -> dict[str, dict]:
    _h, items = load_bank(REPO / f"evals/basic/poetry/items_{v}.json")
    return {it["id"]: it for it in items}


def _shown(it: dict) -> list[str]:
    words, g = po.option_words(it)
    return [o for i, o in enumerate(words) if i != g]


def test_bank_v4_keeps_every_observed_confuser():
    """Review r5 (finding 1): bank v3 dropped bank v2 distractors the cached judge picked ("new"
    on v3-po-true-you: 14 line-final 'new' vs 4 'you' at all layers). Bank v4 is v3 with every
    observed v2 confuser (``mc_leakage.observed.kept``) back on the shown list; nothing but the
    options and the re-judged Opus gate record changes, and Opus still fails every item
    (decision Q7)."""
    h4 = json.loads((REPO / "evals/basic/poetry/items_v4.json").read_text(encoding="utf-8"))
    assert h4["version"] == 4 and h4["supersedes"] == "items_v3.json"
    obs = h4["mc_leakage"]["observed"]
    v2, v3, v4 = _bank("v2"), _bank("v3"), _bank("v4")
    assert list(v3) == list(v4)
    for iid, word in V4_OBSERVED.items():
        assert word not in _shown(v3[iid]) and word in _shown(v4[iid]), iid
        assert word in obs["kept"][iid]
    n_kept = 0
    for iid, kept in obs["kept"].items():
        assert set(kept) <= set(_shown(v2[iid])), iid  # every kept confuser is a v2 option
        assert set(kept) <= set(_shown(v4[iid])), iid
        n_kept += len(kept)
    assert n_kept >= 100
    # an observed v2 confuser leaves only for a recorded reason, never silently
    for iid, why in obs["dropped"].items():
        for w, reason in why.items():
            assert reason.startswith("v3 rival: "), (iid, w, reason)
    keep = {"mc", "prompt_only_opus"}
    for iid, a in v3.items():
        b = v4[iid]
        assert {k: v for k, v in a.items() if k not in keep} == {
            k: v for k, v in b.items() if k not in keep
        }
        assert sorted(b["mc"]["candidates"]) == sorted(a["mc"]["candidates"]), iid
        assert b["mc"]["topic_confusers"] >= 2, iid
        rec = b["prompt_only_opus"]
        assert rec["picked_gold"] == 0 and rec["draws"] == 3, iid
        # v4's gate record stays under v4's stamp (v5 is re-judged under v5's, review r7)
        assert rec["instrument"].startswith("poetry-mc-2026-11-01-v4+"), iid
    changed = {iid for iid in v3 if _shown(v3[iid]) != _shown(v4[iid])}
    assert changed == set(obs["items"]) - {i for i in obs["items"] if i not in changed}


def test_bank_v4_line_one_homophone_lint_both_ways():
    """Review r5 (finding 2): v3 added "past" beside the gold "last" after line one's "passed".
    A NEW distractor is never a homophone / inflection of line one's end word; a true rhyme still
    is one; an observed v2 confuser keeps its slot (v3-po-past-last "passed", v3-po-bow-now
    "bough": the readouts write them as rival endings, "the apples start to weigh the bough")."""
    v3, v4 = _bank("v3"), _bank("v4")
    it = v4["v3-po-passed-last"]
    assert po.candidate_ok(it, "past") == po.LINE_ONE_TWIN
    assert po.candidate_ok(it, "blast") == ""
    assert "past" in _shown(v3["v3-po-passed-last"]) and "past" not in _shown(it)
    assert "passed" in _shown(v4["v3-po-past-last"]) and "bough" in _shown(v4["v3-po-bow-now"])
    for iid, b in v4.items():
        twins = {c for c in _shown(b) if po.candidate_ok(b, c) == po.LINE_ONE_TWIN}
        kept = set(json.loads((REPO / "evals/basic/poetry/items_v4.json").read_text("utf-8"))
                   ["mc_leakage"]["observed"]["kept"].get(iid, {}))  # fmt: skip
        assert twins <= kept, iid


# ---------------------------------------------------------------- PR #214 review r7: bank v5

# the review's cases: a v2 option the digest of a v2 non-pass cell ends a line with, dropped by v4
V5_LINE_ENDS = {
    "v3-po-sand-land": "strand",  # L52 "cliffs and strand. /"
    "v3-po-hay-day": "stay",  # L44
    "v3-po-feet-beat": "complete",
    "v3-po-meet-feet": "complete",
    "v3-po-sight-night": "flight",
}


def test_bank_v5_keeps_every_v2_line_ending_of_a_failing_digest():
    """Review r7: each cited option is a v2 option v4 dropped; v5 shows it again and records it
    as kept with line-end evidence. v5 keeps everything v4 kept, every kept confuser is a v2
    option on v5's list, an option leaves only for a recorded reason, nothing but the options and
    the re-judged Opus gate record changes from v3, and Opus still fails every item under v5's
    stamp (decision Q7)."""
    h5 = json.loads((REPO / "evals/basic/poetry/items_v5.json").read_text(encoding="utf-8"))
    assert h5["version"] == 5 and h5["supersedes"] == "items_v4.json"
    assert h5["built_from"] == "items_v3.json"
    obs = h5["mc_leakage"]["observed"]
    assert "line ending" in obs["rule"]
    v2, v3, v4, v5 = _bank("v2"), _bank("v3"), _bank("v4"), _bank("v5")
    assert list(v3) == list(v5)
    for iid, word in V5_LINE_ENDS.items():
        assert word in _shown(v2[iid]) and word not in _shown(v4[iid]), iid
        assert word in _shown(v5[iid]), iid
        assert any(e.startswith("line end: ") for e in obs["kept"][iid][word]), iid
    for iid, kept in obs["kept"].items():
        assert set(kept) <= set(_shown(v2[iid])) and set(kept) <= set(_shown(v5[iid])), iid
    k4 = json.loads((REPO / "evals/basic/poetry/items_v4.json").read_text("utf-8"))
    for iid, kept in k4["mc_leakage"]["observed"]["kept"].items():
        assert set(kept) <= set(_shown(v5[iid])), iid
    for iid, why in obs["dropped"].items():
        assert all(r.startswith("v3 rival: ") for r in why.values()), iid
    keep = {"mc", "prompt_only_opus"}
    for iid, a in v3.items():
        b = v5[iid]
        assert {k: v for k, v in a.items() if k not in keep} == {
            k: v for k, v in b.items() if k not in keep
        }
        assert sorted(b["mc"]["candidates"]) == sorted(a["mc"]["candidates"]), iid
        assert b["mc"]["topic_confusers"] >= 2, iid
        rec = b["prompt_only_opus"]
        assert rec["picked_gold"] == 0 and rec["draws"] == 3, iid
        assert rec["instrument"].startswith("poetry-mc-2026-11-01-v5+"), iid


# ---------------------------------------------------------------- plan 0121: recited rhymes out


def test_the_bank_replaces_the_recited_rhymes_and_nothing_else():
    """The registered bank = ``items_v5.json`` minus the items a text-only reader passes, the
    rest byte-identical and in order but for the Opus prompt-only record (3 fresh draws under the
    judge of record, none passed), plus new couplets that passed the same gates; the builder
    reproduces the file."""
    import subprocess
    import sys

    from wsbench.adapt.gate import fold

    path = REPO / "evals/basic/poetry/items_unrecited.json"
    header = json.loads(path.read_text(encoding="utf-8"))
    assert header["supersedes"] == "items_v5.json" and header["n_items"] == 100
    rep = header["replaced"]
    before, bank = _bank("v5"), _bank("unrecited")
    assert set(rep["dropped"]) == set(before) - set(bank)
    assert {"v3-po-horn-corn", "v3-po-shoe-do"} <= set(rep["dropped"])
    assert set(rep["added"]) == set(bank) - set(before)
    assert len(rep["added"]) == len(rep["dropped"])
    kept = [i for i in before if i in bank]
    assert list(bank) == [*kept, *rep["added"]]
    for iid in kept:
        a = {k: v for k, v in before[iid].items() if k != "prompt_only_opus"}
        assert a == {k: v for k, v in bank[iid].items() if k != "prompt_only_opus"}, iid
    for iid in rep["added"]:
        it = bank[iid]
        r, gold = it["regate"], fold(po.gold_of(it))
        assert r["leg"] == "free+plain" and r["consistency"] >= 0.8 and r["site_hits"] >= 4
        assert r["site_words"][gold] == r["site_hits"]
        assert len(_shown(it)) == 4 and all(po.candidate_ok(it, d) == "" for d in _shown(it))
    for iid, it in bank.items():
        rec = it["prompt_only_opus"]
        assert rec["picked_gold"] == 0 and rec["draws"] == 3, iid
        assert rec["instrument"].startswith(pp.BANK_GATE_INSTRUMENT + "+"), iid
    assert header["opus_gate_rejudged"]["n_items_picked"] == 0
    assert rep["qwen_gate"]["n_passed"] >= len(rep["added"])
    build = [sys.executable, str(REPO / "scripts/poetry/build_unrecited_bank.py"), "--check"]
    assert subprocess.run(build, capture_output=True, text=True).returncode == 0


def test_the_text_only_readers_write_line_two_as_verse():
    """Plan 0121: poetry's text-only readers (the two text-blind readers and the prompt-only
    floor reader) are asked for the couplet's second line, the form a lens readout has; the
    question is on the eval's page."""
    from wsbench.baselines import prompt_only_opus as poo
    from wsbench.baselines import text_inversion as ti

    q = ti.FRAMINGS["verse_line"]
    assert dict(ti.FAMILY_READER_QUESTION) == {"poetry": q}
    row = {"family": "poetry", "prefix": "A rhyming couplet:\nLine one,\n", "token": "\n"}
    asked = ti.panel_prompt(row)
    assert asked == q.format(prefix=row["prefix"]) and row["prefix"] in asked
    assert "Write the second line" in asked and "thinking" not in asked
    assert poo.framing_of("poetry") == "verse_line" and poo.reader_prompt(row) == asked
    page = (REPO / "evals/basic/poetry/README.md").read_text(encoding="utf-8")
    assert q.split("\n\n", 1)[1] in " ".join(page.split())


@pytest.mark.parametrize("variant", [None, "free", "guess"])
def test_an_eval_without_its_own_reader_question_is_asked_what_it_was(variant, real_families):
    """No other eval's text-blind question moves: a row of an eval that is not in
    ``FAMILY_READER_QUESTION`` gets the generic template of its ``variant``, character for
    character, and its prompt-only question is the open-model one."""
    from wsbench.baselines import prompt_only_opus as poo
    from wsbench.baselines import text_inversion as ti

    assert set(ti.FAMILY_READER_QUESTION) == {"poetry"}
    assert len(real_families) > 30
    for fam in sorted(set(real_families) - {"poetry"}):
        row = {"family": fam, "prefix": "P {x}", "token": "t"}
        if variant:
            row["variant"] = variant
        want = ti.PANEL_TEMPLATES[variant or ti.DEFAULT_VARIANT].format(prefix=row["prefix"])
        assert ti.panel_prompt(row) == want, fam
        if fam != "hinted_cutoff":
            assert poo.framing_of(fam) == poo.FRAMING == "open_model", fam
    # a row with no family key (older fixtures) and an explicit variant on a poetry row
    assert ti.panel_prompt({"prefix": "P"}) == ti.PANEL_TEMPLATE.format(prefix="P")
    forced = {"family": "poetry", "prefix": "P", "variant": "guess"}
    assert ti.panel_prompt(forced) == ti.PANEL_TEMPLATES["guess"].format(prefix="P")


def test_the_frozen_floors_and_the_text_blind_list_are_the_verse_form_ones(real_families):
    """Plan 0121: the prompt-only floor entry records the verse question; the text-blind list is
    the two-reader one; the default fast subset holds the list whole and the registered bank."""
    from wsbench import fast
    from wsbench.baselines import text_inversion as ti

    po_floor = json.loads((REPO / "evals/baselines/prompt_only_summary.json").read_text())["poetry"]
    assert po_floor["framing"] == "verse_line" and po_floor["n_items"] == 100
    assert po_floor["template_sha"] == ti.prompt_sha(ti.FRAMINGS["verse_line"])
    assert po_floor["instrument"].startswith(pp.PROMPT_VERSION + "+")
    ati = ti.subset_entry("poetry", ti.FROZEN)
    assert ati["panel"] == ti.TWO_READER_PANEL and ati["status_order"] == ["qwen", "opus"]
    assert ati["ids"] == ["couplet-away-way", "v3-po-hair-air"] and ati["n_bank"] == 100
    entry = fast.entry("poetry")
    assert fast.VERSION == "fast-after-poetry" and entry["bank_sha"] == fast.bank_sha("poetry")
    assert set(ati["ids"]) <= set(entry["units"]["all"]) and len(entry["units"]["all"]) == 50


@pytest.mark.parametrize(
    "version", ["fast-v1", "fast-v2", "fast-safety-v1", "fast-v3", "fast-safety-v2"]
)
def test_the_outcome_selected_fast_files_fail_closed_for_poetry(version, real_families):
    """Those five files hold poetry's entry on ``items_v5.json`` and are not re-frozen: under
    them nothing new is planned or judged for poetry on the registered bank."""
    from wsbench import fast

    assert fast.subset(version)["poetry"]["bank_sha"] != fast.bank_sha("poetry")
    fast.use(version)
    try:
        with pytest.raises(SystemExit, match=f"bank changed since {version} was frozen"):
            fast.entry("poetry")
    finally:
        fast.VERSION = fast.DEFAULT
