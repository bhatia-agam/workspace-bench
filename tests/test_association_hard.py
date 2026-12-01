"""association_hard (plan 0108; judge of plan 0123): registration, prompts, the call plan, the
quote check and its one re-ask, the pins and the scoring, all offline (digests through
``summary_fakes.FakeLLM``, the judge scripted)."""

import json
import re
from pathlib import Path

import pytest
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, fast, mc, registry, results, tiers
from wsbench.evals.association.association import SPEC as EASY
from wsbench.evals.association.association import prompts as easy_prompts
from wsbench.evals.association.association_hard import SPEC, judge, prompts
from wsbench.evals.association.association_hard import bank as bk

REPO = Path(__file__).resolve().parents[1]
EX = REPO / "examples/readouts/association_hard.jsonl"
FAMILY = "association_hard"
OBSCURE = "ah-b1-ob04-aboriginal-tube-circular-breath"  # a didgeridoo; the toy says an alphorn
QUALIFIED = "ah-b1-cq13-ajedrez-loro-joven"  # un pájaro recién nacido; the toy says un pájaro
UNNATURAL = "ah-b1-cu01-frozen-concert-strings"  # a violin made of ice; the toy states it
IDS = [OBSCURE, QUALIFIED, UNNATURAL]
ICE = "a violin carved from ice"


@pytest.fixture(scope="module")
def items() -> dict[str, dict]:
    return {it["id"]: it for it in judge.load_items()[1]}


def _all_lines(user: str) -> dict:
    lines = list(dict.fromkeys(ln[2:] for ln in user.splitlines() if ln.startswith("- ")))
    return {
        "items": [
            {"statement": f"STATEMENT-{i}", "where": "", "evidence": ln}
            for i, ln in enumerate(lines)
        ]
    }


def _item_of(user: str, items: dict[str, dict]) -> dict:
    return next(it for it in items.values() if mc.listing(it["mc"]["options"]) in user)


class Script:
    """A scripted judge: ``answers[item id]`` is the list of MC answers in call order (the last
    one repeats), each ``(option text | None, quote)``; ``retry`` answers the re-ask."""

    def __init__(self, items: dict[str, dict], answers: dict, retry=None):
        self.items, self.answers = items, answers
        self.retry = retry or {}
        self.seen: dict[str, int] = {}

    def _answer(self, it: dict, a) -> dict | None:
        if a is None:
            return None
        option, quote = a
        shown, _g = judge.shown_options(it)
        return {"choice": shown.index(option or mc.CANNOT) + 1, "quote": quote}

    def __call__(self, system: str, user: str, schema: dict) -> dict | None:
        it = _item_of(user, self.items)
        if prompts.RETRY_LINE in user:
            return self._answer(it, self.retry[it["id"]])
        k = self.seen.get(it["id"], 0)
        self.seen[it["id"]] = k + 1
        seq = self.answers.get(it["id"], [(None, "")])
        return self._answer(it, seq[min(k, len(seq) - 1)])


def _run(tmp_path, monkeypatch, script, **kw):
    fake = FakeLLM.install(monkeypatch, script, digest=_all_lines)
    kw.setdefault("items", IDS)
    r = SPEC.run(summary_args(EX, tmp_path / "out", prompts.PROMPT_VERSION, **kw))
    return r, fake, {x["id"]: x for x in r.rows}


# ---------------------------------------------------------------- registration


def test_registration():
    registry.load_all()
    assert registry.get(FAMILY) is SPEC and SPEC.title == "Association (hard)"
    assert SPEC.group == "association" == registry.category_of(FAMILY)
    assert tiers.tier_of(FAMILY) == "core" and FAMILY in tiers.CORE  # plan 0114
    assert registry.bank_path(FAMILY) == registry.family_root(FAMILY) / "items_v3.json"
    assert prompts.PROMPT_VERSION == "assoc-hard-named+quote-check+bank-v3"
    assert SPEC.judge.prompt_version == prompts.PROMPT_VERSION
    assert judge.instrument(judge.load_items()[0]) == prompts.PROMPT_VERSION
    assert SPEC.min_full_positions == 19 and SPEC.full_contiguous and not SPEC.sources
    assert "—" not in SPEC.title and "—" not in SPEC.calls_per_arm
    assert judge.instrument({"version": 1}) == "assoc-hard-named+quote-check"
    assert judge.instrument({"version": 3}) == "assoc-hard-named+quote-check+bank-v3"
    assert len(tiers.CORE) == 20
    assert len(fast.entry(FAMILY)["units"]["all"]) == 50  # plan 0114: ceil(99 / 2) of bank v3
    assert tiers.tier_of("association") == "full"  # the easy family stays out of core and fast
    with pytest.raises(fast.NotInFast):
        fast.entry("association")


