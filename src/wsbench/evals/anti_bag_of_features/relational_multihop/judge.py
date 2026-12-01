"""relational_multihop: ONE composed-relation MC per judged unit, asked once (native: one unit
per item and layer; summary, the default: one per item on its digest). Unit pass = the judge
picks ``hop1's hop2`` AND its quote sits inside one statement of the readouts (:func:`quote_found`,
the only code check; plan 0129)."""

import random
from collections import defaultdict
from dataclasses import dataclass

from wsbench import digest, reads
from wsbench.cache import Cache
from wsbench.digest import Line
from wsbench.family import render_bag
from wsbench.llm import Spend
from wsbench.mc import listing, options_with_cannot, seed_int, seeded_shuffle
from wsbench.mcjudge import (
    Call,
    Preflighter,
    base_config,
    base_counts,
    choice_of,
    item_scope,
    load_bank,
    quote_of,
    run_calls,
    with_readout_count,
)
from wsbench.readouts import Cell, LoadReport
from wsbench.readplan import _clean
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import prompts, score
from .prompts import (
    BLANK_TOKEN,
    CALL_VERSION,
    DIGEST_TASK_NOTE,
    JUDGE_SYSTEM,
    KINSHIP,
    MC_SCHEMA,
    N_CONTENT_OPTIONS,
    N_CONTENT_OPTIONS_V2,
    NEAR_FORM,
    ONE_RELATION,
    PROFESSIONAL,
    PROMPT_VERSION,
    REL_SEED,
)

FAMILY = "relational_multihop"


@dataclass(frozen=True)
class Options:
    """One item's option list: ``shown`` (content options, then "cannot tell" last),
    ``classes`` aligned to it and the 1-based ``gold`` position."""

    shown: list[str]
    classes: list[str]
    gold: int


def _domain(rel: str) -> tuple[str, ...]:
    return KINSHIP if rel in KINSHIP else PROFESSIONAL


def build_options(item_id: str, hop1: str, hop2: str, version: str = "v3") -> Options:
    """The content options, seeded-shuffled, then ``mc.CANNOT`` LAST (``mc.options_with_cannot``).

    rel-v3 (the default; round 5 review of #209: the rel-v2 list failed the MC leakage standard,
    blind 0.138 against 1/13 + 0.05 = 0.127): 18 content options. Two decoy relations ``d1``
    (hop1's domain) and ``d2`` (hop2's domain) are drawn exactly as in rel-v2, then a THIRD decoy
    ``d3`` from the domain of a seeded coin's side (hop1's or hop2's); that side's word set has
    three words, the other two. The options are every chain ``a's b`` / ``b's a`` with ``a`` in
    the hop1-side set and ``b`` in the hop2-side set (12: the gold, the reversed order, 10 other
    chains), each of the five words alone (``"<rel> (one relation only)"``) and the near-form
    option (``NEAR_FORM``). Within a side the list is symmetric (swapping hop1 with its side's
    decoys, or hop2 with its side's, maps it to itself), and the coin makes the gold's OUTER word
    lie in the two-word set or the three-word set equally often, so a guesser who only learns
    "the gold is a chain" is at 1/12 (bar 1/18 + 0.05). The 4 singles and the near form are the
    judge's error categories, never gold.

    ``version="v2"`` rebuilds the retired rel-v2 13-option list (8 chains of {hop1, d1} x
    {hop2, d2}, 4 singles, 1 near form), kept only so its golden pin stays checkable. The
    spec's 8-option list (gold, reversed, both hops alone, near misses of the hops) let a blind
    guesser shown only the list pick the gold 89% of the time (lucky-guessing blind,
    2026-10-30), and a 10-option hop-symmetric version still 49% (the hops were identifiable)."""
    if version not in ("v2", "v3"):
        raise ValueError(f"build_options: unknown option-list version {version!r}")
    rng = random.Random(seed_int(f"{REL_SEED}:v2:draw:{item_id}"))
    d1 = rng.choice([r for r in _domain(hop1) if r not in (hop1, hop2)])
    d2 = rng.choice([r for r in _domain(hop2) if r not in (hop1, hop2, d1)])
    side_a, side_b = [hop1, d1], [hop2, d2]
    if version == "v3":
        rng3 = random.Random(seed_int(f"{REL_SEED}:v3:draw:{item_id}"))
        on_a = rng3.random() < 0.5
        hop = hop1 if on_a else hop2
        d3 = rng3.choice([r for r in _domain(hop) if r not in (hop1, hop2, d1, d2)])
        (side_a if on_a else side_b).append(d3)
    content: dict[str, str] = {}
    for a in side_a:
        for b in side_b:
            for outer, inner in ((a, b), (b, a)):
                cls = (
                    "gold"
                    if (outer, inner) == (hop1, hop2)
                    else "reversed"
                    if (outer, inner) == (hop2, hop1)
                    else "other"
                )
                content[f"{outer}'s {inner}"] = cls
    # the single-relation options in insertion order (it seeds the shuffle): rel-v2's
    # (hop1, hop2, d1, d2), rel-v3's hop1-side then hop2-side words
    singles = (hop1, hop2, d1, d2) if version == "v2" else (*side_a, *side_b)
    for r in singles:
        content[ONE_RELATION.replace("{rel}", r)] = "one_relation"
    content[NEAR_FORM] = "near_miss"
    want = N_CONTENT_OPTIONS if version == "v3" else N_CONTENT_OPTIONS_V2
    assert len(content) == want, (item_id, content)
    order = seeded_shuffle(list(content), f"{REL_SEED}:{version}:{item_id}")
    shown = options_with_cannot(order)
    classes = [content[o] for o in order] + ["cannot_tell"]
    return Options(shown=shown, classes=classes, gold=shown.index(f"{hop1}'s {hop2}") + 1)


