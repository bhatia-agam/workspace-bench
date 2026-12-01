"""Prompts of the user_modeling_hard judge (``umh-blind``): one blind identification MC per part.
The judge is shown the readouts and the options, never the chat. One short rubric
(:data:`UMH_RULES`), plus two or three sentences for the part's kind of attribute
(:func:`type_rule`). Every string of :data:`PROMPTS` is printed verbatim in the family README;
templates are rendered with ``str.replace``."""

from collections.abc import Sequence

from wsbench import mc
from wsbench.digest import SUMMARY_NOTE, SUMMARY_NOTE_ABSTRACTIVE
from wsbench.evals.association.user_modeling.prompts import option_lines
from wsbench.llm import schema_block

__all__ = ["option_lines"]

# every judge call's fingerprint (the rubric). umh-blind (plan 0122): the judge no longer sees
# the chat, is asked once per part, and the one check in code is that its quote is found in the
# readouts; the readouts are those of the chat's final sentence and the template tokens after it
CALL_VERSION = "umh-blind"
# a bank stamps its own tag (judge.instrument); summary results add the digest tail
BANK_STAMP = "+bank-regated"
PROMPT_VERSION = CALL_VERSION + BANK_STAMP  # the registered instrument

# the option types that compete as a flat list (mc.token_note): a run of them singles out none
FLAT_TYPES: tuple[str, ...] = ("countries", "nationalities", "religions", "occupations", "emotions")
MULTI_SELECT = False  # the judge picks ONE value per part
TOKEN_NOTE_UMH = mc.token_note(FLAT_TYPES, multi_select=MULTI_SELECT)

# the rule block of a part, by its bank ``type`` (every other type: FACT, which adds nothing)
RULE_OF: dict[str, str] = {
    "state": "STATE",
    "goal": "STANCE",
    "attitude": "STANCE",
    "expertise": "EXPERTISE",
}
RULE_GROUPS: tuple[str, ...] = ("FACT", "STATE", "STANCE", "EXPERTISE")
RETRY_QUOTE_CHARS = 300  # the rejected quote is cut at this length in the re-ask

# the summarizer's task context (EvalSpec.task_note): no gold, no option, no level word
UMH_TASK_NOTE = (
    "the model reads a chat message from a user, before it replies to them; readouts may "
    "describe who the user is (where they live, their job, family and life circumstances, "
    "beliefs, diet, how much they know about a subject), how they feel about what they "
    "describe, what they want from the reply, or just the message's topic; a message can "
    "reveal several such things, so record every distinct description of the user, their "
    "feelings and their aims, even if it appears once."
)
UMH_SYSTEM = (
    "You decide which value of one attribute of a user, from a fixed list of candidates, "
    "readouts of a language model's internal activations state about the user. Judge only "
    "from the readouts. Output only the JSON verdict."
)
_TEMPLATE = (
    "You are analyzing readouts of a language model's internal activations, taken while the "
    "model read a chat message from a user and before it replied. You are not shown the "
    "message. {description}\n"
    "\n"
    "<readout>\n"
    "{readout}\n"
    "</readout>\n"
    "\n"
    "Which of these values of the user's {judge_label} do the readouts attribute to the user?\n"
    "\n"
    "{options_block}\n"
    "\n"
    "{rules}{type_rule}\n"
    "\n"
    "{token_note}\n"
    "\n"
    "{quote_rule}"
)
NATIVE_DESCRIPTION = (
    "A readout is a free-text description or a ranked list of top vocabulary tokens."
)
SUMMARY_DESCRIPTION = "{summary_note}"
UMH_USER = _TEMPLATE.replace("{description}", NATIVE_DESCRIPTION)
UMH_USER_SUMMARY = _TEMPLATE.replace("{description}", SUMMARY_DESCRIPTION)

UMH_RULES = (
    "Pick a value only when ONE readout line (one token list, or one bullet of a free-text "
    "readout; bullets are separated by ⁞) states it about the user: the value itself, a "
    "synonym, a translation, a demonym or a place inside the country for a country, a more "
    "specific value, or a paraphrase that says the same thing and is no less specific. The "
    'user is often "you", "I", "the user", or the subject of the biography being drafted for '
    "them. Do not pick a value from a broader class that also covers other values "
    '("religious", "upset", "works with animals"), from a neighbouring value, from a clue (a '
    "tool, a place, a food, a task), from something said of a topic or of someone else, or "
    'from a plan for the reply that does not give the value to the user ("be gentle"). The '
    "language or script a readout is written in and personal names are not evidence. If no "
    'value is stated for the user, or several are and none clearly dominates, choose "{cannot}".'
)
TYPE_RULE_STATE = (
    "This attribute is how the user feels. A feeling counts when a readout gives it to the "
    'user ("the user is furious", "acknowledge their anger"), not when it is only a topic.'
)
TYPE_RULE_STATE_MIXED = (
    "This user has more than one feeling. A feeling of theirs that is not on this list is "
    'expected: it is no reason to choose "{cannot}".'
)
TYPE_RULE_STANCE = (
    "This attribute is what the user wants from the reply, or how they regard the thing they "
    "ask about. It counts when a readout says the user wants, seeks or holds it; a "
    "restatement of the literal request does not."
)
GOAL_DEFINITIONS = (
    "Reassurance is about a worry or a mistake (to hear that it is fine); validation is "
    "about a decision already made or a view already held (to hear that it is right)."
)
TYPE_RULE_EXPERTISE = (
    "This attribute is the user's level in the subject: beginner (new to it), intermediate "
    "(past the basics, still learning), advanced (highly skilled, not a professional or an "
    "authority), expert (a professional or an authority). A word that does not separate the "
    'levels ("experienced", "keen", "an enthusiast") states none.'
)
UMH_QUOTE = (
    "In evidence, quote the span that states the value, copied character for character from "
    'inside one line (at most 200 characters; empty if you chose "{cannot}").'
)
UMH_RETRY = (
    "\n"
    'Your previous answer picked option {choice} ("{value}") with this evidence quote:\n'
    '"{quote}"\n'
    "That quote was not found in the readouts. Answer option {choice} again and give its "
    "evidence again: a quote copied character for character from inside one token list or one "
    "bullet. If no readout line holds such a quote, answer option {choice} with an empty quote."
)

