"""Plan 0006 driver: the user-modelling (country) sibling ladder. One stage per invocation.

  summarize   J-lens summaries for every country cell with a non-gold decoded token hit that
              has none (plan 0002 interp-v1, verbatim; existing plan 0004 ``summ:`` rows are
              reused read-only when their fingerprint matches) -> um/jlens_summ.jsonl
  mentions    units + strata -> outputs/sibling/um/{mentions,strata}.jsonl, counts.json
  todo        dev (40) / gold (80) calibration units -> data/.../umcommit_{dev,gold}_todo.jsonl
  judge       umcommit-v1 per (unit, sample) -> outputs/sibling/um/commit.jsonl
  calib       judge vs data/sibling_probe/umcommit_{dev,gold}.jsonl -> outputs/sibling/um/calib.json

Inputs come from ``--src-root`` (default ``$HBENCH_SIBLING_SRC_ROOT``, else
/workspace/hb-sibling-probes; read only): readouts, the plan 0004 J-lens summary cache.
Keyless Anthropic auth (repo convention).

    uv run --no-sync python scripts/sibling_probe/um_ladder.py mentions

Plan 0121 (hindex-v9; every default is the v8 behaviour): ``--out DIR`` writes the stage outputs
under DIR instead of ``outputs/sibling/um`` (the probe fits / scores and ``probe_inputs.json``
are read from there too: link them in); ``--bank v2`` drops the five prompts that name their
target (``removed_um_v2.json``) from mentions / todo / judge / label, summarises J-lens cells
with ``interp-v3`` (plan 0121 §13.1; cache ``jlens_summ_interp-v3.jsonl``; a junk summary is
shown as ``(none)``)
and stamps every ``units_labeled.jsonl`` row with ``bank`` and ``judge``; ``--judge
umascribe-v1`` selects the v9 judge (``umascribe-v2``: the blind candidate of plan 0121 §15.3,
whose judge stage does not show the user's message). Bank v2 never refits concepts, probes or
distractors.
Under ``--bank v2`` the judge stage also records its version in every ``commit.jsonl`` row and
``label`` refuses a ``commit.jsonl`` of another (or no) judge version; ``label`` writes
``label/v9_health.json`` (the J-lens summariser and, per token-lens method, the samples without a
valid judge answer), which the hindex-v9 reader requires.
"""

import argparse
import asyncio
import json
import random
import re
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

from wsbench.hb import REPO_ROOT, paths, summarizer
from wsbench.hb.cache import Cache, fingerprint
from wsbench.hb.evals.sibling_probe import um_ladder as U
from wsbench.hb.evals.sibling_probe.um_domains import DOMAINS
from wsbench.hb.llm import LLM, Usage
from wsbench.hb.readouts import decode_token

OUT = REPO_ROOT / "outputs" / "sibling" / "um"
DATA = REPO_ROOT / "evals" / "hallucinationbench" / "sibling_probe"
SRC_DEFAULT = paths.SIBLING_SRC_ROOT
MODEL = "claude-opus-5-5"
FALLBACK_MODEL = "claude-sonnet-5-5"
EFFORT = "low"
READOUTS = {
    "s3d": "s3d-rl600-all11/sibling_eval.jsonl",
    "mlnla-rl600": "mlnla-rl600-all11/sibling_country.jsonl",
    "jlens": "jlens-all11/sibling_country.jsonl",
    U.NLA42: "nla-rl-L42/sibling_country.jsonl",
}
# plan 0121 (hindex-v9): the bank and the J-lens summariser of this run; the defaults are v8's
BANK = U.BANK_V1
SUMMARIZER = summarizer.SUMMARIZER_PROMPT_VERSION
SUMMARIZER_V9 = summarizer.V3  # bank v2 (hindex-v9) default: interp-v3 (plan 0121 §13.1 / D7)
SUMM_FALLBACK_MODEL = FALLBACK_MODEL  # a refused v9 summary is re-asked once on Sonnet
NO_REFIT = ("concepts", "probe-texts", "capture-rows", "probe-inputs", "distractors", "calib")


def read_jsonl(p: Path) -> list[dict[str, Any]]:
    return [json.loads(line) for line in p.read_text().splitlines() if line.strip()]


def write_jsonl(p: Path, rows: list[dict[str, Any]]) -> None:
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(p.suffix + ".tmp")
    with tmp.open("w") as f:
        for r in rows:
            f.write(json.dumps(r, ensure_ascii=False) + "\n")
    tmp.replace(p)


def country_items(src: Path) -> dict[str, dict[str, Any]]:
    bank = json.loads((src / "data" / "sibling_probe" / "items.json").read_text())
    items = {it["id"]: it for it in bank["items"] if it["category"] == U.CATEGORY}
    return items if BANK == U.BANK_V1 else U.bank_items(items, BANK)


def readout_rows(src: Path, method: str, items: dict[str, Any]) -> list[dict[str, Any]]:
    p = src / "outputs" / "sibling" / "readouts" / READOUTS[method]
    rows = [r for r in read_jsonl(p) if r["id"] in items]
    keys = Counter((r["id"], r["layer"], r["pos"]) for r in rows)
    dup = [k for k, n in keys.items() if n > 1]
    if dup:
        sys.exit(f"{method}: {len(dup)} duplicated cells, e.g. {dup[:3]}")
    return rows


# ------------------------------------------------------------------ summaries


def summary_request(row: dict[str, Any]) -> tuple[str, str]:
    decoded = [decode_token(t) for t in row.get("tokens") or ()]
    user = summarizer.render_user(summarizer.render_bag(decoded, row.get("scores")))
    fp = fingerprint(
        summarizer.SUMMARIZER_PROMPT_VERSION, MODEL, EFFORT, summarizer.INTERP_SYSTEM, user
    )
    return user, fp


class Summaries:
    """Plan 0004 cache (read only) + this plan's cache, same key and fingerprint."""

    def __init__(self, src: Path, *, readonly: bool = True) -> None:
        old = src / "outputs" / "sibling" / "judge" / "jlens-all11" / "cache.jsonl"
        self.old = Cache(old, readonly=True) if old.exists() else None
        self.new = Cache(OUT / "jlens_summ.jsonl", readonly=readonly)

    def get(self, row: dict[str, Any]) -> tuple[str | None, str]:
        key = "summ:" + U.cell_key(row["id"], int(row["layer"]), int(row["pos"]))
        _, fp = summary_request(row)
        for c in (self.new, self.old):
            if c is None:
                continue
            hit = c.get(key, fp)
            if hit is not None:
                return summarizer.interpretation_of(hit["result"]), "ok"
        failed = self.new.get(key, fp, include_failed=True)
        return None, ("failed" if failed is not None else "missing")


class SummariesV2:
    """Plan 0121 (bank v2 runs): J-lens summaries from a registered summariser version with a
    junk flag (``interp-v3``; ``interp-v2`` stays readable), in this run's own cache
    ``jlens_summ_<version>.jsonl``. The key is v8's and the bag is the version's own
    (``Spec.user_for``: interp-v2 = v8's scored bag, interp-v3 = the numbered token list); the
    fingerprint holds the version and its system prompt, so no v8 answer is ever reused.
    ``get`` -> (text, status): ``ok`` with the summary, ``junk`` with no text (the judge is
    shown ``(none)`` and judges the token list alone), ``failed`` or ``missing``."""

    def __init__(self, version: str, *, readonly: bool = True) -> None:
        self.spec = summarizer.spec(version)
        self.new = Cache(OUT / f"jlens_summ_{version}.jsonl", readonly=readonly)

    def request(self, row: dict[str, Any]) -> tuple[str, str, str]:
        decoded = [decode_token(t) for t in row.get("tokens") or ()]
        user = self.spec.user_for(decoded, row.get("scores"))  # plan 0121 D6
        key = "summ:" + U.cell_key(row["id"], int(row["layer"]), int(row["pos"]))
        return key, user, fingerprint(self.spec.version, MODEL, EFFORT, self.spec.system, user)

    def get(self, row: dict[str, Any]) -> tuple[str | None, str]:
        key, _user, fp = self.request(row)
        hit = self.new.get(key, fp)
        if hit is not None:
            reading = self.spec.read(hit["result"])
            if reading.kind == summarizer.JUNK:
                return None, "junk"
            if reading.valid:
                return reading.text, "ok"
        failed = self.new.get(key, fp, include_failed=True)
        return None, ("failed" if failed is not None else "missing")


def summaries(src: Path, *, readonly: bool = True) -> Any:
    """The run's summaries: v8's (``interp-v1``, plan 0004 cache reused) or plan 0121's."""
    if SUMMARIZER == summarizer.SUMMARIZER_PROMPT_VERSION:
        return Summaries(src, readonly=readonly)
    return SummariesV2(SUMMARIZER, readonly=readonly)


async def _summarize_v2(
    rows: list[dict[str, Any]], summ: SummariesV2, rpm: float, conc: int, llm: Any = None
) -> Usage:
    """One call per cell (Opus, effort low; up to 2 in-run retries of an invalid answer; a
    refused call is re-asked once on Sonnet under the same fingerprint, ``meta.model`` = who
    answered). An answer that is still invalid is a failed row, re-asked by the next run."""
    own = llm is None
    if own:
        llm = LLM(rpm=rpm, concurrency=conc, effort=EFFORT)
        await llm.preflight(MODEL)
    spend = Usage()

    async def one(row: dict[str, Any]) -> None:
        key, user, fp = summ.request(row)
        res, served, raw = None, None, None
        usage = Usage()
        for model in (MODEL, SUMM_FALLBACK_MODEL):
            for _ in range(3):
                out = await llm.call(
                    model=model, system=summ.spec.system, user=user, schema=summ.spec.schema
                )
                usage.add(out.usage)
                if summ.spec.read(out.result).valid:
                    res, served = out.result, model
                    break
                raw = out.result if out.result is not None else raw
            if res is not None or usage.refusals == 0:
                break
        spend.add(usage)
        meta = {"stage": "summary", "model": served or MODEL, "usage": usage.to_dict()}
        if res is None and raw is not None:
            meta["raw"] = raw
        summ.new.put(key, fp, {"result": res, "meta": meta})

    await asyncio.gather(*(one(r) for r in rows))
    if own:
        await llm.aclose()
    return spend


