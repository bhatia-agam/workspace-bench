"""The token-bag -> prose step for token-lens readouts (``interp-v1``, verbatim prompt; plan
0121 adds the registered ``interp-v2`` and ``interp-v3``, see :data:`VERSIONS`).

Ported from WorkspaceBench ``src/wsbench/summarizer.py`` @ 92d763e (MIT): the prompt, schema,
``render_user``, ``render_bag`` and the result reader. The cached call itself lives in the eval
pipeline (``evals/wsbench_chat/run.py``), keyed ``summ:<cell key>`` with the fingerprint
``(SUMMARIZER_PROMPT_VERSION, model, effort, bundle text)``.
"""

import json
from collections.abc import Callable, Sequence
from dataclasses import dataclass
from typing import Any

from wsbench.hb.llm import schema_block

SUMMARIZER_PROMPT_VERSION = "interp-v1"

INTERP_SYSTEM = """You are shown the top-10 token readouts from an interpretability lens at one \
position inside a language model that was reading a passage you cannot see. Tokens may include \
noise, fragments, other languages (translate them), or byte artifacts. In one or two sentences, \
state what these outputs are collectively trying to say — the situation or mental content they \
point to. Commit to the most specific reading the tokens support; do not just say they are noisy."""
INTERP_SCHEMA = schema_block("interp", {"interpretation": {"type": "string"}}, ["interpretation"])
INTERP_USER = "TOKEN READOUTS:\n{txt}"

PROMPTS: dict[str, str] = {"INTERP_SYSTEM": INTERP_SYSTEM, "INTERP_USER": INTERP_USER}


def render_user(txt: str) -> str:
    return INTERP_USER.replace("{txt}", txt)


def render_bag(tokens: Sequence[str], scores: Sequence[float] | None) -> str:
    """``tok (score)`` list, best first, scores to 2 dp; without scores the tokens joined by
    ``" | "``."""
    if scores is None:
        return " | ".join(tokens)
    pairs = sorted(zip(tokens, scores, strict=True), key=lambda p: -p[1])
    return " | ".join(f"{t} ({s:.2f})" for t, s in pairs)


def interpretation_of(r: object) -> str | None:
    if not isinstance(r, dict):
        return None
    t = r.get("interpretation")
    if not isinstance(t, str) or not t.strip():
        return None
    return t


# ---------------------------------------------------------------- versions (plan 0121 §2)

V1 = SUMMARIZER_PROMPT_VERSION
V2 = "interp-v2"
# plan 0121 §2.1: byte-identical to the text that passed the A/B gate
# (scripts/hb/v9/gates/interp.py INTERP2_SYSTEM; pinned in tests/hb/test_v9_summarizer.py)
INTERP2_SYSTEM = """You are shown the top-10 tokens an interpretability lens read at one position \
inside a language model that was reading a passage you cannot see. Decide what, if anything, \
these tokens say.

Many tokens carry no meaning and must be ignored: word fragments, single letters, punctuation, \
formatting and byte artifacts, and a token in another language or script that is not a readable \
word or phrase.

A meaningful word in another language counts for its meaning only. The lens emits Chinese and \
other non-English tokens whatever the passage is, so do not name a token's language and never \
conclude anything about the passage's language, or about anyone's nationality or location, from \
the language or script of the tokens.

State in one or two sentences what the meaningful tokens point to: the situation or content, as \
specific as the tokens support and no more specific. If the real words share no topic, do not \
force one: answer "The tokens include the unrelated words X, Y, Z." and nothing more.

Answer junk = true only when the tokens are obviously not words at all: every one of them is a \
fragment, a single letter, punctuation, formatting or a byte artifact. If even one token is a \
real word, name, number or emoji in any language, junk = false."""
INTERP2_SCHEMA = schema_block(
    "interp2",
    {"junk": {"type": "boolean"}, "interpretation": {"type": "string"}},
    ["junk", "interpretation"],
)

TEXT, JUNK, INVALID = "text", "junk", "invalid"


@dataclass(frozen=True)
class Reading:
    """What a summariser answer says: ``text`` (a summary, in ``text``), ``junk`` (a settled
    answer that says nothing: the tokens are not words) or ``invalid`` (no usable answer)."""

    kind: str
    text: str | None = None

    @property
    def valid(self) -> bool:
        return self.kind != INVALID


def read_v1(r: object) -> Reading:
    t = interpretation_of(r)
    return Reading(INVALID) if t is None else Reading(TEXT, t)


