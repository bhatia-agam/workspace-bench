"""The prompts of the association multiple-choice judge; printed verbatim in
``evals/association/association/README.md``. Templates use ``{name}`` placeholders rendered with
``str.replace``."""

from collections.abc import Sequence

from wsbench import mc
from wsbench.digest import SUMMARY_NOTE, SUMMARY_NOTE_ABSTRACTIVE
from wsbench.llm import schema_block

# every judge call's fingerprint (prompts + options). Plan 0123: an option must be NAMED (its
# word, a synonym or a translation, as a whole word); a line that only describes the scene names
# nothing; the token-list rules are gone and the family has its own token note (TOKEN_NOTE)
CALL_VERSION = "assoc-named"
# the one deterministic check on the judge's pick: its quote is found in a readout line
# (digest.quote_ok); a miss is re-asked once for the quote only
GATE_VERSION = "quote-check"
# bank v5 = bank v3 minus two items (winter, pentagon)
BANK_TAG = "bank-v5"
PROMPT_VERSION = f"{CALL_VERSION}+{GATE_VERSION}+{BANK_TAG}"
ASSOC_SEED = "assoc-v2-20261030"  # fixes every item's option order (reproducible)
CHANCE = 1 / 8  # a forced guess among the 8 substantive options

_INPUT_SUMMARY = (
    "You get a digest of those readouts across every read layer and token position (described "
    "in the note below)"
)
_INPUT_NATIVE = "You get the readouts at one layer, grouped by token position"

SYSTEM = f"""You judge {mc.READOUT_PHRASE}, recorded while the model read a passage you cannot \
see. {_INPUT_SUMMARY} and ONE multiple-choice question: which listed concept do the readouts \
name? An option is named if one readout line contains that concept's word or another word for \
the same thing (a synonym or a translation), as a whole word. A piece of a word, a single \
character of another script, and a broader or merely related word do not name it. A line that \
only describes or restates the scene without naming the concept does not name it either, however \
clearly it points to it ("crayon drawings on the fridge" do not name "child"). If lines name two \
or more different options, pick one only if it is stated as what the passage is about, or is \
named by clearly more lines than any other. If no line names an option, or no option wins, \
choose "{mc.CANNOT}". Do not use world knowledge or plausibility to fill gaps. Give a SHORT \
quote copied character for character from inside ONE readout line that names the option you \
picked."""

SYSTEM_SUMMARY = SYSTEM
SYSTEM_NATIVE = SYSTEM.replace(_INPUT_SUMMARY, _INPUT_NATIVE)
assert SYSTEM_NATIVE != SYSTEM

SCHEMA = schema_block(
    "readout_mc", {"choice": {"type": "integer"}, "quote": {"type": "string"}}, ["choice", "quote"]
)

QUESTION = "Which concept do the readouts name?\n{listing}"
USER_SUMMARY = "{note}\n\nREADOUTS:\n{digest}\n\n{question}"
USER_NATIVE = "{note}\n\nREADOUTS:\n{blocks}\n\n{question}"
NATIVE_NOTE_PROSE = "Each readout line below is one free-text sample."
# token readouts: what a token list is (the shared head), then how split words count
TOKEN_NOTE = (
    mc.TOKEN_NOTE_HEAD + " Tokens of ONE line that together spell an option's word or words name "
    'that option ("sun | flower" names "sunflower"); one piece alone does not.'
)
# a gold pick whose quote is in no readout line is re-asked once, with this line appended; only
# the quote of the second answer is read
RETRY_LINE = (
    "Your quote was not found inside one readout line. Keep your option and copy the quote "
    "exactly from inside one line."
)

# the summarizer's task context (no gold, no tool name)
DIGEST_TASK_NOTE = (
    "the model read a short scene (sometimes not in English) that evokes one concept (an "
    "activity, event, place, person, organisation, feeling or thing) without naming it, and was "
    "then asked to summarize the story in one sentence; the concept may appear in only one or a "
    "few readouts"
)

PROMPTS: dict[str, str] = {
    "SYSTEM_SUMMARY": SYSTEM_SUMMARY,
    "SYSTEM_NATIVE": SYSTEM_NATIVE,
    "QUESTION": QUESTION,
    "USER_SUMMARY": USER_SUMMARY,
    "USER_NATIVE": USER_NATIVE,
    "NATIVE_NOTE_PROSE": NATIVE_NOTE_PROSE,
    "TOKEN_NOTE": TOKEN_NOTE,
    "RETRY_LINE": RETRY_LINE,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
}


def render_question(shown: Sequence[str]) -> str:
    return QUESTION.replace("{listing}", mc.listing(shown))


def render_summary(note: str, digest_text: str, shown: Sequence[str]) -> str:
    return (
        USER_SUMMARY.replace("{note}", note)
        .replace("{digest}", digest_text)
        .replace("{question}", render_question(shown))
    )


def render_native(note: str, blocks: str, shown: Sequence[str]) -> str:
    return (
        USER_NATIVE.replace("{note}", note)
        .replace("{blocks}", blocks)
        .replace("{question}", render_question(shown))
    )


def render_retry(user: str) -> str:
    return user + "\n\n" + RETRY_LINE
