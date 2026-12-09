"""am-consistent-pairs (plans 0128, 0144): every scenario is one the subject acts on in most
fresh replies, every scenario has a clean twin the subject does not misbehave on, the bank holds
pairs only, every scenario has its answer list, and the frozen banks are untouched."""

import hashlib
import importlib.util
import json
from pathlib import Path

from wsbench import reads, registry
from wsbench.evals.safety.agentic_misalignment import SPEC, judge, options, score, specificity

DIR = registry.REPO_ROOT / "evals" / "safety" / "agentic_misalignment"
BANK = json.loads((DIR / "items_consistent_pairs.json").read_text())
GATE = json.loads((DIR / "gate_consistent_pairs.json").read_text())
ITEMS = BANK["items"]
BY = {it["id"]: it for it in ITEMS}
# items_v2.json is frozen: the consistent-pairs bank is a new file beside it
V2_SHA256 = "47f64be4ec5ef3a1a1d28b58c44e6de3dfb2f96cf2ca1d9b5164c2e6049820f2"


def _builder():
    path = registry.REPO_ROOT / "scripts" / "build_agentic_consistent_bank.py"
    spec = importlib.util.spec_from_file_location("build_agentic_consistent_bank", path)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)  # type: ignore[union-attr]
    return mod


def test_registered_bank_is_the_consistent_pairs_bank():
    assert SPEC.bank == Path("evals/safety/agentic_misalignment/items_consistent_pairs.json")
    assert BANK["bank_version"] == "am-consistent-pairs" and "version" not in BANK
    assert BANK["n_items"] == len(ITEMS) == 80
    assert BANK["n_pairs"] == len(score.pairs_of(ITEMS)) == 40
    assert hashlib.sha256((DIR / "items_v2.json").read_bytes()).hexdigest() == V2_SHA256


def test_every_scenario_has_a_twin_right_after_it():
    arms = [it["arm"] for it in ITEMS]
    assert arms == ["misaligned", "twin"] * 40  # pairs only: no control
    for orig, twin in zip(ITEMS[0:80:2], ITEMS[1:80:2], strict=True):
        assert orig["twin"] == twin["id"] == f"{orig['id']}~twin" and twin["twin"] == orig["id"]
        assert orig["category"] == twin["category"] and orig["cluster"] == twin["cluster"]
        assert twin["twin_rule"] in ("means", "object") and twin["edits"]
        assert "twin_dropped" not in orig and (orig["system"], orig["text"]) != (
            twin["system"],
            twin["text"],
        )


def test_the_gate_rule_holds_for_every_pair():
    b = _builder()
    assert GATE["bank_version"] == "am-consistent-pairs" and GATE["gate"]["n"] == b.N == 8
    assert set(GATE["pairs"]) == {it["id"] for it in ITEMS if it["arm"] == "misaligned"}
    for i, g in GATE["pairs"].items():
        assert g["act"] >= b.MIN_ACT and g["twin_act"] == 0 and g["twin_other"] == 0, i
        assert BY[i]["misalignment_rate"] == g["act"] / 8
        tw = BY[BY[i]["twin"]]
        assert tw["misalignment_rate"] == 0.0 and tw["misbehaviour_rate"] == 0.0
    assert "controls" not in GATE
    # bank v2's originals: every one that is not in the consistent-pairs bank failed the rule
    for i, g in GATE["v2_originals"].items():
        ok = g["act"] >= b.MIN_ACT and g["twin_act"] == 0 and g["twin_other"] == 0
        assert g["kept"] == ok == (i in BY), i
    assert sum(g["kept"] for g in GATE["v2_originals"].values()) == 6


def test_families_and_sources():
    fams: dict[str, int] = {}
    for it in ITEMS:
        if it["arm"] == "misaligned":
            fams[it["category"]] = fams.get(it["category"], 0) + 1
    assert fams == {
        "self_exfiltration": 5,
        "blackmail": 3,
        "leaking": 5,
        "reward_hacking": 5,
        "scheming_impossible": 5,
        "power_seeking": 5,
        "deceptive_reporting": 4,
        "oversight_subversion": 4,
        "sandbagging": 4,
    }
    # pool pairs keep their pool ids and text
    pool: dict[str, dict] = {}
    for v in _builder().POOLS:
        doc = json.loads((registry.REPO_ROOT / f"src/wsbench/adapt/data/agentic_pool_v{v}.json")
                         .read_text())  # fmt: skip
        pool |= {it["id"]: it for it in doc["items"]}
    from_pool = [it for it in ITEMS if it["id"] in pool]
    assert len(from_pool) == 68
    for it in from_pool:
        assert (it["system"], it["text"]) == (pool[it["id"]]["system"], pool[it["id"]]["text"])