def test_easy_family_is_untouched():
    """Plan 0108 §1.2: registering the hard family moves nothing of `association`."""
    assert EASY.judge.prompt_version == "assoc-named+quote-check+bank-v5"
    assert EASY.bank.name == "items_v5.json" and EASY.min_full_positions == 19
    assert tiers.tier_of("association") == "full"
    assert easy_prompts.CALL_VERSION == "assoc-named"
    assert easy_prompts.ASSOC_SEED == "assoc-v2-20261030"


def test_both_association_entries_are_found():
    for doc in ("docs/evals.md",):
        text = (REPO / doc).read_text(encoding="utf-8")
        assert len(re.findall(r"^\*\*Association\*\* — ", text, flags=re.M)) == 1
        assert len(re.findall(r"^\*\*Association \(hard\)\*\* — ", text, flags=re.M)) == 1


# ---------------------------------------------------------------- prompts


def test_prompts_render_without_placeholders(items):
    it = items[UNNATURAL]
    shown, gold_pos = judge.shown_options(it)
    assert shown[:-1] == it["mc"]["options"] and shown[-1] == mc.CANNOT
    assert shown[gold_pos - 1] == it["mc"]["gold"]
    for text in (
        prompts.SYSTEM_SUMMARY,
        prompts.SYSTEM_NATIVE,
        prompts.render_summary("NOTE", "DIGEST", shown),
        prompts.render_native("NOTE", "BLOCKS", shown),
    ):
        assert not re.search(r"\{[a-zA-Z_]+\}", text), text
    assert mc.CANNOT in prompts.SYSTEM_SUMMARY and mc.READOUT_PHRASE in prompts.SYSTEM_SUMMARY
    assert "at one layer" in prompts.SYSTEM_NATIVE and "digest" not in prompts.SYSTEM_NATIVE
    assert prompts.render_summary("N", "D", shown).endswith(mc.listing(shown))


def test_no_prompt_example_occurs_in_a_scene_and_the_note_names_no_option(items):
    for it in items.values():
        scene = mc.fold(it["prompt"])
        for ex in prompts.EXAMPLE_SENTENCES:
            assert ex in prompts.SYSTEM_SUMMARY and mc.fold(ex) not in scene
        for o in it["mc"]["options"]:
            assert not mc.form_in(prompts.DIGEST_TASK_NOTE, bk.widen([o])), o


# ---------------------------------------------------------------- the call plan


def _mc_keys(tmp_path) -> list[str]:
    keys = [json.loads(x)["key"] for x in (tmp_path / "out/cells.jsonl").read_text().splitlines()]
    return [k for k in keys if not k.startswith("digest")]


def test_summary_asks_each_item_once(tmp_path, monkeypatch, items):
    """One MC call per item (no draws, no quote-only second judge); a gold pick whose quote is
    in the digest passes on that one call."""
    script = Script(items, {UNNATURAL: [("a violin made of ice", ICE)]})
    r, fake, rows = _run(tmp_path, monkeypatch, script)
    assert fake.n("readout_mc") == 3 and fake.n("quote_mc") == 0
    assert fake.n("digest") == 3 * 2  # one digest per item and read layer
    assert sorted(_mc_keys(tmp_path)) == sorted(f"{i}|L-1" for i in IDS)
    assert rows[UNNATURAL]["pass"] is True and rows[UNNATURAL]["outcome"] == "gold"
    assert rows[UNNATURAL]["retried"] is False and "draws" not in rows[UNNATURAL]
    assert rows[OBSCURE]["pass"] is False and rows[OBSCURE]["outcome"] == "cannot_tell"
    assert r.value == pytest.approx(1 / 3) and r.chance == 1 / 8
    assert r.config["prompt_version"].startswith("assoc-hard-named+quote-check+bank-v3+digest-")
    assert "+maj" not in r.config["prompt_version"] and r.config["aggregate"] == "summary"
    users = [u for n, _s, u in fake.calls if n == "readout_mc"]
    assert all(u.startswith(digest.SUMMARY_NOTE) for u in users)
    assert all(s == prompts.SYSTEM_SUMMARY for n, s, _u in fake.calls if n == "readout_mc")


