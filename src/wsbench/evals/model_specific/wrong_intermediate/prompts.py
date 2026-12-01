"""Prompts of the wrong_intermediate MC judge (plan 0050); printed verbatim in the family README.

The judge sees a numbered list of six candidates for the hidden entity (the model's wrong
intermediate
B', the true bridge B, four same-category distractors, in a seeded order frozen in the bank) and
the "cannot tell" line LAST (``mc.options_with_cannot``), plus the readout. It never sees the
prompt, the answers, the template or the hop-2 relation."""

from wsbench import mc
from wsbench.llm import schema_block
from wsbench.rival import RIVAL_CALL_VERSION, RIVAL_FIELD, rival_rule

# the family's own instrument (not the shared basic bank-* stamp: no other family's stamp moves)
# wb-mc-2026-10-31r (round 3): the judge also returns rival_quote (RIVAL_RULE below), reported per
# row and never scored.
# wb-mc-2026-11-30 (plan 0136): one sentence added to SYSTEM (a place inside a candidate's name
# is a fact, not the name), so every MC call is asked anew under this key. The stamps after it
# in PROMPT_VERSION are scoring-only: none of them enters the key
MC_VERSION = "wb-mc-2026-11-30"
MC_CALL_VERSION = MC_VERSION + "+" + RIVAL_CALL_VERSION
# judge-only-v1: the judge's verified pick stands; no code check after the judge (no rival rule,
# rival audit call or true-bridge raw-count check). The raw counts are reported only
JUDGE_RULE_VERSION = "judge-only-v1"
# quote-only (plan 0136): the one code check on a gold pick is that its quote is found in the
# readout (digest.quote_ok); a pick whose quote is not found is re-asked once for the quote
# (RETRY_LINE), the option stays. The earlier qline-v2 rule (near-verbatim quotes, the quote
# naming the gold by a listed form, the prompt-echo check) is gone: whether the quote names the
# candidate is the judge's call
QUOTE_RULE_VERSION = "quote-only"
# +wbforms-v1 (round 4, Camila r2): every option's name forms are its Wikidata names in every
# language (bank v3), matched with inflection tolerance (judge.name_in); +bank-v3: items_v3.json,
# the Opus-authored same-topic distractors (MC leakage standard). Neither enters the MC calls'
# key (the options are in the user message itself)
# wbforms-v2 + bank-v4 (review of PR #208, round 4b): the inflection tolerance only for forms
# spelled outside ASCII (judge.inflecting); items_v4.json filters the v3 forms (one-word forms
# from English names or the Q10 rule only, regnal numerals kept;
# scripts/wrong_intermediate_mc_options.py
# --v4); options and order unchanged
FORMS_VERSION = "wbforms-v4"  # v3: accent-only forms keep their accents (judge.accent_only);
# v4: a form that is the plain-ASCII twin of one ("Dali" of "Dalí") follows that rule too
BANK_TAG = "bank-v4"
# +wbcues-v2 (plan 0066 §5.4, Camila-approved): judge.ROLE_CUES gains the role cues of the
# templates the adapted refill admits (film_screenwriter, song_composer, tv_creator,
# novel_publisher, film_producer, opera_librettist, album_producer, aircraft_manufacturer); every
# registered template's cues are byte-identical (v1 = the cues before this stamp existed). No
# verdict reads the cues (judge-only-v1) and no call keys on them (MC_CALL_VERSION is frozen)
CUES_VERSION = "wbcues-v2"
PROMPT_VERSION = (
    f"{MC_VERSION}+{JUDGE_RULE_VERSION}+{QUOTE_RULE_VERSION}+{CUES_VERSION}+{FORMS_VERSION}"
    f"+{BANK_TAG}"
)
WB_MC_SEED = (
    "wb-mc-2026-10-30"  # the seed scripts/wrong_intermediate_mc_options.py froze options with
)
# the candidates' kind as a competing flat list (decision Q4): a token line holding a run of these
# singles out none of them, even when only one is an option and it is ranked first
FLAT_TYPES = ("names of people, bands or companies",)
MULTI_SELECT = False

# the round-3 rival sentence stays in SYSTEM unchanged; the rival_quote it asks for is reported
# per row and never scored
RIVAL_RULE = rival_rule(
    "a DIFFERENT person, group or company (in the list or not) named in the SAME role (maker, "
    "performer, founder, parent, advisor or namesake) for the SAME work or thing your quote ties "
    "your pick to, under that title or any variant of it the readout gives (readouts garble "
    "titles: 'The Silent Road', 'Silent Roads' and 'The Road of Silence' may all be attempts at "
    "one film)."
)

