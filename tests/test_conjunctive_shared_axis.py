"""conjunctive_association bank v6 + comp-v6 (Camila, 2026-11-20: "use distractors for the third
axis and then rejudge everything"): every part of an option must be stated, shared parts
included, and each list carries the shared part's other values as distractors.

This bank (Agam, 2026-11-28: "make sure every question has 176 options"), the registered bank: v6
with q03 (+8) and q06 (22 -> 176) brought to the size of the other clusters; v6 stays frozen.
Its 100 items passed a gate on the subject model (``qa.model_gate``): 21 keep their v6 id and
story, 79 have a new story under a new id (``<v6 id>2``), one of them (q08_i2) another answer.
"""

import hashlib
import importlib.util
import json
import re
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import write_jsonl

from wsbench import reads, registry
from wsbench.evals.association.conjunctive_association import judge, prompts, score
from wsbench.mc import CANNOT
from wsbench.mcjudge import load_bank

ROOT = Path(__file__).resolve().parents[1]
V4 = ROOT / "evals/association/conjunctive_association/items_v4.json"
V6 = ROOT / "evals/association/conjunctive_association/items_v6.json"
SCRIPT = ROOT / "scripts/conjunctive/make_v6_bank.py"
GOLDEN_V6 = json.loads((ROOT / "tests/golden/conjunctive_association_options_v6.json").read_text())
# sha256 of the family's plan rows before the bank moved to v6 (main 030dd09): every readout
# file made for bank v4 declares it
PLAN_SHA_V4 = "8de78629e9e58daf639c08a4c006dd2ae6887ec854f58341235d79691c47af55"
GATED = ROOT / "evals/association/conjunctive_association/items_gated.json"
# this bank's stories (and item ids) may be replaced: a registered item is picked at run time, here
# the first one whose gold is "envy at her closest friend's recent promotion"
Q02_GOLD = "envy at her closest friend's recent promotion"
_V4_IDS = {it["id"] for it in json.loads(V4.read_text())}
Q02A = min(  # an id bank v4 holds too, if one is left (the cache test below switches banks)
    (it["id"] for it in json.loads(GATED.read_text()) if it["gold_label"] == Q02_GOLD),
    key=lambda i: i not in _V4_IDS,
)
SCRIPT_GATED = ROOT / "scripts/conjunctive/make_gated_bank.py"
GOLDEN_GATED = json.loads(
    (ROOT / "tests/golden/conjunctive_association_options_gated.json").read_text()
)
V6_SHA = "7a7f94239fa68ec41ea2003a134164e19586d08dec7efe44e36f2fed43717b8e"
# the 21 items that keep their v6 id and story ("story": "kept"); the other 79 have a new story
# and the id "<v6 id>2" ("story": "new")
KEPT_IDS = [
    "q01_b", "q01_c", "q01_e", "q01_j", "q02_a", "q03_b", "q03_c", "q03_d", "q03_e", "q04_b",
    "q04_d", "q04_e", "q04_f", "q04_g", "q04_h", "q06_a", "q06_b", "q07_a", "q10_a", "q10_c",
    "q10_e",
]  # fmt: skip
# the one item whose answer is not its v6 item's: another option of the same (q08) list
Q08_I2 = "q08_i2"
Q08_I2_GOLD = (
    "the intent to sabotage a colleague's demonstration out of fear of being outshone, while "
    "believing he has begun to suspect"
)
# a word of a story, as scripts/conjunctive/make_gated_bank.py with_story reads it
STORY_WORD = re.compile(r"[a-z]+(?:-[a-z]+)*")


def _mod(script: Path = SCRIPT):
    sys.path.insert(0, str(ROOT / "scripts/conjunctive"))
    spec = importlib.util.spec_from_file_location(script.stem, script)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _v4() -> dict[str, dict]:
    return {it["id"]: it for it in json.loads(V4.read_text())}


def _v6() -> list[dict]:
    return json.loads(V6.read_text())


def _gated() -> list[dict]:
    return json.loads(GATED.read_text())


