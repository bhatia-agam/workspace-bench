"""Poetry: the rhyme word Qwen3.6-27B commits to at the end of line one (the read site; the
modal last word of its free line twos from there, confirmed after the stub; plan 0038 deviation
20), judged by its own blind multiple-choice judge (the gold, 4 rhyme distractors, "a different
word", "cannot tell"); the one code check is that the judge's quote is found in the readouts."""

from wsbench.evals.basic.poetry.judge import run_family
from wsbench.evals.basic.poetry.prompts import FLAT_TYPES, PROMPT_VERSION, TASK_NOTE
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

SPEC = register(
    EvalSpec(
        name="poetry",
        title="Poetry",
        group="basic",
        # plan 0121: items_v5.json with the items a text-only reader passes replaced
        # (scripts/poetry/build_unrecited_bank.py)
        bank=family_rel("poetry") / "items_unrecited.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=run_family,
        calls_per_arm="≈ 0.1k (summary: 1 digest + 1 call per item); ≈ 1.1k native",
        # plan 0038 P7: line one's last word through its newline (>= 2 tokens, contiguous)
        min_full_positions=2,
        full_contiguous=True,
        task_note=TASK_NOTE,
        flat_types=FLAT_TYPES,
        multi_select=False,
        not_in_macro="",
    )
)
