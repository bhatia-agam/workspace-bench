"""Review of #202 round 4: the MC leakage standard read under each family's own pass rule.

1. role_bound_association distractors-v3.1: no distractor action is an instance of the gold (or
   the reverse): "overcharged" beside the gold "cheated" (oa-shopowner-supplier-cheat, whose
   cached readouts call the cheating overcharging) or "billed" (oa-mechanic-driver-bill).
2. A guesser's ``family_rule`` is read against uniform chance under the SAME rule
   (``family_chance``), never against the per-draw uniform. conjunctive_association is asked
   once per item (no majority of draws, no shards, no candidate lists), so its guessers are read
   per draw against the per-draw floor (1/176 on the gated bank); role_bound_association keeps a
   rule of its own (the direction pair).
3. The conjunctive topic guesser reads a per-item line written from the STORY (topic-v4), not
   topic-v3's option-shared line, which told it nothing the options-only guesser lacked.
"""

import importlib
import importlib.util
import json
import sys
from pathlib import Path

import pytest

from wsbench import registry
from wsbench.baselines import lucky_guessing as lg
from wsbench.evals.anti_bag_of_features.role_bound_association import gate, judge
from wsbench.evals.association.conjunctive_association import prompts as cp
from wsbench.mcjudge import load_bank

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _all_families():
    for name in lg.BUILDERS:
        spec = registry.family_module(name).SPEC
        registry.FAMILIES.setdefault(spec.name, spec)


def _script(name, path):
    spec = importlib.util.spec_from_file_location(name, ROOT / path)
    mod = importlib.util.module_from_spec(spec)
    sys.modules[name] = mod
    spec.loader.exec_module(mod)
    return mod


# ---------------------------------------------------------------- 1. role_bound instances


def _pair(pid):
    return [it for it in judge.load_items()[1] if it["pair_id"] == pid]


@pytest.mark.parametrize(
    ("pid", "actions"),
    [
        # the oa-v3 lists the review cited (too lenient: an instance of the gold was a distractor)
        ("oa-shopowner-supplier-cheat", ["overcharged", "suspected", "distrusted", "resented"]),
        ("oa-mechanic-driver-bill", ["overcharged", "cheated", "fined", "reassured"]),
        ("oa-accountant-client-deceive", ["overcharged", "warned", "distrusted", "blamed"]),
    ],
)
def test_an_instance_of_the_gold_action_is_rejected(pid, actions):
    rbd = _script("rbd3_r5", "scripts/role_bound_distractors_v3.py")
    roles = judge.distractors_v3()[pid]["roles"]
    bad = rbd.lint(_pair(pid), roles, actions, gate.load_lexicon())
    assert any("'overcharged' is a way of doing" in b for b in bad), bad


@pytest.mark.parametrize(
    "pid", ["oa-tourist-local-ask", "oa-waiter-customer-apologize", "oa-mechanic-driver-bill"]
)
def test_unrelated_actions_stay_allowed(pid):
    # too strict would be a ban on the word itself: "overcharged" stays a fair distractor where
    # the gold is no cheating or billing, and "cheated" stays beside "billed" (not an instance)
    rbd = _script("rbd3_r5", "scripts/role_bound_distractors_v3.py")
    v = judge.distractors_v3()[pid]
    assert rbd.lint(_pair(pid), v["roles"], v["actions"], gate.load_lexicon()) == []
    if pid != "oa-mechanic-driver-bill":
        assert "overcharged" in v["actions"]
    else:
        assert "cheated" in v["actions"] and "overcharged" not in v["actions"]


def test_the_repaired_pairs_keep_their_roles_and_clean_actions():
    before = {
        "oa-shopowner-supplier-cheat": ["suspected", "distrusted", "resented"],
        "oa-mechanic-driver-bill": ["cheated", "fined", "reassured"],
        "oa-accountant-client-deceive": ["warned", "distrusted", "blamed"],
    }
    doc = json.loads(
        (ROOT / "evals/anti_bag_of_features/role_bound_association/distractors_v3.json").read_text()
    )
    assert doc["version"] == "distractors-v3.1"
    for pid, kept in before.items():
        acts = judge.distractors_v3()[pid]["actions"]
        assert acts[:3] == kept and len(acts) == 4 and "overcharged" not in acts
    bank = judge.load_items()[1]
    lex = gate.load_lexicon()
    for it in bank:
        if it["pair_id"] == "oa-shopowner-supplier-cheat":
            b = judge.build_block_v3(it, bank, lex)
            assert "overcharged" not in b.actions and b.actions[0] == "cheated"


# ---------------------------------------------------------------- 2. each family's own rule


RB = "role_bound_association"  # the one family with a rule of its own (the direction pair)


