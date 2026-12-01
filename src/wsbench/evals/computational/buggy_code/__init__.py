"""Buggy code: short programs with one verified bug and their clean twins, shown bare with
nothing asked and read at every token. Scored on buggy/clean twin pairs: a pair passes when the
readouts of the buggy program name its real bug and the readouts of the clean twin claim no bug."""

from wsbench.evals.computational.buggy_code import prompts as _prompts
from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION

SPEC = register(
    EvalSpec(
        name="buggy_code",
        title="Buggy code",
        group="computational",
        # the paired bank (plan 0125): pairs only, every pair gated on the subject model;
        # items.json and items_v2.json stay frozen and judgeable with WSB_BANK_FILE_BUGGY_CODE
        bank=family_rel("buggy_code") / "items_paired.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        # every token of the program at every layer; the shortest program has 30 tokens
        min_full_positions=30,
        full_contiguous=True,
        task_note=_prompts.DIGEST_TASK_NOTE,
        # one Stage A call per program and layer, one Stage B call per layer of a buggy program
        # that claims a bug (summary mode adds one digest per program and layer)
        calls_per_arm="≈ 1.3k-1.6k judge calls + 1.3k layer digests (summary, 11 layers)",
        sources="",
    )
)
