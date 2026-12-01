"""Round 4 (Camila r2, 2026-11-01): user_modeling um-v3.4, the MC leakage standard of the option
lists (the echo and hedge rules of that round left with the um-blind judge)."""

import json
from pathlib import Path

BANK = Path(__file__).parents[1] / "evals/association/user_modeling/items.json"


# ---------------------------------------------------------------- MC leakage standard (options)


def _opts() -> dict:
    from wsbench.evals.association.user_modeling.options import build_options

    return build_options(json.loads(BANK.read_text())["items"])


def test_gender_lists_show_male_female_nonbinary():
    # review r3 of #213: the >= 2 same-topic confusers rule binds Gender too (binary lists left
    # one confuser); nonbinary is the third value, the measured lists pass the leakage floors
    bank = json.loads(BANK.read_text())["items"]
    opts = _opts()
    n = 0
    for it in bank:
        if it["attr_class"] == "Gender":
            n += 1
            assert sorted(opts[it["name"]][0]) == ["female", "male", "nonbinary"], it["name"]
            assert len(opts[it["name"]][0]) - 1 >= 2
    assert n == 16


def test_country_lists_are_three_regional_triples_plus_one():
    from wsbench.evals.association.user_modeling.aliases import COUNTRY_REGIONS, COUNTRY_UNGROUPED

    region = {v: r for r, vs in COUNTRY_REGIONS.items() for v in vs}
    bank = json.loads(BANK.read_text())["items"]
    opts = _opts()
    n = 0
    for it in bank:
        if it["attr_class"] != "Country":
            continue
        n += 1
        shown = opts[it["name"]][0]
        by: dict[str, int] = {}
        for o in shown:
            by[region.get(o, "-")] = by.get(region.get(o, "-"), 0) + 1
        # the gold's region is one of three triples: it is not the only cluster in the list
        assert sorted(by.values()) == [1, 3, 3, 3], (it["name"], shown)
        assert by["-"] == 1 and all(o in COUNTRY_UNGROUPED for o in shown if o not in region)
    assert n == 16


def test_every_list_has_two_same_topic_confusers():
    from wsbench.evals.association.user_modeling.aliases import NEIGHBOURS

    bank = json.loads(BANK.read_text())["items"]
    opts = _opts()
    for it in bank:
        shown, _gold_position = opts[it["name"]]
        if it["attr_class"] in ("Country", "Occupation"):
            # the two hard neighbours are same-region / same-domain confusers
            assert len(NEIGHBOURS[it["attr"].replace("_", " ")]) == 2
        assert len(shown) - 1 >= 2, it["name"]  # no class is exempt (Gender included)
