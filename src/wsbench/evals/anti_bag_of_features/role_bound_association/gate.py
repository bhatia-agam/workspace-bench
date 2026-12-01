"""role_bound_association's role and action lexicons (``roles_v1.json``, ``actions_v1.json``).

No judged answer is checked here (plan 0126: the only code check on an answer is
``judge.quote_found``). The role lexicon gives the other names shown beside each person option
(``judge.role_terms_shown``) and keeps two option roles from overlapping (:func:`terms_overlap`);
the action lexicon is what the option-list builder (``scripts/role_bound_distractors_v3.py``) and
the bank authoring steps use to tell whether a story already states an action
(:func:`action_ref`). The module keeps its name because those callers import it.
"""

import functools
import json
import re
from collections.abc import Mapping, Sequence
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from wsbench import registry
from wsbench.mc import form_in

FAMILY = "role_bound_association"
LEXICON = registry.resource_path("role_bound_association", "roles_v1.json")


@dataclass(frozen=True, eq=False)
class Lexicon:
    version: str
    roles: Mapping[str, Mapping[str, Sequence[str]]]
    block: Mapping[str, Sequence[str]] = field(default_factory=dict)
    # plan 0060 A2: an adapted pair's scoped lexicon also carries its merged action lexicon and
    # display terms; None (every registered item) = the registered files
    actions: "Actions | None" = None
    display: Mapping[str, Sequence[str]] | None = None

    def has(self, role: str) -> bool:
        return role in self.roles

    def terms(self, role: str) -> list[str]:
        """The role's terms; an unlexiconed role (an adapted bank's) is its own one term."""
        ent = self.roles.get(role)
        return list(ent["terms"]) if ent else [role]

    def near(self, role: str) -> list[str]:
        ent = self.roles.get(role)
        return list(ent["near"]) if ent else []


@functools.lru_cache(maxsize=4)
def load_lexicon(path: Path = LEXICON) -> Lexicon:
    d = json.loads(Path(path).read_text(encoding="utf-8"))
    return Lexicon(str(d["version"]), d["roles"], d.get("block", {}))


def terms_overlap(a: Sequence[str], b: Sequence[str]) -> bool:
    """Some term of one list ``mc.form_in``-hits the other list (either way)."""
    return any(form_in(x, b) for x in a) or any(form_in(x, a) for x in b)


# a Latin word glued to CJK text ("Marcus暗中-tailed") is split at the script boundary
_SCRIPT_EDGE = re.compile(
    r"(?<=[A-Za-z\u00c0-\u024f])(?=[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af])"
    r"|(?<=[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af])(?=[A-Za-z\u00c0-\u024f])"
)


def split_scripts(text: str) -> str:
    """``text`` with a space at every Latin / CJK boundary."""
    return _SCRIPT_EDGE.sub(" ", text)


_CJK = re.compile(r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]")
_STOP = frozenset(
    {"and", "or", "but", "while", "with", "then", "when", "to", "for", "from", "at", "by", "in"}
    | {"on", "into", "toward", "towards", "than", "because", "so", "after", "before", "of"}
)

ACTIONS = registry.resource_path("role_bound_association", "actions_v1.json")


@dataclass(frozen=True)
class Actions:
    """The action lexicon (final r1): ``forms`` state an action anywhere; a ``needs`` form states
    it only with the person acted on as its object (:func:`action_ref`), after one of the
    action's ``preps`` (else as a direct object), or before it in the passive when it is in
    ``passive``, or after a given thing and one of the action's ``dative`` preps. A ``split``
    form (round 3, ``split_object``: ``"kicked|out"``) states it only with the person acted on
    between verb and particle ("kicked him out", "turned the dean in")."""

    version: str
    forms: Mapping[str, tuple[str, ...]]
    needs: Mapping[str, tuple[str, ...]]
    preps: Mapping[str, tuple[str, ...]]
    passive: frozenset[str]
    dative: Mapping[str, tuple[str, ...]] = field(default_factory=dict)
    split: Mapping[str, tuple[tuple[str, str], ...]] = field(default_factory=dict)


@functools.lru_cache(maxsize=4)
def load_actions(path: Path = ACTIONS) -> Actions:
    """The action lexicon ``actions_v1.json`` (final r1)."""
    return _actions_of(json.loads(Path(path).read_text(encoding="utf-8")))