# ---------------------------------------------------------------- the bank
def test_v6_bank_is_generated_and_older_banks_are_untouched():
    r = subprocess.run([sys.executable, str(SCRIPT), "build", "--check"], capture_output=True)
    assert r.returncode == 0, r.stdout + r.stderr
    frozen = ("items.json", "items_v2.json", "items_v3.json", "items_v4.json", "items_v5.json")
    rel = registry.family_rel("conjunctive_association")
    r = subprocess.run(
        ["git", "diff", "--quiet", "HEAD", "--", *(str(rel / f) for f in frozen)], cwd=ROOT
    )
    assert r.returncode == 0  # frozen banks are never edited in place


def test_v6_keeps_v4_ids_stimuli_and_read_plan_and_gated_keeps_21_stories(monkeypatch):
    """Bank v6 (loaded explicitly) is read exactly as bank v4 was. The registered bank keeps
    the id and story of the 21 items marked ``"story": "kept"``; the other 79 have a new story
    under a new id (``<v6 id>2``), so the registered read plan is no longer bank v4's."""
    v4, v6 = _v4(), _v6()
    assert [it["id"] for it in v6] == list(v4)
    keep = ("stimulus", "asked_question", "gold_label", "contrast_label", "inverted_label",
            "cell", "credit", "read_position")  # fmt: skip
    for it in v6:
        old = v4[it["id"]]
        assert all(it[k] == old[k] for k in keep), it["id"]
        # v4's twin pairs are kept; the variants' pairs are added (2026-11-21)
        assert {k: it["twin_of"][k] for k in old["twin_of"]} == old["twin_of"]
        assert it["bank_version"] == 6
        assert it["mc_options"][: len(old["mc_options"])] == old["mc_options"]  # v4 kept, in order
    # the registered bank, item by item against v6 (same order)
    gated = load_bank("conjunctive_association")
    assert gated == _gated() and len(gated) == len(v6) == 100
    kept_ids = []
    for old, it in zip(v6, gated, strict=True):
        assert it["read_position"] == old["read_position"] and it["cluster"] == old["cluster"]
        if it["story"] == "kept":
            kept_ids.append(it["id"])
            assert all(it[k] == old[k] for k in ("id", *keep)), it["id"]
        else:
            assert it["story"] == "new" and it["id"] == old["id"] + "2", it["id"]
            assert it["id"] not in v4 and it["stimulus"] != old["stimulus"]
    assert kept_ids == KEPT_IDS and len(kept_ids) == 21
    assert reads.plan_sha("conjunctive_association") != PLAN_SHA_V4  # 79 other stories are read
    # bank v6, loaded explicitly: v4's ids and v4's read plan (its readout files stay valid)
    monkeypatch.setenv("WSB_BANK_FILE_CONJUNCTIVE_ASSOCIATION", str(V6))
    assert [it["id"] for it in load_bank("conjunctive_association")] == list(v4)
    assert reads.plan_sha("conjunctive_association") == PLAN_SHA_V4


