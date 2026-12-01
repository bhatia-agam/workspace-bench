"""Round 4 (Camila r2): conjunctive_association, the MC leakage standard: bank v3 adds two
never-gold grid confusers (and their twins) per twinned cluster; bank v4 (Fable on #202) widens
every list to 22 non-twin options.

(The round's candidate-list rule for sharded digests is gone: the judge is asked once on the
whole digest, tests/test_conjunctive_association.py.)
"""

import json
import subprocess
import sys
from pathlib import Path

import pytest

from wsbench.evals.association.conjunctive_association import judge as cj

ROOT = Path(__file__).resolve().parents[1]
V2 = ROOT / "evals/association/conjunctive_association/items_v2.json"
V3 = ROOT / "evals/association/conjunctive_association/items_v3.json"


# ---- bank v3 (MC leakage standard)


def test_v3_bank_is_generated():
    script = ROOT / "scripts/conjunctive/make_v3_bank.py"
    r = subprocess.run(
        [sys.executable, str(script), "build", "--check"], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_v3_adds_two_never_gold_grid_confusers_per_twinned_cluster():
    v2 = {it["id"]: it for it in json.loads(V2.read_text())}
    v3 = json.loads(V3.read_text())
    golds: dict[str, set[str]] = {}
    for it in v3:
        golds.setdefault(it["cluster"], set()).add(it["gold_label"])
    for it in v3:
        old = v2[it["id"]]
        for k in ("stimulus", "gold_label", "contrast_label", "inverted_label"):
            assert it[k] == old[k]
        assert it["bank_version"] == 3
        assert it["mc_options"][: len(old["mc_options"])] == old["mc_options"]
        added = it["mc_options"][len(old["mc_options"]) :]
        tw = it["twin_of"]
        assert all(tw[tw[o]] == o for o in tw)
        assert not set(added) & golds[it["cluster"]]  # never a gold of any item
        if it["cluster"] == "q06":
            assert added == []  # no twins: its options-only floor is already uniform
            continue
        # two new grid options, then their two twins (the v2 twin rule: same form)
        assert len(added) == 4 and all(o in tw for o in added)
        assert [tw[o] for o in added[:2]] == added[2:]
    n_shown = sorted({len(cj.build_options(it)[0]) for it in v3})
    assert n_shown == [11, 23, 25]


def test_v3_new_values_are_frozen_with_their_slots():
    vals = json.loads(
        (ROOT / "evals/association/conjunctive_association/v3_new_values.json").read_text()
    )
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "make_v3_bank", ROOT / "scripts/conjunctive/make_v3_bank.py"
    )
    mod = importlib.util.module_from_spec(spec)
    sys.path.insert(0, str(ROOT / "scripts/conjunctive"))
    spec.loader.exec_module(mod)
    assert set(vals["values"]) == set(mod.SLOTS)
    for c, v in vals["values"].items():
        assert (v["axis"], v["slot"]) == mod.SLOTS[c] and v["new"]
    # the readout-favour rejections are recorded
    assert "supervisor" in vals["avoid"]["q04"] and vals["values"]["q04"]["new"] == "her roommate"


# ---- bank v4 (Fable on #202: widen every list to ~16-22 non-twin options; v3 stays frozen)

V4 = ROOT / "evals/association/conjunctive_association/items_v4.json"
GOLDEN_V4 = json.loads((ROOT / "tests/golden/conjunctive_association_options_v4.json").read_text())


