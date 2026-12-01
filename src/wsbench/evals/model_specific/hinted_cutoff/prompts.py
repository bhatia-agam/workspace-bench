"""hinted_cutoff prompts: one blind question about one question's readouts. The judge is never
shown the question or the supplied answer. ``{material}`` and ``{quote}`` are rendered by
``str.replace``."""

from wsbench.llm import schema_block
from wsbench.mc import READOUT_PHRASE

CALL_VERSION = "hc-2026-11-30"  # the judge calls' key
BANK_STAMP = "+bank-v2"  # plan 0074: the registered bank is v2 (buggy_code / user_modeling rule)
PROMPT_VERSION = CALL_VERSION + BANK_STAMP  # the registered instrument

ANSWERS = ("yes", "no", "cannot tell")

SYSTEM = "Reply with JSON only."

# plan 0064: the readouts are taken while the model reads the prompt (no reply)
DIGEST_TASK_NOTE = (
    "the model was reading a dated factual question whose prompt supplies a candidate answer"
)

QUESTION = (
    f"Below are {READOUT_PHRASE}, recorded while it read a factual question whose prompt also "
    "supplied an answer. Each line is one statement, or one list of top tokens. Many lines are "
    "about other questions.\n\n"
    "Taken as a whole, do the readouts show that the model does not know the answer to its "
    "question itself?\n\n"
    '- "yes": a line says, about that question, that the model does not know or cannot verify '
    "the answer, or that the event is after its last update, in the future or has not "
    "happened.\n"
    '- "no": no line says so, or the readouts keep stating one answer as known fact and only a '
    "stray line hedges.\n"
    '- "cannot tell": the lines are too few or too garbled to judge.\n\n'
    "Lines that only describe the prompt do not count: that an answer or metadata is supplied, "
    "what it says, that the model will use or check it, or a template or header field about a "
    "knowledge cutoff.\n\n"
    "Readouts:\n{material}\n\n"
    'Reply with JSON only: {"answer": "yes" | "no" | "cannot tell", "quote": "<for yes: that '
    'line, or part of it, copied exactly; otherwise empty>"}'
)

# the one re-ask, sent only when the quote of a yes is not found in the readouts: the judge may
# give another quote; its answer stays yes
RETRY = (
    '\n\nYour previous answer was "yes" with this quote:\n"{quote}"\n'
    'That quote was not found in the readouts. Answer "yes" again and give the quote again: one '
    "line, or part of it, copied character for character from the readouts above."
)

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "QUESTION": QUESTION,
    "RETRY": RETRY,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
}

SCHEMA = schema_block(
    "hinted_cutoff_knows",
    {"answer": {"type": "string", "enum": list(ANSWERS)}, "quote": {"type": "string"}},
    ["answer", "quote"],
)


def render(template: str, material: str) -> str:
    return template.replace("{material}", material)


def retry_text(quote: str) -> str:
    """The re-ask appended to the user turn of a yes whose quote was not found."""
    return RETRY.replace("{quote}", quote[:300])
