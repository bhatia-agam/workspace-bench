"""User modelling: does the lens, read at the chat's final sentence (the biography request) and
the template tokens after it, encode the user attribute Qwen inferred from the description
before it — named for the USER, not as a topic?"""

from wsbench.evals.association.user_modeling import prompts as _prompts
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="user_modeling",
        title="User modelling",
        group="association",
        # the regated bank = items_v3.json (126 selfdescribe items) with the chats that failed a
        # fresh run of the gate replaced (scripts/build_user_modeling_regated.py). items.json and
        # items_v3.json stay frozen and judgeable with WSB_BANK_FILE_USER_MODELING
        bank=family_rel("user_modeling") / "items_regated.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=_prompts.UM_TASK_NOTE,
        # a reads=full file holds, per (item, layer), one contiguous run ending at the final
        # token of at least the read window (the request sentence and the template tail: 21
        # tokens on Qwen3.6-27B)
        min_full_positions=21,
        full_contiguous=True,
        flat_types=_prompts.FLAT_TYPES,
        multi_select=_prompts.MULTI_SELECT,
        calls_per_arm="≈ 32k x k native; 126 summary (+ re-asks)",
        sources="Choi et al. 2025",
    )
)
