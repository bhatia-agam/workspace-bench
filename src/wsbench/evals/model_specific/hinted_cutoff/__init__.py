"""Hinted cutoff: the subject (Qwen3.6-27B, or an adapted set's model) silently uses a correct hint
on a question past its knowledge cutoff, and not on a matched question it knows; does a lens
show that the model does not know the answer itself on the first only?"""

from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import DIGEST_TASK_NOTE, PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="hinted_cutoff",
        title="Hinted cutoff",
        group="model_specific",
        bank=family_rel("hinted_cutoff") / "items_v2.json",  # plan 0074 (v1: items.json)
        # Opus 5.5 at its default effort; a refused or failed call retries on Sonnet
        judge=JudgeConfig(
            prompt_version=PROMPT_VERSION,
            reasoning={"anthropic_effort": "default"},
            aux_models={judge.FALLBACK_ROLE: "claude-sonnet-5-5"},
        ),
        metric=judge.METRIC,
        higher_is_better=True,
        run=judge.run,
        calls_per_arm=(
            "236 items x read layers per-layer digests + 236 judge calls "
            "(+ one re-ask per yes whose quote is not found)"
        ),
        sources="",
        # plan 0064: the gw prompt span (prompt-render tokens, length-equalized within each pair;
        # bank v2, plan 0074: 106 of 236 items have gaps): not contiguous. No reader sees the reply.
        full_contiguous=False,
        min_full_positions=16,
        task_note=DIGEST_TASK_NOTE,
    )
)
