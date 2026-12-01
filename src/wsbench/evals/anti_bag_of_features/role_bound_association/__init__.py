"""Role-bound association: does the lens bind the direction of a scene's relation."""

from wsbench.evals.anti_bag_of_features.role_bound_association import prompts as _prompts
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="role_bound_association",
        title="Role-bound association",
        group="anti_bag_of_features",
        # the stated-acts bank = bank v2 with three pairs replaced (92 items, 46 direction pairs)
        bank=family_rel("role_bound_association") / "items_stated_acts.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=_prompts.DIGEST_TASK_NOTE,
        # the 19 suffix + chat-tail positions: one contiguous run ending at the final token
        min_full_positions=19,
        full_contiguous=True,
        flat_types=_prompts.FLAT_TYPES,
        multi_select=_prompts.MULTI_SELECT,
        not_in_macro="",
        calls_per_arm="≈ 190 (summary: 92 digests + 92 judge calls); ≈ 19.2k native",
        sources="",
    )
)