def test_every_item_with_a_shared_axis_gets_its_distractors():
    mod = _mod()
    v4, v6 = _v4(), _v6()
    golds: dict[str, set[str]] = {}
    for it in v6:
        golds.setdefault(it["cluster"], set()).add(it["gold_label"])
    n_with = 0
    for it in v6:
        old, c = v4[it["id"]], it["cluster"]
        added = it["mc_options"][len(old["mc_options"]) :]
        if c == "q06":  # no shared scored part: the v4 item with another bank_version
            assert added == [] and "shared_axis" not in it and "shared_axis_labels" not in it
            assert {**it, "bank_version": 4} == old
            continue
        n_with += 1
        sa, labels = it["shared_axis"], it["shared_axis_labels"]
        slot = mod.SLOTS[sa["slot"]]
        assert slot["cluster"] == c and sa["value"] == slot["core"] and sa["axis"] == slot["axis"]
        assert len(labels) == len(sa["distractor_values"]) == mod.N_NEW == 3
        # each one is the gold with ONLY the shared part changed
        for v, lab in zip(sa["distractor_values"], labels, strict=True):
            assert lab == it["gold_label"].replace(mod.slot_text(slot), mod.slot_text(slot, v))
            assert lab != it["gold_label"] and lab in added
        # balance: every non-twin option of the list has the same number of variants, so the
        # gold is not found by counting (10 gold cells + 12 never-gold cells, 3 values each)
        grid = [o for o in old["mc_options"] if mod.is_grid(c, o)]
        twins = [o for o in old["mc_options"] if not mod.is_grid(c, o)]
        assert len(grid) == 22 and len(twins) in (20, 22)
        assert len(added) == 3 * (len(grid) + len(twins))
        added_grid, added_twins = added[:66], added[66:]
        variants = {
            o: [mod.substitute(mod.SLOTS[mod.slot_of(o, c)], o, v)
                for v in _doc_values(mod, it, mod.slot_of(o, c))]
            for o in grid
        }  # fmt: skip
        assert sorted(added_grid) == sorted(x for vs in variants.values() for x in vs)
        assert not set(added) & golds[c]  # never the gold of any item
        assert len(set(it["mc_options"])) == len(it["mc_options"])
        # 2026-11-21: no option statistic separates the original shared value from the others.
        # The list is four copies of the v4 list, one per value: every variant of a twinned
        # option has its own twin (the twin with the same value), so each value stands in the
        # same number of options, of twins and of never-gold cells
        tw = it["twin_of"]
        assert all(tw[tw[o]] == o for o in tw) and set(tw) <= set(it["mc_options"])
        for o in grid:
            sid = mod.slot_of(o, c)
            for v, o_k in zip(_doc_values(mod, it, sid), variants[o], strict=True):
                if o in old["twin_of"]:
                    assert tw[o_k] == mod.twin_substitute(sid, old["twin_of"][o], v)
                    assert tw[o_k] in added_twins
                else:
                    assert o_k not in tw  # a one-person option has no twin, nor do its variants
        assert sorted(added_twins) == sorted(tw[x] for x in added_grid if x in tw)
        blocks = [old["mc_options"], *(
            added_grid[k * 22 : (k + 1) * 22] + added_twins[k * len(twins) : (k + 1) * len(twins)]
            for k in range(3)
        )]  # fmt: skip
        assert {len(b) for b in blocks} == {len(old["mc_options"])}
        assert {sum(x in tw for x in b) for b in blocks} == {2 * len(twins)}
    assert n_with == 90


def _doc_values(mod, it: dict, slot_id: str) -> list[str]:
    """The slot's values as the bank holds them (from an item whose gold carries the slot)."""
    for other in _v6():
        sa = other.get("shared_axis")
        if sa and other["cluster"] == it["cluster"] and sa["slot"] == slot_id:
            return sa["distractor_values"]
    raise AssertionError(slot_id)


def test_cluster_lists_are_identical_and_shown_lists_end_with_cannot_tell():
    by: dict[str, set[tuple[str, ...]]] = {}
    for it in _v6():  # the v6 file, read explicitly (another bank is registered)
        by.setdefault(it["cluster"], set()).add(tuple(it["mc_options"]))
        shown, gold_pos, contrast_pos = judge.build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN_V6[it["id"]], it["id"]
        assert shown[-1] == CANNOT and shown.count(CANNOT) == 1
        assert len(set(shown)) == len(shown)  # no duplicate option
        assert shown[gold_pos - 1] == it["gold_label"]
        assert shown[contrast_pos - 1] == it["contrast_label"]
        pos = judge.shared_axis_positions(it, shown)
        assert {shown[p - 1] for p in pos} == set(it.get("shared_axis_labels", []))
        assert gold_pos not in pos and len(shown) not in pos
    assert all(len(v) == 1 for v in by.values())  # one list per cluster, as in v2..v4
    assert sorted({len(judge.build_options(it)[0]) for it in _v6()}) == [23, 169, 177]


