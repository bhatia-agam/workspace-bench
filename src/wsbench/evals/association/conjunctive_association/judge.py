"""conjunctive_association: one multiple-choice ask per item over every read cell.

Summary mode (the default) judges the note-taker's digest of every cell, whole, in one call;
native mode judges the raw (layers x positions) blob in one call. A gold pick passes when its
quote is found inside ONE readout statement (``digest.quote_ok`` on
``digest.statement_lines``: one bullet of one free-text sample, or one token list): the one
deterministic check on the judge's answer. A gold pick whose quote is not found is re-asked once
(key ``<key>|retry1``) for the quote only: the option stays the first answer's. A pick of the
gold's role-swapped twin is ``inverted``, a pick of the gold with another value of the cluster's
shared part is ``shared_axis``: fails like any other option.
"""

import re
from collections import Counter, defaultdict
from collections.abc import Sequence
from dataclasses import dataclass

from wsbench import digest, reads
from wsbench.cache import Cache
from wsbench.family import fail, render_bag
from wsbench.llm import Spend
from wsbench.mc import classify, options_with_cannot, seeded_shuffle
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
from wsbench.registry import JudgeArgs
from wsbench.results import FamilyResult

from . import prompts, score
from .prompts import (
    BANK_STAMPS,
    COMP_SEED,
    DIGEST_TASK_NOTE,
    PROMPT_VERSION,
    RULE_VERSION,
    SCHEMA,
    SYSTEM,
    SYSTEM_SUMMARY,
)

FAMILY = "conjunctive_association"
DEFAULT_CHAR_CAP = 200000  # the full-blob instrument of record (the source default 24000 is not)

# copied from the source repo's latent_eval/score_lens_readouts.py L26-32: applied to every
# sample, prose included (so AO text loses its underscores and BPE markers).
BPE_JUNK = re.compile(r"[ĠĊ▁]")  # tokens arrive decoded (no-op on them); prose keeps the rule

Opts = tuple[list[str], int, int | None]


def norm_token(t: str) -> str:
    t = BPE_JUNK.sub(" ", t)
    return t.replace("_", " ").strip()


def build_options(it: dict) -> Opts:
    """(shown incl. CANNOT, gold 1-based position, contrast 1-based position or None)."""
    opts = list(dict.fromkeys(it["mc_options"]))  # dedupe, preserve order
    if it["gold_label"] not in opts:
        raise ValueError(f"{it['id']}: gold_label not in mc_options")
    shown = options_with_cannot(seeded_shuffle(opts, f"{COMP_SEED}:{it['id']}"))
    contrast = it.get("contrast_label")
    contrast_pos = shown.index(contrast) + 1 if contrast in shown else None
    return shown, shown.index(it["gold_label"]) + 1, contrast_pos


def inverted_position(it: dict, shown: list[str]) -> int | None:
    """1-based position of the gold's role-swapped twin (``inverted_label``) in ``shown``; None
    when the item has no twin (q06, q03's "himself" cells, every v1 item)."""
    inv = it.get("inverted_label")
    return shown.index(inv) + 1 if inv and inv in shown else None


def shared_axis_positions(it: dict, shown: list[str]) -> frozenset[int]:
    """1-based positions of the gold's shared-axis distractors (``shared_axis_labels``: the gold
    with another value of the part every option of its cluster shares); empty before bank v6."""
    labels = set(it.get("shared_axis_labels") or ())
    return frozenset(i + 1 for i, o in enumerate(shown) if o in labels)


def classify_pick(it: dict, opts: Opts, choice: object) -> str:
    """``mc.classify``, with the gold's twin as ``inverted`` and its shared-axis distractors as
    ``shared_axis`` (each one wrong option)."""
    shown, gold_pos, contrast_pos = opts
    pick = classify(choice, gold_pos, len(shown), contrast_pos=contrast_pos)
    if pick in ("invalid", "cannot_tell", "gold"):
        return pick
    if choice == inverted_position(it, shown):
        return "inverted"
    return "shared_axis" if choice in shared_axis_positions(it, shown) else pick