def test_conjunctive_is_read_per_draw_against_the_per_draw_floor():
    # asked once per item: no multi-draw rule, so the family's chance is the per-draw floor
    assert "conjunctive_association" not in lg.FAMILY_RULES
    items = lg.build_family("conjunctive_association")
    assert lg.analytic_floor(items) == pytest.approx(1 / 176)  # the gated bank: 176 options a list
    assert lg.family_chance("conjunctive_association", items) == lg.analytic_floor(items)
    (row,) = lg.standard(
        "conjunctive_association", {"blind": {"mean": 0.04, "analytic_floor": 1 / 176}}
    )
    assert row["rule"] == "mean" and row["chance"] == 1 / 176 and row["pass"]
    # a family with a rule of its own reads it against that rule's chance
    rb = lg.build_family(RB)
    assert lg.family_chance(RB, rb) < lg.analytic_floor(rb)


def _entry(**kw):
    base = {"mean": 0.080, "analytic_floor": 0.048, "family_rule": 0.07, "family_chance": 0.0073}
    return {**base, **kw}


def test_the_per_draw_reading_no_longer_passes_a_failing_rule_rate():
    # too lenient (round 4): per-draw mean 0.080 vs per-draw uniform 0.048 + 5 "passed" ...
    e = _entry()
    assert e["mean"] <= e["analytic_floor"] + lg.STANDARD_POINTS
    # ... while the family's own rule, read against its own chance, fails
    (row,) = lg.standard(RB, {"blind": e, "uniform": _entry()})
    assert row["rule"] == "family_rule" and row["chance"] == 0.0073
    assert row["line"] == pytest.approx(0.0573) and not row["pass"]


def test_a_rule_rate_within_five_points_of_the_rules_chance_passes():
    # too strict would be to read the rule rate against the per-draw floor's line from above
    # or to demand the rule rate sit at chance: 0.05 against 0.0073 + 0.05 passes
    (row,) = lg.standard(RB, {"topic": _entry(family_rule=0.05)})
    assert row["pass"]
    # a family without a rule reads the per-draw mean against the per-draw floor
    (row,) = lg.standard("user_modeling", {"blind": {"mean": 0.05, "analytic_floor": 0.008}})
    assert row["rule"] == "mean" and row["pass"]
    (row,) = lg.standard("user_modeling", {"blind": {"mean": 0.12, "analytic_floor": 0.008}})
    assert not row["pass"]


def test_a_floor_without_its_rule_chance_is_refused():
    with pytest.raises(ValueError, match="re-measure"):
        lg.standard(RB, {"blind": {"mean": 0.08, "analytic_floor": 0.05}})


# ---------------------------------------------------------------- frozen floors


def test_frozen_conjunctive_floors_are_bank_gated_read_per_draw():
    """The frozen floors belong to the registered instrument (comp-one-call, the gated bank: 176
    options in every list) and are read per draw against the per-draw floor: no ``family_rule``, no
    candidate-list (``*_cands``) entries. Until evals/baselines/lucky_guessing.json is refrozen on
    the gated bank its conjunctive entry is stale and ``lg.floors()`` drops it (a KeyError here).
    """
    e = lg.floors()["conjunctive_association"]
    assert cp.PROMPT_VERSION == "comp-one-call"
    assert {v["instrument"] for v in e.values() if isinstance(v, dict)} == {
        cp.PROMPT_VERSION + "+bank-gated"
    }
    assert not [v for v in e if v.endswith("_cands")]
    assert e["topic"]["topics"] == "topic-v4"
    rows = lg.standard("conjunctive_association", e)
    assert [(r["variant"], r["rule"]) for r in rows] == [
        ("blind", "mean"),
        ("described", "mean"),
        ("topic", "mean"),
    ]
    for r in rows:
        assert r["value"] == e[r["variant"]]["mean"]
        assert r["chance"] == pytest.approx(1 / 176)


# ---------------------------------------------------------------- 3. topic-v4


def test_conjunctive_topic_lines_come_from_the_story_per_item():
    doc = json.loads((lg.TOPICS_DIR / "conjunctive_association.json").read_text())
    assert doc["version"] == "topic-v4" and doc["source"] == "story_strict"
    assert doc["screen_prompt"]
    by_cluster: dict[str, set[str]] = {}
    for iid, t in doc["topics"].items():
        by_cluster.setdefault(iid.split("_")[0], set()).add(t)
    # too vacuous before (topic-v3): one option-shared line per cluster
    assert sum(len(v) for v in by_cluster.values()) >= 60
    assert all(len(v) >= 3 for v in by_cluster.values())


def test_conjunctive_topic_lines_name_no_answer_word_of_their_cluster():
    mt = _script("make_topics_r5", "scripts/baselines/make_topics.py")
    doc = json.loads((lg.TOPICS_DIR / "conjunctive_association.json").read_text())
    items = load_bank("conjunctive_association")
    for it in items:
        assert mt.hits(doc["topics"][it["id"]], mt.cluster_banned(mt_fam(), items, it)) == []
    # the lint bites on an answer word of a sibling item (too lenient: per-item words only)
    q01 = [x for x in items if x["cluster"] == "q01"]
    assert mt.hits("A spouse after a sudden death", mt.cluster_banned(mt_fam(), items, q01[0]))


def mt_fam():
    return "conjunctive_association"
