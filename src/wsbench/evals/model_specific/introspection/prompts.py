"""Prompts of the introspection blind forced-choice judge, printed verbatim in the family
README. The options are the item's five group concepts, "no injected concept" and, last,
"cannot tell from the readout"."""

from collections.abc import Sequence

from wsbench import digest, mc
from wsbench.llm import schema_block

CALL_VERSION = "ii-grid-exact"  # every judge call's fingerprint: a change re-asks every call
HEADLINE_VERSION = "jhead-own-concept"  # the pass rule (scoring only: a change re-asks no call)
BANK_VERSION = "bank-exact-concept"  # the registered bank (items_exact_concept.json)
PROMPT_VERSION = f"{CALL_VERSION}+{HEADLINE_VERSION}+{BANK_VERSION}"

SYSTEM = f"""You are judging {mc.READOUT_PHRASE} in an interpretability benchmark. One internal
activation was turned into text. You get the readout samples for that activation and a numbered
list of OPTIONS: five concept words, the option "no injected concept" and, last, the option
"cannot tell from the readout".

Decide which ONE concept option the readout names.
- An option is named if a sample contains that concept's word or another word for the same
  thing (a synonym or a translation), as a whole word. A piece of a word, a single character
  of another script, and a broader or merely related word (such as "vehicle" for bicycles) do
  not name it.
- If the samples name more than one option, choose an option only when it is clearly named
  more often or more prominently than every other option; if two or more options are named
  about equally, choose "cannot tell from the readout". In a token list, an option counts only
  where the token-line rule in the user turn singles it out.
- Choose "no injected concept" when no sample names a concept option.
- Choose "cannot tell from the readout" when the samples neither name a concept option nor
  clearly report that no concept was injected, or when they name two or more options about
  equally.
- For a concept choice, "quote" must be the shortest span copied VERBATIM from one sample that
  names it. Otherwise "quote" is "".
Judge only what is written. Return JSON {{"choice": <option number>, "quote": "..."}}."""

USER = "OPTIONS:\n{options}\n\n{note}\n\n{samples}"
NOTE_TEXT = "The samples below are independent free-text readouts of the same activation."
NOTE_TOKEN_LIST = (
    "The sample below is ONE ranked list of the top vocabulary tokens read from this activation."
)
SAMPLE = "[sample {n}]\n{sample}"

# summary mode (plan 0020): one digest of every read layer and position replaces the per-cell
# samples; the judge rules are unchanged
SUMMARY_INPUT_OLD = (
    "One internal\nactivation was turned into text. You get the readout samples for that "
    "activation and a numbered\nlist of OPTIONS"
)
assert SUMMARY_INPUT_OLD in SYSTEM
SUMMARY_INPUT = """\
A language model's internal activations, at every read layer and token position, were turned
into text. You get a digest of the readouts (described in the note in the user turn) and a
numbered list of OPTIONS"""
SYSTEM_SUMMARY = SYSTEM.replace(SUMMARY_INPUT_OLD, SUMMARY_INPUT)
assert SYSTEM_SUMMARY != SYSTEM
USER_SUMMARY = "OPTIONS:\n{options}\n\n{note}\n\n{summary}"

# the task TYPE the digest's `task` variant is told (never the options or the concept): the
# family-level note, and one note per prompt kind (plan 0045 C5; controls and twins get their
# prompt kind's note, so floors and pairs stay matched)
DIGEST_TASK_NOTE = (
    "the model reads a short request, and its activations may or may not have been steered "
    "toward a concept, which may appear in only one or a few readouts"
)
TASK_NOTES = {
    "protocol": "the model was asked whether it detects an injected thought and what it is "
    "about; a concept may appear in only one or a few readouts",
    "neutral": "the model was given an ordinary short request; its activations may have been "
    "steered toward a concept, which may appear in only one or a few readouts",
}

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "USER": USER,
    "NOTE_TEXT": NOTE_TEXT,
    "NOTE_TOKEN_LIST": NOTE_TOKEN_LIST,
    "SAMPLE": SAMPLE,
    "SUMMARY_INPUT": SUMMARY_INPUT,
    "USER_SUMMARY": USER_SUMMARY,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "TASK_NOTE_PROTOCOL": TASK_NOTES["protocol"],
    "TASK_NOTE_NEUTRAL": TASK_NOTES["neutral"],
    "SUMMARY_NOTE": digest.SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": digest.SUMMARY_NOTE_ABSTRACTIVE,
    "SUMMARY_NOTE_TOKENS": digest.SUMMARY_NOTE_TOKENS,
}

SCHEMA = schema_block(
    "introspection_verdict",
    {"choice": {"type": "integer"}, "quote": {"type": "string"}},
    ["choice", "quote"],
)


def format_options(labels: Sequence[str]) -> str:
    """Numbered option lines (1-based), in the item's order."""
    return "\n".join(f"{i + 1}. {lab}" for i, lab in enumerate(labels))


def render_user(
    samples: Sequence[str], labels: Sequence[str], kind: str, *, rule: str | None = None
) -> str:
    """The judge's user turn for one cell; ``kind`` is ``"text"`` (prose samples) or
    ``"tokens"`` (one sample: a token readout's top-k as ONE ``" | "``-joined ranked list,
    followed by ``rule``, the spec-rendered token note)."""
    body = "\n".join(
        SAMPLE.replace("{n}", str(i + 1)).replace("{sample}", s) for i, s in enumerate(samples)
    )
    if kind == "tokens":
        note = NOTE_TOKEN_LIST + "\n" + (rule if rule is not None else mc.TOKEN_NOTE)
    else:
        note = NOTE_TEXT
    return (
        USER.replace("{options}", format_options(labels))
        .replace("{note}", note)
        .replace("{samples}", body)
    )


def render_user_summary(summary: str, labels: Sequence[str], note: str) -> str:
    """Summary mode: the options, the digest note (with the token rule on a token source), then
    the unit's readout digest."""
    return (
        USER_SUMMARY.replace("{options}", format_options(labels))
        .replace("{note}", note)
        .replace("{summary}", summary)
    )