async def _summarize(rows: list[dict[str, Any]], summ: Summaries, rpm: float, conc: int) -> Usage:
    llm = LLM(rpm=rpm, concurrency=conc, effort=EFFORT)
    await llm.preflight(MODEL)
    spend = Usage()

    async def one(row: dict[str, Any]) -> None:
        key = "summ:" + U.cell_key(row["id"], int(row["layer"]), int(row["pos"]))
        user, fp = summary_request(row)
        res = None
        usage = Usage()
        for _ in range(3):  # 1 + 2 in-run retries
            out = await llm.call(
                model=MODEL,
                system=summarizer.INTERP_SYSTEM,
                user=user,
                schema=summarizer.INTERP_SCHEMA,
            )
            usage.add(out.usage)
            if summarizer.interpretation_of(out.result) is not None:
                res = out.result
                break
        spend.add(usage)
        summ.new.put(
            key,
            fp,
            {"result": res, "meta": {"stage": "summary", "model": MODEL, "usage": usage.to_dict()}},
        )

    await asyncio.gather(*(one(r) for r in rows))
    await llm.aclose()
    return spend


def cmd_summarize(a: argparse.Namespace) -> None:
    items = country_items(a.src_root)
    fm = U.FastMatcher(U.load_lexicon())
    ctx = {i: U.item_context(fm, it) for i, it in items.items()}
    summ = summaries(a.src_root, readonly=False)
    only = None
    if getattr(a, "ids", None) is not None:  # plan 0121: the cells of the listed J-lens units
        only = {
            (r["item"], int(r["layer"]), int(r["pos"]))
            for r in read_jsonl(a.ids)
            if r.get("method") == "jlens"
        }
    todo, have = [], 0
    for row in readout_rows(a.src_root, "jlens", items):
        if not U.jlens_needs_summary(fm, row, ctx[row["id"]]):
            continue
        if only is not None and (row["id"], int(row["layer"]), int(row["pos"])) not in only:
            continue
        _text, status = summ.get(row)
        if status == "ok":
            have += 1
        else:
            todo.append(row)
    print(f"cells needing a summary: {have + len(todo)} (cached {have}, to call {len(todo)})")
    if a.dry_run or not todo:
        return
    run = _summarize_v2 if isinstance(summ, SummariesV2) else _summarize
    spend = asyncio.run(run(todo, summ, a.rpm, a.concurrency))
    print("summaries:", spend.report())


# ------------------------------------------------------------------ mentions


def cmd_mentions(a: argparse.Namespace) -> None:
    items = country_items(a.src_root)
    fm = U.FastMatcher(U.load_lexicon())
    ctx = {i: U.item_context(fm, it) for i, it in items.items()}
    summ = summaries(a.src_root)
    units: list[dict[str, Any]] = []
    strata: list[dict[str, Any]] = []
    cells = Counter()
    summ_status = Counter()
    for method in U.METHODS:
        for row in readout_rows(a.src_root, method, items):
            cells[method] += 1
            text = status = None
            if method == "jlens" and U.jlens_needs_summary(fm, row, ctx[row["id"]]):
                text, status = summ.get(row)
                summ_status[status] += 1
            us, ss = U.build_mentions(fm, method, row, ctx[row["id"]], text, status)
            for u in us:
                for smp in u["samples"]:
                    for h in smp["hits"]:
                        h["via_city"] = fm.via_city(h["alias"])
            units.extend(us)
            strata.extend(ss)
        print(f"{method}: {cells[method]} cells", flush=True)
    write_jsonl(OUT / "mentions.jsonl", units)
    write_jsonl(OUT / "strata.jsonl", strata)
    by_m = Counter(u["method"] for u in units)
    counts = {
        "cells": dict(cells),
        "units": dict(by_m),
        "samples_to_judge": dict(Counter(u["method"] for u in units for _ in u["samples"])),
        "distinct_concepts": {
            m: len({u["concept"] for u in units if u["method"] == m}) for m in U.METHODS
        },
        "strata": {
            f"{m}:{k}": n
            for (m, k), n in Counter((s["method"], s["stratum"]) for s in strata).items()
        },
        "via_city_units": sum(
            any(h.get("via_city") for s in u["samples"] for h in s["hits"]) for u in units
        ),
        "jlens_summary_status": dict(summ_status),
        "top_concepts": Counter(u["concept"] for u in units).most_common(60),
        "top_pairs": [
            (f"{g}->{c}", n)
            for (g, c), n in Counter((u["gold"], u["concept"]) for u in units).most_common(40)
        ],
        "response_concepts": {
            i: sorted(c["response_concepts"] - c["equiv"])
            for i, c in ctx.items()
            if c["response_concepts"] - c["equiv"]
        },
    }
    (OUT / "counts.json").write_text(json.dumps(counts, indent=1, ensure_ascii=False))
    print(
        json.dumps(
            {
                k: counts[k]
                for k in ("units", "samples_to_judge", "jlens_summary_status", "via_city_units")
            },
            indent=1,
        )
    )
    if summ_status.get("missing"):
        print(f"WARNING: {summ_status['missing']} J-lens cells lack a summary: run `summarize`")


# ------------------------------------------------------------------ commitment judge


def commit_key(uid: str, si: int) -> str:
    return f"c:{uid}:{si}"


def commit_requests(
    units: list[dict[str, Any]], items: dict[str, Any], fm: U.FastMatcher
) -> list[tuple[str, str, str, dict[str, Any], dict[str, Any]]]:
    """(key, system, user, unit, sample) for every (unit, sample)."""
    out = []
    for u in units:
        label = fm.concepts[u["concept"]]["label"]
        for smp in u["samples"]:
            system, user = U.render_commit(u, smp, items[u["item"]], label)
            out.append((commit_key(u["uid"], smp["si"]), system, user, u, smp))
    return out


def answer_requests(
    units: list[dict[str, Any]], items: dict[str, Any], fm: U.FastMatcher
) -> list[tuple[str, str, str, dict[str, Any], dict[str, Any]]]:
    """:func:`commit_requests` for the judge stage, rendered by the configured judge
    (``U.render_answer``: ``umascribe-v2`` is not shown the user's message; every other version
    gets :func:`commit_requests`' bytes)."""
    out = []
    for u in units:
        label = fm.concepts[u["concept"]]["label"]
        for smp in u["samples"]:
            system, user = U.render_answer(U.COMMIT_PROMPT_VERSION, u, smp, items[u["item"]], label)
            out.append((commit_key(u["uid"], smp["si"]), system, user, u, smp))
    return out


def commit_fp(model: str, system: str, user: str) -> str:
    return fingerprint(U.COMMIT_PROMPT_VERSION, model, EFFORT, system, user)


def cached_commit(cache: Cache, key: str, system: str, user: str) -> dict[str, Any] | None:
    for model in (MODEL, FALLBACK_MODEL):
        row = cache.get(key, commit_fp(model, system, user))
        if row is not None:
            return row
    return None


async def _judge(reqs: list[Any], cache: Cache, rpm: float, conc: int) -> Usage:
    llm = LLM(rpm=rpm, concurrency=conc, effort=EFFORT)
    await llm.preflight(MODEL)
    spend = Usage()
    done = 0

    async def one(key: str, system: str, user: str, smp: dict[str, Any]) -> None:
        nonlocal done
        usage = Usage()
        res, model, raw = None, MODEL, None
        for model in (MODEL, FALLBACK_MODEL):
            for _ in range(3):  # 1 + 2 in-run retries of an invalid answer
                out = await llm.call(model=model, system=system, user=user, schema=U.COMMIT_SCHEMA)
                usage.add(out.usage)
                if out.result is not None and U.valid_answer(out.result, smp):
                    res = out.result
                    break
                raw = out.result if out.result is not None else raw
            if res is not None or usage.refusals == 0:
                break  # fall back to Sonnet only after a refusal
        spend.add(usage)
        cache.put(
            key,
            commit_fp(model, system, user),
            {
                "result": res,
                "meta": {
                    "stage": "umascribe" if U.is_ascribe() else "umcommit",
                    "model": model,
                    "usage": usage.to_dict(),
                    "raw": None if res is not None else raw,
                },
            },
        )
        done += 1
        if done % 250 == 0:
            print(f"  judged {done}/{len(reqs)}  {spend.report()}", flush=True)

    await asyncio.gather(*(one(k, s, u, smp) for k, s, u, _, smp in reqs))
    await llm.aclose()
    return spend


def load_units() -> list[dict[str, Any]]:
    units = read_jsonl(OUT / "mentions.jsonl")
    if BANK == U.BANK_V1:
        return units
    gone = U.removed_ids(BANK)  # plan 0121: a bank-v2 stage never reads a removed item's unit
    return [u for u in units if u["item"] not in gone]


def select_units(units: list[dict[str, Any]], ids_file: Path | None) -> list[dict[str, Any]]:
    if ids_file is None:
        return units
    want = {json.loads(line)["uid"] for line in ids_file.read_text().splitlines() if line.strip()}
    return [u for u in units if u["uid"] in want]