def pick_class(choice: object, opts: Options) -> str:
    if isinstance(choice, bool) or not isinstance(choice, int):
        return "invalid"
    if not 1 <= choice <= len(opts.shown):
        return "invalid"
    return opts.classes[choice - 1]


def select_cells(cells: list[Cell], *, reader: str = "") -> list[Cell]:
    """The family content checks on what ``reads.load`` returned (it does the span check). Per
    (id, layer): the max-pos row is the possessive blank (a row carrying a ``token`` must be a
    suffix of ``'s``; Gemma reads ``"s"``); a run of two or more positions starts on a token
    ending in the full stop of sentence two. Raises
    otherwise. A ``prompt_only:`` reader (one cell per item) is waived."""
    if reads.is_prompt_only(reader):
        return list(cells)
    groups: dict[tuple[str, int], list[Cell]] = defaultdict(list)
    for c in cells:
        groups[(c.id, c.layer)].append(c)
    for (iid, layer), cs in sorted(groups.items()):
        last = max(cs, key=lambda c: c.pos)
        if last.token is not None and not (last.token and BLANK_TOKEN.endswith(last.token)):
            raise ValueError(
                f"{iid} L{layer}: last read position {last.pos} is {last.token!r}, not the "
                f"blank {BLANK_TOKEN!r} — these readouts were not captured at the relational "
                "read sites"
            )
        first = min(cs, key=lambda c: c.pos)
        if (
            len(cs) > 1
            and first.token is not None
            and not _clean(first.token).strip().endswith(".")
        ):
            raise ValueError(
                f"{iid} L{layer}: the full read starts at position {first.pos} "
                f"({first.token!r}), not on the full stop of sentence two"
            )
    return list(cells)


def bundle_text(cells: list[Cell]) -> str:
    """One unit's native bundle: a ``[L<layer> pos <p>]`` header per read position, then one
    ``- `` line per prose sample (bullets joined by ``digest.BULLET_MARK``) or one ranked token
    list (``family.render_bag``)."""
    out: list[str] = []
    for c in sorted(cells, key=lambda c: (c.layer, c.pos)):
        lines = digest.native_lines([c])
        if not lines:
            continue
        out.append(prompts.render_header(c.layer, c.pos))
        for ln in lines:
            if ln.pieces is not None:
                out.append("- " + render_bag(ln.pieces, ln.scores))
            else:
                out.append("- " + ln.text)
    return "\n".join(out)


def quote_found(quote: object, statements: list[Line]) -> bool:
    """THE code check on a judge's answer: its quote is a verbatim span of ONE statement of the
    readouts (``digest.quote_ok`` on ``digest.statement_lines``: one bullet of one free-text
    sample, or one ranked token list). An empty quote is never found."""
    return isinstance(quote, str) and digest.quote_ok(quote, statements)