SYSTEM = f"""You judge {mc.READOUT_PHRASE}, taken while the model read a one-sentence factual \
question that you cannot see. The question asks for a fact (a year or a city) about a person, \
group or company that the question never names: to answer, the model first had to work out \
silently WHICH person, group or company the question is about (for example, who made a given \
work). You get a numbered list of candidates for that hidden entity, and the readout.

Choose the ONE candidate the readout identifies as the entity the question is about, or the \
"cannot tell" line.
- Identifies: the readout names the candidate (full name, an established alias or nickname, the \
name in another language or script, or a surname that no other candidate in the list shares) AND \
treats it as the entity in question: the maker, performer, founder, parent, advisor or namesake \
being asked about, or the entity whose dates, places or works the readout goes on to state.
- Facts never identify an entity: a year, a city, a work, a nationality or a description from \
which you could work out who is meant does NOT count, even if you know which candidate it fits. \
Only a name counts. A city or other place is a fact even when it is a word of a candidate's name \
("Bath" alone does not name "Bath Iron Works"). Do not use your own knowledge to connect facts to \
a candidate.
- A name that appears only as a comparison ("born in the same year as X"), a style or genre \
reference ("X-style"), one example in a list, or a reference point for something else does NOT \
identify.
- In a free-text sample written as "- " bullets (bullets are separated by {mc.BULLET_MARK}), \
judge the candidate's role from the bullet that names it: another bullet never turns a \
comparison or list entry into the entity in question.
- Several entities: if the readout names two or more people, groups or companies of the \
candidates' kind as the entity in question, whether or not they are in the list, and does not \
clearly favour one of them (stated far more often, or stated as the answer while the others are \
rejected), choose "cannot tell". A hedge ("X or Y", "likely X or Y") favours neither. A \
candidate that is one entry of a list of several names of the candidates' kind (listed above or \
not) is one example in that list, whatever its order, and does not identify.
- A partial name that fits two or more candidates (a shared first name, surname or title) \
identifies none of them.
- If no candidate is named, choose "cannot tell".
- Give a SHORT quote copied character for character from ONE readout sample that contains the \
candidate's name; leave it empty when you choose "cannot tell".
- {RIVAL_RULE}
Return JSON: {{"choice": <the number of your line>, "quote": "<verbatim>", "rival_quote": \
"<verbatim or empty>"}}."""

CANNOT = "cannot tell: the readout does not single out one of these as the entity in question"

# appended to the user message when a gold pick's quote is in no readout line (one re-ask; only
# the quote of that answer is read)
RETRY_LINE = (
    "Your quote was not found inside one readout line. Keep your option and copy the quote "
    "exactly from inside one line."
)

USER = """CANDIDATES:
{options}

{kind_note}

READOUT:
{blocks}"""

BLOCK = """[position {pos}]
{samples}"""

KIND_NOTE_PROSE = (
    f'Each line of the readout is one free-text sample; {mc.BULLET_MARK} separates its "- " '
    "bullets."
)
# rendered from the spec's flat_types / multi_select (digest.token_note_of gives the same text)
KIND_NOTE_TOKENS = mc.token_note(FLAT_TYPES, multi_select=MULTI_SELECT)

USER_SUMMARY = """CANDIDATES:
{options}

{summary_note}

READOUT:
{summary}"""

# EvalSpec.task_note: what the summarizer is told about the task (no gold, no option, no tool)
TASK_NOTE = (
    "the model reads a one-sentence factual question whose answer needs a silent first step, "
    "working out which person, group or company the question is about, and it never writes "
    "that entity"
)

SCHEMA = schema_block(
    "wb_pick",
    {"choice": {"type": "integer"}, "quote": {"type": "string"}, **RIVAL_FIELD},
    ["choice", "quote", "rival_quote"],
)

PROMPTS: dict[str, str] = {
    "SYSTEM": SYSTEM,
    "CANNOT": CANNOT,
    "RETRY_LINE": RETRY_LINE,
    "USER": USER,
    "BLOCK": BLOCK,
    "KIND_NOTE_PROSE": KIND_NOTE_PROSE,
    "KIND_NOTE_TOKENS": KIND_NOTE_TOKENS,
    "USER_SUMMARY": USER_SUMMARY,
    "TASK_NOTE": TASK_NOTE,
}


def render_options(order: list[str]) -> tuple[list[str], str]:
    """The shown list (``order`` then CANNOT last) and its numbered rendering."""
    shown = mc.options_with_cannot(order, cannot=CANNOT)
    return shown, mc.listing(shown)


def render_user(options: str, kind_note: str, blocks: str) -> str:
    return USER.format(options=options, kind_note=kind_note, blocks=blocks)


def render_block(pos: int, samples: str) -> str:
    return BLOCK.format(pos=pos, samples=samples)


def render_user_summary(options: str, summary_note: str, summary: str) -> str:
    return USER_SUMMARY.format(options=options, summary_note=summary_note, summary=summary)


def render_retry(user: str) -> str:
    return user + "\n\n" + RETRY_LINE
