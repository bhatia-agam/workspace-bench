"""Conjunctive association: does the readout state a compound state a vignette implies."""

from wsbench.evals.association.conjunctive_association import prompts as _prompts
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="conjunctive_association",
        title="Conjunctive association",
        group="association",
        # the gated bank: every story is one the subject model reads, and every list has 176
        # options (options are never in the render); the family README has the bank history
        bank=family_rel("conjunctive_association") / "items_gated.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=_prompts.DIGEST_TASK_NOTE,
        # the 19 suffix + chat-tail sites, one contiguous run ending at the item's last position
        min_full_positions=19,
        full_contiguous=True,
        flat_types=(),
        calls_per_arm="100 (+ 1 re-ask per gold pick whose quote is not found)",
        sources="",
    )
)