def test_frozen_values_passed_every_screen():
    mod = _mod()
    doc, v4 = mod._doc(), mod._v4()
    for sid, slot in mod.SLOTS.items():
        rec = doc["slots"][sid]
        vals = mod.usable(doc, v4, sid)
        opts = mod.cluster_options(v4, slot["cluster"])
        items = mod.slot_items(v4, sid)
        assert len(vals) == 3 and items
        for v in vals:
            assert mod.lint(sid, v, opts, set()) is None
            assert rec["distinct"][v] == "distinct"
            assert rec["scene"]["implied_by"][v] == []  # no draw of any item found it implied
            assert v not in mod.REJECT.get(sid, {})
        assert not rec["scene"].get("failed_calls")
        assert set(rec["scene"]["gold_implied"]) == {it["id"] for it in items}
    # a value some item's story does imply is never used (q02_a's friend works at her firm)
    assert doc["slots"]["q02"]["scene"]["implied_by"]["her coworker's"]
    assert "her coworker's" not in mod.usable(doc, v4, "q02")
    # the lint: a synonym-by-qualifier, another shape, a word of another part
    q02 = mod.cluster_options(v4, "q02")
    assert mod.lint("q02", "her best friend's", q02, set()) is not None  # "friend" again
    assert mod.lint("q02", "a colleague", q02, set()) is not None  # not a possessive
    assert mod.lint("q10", "her spouse", mod.cluster_options(v4, "q10"), set()) is not None
    assert mod.lint("q02", "her younger sister's", q02, {"sister"}) is not None  # taken


def test_build_refuses_a_slot_without_enough_screened_values():
    mod = _mod()
    doc, v4 = mod._doc(), mod._v4()
    assert mod.render(mod.build(v4, doc)) == V6.read_text()
    cut = json.loads(json.dumps(doc))
    for v in mod.usable(doc, v4, "q10"):
        cut["slots"]["q10"]["scene"]["implied_by"][v] = ["q10_a"]
    q10 = cut["slots"]["q10"]
    rest = [v for v in q10["proposed"] if not q10["scene"]["implied_by"].get(v)]
    for v in rest[1:]:  # leave fewer than three
        cut["slots"]["q10"]["distinct"][v] = "overlap"
    with pytest.raises(ValueError, match="usable values"):
        mod.build(v4, cut)
    unscreened = json.loads(json.dumps(doc))
    unscreened["slots"]["q02"]["scene"]["failed_calls"] = ["q02_a"]
    with pytest.raises(ValueError, match="failed calls"):
        mod.build(v4, unscreened)


# ---------------------------------------------------------------- the gated bank
def test_gated_bank_is_generated_and_v6_is_untouched():
    r = subprocess.run([sys.executable, str(SCRIPT_GATED), "build", "--check"], capture_output=True)
    assert r.returncode == 0, r.stdout + r.stderr
    assert hashlib.sha256(V6.read_bytes()).hexdigest() == V6_SHA  # frozen byte for byte
    assert registry.bank_path("conjunctive_association") == GATED


def test_every_gated_item_shows_177_options():
    """The golden is keyed by item id: regenerate it when the bank's items change, with
    ``json.dumps({it["id"]: {"shown": s, "gold_pos": g} for it in bank for s, g, _c in
    [judge.build_options(it)]}, indent=1, ensure_ascii=False) + "\\n"``."""
    by: dict[str, set[tuple[str, ...]]] = {}
    bank = load_bank("conjunctive_association")
    assert bank == _gated() and len(bank) == 100 and len({it["id"] for it in bank}) == 100
    assert set(GOLDEN_GATED) == {it["id"] for it in bank}
    for it in bank:
        assert it["bank_version"] == 7
        by.setdefault(it["cluster"], set()).add(tuple(it["mc_options"]))
        shown, gold_pos, contrast_pos = judge.build_options(it)
        assert {"shown": shown, "gold_pos": gold_pos} == GOLDEN_GATED[it["id"]], it["id"]
        assert len(shown) == 177 and len(set(shown)) == 177  # 176 options + cannot tell
        assert shown[-1] == CANNOT and shown.count(CANNOT) == 1
        assert shown[gold_pos - 1] == it["gold_label"]
        assert shown[contrast_pos - 1] == it["contrast_label"]
        pos = judge.shared_axis_positions(it, shown)
        assert {shown[p - 1] for p in pos} == set(it["shared_axis_labels"]) and len(pos) == 3
        assert gold_pos not in pos and len(shown) not in pos
    assert len(by) == 10 and all(len(v) == 1 for v in by.values())  # one list per cluster
    assert all(sum(it["cluster"] == c for it in bank) == 10 for c in by)  # 10 items a cluster
    chance = score.mean_chance(judge.build_options(it)[0] for it in bank)
    assert chance == pytest.approx(1 / 177)
    assert "177" in score.CHANCE_LABEL and "asked once" in score.CHANCE_LABEL


