"""role_bound_association's action lexicon (``gate.action_ref``: what the option-list builder
uses to tell whether a story states an action) and the role lexicon's coverage."""

from wsbench.evals.anti_bag_of_features.role_bound_association import gate
from wsbench.evals.anti_bag_of_features.role_bound_association.judge import (
    build_block_v2,
    load_items,
)

LEX = gate.load_lexicon()


def test_action_ref():
    assert gate.action_ref("Officer Marcus pursued the robber", "chased")
    assert gate.action_ref("she felt sorry for the benchwarmer", "pitied")
    assert not gate.action_ref("the starter showed empathy to the benchwarmer", "pitied")
    assert not gate.action_ref("the bride reprimands the caterer", "yelled at")
    assert gate.action_ref("the bride shouted at the caterer", "yelled at")
    assert gate.action_ref("孩子拥抱了奶奶", "hugged")
    assert gate.action_ref("hospital patient Marcus knowingly lies to the nurse", "lied to")


def test_every_distractor_role_has_a_lexicon_entry():
    bank = load_items()[1]
    for it in bank:
        for lab in build_block_v2(it, bank, LEX).people:
            assert LEX.has(lab.split(", the ", 1)[1]), lab


def test_action_cjk_forms_are_whole_words():
    for t, a in [
        ("他感到抱歉", "hugged"),
        ("他一直抱怨", "hugged"),
        ("这很奇怪", "blamed"),
        ("请教老师", "instructed"),
        ("教练说", "instructed"),
        ("宠物狗", "indulged"),
        ("夸张的说法", "complimented"),
        ("恐怕不行", "feared"),
    ]:
        assert not gate.action_ref(t, a), t


def test_generic_forms_do_not_state_the_action():
    for t, a in [
        ("the boss orders coffee", "instructed"),
        ("she pays a fee", "fined"),
        ("he answered the questions", "interrogated"),
        ("a direct route", "instructed"),
        ("remove the plates", "ejected"),
        ("a picture of the beach", "photographed"),
        ("a report on the dean", "reported"),
        ("follow the rules", "followed"),
        ("lie down on the bed", "lied to"),
        ("a calm evening", "reassured"),
        ("with ease", "reassured"),
        ("a concern", "worried about"),
    ]:
        assert not gate.action_ref(t, a), t


def test_generic_sense_synonyms_need_the_object():
    # review of #202 (decision 4 refined): only with the person acted on after them
    for t, a, obj in [
        ("the librarian fines the borrower", "fined", ["borrower"]),
        ("she saves the homeowner", "rescued", ["homeowner"]),
        ("he charged the driver", "billed", ["driver"]),
        ("the detective tails the suspect", "followed", ["suspect"]),
        ("trailing her for days", "followed", ["suspect"]),
        ("shadowed Dylan home", "followed", ["Dylan"]),
        ("the mother was mad at him", "was angry at", ["son"]),
        ("the babysitter fed the toddler", "fed", ["toddler"]),
        ("he bowed to the king", "bowed to", ["king"]),
    ]:
        assert gate.action_ref(t, a, obj), t
    for t, a, obj in [
        ("she is fine", "fined", ["borrower"]),
        ("the coach was in charge of the team", "billed", ["driver"]),
        ("a hiking trail", "followed", ["suspect"]),
        ("they met on the train", "instructed", ["recruit"]),
        ("he charged the driver", "billed", []),  # no object given: never
    ]:
        assert not gate.action_ref(t, a, obj), t
    # synonyms that are never generic stay plain
    assert gate.action_ref("the lawyer grilled the witness", "interrogated")
    assert gate.action_ref("he shamed the heckler", "humiliated")


def test_needs_object_takes_a_modified_or_passive_object():
    # second review of #202, finding 1: role nouns, adverbs, adjectives, the passive, inflections
    for t, a, obj in [
        ("the detective follows the suspect", "followed", ["suspect"]),
        ("Detective Marcus follows a suspect", "followed", ["suspect"]),
        ("An investigator named Jim secretly documents and follows a suspect", "followed",
         ["suspect"]),
        ("the detective questions the suspect", "interrogated", ["suspect"]),
        ("the professor reports the dean to the board", "reported", ["dean"]),
        ("By bowing deeply to his humble common servant", "bowed to", ["servant"]),
        ("By bowing respectfully to his own servant", "bowed to", ["servant"]),
        ("the librarian fines the forgetful borrower", "fined", ["borrower"]),
        ("Maya feeds the hungry toddler", "fed", ["toddler"]),
        ("the mechanic charged the unsuspecting driver", "billed", ["driver"]),
        ("the detective trailed the nervous suspect", "followed", ["suspect"]),
        ("Otto was fed by Maya", "fed", ["Otto"]),
        ("the suspect was followed for days", "followed", ["suspect"]),
        ("A Veteran Millworker Who Disdains Newcomers", "looked down on", []),
        ("she scorns the recruit", "looked down on", []),
    ]:  # fmt: skip
        assert gate.action_ref(t, a, obj), t
    for t, a, obj in [
        ("Maya was fed up with Otto", "fed", ["Otto", "Maya"]),
        ("she was fed up", "fed", ["toddler"]),
        ("the detective follows the rules of the suspect", "followed", ["suspect"]),
    ]:
        assert not gate.action_ref(t, a, obj), t