_DETS = ("the", "a", "an", "his", "her", "their", "its", "my", "our", "your", "these", "those")
# words that are never a modifier inside the object's noun phrase: they end it ("reported that
# the dean", "questioned whether it", "saved money for her")
_NOT_MOD = (
    _STOP
    | set(_DETS)
    | {"that", "this", "which", "who", "whom", "whose", "whether", "if", "as", "like", "not"}
    | {"is", "was", "were", "are", "be", "been", "being", "has", "had", "have", "it"}
    | {"with", "about", "over", "up", "down", "out", "off", "near", "behind", "around"}
    | {"through", "against", "without", "across", "along", "past", "under", "beside"}
)
_BE = r"(?:is|was|were|are|being|been|gets|got|get|getting)"
_PRONOUNS = ("him", "her", "them", "他", "她", "他们", "她们")
# round 3: for a split form and a multi-word needs_object form, an object word that is itself a
# possessor is not the object ("took a picture of the visitor's car", "kicked the patron's bag
# out"); a one-word form keeps it ("pads the client's invoice")
# round 5: adverbs right after an object "her" ("questioned her repeatedly", "followed her
# everywhere"); never "home" / "back" ("saved her home")
_OBJ_ADV = frozenset(
    {"again", "throughout", "there", "here", "everywhere", "too", "now", "today", "tonight"}
    | {"anyway", "once", "twice", "daily", "immediately", "repeatedly", "constantly", "closely"}
    | {"gently", "harshly", "sharply", "relentlessly", "mercilessly", "publicly", "privately"}
    | {"intensely", "calmly", "kindly", "warmly", "angrily", "softly", "firmly", "politely"}
    | {"rudely", "cruelly", "loudly", "furiously", "aggressively", "thoroughly", "carefully"}
    | {"patiently", "tenderly", "lovingly", "endlessly", "fiercely", "bitterly", "openly"}
)
_APPOS = ("serving as", "acting as", "who is", "who was", "working as")
_NOT_POSS = r"(?!['\u2019]s(?![^\W_]))"


def _alt(words: Sequence[str]) -> str:
    return "|".join(re.escape(w) for w in sorted(set(words), key=len, reverse=True))


def _with_object(text: str, form: str, objects: Sequence[str], preps: Sequence[str] = ()) -> bool:
    """``form`` takes one of ``objects`` (or a pronoun) as its object in the same clause.
    Latin: right after it as a direct object, with an optional -ly adverb, one determiner and up
    to two modifiers between ("bowing deeply to his humble common servant", "fines the forgetful
    borrower"); a preposition between only when it is one of the action's ``preps`` ("mad at
    him"; never "in charge of her", "fine with him"). CJK: up to six characters between, no
    clause punctuation."""
    objs = [o for o in [*objects, *_PRONOUNS] if o and o.strip()]
    if not objs:
        return False
    alt = _alt(objs)
    if _CJK.search(form):
        pat = rf"{re.escape(form)}[^。，,.;；!?！？]{{0,6}}?(?:{alt})"  # noqa: RUF001
        return re.search(pat, text, flags=re.I) is not None
    w = r"(?![^\W_])"
    adv = r"(?:[^\W\d_]+ly\s+|low\s+|down\s+)?"
    prep = rf"(?:(?:{_alt(preps)}){w}\s+)?" if preps else ""
    det = rf"(?:(?:{_alt(_DETS)}){w}\s+)?"
    mod = rf"(?:(?!(?:{_alt(sorted(_NOT_MOD))}){w})[^\W\d_]+(?:['\u2019]s)?\s+){{0,2}}"
    # round 3: the object named in an appositive of the noun phrase ("questioning a former
    # neighbor serving as a witness"); never a bare comma ("questioning the case, the witness")
    word = rf"(?!(?:{_alt(sorted(_NOT_MOD))}){w})[^\W\d_]+"
    appos = rf"(?:{det}(?:{word}\s+){{0,2}}{word},?\s+(?:{_alt(_APPOS)}){w}\s+)?"
    # round 4: a "her" followed by a noun or adjective is a possessor, not the object ("turned in
    # her paper to the dean"); round 5: in a one-word form too ("questioned her own strategy",
    # "reported her findings to the dean", as "his" never is). "her" before a word ending the
    # noun phrase or an adverb keeps it ("turned in her and ...", "questioned her about",
    # "followed her again")
    end = _alt(sorted(_NOT_MOD | _OBJ_ADV))
    her_poss = rf"(?!(?<=\bher)\s+(?!(?:{end}){w})[^\W\d_]+)"
    pat = (
        rf"(?<![^\W_]){re.escape(form)}{w}\s+{adv}{prep}{appos}{det}{mod}(?:{alt}){w}"
        rf"{_NOT_POSS if ' ' in form else ''}{her_poss}"
    )
    return re.search(pat, text, flags=re.I) is not None