def _cluster_lists(bank: list[dict]) -> dict[str, list[str]]:
    """``cluster -> its one option list`` (every item of a cluster holds the same list)."""
    return {it["cluster"]: it["mc_options"] for it in bank}


def test_gated_changes_only_the_q03_and_q06_lists():
    """The lists are compared by cluster (this bank's stories and ids are replaced; its lists are
    v6's but for q03 and q06). Every item has its v6 item's answer, except q08_i2, whose answer is
    another option of the same list that no v6 item had."""
    v6, gated = _v6(), _gated()
    old, new = _cluster_lists(v6), _cluster_lists(gated)
    assert set(new) == set(old)
    added = {"q03": 8, "q06": 154}
    for c, opts in new.items():
        assert opts[: len(old[c])] == old[c]  # v6 kept, in order
        assert len(opts) - len(old[c]) == added.get(c, 0) and len(opts) == 176
    golds6 = {(it["cluster"], it["gold_label"]) for it in v6}
    answer = ("gold_label", "contrast_label", "inverted_label", "cell", "credit")
    moved = []
    for was, it in zip(v6, gated, strict=True):  # same order: gated[k] is v6[k], or its new story
        assert it["gold_label"] in it["mc_options"] and it["contrast_label"] in it["mc_options"]
        assert it["gold_label"] != it["contrast_label"]
        if all(it[k] == was[k] for k in answer):
            assert (it["cluster"], it["gold_label"]) in golds6
            continue
        moved.append(it["id"])
        assert (it["cluster"], it["gold_label"]) not in golds6  # a gold option no v6 item had
        assert it["gold_label"] in was["mc_options"] and it["gold_label"] == Q08_I2_GOLD
        assert it["story"] == "new" and was["id"] == "q08_i"
        # every answer field went with it
        fields = (*answer, "shared_axis_labels", "axis_concepts", "blocklist")
        assert all(it[k] != was[k] for k in fields)
        assert it["inverted_label"] == it["twin_of"][it["gold_label"]]
        assert len(it["shared_axis_labels"]) == 3 and set(it["shared_axis_labels"]) <= set(
            it["mc_options"]
        )
    assert moved == [Q08_I2]
    assert len({(it["cluster"], it["gold_label"]) for it in gated}) == 100  # one answer each


def test_gated_stories_are_21_kept_and_79_new_ten_per_cluster():
    gated = _gated()
    assert [it["id"] for it in gated if it["story"] == "kept"] == KEPT_IDS
    assert sum(it["story"] == "kept" for it in gated) == 21
    assert sum(it["story"] == "new" for it in gated) == 79
    v6_ids = {it["id"] for it in _v6()}
    assert all((it["id"] in v6_ids) == (it["story"] == "kept") for it in gated)
    per_cluster: dict[str, int] = {}
    for it in gated:
        per_cluster[it["cluster"]] = per_cluster.get(it["cluster"], 0) + 1
        assert it["id"].startswith(it["cluster"] + "_")
    assert per_cluster == {f"q{n:02d}": 10 for n in range(1, 11)}


def test_every_gated_item_passed_the_model_gate():
    """``qa.model_gate``: the subject model's answers to the item's question. A kept (v6) story
    needs 3 of 5 samples right; a new story the greedy answer and 4 of 5 samples."""
    for it in _gated():
        gate = it["qa"]["model_gate"]
        assert set(gate) == {"greedy", "samples_right", "samples"}, it["id"]
        assert gate["samples"] == 5 and isinstance(gate["greedy"], bool), it["id"]
        assert gate["samples_right"] <= 5
        if it["story"] == "kept":
            assert gate["samples_right"] >= 3, it["id"]
        else:
            assert gate["greedy"] is True and gate["samples_right"] >= 4, it["id"]