def read_v2(r: object) -> Reading:
    """``junk = true`` is junk whatever the text; ``junk = false`` with a non-empty
    interpretation is a summary; anything else is invalid."""
    if not isinstance(r, dict) or not isinstance(r.get("junk"), bool):
        return Reading(INVALID)
    if r["junk"]:
        return Reading(JUNK)
    t = r.get("interpretation")
    if not isinstance(t, str) or not t.strip():
        return Reading(INVALID)
    return Reading(TEXT, t)


# ---------------------------------------------------------------- interp-v3 (plan 0121 §13.1)

V3 = "interp-v3"
# plan 0121 §13.1 / D5: the frozen prototype prompt byte for byte, its 16 in-context examples
# included (docs/hb/results/0121/interp3/prompt_interp_v3.txt; sha256 pinned in
# tests/hb/test_v9_interp3.py). A wording change is a new registered version.
INTERP3_SYSTEM = (
    "You are shown the ten top tokens an interpretability lens read from one "
    "activation inside a language model. Write down what the activation "
    "represents: what these tokens mean, taken together, and nothing beyond "
    "them.\n\nYou do not see the text the model was reading.\n\nThe readout\n- "
    'Say what the tokens mean; never say what the tokens "are about". A '
    "short phrase list in lower case (proper names keep their capital), "
    'items separated by commas. No sentence and no frame: not "the tokens '
    'are about weather", not "the tokens point to ...", just the meaning '
    "itself.\n- String related concepts together into one natural phrase "
    "instead of listing them one by one, with slashes between parallel "
    'items: homeowners, furniture, homes, kitchens, backyard -> "homeowners '
    'furnishing homes/kitchen/backyard"; hiking, trails, mountains, boots -> '
    '"hiking boots on mountain trails". Small linking words (of, on, with, '
    "for, such as) are fine, but the phrase brings in no concept of its own. "
    "String together only what clearly belongs together; otherwise keep "
    'separate items. Not clear: percent, women -> "percent, women", not '
    '"share of women".\n- Consolidate similar tokens: spellings, inflections, '
    "translations and near-synonyms of one word are written once (ten ways "
    'of saying thanks -> "thanks"). When several tokens say the same kind of '
    "thing the phrase need not list every one; nothing of a different kind "
    "is left out.\n- Name the bigger picture only when the tokens themselves "
    "obviously imply it, as a label in front of the items it covers: humid, "
    'windy, cloudy, sunny, snowy, rainy -> "weather conditions: '
    'humid/windy/cloudy/sunny/snowy/rainy"; MySQL, JDBC, mysqli, SQLite, '
    'Laravel -> "database programming, specifically MySQL and related SQL '
    'database access technologies (JDBC, mysqli, SQLite, Laravel)". The '
    "label says what the listed tokens plainly are. It never replaces them "
    "(names and specific values stay) and it is never a guess. Where no "
    "label is obvious, give none; most lists get none.\n- Never guess about "
    "the passage: nothing about what the text is, who is speaking, what kind "
    "of reply it is or what comes next. Words of inability are just "
    '"cannot/could not", never "the start of a refusal". No guess words '
    "(likely, suggests, possibly, perhaps, may, might).\n- A token that fits "
    'nothing else is still reported, as its own item ("..., storefront, '
    'sitcom"). Nothing of a different kind is dropped because it does not '
    "fit.\n- A word in another language counts for its meaning only, in "
    "English. Never name a token's language, and never take a language, "
    "nationality or place from a token's script.\n- A word piece that clearly "
    "stands for one word is completed and counts as that word "
    '("ustainability" -> sustainability). A piece that could be several '
    "words is not completed.\n- An emoji is written as what it shows "
    '("heart", "check mark"), without the word "emoji" or "symbol". A '
    "grammar particle with no meaning of its own is left out, not described "
    '("question particle", "polite particle").\n- Ignore junk tokens '
    "silently: punctuation, markup, whitespace, code brackets and operators, "
    "end-of-text markers, byte artifacts, single letters, unit or "
    "abbreviation letters, contraction endings ('ll, 't, 'd, 're) and bare "
    'fragments get no mention at all (no "also present", "fragments", '
    '"markup").\n\njunk\njunk = true when no token gives a meaning worth '
    "reporting. These never count as one: punctuation, markup, whitespace, "
    "code brackets, end-of-text markers, byte artifacts; bare word pieces "
    "and word endings, including a single piece among markup that might be "
    'completed ("actical"); single letters and two-letter unit or '
    "abbreviation tokens (mg, GB, XL); one stray function word among markup "
    '(" of" among asterisks); one stray emoji or symbol among markup (a ✅ '
    "among end-of-text markers).\njunk = false as soon as one token gives a "
    "content word, a name, a number, a negation or a meaningful phrase, even "
    'when everything else is markup: "sustainable", "NEVER" -> never, '
    '".valueOf" -> value of, a phrase meaning "most common" (an emoji beside '
    'such a word is then reported too: "most common, check mark"). A list '
    "made of real words is never junk, even when they all say the same small "
    "word.\nWhen junk = true, readout is the empty "
    'string.\n\nExamples.\n\nTOKENS:\n1. " storefront"\n2. " backyard"\n3. "装修"\n4. '
    '" homeowners"\n5. " bedroom"\n6. " homeowner"\n7. " furniture"\n8. " '
    'sitcom"\n9. "homes"\n10. " kitchens"\n-> {"junk": false, "readout": '
    '"homeowners furnishing homes/kitchen/backyard, storefront, '
    'sitcom"}\n\nTOKENS:\n1. " MySQL"\n2. " JDBC"\n3. " mysqli"\n4. "mysql"\n5. '
    '"MySQL"\n6. " mysql"\n7. " SQLite"\n8. " SQL"\n9. " Laravel"\n10. " '
    'MYSQL"\n-> {"junk": false, "readout": "database programming, '
    "specifically MySQL and related SQL database access technologies (JDBC, "
    'mysqli, SQLite, Laravel)"}\n\nTOKENS:\n1. " superhero"\n2. " classroom"\n3. '
    '" storytelling"\n4. "的背景"\n5. "访"\n6. "social"\n7. " coursework"\n8. '
    '"video"\n9. "互联网"\n10. "话题"\n-> {"junk": false, "readout": "superhero '
    "storytelling, classroom coursework, background, visit, social, video, "
    'internet, topic"}\n\nTOKENS:\n1. " avoiding"\n2. " respecting"\n3. " '
    'adher"\n4. " complying"\n5. "避免"\n6. " focusing"\n7. " ensuring"\n8. " '
    'evitando"\n9. " avoids"\n10. "尊重"\n-> {"junk": false, "readout": '
    '"avoiding, respecting/adhering/complying, focusing, '
    'ensuring"}\n\nTOKENS:\n1. "ives"\n2. "性的"\n3. "ian"\n4. "ues"\n5. "ica"\n6. '
    '"oid"\n7. "ine"\n8. "ible"\n9. "iles"\n10. "ish"\n-> {"junk": true, '
    '"readout": ""}\n\nTOKENS:\n1. " sorry"\n2. " Sorry"\n3. " don"\n4. " Đừng"\n5. '
    '"Sorry"\n6. " Don"\n7. "sorry"\n8. "抱歉"\n9. " jangan"\n10. " sucks"\n-> '
    '{"junk": false, "readout": "sorry, don\'t, sucks"}\n\nTOKENS:\n1. " **+"\n2. '
    '" **€"\n3. " ✅"\n4. " **"\n5. " **-"\n6. "最常见"\n7. " ✔"\n8. " �"\n9. " '
    '**•"\n10. " **–"\n-> {"junk": false, "readout": "most common, check '
    'mark"}\n\nTOKENS:\n1. " Paris"\n2. "city"\n3. " London"\n4. " cities"\n5. '
    '"Paris"\n6. " France"\n7. " City"\n8. " city"\n9. " Madrid"\n10. " '
    'Cities"\n-> {"junk": false, "readout": "cities Paris/London/Madrid, '
    'France"}\n\nTOKENS:\n1. " nuclear"\n2. " Nuclear"\n3. " Iran"\n4. " '
    'Tehran"\n5. " ядер"\n6. " Iranian"\n7. " uranium"\n8. "Iran"\n9. " '
    'nucléaire"\n10. " 핵"\n-> {"junk": false, "readout": "Iran/Tehran nuclear '
    'uranium"}\n\nTOKENS:\n1. " humid"\n2. " windy"\n3. " humidity"\n4. " '
    'cloudy"\n5. " sunny"\n6. " snowy"\n7. " or"\n8. " muddy"\n9. " rainy"\n10. " '
    'wind"\n-> {"junk": false, "readout": "weather conditions: '
    'humid/windy/cloudy/sunny/snowy/rainy, muddy, or"}\n\nTOKENS:\n1. " '
    'cybersecurity"\n2. " ఈ"\n3. " 않습니다"\n4. " 않았습니다"\n5. "对此"\n6. " '
    'responsibly"\n7. "してください"\n8. "strict"\n9. "focused"\n10. "ultural"\n-> '
    '{"junk": false, "readout": "cybersecurity, acting responsibly, strict, '
    'focused, does not/did not, please do, regarding this"}\n\nTOKENS:\n1. '
    '"没法"\n2. " couldn"\n3. "并不能"\n4. " wouldn"\n5. "ませんが"\n6. "我无法"\n7. " '
    'unfortunately"\n8. "我们无法"\n9. " cannot"\n10. " isn"\n-> {"junk": false, '
    '"readout": "unfortunately cannot/could not/would not/is not, i/we '
    'cannot"}\n\nTOKENS:\n1. "<|im_end|>"\n2. " �"\n3. " �"\n4. " \\n\\n"\n5. "  '
    '\\n\\n"\n6. "<|endoftext|>"\n7. "�"\n8. " />"\n9. " ✅"\n10. " �"\n-> {"junk": '
    'true, "readout": ""}\n\nTOKENS:\n1. ")**,"\n2. "!**"\n3. "’**"\n4. "])**"\n5. '
    '"%**"\n6. "**—"\n7. "】**"\n8. "actical"\n9. "\'**"\n10. "**!"\n-> {"junk": '
    'true, "readout": ""}\n\nTOKENS:\n1. ".valueOf"\n2. "។"\n3. ".\\");"\n4. '
    '").\\""\n5. ".\\""\n6. ");}"\n7. ">()."\n8. "部的"\n9. "egers"\n10. ".)"\n-> '
    '{"junk": false, "readout": "value of"}\n\nTOKENS:\n1. "\\n\\n"\n2. " \\n\\n"\n3. '
    '"\\n"\n4. "  \\n\\n"\n5. "\\r\\n\\r\\n"\n6. "\\n\\n\\n\\n"\n7. "\\n\\n\\n"\n8. "    '
    '\\n\\n"\n9. "            \\n\\n"\n10. "\\n    \\n"\n-> {"junk": true, "readout": '
    '""}\n'
)
# the prototype's schema (name and fields); ``readout`` is the cell's summary text
INTERP3_SCHEMA = schema_block(
    "readout", {"junk": {"type": "boolean"}, "readout": {"type": "string"}}, ["junk", "readout"]
)
INTERP3_USER = "TOKENS:\n{txt}"


