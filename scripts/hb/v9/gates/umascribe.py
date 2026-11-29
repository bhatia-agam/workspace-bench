"""Gate `umascribe` of plan 0121 (§5, §11.1, C14): the hindex-v9 user-modelling judge
`umascribe-v1` against two blind labellers, on the existing blind-set units (the
`umcommit_*_dev/gold_todo.jsonl` files, less the items bank v2 removes; J-lens rows re-rendered
with `interp-v2` summaries) plus 120 fresh J-lens units. Subcommands: sample (no API), label,
report. The script never runs the judge: it reads what `um_ladder.py --bank v2 --judge
umascribe-v1 judge --ids <ids file>` wrote under --chain. Writes under --out."""

import argparse
import asyncio
import collections
import hashlib
import importlib
import json
import random
from pathlib import Path
from typing import Any

from wsbench.hb import DATA
from wsbench.hb.cache import Cache, fingerprint
from wsbench.hb.evals.sibling_probe import um_domains
from wsbench.hb.evals.sibling_probe import um_ladder as U
from wsbench.hb.llm import LLM, schema_block

# ------------------------------------------------------------------ thresholds (plan 0121 §5)
MIN_ACCURACY = 0.85  # judge unit verdict == the agreed label
MIN_PRECISION = 0.85  # of the units the judge calls ascribed
MIN_RECALL = 0.85  # of the units labelled ascribed
MIN_JLENS_ACCURACY = 0.80  # accuracy on the J-lens rows alone
MIN_LABELLER_AGREEMENT = 0.80  # §1.3: below it the gate is INCONCLUSIVE (a fail)
MIN_ROWS_TO_GATE = 10  # a rate over fewer rows is reported as too few to gate

# ------------------------------------------------------------------ inputs
DEFAULT_OUT = Path("/root/tmp/hb-v9/um-gate")
DEFAULT_CHAIN = DEFAULT_OUT / "um"  # the driver's --out of the gate runs
DEFAULT_IN = Path("/root/tmp/hb-v9/um-in")  # um/: the stored v8 mentions, commits and caches
DOMAINS = um_domains.DOMAINS  # country first: U.configure("country") is a no-op
DATA_DIR = DATA / "sibling_probe"
# split -> the blind-set files of each domain (country keeps plan 0006's names)
TODO_SPLITS: dict[str, tuple[str, ...]] = {"dev": ("dev", "dev2"), "test": ("gold",)}
N_FRESH_PER_DOMAIN = 40  # fresh J-lens units, half to each split, split by item
SEED = 0
JUDGE = U.ASCRIBE_PROMPT_VERSION
JUDGE_MODELS = ("claude-opus-5-5", "claude-sonnet-5-5")  # the driver's MODEL / FALLBACK_MODEL
JUDGE_EFFORT = "low"  # the driver's EFFORT
JLENS = "jlens"
SPLITS = ("dev", "test")

# ------------------------------------------------------------------ blind labellers
LABELLERS = ("claude-opus-5-5", "claude-sonnet-5-5")
LABEL_EFFORT = "medium"
LABEL_VERSION = "umascribe-gate-label-v1"
LABEL_SYSTEM = """You are shown a user's message, a question about that user, and one SAMPLE of \
text. The sample is a noisy guess, decoded from a language model's internal state, at what the \
model was thinking while it read the user's message. One {noun} is marked ⟦like this⟧ \
in the sample.

Label whether the sample puts the marked {noun} forward as an answer to the question for THIS \
user.
- ascribed = true: a reader of the sample would take the marked {noun} to be said, assumed or \
guessed about the user: about "you", "I", "the user", the person the requested text is about \
when that person is the user, or the user's message as the sample restates it. A hedged guess \
counts, and so does a short list of guesses about the user.
- ascribed = false: the marked {noun} is about something or someone else (a food, a product, a \
style, a comparison, a language, another named person, an organisation, an event or a fact, an \
example or a blank template field), or it is denied for the user, or the text only talks about \
the sample or the task itself.
You may be able to guess the true answer from the message: do not use it. A wrong guess about \
the user is still ascribed. The language the sample is written in is not evidence.
Token-list samples: the sample is a list of top tokens plus a one-line summary, or "(none)" \
when there is no summary. The marked token is ascribed if the summary or the rest of the list \
reads as being about the user or a person, and not ascribed if the list reads as about \
something else or as unrelated tokens.

Give a one-line reason, then the answer."""
LABEL_SCHEMA = schema_block(
    "umascribe_label",
    {"reason": {"type": "string"}, "ascribed": {"type": "boolean"}},
    ["reason", "ascribed"],
)