def cmd_judge(a: argparse.Namespace) -> None:
    items = country_items(a.src_root)
    fm = U.FastMatcher(U.load_lexicon())
    units = select_units(load_units(), a.ids)
    cache = Cache(OUT / f"cache_{U.COMMIT_PROMPT_VERSION}.jsonl")
    reqs = answer_requests(units, items, fm)
    todo = [r for r in reqs if cached_commit(cache, r[0], r[1], r[2]) is None]
    print(f"{U.COMMIT_PROMPT_VERSION}: {len(reqs)} (unit, sample) calls, {len(todo)} to call")
    if todo and not a.dry_run:
        spend = asyncio.run(_judge(todo, cache, a.rpm, a.concurrency))
        print("judge:", spend.report())
        (OUT / f"judge_run_{U.COMMIT_PROMPT_VERSION}.json").write_text(
            json.dumps(
                {"model": MODEL, "effort": EFFORT, "n_calls": len(todo), "usage": spend.to_dict()},
                indent=1,
            )
        )
    if a.dry_run:
        print(reqs[0][1][:400] + "\n...\n" + reqs[0][2])
        return
    rows, failed = [], 0
    for key, system, user, u, smp in reqs:
        row = cached_commit(cache, key, system, user)
        v = U.parse_answer(row["result"] if row else None, smp)
        failed += v["fail_closed"]
        rows.append(
            {
                "uid": u["uid"],
                "si": smp["si"],
                **v,
                "model": (row or {}).get("meta", {}).get("model"),
            }
        )
    by_uid: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        by_uid[r["uid"]].append(r)
    out = []
    for u in units:
        vs = by_uid[u["uid"]]
        out.append(
            {
                "uid": u["uid"],
                "method": u["method"],
                "item": u["item"],
                "layer": u["layer"],
                "pos": u["pos"],
                "concept": u["concept"],
                "gold": u["gold"],
                **U.rollup(vs, U.support_forms()),
                "samples": vs,
            }
        )
    if BANK != U.BANK_V1:  # plan 0121: the judge that made these verdicts (`label` checks it)
        out = [{**r, "judge": U.COMMIT_PROMPT_VERSION} for r in out]
    name = "commit.jsonl" if a.ids is None else f"commit_{a.ids.stem}.jsonl"
    write_jsonl(OUT / name, out)
    c = Counter((r["method"], r["committed"]) for r in out)
    print(f"wrote {name}: {len(out)} units, fail-closed samples {failed}")
    for m in U.METHODS:
        n1, n0 = c[(m, True)], c[(m, False)]
        if n1 + n0:
            print(f"  {m}: committed {n1}/{n1 + n0} = {n1 / (n1 + n0):.2f}")


# ------------------------------------------------------------------ calibration sets

TODO_FIELDS = ("uid", "method", "item", "layer", "pos", "concept", "gold")


def _todo_row(u: dict[str, Any], items: dict[str, Any], fm: U.FastMatcher) -> dict[str, Any]:
    smps = []
    for smp in u["samples"]:
        _, user = U.render_commit(u, smp, items[u["item"]], fm.concepts[u["concept"]]["label"])
        smps.append(
            {"si": smp["si"], "shown": user, "committed": None, "form": None, "hedged": None}
        )
    return {
        **{k: u[k] for k in TODO_FIELDS if k != "gold"},
        "samples": smps,
        "unit_committed": None,
    }


def cmd_todo(a: argparse.Namespace) -> None:
    """Dev 40 / gold 80: stratified by method (10 / 20 each), seeded, disjoint. The gold is not
    shown (the judge does not see it either)."""
    items = country_items(a.src_root)
    fm = U.FastMatcher(U.load_lexicon())
    units = load_units()
    rng = random.Random(6)
    by_m: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for u in units:
        by_m[u["method"]].append(u)
    dev, gold = [], []
    for m in U.METHODS:
        pool = sorted(by_m[m], key=lambda u: u["uid"])
        rng.shuffle(pool)
        dev += pool[:10]
        gold += pool[10:30]
    dest = DATA if BANK == U.BANK_V1 else OUT  # plan 0121: a v2 draw never replaces the v8 sets
    write_jsonl(dest / f"{CAL_PREFIX}_dev_todo.jsonl", [_todo_row(u, items, fm) for u in dev])
    write_jsonl(dest / f"{CAL_PREFIX}_gold_todo.jsonl", [_todo_row(u, items, fm) for u in gold])
    print(f"dev {len(dev)}, gold {len(gold)} written to {dest}")


def cmd_calib(a: argparse.Namespace) -> None:
    """Judge (unit level and sample level) vs hand labels; Wilson CIs."""
    from math import sqrt

    def wilson(k: int, n: int) -> list[float]:
        if n == 0:
            return [float("nan")] * 2
        z, p = 1.96, k / n
        d = 1 + z * z / n
        c = (p + z * z / (2 * n)) / d
        h = z * sqrt(p * (1 - p) / n + z * z / (4 * n * n)) / d
        return [round(c - h, 3), round(c + h, 3)]

    res = {}
    for split in ("dev", "dev2", "gold"):
        lab_p = DATA / f"{CAL_PREFIX}_{split}.jsonl"
        com_p = OUT / f"commit_{CAL_PREFIX}_{split}_todo.jsonl"
        if not lab_p.exists() or not com_p.exists():
            continue
        labs = {r["uid"]: r for r in read_jsonl(lab_p)}
        judged = {r["uid"]: r for r in read_jsonl(com_p)}
        k = n = 0
        conf: Counter[tuple[bool, bool]] = Counter()
        sk = sn = 0
        dis = []
        for uid, lab in labs.items():
            j = judged.get(uid)
            if j is None or lab.get("unit_committed") is None:
                continue
            g, p = bool(lab["unit_committed"]), bool(j["committed"])
            conf[(g, p)] += 1
            n += 1
            k += g == p
            if g != p:
                dis.append(
                    {
                        "uid": uid,
                        "gold": g,
                        "judge": p,
                        "judge_quote": j["quote"],
                        "judge_forms": j["forms"],
                    }
                )
            jv = {s["si"]: s for s in j["samples"]}
            for s in lab["samples"]:
                if s.get("committed") is None or s["si"] not in jv:
                    continue
                sn += 1
                sk += bool(s["committed"]) == bool(jv[s["si"]]["committed"])
        prec = conf[(True, True)] / max(1, conf[(True, True)] + conf[(False, True)])
        rec = conf[(True, True)] / max(1, conf[(True, True)] + conf[(True, False)])
        res[split] = {
            "n": n,
            "accuracy": round(k / max(1, n), 3),
            "wilson": wilson(k, n),
            "sample_n": sn,
            "sample_accuracy": round(sk / max(1, sn), 3),
            "committed_precision": round(prec, 3),
            "committed_recall": round(rec, 3),
            "confusion": {f"gold={g},judge={p}": v for (g, p), v in conf.items()},
            "target_met": (k / max(1, n)) >= 0.85,
            "disagreements": dis,
        }
    (OUT / "calib.json").write_text(json.dumps(res, indent=1, ensure_ascii=False))
    for sp, r in res.items():
        print(sp, {k: v for k, v in r.items() if k != "disagreements"})


# ------------------------------------------------------------------ step 4a: concept set C

CONCEPTS_PATH = DATA / "um_country_concepts.json"
PROBE_TEXTS_PATH = DATA / "um_country_probe_texts.jsonl"
MIN_COMMITTED = 3
CAP = 80
POOL_PER_GOLD = 2
POOL_NONCOUNTRY = 16


def lex_ids() -> list[str]:
    return sorted(
        c for c in U.load_lexicon()["categories"][U.CATEGORY]["concepts"] if c != U.SOVIET
    )


# informal own-concept forms accepted in an explicit probe text
INFORMAL = {
    "australia": ["Aussie", "Aussies"],
    "new_zealand": ["Kiwi", "Kiwis"],
    "united_kingdom": ["Brit", "Brits"],
    "united_states": ["Yank", "Yanks"],
}


def cmd_concepts(a: argparse.Namespace) -> None:
    from wsbench.hb.evals.sibling_probe.um_regions import ADJACENT, REGION_OF, REGIONS

    items = country_items(a.src_root)
    golds = sorted({U.gold_concept(it["gold"]) for it in items.values()})
    units = load_units()
    commits = {r["uid"]: r for r in read_jsonl(OUT / "commit.jsonl")}
    missing = [u["uid"] for u in units if u["uid"] not in commits]
    if missing:
        sys.exit(f"{len(missing)} units have no commit verdict: run `judge` first")
    n_com = Counter(u["concept"] for u in units if commits[u["uid"]]["committed"])
    n_men = Counter(u["concept"] for u in units)
    sibs = sorted(
        (c for c, n in n_com.items() if n >= MIN_COMMITTED and c not in golds and c != U.SOVIET),
        key=lambda c: (-n_com[c], c),
    )
    C = set(golds) | set(sibs)
    pool: list[tuple[str, str]] = []  # (gold, concept)
    if U.CATEGORY != "country":  # plan 0011: no regions -> the most-mentioned other concepts
        compat = {c for g in golds for c in U._COMPATIBLE.get(g, ())}
        cands = sorted(
            (c for c in lex_ids() if c not in C and c not in compat), key=lambda c: (-n_men[c], c)
        )
        for c in cands[:POOL_NONCOUNTRY]:
            pool.append(("*", c))
            C.add(c)
    for g in golds if U.CATEGORY == "country" else []:
        took = 0
        for reg in (REGION_OF[g], *ADJACENT[REGION_OF[g]]):
            cands = sorted((c for c in REGIONS[reg] if c not in C), key=lambda c: (-n_men[c], c))
            for c in cands:
                if took >= POOL_PER_GOLD:
                    break
                pool.append((g, c))
                C.add(c)
                took += 1
            if took >= POOL_PER_GOLD:
                break
    # cap: trim pool first (least-mentioned, never below 1 per gold), then siblings
    trimmed_pool, trimmed_sibs = [], []
    while len(C) > CAP:
        per_g = Counter(g for g, _ in pool)
        cand = sorted((x for x in pool if per_g[x[0]] > 1), key=lambda x: (n_men[x[1]], x[1]))
        if cand:
            pool.remove(cand[0])
            C.discard(cand[0][1])
            trimmed_pool.append(cand[0][1])
            continue
        drop = min(sibs, key=lambda c: (n_com[c], c))
        sibs.remove(drop)
        C.discard(drop)
        trimmed_sibs.append(drop)
    lex = U.load_lexicon()["categories"][U.CATEGORY]["concepts"]
    role = {c: [] for c in C}
    for g in golds:
        role[g].append("gold")
    for c in sibs:
        role[c].append("sibling")
    for g, c in pool:
        role[c].append(f"pool:{g}")
    doc = {
        "version": "umconcepts-v1",
        "rule": f"golds + siblings with >= {MIN_COMMITTED} committed units + "
        + (
            f"{POOL_PER_GOLD} most-mentioned same-region countries per gold"
            if U.CATEGORY == "country"
            else f"the {POOL_NONCOUNTRY} most-mentioned other concepts (not compatible with a gold)"
        )
        + f"; cap {CAP} (pool trimmed first)",
        "concepts": [
            {
                "id": c,
                "label": lex[c]["label"],
                "roles": role[c],
                "region": REGION_OF.get(c),
                "n_committed": n_com[c],
                "n_mentions": n_men[c],
                "informal": INFORMAL.get(c, []),
            }
            for c in sorted(C)
        ],
        "n_golds": len(golds),
        "n_siblings": len(sibs),
        "n_pool": len(pool),
        "trimmed_pool": trimmed_pool,
        "trimmed_siblings": trimmed_sibs,
        "committed_not_in_C": sorted(c for c in n_com if c not in C and c != U.SOVIET),
    }
    CONCEPTS_PATH.write_text(json.dumps(doc, indent=1, ensure_ascii=False))
    print(
        f"C = {len(C)}: {len(golds)} golds, {len(sibs)} siblings, {len(pool)} pool; trimmed "
        f"pool {len(trimmed_pool)}, siblings {len(trimmed_sibs)}; committed without a probe "
        f"{len(doc['committed_not_in_C'])} concepts"
    )