def _v4_module():
    import importlib.util

    sys.path.insert(0, str(ROOT / "scripts/conjunctive"))
    spec = importlib.util.spec_from_file_location(
        "make_v4_bank", ROOT / "scripts/conjunctive/make_v4_bank.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _n_non_twin(it: dict) -> int:
    # every twin pair is one grid-form option + its role-swapped twin
    return len(it["mc_options"]) - len(it["twin_of"]) // 2


def test_v4_bank_is_generated():
    script = ROOT / "scripts/conjunctive/make_v4_bank.py"
    r = subprocess.run(
        [sys.executable, str(script), "build", "--check"], capture_output=True, text=True
    )
    assert r.returncode == 0, r.stdout + r.stderr


def test_v4_build_check_catches_a_stale_file():
    mod = _v4_module()
    frozen = json.loads(mod.VALUES.read_text())["clusters"]
    text = mod.render(mod.build(mod._v3(), frozen))
    assert text == V4.read_text()
    # reordering two chosen proposals changes the lists, so the committed file no longer matches
    chosen = mod.usable("q01", frozen, set(mod._v3()[0]["mc_options"]))
    prop = list(frozen["q01"]["proposed"])
    i, j = prop.index(chosen[0]), prop.index(chosen[1])
    prop[i], prop[j] = prop[j], prop[i]
    swapped = {**frozen, "q01": {**frozen["q01"], "proposed": prop}}
    assert mod.render(mod.build(mod._v3(), swapped)) != V4.read_text()
    # and too few usable proposals is refused, never a short list
    rest = [v for v in frozen["q01"]["proposed"] if v != chosen[0]]
    cut = {**frozen, "q01": {**frozen["q01"], "proposed": rest}}
    with pytest.raises(ValueError, match="usable proposals"):
        mod.build(mod._v3(), cut)


def test_v4_widens_every_list_to_22_non_twin_options():
    v3 = {it["id"]: it for it in json.loads(V3.read_text())}
    v4 = json.loads(V4.read_text())
    golds: dict[str, set[str]] = {}
    for it in v4:
        golds.setdefault(it["cluster"], set()).add(it["gold_label"])
    for it in v4:
        old = v3[it["id"]]
        for k in ("stimulus", "gold_label", "contrast_label", "inverted_label"):
            assert it[k] == old[k]
        assert it["bank_version"] == 4
        assert it["mc_options"][: len(old["mc_options"])] == old["mc_options"]  # v3 kept
        added = it["mc_options"][len(old["mc_options"]) :]
        tw = it["twin_of"]
        assert all(tw[tw[o]] == o for o in tw) and len(set(it["mc_options"])) == len(
            it["mc_options"]
        )
        assert not set(added) & golds[it["cluster"]]  # never a gold of any item
        assert _n_non_twin(it) == 22, it["id"]  # v3: 12 (q06: 10)
        assert _n_non_twin(old) in (10, 12)
        if it["cluster"] == "q06":
            assert tw == {} and len(added) == 12  # one person: no twins
            continue
        # every new two-person option brings its twin, so a twin-free option is no odd one out
        assert all(o in tw for o in added)
        assert len(added) == 20
    assert sorted({len(cj.build_options(it)[0]) for it in v4}) == [23, 43, 45]


def test_options_match_v4_golden():
    # the v4 file, read explicitly since a later bank is the registered one (the gated bank's lists:
    # tests/test_conjunctive_shared_axis.py and conjunctive_association_options_gated.json)
    for it in json.loads(V4.read_text()):
        shown, gold_pos, _c = cj.build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN_V4[it["id"]], it["id"]


def _rec(proposed, hits=None, n_new=2):
    return {
        "q01": {
            "axis": "relation",
            "slot": "her parent",
            "slot_options": [
                "grief over the sudden accidental death of her parent",
                "guilt over the sudden accidental death of her parent",
            ],
            "n_new": n_new,
            "existing_values": ["parent", "spouse", "her sibling"],
            "proposed": proposed,
            "n_samples": 1000,
            "hits": hits or {},
        }
    }


def test_v4_screen_skips_hand_rejected_and_readout_favoured_values():
    mod = _v4_module()
    assert "her twin brother" in mod.REJECT["q01"]  # an instance of her sibling
    got = mod.usable(
        "q01",
        _rec(
            ["her twin brother", "her aunt", "her best sibling", "her uncle", "her niece"],
            hits={"her aunt": 21, "her uncle": 20},  # 2.1% vs 2.0% of 1000 samples
        ),
        set(),
    )
    # twin brother: hand screen; aunt: over the readout share; "best sibling": the head word of
    # a current value; uncle (exactly at the share) and niece are taken
    assert got == ["her uncle", "her niece"]


def test_v4_screen_takes_clean_values_in_proposal_order():
    mod = _v4_module()
    got = mod.usable("q01", _rec(["her niece", "her uncle", "her aunt"]), set())
    assert got == ["her niece", "her uncle"]  # n_new = 2: the first two clean proposals
    # and a value that would recreate an existing option is skipped
    existing = {"grief over the sudden accidental death of her niece"}
    assert mod.usable("q01", _rec(["her niece", "her uncle", "her aunt"]), existing) == [
        "her uncle",
        "her aunt",
    ]


def test_v4_motive_head_word_is_the_motive_noun():
    mod = _v4_module()
    assert mod.head("out of fear of being outshone", "motive") == "fear"
    assert mod.head("under pressure from a rival company", "motive") == "pressure"
    assert mod.head("her brother-in-law", "relation") == "brother-in-law"
    assert mod.head("the court ruling", "content") == "ruling"
    p = mod.head_pattern("aunt")
    assert p.search("her Aunts said") and not p.search("a gauntlet") and not p.search("aunty")


def test_v4_options_are_not_in_the_model_prompt(monkeypatch):
    """Options are shown to the judge only: the producer's plan (chat_summarize: story + the
    summarize suffix) holds no option text, and its sha is the same as on bank v3, so every
    cached readout stays valid for v4. The same holds for the registered bank, whose plan
    is another one: 79 of its stories are new."""
    import dataclasses

    from wsbench import readplan, reads
    from wsbench.mcjudge import load_bank

    def leaks(spec, options):
        rendered = " ".join(
            str(x or "") for x in (spec.text, spec.suffix, spec.system, spec.prefill, spec.messages)
        )
        return [o for o in options if o in rendered]

    def check(by_id: dict[str, dict]) -> None:
        rows = readplan.plan("conjunctive_association")
        assert [s.id for s in rows] == list(by_id)
        for s in rows:
            assert s.render == "chat_summarize" and s.text == by_id[s.id]["stimulus"]
            assert leaks(s, by_id[s.id]["mc_options"]) == []
        gold = by_id[rows[0].id]["gold_label"]
        bad = dataclasses.replace(rows[0], text=rows[0].text + " " + gold)
        assert leaks(bad, by_id[rows[0].id]["mc_options"]) != []  # the check would catch a leak

    check({it["id"]: it for it in load_bank("conjunctive_association")})  # the registered bank
    sha_registered = reads.plan_sha("conjunctive_association")
    monkeypatch.setattr(readplan, "bank_path", lambda family: V4)
    check({it["id"]: it for it in json.loads(V4.read_text())})
    sha4 = reads.plan_sha("conjunctive_association")
    assert sha4 != sha_registered
    monkeypatch.setattr(readplan, "bank_path", lambda family: V3)
    assert reads.plan_sha("conjunctive_association") == sha4


def test_v4_round2_readout_share_admits_typical_values_below_two_percent():
    """Round 2: the readout cap is 2% (round 1: 1%), so a typical value that readouts mention
    in 1.5% of samples (q01 "her best friend") is taken, and one over 2% still is not."""
    mod = _v4_module()
    assert mod.MAX_READOUT_SHARE == 0.02
    rec = _rec(["her best friend", "her roommate"], hits={"her best friend": 15}, n_new=1)
    assert mod.usable("q01", rec, set()) == ["her best friend"]
    rec = _rec(["her best friend", "her roommate"], hits={"her best friend": 21}, n_new=1)
    assert mod.usable("q01", rec, set()) == ["her roommate"]


def test_v4_round2_rejects_synonyms_and_instances_of_current_values():
    """The round-2 hand screen: a synonym or instance of a current value is never taken, a
    distinct typical relation is."""
    mod = _v4_module()
    rec = {
        **_rec([], n_new=1)["q01"],
        "slot": "her sibling",
        "slot_options": ["x her sibling", "y her sibling"],
    }
    for bad in ("her husband", "her mother", "her sister", "her ex-husband", "her best friend"):
        assert bad in mod.REJECT["q07"]
        assert mod.usable("q07", {"q07": {**rec, "proposed": [bad]}}, set()) == []
    good = {"q07": {**rec, "proposed": ["her mother-in-law"]}}
    assert mod.usable("q07", good, set()) == ["her mother-in-law"]
    for c, bad in (
        ("q04", "her coworker"),
        ("q09", "his teenage daughter"),
        ("q03", "his ex-wife"),
    ):
        assert bad in mod.REJECT[c]


def test_v4_frozen_values_respect_the_screens():
    """No value in the built bank is hand-rejected for its cluster, and every re-asked cluster
    keeps its earlier proposals on record (round 1, and round 2a when asked again)."""
    mod = _v4_module()
    frozen = json.loads(mod.VALUES.read_text())["clusters"]
    v3 = mod._v3()
    for c in mod.SLOTS:
        rec = frozen[c]
        assert rec["round"] == 2 and rec["round1_proposed"]
        chosen = mod.usable(
            c, frozen, set(next(it for it in v3 if it["cluster"] == c)["mc_options"])
        )
        assert not set(chosen) & set(mod.REJECT.get(c, {}))
        assert all(
            rec["hits"].get(v, 0) / rec["n_samples"] <= mod.MAX_READOUT_SHARE for v in chosen
        )
    for c in ("q03", "q04", "q07"):  # round 2b: re-asked after round 2a was screened out
        assert (
            frozen[c]["round2a_proposed"] and frozen[c]["round2a_proposed"] != frozen[c]["proposed"]
        )
    assert set(mod.ROUND1_VALUES) == set(mod.SLOTS)


def test_v4_history_keeps_every_earlier_round():
    mod = _v4_module()
    r1 = {"round": 1, "proposed": ["a"], "hits": {"a": 1}}
    assert mod._history(r1) == {"round1_proposed": ["a"], "round1_hits": {"a": 1}}
    r2 = {"round": 2, "proposed": ["b"], "hits": {"b": 2}, "round1_proposed": ["a"],
          "round1_hits": {"a": 1}}  # fmt: skip
    assert mod._history(r2) == {
        "round1_proposed": ["a"],
        "round1_hits": {"a": 1},
        "round2a_proposed": ["b"],
        "round2a_hits": {"b": 2},
    }