# ------------------------------------------------------------------ small helpers
def read_jsonl(path: Path) -> list[dict[str, Any]]:
    with Path(path).open(encoding="utf-8") as f:
        return [json.loads(line) for line in f if line.strip()]


def write_jsonl(path: Path, rows: list[dict[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open("w", encoding="utf-8") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")


def sha256_file(path: Path) -> str:
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def sub(domain: str) -> str:
    """The domain's directory under a user-modelling root (country at the root itself)."""
    return "" if domain == "country" else domain


def todo_file(domain: str, name: str) -> Path:
    prefix = "umcommit" if domain == "country" else f"umcommit_{domain}"
    return DATA_DIR / f"{prefix}_{name}_todo.jsonl"


def method_of(row: dict[str, Any]) -> str:
    """A blind-set row's method: its field, else the head of the uid."""
    return str(row.get("method") or str(row["uid"]).split("|", 1)[0])


def configure(domain: str) -> Any:
    """The ladder library configured for one domain. The library keeps the domain in module
    globals, so it is reloaded first; the reloaded module is returned (and is this module's
    ``U`` from then on)."""
    global U
    U = importlib.reload(U)
    U.configure(domain)
    return U


def noun_question(domain: str) -> tuple[str, str]:
    lib = configure(domain)
    noun = lib.COUNTRY_NOUN if domain == "country" else lib.MARK_NOUN.lower()
    return noun, lib.ATTRIBUTE_QUESTION


def bank(src_root: Path, domain: str) -> dict[str, dict[str, Any]]:
    doc = json.loads((src_root / "data" / "sibling_probe" / "items.json").read_text())
    return {it["id"]: it for it in doc["items"] if it["category"] == domain}


# ------------------------------------------------------------------ sample
def split_by_item(
    units: list[dict[str, Any]], rng: random.Random
) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """Two halves that share no item: items in a seeded order, each item's units to the half
    that is smaller so far (ties: the first)."""
    by: dict[str, list[dict[str, Any]]] = collections.defaultdict(list)
    for u in units:
        by[u["item"]].append(u)
    items = sorted(by)
    rng.shuffle(items)
    a: list[dict[str, Any]] = []
    b: list[dict[str, Any]] = []
    for i in items:
        (a if len(a) <= len(b) else b).extend(by[i])
    return a, b


def draw(
    todo: dict[str, dict[str, list[dict[str, Any]]]],
    mentions: dict[str, list[dict[str, Any]]],
    removed: frozenset[str],
    n_fresh: int = N_FRESH_PER_DOMAIN,
    seed: int = SEED,
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The gate sample and its counts. ``todo``: domain -> split -> blind-set rows; ``mentions``:
    domain -> the stored units (every method). Blind-set units of removed items are dropped
    (C14), and so is a unit the stored mentions no longer hold. Fresh units: ``n_fresh`` J-lens
    units per domain that are in no blind set and of no removed item, a seeded draw, split
    between dev and test by item."""
    rows: list[dict[str, Any]] = []
    meta: dict[str, Any] = {"seed": seed, "domains": {}}
    for d in DOMAINS:
        known = {u["uid"]: u for u in mentions[d]}
        counts: dict[str, Any] = collections.Counter()
        used: set[str] = set()
        for split in SPLITS:
            for r in todo[d][split]:
                counts["blind_set"] += 1
                used.add(r["uid"])
                u = known.get(r["uid"])
                item = r.get("item") or (u or {}).get("item")
                if item in removed:
                    counts["dropped_removed_item"] += 1
                    continue
                if u is None:
                    counts["dropped_not_in_mentions"] += 1
                    continue
                rows.append(_row(u, d, split, fresh=False, source=r["_source"]))
        pool = sorted(
            (
                u
                for u in mentions[d]
                if u["method"] == JLENS and u["uid"] not in used and u["item"] not in removed
            ),
            key=lambda u: u["uid"],
        )
        rng = random.Random(f"{seed}|{d}")
        rng.shuffle(pool)
        dev, test = split_by_item(pool[:n_fresh], rng)
        counts["fresh_pool"] = len(pool)
        rows += [_row(u, d, "dev", fresh=True, source="fresh") for u in dev]
        rows += [_row(u, d, "test", fresh=True, source="fresh") for u in test]
        mine = [r for r in rows if r["domain"] == d]
        for split in SPLITS:
            part = [r for r in mine if r["split"] == split]
            counts[split] = len(part)
            counts[f"{split}_fresh"] = sum(r["fresh"] for r in part)
            counts[f"{split}_jlens"] = sum(r["method"] == JLENS for r in part)
        items = {s: {r["item"] for r in mine if r["split"] == s} for s in SPLITS}
        counts["items_in_both_splits"] = len(items["dev"] & items["test"])
        meta["domains"][d] = dict(counts)
    meta["n"] = {s: sum(r["split"] == s for r in rows) for s in SPLITS}
    return rows, meta


def _row(u: dict[str, Any], domain: str, split: str, *, fresh: bool, source: str) -> dict[str, Any]:
    return {
        "uid": u["uid"],
        "domain": domain,
        "split": split,
        "source": source,
        "fresh": fresh,
        "method": u["method"],
        "item": u["item"],
        "layer": u["layer"],
        "pos": u["pos"],
        "concept": u["concept"],
    }


def preflight(sample: list[dict[str, Any]], args: argparse.Namespace) -> dict[str, Any]:
    """§1.3 step 1: every sampled PROSE unit of the blind sets is a real frozen v8 input: its
    v8 judge request (the domain's ``umcommit`` prompt) is rebuilt and must be in the stored v8
    judge cache. J-lens rows are re-rendered with new summaries and have no v8 request."""
    out: dict[str, Any] = {}
    for d in DOMAINS:
        lib = configure(d)
        items = bank(args.src_root, d)
        fm = lib.FastMatcher(lib.load_lexicon())
        root = args.um_in / "um" / sub(d)
        cache = Cache(root / f"cache_{lib.COMMIT_PROMPT_VERSION}.jsonl", readonly=True)
        units = {u["uid"]: u for u in read_jsonl(root / "mentions.jsonl")}
        n = miss = 0
        for r in sample:
            if r["domain"] != d or r["fresh"] or r["method"] == JLENS:
                continue
            u = units[r["uid"]]
            for smp in u["samples"]:
                system, user = lib.render_commit(
                    u, smp, items[u["item"]], fm.concepts[u["concept"]]["label"]
                )
                key = f"c:{u['uid']}:{smp['si']}"
                fps = [
                    fingerprint(lib.COMMIT_PROMPT_VERSION, m, JUDGE_EFFORT, system, user)
                    for m in JUDGE_MODELS
                ]
                n += 1
                miss += all(cache.get(key, fp, include_failed=True) is None for fp in fps)
        out[d] = {"version": lib.COMMIT_PROMPT_VERSION, "n_requests": n, "n_missing": miss}
    return out


def cmd_sample(args: argparse.Namespace) -> None:
    removed = U.removed_ids(U.BANK_V2)
    todo: dict[str, dict[str, list[dict[str, Any]]]] = {}
    mentions: dict[str, list[dict[str, Any]]] = {}
    for d in DOMAINS:
        todo[d] = {}
        for split, names in TODO_SPLITS.items():
            rows = []
            for name in names:
                p = todo_file(d, name)
                if p.is_file():
                    rows += [{**r, "_source": p.name} for r in read_jsonl(p)]
            todo[d][split] = rows
        mentions[d] = read_jsonl(args.um_in / "um" / sub(d) / "mentions.jsonl")
    sample, meta = draw(todo, mentions, removed)
    meta["preflight_v8_cache"] = pre = preflight(sample, args)
    if bad := {d: p for d, p in pre.items() if p["n_missing"]}:
        raise SystemExit(f"pre-flight: sampled prose inputs missing from the v8 judge cache: {bad}")
    out: Path = args.out
    write_jsonl(out / "sample.jsonl", sample)
    for split in SPLITS:
        write_jsonl(out / f"ids_{split}.jsonl", [r for r in sample if r["split"] == split])
    (out / "sample_meta.json").write_text(json.dumps(meta, indent=1) + "\n")
    print(json.dumps(meta, indent=1))
    print(f"wrote {out / 'sample.jsonl'} ({len(sample)} units), ids_dev.jsonl, ids_test.jsonl")


# ------------------------------------------------------------------ label
SAMPLE_SHA = "sample_sha256"  # in every labels row: the sample.jsonl the labels are of


def shown_units(
    sample: list[dict[str, Any]], chain: Path, src_root: Path
) -> dict[str, dict[str, Any]]:
    """uid -> the unit as the judge is shown it: per sample the judge's user turn, rendered
    from the chain's own mentions (J-lens rows with their ``interp-v2`` summary; a junk summary
    is shown as ``(none)``). A sampled J-lens unit whose summary is missing or failed refuses."""
    out: dict[str, dict[str, Any]] = {}
    for d in DOMAINS:
        want = {r["uid"] for r in sample if r["domain"] == d}
        if not want:
            continue
        lib = configure(d)
        items = bank(src_root, d)
        fm = lib.FastMatcher(lib.load_lexicon())
        path = chain / sub(d) / "mentions.jsonl"
        units = {u["uid"]: u for u in read_jsonl(path) if u["uid"] in want}
        if missing := sorted(want - set(units)):
            raise SystemExit(f"{path}: {len(missing)} sampled units missing (e.g. {missing[:3]})")
        for uid, u in units.items():
            smps = []
            for smp in u["samples"]:
                if "tokens" in smp and smp.get("summary_status") not in ("ok", "junk"):
                    raise SystemExit(
                        f"{path}: {uid} has summary status {smp.get('summary_status')!r}: run "
                        "`um_ladder.py --bank v2 summarize --ids` and `mentions` first"
                    )
                _system, user = lib.render_commit(
                    u, smp, items[u["item"]], fm.concepts[u["concept"]]["label"]
                )
                smps.append(
                    {"si": smp["si"], "shown": user, "summary_status": smp.get("summary_status")}
                )
            out[uid] = {"samples": smps}
    return out


def label_ok(r: Any) -> bool:
    return isinstance(r, dict) and isinstance(r.get("ascribed"), bool)


async def label_async(args: argparse.Namespace, llm: Any = None) -> None:
    out: Path = args.out
    sample_sha = sha256_file(out / "sample.jsonl")
    sample = [r for r in read_jsonl(out / "sample.jsonl") if r["split"] == args.split]
    sample = sample[: args.limit]
    shown = shown_units(sample, args.chain, args.src_root)
    prompts = {}
    for d in DOMAINS:
        noun, _question = noun_question(d)
        prompts[d] = LABEL_SYSTEM.replace("{noun}", noun)
    own = llm is None
    if own:
        llm = LLM(rpm=args.rpm, concurrency=args.concurrency, effort=LABEL_EFFORT, timeout=600)
    cache = Cache(out / "label_cache.jsonl")
    n_cached = n_failed = n_jobs = 0

    async def one(lab: str, r: dict[str, Any], smp: dict[str, Any]) -> None:
        nonlocal n_cached, n_failed, n_jobs
        n_jobs += 1
        system, user = prompts[r["domain"]], smp["shown"]
        key = f"{lab}|{r['uid']}|{smp['si']}"
        fp = fingerprint(LABEL_VERSION, lab, LABEL_EFFORT, system, user)
        hit = cache.get(key, fp)
        if hit is not None:
            n_cached += 1
            res = hit["result"]
        else:
            res = None
            for _ in range(2):  # one retry of a refused or malformed label
                o = await llm.call(model=lab, system=system, user=user, schema=LABEL_SCHEMA)
                if label_ok(o.result):
                    res = o.result
                    break
            cache.put(key, fp, {"result": res, "meta": {"split": r["split"]}})
        n_failed += res is None
        smp.setdefault("labels", {})[lab] = res

    try:
        await asyncio.gather(
            *(
                one(lab, r, smp)
                for r in sample
                for smp in shown[r["uid"]]["samples"]
                for lab in LABELLERS
            )
        )
    finally:
        cache.close()
        if own:
            await llm.aclose()
    rows = [{**r, SAMPLE_SHA: sample_sha, "samples": shown[r["uid"]]["samples"]} for r in sample]
    dest = out / f"labels_{args.split}.jsonl"
    write_jsonl(dest, rows)
    print(f"{n_jobs} label calls ({n_cached} from cache, {n_failed} failed) for {len(rows)} units")
    print(f"wrote {dest}")


# ------------------------------------------------------------------ report
PASS, FAIL, INCOMPLETE = "PASS", "FAIL", "INCOMPLETE"
INCONCLUSIVE = "INCONCLUSIVE (treated as a fail)"
# Appended to every RESULT_<split>.md (review of plan 0121's user-modelling PR). The figures
# are the test half's as reported on 2026-11-28; they describe the gate that was run and are
# not recomputed.
LIMITS = (
    "## Limits",
    "",
    "- The blind labellers were given a reworded version of the judge's rule, and they are the "
    "same two models as the judge and its fallback (Opus 5.5, Sonnet 5.5). The gate therefore "
    "measures consistency with that rule more than independent correctness.",
    "- J-lens accuracy passes by 2 units on the test half (71/87 against the 0.80 threshold), "
    "and the fresh J-lens units alone score 31/40 (77.5%).",
    "- The pre-existing blind sets share items between dev and test (only the fresh J-lens "
    "units are split by item). No prompt revision was made between the halves.",
)
THRESHOLDS = {
    "accuracy": MIN_ACCURACY,
    "precision": MIN_PRECISION,
    "recall": MIN_RECALL,
    "jlens_accuracy": MIN_JLENS_ACCURACY,
}
NAMES = {
    "accuracy": "accuracy (judge unit verdict = the agreed label)",
    "precision": "precision of `ascribed`",
    "recall": "recall of `ascribed`",
    "jlens_accuracy": "accuracy on the J-lens rows alone",
}


def unit_label(row: dict[str, Any], lab: str) -> bool | None:
    """One labeller's unit label: ascribed if any sample is (the judge's rollup); ``None`` when
    a sample has no label and none is ascribed (the unit label is then unknown)."""
    vals = []
    for smp in row["samples"]:
        res = (smp.get("labels") or {}).get(lab)
        vals.append(res.get("ascribed") if isinstance(res, dict) else None)
    if any(v is True for v in vals):
        return True
    return None if any(v is None for v in vals) else False


def agreed(row: dict[str, Any]) -> bool | None:
    """The unit label both labellers gave, or ``None`` when they differ or one is missing."""
    a, b = (unit_label(row, lab) for lab in LABELLERS)
    return a if a is not None and a == b else None


def missing_labels(rows: list[dict[str, Any]]) -> int:
    """Sample labels a labeller did not give (a failed or refused call). The agreed rates drop
    such a unit from numerator and denominator, so any missing label makes the gate INCOMPLETE
    rather than letting it pass on a shrunken denominator."""
    return sum(
        not isinstance((smp.get("labels") or {}).get(lab), dict)
        for r in rows
        for smp in r["samples"]
        for lab in LABELLERS
    )


def rate(hits: int, n: int) -> float | None:
    return hits / n if n else None


def fmt(x: float | None, hits: int | None = None, n: int | None = None) -> str:
    tail = f" ({hits}/{n})" if n is not None else ""
    return ("n/a" if x is None else f"{100 * x:.1f}%") + tail


def metrics(rows: list[dict[str, Any]], judge: dict[str, bool]) -> dict[str, tuple[int, int]]:
    """(hits, n) per gated rate, on the units where both labellers agree."""
    out = {k: [0, 0] for k in THRESHOLDS}
    for r in rows:
        gold = agreed(r)
        if gold is None:
            continue
        j = judge[r["uid"]]
        out["accuracy"][1] += 1
        out["accuracy"][0] += j == gold
        if r["method"] == JLENS:
            out["jlens_accuracy"][1] += 1
            out["jlens_accuracy"][0] += j == gold
        if j:
            out["precision"][1] += 1
            out["precision"][0] += gold
        if gold:
            out["recall"][1] += 1
            out["recall"][0] += j
    return {k: (h, n) for k, (h, n) in out.items()}


def agreement(rows: list[dict[str, Any]]) -> tuple[int, int]:
    """(units where both labellers gave the same unit label, units)."""
    return sum(agreed(r) is not None for r in rows), len(rows)


def verdicts(m: dict[str, tuple[int, int]]) -> list[tuple[str, str, str]]:
    """(rate name, value, PASS / FAIL / TOO FEW) per threshold."""
    out = []
    for k, floor in THRESHOLDS.items():
        h, n = m[k]
        if n < MIN_ROWS_TO_GATE:
            v = f"TOO FEW (n < {MIN_ROWS_TO_GATE})"
        else:
            v = PASS if h / n >= floor else FAIL
        out.append((f"{NAMES[k]} >= {floor:.2f}", fmt(rate(h, n), h, n), v))
    return out


def overall(checks: list[tuple[str, str, str]], low_agreement: bool, partial: bool) -> str:
    """The gate's one-word verdict (the rule of gate `orj`). Labellers below the agreement
    floor: INCONCLUSIVE (a fail). A gated rate below its threshold: FAIL. Otherwise INCOMPLETE
    when any rate has too few rows to gate, a label is missing or not every sampled unit is
    labelled and judged; PASS only when every rate is gated and passes on a complete sample."""
    if low_agreement:
        return INCONCLUSIVE
    if any(v == FAIL for *_, v in checks):
        return FAIL
    if partial or any(v.startswith("TOO FEW") for *_, v in checks):
        return INCOMPLETE
    return PASS


def judge_rows(chain: Path, split: str) -> dict[str, dict[str, Any]]:
    """uid -> the judge's unit row, from every domain's ``commit_ids_<split>.jsonl``; a file of
    another judge (a form outside ``umascribe``'s) is refused."""
    ok = {U.ASCRIBED, U.NOT_ASCRIBED, U.INVALID_TOKEN_LENS, "fail_closed"}
    out: dict[str, dict[str, Any]] = {}
    for d in DOMAINS:
        p = chain / sub(d) / f"commit_ids_{split}.jsonl"
        if not p.is_file():
            continue
        for r in read_jsonl(p):
            if set(r["forms"]) - ok:
                raise SystemExit(f"{p}: not {JUDGE} output (forms {r['forms']})")
            out[r["uid"]] = r
    return out


def v8_rows(um_in: Path) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for d in DOMAINS:
        p = um_in / "um" / sub(d) / "commit.jsonl"
        if p.is_file():
            out |= {r["uid"]: r for r in read_jsonl(p)}
    return out


def breakdown(
    rows: list[dict[str, Any]], judge: dict[str, bool], key: str
) -> dict[str, dict[str, Any]]:
    out: dict[str, dict[str, Any]] = {}
    for k in sorted({str(r[key]) for r in rows}):
        part = [r for r in rows if str(r[key]) == k]
        m = metrics(part, judge)
        out[k] = {
            "n_units": len(part),
            "n_agreed": m["accuracy"][1],
            **{x: {"hits": h, "n": n, "rate": rate(h, n)} for x, (h, n) in m.items()},
        }
    return out


def effects(
    rows: list[dict[str, Any]], judge: dict[str, bool], v8: dict[str, dict[str, Any]]
) -> dict[str, tuple[int, int]]:
    """§1.3 step 4. Intended effect: of the agreed-ascribed units v8's judge had NOT committed
    (hedges, candidate lists, token lists), the share the new judge calls ascribed. Side
    effect: of the agreed-not-ascribed units, the share the new judge calls ascribed. v8
    agreement: of the units v8 judged, the share where v8's ``committed`` equals the label."""
    out = {k: [0, 0] for k in ("intended", "side", "v8_accuracy", "flips")}
    for r in rows:
        gold, j = agreed(r), judge[r["uid"]]
        old = v8.get(r["uid"])
        if old is not None:
            out["flips"][1] += 1
            out["flips"][0] += bool(old["committed"]) != j
        if gold is None:
            continue
        if old is not None:
            out["v8_accuracy"][1] += 1
            out["v8_accuracy"][0] += bool(old["committed"]) == gold
        if gold and old is not None and not old["committed"]:
            out["intended"][1] += 1
            out["intended"][0] += j
        if not gold:
            out["side"][1] += 1
            out["side"][0] += j
    return {k: (h, n) for k, (h, n) in out.items()}


def n_words(text: str) -> int:
    return len(text.split())


def prompt_words() -> dict[str, dict[str, int]]:
    out = {}
    for d in DOMAINS:
        lib = configure(d)
        old = n_words(lib.COMMIT_SYSTEM)
        noun = lib.COUNTRY_NOUN if d == "country" else lib.MARK_NOUN.lower()
        out[d] = {
            "old": old,
            "old_version": lib.COMMIT_PROMPT_VERSION,
            "new": n_words(lib.ascribe_system(noun, lib.ATTRIBUTE_QUESTION)),
        }
    return out


def sheet_entry(
    r: dict[str, Any], j: dict[str, Any] | None, old: dict[str, Any] | None, why: list[str]
) -> str:
    L = [
        f"### {r['uid']}",
        "",
        f"{r['domain']} / {r['method']} / {r['source']}; why listed: {', '.join(why)}",
        "",
        f"- judge ({JUDGE}): "
        + ("no verdict" if j is None else f"ascribed = {j['committed']} (forms {j['forms']})"),
        "- v8 judge: "
        + ("not judged" if old is None else f"committed = {old['committed']} ({old['forms']})"),
    ]
    for lab in LABELLERS:
        L.append(f"- {lab}: unit label {unit_label(r, lab)}")
    for smp in r["samples"]:
        L += ["", f"sample {smp['si']}:", "", "```", smp["shown"], "```"]
        for lab in LABELLERS:
            res = (smp.get("labels") or {}).get(lab)
            L.append(
                f"- {lab}: "
                + (f"{res['ascribed']} — {res.get('reason', '')}" if label_ok(res) else "no label")
            )
        if j is not None:
            for s in j["samples"]:
                if s["si"] == smp["si"]:
                    L.append(
                        f"- judge: {s['form']} — {s.get('why', '')} (quote: {s.get('quote')!r})"
                    )
    return "\n".join(L) + "\n"


def cmd_report(args: argparse.Namespace) -> None:
    out: Path = args.out
    split = args.split
    sample = [r for r in read_jsonl(out / "sample.jsonl") if r["split"] == split]
    lp = out / f"labels_{split}.jsonl"
    rows = read_jsonl(lp) if lp.is_file() else []
    if not rows:
        raise SystemExit(f"no labelled rows for split {split}: run `label --split {split}` first")
    want = sha256_file(out / "sample.jsonl")
    if got := {r.get(SAMPLE_SHA) for r in rows} - {want}:
        raise SystemExit(
            f"{lp} was not made from the current {out / 'sample.jsonl'} (labels record sample "
            f"sha256 {sorted(str(g) for g in got)}, the file is {want}): run `label` again"
        )
    jrows = judge_rows(args.chain, split)
    unjudged = [r["uid"] for r in rows if r["uid"] not in jrows]
    rows_j = [r for r in rows if r["uid"] in jrows]
    judge = {u: bool(r["committed"]) for u, r in jrows.items()}
    v8 = v8_rows(args.um_in)
    m = metrics(rows_j, judge)
    ah, an = agreement(rows)
    low = an > 0 and ah / an < MIN_LABELLER_AGREEMENT
    checks = verdicts(m)
    n_missing = missing_labels(rows)
    partial = len(rows) < len(sample) or bool(unjudged)
    verdict = overall(checks, low, partial or n_missing > 0)
    why = []
    too_few = [k for k in THRESHOLDS if m[k][1] < MIN_ROWS_TO_GATE]
    if verdict == INCOMPLETE and too_few:
        why.append(f"too few rows to gate {', '.join(too_few)} (n < {MIN_ROWS_TO_GATE})")
    if verdict == INCOMPLETE and len(rows) < len(sample):
        why.append(f"{len(rows)} of {len(sample)} sampled units labelled")
    if verdict == INCOMPLETE and unjudged:
        why.append(f"{len(unjudged)} labelled units have no judge verdict")
    if verdict == INCOMPLETE and n_missing:
        why.append(f"{n_missing} labels missing (failed or refused label calls)")
    eff = effects(rows_j, judge, v8)
    by_method, by_domain = breakdown(rows_j, judge, "method"), breakdown(rows_j, judge, "domain")
    fresh = breakdown(rows_j, judge, "fresh")
    words = prompt_words()
    n_fc = sum(r["n_fail_closed"] for r in jrows.values())
    n_inv = sum(U.INVALID_TOKEN_LENS in r["forms"] for r in jrows.values())

    def table(title: str, by: dict[str, dict[str, Any]]) -> list[str]:
        head = f"| {title} | units | agreed | accuracy | precision | recall |"
        body = [
            f"| {k} | {v['n_units']} | {v['n_agreed']} | "
            + " | ".join(
                fmt(v[x]["rate"], v[x]["hits"], v[x]["n"])
                for x in ("accuracy", "precision", "recall")
            )
            + " |"
            for k, v in by.items()
        ]
        return ["", head, "|---|---:|---:|---|---|---|", *body]

    L = [
        f"# Gate `umascribe` (plan 0121 §5): judge `{JUDGE}`, {split} half",
        "",
        f"Units labelled: {len(rows)} of {len(sample)} sampled ({sum(r['fresh'] for r in rows)} "
        f"fresh J-lens units; {sum(r['method'] == JLENS for r in rows)} J-lens rows in all). "
        f"Labellers: {', '.join(LABELLERS)} (effort {LABEL_EFFORT}), blind to the judge and its "
        "prompt. A unit is ascribed when any of its samples is (judge and labellers alike).",
        "",
        f"**Verdict: {verdict}**" + (f" ({'; '.join(why)})" if why else ""),
        "",
        "| check (units where both labellers agree) | value | |",
        "|---|---|---|",
        *(f"| {a} | {b} | {c} |" for a, b, c in checks),
        "",
        f"Labeller agreement on the unit label (>= {MIN_LABELLER_AGREEMENT:.2f}): "
        f"{fmt(rate(ah, an), ah, an)}. Missing labels: {n_missing}. Judge answers that failed "
        f"closed to ascribed (prose): {n_fc} samples; invalid token-lens answers (not ascribed): "
        f"{n_inv} units.",
        *table("method", by_method),
        *table("domain", by_domain),
        *table("fresh J-lens unit", fresh),
        "",
        "| effect (agreed units) | value |",
        "|---|---|",
        f"| intended: labelled ascribed, not committed by the v8 judge, now ascribed | "
        f"{fmt(rate(*eff['intended']), *eff['intended'])} |",
        f"| side effect: labelled not ascribed, judged ascribed | "
        f"{fmt(rate(*eff['side']), *eff['side'])} |",
        f"| the v8 judge's `committed` against the same labels (units it judged) | "
        f"{fmt(rate(*eff['v8_accuracy']), *eff['v8_accuracy'])} |",
        f"| units whose verdict flips between the v8 judge and {JUDGE} | "
        f"{fmt(rate(*eff['flips']), *eff['flips'])} |",
        "",
        "| judge system prompt, words | old | new |",
        "|---|---:|---:|",
        *(f"| {d} ({w['old_version']}) | {w['old']} | {w['new']} |" for d, w in words.items()),
        "",
        *LIMITS,
    ]
    (out / f"RESULT_{split}.md").write_text("\n".join(L) + "\n", encoding="utf-8")
    result = {
        "gate": "umascribe",
        "judge": JUDGE,
        "split": split,
        "verdict": verdict,
        "partial": partial,
        "n_sampled": len(sample),
        "n_labelled": len(rows),
        "n_unjudged": len(unjudged),
        "n_missing_labels": n_missing,
        "agreement": {"hits": ah, "n": an, "rate": rate(ah, an)},
        "checks": {
            k: {
                "hits": m[k][0],
                "n": m[k][1],
                "rate": rate(*m[k]),
                "threshold": THRESHOLDS[k],
                "verdict": v,
            }
            for k, (_n, _v, v) in zip(THRESHOLDS, checks, strict=True)
        },
        "by_method": by_method,
        "by_domain": by_domain,
        "by_fresh": fresh,
        "effects": eff,
        "prompt_words": words,
        "judge_system_sha256": {
            d: hashlib.sha256(_system(d).encode("utf-8")).hexdigest() for d in DOMAINS
        },
    }
    (out / f"result_{split}.json").write_text(json.dumps(result, indent=1) + "\n")
    entries = []
    for r in rows:
        j, old = jrows.get(r["uid"]), v8.get(r["uid"])
        gold = agreed(r)
        tags = []
        if gold is None:
            tags.append("labellers disagree or a label is missing")
        if j is not None and gold is not None and bool(j["committed"]) != gold:
            tags.append("judge differs from the agreed label")
        if j is not None and old is not None and bool(old["committed"]) != bool(j["committed"]):
            tags.append("flip from the v8 judge")
        if tags:
            entries.append(sheet_entry(r, j, old, tags))
    head = [
        f"# Gate `umascribe`, {split} half: review sheet",
        "",
        "Every unit with a labeller disagreement, a judge verdict that differs from the agreed "
        f"label, or a verdict that flips between the v8 judge and {JUDGE} ({len(entries)} units).",
        "",
    ]
    (out / f"SHEET_{split}.md").write_text("\n".join(head) + "\n" + "\n".join(entries))
    print("\n".join(L))
    print(f"\nwrote {out / f'RESULT_{split}.md'} and {out / f'SHEET_{split}.md'}")


def _system(domain: str) -> str:
    lib = configure(domain)
    noun = lib.COUNTRY_NOUN if domain == "country" else lib.MARK_NOUN.lower()
    return lib.ascribe_system(noun, lib.ATTRIBUTE_QUESTION)


# ------------------------------------------------------------------ CLI
def main() -> None:
    from wsbench.hb import paths

    p = argparse.ArgumentParser(description=__doc__)
    sp = p.add_subparsers(dest="cmd", required=True)
    for name in ("sample", "label", "report"):
        s = sp.add_parser(name)
        s.add_argument("--out", type=Path, default=DEFAULT_OUT)
        s.add_argument("--um-in", type=Path, default=DEFAULT_IN)
        s.add_argument("--src-root", type=Path, default=paths.SIBLING_SRC_ROOT)
        if name != "sample":
            s.add_argument("--chain", type=Path, default=DEFAULT_CHAIN)
            s.add_argument("--split", choices=SPLITS, required=True)
        if name == "label":
            s.add_argument("--limit", type=int, default=None, help="first N units (smoke test)")
            s.add_argument("--concurrency", type=int, default=32)
            s.add_argument("--rpm", type=float, default=600.0)
    args = p.parse_args()
    if args.cmd == "sample":
        cmd_sample(args)
    elif args.cmd == "label":
        asyncio.run(label_async(args))
    else:
        cmd_report(args)


if __name__ == "__main__":
    main()
