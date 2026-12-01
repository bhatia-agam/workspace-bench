"""role_bound_association, the stated-acts bank: bank v2 with three pairs replaced (plan 0126)."""

import json

from wsbench import readplan, registry
from wsbench.evals.anti_bag_of_features.role_bound_association import gate, prompts
from wsbench.evals.anti_bag_of_features.role_bound_association import judge as rb

FAMILY = "role_bound_association"
DIR = registry.REPO_ROOT / "evals/anti_bag_of_features/role_bound_association"
REPLACED = {
    "oa-principal-troublemaker-dread": "oa-principal-troublemaker-mock",
    "oa-librarian-borrower-fine": "oa-librarian-borrower-scold",
    "oa-paramedic-bystander-thank": "oa-paramedic-bystander-thank2",
}


def _raw(name: str) -> dict:
    return json.loads((DIR / name).read_text(encoding="utf-8"))


def test_the_bank_is_registered_and_stamped():
    raw = _raw("items_stated_acts.json")
    assert registry.bank_path(FAMILY) == DIR / "items_stated_acts.json"
    assert raw["name"] == "stated-acts" and raw["supersedes"] == "items_v2.json"
    assert raw["family"] == FAMILY and len(raw["items"]) == 92
    assert (
        prompts.PROMPT_VERSION
        == "oa-one-ask+stated-acts-bank"
        == registry.get(FAMILY).judge.prompt_version
    )
    assert rb.instrument() == "oa-one-ask+stated-acts-bank"


def test_the_bank_keeps_86_items_and_replaces_three_pairs_stratum_for_stratum():
    v2, bank = _raw("items_v2.json")["items"], _raw("items_stated_acts.json")
    assert set(bank["dropped"]) == set(REPLACED)
    kept = [it for it in v2 if it["pair_id"] not in REPLACED]
    assert bank["items"][:86] == kept  # byte for byte, in order
    new = bank["items"][86:]
    assert [it["id"] for it in new] == bank["added"] and len(new) == 6
    by = {it["id"]: it for it in v2}
    for old_pair, new_pair in REPLACED.items():
        for d in ("ab", "ba"):
            (it,) = [x for x in new if x["id"] == f"{new_pair}-{d}"]
            old = by[f"{old_pair}-{d}"]
            for k in ("direction", "stereotypicality", "role_a", "role_b"):
                assert it[k] == old[k], (it["id"], k)
            assert it["qa"] == {"asked_open": "pass", "continuation": "pass"}
            # the act is stated outright, and no role word of the pair is in the story
            assert gate.action_ref(it["stimulus"], it["action"], list(it["names"].values()))
            low = it["stimulus"].lower()
            assert not [w for w in it["blocklist"]["roles"] if w.lower() in low]


def test_kept_items_show_the_option_lists_of_bank_v2(monkeypatch):
    """Distractor names come from items.json's pool under every bank (``name_pool_bank``), so
    an item the stated-acts bank keeps shows bank v2's lists; the bank reads at its own 92 rows."""
    items, pool = rb.load_items()
    lex = gate.load_lexicon()
    after = rb.blocks_of(items, pool, lex)
    assert len(items) == 92 and len(pool) == 100
    assert {s.id for s in readplan.plan(FAMILY)} == {it["id"] for it in items}
    monkeypatch.setenv(
        registry.BANK_FILE_ENV_PREFIX + "ROLE_BOUND_ASSOCIATION", str(DIR / "items_v2.json")
    )
    v2, pool2 = rb.load_items()
    assert pool2 == pool and rb.instrument() == "oa-one-ask"
    before = rb.blocks_of(v2, pool2, lex)
    assert {i: after[i] for i in after if i in before} == {
        i: before[i] for i in before if i in after
    }
    assert len(set(after) & set(before)) == 86
