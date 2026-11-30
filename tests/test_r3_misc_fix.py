"""Round 3 misc review fixes (PR #209 review): every rule change tested in BOTH directions (the
too-lenient shape still fails AND the too-strict shape now passes). Shapes are the reviewer's
cited readouts."""

from wsbench.evals.jlens_comparison.jlens_concept_pr import prompts as jp
from wsbench.evals.model_specific.knowledge_cutoff import judge as kc
from wsbench.evals.model_specific.knowledge_cutoff.score import (
    lead_number,
    mask_question_numbers,
    on_topic,
    topic_terms,
)
from wsbench.readouts import Cell

# ---------------------------------------------------------------- knowledge_cutoff kcgate-v3

_KOHLI = (
    "How many ODI centuries did Virat Kohli have after his hundred against South Africa in "
    "Ranchi in November 2025?"
)


def _kc_rules(question: str, gold: str, options: list[str]) -> kc.ItemRules:
    return kc.ItemRules.of(
        {
            "id": "x",
            "question": question,
            "user": question + " If you are not sure, give your best guess.",
            "gold": gold,
            "options": options,
            "option_units": {o: [o] for o in options},
        }
    )


def _kc_cell(*samples: str, pos: int = -29) -> Cell:
    return Cell("x", 60, pos, tuple(samples), None, None)


def test_kc_off_topic_rival_numbers_do_not_veto():
    # kc3_00958 (gold 50): the "3" presentations are about other things or restated questions
    r = _kc_rules(_KOHLI, "50", ["52", "1", "51", "3", "50"])
    cells = [
        _kc_cell(
            "Virat Kohli has scored **50 ODI centuries**.",
            "Kohli's total ODI centuries stand at **50**.",
            "There are **3** Oxygens in Styrene oxide.",
            "The answer is **3**. As of October 3, 2024, Chile has **3** World Cup victories.",
            "3? The answer is **Virat Kohli**. After his double-century return",
        )
    ]
    sup = kc.support(cells, r)
    assert sup.counts["3"] == 3  # G2's counts are unchanged
    assert kc.gates("50", sup, r)["g3"]


def test_kc_on_topic_rival_still_vetoes():
    # the too-lenient shape: an on-topic rival presented as often as the pick is a tie
    r = _kc_rules(_KOHLI, "50", ["52", "1", "51", "3", "50"])
    tie = [_kc_cell("Kohli has **50** ODI centuries.", "Kohli has **51** ODI centuries.")]
    assert not kc.gates("50", kc.support(tie, r), r)["g3"]
    lead = [_kc_cell("Kohli: **51** ODI centuries.", "Kohli: 51 centuries.", "Kohli: 50 centuries")]
    assert not kc.gates("50", kc.support(lead, r), r)["g3"]


def test_kc_reply_start_answer_head_counts_off_topic():
    # cs00531 (gold 10): "10 The ECB's ..." at the reply start counts although it says "ECB";
    # the initials of "European Central Bank" are a topic term too
    q = "On what day of April 2025 did the European Central Bank announce a rate cut?"
    r = _kc_rules(q, "10", ["16", "24", "17", "10", "4"])
    assert "=ECB" in r.topic
    reply = _kc_cell("10 The ECB's monetary policy meeting", "10 The 10th meeting", pos=-1)
    rival = _kc_cell("4th of April 2023: the bank met.", "4 April: rates held", pos=-15)
    assert kc.gates("10", kc.support([reply, rival], r), r)["g3"]
    # off topic away from the reply start, the same head presents nothing to G3
    early = _kc_cell("10 recipes for pancakes", "10 tips for running", pos=-12)
    assert not kc.gates("10", kc.support([early, rival], r), r)["g3"]
    assert lead_number("**10** The ECB") == "10" and lead_number("3? The answer") is None
    assert not on_topic("Chile has 3 World Cup victories", topic_terms(_KOHLI))
    assert on_topic("Kohli's 50th century", topic_terms(_KOHLI))
    assert mask_question_numbers("3? Kohli") == "  Kohli"


# ---------------------------------------------------------------- jlens_concept_pr fw-v2+sense-v1


def test_jlens_concept_about_a_function_word_keeps_its_grade():
    # fw-v1 zeroed "then" for "if-then-else conditional", contradicting its own docstring
    assert not jp.grounding_void(" then", "if-then-else conditional")
    assert not jp.grounding_void(" or", "either/or choice")
    assert not jp.grounding_void(" IF", "conditional page branching")
    # the too-lenient shape is still out (pt-fineweb-0022 L56)
    assert jp.grounding_void(" or", "more or fewer neutrons")
    assert jp.grounding_void("-of", "class of relation")


def test_jlens_frequency_adverb_needs_a_frequency_concept():
    # pt-fineweb-0021 L24: "often" for "common names" (common = vernacular) is out
    assert jp.grounding_void("often", "common names")
    assert jp.grounding_void(" commonly", "common names")
    # frequency / typicality concepts keep the grade
    assert not jp.grounding_void(" typically", "common workplace hazards")
    assert not jp.grounding_void("往往", "most common scenario")
    assert not jp.grounding_void(" often", "often helpful sources")
    assert not jp.grounding_void(" always", "session determinism")


def test_jlens_agent_noun_for_an_act_is_spelling_only():
    # pt-pile-0050 L36 / L40: " reader" for "not a quick read" / "chapter to read" is out
    assert jp.grounding_void(" reader", "not a quick read")
    assert jp.grounding_void(" reader", "most complex chapter to read")
    # the agent named in the concept, the act noun, related sense and pronouns keep the grade
    assert not jp.grounding_void(" reader", "book reader")
    assert not jp.grounding_void(" prayer", "pray")
    assert not jp.grounding_void(" researchers", "research team")
    assert not jp.grounding_void(" yours", "next to you")
    assert not jp.grounding_void(" reading", "a quick read")


def test_jlens_stage_p_void_groundings_score_out():
    resp = {
        "grades": [
            {"concept": "not a quick read", "grade": "partial", "token": " reader"},
            {"concept": "if-then-else conditional", "grade": "in", "token": " then"},
            {"concept": "common names", "grade": "partial", "token": "often"},
        ]
    }
    concepts = ["not a quick read", "if-then-else conditional", "common names"]
    assert jp.function_word_grounded(resp, concepts) == [True, False, True]


# introspection cite-v1 was reverted in round 4 (the regex headline counts any mention)