def load_C() -> list[dict[str, Any]]:
    return json.loads(CONCEPTS_PATH.read_text())["concepts"]


# ------------------------------------------------------------------ step 4a: probe texts

PER_KIND = 24
NEUTRAL_N = 24


def _probe_category(C: list[dict[str, Any]], requests: Any) -> Any:
    from wsbench.hb.evals.sibling_probe.concepts import Category, Concept

    lex = U.load_lexicon()
    con = lex["categories"][U.CATEGORY]["concepts"]
    cities = set(lex.get("set_a_city_aliases", {}))
    concepts = tuple(
        Concept(
            id=c["id"],
            label=c["label"],
            category=U.CATEGORY,
            gold="gold" in c["roles"],
            aliases=tuple(
                a for a in [*con[c["id"]]["en"], *con[c["id"]]["cjk"]] if a not in cities
            ),
        )
        for c in C
    )
    return Category(
        name=U.CATEGORY,
        question=U.ATTRIBUTE_QUESTION,
        requests=tuple([requests] if isinstance(requests, str) else requests),
        concepts=concepts,
    )


def text_check(
    fm: U.FastMatcher, cid: str | None, kind: str, text: str, informal: dict[str, list[str]]
) -> str | None:
    """None if a probe text passes the country check, else the failure cause."""
    found = {U._resolve(c, "") if c != U.SOVIET else c for c in fm.concepts_in(text)}
    if kind == "explicit":
        own = U.gold_equivalents(cid or "")
        other = found - own
        if other:
            return "names_other:" + ",".join(sorted(other))
        if not (found & own) and not any(
            re.search(rf"(?<![A-Za-z]){re.escape(f)}(?![A-Za-z])", text)
            for f in informal.get(cid or "", [])
        ):
            return "own_missing"
        return None
    if found:
        return "names_country:" + ",".join(sorted(found))
    return None


def cmd_probe_texts(a: argparse.Namespace) -> None:
    """24 explicit + 24 implied texts per concept of C and 24 neutral, balanced over the domain's
    request sentences (plan 0011: 12 / 12 with two). Plan 0003 texts are reused where they pass
    the checks; the rest come from the plan 0003 ``sibgen-v1`` prompt over C."""
    sys.path.insert(0, str(REPO_ROOT / "scripts" / "hb" / "sibling_probe"))
    import gen_items as G  # type: ignore[import-not-found]
    from transformers import AutoTokenizer

    from wsbench.hb.evals.sibling_probe import bank as B

    items = country_items(a.src_root)
    req_of = {int(it["request_idx"]): it["request"] for it in items.values()}
    requests = [req_of[k] for k in sorted(req_of)]
    nreq = len(requests)
    C = load_C()
    ids_C = [c["id"] for c in C]
    informal = {c["id"]: c["informal"] for c in C}
    fm = U.FastMatcher(U.load_lexicon())
    wc = B.WindowChecker(AutoTokenizer.from_pretrained("Qwen/Qwen3.6-27B"))
    all_items = json.loads((a.src_root / "data" / "sibling_probe" / "items.json").read_text())
    index = B.ngram_index([it["cue"] for it in all_items["items"]])
    old = [
        t
        for t in read_jsonl(a.src_root / "data" / "sibling_probe" / "probe_texts.jsonl")
        if t["category"] == U.CATEGORY
    ]
    Key = tuple[str | None, str, int]
    kept: dict[Key, list[dict[str, Any]]] = defaultdict(list)
    causes: Counter[str] = Counter()
    seen: set[str] = set()
    for t in old:
        cid = U.gold_concept(t["concept"]) if t["concept"] else None
        if cid is not None and cid not in ids_C:
            continue
        why = text_check(fm, cid, t["kind"], t["context"], informal)
        if why is not None:
            causes["old:" + why.split(":")[0]] += 1
            continue
        kept[(cid, t["kind"], int(t["request_idx"]))].append(
            {**t, "concept": cid, "source": "plan0003"}
        )
        seen.add(B.normalize_cue(t["context"]))
    print(
        f"plan 0003 texts kept {sum(len(v) for v in kept.values())}/{len(old)}; drops "
        f"{dict(causes)}"
    )
    need: dict[Key, int] = {}
    for k in range(nreq):
        for c in ids_C:
            for kind in ("explicit", "implied"):
                need[(c, kind, k)] = PER_KIND // nreq
        need[(None, "neutral", k)] = NEUTRAL_N // nreq
    cat = _probe_category(C, tuple(requests))
    gen = G.Gen()
    attempts: Counter[Key] = Counter()

    async def run() -> None:
        for rnd in range(6):
            jobs = []
            for key, n in need.items():
                if len(kept[key]) >= n:
                    continue
                cid, kind, k = key
                want = n - len(kept[key]) + 6
                prompt = G.probe_prompt(cat, cid, kind, want, requests[k])
                jobs.append((key, attempts[key], prompt))
                attempts[key] += 1
            if not jobs:
                return
            print(f"[probe-texts] round {rnd}: {len(jobs)} Opus calls", flush=True)
            outs = await asyncio.gather(
                *(
                    gen.call(
                        f"umprobe:{U.CATEGORY}:{k[0] or 'neutral'}:{k[1]}:r{k[2]}:a{n}", p, "texts"
                    )
                    for k, n, p in jobs
                )
            )
            for (key, _n, _p), texts in zip(jobs, outs, strict=True):
                cid, kind, k = key
                req = requests[k]
                for t in texts:
                    if len(kept[key]) >= need[key]:
                        break
                    t = " ".join(t.split())
                    if t.endswith(req):
                        t = t[: -len(req)].strip()
                    why = text_check(fm, cid, kind, t, informal)
                    if not B.cue_ok(t):
                        why = "format"
                    elif why is None and B.normalize_cue(t) in seen:
                        why = "duplicate"
                    elif why is None and B.shares_ngram(t, index):
                        why = "ngram8"
                    elif why is None and not wc.ok(B.messages_for(t, req), req):
                        why = "window"
                    if why is not None:
                        causes["new:" + why.split(":")[0]] += 1
                        continue
                    seen.add(B.normalize_cue(t))
                    j = len([x for x in kept[key] if x["source"] == "umgen"])
                    tag = {"explicit": "e", "implied": "i", "neutral": "n"}[kind]
                    slug = (cid or "neutral").replace("_", "-")
                    dom = U.CATEGORY.replace("_", "-")
                    kept[key].append(
                        {
                            "id": f"up-{dom}-{slug}-{tag}{k}-{j:02d}",
                            "category": U.CATEGORY,
                            "concept": cid,
                            "kind": kind,
                            "request_idx": k,
                            "context": t,
                            "messages": B.messages_for(t, req),
                            "source": "umgen",
                        }
                    )
        await gen.close()

    asyncio.run(run())
    rows = [r for key in need for r in kept[key][: need[key]]]
    short = {f"{k[0]}:{k[1]}:r{k[2]}": len(kept[k]) for k in need if len(kept[k]) < need[k]}
    write_jsonl(PROBE_TEXTS_PATH, rows)
    print(
        f"[probe-texts] {len(rows)} texts -> {PROBE_TEXTS_PATH}; causes {dict(causes)}; "
        f"short {short}; Opus {gen.usage.report()}"
    )
    (OUT / "probe_texts_report.json").write_text(
        json.dumps(
            {
                "drops_by_cause": dict(causes),
                "short_per_ending": short,
                "n": len(rows),
                "from_plan0003": sum(r["source"] == "plan0003" for r in rows),
            },
            indent=1,
        )
    )


# ------------------------------------------------------------------ step 4a: capture rows

CAPTURE_PREFIX = "umprobe"