def build_bags(cells: list[Cell]) -> dict[tuple[str, int], str]:
    """``{(id, layer): text}``: every row's samples (or tokens) ``norm_token``'d and joined with
    ``" | "`` in **file order** (as the source does), rows joined the same way."""
    bags: dict[tuple[str, int], str] = {}
    for c in cells:
        parts = c.samples if c.samples is not None else (c.tokens or ())
        text = " | ".join(norm_token(s) for s in parts)
        k = (c.id, c.layer)
        prev = bags.get(k, "")
        bags[k] = (prev + " | " + text) if prev else text
    return bags


def _printable(blob: str, char_cap: int) -> str:
    return "".join(ch for ch in blob[:char_cap] if ch.isprintable() or ch in "\n\t ")


def build_blob(texts: dict[int, str], layers: list[int], char_cap: int) -> str:
    blob = ""
    for layer in layers:
        blob += f"\n[L{layer}] " + texts[layer]
    return _printable(blob, char_cap)


def build_token_blob(cells: list[Cell], char_cap: int) -> str:
    """Token files (C4, plan 0032 §2.3): one ``[L<l> pos <p>]`` header per cell, each followed
    by its own raw ranked list (``family.render_bag``, best first, no scores), so every list
    stays a separate sample. Blank lists are left out."""
    out = ""
    for c in sorted(cells, key=lambda c: (c.layer, c.pos)):
        raw = list(c.tokens or ())
        keep = [i for i, t in enumerate(raw) if t.strip()]
        if not keep:
            continue
        toks = [raw[i].strip() for i in keep]
        sc = None
        if c.scores and len(c.scores) == len(raw):
            sc = [float(c.scores[i]) for i in keep]
        out += f"\n[L{c.layer} pos {c.pos}] " + render_bag(toks, sc)
    return _printable(out, char_cap)


def _excluded(bags: dict[tuple[str, int], str], layers: list[int], rep: LoadReport) -> list[str]:
    """Sidecar-less (report-only) files keep the family's denominator convention: an item missing
    a layer the file has is excluded and warned. A file with a sidecar defers to ``reads.load``
    (guard ii: exit 2, or a partial item judged on the cells it has under ``allow_missing``)."""
    if rep.reads_checked != "no_sidecar":
        return []
    by_item: dict[str, set[int]] = defaultdict(set)
    for iid, layer in bags:
        by_item[iid].add(layer)
    out = sorted(iid for iid, have in by_item.items() if any(L not in have for L in layers))
    if out:
        print(
            f"WARNING: {len(out)} items missing at least one layer are EXCLUDED from the "
            f"denominator (e.g. {out[:3]}) — arms with different coverage are not comparable."
        )
    return out


# The three helpers below are no longer used by this family (it asks once). Five other families
# import them from here for their own repeated-draw rules, so they stay, unchanged.
N_DRAWS = 3


def n_draws(args: JudgeArgs) -> int:
    """``opts=draws=N`` (an odd N >= 1; default :data:`N_DRAWS`)."""
    raw = args.extra.get("draws", str(N_DRAWS))
    try:
        n = int(raw)
    except ValueError:
        fail(f"opts=draws must be an odd integer >= 1 (got {raw!r})")
    if n < 1 or n % 2 == 0:
        fail(f"opts=draws must be an odd integer >= 1 (got {n})")
    return n


def draw_key(key: str, k: int) -> str:
    """Draw ``k``'s cache key (draw 0 keeps the single-draw key)."""
    return key if k == 0 else f"{key}#d{k}"


def majority(picks: Sequence[str]) -> str:
    """The pick more than half of the draws share; ``api_fail`` (undecided) when none does and a
    draw failed, else ``split`` (a fail). A failed draw never votes, but counts in the half."""
    live = [p for p in picks if p != "api_fail"]
    if live:
        top, c = Counter(live).most_common(1)[0]
        if 2 * c > len(picks):
            return top
    return "api_fail" if len(live) < len(picks) else "split"