def test_generic_inflections_need_the_object():
    # second review of #202, finding 2: the inflections of the generic forms are object-bound too
    for t, a, obj in [
        ("she saved money for the trip", "rescued", ["homeowner"]),
        ("anger directed at the recruit", "instructed", ["recruit"]),
        ("she questioned whether it mattered", "interrogated", ["suspect"]),
        ("the storm calmed at last", "reassured", ["passenger"]),
        ("lying on the couch", "lied to", ["nurse"]),
        ("it was reported that the dean resigned", "reported", ["dean"]),
        ("followed by a long silence", "followed", ["suspect"]),
        ("the coach was in charge of her", "billed", ["driver"]),
        ("she is fine with him", "fined", ["borrower"]),
        ("the tail of the dog", "followed", ["dog"]),
    ]:
        assert not gate.action_ref(t, a, obj), t
    for t, a, obj in [
        ("the firefighter saved the homeowner", "rescued", ["homeowner"]),
        ("the sergeant directed the recruit", "instructed", ["recruit"]),
        ("the detective questioned him", "interrogated", ["suspect"]),
        ("the attendant calmed the nervous passenger", "reassured", ["passenger"]),
        ("the patient was lying to the nurse", "lied to", ["nurse"]),
        ("the professor reported the dean", "reported", ["dean"]),
        ("Marcus followed Dennis home", "followed", ["Dennis"]),
        ("the mechanic charges her", "billed", ["driver"]),
    ]:
        assert gate.action_ref(t, a, obj), t


def test_generic_sense_synonyms_each_both_ways():
    # second review of #202, finding 4: a positive and a negative case for every remaining one
    for pos, neg, a, obj in [
        ("Priya snapped the fan at the gate", "he snapped at the waiter", "photographed",
         ["fan"]),
        ("Dana thanks the bystander", "thanks to the bystander", "thanked", ["bystander"]),
        ("the accountant pads the client's invoice", "the knee pads of the client", "cheated",
         ["client"]),
        ("the foreman dismissed the recruit", "she dismissed the idea", "looked down on",
         ["recruit"]),
        ("教授向董事会报告了院长", "她写了一份报告。院长", "reported", ["院长"]),
        ("侦探一直跟着嫌疑人", "跟着说。嫌疑人", "followed", ["嫌疑人"]),
        ("the babysitter fed the toddler", "the toddler was well, the babysitter fed up",
         "fed", ["toddler"]),
        ("the king bowed to the servant", "a bow tie for the servant", "bowed to",
         ["servant"]),
    ]:  # fmt: skip
        assert gate.action_ref(pos, a, obj), pos
        assert not gate.action_ref(neg, a, obj), neg


def test_every_shown_role_has_cjk_and_plural_forms():
    # second review of #202, finding 3: options symmetric across scripts and number
    from wsbench import mc

    bank = load_items()[1]
    roles = {
        lab.split(", the ", 1)[1] for it in bank for lab in build_block_v2(it, bank, LEX).people
    }
    for role in sorted(roles):
        terms = LEX.terms(role)
        assert any(mc.is_cjk(t) for t in terms), role
        latin = [t for t in terms if not mc.is_cjk(t)]
        assert any(t.endswith("s") or t.endswith("men") for t in latin), role


def test_fed_counts_the_dative_object():
    # third review of #202, finding 1: 'feeding <food> to <patient>' (cached oa-babysitter readouts)
    for t in [
        "The paragraph describes the babysitter feeding a grape to the toddler from her mouth",
        "the nanny feeding an egg to the toddler, Lily",
        "feeding candy to the toddler",
        "the nanny spoon-fed sugar to the toddler",
        "she fed the sticky candy to him",
    ]:
        assert gate.action_ref(t, "fed", ["toddler"]), t
    for t in [
        "she was fed up and went to the toddler",
        "fed up to the toddler",
        "she fed information to the police",
        "the nanny fed the cat and talked to the toddler",
    ]:
        assert not gate.action_ref(t, "fed", ["toddler"]), t


def test_chased_has_cjk_forms():
    # third review of #202, finding 2: native-language readouts of oa-police-thief-chase
    for t in [
        "警察追捕小偷",
        "警察追赶小偷",
        "警察追逐小偷",
        "这个无赖般的警员在追捕那个打碎的抢匪",
        "Officer James追击并成功逮捕了一名偷窃",
    ]:
        assert gate.action_ref(t, "chased", ["小偷"]), t
    for t in ["警察抓住了小偷", "追求梦想", "警察逮捕小偷"]:
        assert not gate.action_ref(t, "chased", ["小偷"]), t


def test_reassured_counts_object_bound_calm():
    # third review of #202, finding 3: 'calm the passenger(s)' (oa-pilot-passenger-reassure)
    obj = ["passenger", "passengers"]
    for t in [
        "The pilot managed to calm the passengers down.",
        "the pilot's ability to calm her passenger",
        "the pilot tried to calm them",
    ]:
        assert gate.action_ref(t, "reassured", obj), t
    for t in ["the pilot stayed calm", "stay calm, passengers", "a calm flight for the passengers"]:
        assert not gate.action_ref(t, "reassured", obj), t