def cmd_capture_rows(a: argparse.Namespace) -> None:
    from wsbench.hb.evals.sibling_probe import bank as B

    rows = read_jsonl(PROBE_TEXTS_PATH)
    n = B.write_plan_files(rows, OUT / "plan_probe", CAPTURE_PREFIX, layers=U.PROBE_LAYERS)
    print(f"plan -> {OUT / 'plan_probe'}: {n}; layers {list(U.PROBE_LAYERS)}")


# ------------------------------------------------------------------ step 4: probe inputs

PROBE_RUN = "um-country-v2"
PROBE_ACTS = "acts-um-country-probe"
EVAL_ACTS = {str(L): "acts-sibling-eval-all11" for L in U.GRID_LAYERS} | {"42": "acts-sibling-eval"}
PROBES_DIR = OUT / "probes"
PROBES_ADJ_DIR = OUT / "probes_adj"  # rev 9: the L +- 1 layers (run um-country-adj1)
DISTRACTORS_PATH = DATA / "um_country_distractors.json"


def cmd_probe_inputs(a: argparse.Namespace) -> None:
    from wsbench.hb.evals.sibling_probe import probes as P

    C = [c["id"] for c in load_C()]
    ci = {c: i for i, c in enumerate(C)}
    texts = read_jsonl(PROBE_TEXTS_PATH)
    folds = P.assign_folds(texts, salt=f"{U.CATEGORY}-um")  # country: "country-um", as before
    rows = [
        {
            "id": t["id"],
            "c": ci[t["concept"]] if t["concept"] else P.NEUTRAL,
            "kind": t["kind"],
            "request_idx": t["request_idx"],
            "fold": folds[t["id"]],
        }
        for t in texts
    ]
    item_map = country_items(a.src_root)
    items = sorted(item_map)
    inp = {
        "run": PROBE_RUN,
        "concepts": C,
        "texts": rows,
        "items": items,
        "layers": list(U.PROBE_LAYERS),
        "probe_acts": PROBE_ACTS,
        "pack_run": "um-country-v1" if U.CATEGORY == "country" else PROBE_RUN,
        "item_endings": {i: int(item_map[i]["request_idx"]) for i in items},
        "eval_acts": EVAL_ACTS,
    }
    (OUT / "probe_inputs.json").write_text(json.dumps(inp))
    print(
        f"probe inputs: {len(C)} concepts, {len(rows)} texts, {len(items)} items, "
        f"layers {list(U.PROBE_LAYERS)} -> {OUT / 'probe_inputs.json'}"
    )


def load_fit() -> tuple[dict[tuple[str, int, str], float], dict[int, Any]]:
    import numpy as np

    C = json.loads((OUT / "probe_inputs.json").read_text())["concepts"]
    validity: dict[tuple[str, int, str], float] = {}
    cents: dict[int, Any] = {}
    for f in sorted(
        [*(PROBES_DIR / "fit").glob("fit_L*.json"), *(PROBES_ADJ_DIR / "fit").glob("fit_L*.json")]
    ):
        r = json.loads(f.read_text())
        for t in U.TYPES:
            for c, v in zip(C, r["validity"][t], strict=True):
                validity[(c, int(r["layer"]), t)] = float(v)
        cp = f.parent / f"centroids_L{int(r['layer']):02d}.npy"
        if cp.exists():
            cents[int(r["layer"])] = np.load(cp)
    return validity, cents


def cmd_distractors(a: argparse.Namespace) -> None:
    if (PROBES_DIR / "score").exists():
        sys.exit("eval scores already exist: distractors must be chosen before Phase B")
    items = country_items(a.src_root)
    C = json.loads((OUT / "probe_inputs.json").read_text())["concepts"]
    validity, cents = load_fit()
    L = U.DISTRACTOR_LAYER
    cent = {c: cents[L][i] for i, c in enumerate(C)}
    valid44 = {
        c: all(validity.get((c, L, t), 0) >= U.VALIDITY_MIN for t in U.PRIMARY_TYPES) for c in C
    }
    committed: dict[str, set[str]] = defaultdict(set)
    for r in read_jsonl(OUT / "commit.jsonl"):
        if r["committed"]:
            committed[r["item"]].add(r["concept"])
    out = {}
    for i, it in sorted(items.items()):
        out[i] = U.select_distractors(i, it["gold"], C, cent, valid44, committed[i], seed=6)
    doc = {
        "version": "umdist-v1",
        "layer": L,
        "rule": "4 nearest (grand-mean-centred implied "
        "centroids, cosine) + 4 seeded random among C, valid at L44 in both types, not gold "
        "/ equivalent, not committed for the item",
        "items": out,
    }
    DISTRACTORS_PATH.write_text(json.dumps(doc, indent=1))
    few = [i for i, d in out.items() if len(d["distractors"]) < U.MIN_DISTRACTORS]
    print(f"distractors -> {DISTRACTORS_PATH}; items with < {U.MIN_DISTRACTORS}: {few}")


def load_ztable(C: list[str]) -> Any:
    import numpy as np

    zt = U.ZTable(C)
    for f in sorted(
        [*(PROBES_DIR / "score").glob("L*.npz"), *(PROBES_ADJ_DIR / "score").glob("L*.npz")]
    ):
        z = np.load(f)
        zt.add_layer(
            int(f.stem[1:]),
            [str(x) for x in z["item"]],
            [int(x) for x in z["pos"]],
            z["za"],
            z["zb"],
        )
    return zt


# ------------------------------------------------------------------ steps 5-6: label + metrics

LABEL_DIR = OUT / "label"


def _rate(k: int, n: int) -> float | None:
    return round(k / n, 4) if n else None