@dataclass
class Unit:
    """One item's ask: its prompt, and the readout lines and cells its quote is checked in."""

    it: dict
    opts: Opts
    key: str
    system: str
    user: str
    lines: list[digest.Line]
    cells: list[Cell]


def judge_units(
    units: list[Unit],
    args: JudgeArgs,
    pv: str,
    cache: Cache,
    spend: Spend,
    pre: Preflighter,
) -> dict[str, dict]:
    """``{item id: row fields}``. One call per unit, then one re-ask of each gold pick whose
    quote is inside no one statement; the re-ask may change the quote, never the option. A
    failed call (either one) leaves the item undecided (``api_fail``)."""

    def ask(calls: list[Call]) -> dict[str, dict | None]:
        if not calls:
            return {}
        return run_calls(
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

    def meta(u: Unit) -> dict:
        return {"id": u.it["id"], "gold_pos": u.opts[1], "n_shown": len(u.opts[0])}

    def stated(u: Unit, quote: str) -> bool:
        return digest.quote_ok(quote, digest.statement_lines(u.lines, u.cells))

    first = ask([Call(u.key, u.system, u.user, meta(u)) for u in units])
    if args.dry_run:
        return {}
    retry = [
        u
        for u in units
        if (r := first.get(u.key)) is not None
        and classify_pick(u.it, u.opts, choice_of(r)) == "gold"
        and not stated(u, quote_of(r))
    ]
    again = ask(
        [
            Call(
                f"{u.key}|retry1",
                u.system,
                prompts.render_retry(u.user, choice_of(first[u.key]), quote_of(first[u.key])),
                meta(u),
            )
            for u in retry
        ]
    )
    retried = {u.key for u in retry}
    rows: dict[str, dict] = {}
    for u in units:
        r = first.get(u.key)
        row: dict = {"id": u.it["id"], "gold_pos": u.opts[1], "contrast_pos": u.opts[2]}
        if r is None or (u.key in retried and again.get(f"{u.key}|retry1") is None):
            stage = "mc" if r is None else "retry"
            row.update(choice=choice_of(r) if r else None, pick="api_fail", correct=False)
            row.update(quote="", quote_ok=False, failed_stage=stage)
        else:
            quote = quote_of(again[f"{u.key}|retry1"] if u.key in retried else r)
            ok = stated(u, quote)
            pick = classify_pick(u.it, u.opts, choice_of(r))
            if pick == "gold" and not ok:
                pick = "gold_unverified"
            row.update(choice=choice_of(r), pick=pick, correct=pick == "gold")
            row.update(quote=quote, quote_ok=ok, retried=u.key in retried)
        rows[u.it["id"]] = row
    return rows


def gate_extras(rows: Sequence[dict]) -> dict:
    """``n_gold_raw``: gold picks before the quote check; ``n_reasked``: the re-asks sent."""
    return {
        "n_gold_raw": sum(r["pick"] in ("gold", "gold_unverified") for r in rows),
        "n_reasked": sum(bool(r.get("retried")) or r.get("failed_stage") == "retry" for r in rows),
    }


def _char_cap(args: JudgeArgs) -> int:
    try:
        char_cap = int(args.extra.get("char_cap", DEFAULT_CHAR_CAP))
    except ValueError:
        fail(f"opts=char_cap must be an integer (got {args.extra['char_cap']!r})")
    if char_cap < 1:
        fail(f"opts=char_cap must be >= 1 (got {char_cap})")
    return char_cap


def bank_stamp(items: list[dict]) -> str:
    """The result stamp of the bank's version (``BANK_STAMPS``; "" for bank v4 and the older
    files); a mixed-version item list is refused."""
    versions = {int(it.get("bank_version", 1)) for it in items}
    if len(versions) > 1:
        reads.fail(f"{FAMILY}: mixed bank_version {sorted(versions)} in one bank")
    return BANK_STAMPS.get(versions.pop(), "") if versions else ""


def run(args: JudgeArgs) -> FamilyResult:
    char_cap = _char_cap(args)
    bank = load_bank(FAMILY)
    scope = item_scope(bank, args)
    cells, rep = reads.load(args, FAMILY, ids=[it["id"] for it in scope])
    bags = build_bags(cells)
    excluded = set(_excluded(bags, rep.layers, rep))
    items = [it for it in scope if it["id"] not in excluded]
    kept_bags = {k: v for k, v in bags.items() if k[0] not in excluded}
    by_cells: dict[str, list[Cell]] = defaultdict(list)
    for c in cells:
        by_cells[c.id].append(c)
    options = {it["id"]: build_options(it) for it in items}
    chance = score.mean_chance([o[0] for o in options.values()])
    if digest.summary_mode(args):
        return _run_summary(
            args,
            scope,
            items,
            cells,
            rep,
            by_cells=by_cells,
            options=options,
            kept_bags=kept_bags,
            n_excluded=len(excluded),
            chance=chance,
        )
    return _run_native(
        args,
        scope,
        items,
        cells,
        rep,
        by_cells=by_cells,
        options=options,
        kept_bags=kept_bags,
        n_excluded=len(excluded),
        chance=chance,
        char_cap=char_cap,
    )


def _run_native(
    args: JudgeArgs,
    scope: list[dict],
    items: list[dict],
    cells: list[Cell],
    rep: LoadReport,
    *,
    by_cells: dict[str, list[Cell]],
    options: dict[str, Opts],
    kept_bags: dict[tuple[str, int], str],
    n_excluded: int,
    chance: float,
    char_cap: int,
) -> FamilyResult:
    """Native mode: one call per item over the blob of every read cell. Prose: one ``[L<l>]``
    bag per layer (``build_bags``); tokens: one ``[L<l> pos <p>]`` raw list per cell, with the
    shared token-list rule (``mc.token_note`` of the spec) above the readouts."""
    tokens = rep.kind == "tokens"
    spend = Spend()
    pre = Preflighter(args.dry_run)
    note = digest.token_note_of(FAMILY)
    layers_of: dict[str, list[int]] = defaultdict(list)
    for iid, layer in sorted(kept_bags):
        layers_of[iid].append(layer)
    units = []
    for it in items:
        iid = it["id"]
        have = layers_of.get(iid, [])
        if not any(kept_bags[(iid, L)].strip() for L in have):
            continue  # no readouts (rowless fail) or every bag empty (n_empty_cells)
        if tokens:
            blob = build_token_blob(by_cells[iid], char_cap)
        else:
            blob = build_blob({L: kept_bags[(iid, L)] for L in have}, have, char_cap)
        q = prompts.render_question(options[iid][0])
        user = prompts.render_user_tokens(note, blob, q) if tokens else prompts.render_user(blob, q)
        lines = digest.native_lines(by_cells[iid])
        units.append(Unit(it, options[iid], iid, SYSTEM, user, lines, by_cells[iid]))
    with Cache(args.out / "cells.jsonl") as cache:
        verdicts = judge_units(units, args, PROMPT_VERSION, cache, spend, pre)
    rows = list(verdicts.values())
    # a non-empty bag of an item without a verdict (a failed call) is unjudged; an item whose
    # bags are all empty is counted only in n_empty
    judged = {v["id"] for v in rows if v["pick"] != "api_fail"}
    n_unjudged = sum(1 for (iid, _l), v in kept_bags.items() if v.strip() and iid not in judged)
    counts = base_counts(
        n_expected=len(kept_bags),
        n_unjudged=n_unjudged,
        n_empty=sum(1 for v in kept_bags.values() if not v.strip()),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    return with_readout_count(
        score.score(
            args,
            items,
            rows,
            counts=counts,
            config=base_config(
                args, PROMPT_VERSION + bank_stamp(scope) + RULE_VERSION, char_cap=char_cap
            ),
            n_items_excluded=n_excluded,
            chance=chance,
            gate=gate_extras(rows),
        ),
        scope,
        cells,
    )


def _run_summary(
    args: JudgeArgs,
    scope: list[dict],
    items: list[dict],
    cells: list[Cell],
    rep: LoadReport,
    *,
    by_cells: dict[str, list[Cell]],
    options: dict[str, Opts],
    kept_bags: dict[tuple[str, int], str],
    n_excluded: int,
    chance: float,
) -> FamilyResult:
    """Summary mode (the default): every cell of a kept item (every layer and read position) ->
    one digest -> one ask on the whole digest, the quote checked in the digest's evidence lines.
    A sidecar-less file keeps the layer exclusion (native rule); an item with no readouts stays
    a rowless fail; an unsummarized item is undecided (never a fail), counted in
    ``n_unjudged_cells`` (items)."""
    pv = digest.prompt_version(PROMPT_VERSION, args, FAMILY)
    kept = [it["id"] for it in items if by_cells.get(it["id"])]
    by_it = {it["id"]: it for it in items}
    spend = Spend()
    pre = Preflighter(args.dry_run)
    with Cache(args.out / "cells.jsonl") as cache:
        col = digest.collapse(
            FAMILY,
            {iid: by_cells[iid] for iid in kept},
            args=args,
            cache=cache,
            spend=spend,
            preflight=pre.for_judge(digest.summarizer_judge(args, FAMILY)),
            task_note=DIGEST_TASK_NOTE,
            expect_all=[c for iid in kept for c in by_cells[iid]],
        )
        source_kind = digest.as_prose(rep)
        note = digest.summary_note(args, source_kind, family=FAMILY)
        units = [
            Unit(
                by_it[iid],
                options[iid],
                f"{iid}|L{digest.SUMMARY_LAYER}",
                SYSTEM_SUMMARY,
                prompts.render_user_summary(
                    note,
                    (col.cells[iid].samples or ("",))[0],
                    prompts.render_question(options[iid][0]),
                ),
                list(col.evidence.get(iid, ())),
                by_cells[iid],
            )
            for iid in kept
            if iid not in col.unsummarized and iid not in col.empty
        ]
        verdicts = judge_units(units, args, pv, cache, spend, pre)
    rows: list[dict] = []
    for iid in kept:
        row = verdicts.get(iid)
        if row is None:  # not judged: a fail through the empty path, or an unserved digest
            _shown, gold_pos, contrast_pos = options[iid]
            pick = "empty" if iid in col.empty else "unsummarized"
            row = {"id": iid, "choice": None, "gold_pos": gold_pos, "contrast_pos": contrast_pos}
            row.update({"pick": pick, "correct": False, "quote": "", "quote_ok": False})
        row.update(col.row(iid))
        rows.append(row)
    counts = base_counts(
        n_expected=len(kept_bags),
        n_unjudged=len(col.unsummarized) + sum(r["pick"] == "api_fail" for r in rows),
        n_empty=len(col.empty),
        skipped_rows=sum(rep.skipped.values()),
        spend=spend,
    )
    stamp = digest.prompt_version(PROMPT_VERSION + bank_stamp(scope) + RULE_VERSION, args, FAMILY)
    config = base_config(args, stamp, char_cap=None, **digest.config(args, source_kind, FAMILY))
    return with_readout_count(
        score.score(
            args,
            items,
            rows,
            counts=counts,
            config=config,
            n_items_excluded=n_excluded,
            summary=col.extras(),
            pinned=digest.pinned(args, FAMILY),
            undecided=set(col.unsummarized),
            chance=chance,
            gate=gate_extras(rows),
        ),
        scope,
        cells,
    )
