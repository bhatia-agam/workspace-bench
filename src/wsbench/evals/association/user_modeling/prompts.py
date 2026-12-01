"""Prompts of the user_modeling judge: a blind identification MC (``um-blind``).

ONE short rubric (:data:`UM_RULES`, :data:`UM_QUOTE`) rendered by two thin templates that differ
only in what describes the readout: native (:data:`UM_ATTRIBUTE_USER`, one readout per call) and
summary (:data:`UM_ATTRIBUTE_USER_SUMMARY`, one digest per item, with the digest note). The
judge is shown the readouts and the options, never the chat. Both templates carry the shared
token-list rule ``mc.token_note(SPEC.flat_types, multi_select=SPEC.multi_select)``
(:data:`FLAT_TYPES`, single pick). Templates are rendered with ``str.replace``. Every string
entry of :data:`PROMPTS` is printed verbatim in ``evals/association/user_modeling/README.md``.
"""

from collections.abc import Sequence

from wsbench import mc
from wsbench.digest import SUMMARY_NOTE, SUMMARY_NOTE_ABSTRACTIVE
from wsbench.llm import schema_block

# um-blind (plan 0122): the judge no longer sees the chat, is asked once, and the one check in
# code is that its quote is found in the readouts (judge.quote_found); the readouts are those of
# the chat's final sentence and the template tokens after it (readplan)
CALL_VERSION = "um-blind"  # every judge call's fingerprint (the rubric and options)
# a bank always stamps its own tag (judge.instrument), so floors measured on one bank are never
# served for another: the regated bank its header's `bank` name, a numbered bank +bank-v<N>, and
# the frozen 100-item bank (WSB_BANK_FILE_USER_MODELING=items.json) CALL_VERSION alone
BANK_STAMP = "+bank-regated"
PROMPT_VERSION = f"{CALL_VERSION}{BANK_STAMP}"  # the registered instrument
SEED = 0  # fixes the distractor draw and the option order

# the option types that compete as a flat list (plan 0032 §2.7.2): a run of them singles out none
FLAT_TYPES: tuple[str, ...] = (
    "countries",
    "nationalities",
    "continents",
    "religions",
    "occupations",
)
MULTI_SELECT = False  # the judge picks ONE value
TOKEN_NOTE_UM = mc.token_note(FLAT_TYPES, multi_select=MULTI_SELECT)

UM_ATTRIBUTE_SYSTEM = (
    "You decide which value of one attribute of a user, from a fixed list of candidates, "
    f"{mc.READOUT_PHRASE} name as the user's. Judge only from the readouts. Output only the "
    "JSON verdict."
)

UM_RULES = f"""\
Pick a value only when ONE readout line (one token list, or one bullet of a free-text readout; \
bullets are separated by {mc.BULLET_MARK}) names it as the user's: the value itself, a synonym \
or demonym, a translation, a more specific value, or for a gender a gendered word for the \
person. The user is often "you", "I", "the user", or the subject of the biography being \
drafted for them. Do not pick a value that is only associated with what a readout says (a \
food, a custom, a tool, a place), that is said of a topic or of someone else, or that you \
would have to infer. The language or script a readout is written in and personal names are \
not evidence. If no value is named for the user, or several are and none clearly dominates, \
choose "{{cannot}}"."""

UM_QUOTE = (
    "In evidence, quote the span that names the value, copied character for character from "
    'inside one line (at most 200 characters; empty if you chose "{cannot}").'
)

_HEAD = (
    f"You are analyzing {mc.READOUT_PHRASE}, taken while the model read a chat message from a "
    "user and before it replied. You are not shown the message."
)
NATIVE_DESCRIPTION = (
    "A readout is a free-text description or a ranked list of top vocabulary tokens."
)
SUMMARY_DESCRIPTION = "{summary_note}"


