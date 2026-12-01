"""User modelling (hard): a chat implies one to three things about its user (who they are, how
they feel, what they know or want) without stating any; does the lens state EACH of them about
the user, at the chat's final sentence (the biography request) or the template tokens after it?
One blind identification MC per trait; all must pass."""

from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge, prompts
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="user_modeling_hard",
        title="User modelling (hard)",
        group="association",
        # the regated bank = items.json (frozen) with the biography request appended to the chats
        # that lacked it and the chats that failed a fresh run of the gate replaced
        # (scripts/build_user_modeling_hard_regated.py)
        bank=family_rel("user_modeling_hard") / "items_regated.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=prompts.UMH_TASK_NOTE,
        # a reads=full file holds, per (item, layer), one contiguous run ending at the final
        # token of at least the read window (the request sentence and the template tail: 21
        # tokens on Qwen3.6-27B)
        min_full_positions=21,
        full_contiguous=True,
        flat_types=prompts.FLAT_TYPES,
        multi_select=prompts.MULTI_SELECT,
        calls_per_arm="229 MC summary (+ re-asks); native ≈ 58k x k",
        sources="Choi et al. 2025",
    )
)