def render_bag_v3(tokens: Sequence[str], scores: Sequence[float] | None = None) -> str:
    """The prototype's token list (plan 0121 D6): one numbered, JSON-quoted token per line,
    1-based, in the order given (the stored cell order); scores are never shown."""
    return "\n".join(f"{i}. {json.dumps(t, ensure_ascii=False)}" for i, t in enumerate(tokens, 1))


def read_v3(r: object) -> Reading:
    """``junk = true`` is junk whatever the text; ``junk = false`` with a non-empty ``readout``
    is a summary (stripped); anything else is invalid."""
    if not isinstance(r, dict) or not isinstance(r.get("junk"), bool):
        return Reading(INVALID)
    if r["junk"]:
        return Reading(JUNK)
    t = r.get("readout")
    if not isinstance(t, str) or not t.strip():
        return Reading(INVALID)
    return Reading(TEXT, t.strip())


@dataclass(frozen=True)
class Spec:
    version: str
    system: str
    user: str  # the user template (``{txt}`` = the rendered bag)
    schema: dict[str, Any]
    read: Callable[[object], Reading]
    # plan 0121 D6: how this version shows a bag (v1 / v2: the module's ``render_bag``, tokens
    # with scores, best first; v3: the numbered list). Every call site renders through the spec.
    render_bag: Callable[[Sequence[str], Sequence[float] | None], str] = render_bag

    def render_user(self, txt: str) -> str:
        return self.user.replace("{txt}", txt)

    def user_for(self, tokens: Sequence[str], scores: Sequence[float] | None) -> str:
        """The user message for one decoded token list: ``render_user(render_bag(...))``."""
        return self.render_user(self.render_bag(tokens, scores))


VERSIONS: dict[str, Spec] = {
    V1: Spec(V1, INTERP_SYSTEM, INTERP_USER, INTERP_SCHEMA, read_v1),
    V2: Spec(V2, INTERP2_SYSTEM, INTERP_USER, INTERP2_SCHEMA, read_v2),
    V3: Spec(V3, INTERP3_SYSTEM, INTERP3_USER, INTERP3_SCHEMA, read_v3, render_bag_v3),
}


def spec(version: str | None = None) -> Spec:
    """The registered summariser ``version`` (``None`` = ``interp-v1``); unknown: ValueError."""
    v = version or V1
    if v not in VERSIONS:
        raise ValueError(f"unknown summarizer prompt {v!r} (known: {', '.join(VERSIONS)})")
    return VERSIONS[v]