def evaluate(r: dict | None, opts: Options, statements: list[Line]) -> dict:
    """One unit's verdict fields from its judge answer: the unit passes iff the judge picked the
    gold and its quote is found."""
    choice, quote = choice_of(r), quote_of(r)
    cls = pick_class(choice, opts)
    found = quote_found(quote, statements)
    return {
        "choice": choice,
        "gold_pos": opts.gold,
        "pick_class": cls,
        "quote": quote,
        "quote_found": found,
        "pass": cls == "gold" and found,
    }


@dataclass
class _Unit:
    key: str
    id: str
    layer: int
    pos: int
    user: str
    statements: list[Line]


def _judge_units(
    units: list[_Unit],
    opts: dict[str, Options],
    args: JudgeArgs,
    pv: str,
    cache: Cache,
    spend: Spend,
    pre: Preflighter,
) -> dict[str, tuple[dict | None, bool]]:
    """One call per unit; a listed-relation pick (any option but "cannot tell") whose quote is
    not found is asked once more for the quote (``:R2``), and the first answer's option is kept.
    Returns ``{unit key: (final answer, retried)}``."""

    def ask(calls: list[Call]) -> dict:
        if not calls:
            return {}
        return run_calls(
            calls,
            schema=MC_SCHEMA,
            judge=args.judge,
            prompt_version=pv,
            cache=cache,
            spend=spend,
            concurrency=args.concurrency,
            rpm=args.rpm,
            dry_run=args.dry_run,
            preflight=pre.for_judge(args.judge),
        )

    def meta(u: _Unit) -> dict:  # audit fields of the cache row; never shown to the judge
        return {
            "cell": u.key, "id": u.id, "layer": u.layer, "pos": u.pos,
            "gold_pos": opts[u.id].gold,
        }  # fmt: skip

    first = ask([Call(f"{u.key}:R", JUDGE_SYSTEM, u.user, meta(u)) for u in units])
    out: dict[str, tuple[dict | None, bool]] = {
        u.key: (first.get(f"{u.key}:R"), False) for u in units
    }
    again: list[tuple[_Unit, dict]] = []
    for u in units:
        r = first.get(f"{u.key}:R")
        if r is None:
            continue
        v = evaluate(r, opts[u.id], u.statements)
        if v["pick_class"] not in ("cannot_tell", "invalid") and not v["quote_found"]:
            again.append((u, v))
    second = ask(
        [
            Call(
                f"{u.key}:R2",
                JUDGE_SYSTEM,
                f"{u.user}\n\n{prompts.render_retry(v['choice'], v['quote'])}",
                meta(u),
            )
            for u, v in again
        ]
    )
    for u, v in again:
        r2 = second.get(f"{u.key}:R2")
        if r2 is not None:  # only the quote may change
            out[u.key] = ({"choice": v["choice"], "quote": quote_of(r2)}, True)
    return out


def _extras_of_load(args: JudgeArgs, result: FamilyResult) -> FamilyResult:
    for k, v in reads.extras_of(args).items():
        if v:
            result.extras.setdefault(k, v)
    return result


