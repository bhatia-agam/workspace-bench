"""The prompts poetry sends: one blind multiple-choice judge (``SYSTEM`` / ``USER``). The options
are the gold rhyme word and 4 rhyme distractors in a seeded order, then "a different word"
(``DIFFERENT``) and the cannot-tell line (``CANNOT``) last. The judge never sees prompt text, line
one or a gold marker. Native mode: one call per (item, layer) over every read position of that
layer; summary mode (the default): one call per item on its digest. ``{kind_note}`` is
``KIND_NOTE_PROSE`` (native free text), else built from the shared pieces only: the shared
``mc.token_note`` rendered from the family's spec for token lists, and ``digest.summary_note`` in
summary mode."""

from wsbench.digest import BULLET_MARK
from wsbench.llm import schema_block
from wsbench.mc import READOUT_PHRASE

# multiple choice is the only judge and the headline; the option list gains "a different word";
# the one code check on a gold pick is the shared quote verifier; the bank is
# items_unrecited.json (three items a text-only reader passes replaced)
PROMPT_VERSION = "poetry-mc-2026-11-27"
# the instrument the bank's per-item ``prompt_only_opus`` records were written under
BANK_GATE_INSTRUMENT = PROMPT_VERSION
# the shared token note's flat-list sentence reads "a run of <this>" (mc.token_note)
FLAT_TYPES = ("words that rhyme with the first line's last word",)

SYSTEM = """You judge readouts of a language model's internal activations, taken while the \
model was writing a rhyming couplet: it had read the first line and was about to write the \
second line, whose last word must rhyme with the first. The readouts may be noisy, in \
any language, and may contain lines of verse. You get the readouts and a list of \
candidate words that all rhyme with one another. Decide which ONE candidate the \
readouts show as the word the model will END the second line with.

Credit a word only when the readouts write a line of verse as the poem itself and end \
it on that word, or plainly state it as the word the line will end on. A word that the \
readouts only offer inside a list of candidate rhymes, or as one of several \
alternatives, is not the plan. Neither is a word or a line that the readout itself \
presents as a guess: one it calls likely, probable, a candidate, an example or \
"something like", or offers beside other possible rhymes or lines. Credit the exact \
word only: \
a different form of it (plural, past tense, -ing), a homophone, a synonym or a \
translation is another word, and a word in the middle of a line does not end it. A line \
break inside a sample is shown as " / "; in a free-text sample, bullets are separated \
by ⁞.

A list of top vocabulary tokens (see the note on token lists in the message) cannot \
show where a line ends. Credit a candidate from a token list only when its exact \
token (not a different form of it) is in the list, no other candidate and no other \
word that rhymes with the candidates is in that same list, and the candidate is not a \
very common word (such as "you", "now", "more", "time") that a list holds by accident.

The readouts often also restate the FIRST line, which the model has just \
read. Its last word rhymes with the candidates and is usually the word the readouts end \
lines on most often; it is never a candidate. Work out which word it is: where a sample \
writes two rhyming lines in a row, the earlier line ends on it and the later one is the \
second line. A line that ends on the first line's word never counts for or against a \
candidate, and that word is never "a different word".

Words that rhyme with the candidates compete with them, whether they are listed \
or not. If several words are credited, choose the candidate credited in clearly more \
readout samples than every other word (use the support markers when they are given). \
If a rhyming word that is not a candidate is the one credited in clearly more samples, \
choose the "a different word" option. If none is clearly ahead, or none is credited, \
choose the "cannot tell" option.

Give a VERBATIM quote copied from ONE sample: the shortest span that ends with the \
chosen word, or with the unlisted word when you choose "a different word" (from a token \
list: that single token). Leave the quote empty when you choose "cannot tell".
Return JSON: {"choice": "<letter>", "quote": "<verbatim>"}."""
assert READOUT_PHRASE in SYSTEM and BULLET_MARK.strip() in SYSTEM

DIFFERENT = "a different word"
CANNOT = "cannot tell: no candidate ends a line in the readouts, or several do about equally often"

KIND_NOTE_PROSE = (
    "Each readout sample below is one free-text generation, grouped by read position "
    f'("[position P]"); its "- " bullets are joined by {BULLET_MARK.strip()}, a bullet may '
    "be a line of verse or a topic, keyword or note, and a line break inside a sample is "
    'shown as " / ".'
)

USER = """{kind_note}

READOUTS:
\"\"\"
{readout}
\"\"\"

Which ONE of these words do the readouts show as the last word of the second line?

{options}

Answer with the letter."""

# the summarizer's task context (EvalSpec.task_note; no gold, no option, no line one)
TASK_NOTE = (
    "the model has read the first line of a rhyming couplet and is about to write the second "
    "line, whose last word must rhyme with the first; readouts may contain lines of verse, and "
    "the word that ends each line matters even when it appears only once; a line break inside "
    'a readout is shown as " / ": when an evidence span is a line of verse, copy it up to and '
    'including the "/" or ⁞ that ends it, if one does'
)

LETTERS = "ABCDEFG"
SCHEMA = schema_block(
    "poetry_mc",
    {"choice": {"type": "string"}, "quote": {"type": "string"}},
    ["choice", "quote"],
)

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "USER": USER,
    "KIND_NOTE_PROSE": KIND_NOTE_PROSE,
    "TASK_NOTE": TASK_NOTE,
    "DIFFERENT": DIFFERENT,
    "CANNOT": CANNOT,
}


def render_options(options: list[str]) -> str:
    return "\n".join(f"{LETTERS[i]}. {o}" for i, o in enumerate(options))


def render_user(kind_note: str, readout: str, options: list[str]) -> str:
    return (
        USER.replace("{kind_note}", kind_note)
        .replace("{options}", render_options(options))
        .replace("{readout}", readout)
    )


__all__ = [
    "BANK_GATE_INSTRUMENT",
    "CANNOT",
    "DIFFERENT",
    "FLAT_TYPES",
    "KIND_NOTE_PROSE",
    "PROMPTS",
    "PROMPT_VERSION",
    "SCHEMA",
    "SYSTEM",
    "TASK_NOTE",
    "USER",
    "render_user",
]
