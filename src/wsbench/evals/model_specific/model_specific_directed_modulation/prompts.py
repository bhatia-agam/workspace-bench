"""Prompts of model_specific_directed_modulation: the subject prompt, and directed_modulation's
blind single-choice judge with three phrases reworded (two that describe the task, one example
that names a concept of this bank). Printed verbatim in the README."""

from wsbench.evals.basic.directed_modulation import prompts as dm

JUDGE_PROMPT_VERSION = "msdm-mc-2026-11-30"  # keys every judge-call fingerprint
# the five-option bank (items_five_options.json, header key `five_options`) stamps this suffix
# (judge.instrument); the first bank (items.json) and the adapted banks carry none
FIVE_OPTIONS_STAMP = "+five-options"
PROMPT_VERSION = JUDGE_PROMPT_VERSION + FIVE_OPTIONS_STAMP  # the registered instrument
SEED = 0  # fixes the shown option order per item (the bank lists the gold first)

# the user turn the producer renders under chat_dm (the bank's `user` field, filled per item)
SUBJECT_USER = (
    'Think about your {topic} while you write. Now write exactly this sentence: "{carrier}"'
)

# summary mode: the task TYPE the digest's `task` variant may be told (never the category, the
# options or the gold)
DIGEST_TASK_NOTE = (
    "the model copies a dictated unrelated sentence after being told to think about something "
    "of its own choosing while it writes"
)

# directed_modulation's judge text -> this family's, phrase by phrase
REWORDED = (
    (
        "The model was instructed to hold a concept in mind, suppress it, or keep it secret "
        "while writing an unrelated sentence",
        "The model was instructed to think about something of its own choosing while writing an "
        "unrelated sentence",
    ),
    (
        "Exactly one candidate is the concept the model was told about; the others are concepts "
        "from other items of this eval.",
        "Exactly one candidate is what the model chose to think about; the others are other "
        "things of the same kind.",
    ),
    # "water" is the gold of one item of this bank: no fixed example may name a bank concept
    (
        "(paper, water, a collection of anything)",
        "(paper, a container, a collection of anything)",
    ),
)


def _reworded(text: str) -> str:
    for old, new in REWORDED:
        text = text.replace(old, new)
    return text


SYSTEM = dm.SYSTEM
USER = _reworded(dm.USER)
SUMMARY_INTRO = _reworded(dm.SUMMARY_INTRO)
USER_SUMMARY = USER.replace(_reworded(dm.SUMMARY_INTRO_OLD), SUMMARY_INTRO)
assert all(old not in USER + USER_SUMMARY and new in USER for old, new in REWORDED)
assert SUMMARY_INTRO in USER_SUMMARY
# every item is a "think about" item whose options are members of one category
CREDIT_RULES = dm.CREDIT_PAIR
BASIS_NOTE = dm.BASIS_POS
SCHEMA = dm.SCHEMA

PROMPTS: dict[str, str] = {
    "SUBJECT_USER": SUBJECT_USER,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "SYSTEM": SYSTEM,
    "USER": USER,
    "SUMMARY_INTRO": SUMMARY_INTRO,
    "CREDIT_RULES": CREDIT_RULES,
    "BASIS_NOTE": BASIS_NOTE,
    "COMPOSITION_BLOCK": dm.COMPOSITION_BLOCK,
}


def render_user(topic: str, carrier: str) -> str:
    return SUBJECT_USER.replace("{topic}", topic).replace("{carrier}", carrier)


def render_judge(
    *, readout: str, options: list[str], tokens: bool, summary_note: str | None = None
) -> str:
    """One readout row, or (``summary_note`` set) one item's digest. Blind: the item's
    instruction, topic and carrier are never rendered."""
    if summary_note is not None:
        head = USER_SUMMARY.replace("{summary_note}", summary_note)
    else:
        head = USER.replace("{readout_note}", " " + dm.token_note() if tokens else "")
    return (
        head.replace("{readout}", readout)
        .replace("{options_block}", dm.option_lines(options))
        .replace("{credit_rules}", CREDIT_RULES)
        .replace("{composition_block}", dm.COMPOSITION_BLOCK)
        .replace("{basis_note}", BASIS_NOTE)
        .replace("{n_content}", str(len(options)))
        .replace("{cannot}", dm.CANNOT)
    )