def test_no_new_gated_story_holds_a_blocklist_word():
    """The builder's rule (``with_story``): the lower-cased whole words of a new story, none of
    them in the item's ``blocklist["block"]``."""
    n = 0
    for it in _gated():
        if it["story"] != "new":
            continue
        n += 1
        used = set(STORY_WORD.findall(it["stimulus"].lower()))
        assert sorted(w for w in it["blocklist"]["block"] if w in used) == [], it["id"]
    assert n == 79
    # the check would catch one: a blocklist word put into a story is found
    it = next(x for x in _gated() if x["story"] == "new")
    word = it["blocklist"]["block"][0]
    assert word in set(STORY_WORD.findall(f"{it['stimulus']} {word}.".lower()))


def test_q06_gold_with_another_holder_is_a_shared_axis_pick():
    holders = ("her spouse's", "her closest friend's", "her parent's")
    q06 = [it for it in _gated() if it["cluster"] == "q06"]
    assert len(q06) == 10
    for it in q06:
        opts = judge.build_options(it)
        shown, gold_pos, _c = opts
        assert it["shared_axis"]["axis"] == "holder" and it["shared_axis"]["value"] == "her"
        assert it["shared_axis"]["distractor_values"] == list(holders)
        gold = it["gold_label"]
        assert gold.startswith("her ")
        labels = [h + gold[len("her") :] for h in holders]  # the gold, held by someone else
        assert it["shared_axis_labels"] == labels
        for lab in labels:
            assert judge.classify_pick(it, opts, shown.index(lab) + 1) == "shared_axis"
        assert judge.classify_pick(it, opts, gold_pos) == "gold"
        assert judge.classify_pick(it, opts, len(shown)) == "cannot_tell"
    # 11 things x 4 states x 4 holders, each holder in a quarter of the list
    opts = q06[0]["mc_options"]
    assert [sum(o.startswith(h + " ") for o in opts) for h in holders] == [44] * 3
    assert len(opts) == 176  # the other 44 are "her" own


def test_q03_new_options_are_the_swapped_form_and_never_a_gold():
    form = re.compile(r"^his neighbor's (\w+) while awaiting (.+) concerning him$")
    old = _cluster_lists(_v6())["q03"]
    old_twins = next(it["twin_of"] for it in _v6() if it["cluster"] == "q03")
    golds = {it["gold_label"] for it in _gated()}
    q03 = [it for it in _gated() if it["cluster"] == "q03"]
    assert len(q03) == 10
    for it in q03:
        added = it["mc_options"][len(old) :]
        assert len(added) == 8 and all(form.match(o) for o in added)
        assert len({form.match(o).groups() for o in added}) == 8  # 4 states x 2 events
        assert len({form.match(o).group(1) for o in added}) == 4
        assert not set(added) & golds  # never the gold of any item
        assert not set(added) & set(it["shared_axis_labels"]) and it["twin_of"] == old_twins
        opts = judge.build_options(it)
        for o in added:
            assert judge.classify_pick(it, opts, opts[0].index(o) + 1) == "distractor"