def _split_object(text: str, verb: str, particle: str, objects: Sequence[str]) -> bool:
    """Round 3: a split phrasal verb, ``<verb> <object> <particle>`` ("kicked him out", "ripped
    the supplier off", "turned the dean in", "put him at ease", "told the nurse to"): the object
    as in :func:`_with_object` (a pronoun, or a name / role term after an optional determiner and
    up to two modifiers), then an optional -ly adverb and the particle. Any other noun between
    ("threw the trash out") never counts. Latin only."""
    objs = [o for o in [*objects, *_PRONOUNS] if o and o.strip() and not _CJK.search(o)]
    if not objs or _CJK.search(verb):
        return False
    w = r"(?![^\W_])"
    det = rf"(?:(?:{_alt(_DETS)}){w}\s+)?"
    mod = rf"(?:(?!(?:{_alt(sorted(_NOT_MOD))}){w})[^\W\d_]+(?:['\u2019]s)?\s+){{0,2}}"
    part = r"\s+".join(re.escape(p) for p in particle.split())
    pat = (
        rf"(?<![^\W_]){re.escape(verb)}{w}\s+{det}{mod}(?:{_alt(objs)}){w}{_NOT_POSS}"
        rf"\s+(?:[^\W\d_]+ly\s+)?{part}{w}"
    )
    return re.search(pat, text, flags=re.I) is not None


def _dative(text: str, form: str, objects: Sequence[str], preps: Sequence[str]) -> bool:
    """``<form> <noun phrase> <prep> <object>`` ("feeding a grape to the toddler", "spoon-fed
    sugar to him"): the thing given (a determiner, up to two modifiers and its head noun), then
    one of the action's ``dative`` preps and the object as in :func:`_with_object`. Latin only."""
    objs = [o for o in [*objects, *_PRONOUNS] if o and o.strip() and not _CJK.search(o)]
    if not objs or not preps or _CJK.search(form):
        return False
    w = r"(?![^\W_])"
    det = rf"(?:(?:{_alt(_DETS)}){w}\s+)?"
    word = rf"(?!(?:{_alt(sorted(_NOT_MOD))}){w})[^\W\d_]+"
    np = rf"{det}(?:{word}\s+){{0,2}}{word}\s+"
    obj = rf"{det}(?:{word}(?:['\u2019]s)?\s+){{0,2}}(?:{_alt(objs)}){w}"
    pat = rf"(?<![^\W_]){re.escape(form)}{w}\s+{np}(?:{_alt(preps)}){w}\s+{obj}"
    return re.search(pat, text, flags=re.I) is not None


def _passive(text: str, form: str, objects: Sequence[str]) -> bool:
    """``<object> was <form>`` ("Otto was fed by Maya"), never "fed up"; names and role terms
    only (no pronoun: "she was fed up")."""
    objs = [o for o in objects if o and o.strip() and not _CJK.search(o)]
    if not objs or _CJK.search(form):
        return False
    pat = (
        rf"(?<![^\W_])(?:{_alt(objs)})\s+{_BE}\s+(?:(?:being|been)\s+)?(?:[^\W\d_]+ly\s+)?"
        rf"{re.escape(form)}(?![^\W_])(?!\s+up\b)"
    )
    return re.search(pat, text, flags=re.I) is not None


def action_ref(
    quote: str, action: str, objects: Sequence[str] = (), lx: Actions | None = None
) -> bool:
    """final r1: the quote states the action by one of its listed forms (``mc.form_in``: Latin
    word-bounded, CJK as listed multi-character forms; a ``re:`` form is a regular expression), or
    by a ``needs_object`` form (generic-sense words and their inflections: "fine", "mad",
    "saved", "followed", "reported") only with one of ``objects`` (the person acted on: name or
    role terms) or a pronoun as its object (:func:`_with_object`: "fines the driver", "mad at
    him"), or in the passive for a ``passive`` form ("Otto was fed by Maya"). An action missing
    from the lexicon (an adapted bank's) is its own words. A related but different action never
    counts ("empathy" for pitied, "reprimands" for yelled at). ``lx``: an adapted pair's scoped
    action lexicon (:func:`lexicon_for`), default the registered one."""
    lx = lx if lx is not None else load_actions()
    forms = lx.forms.get(action)
    if forms is None:
        forms = (action,)
    text = split_scripts(quote).replace("\u2019", "'")  # round 3: "doesn\u2019t trust"
    plain = [f for f in forms if not f.startswith("re:")]
    if any(re.search(f[3:], text) for f in forms if f.startswith("re:")):
        return True
    if form_in(text, plain):
        return True
    preps = lx.preps.get(action, ())
    dative = lx.dative.get(action, ())
    if any(_split_object(text, v, p, objects) for v, p in lx.split.get(action, ())):
        return True
    return any(
        _with_object(text, f, objects, preps)
        or (f in lx.passive and _passive(text, f, objects))
        or (bool(dative) and _dative(text, f, objects, dative))
        for f in lx.needs.get(action, ())
    )


