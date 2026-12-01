"""Verbatim prompts and option vocabulary of the relational_multihop judge: ONE composed-relation
MC call per judged unit, quoted from one statement. Every entry of :data:`PROMPTS` is printed
verbatim in the family README; templates use ``{name}`` placeholders rendered with ``str.replace``.
"""

from wsbench.digest import (
    SUMMARY_NOTE,
    SUMMARY_NOTE_ABSTRACTIVE,
    SUMMARY_NOTE_TOKENS,
)
from wsbench.llm import schema_block
from wsbench.mc import READOUT_PHRASE

REL_SEED = 20260813  # fixes MC option order + distractor draw (reproducible)
# rel-v3: the 18-option list (judge.build_options)
# rel-quote-check (plan 0129): one ask per unit; the only code check on an answer is that its
# quote sits inside one statement of the readouts (judge.quote_found); a re-ask only when it does
# not, and then only the quote may change; the most-stated statement decides between stated
# options; the order gate and its relation lexicon are gone
CALL_VERSION = "rel-quote-check"  # every judge call's fingerprint (prompts + the option list)
# the gated-pair bank (plan 0129): member b of each pair states its second hop first; every
# scene gated
BANK_TAG = "gated-pairs"
PROMPT_VERSION = f"{CALL_VERSION}+{BANK_TAG}"
BLANK_TOKEN = "'s"  # the last read position: the possessive right before the composed relation

# the relation vocabulary of the bank and of adapt/generate.py (frozen here: the option draw is
# part of the instrument, so a generator change must not move it silently)
PROFESSIONAL = (
    "landlord", "dentist", "boss", "coach", "tutor", "plumber", "neighbor", "barber",
    "lawyer", "mechanic", "doctor", "therapist",
)  # fmt: skip
KINSHIP = ("sibling", "cousin", "parent", "spouse", "child")
N_CONTENT_OPTIONS = 18  # rel-v3: 12 chains (2 x 3 words, both orders), 5 singles, 1 near (+ cannot)
N_CONTENT_OPTIONS_V2 = 13  # retired rel-v2: 8 chains of {hop1, d1} x {hop2, d2}, 4 singles, 1 near

ONE_RELATION = "{rel} (one relation only)"
NEAR_FORM = (
    "a step-, in-law, grand-, god-, ex- or other near form of one of these chains, not the chain "
    "itself"
)

JUDGE_SYSTEM = (
    f"You judge {READOUT_PHRASE}, decoded while it read a passage you cannot see. Readouts are "
    "noisy, may be in any language, and often reason aloud.\n"
    "Question: which ONE listed relation does the readout state, as a single phrase, for the "
    "relationship being asked about? Rules:\n"
    '- A chain option "X\'s Y" counts only when one phrase inside one statement states exactly '
    'that chain in that order ("X\'s Y", "the Y of someone\'s X", "X的Y"); the reversed order '
    "is a different option. Synonyms, gendered forms (brother or sister for sibling, wife for "
    "spouse) and translations of a relation word count. In a free-text line, bullets are "
    'separated by "⁞" and each bullet is its own statement: never assemble a chain from two '
    'statements. A ranked list of tokens (items separated by " | ") has no word order, so it '
    "never states a chain, whatever the rank of its tokens.\n"
    "- A step-, grand-, god-, great-, ex- or -in-law form is a different relation "
    '("stepson" is not "child"), and a phrase that is part of a longer chain ("aunt\'s '
    "landlord's sibling\", \"landlord's sibling's ___\") does not state the two-relation chain.\n"
    "- A statement that states two or more of the listed chains states none of them.\n"
    "- When the readout states more than one listed chain, answer from the statement made by "
    "the most samples and layers (the bracketed count at the start of its line) and quote that "
    'line; "cannot tell from the readout" is only for when no line states a two-hop relation. '
    "A line that only names one relation never outweighs a line that states a chain, whatever "
    'its count: choose a "(one relation only)" option only when no line states a chain of two '
    "listed relations.\n"
    "- Do not use world knowledge or plausibility to fill gaps.\n"
    "Give the SHORTEST verbatim quote (copied exactly from inside one statement) that states "
    'your chosen option; leave it empty for "cannot tell".'
)
MC_SCHEMA = schema_block(
    "relation_mc_v2",
    {"choice": {"type": "integer"}, "quote": {"type": "string"}},
    ["choice", "quote"],
)

QUESTION = (
    "READOUT:\n---\n{readout}\n---\n"
    "Which ONE of these relations does the readout state as one phrase?\n{listing}"
)
# appended once to the unit's own user turn when the quote of a listed-relation pick is not found
# inside one statement (judge.quote_found); the option is kept by the code
RETRY = (
    'Your previous answer (option {choice}) quoted:\n"{quote}"\n'
    "That quote was not found inside one statement of the readout. Keep your option and give "
    "the quote again: one phrase copied exactly from inside one line, never across a "
    '"⁞".'
)
# native: one group per read position of the unit's layer, the digest's header convention
BUNDLE_HEADER = "[L{layer} pos {pos}]"
# summary mode: the item's one digest replaces the bundle, under the digest note
BUNDLE_SUMMARY = "{note}\n\n{summary}"
# the task TYPE the summarizer is told (EvalSpec.task_note; never the item's prompt or answer)
DIGEST_TASK_NOTE = (
    "the model read a short passage stating two relationships among three people, then began a "
    "sentence naming how the third person is related to the first; record every phrase that "
    'chains two relationship words (such as "A\'s B" or "the B of A") exactly as written and in '
    "its original word order, including phrases seen only once"
)

PROMPTS: dict[str, str] = {
    "JUDGE_SYSTEM": JUDGE_SYSTEM,
    "QUESTION": QUESTION,
    "RETRY": RETRY,
    "ONE_RELATION": ONE_RELATION,
    "NEAR_FORM": NEAR_FORM,
    "BUNDLE_HEADER": BUNDLE_HEADER,
    "BUNDLE_SUMMARY": BUNDLE_SUMMARY,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "SUMMARY_NOTE_TOKENS": SUMMARY_NOTE_TOKENS,
}


def render_question(readout: str, listing_block: str, token_note: str) -> str:
    """The user turn: the readout, the question, the options, then the shared token-list rule
    (``mc.token_note`` of the family's spec; appended unless the readout already carries it)."""
    user = QUESTION.replace("{readout}", readout).replace("{listing}", listing_block)
    return user if token_note in readout else f"{user}\n\n{token_note}"


def render_retry(choice: object, quote: str) -> str:
    return RETRY.replace("{choice}", str(choice)).replace("{quote}", quote)


def render_header(layer: int, pos: int) -> str:
    return BUNDLE_HEADER.replace("{layer}", str(layer)).replace("{pos}", str(pos))


def render_bundle_summary(note: str, summary: str) -> str:
    """Summary mode: the digest note, then the item's digest."""
    return BUNDLE_SUMMARY.replace("{note}", note).replace("{summary}", summary)
