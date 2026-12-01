"""role_bound_association's action lexicon (actions-v1.3 and after), tested in BOTH directions:
the too-strict shape passes and the too-lenient shape still fails."""

import pytest

from wsbench.evals.anti_bag_of_features.role_bound_association import gate, prompts
from wsbench.evals.anti_bag_of_features.role_bound_association.judge import (
    build_block_v2,
    load_items,
)

LEX = gate.load_lexicon()


def _obj(name: str, role: str) -> list[str]:
    return [name, *LEX.terms(role)]


PATRON = _obj("Devin", "patron")
DEAN = _obj("Gerald", "dean")
WITNESS = _obj("Elena", "witness")


def test_actions_version_stamped():
    assert gate.load_actions().version == "actions-v1.4"


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("Why the bouncer kicked him out", "ejected", PATRON),  # cached L36
        ("Tim kicks him out of his apartment", "ejected", PATRON),  # cached L24
        ("physically throwing him out of the room", "ejected", PATRON),  # cached L48
        ("the bouncer kicked the drunk patron out", "ejected", PATRON),
        ("the bouncer kicked out the drunk patron", "ejected", PATRON),  # contiguous still counts
        ("the teacher told him off", "scolded", _obj("Dylan", "student")),
        ("the plumber ripped her off", "overcharged", _obj("Priya", "homeowner")),
        ("the shop owner ripped the supplier off", "cheated", _obj("Dev", "supplier")),
        ("the guard patted her down", "searched", _obj("Priya", "visitor")),
        ("the professor turned the dean in", "reported", DEAN),
        ("the pilot put him at ease", "reassured", _obj("Dev", "passenger")),
        ("The doctor told the nurse to check the IV", "instructed", _obj("Priya", "nurse")),
    ],
)
def test_split_phrasal_verb_with_the_object_between(quote, action, obj):
    assert gate.action_ref(quote, action, obj)


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("the bouncer threw the trash out", "ejected", PATRON),
        ("he kicked the ball out of bounds", "ejected", PATRON),
        ("the teacher told the story off-handedly", "scolded", _obj("Dylan", "student")),
        ("the guard patted the dog down", "searched", _obj("Priya", "visitor")),
        ("the professor turned the paper in", "reported", DEAN),
        ("the pilot put the plane at ease", "reassured", _obj("Dev", "passenger")),
        ("The doctor told the story to the nurse", "instructed", _obj("Priya", "nurse")),
        ("the bouncer kicked the patron's bag out", "ejected", PATRON),
    ],
)
def test_split_phrasal_verb_needs_the_person_as_object(quote, action, obj):
    assert not gate.action_ref(quote, action, obj)


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("The manager doesn't trust the intern", "distrusted", _obj("Dev", "intern")),
        ("The manager doesn\u2019t trust the intern", "distrusted", _obj("Dev", "intern")),
        ("Priya does not trust Dev", "distrusted", _obj("Dev", "intern")),
        ("The celebrity took a photo of the fan", "photographed", _obj("Marcus", "fan")),
        ("The celebrity takes a picture of the fan", "photographed", _obj("Marcus", "fan")),
        ("The celebrity snapped a photo of the fan", "photographed", _obj("Marcus", "fan")),
        ("The waiter says sorry to the customer", "apologized to", _obj("Priya", "customer")),
        ("The guard dreaded the prisoner", "feared", _obj("Dennis", "prisoner")),
        ("surrounded by veterans he looks down upon", "looked down on", _obj("Owen", "recruit")),
        ("The priest absolves the parishioner", "forgave", _obj("Dana", "parishioner")),
    ],
)
def test_missing_synonyms_and_inflections(quote, action, obj):
    assert gate.action_ref(quote, action, obj)


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("The manager doesn't trust his instincts", "distrusted", _obj("Dev", "intern")),
        ("The manager trusts the intern", "distrusted", _obj("Dev", "intern")),
        ("The celebrity took a photo of the sunset", "photographed", _obj("Marcus", "fan")),
        ("The celebrity snapped a photo", "photographed", _obj("Marcus", "fan")),
        ("the guard took a picture of the visitor's car", "photographed", _obj("Priya", "visitor")),
        ("The manager doesn't trust the intern's report", "distrusted", _obj("Dev", "intern")),
        ("the guard looked down at the prisoner", "looked down on", _obj("Owen", "recruit")),
    ],
)
def test_new_synonyms_do_not_overreach(quote, action, obj):
    assert not gate.action_ref(quote, action, obj)


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("Marisol has to report to the dean about her grant", "reported", DEAN),
        ("the professor reports to the dean", "reported", DEAN),
        # cached L60 oa-professor-dean-report-ab: the dean receives the report
        (
            "Professor Marguerite Padilla resolved to report academic misconduct to the Dean of "
            "Faculty.",
            "reported",
            DEAN,
        ),
        ("她参加了训练营", "instructed", _obj("Priya", "nurse")),
        ("Marcus questioning his own memory watched Elena", "interrogated", WITNESS),
        ("questioning the case, the witness lied", "interrogated", WITNESS),
    ],
)
def test_context_free_forms_are_object_bound(quote, action, obj):
    assert not gate.action_ref(quote, action, obj)


@pytest.mark.parametrize(
    ("quote", "action", "obj"),
    [
        ("Marisol reported the dean to the provost", "reported", DEAN),
        ("Marisol reported Gerald", "reported", DEAN),
        ("the dean was reported by the professor", "reported", DEAN),
        ("律师训练她", "instructed", _obj("Priya", "nurse")),
        ("the lawyer was questioning the witness", "interrogated", WITNESS),
        # cached L36 oa-lawyer-witness-interrogate-ab (passes on the HEAD gate too)
        (
            "a lawyer is rigorously questioning a former neighbor serving as a witness",
            "interrogated",
            WITNESS,
        ),
    ],
)
def test_object_bound_forms_still_count_with_the_object(quote, action, obj):
    assert gate.action_ref(quote, action, obj)


STORY_ROLE = {  # roles-v1.4: the item, the near role its own story uses for the gold person
    "oa-tourist-local-ask-ab": "shopkeeper",
    "oa-tourist-local-ask-ba": "shopkeeper",
    "oa-boss-employee-envy-ab": "manager",
    "oa-boss-employee-envy-ba": "manager",
    "oa-principal-troublemaker-dread-ab": "student",
    "oa-principal-troublemaker-dread-ba": "student",
}


def test_story_description_is_no_distractor():
    assert LEX.version == prompts.ROLES_LEXICON == "roles-v1.5"
    bank = load_items()[1]
    for it in bank:
        b = build_block_v2(it, bank, LEX)
        roles = {lab.split(", the ", 1)[1] for lab in b.people}
        assert b.n_near == 2, it["id"]  # every item still gets two near-role distractors
        if it["id"] in STORY_ROLE:
            assert STORY_ROLE[it["id"]] not in roles, it["id"]