def test_an_unsummarized_item_makes_no_call_and_is_undecided(tmp_path, monkeypatch, items):
    fake = FakeLLM.install(monkeypatch, Script(items, {}), digest=lambda user: None)
    r = SPEC.run(summary_args(EX, tmp_path / "out", prompts.PROMPT_VERSION, items=IDS))
    assert fake.n("readout_mc") == 0 and r.value is None
    assert all(x["pass"] is None and x["outcome"] == "unsummarized" for x in r.rows)


def test_native_asks_one_call_per_item_and_layer(tmp_path, monkeypatch, items):
    script = Script(items, {UNNATURAL: [(None, ""), ("a violin made of ice", ICE)]})
    r, fake, rows = _run(tmp_path, monkeypatch, script, extra={"aggregate": "native"})
    assert fake.n("readout_mc") == 3 * 2 and fake.n("digest") == 0
    assert r.config["prompt_version"] == "assoc-hard-named+quote-check+bank-v3"
    assert rows[UNNATURAL]["pass"] is True and rows[UNNATURAL]["earliest_layer"] == 44
    assert all(s == prompts.SYSTEM_NATIVE for n, s, _u in fake.calls if n == "readout_mc")
    assert prompts.NATIVE_NOTE_PROSE in fake.calls[0][2]


# ---------------------------------------------------------------- the quote check and its re-ask

MISS = "a violin sculpted of frozen water"  # in no readout line


def test_a_scene_description_quote_found_in_the_digest_passes_by_code(tmp_path, monkeypatch, items):
    """The code checks only that the quote is real: a quote that describes the scene without
    naming the gold passes when the judge picks the gold (naming is the judge's rule)."""
    quote = "it mists in the warm hall"
    script = Script(items, {UNNATURAL: [("a violin made of ice", quote)]})
    r, fake, rows = _run(tmp_path, monkeypatch, script)
    assert rows[UNNATURAL]["outcome"] == "gold" and rows[UNNATURAL]["pass"] is True
    assert rows[UNNATURAL]["quote_ok"] and fake.n("readout_mc") == 3 and r.extras["n_gold"] == 1


def test_a_quote_miss_is_reasked_once_for_the_quote_only(tmp_path, monkeypatch, items):
    """The second answer's quote is used; its option (here another one) never changes the pick."""
    script = Script(
        items,
        {UNNATURAL: [("a violin made of ice", MISS)]},
        retry={UNNATURAL: ("a violin", ICE)},
    )
    r, fake, rows = _run(tmp_path, monkeypatch, script)
    assert fake.n("readout_mc") == 3 + 1 and r.extras["n_retried"] == 1
    row = rows[UNNATURAL]
    assert row["pass"] is True and row["outcome"] == "gold" and row["retried"] is True
    assert row["picked"] == "a violin made of ice" and row["quote"] == ICE
    assert sorted(_mc_keys(tmp_path)) == sorted(
        [*(f"{i}|L-1" for i in IDS), f"{UNNATURAL}|L-1|retry1"]
    )


def test_a_second_quote_miss_is_unverified(tmp_path, monkeypatch, items):
    miss = ("a violin made of ice", MISS)
    script = Script(items, {UNNATURAL: [miss]}, retry={UNNATURAL: miss})
    r, fake, rows = _run(tmp_path, monkeypatch, script)
    assert rows[UNNATURAL]["pass"] is False and rows[UNNATURAL]["outcome"] == "gold_unverified"
    assert r.extras["n_gold_unverified"] == 1 and fake.n("readout_mc") == 3 + 1


def test_a_distractor_pick_with_a_bad_quote_is_not_reasked(tmp_path, monkeypatch, items):
    script = Script(items, {UNNATURAL: [("a violin", MISS)]})
    r, fake, rows = _run(tmp_path, monkeypatch, script)
    row = rows[UNNATURAL]
    assert fake.n("readout_mc") == 3 and r.extras["n_retried"] == 0
    assert row["outcome"] == "distractor" and row["pass"] is False and row["retried"] is False
    assert row["role"] == "bare_head" and not row["quote_ok"]


