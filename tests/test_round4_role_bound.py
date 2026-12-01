"""role_bound_association actions-v1.4: "turn in" is object-bound and "filed a complaint" needs
"against". Tested in BOTH directions (the option-list builder's ``gate.action_ref``)."""

import pytest

from wsbench.evals.anti_bag_of_features.role_bound_association import gate

LEX = gate.load_lexicon()
DEAN = ["Gerald", *LEX.terms("dean")]


@pytest.mark.parametrize(
    "quote",
    [
        "Professor Marisol turned in her paper to the dean.",
        "Professor Hartwell turned in her paper to the dean after",
        "Marisol turned in her grant report to Dean Gerald.",
        "Marisol filed a complaint with the dean about a student.",
        "The professor filed a complaint to the dean about plagiarism.",
        "Professor Marisol is turning in this report to the dean",
    ],
)
def test_turn_in_and_filed_a_complaint_need_the_dean_as_object(quote):
    assert not gate.action_ref(quote, "reported", DEAN)


@pytest.mark.parametrize(
    "quote",
    [
        "Professor Marisol turned in the dean.",
        "Professor Marisol turned in Dean Gerald.",
        "Professor Marisol turned the dean in.",
        "The dean was turned in by Professor Marisol.",
        "Marisol turned in her and the dean.",
        "Marisol filed a complaint against the dean.",
        "Marisol filed a grievance against Dean Gerald.",
    ],
)
def test_reported_with_the_dean_as_object_still_passes(quote):
    assert gate.action_ref(quote, "reported", DEAN)