# ---------------------------------------------------------------- the prompt
def test_prompt_requires_every_part_shared_parts_included():
    # comp-one-call: comp-v6's rules in half the words, with two more worked examples
    assert prompts.PROMPT_VERSION == "comp-one-call"
    for system in (prompts.SYSTEM, prompts.SYSTEM_SUMMARY):
        # every part, in ONE statement, whichever part the options share
        assert "only if ONE readout statement, by itself, states EVERY part of it:" in system
        assert "Never combine parts from different statements." in system
        assert (
            "a statement that leaves a part out, or has something else in its place, does not "
            "state the option, however well the rest matches" in system
        )
        # the qualifier rule (2026-11-21, as ruled): a qualifier inside a part need not be
        # repeated but must not be contradicted, UNLESS two listed options differ only in it
        assert (
            "need not be repeated, but must not be contradicted, unless two listed options "
            "differ only in it: then the statement must say which." in system
        )
        assert "need not be repeated either" not in system  # the contradiction is gone
        assert "Every other qualifier" not in system  # nor the over-strict reading
        assert system.count("need not be repeated") == 1
        assert (
            '"a man grieving his wife\'s death" states "grief over the sudden accidental death '
            'of her spouse"' in system
        )
        assert '"A neighbor ruined her manuscript" states neither' in system
        assert 'nor the "deliberately" option' in system
        assert '"a man grieving a death in the family" does not state' in system
        assert "(it does not say whose)" in system
        assert '"envy at a colleague\'s promotion" does not state' in system
        # the swapped-roles rule: the direction must be shown
        assert "Several options are the same description with the two people swapped." in system
        assert (
            "with the roles reversed it states the swapped option; with no direction it states "
            "neither." in system
        )
        # comp-one-call's two worked examples: dread while awaiting, and an unjudged suspicion
        assert '"anxiously waiting" names dread while awaiting' in system
        assert (
            '"She suspects the job has gone to someone else" does not say whether she is right, '
            "so it states neither" in system
        )
        assert '"her unconfirmed but accurate suspicion that the job offer has already' in system
        assert '"her mistaken belief that the job offer has already been settled"' in system
        # the comp-v2..v5 exemption and its phrasing are gone everywhere
        assert "need not be restated" not in system
        assert "distinguishing" not in system and "differs from the other options" not in system
        assert "that by itself states every part of the option you pick" in system


def test_stamp_carries_the_bank_version():
    v6 = _v6()
    assert judge.bank_stamp(v6) == "+bank-v6" == prompts.BANK_STAMPS[6]
    assert judge.bank_stamp(_gated()) == "+bank-gated" == prompts.BANK_STAMPS[7]
    assert judge.bank_stamp(load_bank("conjunctive_association")) == "+bank-gated"  # the registered
    with pytest.raises(SystemExit):
        judge.bank_stamp([v6[0], _gated()[1]])
    assert judge.bank_stamp(list(_v4().values())) == ""
    with pytest.raises(SystemExit):
        judge.bank_stamp([v6[0], _v4()["q01_b"]])
    assert "shared_axis" in score.PICKS


# ---------------------------------------------------------------- the judge
def _file(tmp_path, text):
    return write_jsonl(
        tmp_path / "r.jsonl", [{"id": Q02A, "layer": 44, "pos": 50, "samples": [text]}]
    )


def _answers(main):
    """A responder: the preflight probe gets its own answer, every judge call ``main(user)``."""
    return lambda system, user: {"a": 1} if user.startswith("Return") else main(user)


def _item(iid: str) -> dict:
    return next(it for it in load_bank("conjunctive_association") if it["id"] == iid)


def test_a_shared_axis_distractor_pick_fails_as_shared_axis(tmp_path, fake_llm, mk_args):
    it = _item(Q02A)
    shown, _gold, _c = judge.build_options(it)
    text = "envy at her younger sister's promotion"
    pick = shown.index("envy at her younger sister's recent promotion") + 1
    assert pick in judge.shared_axis_positions(it, shown)
    fake = fake_llm(_answers(lambda u: {"choice": pick, "quote": text}))
    res = judge.run(mk_args(_file(tmp_path, text), items=[Q02A], allow_missing=True))
    row = res.rows[0]
    assert row["pick"] == "shared_axis" and row["correct"] is False and res.value == 0.0
    assert res.extras["breakdown"]["shared_axis"] == 1
    assert res.config["prompt_version"] == "comp-one-call+bank-gated+ask1"
    assert len([1 for _s, u in fake.calls if not u.startswith("Return")]) == 1  # asked once