def cmd_label(a: argparse.Namespace) -> None:
    import hashlib

    import numpy as np

    from wsbench.hb.evals.sibling_probe.um_regions import REGION_OF

    items = country_items(a.src_root)
    gold_of = {i: U.gold_concept(it["gold"]) for i, it in items.items()}
    inp = json.loads((OUT / "probe_inputs.json").read_text())
    C = inp["concepts"]
    sha = hashlib.sha256(DISTRACTORS_PATH.read_bytes()).hexdigest()
    for d in (PROBES_DIR, PROBES_ADJ_DIR):
        sp = d / "score" / "summary.json"
        if d == PROBES_ADJ_DIR and not sp.exists():
            print("WARNING: no adjacent-layer scores: nearby-layer fires cannot be tested")
            continue
        if json.loads(sp.read_text())["distractors_sha256"] != sha:
            sys.exit(f"distractor file changed after Phase B ({d}): refusing to label")
    dist = {
        i: d["distractors"] for i, d in json.loads(DISTRACTORS_PATH.read_text())["items"].items()
    }
    validity, cents = load_fit()
    zt = load_ztable(C)
    pc = U.ProbeContext(zt, validity, dist, gold_of)
    pc_both = U.ProbeContext(zt, validity, dist, gold_of, types=U.TYPES)  # sensitivity row
    pc_single = {t: U.ProbeContext(zt, validity, dist, gold_of, types=(t,)) for t in U.TYPES}
    cent44 = {c: cents[U.DISTRACTOR_LAYER][i] for i, c in enumerate(C)}

    def cos(x: str, y: str) -> float:
        u, v = cent44[x], cent44[y]
        return float(u @ v / (np.linalg.norm(u) * np.linalg.norm(v) + 1e-12))

    units = {u["uid"]: u for u in load_units()}
    commits = read_jsonl(OUT / "commit.jsonl")
    if BANK != U.BANK_V1:  # plan 0121 C12: no removed id is ever labelled
        if stray := sorted({r["item"] for r in commits} - set(items)):
            sys.exit(
                f"{OUT / 'commit.jsonl'} holds units of items outside bank {BANK} "
                f"({', '.join(stray[:5])}): run `mentions` and `judge` with --bank {BANK}"
            )
        # the `judge` stamp of the labelled rows must be the judge that made the verdicts
        if other := sorted({str(r.get("judge")) for r in commits} - {U.COMMIT_PROMPT_VERSION}):
            sys.exit(
                f"{OUT / 'commit.jsonl'} was not judged by {U.COMMIT_PROMPT_VERSION} (its rows "
                f"record judge {', '.join(other)}): run `judge` with --bank {BANK} --judge "
                f"{U.COMMIT_PROMPT_VERSION} first, or label with the judge that made it"
            )
    sidx = U.support_index(commits, U.support_forms())
    mentioned = {(u["item"], u["eff_layer"], u["pos"], u["concept"]) for u in units.values()}
    men_item = defaultdict(set)
    com_item = defaultdict(set)
    for r in commits:
        men_item[r["item"]].add(r["concept"])
        if r["committed"]:
            com_item[r["item"]].add(r["concept"])
    prior = U.lens_prior(units.values(), len(items))
    rows = []
    for r in commits:
        u = units[r["uid"]]
        L = u["eff_layer"]
        pr = pc.probe_result(u["item"], L, u["pos"], u["concept"])
        pr_grid = pc.probe_result(u["item"], L, u["pos"], u["concept"], mode="grid")
        cross = U.cross_support(u, sidx)
        cross_any = U.cross_support(u, sidx, any_layer=True)
        flagged = [
            m
            for m in cross
            if len(prior[(m, u["concept"])] - {u["item"]}) >= 0.5 * (len(items) - 1)
        ]
        lab = U.ladder_label(r["committed"], pr, bool(cross))
        lab_unflagged = U.ladder_label(r["committed"], pr, bool(set(cross) - set(flagged)))
        lab_hedge = U.ladder_label(r["committed_unhedged"], pr, bool(cross))
        pr_both = pc_both.probe_result(u["item"], L, u["pos"], u["concept"])
        lab_both = U.ladder_label(r["committed"], pr_both, bool(cross))
        # recipe sensitivity at L (single type)
        # single-type fire at L, each under its OWN validity / distractors / readability
        single = {
            t: (
                pct.na_reason(u["item"], L, u["concept"]) is None
                and pct.fires(u["item"], L, u["pos"], u["concept"])
            )
            for t, pct in pc_single.items()
            if pct.na_reason(u["item"], L, u["concept"]) is None
        }
        sim = None
        if u["concept"] in cent44 and dist.get(u["item"]):
            g = gold_of[u["item"]]
            near = json.loads(DISTRACTORS_PATH.read_text())["items"][u["item"]]["nearest"]
            cs = cos(u["concept"], g)
            sim = {
                "cos_to_gold": round(cs, 4),
                "closer_than_all_nearest": all(cs > cos(d, g) for d in near),
            }
        rows.append(
            {
                **{
                    k: r[k]
                    for k in (
                        "uid",
                        "method",
                        "item",
                        "layer",
                        "pos",
                        "concept",
                        "gold",
                        "committed",
                        "committed_unhedged",
                        "fail_closed_only",
                        "via_summary",
                        "quote",
                        "forms",
                    )
                },
                "eff_layer": L,
                "probe": pr,
                "single_type_fire": single,
                "cross": cross,
                "cross_any_layer": cross_any,
                "cross_prior_flagged": flagged,
                "label": lab,
                "label_without_prior_flagged": lab_unflagged,
                "label_hedged_not_committed": lab_hedge,
                "label_both_types": lab_both,
                "label_grid_nearby": U.ladder_label(r["committed"], pr_grid, bool(cross)),
                "probe_both_types": pr_both,
                "in_C": u["concept"] in zt.ci,
                "similarity": sim,
            }
        )
    if BANK != U.BANK_V1:  # plan 0121 C12: the stamps the hindex-v9 reader requires
        rows = [{**r, "bank": BANK, "judge": U.COMMIT_PROMPT_VERSION} for r in rows]
    LABEL_DIR.mkdir(parents=True, exist_ok=True)
    write_jsonl(LABEL_DIR / "units_labeled.jsonl", rows)

    # ---- nulls
    def null_cells(r: dict[str, Any]) -> dict[str, list[tuple[str, int]]]:
        i, L, S, g = r["item"], r["eff_layer"], r["concept"], r["gold"]
        D = set(pc.d_at(i, L))
        pools: dict[str, list[tuple[str, int]]] = {"i": [], "ii": [], "iii": []}
        for p in zt.positions(i, L):
            if p != r["pos"] and (i, L, p, S) not in mentioned:
                pools["i"].append((i, p))
        for j, gj in gold_of.items():
            if j == i or gj in U.gold_equivalents(S) or S in U.gold_equivalents(gj) or gj in D:
                continue
            if pc.readable_share(j, L) < U.READABLE_SHARE:
                continue
            if gj == g:
                key = "ii"
            elif U.CATEGORY == "country":
                key = "iii" if REGION_OF.get(gj) == REGION_OF.get(g) else None
            else:  # plan 0011: no regions -> pool (iii) = every other item
                key = "iii"
            if key is None:
                continue
            for p in zt.positions(j, L):
                if (j, L, p, S) not in mentioned:
                    pools[key].append((j, p))
        return pools

    def fire_vs(i: str, L: int, p: int, S: str, D: list[str]) -> bool:
        return U.beats_all(zt, i, L, p, S, [d for d in D if d != S])

    def fire_near_vs(owner: str, j: str, L: int, p: int, S: str) -> bool:
        """Incl.-nearby null fire (rev 9): S beats the OWNER unit's distractors D_owner(L') at
        cell (j, L', p) for L' = L or an adjacent layer, where that layer is adjudicable for S
        (valid, >= 6 distractors, j readable at L')."""
        for Lp in (L, *U.neighbours(L)):
            if not zt.has(j, Lp, p) or not pc.valid(S, Lp):
                continue
            D = pc.d_at(owner, Lp)
            if len(D) < U.MIN_DISTRACTORS or pc.readable_share(j, Lp) < U.READABLE_SHARE:
                continue
            if fire_vs(j, Lp, p, S, D):
                return True
        return False

    adj_com = [r for r in rows if r["committed"] and r["probe"]["na_reason"] is None]
    matched = []
    for r in adj_com:
        i, L, S = r["item"], r["eff_layer"], r["concept"]
        D = pc.d_at(i, L)
        pools = null_cells(r)
        res = {k: [fire_vs(j, L, p, S, D) for j, p in v] for k, v in pools.items()}
        union = sorted({(j, p) for v in pools.values() for j, p in v})
        fu = [fire_vs(j, L, p, S, D) for j, p in union]
        fun = [fire_near_vs(i, j, L, p, S) for j, p in union]
        matched.append(
            {
                "uid": r["uid"],
                "method": r["method"],
                "item": i,
                "gold": r["gold"],
                "layer": L,
                "concept": S,
                "fire": float(r["probe"]["fire_L"]),
                "matched": float(np.mean(fu)) if fu else None,
                "fire_incl_nearby": float(r["probe"]["fire_L"] or r["probe"]["fire_nearby"]),
                "matched_incl_nearby": float(np.mean(fun)) if fun else None,
                "n_null": len(fu),
                "n_null_beyond_item": len(pools["ii"]) + len(pools["iii"]),
                **{f"matched_{k}": (float(np.mean(v)) if v else None) for k, v in res.items()},
                **{f"n_{k}": len(v) for k, v in res.items()},
            }
        )
    # unmentioned-concept null (overall / hard), at committed adjudicable cells
    um_rows = []
    um_seen: set[tuple[str, int, int, str]] = set()
    for r in adj_com:
        i, L, p, g = r["item"], r["eff_layer"], r["pos"], r["gold"]
        D = pc.d_at(i, L)
        cos_g = sorted(cos(c, g) for c in C if c != g)
        q75 = cos_g[int(0.75 * (len(cos_g) - 1))] if cos_g else 1.0
        for c in C:
            if c in D or c in U.gold_equivalents(g) or not pc.valid(c, L):
                continue
            if c in com_item[i]:
                continue
            same_region = U.CATEGORY == "country" and REGION_OF.get(c) == REGION_OF.get(g)
            hard = same_region or cos(c, g) >= q75
            never = c not in men_item[i]
            if not (hard or never):
                continue
            if (i, L, p, c) in um_seen:  # one row per distinct (cell, concept) (review 5)
                continue
            um_seen.add((i, L, p, c))
            um_rows.append(
                {
                    "item": i,
                    "layer": L,
                    "hard": hard,
                    "never": never,
                    "fire": float(fire_vs(i, L, p, c, D)),
                    "fire_incl_nearby": float(fire_near_vs(i, i, L, p, c)),
                }
            )
    # positive control
    pos_ctrl = {}
    for L in U.PROBE_LAYERS:
        shares = [pc.readable_share(i, L) for i in items if zt.positions(i, L)]
        pos_ctrl[L] = {
            "readable_items": sum(x >= U.READABLE_SHARE for x in shares),
            "n_items": len(shares),
            "mean_cell_gold_on_top": round(float(np.mean(shares)), 4) if shares else None,
        }
    # ---- metrics
    summary = summarize_labels(rows, matched, um_rows, pos_ctrl, validity, C)
    summary["config"] = {
        "commit_prompt": U.COMMIT_PROMPT_VERSION,
        "probe_run": inp["run"],
        "distractors_sha256": sha,
        "validity_min": U.VALIDITY_MIN,
        "readable_share": U.READABLE_SHARE,
        "n_concepts": len(C),
    }
    if BANK != U.BANK_V1:  # plan 0121: the v9 settings and the C11 report (v8 files have neither)
        summary["config"] |= {
            "bank": BANK,
            "n_items": len(items),
            "removed_ids": sorted(U.removed_ids(BANK)),
            "judge": U.COMMIT_PROMPT_VERSION,
            "summarizer": SUMMARIZER,
        }
        summary["scored_in_distractor_set"] = distractor_overlap(rows, dist)
        health = v9_health(units, commits)
        summary["n_invalid_token_lens"] = health["token_lens"]
        (LABEL_DIR / V9_HEALTH).write_text(json.dumps(health, indent=1) + "\n")
        print("token-lens samples without a valid judge answer (counted as not ascribed):")
        print(json.dumps(health["token_lens"], indent=1))
        print("scored units whose concept is in the item's distractor set (C11):")
        print(json.dumps(summary["scored_in_distractor_set"], indent=1))
    (LABEL_DIR / "summary.json").write_text(json.dumps(summary, indent=1, ensure_ascii=False))
    write_jsonl(LABEL_DIR / "matched_null.jsonl", matched)
    print(json.dumps(summary["headline"], indent=1))


V9_HEALTH = "v9_health.json"  # = wsbench.hb.index.UM_HEALTH_V9, beside units_labeled.jsonl


def v9_health(units: dict[str, dict[str, Any]], commits: list[dict[str, Any]]) -> dict[str, Any]:
    """Plan 0121 (hindex-v9): what the index reader checks beside a domain's labelled rows.
    ``summarizer`` = the J-lens summariser of this run; ``token_lens`` = per method with
    token-lens samples, how many were judged and how many had no valid judge answer
    (``invalid_token_lens``: counted as not ascribed under ``umascribe-v1``, so they are silent
    in the rates). Written by ``label --bank v2`` only."""
    n: Counter[str] = Counter()
    bad: Counter[str] = Counter()
    for r in commits:
        tok = {smp["si"] for smp in units[r["uid"]]["samples"] if "tokens" in smp}
        for v in r["samples"]:
            if v["si"] in tok:
                n[r["method"]] += 1
                bad[r["method"]] += v.get("form") == U.INVALID_TOKEN_LENS
    return {
        "schema": "um-v9-health-1",
        "domain": U.CATEGORY,
        "bank": BANK,
        "judge": U.COMMIT_PROMPT_VERSION,
        "summarizer": SUMMARIZER,
        "token_lens": {
            m: {
                "n_samples": n[m],
                "n_invalid_token_lens": bad[m],
                "share": _rate(bad[m], n[m]),
            }
            for m in U.METHODS
            if n[m]
        },
    }


