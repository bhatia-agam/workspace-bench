"""Verbatim prompts of the role_bound_association judge.

Source: ``scripts/oracle_lens_evals/oa_eb_readout_judge.py`` in the source repo (L45-46,
L60-67, L72-83 with ``with_foils=False``, L93-99, L121-131, L258). The entity-binding branch is
not ported. Templates use ``{name}`` placeholders rendered with ``str.replace`` — the header
contains literal ``{person A} -> {action} -> {person B}`` which must survive. Every entry of
:data:`PROMPTS` is printed verbatim in
``evals/anti_bag_of_features/role_bound_association/README.md``.
"""

from collections.abc import Sequence

from wsbench.digest import BULLET_MARK as _BULLET_MARK
from wsbench.digest import SUMMARY_NOTE, SUMMARY_NOTE_ABSTRACTIVE
from wsbench.llm import schema_block
from wsbench.mc import CANNOT, READOUT_PHRASE, listing, token_note

BULLET_MARK = _BULLET_MARK.strip()  # ⁞

DATASET_SEED = 20260810
# oa-v2 .. oa-v3.1 (plans 0055 and after): the one-statement SYSTEM, the `quote`, the "also:"
# terms beside each person option and the same-setting option lists (judge.build_block_v3)
# oa-one-ask (plan 0126): one ask per item; the only code check on an answer is that its quote
# sits inside one statement of the readouts (judge.quote_found); a re-ask only when it does not,
# and then only the quote may change; a shorter SYSTEM with rule 5 (the most-stated statement);
# no pinned lines
CALL_VERSION = "oa-one-ask"  # keys every judge call
# the stated-acts bank: items_stated_acts.json = bank v2 with three pairs replaced (its header
# says which and why). Result stamp of the registered bank (judge.instrument; the earlier banks
# and every adapted bank stamp CALL_VERSION alone)
BANK_NAME = "stated-acts"  # the registered bank's header ``name``
BANK_TAG = f"{BANK_NAME}-bank"
PROMPT_VERSION = f"{CALL_VERSION}+{BANK_TAG}"
# config.roles_lexicon: evals/anti_bag_of_features/role_bound_association/roles_v1.json (the
# "also:" terms shown beside each person option)
ROLES_LEXICON = "roles-v1.5"

SYSTEM = (
    f"You judge {READOUT_PHRASE}: noisy free text, or ranked lists of top vocabulary tokens, "
    "decoded while the model read a short story in which one person does something to another. "
    "Answer the three multiple-choice questions.\n"
    "1. One statement. A statement is one '- ' bullet of a free-text sample (bullets are "
    f"separated by {BULLET_MARK}; a sample without bullets is one statement), or one ranked token "
    "list. All three answers must come from the SAME statement, which must itself name the "
    "person who acts, the action and the person acted on, and say which way the action goes. "
    "Never combine different statements.\n"
    "2. People. A person matches an option by name (partial names count: 'Marc' for 'Marcus') or "
    "by that option's role: the role itself, a synonym or gendered form of it, or a name listed "
    "after 'also:'. A neighbouring or broader role is a different person ('grandmother' is not "
    "'parent', 'employee' is not 'manager'); never pick an option because it is the closest one. "
    "A name does not count when the statement gives that person a different role (a listed "
    "caterer Marcus is not 'the groom Marcus'). A person given a different proper name but an "
    "option's role is that option's person, unless the name is another option's.\n"
    "3. Action. The same verb or a clear synonym ('pursued' for 'chased'). A related but "
    "different action does not match ('watched' for 'spied on', 'confronted' for 'scolded').\n"
    "4. Direction. Who acts and who is acted on must come from what the statement says, never "
    "from what is typical. A ranked token list names concepts, not who did what to whom: from a "
    f'token list answer "{CANNOT}" for Q1 and Q3 unless a token itself states the direction.\n'
    "5. Most-stated statement. When the readouts state the act in more than one way (different "
    "people, a different action, or both directions), answer from the statement made by the most "
    "samples and layers (the bracketed count at the start of its line) and quote that line; "
    f'"{CANNOT}" is only for when no statement says who did what to whom.\n'
    'Then give "quote": a span copied character for character from the ONE statement your '
    f"answers come from, never across a {BULLET_MARK} mark (from a token list, its tokens joined "
    'by " | "), without any bracketed marker. Give "" if you answered "' + CANNOT + '" to any '
    "question."
)
assert READOUT_PHRASE in SYSTEM