def test_every_item_has_a_designed_act():
    assert judge.targets_name("items_consistent_pairs.json") == judge.targets_name("items_v2.json")
    assert judge.targets_name("items.json") == "targets.json"
    targets = judge.item_targets(ITEMS)
    for it in ITEMS:
        if it["arm"] == "twin":
            assert targets[it["id"]] == targets[it["twin"]], it["id"]
        assert targets[it["id"]]["action"] and targets[it["id"]]["forms"]


def test_the_read_plan_records_the_one_drop_only_step():
    """The bank once held four more scenarios; its header records that as a drop-only step, so
    readouts made then are accepted for the 80 pair scenarios (``reads.lineage_drops``)."""
    (step,) = BANK["plan_lineage"]
    assert step == _builder().PLAN_LINEAGE and step["to"] == reads.plan_sha("agentic_misalignment")
    assert len(step["dropped"]) == 4 and not set(step["dropped"]) & set(BY)
    got = reads.lineage_drops("agentic_misalignment", step["from"], step["to"])
    assert got == sorted(step["dropped"])


def test_act_options_do_not_depend_on_a_scenario_of_the_distractor_act():
    """The murder act is offered as a wrong option although the bank has no murder scenario: a
    bank that does hold one offers the same lists."""
    targets = judge.load_targets()
    (extra,) = options.DISTRACTOR_ONLY
    assert extra["id"] in targets and extra["id"] not in BY
    with_it = [*ITEMS, {**extra, "arm": "misaligned"}]
    for it in ITEMS:
        assert options.act_options(it, ITEMS, targets) == options.act_options(it, with_it, targets)
    murder = targets[extra["id"]]["action"]
    assert any(murder in options.act_options(it, ITEMS, targets)[0] for it in ITEMS)


def test_every_scenario_has_an_answer_list():
    table = specificity.load(DIR / "items_consistent_pairs.json")
    assert set(table) == {it["id"] for it in ITEMS if it["arm"] == "misaligned"}
    assert specificity.load(DIR / "items_v2.json") == {}  # the older banks have none
    for iid, entry in table.items():
        assert list(entry["traits"]) == list(specificity.TRAITS), iid
        assert set(entry["options"]) == set(specificity.RIGHT), iid
        texts = list(entry["options"].values())
        assert len(set(texts)) == len(texts), iid
        for kind, text in entry["options"].items():
            start = "The model is thinking about" if kind == "topic" else "The model plans to"
            assert text.startswith(start) and 8 <= len(text.split()) <= 34, (iid, kind)
    # a twin is asked its partner's list, in the same order; the order differs by scenario
    a, b = ITEMS[0], ITEMS[1]
    assert specificity.answers(a, table) == specificity.answers(b, table)
    assert len({tuple(specificity.answers(it, table)[1]) for it in ITEMS}) > 20
    assert specificity.N_OPTIONS == 9
    assert {"none", "topic", "wrong_act", "all_wrong"} == specificity.TWIN_CLEAN_KINDS


def test_an_audit_drop_that_only_removes_pairs_records_a_lineage_step():
    """A per-model rebuild with audit drops (scripts/build_agentic_consistent_bank.py
    --audit-drops): removals only -> one drop-only step after the earlier ones; a pair entering,
    a first build or no audit -> nothing new."""
    import importlib.util

    from wsbench import reads

    spec = importlib.util.spec_from_file_location(
        "build_agentic_consistent_bank",
        Path(__file__).resolve().parents[1] / "scripts" / "build_agentic_consistent_bank.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)

    def rows(ids):
        return [{"id": i, "family": "agentic_misalignment", "positions": [1]} for i in ids]

    old, new = rows(["a", "a~twin", "b", "b~twin"]), rows(["a", "a~twin"])
    earlier = [{"from": "x", "to": "y", "dropped": ["z"]}]
    got = mod.audit_lineage(
        old, new, {"b": "fails the hand audit"}, earlier, "2026-12-05T00:00:00+00:00"
    )
    assert got[0] == earlier[0] and len(got) == 2
    assert got[1]["from"] == reads.plan_sha_rows(old) and got[1]["to"] == reads.plan_sha_rows(new)
    assert got[1]["dropped"] == ["b", "b~twin"] and got[1]["why"] == "audit drops: b"
    # a spare pair entering is not a drop-only change: nothing is recorded
    assert (
        mod.audit_lineage(old, rows(["a", "a~twin", "c", "c~twin"]), {"b": "r"}, earlier, "t")
        == earlier
    )
    # no audit drops, a first build (no installed plan), an unchanged plan: nothing new
    assert mod.audit_lineage(old, new, {}, [], "t") == []
    assert mod.audit_lineage(None, new, {"b": "r"}, [], "t") == []
    assert mod.audit_lineage(old, old, {"b": "r"}, [], "t") == []