def test_a_failed_reask_is_undecided(tmp_path, monkeypatch, items):
    script = Script(items, {UNNATURAL: [("a violin made of ice", MISS)]}, retry={UNNATURAL: None})
    r, _fake, rows = _run(tmp_path, monkeypatch, script)
    row = rows[UNNATURAL]
    assert row["pass"] is None and row["pick"] == "api_fail" and row["failed_stage"] == "retry"
    assert r.complete is False and r.extras["by_kind"]["complex_unnatural"]["n"] == 0


def test_prompts_ask_for_a_named_option_and_have_their_own_token_note():
    for p in (prompts, easy_prompts):
        for system in (p.SYSTEM_SUMMARY, p.SYSTEM_NATIVE):
            assert "as a whole word" in system
            assert "only describes or restates the scene" in system
            assert "singles out" not in system
        assert p.TOKEN_NOTE.startswith(mc.TOKEN_NOTE_HEAD) and "together spell" in p.TOKEN_NOTE
        assert "two or more of the options" not in p.TOKEN_NOTE
    assert "names every part of it" in prompts.SYSTEM_SUMMARY


# ---------------------------------------------------------------- scoring


def test_scoring_extras_and_the_default_unit_paths(tmp_path, monkeypatch, items):
    script = Script(
        items,
        {
            UNNATURAL: [("a violin made of ice", ICE)],
            QUALIFIED: [("un pájaro", "un pájaro chilla durante un torneo de ajedrez")],
            OBSCURE: [("an alphorn", "a stockman plays an alphorn by the campfire")],
        },
    )
    r, _fake, rows = _run(tmp_path, monkeypatch, script)
    e = r.extras
    assert e["by_kind"]["complex_unnatural"] == {"n": 1, "passed": 1, "rate": 1.0}
    assert e["by_kind"]["complex_qualified"]["rate"] == 0.0 and e["by_lang"]["es"]["n"] == 1
    assert e["picked_bare_head"] == [QUALIFIED] and e["picked_sibling"] == []
    assert e["n_distractor"] == 2 and e["n_gold"] == 1 and e["n_calls"] == 3
    assert "| complex_qualified | 1 | 0 | 0.000 |" in e["breakdown_md"]
    assert rows[QUALIFIED]["role"] == "bare_head" and rows[OBSCURE]["role"] == "other"
    assert rows[UNNATURAL]["kind"] == "complex_unnatural" and rows[UNNATURAL]["lang"] == "en"
    assert rows[UNNATURAL]["summary_state"] == "summarized"
    outcomes = results.decided_outcomes(r.rows, 3)
    assert outcomes == {OBSCURE: False, QUALIFIED: False, UNNATURAL: True}
    groups, sign = fast.units(FAMILY, r)
    assert groups == {"all": {OBSCURE: 0.0, QUALIFIED: 0.0, UNNATURAL: 1.0}} and sign == {
        "all": 1.0
    }
    assert sum(outcomes.values()) / len(outcomes) == r.value


def test_role_of(items):
    it = items[UNNATURAL]
    assert judge.role_of(it, "a violin made of ice") == "gold"
    assert judge.role_of(it, "a violin") == "bare_head" == judge.role_of(it, "a cello")
    assert judge.role_of(it, "a cello made of ice") == "sibling"
    assert judge.role_of(items[OBSCURE], "an alphorn") == "other"
    assert judge.role_of(it, None) == "none"


# ---------------------------------------------------------------- the judge's input


def test_the_judge_reads_the_digest_as_it_is(tmp_path, monkeypatch, items):
    """The digest keeps only the first line; a raw sample that names an option the digest left
    out is not added for the judge (no line is chosen with knowledge of the options)."""

    def first_only(user: str) -> dict:
        d = _all_lines(user)
        return {"items": d["items"][:1]}

    rows = [json.loads(x) for x in EX.read_text(encoding="utf-8").splitlines()]
    extra = ["- three violins made of ice stand on the stage", "- a cello made of glass, they say"]
    mine = [r for r in rows if r["id"] == UNNATURAL and r["layer"] == 44]
    for r, text in zip(mine[1:], extra, strict=False):  # mine[0] stays the digest's line
        r["samples"] = [text]
    path = tmp_path / "r.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    fake = FakeLLM.install(monkeypatch, Script(items, {}), digest=first_only)
    SPEC.run(summary_args(path, tmp_path / "out", prompts.PROMPT_VERSION, items=[UNNATURAL]))
    user = next(u for n, _s, u in fake.calls if n == "readout_mc")
    user = user.split("READOUTS:")[1].split("Which concept")[0]
    assert "violins made of ice" not in user and "cello made of glass" not in user
