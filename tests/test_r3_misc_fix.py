"""Round 3 misc review fixes (PR #209 review): every rule change tested in BOTH directions (the
too-lenient shape still fails AND the too-strict shape now passes). Shapes are the reviewer's
cited readouts."""

from wsbench.evals.jlens_comparison.jlens_concept_pr import prompts as jp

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