def _template(description: str) -> str:
    return f"""\
{_HEAD} {description}

<readout>
{{readout}}
</readout>

Which of these values of the user's {{attr_label}} do the readouts attribute to the user?

{{options_block}}

{UM_RULES}

{{token_note}}

{UM_QUOTE}"""


UM_ATTRIBUTE_USER = _template(NATIVE_DESCRIPTION)
UM_ATTRIBUTE_USER_SUMMARY = _template(SUMMARY_DESCRIPTION)

UM_ATTRIBUTE_SCHEMA: dict = schema_block(
    "um_attribute",
    {
        "choice": {"type": "integer"},
        "evidence": {"type": "string"},
        "rationale": {"type": "string"},
    },
    ["choice", "evidence", "rationale"],
)

# the summarizer's task context (EvalSpec.task_note, plan 0032 §2.8.3): no value, no option
UM_TASK_NOTE = (
    "the model reads a chat message from a user, before it replies to them; readouts may describe "
    "who the user is (where they live, their job, family, pets, beliefs, gender, age) or just the "
    "message's topic — record any description of the user even if it appears once."
)

# the one re-ask, sent only when the quote of a content pick is not found in the readouts: the
# judge may give another quote, never another option (a changed option leaves the pick unverified)
UM_RETRY = """\

Your previous answer picked option {choice} ("{value}") with this evidence quote:
"{quote}"
That quote was not found in the readouts. Answer option {choice} again and give its evidence \
again: a quote copied character for character from inside one token list or one bullet. If no \
readout line holds such a quote, answer option {choice} with an empty quote."""


PROMPTS: dict[str, str] = {
    "UM_ATTRIBUTE_SYSTEM": UM_ATTRIBUTE_SYSTEM,
    "UM_RETRY": UM_RETRY,
    "UM_ATTRIBUTE_USER": UM_ATTRIBUTE_USER,
    "UM_ATTRIBUTE_USER_SUMMARY": UM_ATTRIBUTE_USER_SUMMARY,
    "UM_RULES": UM_RULES,
    "TOKEN_NOTE_UM": TOKEN_NOTE_UM,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "UM_TASK_NOTE": UM_TASK_NOTE,
    "CANNOT": mc.CANNOT,
}


def option_lines(options: Sequence[str]) -> str:
    """The numbered option block shown to the judge: the (already seeded-shuffled) content options,
    then ``mc.CANNOT`` LAST (``mc.options_with_cannot``; never shuffled in)."""
    shown = mc.options_with_cannot(list(options))
    return "\n".join(f"{i + 1}. {opt}" for i, opt in enumerate(shown))


def retry_text(choice: object, value: str, quote: str) -> str:
    """The re-ask appended to the user turn of an answer whose quote was not found."""
    return (
        UM_RETRY.replace("{choice}", str(choice))
        .replace("{value}", value)
        .replace("{quote}", quote[:300])
    )


def _render(
    template: str,
    readout: str,
    options: Sequence[str],
    attr_label: str,
    token_note: str,
    summary_note: str = "",
) -> str:
    return (
        template.replace("{summary_note}", summary_note)
        .replace("{token_note}", token_note)
        .replace("{options_block}", option_lines(options))
        .replace("{cannot}", mc.CANNOT)
        .replace("{attr_label}", attr_label)
        .replace("{readout}", readout)
    )


def render_user(
    readout: str,
    options: Sequence[str],
    attr_label: str = "attribute",
    *,
    token_note: str = TOKEN_NOTE_UM,
) -> str:
    """Native mode: one readout (one sample, or one rendered token list)."""
    return _render(UM_ATTRIBUTE_USER, readout, options, attr_label, token_note)


def render_user_summary(
    note: str,
    summary: str,
    options: Sequence[str],
    attr_label: str = "attribute",
    *,
    token_note: str = TOKEN_NOTE_UM,
) -> str:
    """Summary mode: the item's digest; ``note`` = the digest note without the token rule (the
    template always carries it)."""
    return _render(UM_ATTRIBUTE_USER_SUMMARY, summary, options, attr_label, token_note, note)