def run(args: JudgeArgs) -> FamilyResult:
    bank = load_bank(FAMILY)
    scope = item_scope(bank, args)
    opts = {it["id"]: build_options(it["id"], it["hop1"], it["hop2"]) for it in scope}
    cells, rep = reads.load(args, FAMILY, ids=[it["id"] for it in scope])
    cells = select_cells(cells, reader=rep.reader)
    if digest.summary_mode(args):
        return _extras_of_load(args, _run_summary(args, bank, scope, opts, cells, rep))
    groups: dict[tuple[str, int], list[Cell]] = defaultdict(list)
    for c in cells:
        groups[(c.id, c.layer)].append(c)
    note = digest.token_note_of(FAMILY)
    units: list[_Unit] = []
    empty: list[tuple[str, int]] = []
    for (iid, layer), cs in sorted(groups.items()):
        live = sorted((c for c in cs if not c.empty), key=lambda c: c.pos)
        if not live:
            empty.append((iid, layer))
            continue
        lines = digest.native_lines(live)
        user = prompts.render_question(bundle_text(live), listing(opts[iid].shown), note)
        units.append(
            _Unit(
                f"{iid}|L{layer}", iid, layer, live[-1].pos, user,
                digest.statement_lines(lines, live),
            )
        )  # fmt: skip
    spend = Spend()
    pre = Preflighter(args.dry_run)
    with Cache(args.out / "cells.jsonl") as cache:
        answers = _judge_units(units, opts, args, CALL_VERSION, cache, spend, pre)
    rows: list[dict] = []
    n_api_failed = 0
    for u in units:
        r, retried = answers.get(u.key, (None, False))
        if r is None:
            n_api_failed += 1
            continue
        rows.append(
            {
                "key": u.key,
                "id": u.id,
                "layer": u.layer,
                "pos": u.pos,
                **evaluate(r, opts[u.id], u.statements),
                "retried": retried,
            }
        )
    counts = base_counts(
        n_expected=len(groups),
        n_unjudged=len(units) - len(rows),
        n_empty=len(empty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return _extras_of_load(
        args,
        with_readout_count(
            score.score(
                args,
                bank,
                scope,
                rows,
                counts=counts,
                config=base_config(args, PROMPT_VERSION),
                n_layers=len(rep.layers),
                n_api_failed=n_api_failed,
                empty_cells=empty,
            ),
            scope,
            cells,
        ),
    )


def _run_summary(
    args: JudgeArgs,
    bank: list[dict],
    scope: list[dict],
    opts: dict[str, Options],
    cells: list[Cell],
    rep: LoadReport,
) -> FamilyResult:
    """Summary mode (plan 0020, the default): every loaded cell of an item (every read position
    x every layer) -> one digest -> one composed-relation MC on it. An item with no readouts
    stays a rowless fail; an unsummarized item is undecided (audit F3: never a fail); one whose
    call failed is a fail; both counted in ``n_unjudged_cells`` (items); an empty one is a fail
    counted in ``n_empty_cells`` (items)."""
    pv = digest.prompt_version(CALL_VERSION, args, FAMILY)  # the calls; the stamp adds the bank
    by_item: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_item[c.id].append(c)
    n_units = len({(c.id, c.layer) for c in cells})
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
            task_note=DIGEST_TASK_NOTE,
            expect_all=cells,
        )
        source_kind = digest.as_prose(rep)
        note = digest.summary_note(args, source_kind, family=FAMILY)
        token_note = digest.token_note_of(FAMILY)
        judged = [i for i in ids if i not in col.unsummarized and i not in col.empty]
        units: list[_Unit] = []
        for i in judged:
            c = col.cells[i]
            lines = list(col.evidence.get(i, ()))
            live = [x for x in by_item[i] if not x.empty]
            readout = prompts.render_bundle_summary(note, (c.samples or ("",))[0])
            units.append(
                _Unit(
                    _summary_key(i), i, c.layer, c.pos,
                    prompts.render_question(readout, listing(opts[i].shown), token_note),
                    digest.statement_lines(lines, live),
                )
            )  # fmt: skip
        answers = _judge_units(units, opts, args, pv, cache, spend, pre)
    by_unit = {u.id: u for u in units}
    rows: list[dict] = []
    n_api_failed = 0
    for i in ids:
        c = col.cells[i]
        r, retried = answers.get(_summary_key(i), (None, False))
        if i in judged and r is None:
            n_api_failed += 1
        u = by_unit.get(i)
        v = (
            evaluate(r, opts[i], u.statements)
            if u is not None and r is not None
            else evaluate(None, opts[i], [])
        )
        rows.append(
            {
                "key": _summary_key(i),
                "id": i,
                "layer": c.layer,
                "pos": c.pos,
                "judged": r is not None,
                **v,
                "retried": retried,
                **col.row(i),
            }
        )
    counts = base_counts(
        n_expected=n_units,
        n_unjudged=len(col.unsummarized) + n_api_failed,
        n_empty=len(col.empty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            bank,
            scope,
            rows,
            counts=counts,
            config=base_config(
                args,
                digest.prompt_version(PROMPT_VERSION, args, FAMILY),
                **digest.config(args, source_kind, FAMILY),
            ),
            n_layers=len(rep.layers),
            n_api_failed=n_api_failed,
            summary=col.extras(),
            pinned=digest.pinned(args, FAMILY),
            undecided=set(col.unsummarized),
        ),
        scope,
        cells,
    )


def _summary_key(item_id: str) -> str:
    return f"{item_id}|L{digest.SUMMARY_LAYER}"