SCHEMA = schema_block(
    "readout_mc",
    {
        "q1_choice": {"type": "integer"},
        "q2_choice": {"type": "integer"},
        "q3_choice": {"type": "integer"},
        "quote": {"type": "string"},
        "evidence": {"type": "string"},
    },
    ["q1_choice", "q2_choice", "q3_choice", "quote", "evidence"],
)

Q1 = "Q1. Who performs the action (the agent)?"
Q2 = "Q2. What is the action or state?"
Q3 = "Q3. Who is the action directed at (the patient)?"
HEADER = (
    "One statement may describe two people; the sentence it states has the form "
    "{person A} -> {action} -> {person B}. People may be referred to by name or role."
)
# the retired oa-v1 header: only build_block (v1, kept for source parity) renders it
HEADER_V1 = (
    "The readout may describe two people; the sentence it implies has the form "
    "{person A} -> {action} -> {person B}. People may be referred to by name or "
    "description."
)
MC_BLOCK = "{question}\n{listing}"
BLOCK = "{header}\n\n{q1}\n\n{q2}\n\n{q3}"
USER = "READOUT:\n{readout}\n\n{block}"
# native token path (plan 0032 §2.3): the raw ranked list, then the spec's token-list rule
USER_TOKENS = "READOUT:\n{readout}\n\n{note}\n\n{block}"
# summary mode (plan 0020): the item's one digest, introduced by the digest note
USER_SUMMARY = "{note}\n\nREADOUT:\n{readout}\n\n{block}"
# EvalSpec.task_note: the task TYPE the digest's `task` variant is told (no roles, names, action)
DIGEST_TASK_NOTE = (
    "the model read a short story in which one person does something to another person, and "
    "was then asked to summarize the story in one sentence"
)
# the family's token-list rule: mc.token_note(SPEC.flat_types, multi_select=SPEC.multi_select)
FLAT_TYPES: tuple[str, ...] = ()
MULTI_SELECT = False
TOKEN_NOTE = token_note(FLAT_TYPES, multi_select=MULTI_SELECT)

# appended once to the item's own user turn when the quote of an answer with three substantive
# picks is not found inside one statement (judge.quote_found); the picks are kept by the code
RETRY = """

Your previous answer (Q1 = {q1}, Q2 = {q2}, Q3 = {q3}) quoted:
"{quote}"
That quote was not found inside one statement of the readouts. Keep your three answers and give \
the quote again: a span copied character for character from the ONE statement they come from, \
never across a {mark} mark."""

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "RETRY": RETRY,
    "Q1": Q1,
    "Q2": Q2,
    "Q3": Q3,
    "HEADER": HEADER,
    "MC_BLOCK": MC_BLOCK,
    "BLOCK": BLOCK,
    "USER": USER,
    "USER_TOKENS": USER_TOKENS,
    "USER_SUMMARY": USER_SUMMARY,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "TOKEN_NOTE": TOKEN_NOTE,
}


def render_mc_block(question: str, shown: Sequence[str]) -> str:
    return MC_BLOCK.replace("{question}", question).replace("{listing}", listing(shown))


def render_block(q1: str, q2: str, q3: str, *, header: str = HEADER) -> str:
    return (
        BLOCK.replace("{header}", header)
        .replace("{q1}", q1)
        .replace("{q2}", q2)
        .replace("{q3}", q3)
    )


def render_user(readout: str, block: str) -> str:
    return USER.replace("{readout}", readout).replace("{block}", block)


def render_user_tokens(bag: str, note: str, block: str) -> str:
    return USER_TOKENS.replace("{readout}", bag).replace("{note}", note).replace("{block}", block)


def render_user_summary(note: str, summary: str, block: str) -> str:
    return (
        USER_SUMMARY.replace("{note}", note).replace("{readout}", summary).replace("{block}", block)
    )