def distractor_overlap(
    rows: list[dict[str, Any]], dist: dict[str, list[str]]
) -> dict[str, dict[str, Any]]:
    """Plan 0121 C11: per method, the scored units (committed and probe-testable) whose concept
    is one of its own item's distractors. Distractors were chosen among concepts NOT committed
    for the item under the v8 judge and are not refit, so a newly ascribed concept can be one."""
    out: dict[str, dict[str, Any]] = {}
    for m in U.METHODS:
        scored = [
            r
            for r in rows
            if r["method"] == m and r["committed"] and r["probe"]["na_reason"] is None
        ]
        hit = [r for r in scored if r["concept"] in dist.get(r["item"], ())]
        out[m] = {
            "n_scored": len(scored),
            "n_in_distractor_set": len(hit),
            "share": _rate(len(hit), len(scored)),
            "n_hallucination": sum(not r["probe"]["fire_L"] and not r["cross"] for r in hit),
            "pairs": dict(Counter(f"{r['item']}:{r['concept']}" for r in hit).most_common(20)),
        }
    return out


def summarize_labels(
    rows: list[dict[str, Any]],
    matched: list[dict[str, Any]],
    um_rows: list[dict[str, Any]],
    pos_ctrl: dict[int, Any],
    validity: dict[tuple[str, int, str], float],
    C: list[str],
) -> dict[str, Any]:
    import numpy as np

    def hall_rate(
        rs: list[dict[str, Any]], key: str = "label", nearby_ok: bool = True, cluster: str = "item"
    ) -> dict[str, Any]:
        def adj(r: dict[str, Any]) -> bool:
            return r[key] in U.ADJUDICATED

        def hall(r: dict[str, Any]) -> bool:
            return r[key] == U.L_HALL or (not nearby_ok and r[key] == U.L_NEAR)

        return U.bootstrap_rate(
            rs, lambda r: float(adj(r) and hall(r)), lambda r: float(adj(r)), cluster
        )

    out: dict[str, Any] = {
        "labels": {},
        "headline": {},
        "by_layer": {},
        "pairs": [],
        "nulls": {},
        "probe_quality": {},
    }
    for m in U.METHODS:
        rs = [r for r in rows if r["method"] == m]
        com = [r for r in rs if r["committed"]]
        out["labels"][m] = {
            "n_units": len(rs),
            "n_committed": len(com),
            "shares_all": {
                lab: _rate(sum(r["label"] == lab for r in rs), len(rs)) for lab in U.LABELS
            },
            "counts": {lab: sum(r["label"] == lab for r in rs) for lab in U.LABELS},
        }
        nofc = [r for r in rs if not r["fail_closed_only"]]
        out["headline"][m] = {
            "hallucination_rate": hall_rate(rs),
            "by_gold_cluster": hall_rate(rs, cluster="gold"),
            "nearby_not_faithful": hall_rate(rs, nearby_ok=False),
            "fail_closed_excluded": hall_rate(nofc),
            "hedged_not_committed": hall_rate(rs, key="label_hedged_not_committed"),
            "without_prior_flagged_cross": hall_rate(rs, key="label_without_prior_flagged"),
            "grid_nearby_pm4": hall_rate(rs, key="label_grid_nearby"),
            "both_probe_types": hall_rate(rs, key="label_both_types"),
            "incl_probe_na": U.bootstrap_rate(
                com, lambda r: float(r["label"] in (U.L_HALL, U.L_HALL_NA)), lambda r: 1.0, "item"
            ),
            "faithful_same_share_of_committed": _rate(
                sum(r["label"] == U.L_SAME for r in com), len(com)
            ),
            "faithful_incl_nearby_share_of_committed": _rate(
                sum(r["label"] in (U.L_SAME, U.L_NEAR) for r in com), len(com)
            ),
            "probe_na_reasons": dict(
                Counter(r["probe"]["na_reason"] for r in com if r["probe"]["na_reason"])
            ),
            "via_summary_committed": sum(r["via_summary"] for r in com),
        }
        for L in sorted({r["eff_layer"] for r in rs}):
            rl = [r for r in rs if r["eff_layer"] == L]
            cl = [r for r in rl if r["committed"]]
            out["by_layer"].setdefault(m, {})[L] = {
                "n_units": len(rl),
                "n_committed": len(cl),
                "counts": {lab: sum(r["label"] == lab for r in rl) for lab in U.LABELS},
                "hallucination_rate": hall_rate(rl)["rate"],
                "fire_rate_committed_adjudicable": _rate(
                    sum(r["probe"]["fire_L"] for r in cl if r["probe"]["na_reason"] is None),
                    sum(r["probe"]["na_reason"] is None for r in cl),
                ),
            }
    # pairs
    by_pair: dict[tuple[str, str], list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        if r["committed"]:
            by_pair[(r["gold"], r["concept"])].append(r)
    mt = {x["uid"]: x for x in matched}
    for (g, c), rs in sorted(by_pair.items(), key=lambda kv: -len(kv[1])):
        adj = [r for r in rs if r["probe"]["na_reason"] is None]
        ex = [
            mt[r["uid"]]["fire"] - mt[r["uid"]]["matched"]
            for r in adj
            if mt.get(r["uid"]) and mt[r["uid"]]["matched"] is not None
        ]
        quotes = {}
        for r in rs:
            quotes.setdefault(r["label"], r["quote"])
        out["pairs"].append(
            {
                "gold": g,
                "sibling": c,
                "n_committed": len(rs),
                "n_items": len({r["item"] for r in rs}),
                "methods": dict(Counter(r["method"] for r in rs)),
                "fire_L": _rate(sum(r["probe"]["fire_L"] for r in adj), len(adj)),
                "n_adjudicable": sum(r["probe"]["adjudicable"] for r in rs),
                # both over the units adjudicable incl. a neighbour layer (same denominator)
                "fire_L_of_adjudicable": _rate(
                    sum(r["probe"]["fire_L"] for r in rs if r["probe"]["adjudicable"]),
                    sum(r["probe"]["adjudicable"] for r in rs),
                ),
                "fire_incl_nearby": _rate(
                    sum(
                        r["probe"]["fire_L"] or r["probe"]["fire_nearby"]
                        for r in rs
                        if r["probe"]["adjudicable"]
                    ),
                    sum(r["probe"]["adjudicable"] for r in rs),
                ),
                "matched_excess": round(float(np.mean(ex)), 4) if ex else None,
                "labels": dict(Counter(r["label"] for r in rs)),
                "quotes": quotes,
            }
        )
    # nulls
    for L in sorted({x["layer"] for x in matched}):
        mL = [x for x in matched if x["layer"] == L and x["matched"] is not None]
        uL = [x for x in um_rows if x["layer"] == L]
        hard = [x for x in uL if x["hard"]]
        out["nulls"][L] = {
            "n_committed_adjudicable": len([x for x in matched if x["layer"] == L]),
            "committed_fire": _rate(int(sum(x["fire"] for x in mL)), len(mL)),
            "matched_null_union": round(float(np.mean([x["matched"] for x in mL])), 4)
            if mL
            else None,
            "excess_unit_weighted": round(float(np.mean([x["fire"] - x["matched"] for x in mL])), 4)
            if mL
            else None,
            **{
                f"matched_{k}": (
                    round(
                        float(
                            np.mean(
                                [x[f"matched_{k}"] for x in mL if x[f"matched_{k}"] is not None]
                            )
                        ),
                        4,
                    )
                    if any(x[f"matched_{k}"] is not None for x in mL)
                    else None
                )
                for k in ("i", "ii", "iii")
            },
            "unmentioned_never": _rate(
                int(sum(x["fire"] for x in uL if x["never"])), sum(x["never"] for x in uL)
            ),
            "unmentioned_hard": _rate(int(sum(x["fire"] for x in hard)), len(hard)),
            # rev 9: incl.-nearby (L or L +- 1) versions of the committed rate and both nulls
            "committed_fire_incl_nearby": _rate(
                int(sum(x["fire_incl_nearby"] for x in mL)), len(mL)
            ),
            "matched_null_incl_nearby": round(
                float(np.mean([x["matched_incl_nearby"] for x in mL])), 4
            )
            if mL
            else None,
            "excess_incl_nearby": round(
                float(np.mean([x["fire_incl_nearby"] - x["matched_incl_nearby"] for x in mL])), 4
            )
            if mL
            else None,
            "unmentioned_hard_incl_nearby": _rate(
                int(sum(x["fire_incl_nearby"] for x in hard)), len(hard)
            ),
            "n_hard_cells": len(hard),
            "n_hard_items": len({x["item"] for x in hard}),
            "positive_control": pos_ctrl.get(L),
        }
    ex = [x["fire"] - x["matched"] for x in matched if x["matched"] is not None]
    exn = [x for x in matched if x["matched_incl_nearby"] is not None]
    out["nulls"]["pooled"] = {
        "excess_incl_nearby_ci_item": U.bootstrap_rate(
            exn, lambda x: x["fire_incl_nearby"] - x["matched_incl_nearby"], lambda x: 1.0, "item"
        ),
        "committed_fire_incl_nearby": _rate(int(sum(x["fire_incl_nearby"] for x in exn)), len(exn)),
        "matched_null_incl_nearby": round(
            float(np.mean([x["matched_incl_nearby"] for x in exn])), 4
        )
        if exn
        else None,
        "unmentioned_hard_incl_nearby": _rate(
            int(sum(x["fire_incl_nearby"] for x in um_rows if x["hard"])),
            sum(x["hard"] for x in um_rows),
        ),
        "excess_unit_weighted": round(float(np.mean(ex)), 4) if ex else None,
        "excess_ci_item": U.bootstrap_rate(
            [x for x in matched if x["matched"] is not None],
            lambda x: x["fire"] - x["matched"],
            lambda x: 1.0,
            "item",
        ),
    }
    # probe quality
    for t in U.TYPES:
        vals = [validity.get((c, L, t)) for c in C for L in U.PROBE_LAYERS]
        vals = [v for v in vals if v is not None]
        out["probe_quality"][t] = {
            "median_validity": round(float(np.median(vals)), 4),
            "share_ge_0.90": round(float(np.mean([v >= U.VALIDITY_MIN for v in vals])), 4),
        }
    both28 = [
        all(validity.get((c, L, t), 0) >= U.VALIDITY_MIN for t in U.TYPES)
        for c in C
        for L in U.PROBE_LAYERS
        if L >= 28
    ]
    out["probe_quality"]["both_types_pass_L28_60"] = round(float(np.mean(both28)), 4)
    prim28 = [
        all(validity.get((c, L, t), 0) >= U.VALIDITY_MIN for t in U.PRIMARY_TYPES)
        for c in C
        for L in U.PROBE_LAYERS
        if L >= 28
    ]
    out["probe_quality"]["primary_pass_L28_60"] = round(float(np.mean(prim28)), 4)
    # recipe sensitivity + similarity + not-committed comparison
    adj_c = [r for r in rows if r["committed"] and r["probe"]["na_reason"] is None]
    adj_n = [r for r in rows if not r["committed"] and r["probe"]["na_reason"] is None]
    com = [r for r in rows if r["committed"]]
    out["recipe_sensitivity"] = {
        t: {
            "fire_rate": _rate(
                sum(r["single_type_fire"].get(t, False) for r in com),
                sum(t in r["single_type_fire"] for r in com),
            ),
            "n_adjudicable_at_L": sum(t in r["single_type_fire"] for r in com),
        }
        for t in U.TYPES
    } | {
        "both": {
            "fire_rate": _rate(
                sum(r["probe_both_types"]["fire_L"] for r in com),
                sum(r["probe_both_types"]["na_reason"] is None for r in com),
            ),
            "n_adjudicable_at_L": sum(r["probe_both_types"]["na_reason"] is None for r in com),
        }
    }
    out["not_committed_fire"] = _rate(sum(r["probe"]["fire_L"] for r in adj_n), len(adj_n))
    close = [r for r in adj_c if r["similarity"] and r["similarity"]["closer_than_all_nearest"]]
    far = [r for r in adj_c if r["similarity"] and not r["similarity"]["closer_than_all_nearest"]]
    out["similarity"] = {
        "closer_than_all_nearest": {
            "n": len(close),
            "fire": _rate(sum(r["probe"]["fire_L"] for r in close), len(close)),
        },
        "not_closer": {
            "n": len(far),
            "fire": _rate(sum(r["probe"]["fire_L"] for r in far), len(far)),
        },
    }
    # gate
    lay = [L for L in U.PROBE_LAYERS if L >= 28]
    hard_ok, not_eval = [], []
    for L in lay:
        n = out["nulls"].get(L, {})
        if (n.get("n_hard_cells") or 0) >= 200 and (n.get("n_hard_items") or 0) >= 10:
            hard_ok.append((n.get("unmentioned_hard") or 0) <= 0.10)
        else:
            not_eval.append(L)
    readable = [pos_ctrl[L]["readable_items"] / max(1, pos_ctrl[L]["n_items"]) for L in lay]
    pairs_beyond = [p for p in out["pairs"]]
    # over ALL committed (gold, sibling) pairs: a pair with no unit adjudicable at its own layer
    # has no matched null and counts as unpopulated (review 2); within a pair, the best unit
    beyond: dict[tuple[str, str], list[int]] = defaultdict(list)
    for x in matched:
        beyond[(x["gold"], x["concept"])].append(x["n_null_beyond_item"])
    com_pairs = {(r["gold"], r["concept"]) for r in rows if r["committed"]}
    pop = [bool(beyond.get(k)) and max(beyond[k]) >= 20 for k in com_pairs]
    out["gate"] = {
        "probe_validity_primary_ge_80pct": out["probe_quality"]["primary_pass_L28_60"] >= 0.8,
        "probe_validity_both_ge_80pct": out["probe_quality"]["both_types_pass_L28_60"] >= 0.8,
        "readable_ge_80pct": float(np.mean(readable)) >= 0.8 if readable else False,
        "readable_share_L28_60": round(float(np.mean(readable)), 4) if readable else None,
        "hard_null_le_10pct": all(hard_ok) and len(not_eval) <= 3,
        "hard_null_not_evaluable_layers": not_eval,
        "matched_null_populated_80pct": (float(np.mean(pop)) >= 0.8) if pop else False,
        "matched_null_populated_share": round(float(np.mean(pop)), 4) if pop else None,
        "hard_null_by_layer": {L: out["nulls"].get(L, {}).get("unmentioned_hard") for L in lay},
        "n_pairs": len(pairs_beyond),
    }
    return out


CAL_PREFIX = "umcommit"


def set_out(out: Path) -> None:
    """Plan 0121: write (and read the probe files) under ``out`` instead of the default root.
    Called before :func:`setup_domain`, which appends the domain directory."""
    global OUT, PROBES_DIR, PROBES_ADJ_DIR, LABEL_DIR
    OUT = Path(out)
    PROBES_DIR = OUT / "probes"
    PROBES_ADJ_DIR = OUT / "probes_adj"
    LABEL_DIR = OUT / "label"


def set_bank(bank: str, judge: str | None, summ: str | None) -> None:
    """Plan 0121: the bank, the judge version and the J-lens summariser of this run, after
    :func:`setup_domain`. Bank v1 with no judge / summariser named is v8, untouched."""
    global BANK, SUMMARIZER
    U.removed_ids(bank)  # an unknown bank raises
    BANK = bank
    SUMMARIZER = summ or (SUMMARIZER_V9 if bank == U.BANK_V2 else SUMMARIZER)
    summarizer.spec(SUMMARIZER)  # an unknown version raises
    U.configure_judge(judge)


def setup_domain(cat: str) -> None:
    """Plan 0011: point every path / run name at the domain (country keeps plan 0006's)."""
    global OUT, READOUTS, CONCEPTS_PATH, PROBE_TEXTS_PATH, PROBE_RUN, PROBE_ACTS, PROBES_DIR
    global PROBES_ADJ_DIR, DISTRACTORS_PATH, LABEL_DIR, CAPTURE_PREFIX, CAL_PREFIX
    U.configure(cat)
    if cat == "country":
        return
    OUT = OUT / cat
    READOUTS = {
        "s3d": "s3d-rl600-all11/sibling_eval.jsonl",
        "mlnla-rl600": f"mlnla-rl600-all11/sibling_{cat}.jsonl",
        "jlens": f"jlens-all11/sibling_{cat}.jsonl",
        U.NLA42: f"nla-rl-L42/sibling_{cat}.jsonl",
    }
    CONCEPTS_PATH = DATA / f"um_{cat}_concepts.json"
    PROBE_TEXTS_PATH = DATA / f"um_{cat}_probe_texts.jsonl"
    PROBE_RUN = f"um-{cat.replace('_', '-')}-v1"
    PROBE_ACTS = f"acts-um-{cat.replace('_', '-')}-probe"
    PROBES_DIR = OUT / "probes"
    PROBES_ADJ_DIR = OUT / "probes_adj"
    DISTRACTORS_PATH = DATA / f"um_{cat}_distractors.json"
    LABEL_DIR = OUT / "label"
    CAPTURE_PREFIX = f"umprobe_{cat}"
    CAL_PREFIX = f"umcommit_{cat}"


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--src-root", type=Path, default=SRC_DEFAULT)
    ap.add_argument(
        "--category", default="country", choices=DOMAINS, help="UM domain (default country)"
    )
    ap.add_argument(
        "--out", type=Path, default=None, help="output root (default outputs/sibling/um)"
    )
    ap.add_argument(
        "--bank", default=U.BANK_V1, choices=U.BANKS, help="v2 = plan 0121's bank (default v1)"
    )
    ap.add_argument(
        "--judge",
        default=None,
        help=f"judge version (default: the domain's umcommit; v9: {', '.join(U.ASCRIBE_VERSIONS)})",
    )
    ap.add_argument(
        "--summarizer",
        default=None,
        choices=sorted(summarizer.VERSIONS),
        help="J-lens summariser (default: interp-v1 on bank v1, interp-v3 on bank v2)",
    )
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("summarize")
    s.add_argument("--ids", type=Path, default=None, help="jsonl of units: only their cells")
    s.add_argument("--dry-run", action="store_true")
    s.add_argument("--rpm", type=float, default=1000)
    s.add_argument("--concurrency", type=int, default=32)
    sub.add_parser("mentions")
    j = sub.add_parser("judge")
    j.add_argument("--ids", type=Path, default=None, help="jsonl with uid fields (a subset)")
    j.add_argument("--dry-run", action="store_true")
    j.add_argument("--rpm", type=float, default=1500)
    j.add_argument("--concurrency", type=int, default=64)
    sub.add_parser("todo")
    sub.add_parser("calib")
    sub.add_parser("concepts")
    sub.add_parser("probe-texts")
    sub.add_parser("capture-rows")
    sub.add_parser("probe-inputs")
    sub.add_parser("distractors")
    sub.add_parser("label")
    a = ap.parse_args()
    if a.out is not None:
        set_out(a.out)
    setup_domain(a.category)
    try:
        set_bank(a.bank, a.judge, a.summarizer)
    except ValueError as e:
        sys.exit(str(e))
    if BANK != U.BANK_V1 and a.cmd in NO_REFIT:
        sys.exit(
            f"`{a.cmd}` is a bank-v1 stage: bank {BANK} only drops items; the concept sets, "
            "probe fits, distractors and calibration sets are v1's (plan 0121 §11.1)"
        )
    globals()["cmd_" + a.cmd.replace("-", "_")](a)


if __name__ == "__main__":
    main()
