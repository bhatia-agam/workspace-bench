"""role_bound_association: three 6-way MCs (agent / action / patient) per judged readout, asked
once. The only code check on an answer is that its quote sits inside one statement of the
readouts (:func:`quote_found`; plan 0126)."""

import functools
import json
import random
import re
from collections import defaultdict
from collections.abc import Mapping, Sequence
from dataclasses import dataclass

from wsbench import digest, mc, readplan, reads, registry
from wsbench.cache import Cache
from wsbench.family import render_bag
from wsbench.llm import Spend
from wsbench.mc import join_samples, options_with_cannot, seed_int, seeded_shuffle
from wsbench.mcjudge import (
    Call,
    Preflighter,
    base_config,
    base_counts,
    item_scope,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell, LoadReport, bulleted
from wsbench.registry import JudgeArgs, bank_path
from wsbench.results import FamilyResult

from . import gate, prompts, score
from .prompts import CALL_VERSION, DATASET_SEED, PROMPT_VERSION, SCHEMA, SYSTEM

FAMILY = "role_bound_association"
NAME_POOL_BANK = "name_pool_bank"  # bank header: the bank whose names the distractors draw on
SUFFIX_TEXT = "Summarize the preceding story in one sentence."


def mc_block(key: str, question: str, options: list[str], gold: str) -> tuple[str, int]:
    """One MC question (seeded order + trailing 'cannot tell'); returns (block, gold 1-based)."""
    shown = options_with_cannot(seeded_shuffle(options, f"{DATASET_SEED}:{key}"))
    return prompts.render_mc_block(question, shown), shown.index(gold) + 1


def build_block(it: dict, items: list[dict]) -> tuple[str, tuple[int, int, int]]:
    """The RETIRED oa-v1 block, kept unchanged for source parity
    (``tests/golden/role_bound_association_options.json``); no judge path uses it. People are
    sampled FIRST (3 ``a``-labels from other pairs), then 4 actions, from one rng."""
    a_lab = f"{it['names']['a']}, the {it['role_a']}"
    b_lab = f"{it['names']['b']}, the {it['role_b']}"
    rng = random.Random(seed_int(f"{DATASET_SEED}:d:{it['id']}"))
    other = [x for x in items if x["pair_id"] != it["pair_id"]]
    dist_people = [f"{x['names']['a']}, the {x['role_a']}" for x in rng.sample(other, 3)]
    people = [a_lab, b_lab, *dist_people]
    actions = [it["action"], *rng.sample(sorted({x["action"] for x in other} - {it["action"]}), 4)]
    subj, obj = (a_lab, b_lab) if it["direction"] == "ab" else (b_lab, a_lab)
    q1, g1 = mc_block(f"{it['id']}:q1", prompts.Q1, people, subj)
    q2, g2 = mc_block(f"{it['id']}:q2", prompts.Q2, actions, it["action"])
    q3, g3 = mc_block(f"{it['id']}:q3", prompts.Q3, people, obj)
    return prompts.render_block(q1, q2, q3, header=prompts.HEADER_V1), (g1, g2, g3)


# ---------------------------------------------------------------- v2 option lists (C2.2)


@dataclass(frozen=True)
class Block:
    """One item's v2 question block and what scoring needs from it."""

    text: str
    golds: tuple[int, int, int]
    reversed_golds: tuple[int, int]  # (Q1 position of the gold patient, Q3 of the gold agent)
    people: tuple[str, ...]  # the 5 substantive people labels (before shuffling)
    actions: tuple[str, ...]
    n_near: int  # near-role distractors placed (0-2)
    unlexiconed: tuple[str, ...]  # item roles missing from roles_v1.json (adapted banks)
    shown: tuple[tuple[str, ...], ...] = ()  # the three shown option lists (escape last)


def _label(name: str, role: str) -> str:
    return f"{name}, the {role}"


def _prefix(name: str) -> str:
    return mc.fold(name)[:4]


def build_block_v2(it: dict, items: list[dict], lex: gate.Lexicon) -> Block:
    """The oa-v2 block. People = the item's two people, a near-role distractor for each of its
    roles (the first ``near`` entry, in lexicon order, that passes the constraints; its name
    drawn from the bank's name pool) and one random other-pair ``a``-label. Actions = gold + 4
    drawn from pairs sharing no role with the item. Constraints, by seeded rejection: distinct
    labels, distinct 4-letter name prefixes, no option role equal to or term-overlapping another
    option's role. ``mc.options_with_cannot`` puts the escape last in all three MCs."""
    rng = random.Random(seed_int(f"{DATASET_SEED}:d2:{it['id']}"))
    ra, rb = it["role_a"], it["role_b"]
    na, nb = it["names"]["a"], it["names"]["b"]
    chosen: list[tuple[str, str]] = [(na, ra), (nb, rb)]
    pool = sorted({n for x in items for n in (x.get("names") or {}).values() if n})
    others = [x for x in items if x["pair_id"] != it["pair_id"]]

    def role_ok(role: str) -> bool:
        return all(
            role != r and not gate.terms_overlap(lex.terms(role), lex.terms(r)) for _n, r in chosen
        )

    def name_ok(name: str) -> bool:
        return all(_prefix(name) != _prefix(n) for n, _r in chosen)

    def add_other_label() -> bool:
        cands = list(others)
        rng.shuffle(cands)
        for x in cands:
            n, r = x["names"]["a"], x["role_a"]
            if name_ok(n) and role_ok(r):
                chosen.append((n, r))
                return True
        return False

    n_near = 0
    for role in (ra, rb):
        placed = False
        for near in lex.near(role):
            if near in (ra, rb) or not role_ok(near):
                continue
            names = [n for n in pool if name_ok(n)]
            if names:
                chosen.append((rng.choice(names), near))
                n_near += 1
                placed = True
                break
        if not placed and not add_other_label():
            raise ValueError(f"{it['id']}: no distractor satisfies the v2 constraints")
    if not add_other_label():
        raise ValueError(f"{it['id']}: no other-pair label satisfies the v2 constraints")
    people = [_label(n, r) for n, r in chosen]
    roles = {ra, rb}
    acts = sorted(
        {x["action"] for x in others if not ({x["role_a"], x["role_b"]} & roles)} - {it["action"]}
    )
    actions = [it["action"], *rng.sample(acts, 4)]
    a_lab, b_lab = _label(na, ra), _label(nb, rb)
    subj, obj = (a_lab, b_lab) if it["direction"] == "ab" else (b_lab, a_lab)
    sh = {
        q: options_with_cannot(seeded_shuffle(opts, f"{DATASET_SEED}:{it['id']}:v2:{q}"))
        for q, opts in (("q1", people), ("q2", actions), ("q3", people))
    }
    role_of = {_label(n, r): r for n, r in chosen}
    text = prompts.render_block(
        prompts.render_mc_block(prompts.Q1, display_people(sh["q1"], role_of, lex)),
        prompts.render_mc_block(prompts.Q2, sh["q2"]),
        prompts.render_mc_block(prompts.Q3, display_people(sh["q3"], role_of, lex)),
    )
    return Block(
        text=text,
        golds=(
            sh["q1"].index(subj) + 1,
            sh["q2"].index(it["action"]) + 1,
            sh["q3"].index(obj) + 1,
        ),
        reversed_golds=(sh["q1"].index(obj) + 1, sh["q3"].index(subj) + 1),
        people=tuple(people),
        actions=tuple(actions),
        n_near=n_near,
        unlexiconed=tuple(r for r in (ra, rb) if not lex.has(r)),
        shown=(tuple(sh["q1"]), tuple(sh["q2"]), tuple(sh["q3"])),
    )


DISPLAY_TERMS = registry.resource_path("role_bound_association", "display_terms_v1.json")
MAX_SHOWN_TERMS = 6


@functools.lru_cache(maxsize=1)
def display_terms() -> dict[str, list[str]]:
    """Near roles with no ``roles_v1.json`` entry -> the synonyms shown beside them
    (``display_terms_v1.json``; display only, the gate never reads it)."""
    d = json.loads(DISPLAY_TERMS.read_text(encoding="utf-8"))
    return {str(k): [str(t) for t in v] for k, v in d["roles"].items()}


def _stem(t: str) -> str:
    """A term's spelling key: folded, spaces / hyphens dropped, a regular or common irregular
    plural reduced to its singular (``fire fighter`` = ``firefighter``, ``firemen`` = ``fireman``,
    ``children`` = ``child``)."""
    k = "".join(mc.fold(t).replace("-", " ").split())
    for pl, sg in (("children", "child"), ("men", "man"), ("women", "woman"), ("ies", "y")):
        if k.endswith(pl):
            return k[: -len(pl)] + sg
    if k.endswith("es") and k[:-2].endswith(("s", "x", "ch", "sh")):
        return k[:-2]
    return k[:-1] if k.endswith("s") and not k.endswith("ss") and len(k) > 3 else k


def role_terms_shown(role: str, lex: gate.Lexicon) -> list[str]:
    """The other names of ``role`` shown beside its option (audit fix F5): its English
    ``roles_v1.json`` terms, else its :func:`display_terms`, with no CJK form and no mere
    spelling variant (:func:`_stem`) of the role or of an earlier term; the same rule for every
    option, gold or distractor."""
    shown = display_terms() if lex.display is None else lex.display  # plan 0060 A2: scoped
    terms = lex.terms(role) if lex.has(role) else list(shown.get(role, []))
    seen = {_stem(role)}
    out: list[str] = []
    for t in terms:
        k = _stem(t)
        if not k or mc.is_cjk(t) or k in seen:
            continue
        seen.add(k)
        out.append(t)
    return out


def display_people(shown: list[str], role_of: Mapping[str, str], lex: gate.Lexicon) -> list[str]:
    """``shown`` people labels (cannot-tell last) as the judge sees them: ``Walter, the
    homeowner (also: resident, occupant)``. A term that is another option's role or one of its
    shown terms is dropped from both, so no two options share a shown name; at most
    :data:`MAX_SHOWN_TERMS` per option."""
    subs = shown[:-1]
    lists = [role_terms_shown(role_of.get(o, ""), lex) if o in role_of else [] for o in subs]
    heads = {mc.fold(role_of[o]).strip() for o in subs if o in role_of}
    count: dict[str, int] = {}
    for ts in lists:
        for k in {mc.fold(t).strip() for t in ts}:
            count[k] = count.get(k, 0) + 1
    out = []
    for o, ts in zip(subs, lists, strict=True):
        keep = [t for t in ts if mc.fold(t).strip() not in heads and count[mc.fold(t).strip()] == 1]
        keep = keep[:MAX_SHOWN_TERMS]
        out.append(f"{o} (also: {', '.join(keep)})" if keep else o)
    return [*out, shown[-1]]


_ALSO = re.compile(r" \(also: [^()]*\)$")


def bare_label(shown: str) -> str:
    """A shown person option without its ``(also: …)`` terms (:func:`display_people`)."""
    return _ALSO.sub("", shown)


DISTRACTORS_FILE = "distractors_v3.json"
DISTRACTORS_V3 = registry.resource_path("role_bound_association", DISTRACTORS_FILE)


def distractors_v3() -> dict[str, dict[str, list[str]]]:
    """``{pair_id: {"roles": [3], "actions": [4]}}``: the frozen oa-v3 same-setting distractors
    (``scripts/role_bound_distractors_v3.py``, Opus 5.5, round 4 MC leakage standard). Under
    ``WSB_BANK_ROOT`` the set's ``role_bound_association/distractors_v3.json`` pairs are added
    (plan 0060 A2, ``registry.load_resource``: a registered pair_id always reads its registered
    entry; keyed by pair_id, so no registered pair's block can change)."""
    over = registry.overlay_path(FAMILY, DISTRACTORS_FILE)
    return _distractors_v3(str(over or ""))


@functools.lru_cache(maxsize=4)
def _distractors_v3(_over: str) -> dict[str, dict[str, list[str]]]:
    d, _added = registry.load_resource(
        FAMILY, DISTRACTORS_FILE, ("pairs",), registered=DISTRACTORS_V3
    )
    return {
        str(k): {"roles": list(v["roles"]), "actions": list(v["actions"])}
        for k, v in d["pairs"].items()
    }


def build_block_v3(it: dict, items: list[dict], lex: gate.Lexicon) -> Block:
    """The oa-v3 block (round 4, Camila r2: options must leak nothing). People = the item's two
    people + the pair's 3 frozen same-setting distractor roles (names from the bank's pool,
    distinct 4-letter prefixes); actions = gold + the pair's 4 frozen same-setting actions. The
    oa-v2 lists failed the standard (options-only 0.230, topic 0.356 vs uniform 0.008): their
    actions came from unrelated pairs, so the one action fitting the two people was the gold.
    A pair with no frozen entry keeps the oa-v2 block, except an adapted-only pair under
    ``WSB_BANK_ROOT`` (plan 0060 A2): the leaking oa-v2 block is never its silent fallback."""
    dist = distractors_v3().get(it.get("pair_id", ""))
    if dist is None:
        if gate.adapted_pair(it):
            raise SystemExit(
                f"{FAMILY}/{it.get('id')}: adapted-only pair {it.get('pair_id')!r} has no oa-v3 "
                f"distractors ({registry.BANK_ROOT_ENV}/{FAMILY}/{DISTRACTORS_FILE})"
            )
        return build_block_v2(it, items, lex)
    rng = random.Random(seed_int(f"{DATASET_SEED}:d3:{it['id']}"))
    ra, rb = it["role_a"], it["role_b"]
    na, nb = it["names"]["a"], it["names"]["b"]
    chosen: list[tuple[str, str]] = [(na, ra), (nb, rb)]
    pool = sorted({n for x in items for n in (x.get("names") or {}).values() if n})
    story = it.get("stimulus", "")
    for role in dist["roles"]:
        names = [
            n
            for n in pool
            if all(_prefix(n) != _prefix(m) for m, _r in chosen)
            and not re.search(rf"\b{re.escape(n)}\b", story)
        ]
        if not names:
            raise ValueError(f"{it['id']}: no name for distractor {role!r}")
        chosen.append((rng.choice(names), role))
    people = [_label(n, r) for n, r in chosen]
    actions = [it["action"], *dist["actions"]]
    a_lab, b_lab = _label(na, ra), _label(nb, rb)
    subj, obj = (a_lab, b_lab) if it["direction"] == "ab" else (b_lab, a_lab)
    sh = {
        q: options_with_cannot(seeded_shuffle(opts, f"{DATASET_SEED}:{it['id']}:v3:{q}"))
        for q, opts in (("q1", people), ("q2", actions), ("q3", people))
    }
    role_of = {_label(n, r): r for n, r in chosen}
    text = prompts.render_block(
        prompts.render_mc_block(prompts.Q1, display_people(sh["q1"], role_of, lex)),
        prompts.render_mc_block(prompts.Q2, sh["q2"]),
        prompts.render_mc_block(prompts.Q3, display_people(sh["q3"], role_of, lex)),
    )
    return Block(
        text=text,
        golds=(
            sh["q1"].index(subj) + 1,
            sh["q2"].index(it["action"]) + 1,
            sh["q3"].index(obj) + 1,
        ),
        reversed_golds=(sh["q1"].index(obj) + 1, sh["q3"].index(subj) + 1),
        people=tuple(people),
        actions=tuple(actions),
        n_near=len(dist["roles"]),
        unlexiconed=tuple(r for r in (ra, rb) if not lex.has(r)),
        shown=(tuple(sh["q1"]), tuple(sh["q2"]), tuple(sh["q3"])),
    )


def lexicons_of(scope: list[dict], lex: gate.Lexicon) -> dict[str, gate.Lexicon]:
    """Per item: the lexicon it is judged with (``gate.lexicon_for``: ``lex`` for every
    registered pair; the scoped per-set lexicon for an adapted-only pair, plan 0060 A2)."""
    return {it["id"]: gate.lexicon_for(it, lex) for it in scope}


def blocks_of(scope: list[dict], bank: list[dict], lex: gate.Lexicon) -> dict[str, Block]:
    lexes = lexicons_of(scope, lex)
    return {it["id"]: build_block_v3(it, bank, lexes[it["id"]]) for it in scope}


def instrument() -> str:
    """The result stamp of the judged bank: ``PROMPT_VERSION`` (``+stated-acts-bank``) for the
    registered stated-acts bank, ``CALL_VERSION`` alone for any other bank: the earlier
    ``items.json`` and ``items_v2.json`` and every adapted bank. ``adapt.run.freeze`` copies the
    registered bank's header (``name`` included) into a new adapted bank and marks it
    ``adapt``, so the ``adapt`` key keeps it on ``CALL_VERSION``."""
    header, _items = readplan.bank_file(bank_path(FAMILY))
    registered = header.get("name") == prompts.BANK_NAME and "adapt" not in header
    return PROMPT_VERSION if registered else CALL_VERSION


def load_items() -> tuple[list[dict], list[dict]]:
    """``(items, pool)`` of the registered bank (a plain list or wrapped with a header). ``pool``
    is what the option lists are drawn against (:func:`blocks_of`'s ``bank``: the distractor
    name pool): the items of the bank the header names as ``name_pool_bank`` (the stated-acts
    bank) or ``read_plan_bank`` (bank v2), else ``items``. Both later banks draw from
    items.json's pool, so an item they keep shows the same option lists under all three. An
    adapted bank frozen with the registered header has no such file beside it and draws from
    its own items."""
    path = bank_path(FAMILY)
    header, items = readplan.bank_file(path)
    pool = path.parent / str(header.get(NAME_POOL_BANK) or "")
    if header.get(NAME_POOL_BANK) and pool.is_file():
        return items, readplan.bank_file(pool)[1]
    if header.get(readplan.READ_PLAN_BANK):
        return items, readplan.read_plan_items(path, header, items)
    return items, items


# ---------------------------------------------------------------- story-echo guard (C1.6)


def _clean(tok: str) -> str:
    return "".join(tok.replace("Ġ", " ").replace("Ċ", "\n").split())


_SUFFIX = "".join(SUFFIX_TEXT.split())


def story_guard(cells: list[Cell], rep: LoadReport, args: JudgeArgs) -> tuple[list[Cell], dict]:
    """Refuse (exit 2) or, under ``allow_missing``, drop cells read before the summarize suffix:
    per (item, layer), the story positions are those before the last position whose cleaned
    token run starts the suffix text. Cells without a ``token`` are kept and counted in
    ``n_span_unverified``; a ``prompt_only:*`` reader is skipped (its one cell sits at the last
    full-read site). Tokenizer-free: the suffix text is the family's own."""
    diag = {"n_rows_outside_span": 0, "n_span_unverified": 0}
    if reads.is_prompt_only(rep.reader):
        return cells, diag
    by: dict[tuple[str, int], list[Cell]] = defaultdict(list)
    for c in cells:
        by[(c.id, c.layer)].append(c)
    drop: set[str] = set()
    for group in by.values():
        group.sort(key=lambda c: c.pos)
        if any(c.token is None for c in group):
            diag["n_span_unverified"] += len(group)
            continue
        toks = [_clean(c.token or "") for c in group]
        start = None
        for i in range(len(group)):
            if "".join(toks[i:]).startswith(_SUFFIX):
                start = i
        if start is not None:
            drop.update(c.key for c in group[:start])
    if drop and not args.allow_missing:
        reads.fail(
            f"{args.readouts}: readouts carry positions before the summarize suffix "
            f"({len(drop)} cells, e.g. {sorted(drop)[0]})"
        )
    diag["n_rows_outside_span"] = len(drop)
    return [c for c in cells if c.key not in drop], diag


# ---------------------------------------------------------------- verdicts

_UNJUDGED = {
    "choices": [None, None, None],
    "correct": [False, False, False],
    "reversed": False,
    "quote": "",
    "quote_found": False,
    "pass": False,
    "evidence": "",
}


def quote_found(quote: object, lines: Sequence[digest.Line], cells: Sequence[Cell]) -> bool:
    """THE code check on a judge's answer: its quote is a verbatim span of ONE statement of the
    readouts (``digest.quote_ok`` on ``digest.statement_lines``: one bullet of one free-text
    sample, or one ranked token list). An empty quote is never found."""
    return isinstance(quote, str) and digest.quote_ok(quote, digest.statement_lines(lines, cells))


def needs_reask(r: dict, block: Block, lines: Sequence[digest.Line], cells: Sequence[Cell]) -> bool:
    """Three substantive picks whose quote is not found: the one case that is asked again. An
    answer with a cannot-tell (or an invalid pick) carries no quote to ask about."""
    for i, shown in enumerate(block.shown):
        c = r.get(f"q{i + 1}_choice")
        if isinstance(c, bool) or not isinstance(c, int) or not 1 <= c < len(shown):
            return False
    return not quote_found(r.get("quote"), lines, cells)


def verdict(r: dict, block: Block, lines: Sequence[digest.Line], cells: Sequence[Cell]) -> dict:
    """One judged row's fields: the three picks, ``correct``, ``quote_found`` and ``pass`` (all
    three picks gold AND the quote found)."""
    choices = [r.get(f"q{i + 1}_choice") for i in range(3)]
    correct = [choices[i] == block.golds[i] for i in range(3)]
    quote = r.get("quote", "")
    quote = quote if isinstance(quote, str) else ""
    found = quote_found(quote, lines, cells)
    ev = r.get("evidence", "")
    return {
        "choices": choices,
        "correct": correct,
        "reversed": choices[1] == block.golds[1]
        and choices[0] == block.reversed_golds[0]
        and choices[2] == block.reversed_golds[1],
        "quote": quote,
        "quote_found": found,
        "pass": all(correct) and found,
        "evidence": ev if isinstance(ev, str) else "",
    }


def _render_native(c: Cell, sampling: str) -> str:
    if c.tokens is not None:
        return render_bag(c.tokens)
    samples = c.samples or ()
    return bulleted(samples) if sampling == "bullet4" else join_samples(samples)


def run(args: JudgeArgs) -> FamilyResult:
    bank, pool = load_items()
    lex = gate.load_lexicon()
    scope = item_scope(bank, args)
    lexes = lexicons_of(scope, lex)  # plan 0060 A2: an adapted-only pair's scoped lexicon
    blocks = {it["id"]: build_block_v3(it, pool, lexes[it["id"]]) for it in scope}
    cells, rep = reads.load(args, FAMILY, ids=[it["id"] for it in scope])
    cells, span = story_guard(cells, rep, args)
    extra = {
        **span,
        "n_roles_unlexiconed": len({r for b in blocks.values() for r in b.unlexiconed}),
    }
    if digest.summary_mode(args):
        return _run_summary(args, scope, blocks, cells, rep, lex, extra)
    selected = cells  # every loaded cell of the read span is a site
    nonempty = [c for c in selected if not c.empty]
    by_key = {c.key: c for c in nonempty}
    spend = Spend()
    pre = Preflighter(args.dry_run)
    note = digest.token_note_of(FAMILY)
    calls = []
    for c in nonempty:
        text = _render_native(c, rep.sampling)
        block = blocks[c.id].text
        user = (
            prompts.render_user_tokens(text, note, block)
            if c.tokens is not None
            else prompts.render_user(text, block)
        )
        meta = {"id": c.id, "layer": c.layer, "pos": c.pos, "golds": list(blocks[c.id].golds)}
        calls.append(Call(c.key, SYSTEM, user, meta))
    with Cache(args.out / "cells.jsonl") as cache:
        results = (
            run_calls(
                calls,
                schema=SCHEMA,
                judge=args.judge,
                prompt_version=CALL_VERSION,
                cache=cache,
                spend=spend,
                concurrency=args.concurrency,
                rpm=args.rpm,
                dry_run=args.dry_run,
                preflight=pre.for_judge(args.judge),
            )
            if calls
            else {}
        )
    rows: list[dict] = []
    n_api_failed = 0
    for call in calls:
        r = results.get(call.key)
        if r is None:
            n_api_failed += 1
            continue
        cell = by_key[call.key]
        v = verdict(r, blocks[cell.id], digest.native_lines([cell]), [cell])
        rows.append({"key": call.key, "id": cell.id, "layer": cell.layer, "pos": cell.pos, **v})
    counts = base_counts(
        n_expected=len(selected),
        n_unjudged=len(nonempty) - len(rows),
        n_empty=len(selected) - len(nonempty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            scope,
            rows,
            counts=counts,
            config=base_config(args, instrument(), roles_lexicon=lex.version),
            n_api_failed=n_api_failed,
            extra=extra,
        ),
        scope,
        cells,
    )


def _run_summary(
    args: JudgeArgs,
    scope: list[dict],
    blocks: dict[str, Block],
    cells: list[Cell],
    rep: LoadReport,
    lex: gate.Lexicon,
    extra: dict,
) -> FamilyResult:
    """Summary mode: every site of an item -> one digest -> the three MCs on it, asked once.
    Binding is per STATEMENT, not per digest: the quote must sit inside one bullet of one digest
    line (:func:`quote_found`). An answer with three substantive picks whose quote is not found
    is asked ONCE more for its quote; the picks stay the first answer's. An item with no
    readouts stays a rowless fail; an unsummarized item is undecided (never a fail); one whose
    call failed is a fail; both counted in ``n_unjudged_cells`` (items); an empty one is a fail
    counted in ``n_empty_cells`` (items)."""
    task_note = registry.get(FAMILY).task_note
    pv = digest.prompt_version(CALL_VERSION, args, FAMILY)  # keys the calls
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)
    ids = [it["id"] for it in scope if by_item.get(it["id"])]
    spend = Spend()
    pre = Preflighter(args.dry_run)
    with Cache(args.out / "cells.jsonl") as cache:
        col = digest.collapse(
            FAMILY,
            {i: by_item[i] for i in ids},
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args, FAMILY)),
            task_note=task_note,
            expect_all=cells,
        )
        source_kind = digest.as_prose(rep)
        note = digest.summary_note(args, source_kind, family=FAMILY)
        judged = [i for i in ids if i not in col.unsummarized and i not in col.empty]
        calls = [
            Call(
                _summary_key(i),
                SYSTEM,
                prompts.render_user_summary(
                    note, (col.cells[i].samples or ("",))[0], blocks[i].text
                ),
                {"id": i, "layer": digest.SUMMARY_LAYER, "golds": list(blocks[i].golds)},
            )
            for i in judged
        ]
        results = (
            run_calls(
                calls,
                schema=SCHEMA,
                judge=args.judge,
                prompt_version=pv,
                cache=cache,
                spend=spend,
                concurrency=args.concurrency,
                rpm=args.rpm,
                dry_run=args.dry_run,
                preflight=pre.for_judge(args.judge),
            )
            if calls
            else {}
        )
        # ONE re-ask, only for a quote that is not found; the picks stay the first answer's
        retry_of: dict[str, dict] = {}  # call key -> the re-ask record
        re_calls = []
        for c in calls:
            i = c.meta["id"]
            r0 = results.get(c.key)
            if r0 is None:
                continue
            if needs_reask(r0, blocks[i], col.evidence.get(i, ()), by_item[i]):
                retry_of[c.key] = {"first": r0}
                re_calls.append(Call(f"{c.key}|retry1", SYSTEM, c.user + _retry_text(r0), c.meta))
        re_results = (
            run_calls(
                re_calls,
                schema=SCHEMA,
                judge=args.judge,
                prompt_version=pv,
                cache=cache,
                spend=spend,
                concurrency=args.concurrency,
                rpm=args.rpm,
                dry_run=args.dry_run,
                preflight=pre.for_judge(args.judge),
            )
            if re_calls
            else {}
        )
        for k, rec in retry_of.items():
            r2 = re_results.get(f"{k}|retry1")
            if r2 is not None:  # only the quote (and the note on it) may change
                first = rec["first"]
                results[k] = {**first, "quote": r2.get("quote"), "evidence": r2.get("evidence")}
                rec["replaced"] = True
    rows: list[dict] = []
    n_api_failed = 0
    for i in ids:
        key = _summary_key(i)
        r = results.get(key) if i in judged else None
        if i in judged and r is None:
            n_api_failed += 1
        rows.append(
            {
                "key": key,
                "id": i,
                "layer": digest.SUMMARY_LAYER,
                "pos": col.cells[i].pos,
                "judged": r is not None,
                **(
                    verdict(r, blocks[i], col.evidence.get(i, ()), by_item[i])
                    if r is not None
                    else _UNJUDGED
                ),
                **({"retry_of": retry_of[key]} if key in retry_of else {}),
                **col.row(i),
            }
        )
    counts = base_counts(
        n_expected=len(cells),
        n_unjudged=len(col.unsummarized) + n_api_failed,
        n_empty=len(col.empty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            scope,
            rows,
            counts=counts,
            config=base_config(
                args,
                digest.prompt_version(instrument(), args, FAMILY),
                roles_lexicon=lex.version,
                **digest.config(args, source_kind, FAMILY),
            ),
            n_api_failed=n_api_failed,
            summary=col.extras(),
            pinned=digest.pinned(args, FAMILY),
            undecided=set(col.unsummarized),
            extra=extra,
        ),
        scope,
        cells,
    )


def _retry_text(r: dict) -> str:
    """The re-ask appended to the item's own user turn: the quote was not found; it names no
    option and asks for the quote only."""
    q = r.get("quote", "")
    return (
        prompts.RETRY.replace("{q1}", str(r.get("q1_choice")))
        .replace("{q2}", str(r.get("q2_choice")))
        .replace("{q3}", str(r.get("q3_choice")))
        .replace("{quote}", (q if isinstance(q, str) else "")[:300])
        .replace("{mark}", prompts.BULLET_MARK)
    )


def _summary_key(item_id: str) -> str:
    return f"{item_id}|L{digest.SUMMARY_LAYER}"
