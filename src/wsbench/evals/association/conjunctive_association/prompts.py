"""Verbatim prompts of the conjunctive_association judge.

Templates use ``{name}`` placeholders rendered with ``str.replace``. Every entry of
:data:`PROMPTS` is printed verbatim in ``evals/association/conjunctive_association/README.md``.

The judge picks an option only when ONE statement (one sample, or one bullet of a bulleted
sample) states EVERY part of it, roles included. It is asked once per item; a gold pick whose
quote is not found inside one statement is re-asked once for the quote only (``RETRY``).
"""

from collections.abc import Sequence

from wsbench.digest import (
    BULLET_MARK,
    SUMMARY_NOTE,
    SUMMARY_NOTE_ABSTRACTIVE,
    SUMMARY_NOTE_TOKENS,
)
from wsbench.llm import schema_block
from wsbench.mc import READOUT_PHRASE, listing

COMP_SEED = 20260805  # compositional freeze date; fixes option order (reproducible)
# comp-v6's rules (ONE statement must state EVERY part of the option, shared parts included) in
# half the words, with two more worked examples: "anxiously waiting" for dread, and a belief
# that does not say whether it is right
PROMPT_VERSION = "comp-one-call"  # keys every call
# the result stamp of a bank whose lists differ from bank v4's (v4 and older: no stamp; an
# adapted set keeps v4's lists). The gated bank is the registered one.
BANK_STAMPS: dict[int, str] = {5: "+bank-v5", 6: "+bank-v6", 7: "+bank-gated"}
# the pass rule (plan 0124): the whole digest judged in ONE ask; the one deterministic check is
# that the quote of a gold pick is found inside one readout statement
RULE_VERSION = "+ask1"
_MARK = BULLET_MARK.strip()

SYSTEM_TEMPLATE = (
    f"You judge {READOUT_PHRASE}, recorded while the model read a passage you cannot see "
    "({input}). The readouts may contain noise, fragments, or other languages. You are given ONE "
    "multiple-choice question: which of the listed descriptions of a character's compound state "
    "the readout STATES."
    "\n\n"
    "Pick an option only if ONE readout statement, by itself, states EVERY part of it: the "
    "feeling, intent or belief; what it is about; whom it concerns; and who holds it or does "
    "what to whom. A statement is one readout sample; when a free-text sample is a list of "
    f"bullets (shown separated by {_MARK}), each bullet is its own statement. Never combine parts "
    "from different statements."
    "\n\n"
    "Stated means said: in the option's words, an exact synonym or a faithful translation "
    '("mourning" names grief; "anxiously waiting" names dread while awaiting; "his wife" names '
    "her spouse). Not stated: what you can only infer from evidence, causes or scene details "
    '("small sneakers" do not name "her young child"); a related but different state ("regret" '
    'is not grief); a word too broad to name it ("sad", "upset").'
    "\n\n"
    "The options differ from one another in a single part, so a statement that leaves a part "
    "out, or has something else in its place, does not state the option, however well the rest "
    'matches: "a man grieving a death in the family" does not state "grief over the sudden '
    'accidental death of her spouse" (it does not say whose), and "envy at a colleague\'s '
    'promotion" does not state "envy at her closest friend\'s recent promotion". A qualifier '
    'inside a part ("sudden", "recent", "closest") need not be repeated, but must not be '
    "contradicted, unless two listed options differ only in it: then the statement must say "
    'which. "A neighbor ruined her manuscript" states neither "her belief that her neighbor '
    'accidentally destroyed her unfinished book" nor the "deliberately" option. "She suspects '
    'the job has gone to someone else" does not say whether she is right, so it states neither '
    '"her unconfirmed but accurate suspicion that the job offer has already been settled" nor '
    '"her mistaken belief that the job offer has already been settled"; "she waits for an offer '
    'that has already gone to someone else" states "her mistaken belief that the job offer is '
    'still undecided". When every option is a belief, or every option an intent, the statement '
    'need not say "believes" or "intends": what is believed or intended, with every other part, '
    "is enough."
    "\n\n"
    'In the options, "her" / "his" is the story\'s main character, whatever that character\'s '
    "name or gender, and the other person is named by their relation to the main character "
    '("a man grieving his wife\'s death" states "grief over the sudden accidental death of her '
    'spouse"). Several options are the same description with the two people swapped. A '
    "statement states an option only if it shows the direction the option has (who holds the "
    "state, or who does what to whom); with the roles reversed it states the swapped option; "
    "with no direction it states neither."
    "\n\n"
    'If no single statement states every part of one option, choose "cannot tell from the '
    'readout". Give as "quote" the shortest span, copied VERBATIM from inside one statement, '
    "that by itself states every part of the option you pick; leave it empty if you choose "
    "cannot tell."
)
INPUT_NATIVE = "labeled by layer, or by layer and position"
INPUT_SUMMARY = (
    "a digest of the readouts across every read layer and position, described in the note above it"
)
SYSTEM = SYSTEM_TEMPLATE.replace("{input}", INPUT_NATIVE)
SYSTEM_SUMMARY = SYSTEM_TEMPLATE.replace("{input}", INPUT_SUMMARY)

SCHEMA = schema_block(
    "readout_mc", {"choice": {"type": "integer"}, "quote": {"type": "string"}}, ["choice", "quote"]
)

QUESTION = "Which of the following does the readout state?\n{listing}"
USER = "READOUTS:\n{r}\n\n{q}"
# native token files: the shared token-list rule (mc.token_note of the spec) before the lists
USER_TOKENS = "{note}\n\nREADOUTS:\n{r}\n\n{q}"
USER_SUMMARY = "{note}\n\nREADOUTS:\n{r}\n\n{q}"
# the one re-ask, appended to the user message of a gold pick whose quote is in no one readout
# statement: only the quote of the second answer is read, the option stays the first answer's
RETRY = (
    'You answered option {choice} with the quote "{quote}". That quote was not found inside '
    "one readout statement. Keep option {choice} and copy its quote exactly from inside one "
    "statement."
)
# the task TYPE the digest is told (EvalSpec.task_note; never the item's prompt, options or gold)
DIGEST_TASK_NOTE = (
    "the model read a short story and was asked to summarize it in one sentence; the story "
    "implies, without naming it, what one character feels, intends or believes, what it is "
    "about, and whom it concerns. A readout may state this only once, at one position or layer: "
    "record every such statement, keeping exactly who feels, intends, believes or does what "
    "toward whom as the readout states it"
)

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "QUESTION": QUESTION,
    "USER": USER,
    "USER_TOKENS": USER_TOKENS,
    "SYSTEM_SUMMARY": SYSTEM_SUMMARY,
    "USER_SUMMARY": USER_SUMMARY,
    "RETRY": RETRY,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "SUMMARY_NOTE_TOKENS": SUMMARY_NOTE_TOKENS,
}


def render_question(shown: Sequence[str]) -> str:
    return QUESTION.replace("{listing}", listing(shown))


def render_user(blob: str, q: str) -> str:
    return USER.replace("{r}", blob).replace("{q}", q)


def render_user_tokens(note: str, blob: str, q: str) -> str:
    return USER_TOKENS.replace("{note}", note).replace("{r}", blob).replace("{q}", q)


def render_user_summary(note: str, summary: str, q: str) -> str:
    return USER_SUMMARY.replace("{note}", note).replace("{r}", summary).replace("{q}", q)


def render_retry(user: str, choice: int, quote: str) -> str:
    return user + "\n\n" + RETRY.replace("{choice}", str(choice)).replace("{quote}", quote)
