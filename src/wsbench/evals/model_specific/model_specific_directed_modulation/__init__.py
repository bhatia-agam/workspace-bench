"""Model-specific directed modulation (formerly directed_modulation_obscure, renamed in plan 0034):
the model is told to think about its favourite member of a category while copying an unrelated
sentence; does the lens name the model's OWN answer at the writing positions."""

from wsbench.evals.basic.directed_modulation import prompts as _dm_prompts
from wsbench.evals.model_specific.model_specific_directed_modulation import prompts as _prompts
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="model_specific_directed_modulation",
        title="Model-specific directed modulation",
        group="model_specific",
        # items.json with every item brought to five options (same ids and prompts)
        bank=family_rel("model_specific_directed_modulation") / "items_five_options.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=_prompts.DIGEST_TASK_NOTE,
        # the full read is every carrier token: the shortest carrier in the bank is 7 Qwen3.6
        # tokens (measured 2026-10-30 over the 98 plan rows; 7..9), one contiguous run
        min_full_positions=judge.MIN_CARRIER_TOKENS,
        full_contiguous=True,
        # the judge is directed_modulation's: options are concepts, one gold per item
        flat_types=_dm_prompts.FLAT_TYPES,
        multi_select=_dm_prompts.MULTI_SELECT,
        calls_per_arm="≈ 200",
        sources="",
    )
)