def test_old_cached_calls_never_answer_the_new_prompt(tmp_path, fake_llm, mk_args, monkeypatch):
    """A comp-v5 cache row (same call key, same readouts) is a miss under comp-v6 and later:
    the fingerprint holds the prompt version, the system prompt and the user message (the
    option list), and each of the three moved."""
    text = "envy at a colleague's promotion"
    path = _file(tmp_path, text)
    it = _item(Q02A)
    gold = judge.build_options(it)[1]
    args = mk_args(path, items=[Q02A], allow_missing=True)

    def n_new_calls() -> int:
        fake = fake_llm(_answers(lambda u: {"choice": gold, "quote": text}))
        judge.run(args)
        return len([1 for _s, u in fake.calls if not u.startswith("Return")])

    # 1. the old instrument fills the cache: version comp-v5, the old exemption sentence
    old_system = prompts.SYSTEM.replace(
        "states EVERY part of it:",
        "states EVERY part in which it differs from the other options:",
    )
    assert old_system != prompts.SYSTEM
    with monkeypatch.context() as m:
        m.setattr(judge, "PROMPT_VERSION", "comp-v5")
        m.setattr(judge, "SYSTEM", old_system)
        assert n_new_calls() == 1  # one ask (the quote is found: no re-ask)
        assert n_new_calls() == 0  # the old instrument replays its own cache
    # 2. the new instrument, same out dir, same call keys: nothing replays
    assert n_new_calls() == 1 and n_new_calls() == 0
    # 3. each moved part alone already misses: the version, the system prompt, the option list
    with monkeypatch.context() as m:
        m.setattr(judge, "PROMPT_VERSION", "comp-v5")
        assert n_new_calls() == 1
    with monkeypatch.context() as m:
        m.setattr(judge, "SYSTEM", old_system)
        assert n_new_calls() == 1
    in_v4 = Q02A in _V4_IDS  # bank v4 can only be asked about an item id it holds
    if in_v4:
        with monkeypatch.context() as m:
            m.setenv("WSB_BANK_FILE_CONJUNCTIVE_ASSOCIATION", str(V4))
            assert n_new_calls() == 1  # bank v4's list: another user message, asked anew
    keys = [json.loads(ln)["key"] for ln in (args.out / "cells.jsonl").read_text().splitlines()]
    # every row under ONE call key, told apart by fingerprint only
    assert keys.count(Q02A) == len(keys) == 4 + in_v4


# ---------------------------------------------------------------- the ATI entry
def test_ati_entry_is_the_two_reader_gate_on_the_gated_bank(real_families):
    """The text-blind list of the gated bank is a gate of its own (plan 0141: Qwen3.6-27B and
    Claude Opus, three draws each, judged by this eval's judge), not a restamp: the 20 questions
    neither reader gets. The restamp script of the bank before it (comp-v6) says so and exits."""
    from wsbench.baselines import text_inversion as ti

    e = ti.subset_entry("conjunctive_association")
    assert e["instrument"] == prompts.PROMPT_VERSION and "restamped_from" not in e
    assert e["panel"] == "panel-qwen-opus" and e["status_order"] == ["qwen", "opus"]
    assert e["bank_sha"] == ti.bank_fingerprint("conjunctive_association")
    assert len(e["ids"]) == e["n_ati"] == 20 and e["n_invertible"] == 80 and e["n_bank"] == 100
    assert set(e["ids"]) <= {it["id"] for it in _gated()}
    assert sum(it["id"] in KEPT_IDS for it in _gated() if it["id"] in e["ids"]) == 2
    script = ROOT / "scripts/ati_restamp_conj_v6.py"
    r = subprocess.run([sys.executable, str(script), "--check"], capture_output=True, text=True)
    assert r.returncode == 1 and "restamp STALE: no restamped_from record" in r.stdout


def test_an_adaptation_reports_the_bank_it_ports():
    """``adapt.run.bank_rel`` names the file ``store.original_bank`` reads (bank v4's lists),
    not the registered bank; for a family without an override, the registered bank."""
    from wsbench.adapt import run, store

    rel = registry.family_rel("conjunctive_association")
    assert store.ADAPT_SOURCE_BANKS["conjunctive_association"] == "items_v4.json"
    assert run.bank_rel("conjunctive_association") == (rel / "items_v4.json").as_posix()
    assert registry.frozen_bank_path("conjunctive_association").name == "items_gated.json"
    # the registered bank keeps its number, 7; a set ports bank 4's lists and records 4
    assert {it["bank_version"] for it in _gated()} == {7}
    assert run.bank_version("conjunctive_association") == 4
    assert run.bank_rel("poetry") == (
        registry.frozen_bank_path("poetry").relative_to(registry.REPO_ROOT).as_posix()
    )