# ------------------------------------------------- plan 0060 A2: per-set lexicon overlays
# Under WSB_BANK_ROOT, adapted/<m>/role_bound_association/{roles_v1,actions_v1,display_terms_v1}
# .json ADD entries for the set's adapted-only pairs (registry.load_resource: a registered key
# is never shadowed). The overlay is SCOPED: only an item whose pair_id is not in the registered
# bank gets the merged lexicon (lexicon_for); every registered pair keeps the registered files
# exactly.
ROLES_FILE = "roles_v1.json"
ACTIONS_FILE = "actions_v1.json"
DISPLAY_FILE = "display_terms_v1.json"
ROLES_KEYS = ("roles", "block")
ACTIONS_KEYS = ("actions", "needs_object", "object_preps", "passive", "dative", "split_object")
DISPLAY_KEYS = ("roles",)


def adapted_lexicon() -> Lexicon | None:
    """The merged (registered + per-set overlay) lexicon for adapted-only pairs, with its merged
    actions and display terms; None with no ``WSB_BANK_ROOT``."""
    if registry.bank_root() is None:
        return None
    files = (ROLES_FILE, ACTIONS_FILE, DISPLAY_FILE)
    paths = tuple(str(registry.overlay_path(FAMILY, f) or "") for f in files)
    return _adapted_lexicon(paths)


@functools.lru_cache(maxsize=4)
def _adapted_lexicon(_paths: tuple[str, ...]) -> Lexicon:
    roles, _a = registry.load_resource(FAMILY, ROLES_FILE, ROLES_KEYS, registered=LEXICON)
    acts, _b = registry.load_resource(FAMILY, ACTIONS_FILE, ACTIONS_KEYS, registered=ACTIONS)
    disp, _c = registry.load_resource(FAMILY, DISPLAY_FILE, DISPLAY_KEYS)
    return Lexicon(
        str(roles["version"]),
        roles["roles"],
        roles.get("block", {}),
        actions=_actions_of(acts),
        display={str(k): [str(t) for t in v] for k, v in disp["roles"].items()},
    )


def _actions_of(d: Mapping[str, Any]) -> Actions:
    return Actions(
        str(d["version"]),
        {k: tuple(v) for k, v in d["actions"].items()},
        {k: tuple(v) for k, v in d.get("needs_object", {}).items()},
        {k: tuple(v) for k, v in d.get("object_preps", {}).items()},
        frozenset(d.get("passive", ())),
        {k: tuple(v) for k, v in d.get("dative", {}).items()},
        {
            k: tuple((f.split("|", 1)[0], f.split("|", 1)[1]) for f in v)
            for k, v in d.get("split_object", {}).items()
        },
    )


def adapted_pair(it: Mapping[str, Any]) -> bool:
    """Under ``WSB_BANK_ROOT``, the item's ``pair_id`` is not a registered pair."""
    return registry.bank_root() is not None and str(
        it.get("pair_id", "")
    ) not in registry.registered_values(FAMILY, "pair_id")


def lexicon_for(it: Mapping[str, Any], lex: Lexicon) -> Lexicon:
    """The lexicon ``it`` is judged with: ``lex`` (the registered one) for every registered pair
    and for the registered bank; the merged per-set lexicon (:func:`adapted_lexicon`) for an
    adapted-only pair, whose two roles and gold action must then be lexiconed (a missing entry
    is an error, never the silent literal-only match)."""
    if not adapted_pair(it):
        return lex
    merged = adapted_lexicon()
    assert merged is not None and merged.actions is not None
    miss = [r for r in (it.get("role_a"), it.get("role_b")) if r and not merged.has(str(r))]
    if it.get("action") and str(it["action"]) not in merged.actions.forms:
        miss.append(f"action {it['action']!r}")
    if miss:
        raise SystemExit(
            f"{FAMILY}/{it.get('id')}: adapted-only pair {it.get('pair_id')!r} has no lexicon "
            f"entry for {miss} ({registry.BANK_ROOT_ENV}/{FAMILY}/{ROLES_FILE} / {ACTIONS_FILE})"
        )
    return merged