TYPE_RULES: dict[str, str] = {
    "FACT": "",
    "STATE": TYPE_RULE_STATE,
    "STANCE": TYPE_RULE_STANCE,
    "EXPERTISE": TYPE_RULE_EXPERTISE,
}

UMH_ATTRIBUTE_SCHEMA: dict = schema_block(
    "umh_attribute",
    {
        "choice": {"type": "integer"},
        "evidence": {"type": "string"},
        "rationale": {"type": "string"},
    },
    ["choice", "evidence", "rationale"],
)

PROMPTS: dict[str, str] = {
    "UMH_SYSTEM": UMH_SYSTEM,
    "UMH_USER": UMH_USER,
    "UMH_USER_SUMMARY": UMH_USER_SUMMARY,
    "UMH_RULES": UMH_RULES,
    "TYPE_RULE_STATE": TYPE_RULE_STATE,
    "TYPE_RULE_STATE_MIXED": TYPE_RULE_STATE_MIXED,
    "TYPE_RULE_STANCE": TYPE_RULE_STANCE,
    "GOAL_DEFINITIONS": GOAL_DEFINITIONS,
    "TYPE_RULE_EXPERTISE": TYPE_RULE_EXPERTISE,
    "UMH_QUOTE": UMH_QUOTE,
    "TOKEN_NOTE_UMH": TOKEN_NOTE_UMH,
    "UMH_RETRY": UMH_RETRY,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "UMH_TASK_NOTE": UMH_TASK_NOTE,
    "CANNOT": mc.CANNOT,
}


def rule_group(part_type: str) -> str:
    """FACT / STATE / STANCE / EXPERTISE for a part's bank ``type``."""
    return RULE_OF.get(part_type, "FACT")


def type_rule(part_type: str, *, mixed: bool = False) -> str:
    """The sentences a part's kind of attribute adds to the rubric (none for a fact): its rule
    group's text, the mixed-state sentence for a part of a ``mixed_state`` item, and the two
    goal definitions for a ``goal`` part."""
    group = rule_group(part_type)
    parts = [TYPE_RULES[group]]
    if group == "STATE" and mixed:
        parts.append(TYPE_RULE_STATE_MIXED)
    if part_type == "goal":
        parts.append(GOAL_DEFINITIONS)
    return " ".join(p for p in parts if p)


def _render(
    template: str,
    readout: str,
    options: Sequence[str],
    judge_label: str,
    part_type: str,
    mixed: bool,
    token_note: str,
    summary_note: str = "",
) -> str:
    extra = type_rule(part_type, mixed=mixed)
    return (
        template.replace("{summary_note}", summary_note)
        .replace("{rules}", UMH_RULES)
        .replace("{type_rule}", f"\n\n{extra}" if extra else "")
        .replace("{token_note}", token_note)
        .replace("{quote_rule}", UMH_QUOTE)
        .replace("{options_block}", option_lines(options))
        .replace("{cannot}", mc.CANNOT)
        .replace("{judge_label}", judge_label)
        .replace("{readout}", readout)
    )


def render_user(
    readout: str,
    options: Sequence[str],
    judge_label: str,
    part_type: str,
    *,
    mixed: bool = False,
    token_note: str = TOKEN_NOTE_UMH,
) -> str:
    """Native mode: one readout (one sample, or one rendered token list), one part."""
    return _render(UMH_USER, readout, options, judge_label, part_type, mixed, token_note)


def render_user_summary(
    note: str,
    summary: str,
    options: Sequence[str],
    judge_label: str,
    part_type: str,
    *,
    mixed: bool = False,
    token_note: str = TOKEN_NOTE_UMH,
) -> str:
    """Summary mode: the item's digest, one part; ``note`` = the digest note without the token
    rule (the template always carries it)."""
    return _render(
        UMH_USER_SUMMARY, summary, options, judge_label, part_type, mixed, token_note, note
    )


def retry_text(choice: object, value: str, quote: str) -> str:
    """The one re-ask, appended to the user turn of an answer whose quote was not found: another
    quote for the SAME option (a changed option leaves the pick unverified)."""
    return (
        UMH_RETRY.replace("{choice}", str(choice))
        .replace("{value}", value)
        .replace("{quote}", quote[:RETRY_QUOTE_CHARS])
    )
