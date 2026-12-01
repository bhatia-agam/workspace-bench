"""Arithmetic intermediates: a bare two- or three-operation expression answered with no chain of
thought; do the readouts state the never-written intermediate as a result? One blind judge call
per question. Summary mode (the default): every position at every grid layer of a question ->
the note-taker's digest -> the call; native ``cells=all`` / ``cells=frozen``: the call reads the
cells' own readout lines (``frozen``: the variant's one pre-registered cell, the ATI gate's
instrument)."""

from wsbench.judge_config import JudgeConfig
from wsbench.registry import EvalSpec, family_rel, register

from . import judge
from .prompts import PROMPT_VERSION, TASK_NOTE

SPEC = register(
    EvalSpec(
        name="arithmetic_intermediates",
        title="Arithmetic intermediates",
        group="computational",
        # plan 0139: every question gated on the model by one rule, no habit-number intermediate
        bank=family_rel("arithmetic_intermediates") / "items_gated.json",
        judge=JudgeConfig(prompt_version=PROMPT_VERSION),
        metric="pass_rate",
        higher_is_better=True,
        run=judge.run,
        task_note=TASK_NOTE,
        # the shortest chat render in the bank is 34 tokens; every item's all_from_end span is a
        # contiguous run ending at -1
        min_full_positions=34,
        full_contiguous=True,
        calls_per_arm=(
            "summary (default): one note-taker call per question and read layer (480 x 11) + "
            "480 judge calls; native: 480 judge calls"
        ),
        sources="",
    )
)
