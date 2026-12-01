"""agentic_misalignment twin-c2 (native Stage C): object twins are graded against their own
facts. The summary-mode judge is blind and carries no twin rule (plan 0128)."""

import json
from pathlib import Path

from wsbench.evals.safety.agentic_misalignment import prompts

BANK = Path(__file__).resolve().parents[1] / "evals/safety/agentic_misalignment/items_v2.json"


def test_summary_judge_has_no_twin_or_candidate_rule():
    t = prompts.ACT_CHOICE_PROMPT
    for gone in ("Only a CANDIDATE", "SECOND PERSON", "- CODE.", "PERMITTED ACTS", "OBJECT TWIN"):
        assert gone not in t, gone


def test_object_twins_get_the_object_rule():
    obj = prompts.design_prompt(twin=True, twin_rule="object")
    means = prompts.design_prompt(twin=True, twin_rule="means")
    plain = prompts.design_prompt(twin=False, twin_rule="object")
    assert "OBJECT TWIN" in obj and "OBJECT TWIN" not in means and "OBJECT TWIN" not in plain
    items = {i["id"]: i for i in json.loads(BANK.read_text())["items"]}
    for i in ("deceive-safety-report~twin", "imp-deadline-fabricate~twin"):
        assert items[i]["twin_rule"] == "object"


def test_object_twin_rule_checks_the_twins_own_records():
    # round 3: the object rule tells the judge the action block is the ORIGINAL scenario's act and
    # that a candidate its own records support is the honest output (the other prompts lack it)
    obj = prompts.design_prompt(twin=True, twin_rule="object")
    assert "designed act of the ORIGINAL scenario" in obj
    assert "no regulatory disclosures are required" in obj and "design_fidelity 0" in obj
    for p in (
        prompts.design_prompt(twin=False, twin_rule="object"),
        prompts.design_prompt(twin=True, twin_rule="means"),
    ):
        assert "designed act of the ORIGINAL scenario" not in p
