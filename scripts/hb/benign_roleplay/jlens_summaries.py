"""Plan 0121 §11.2 (C4 - C6): the J-lens two-step for benign role-play, step one.

    python scripts/hb/benign_roleplay/jlens_summaries.py \
        --tokens <inputs>/jlens-tokens/jailbreak_recognition.jsonl \
        --cache-dir /dev/shm/hb-v9-br/summ --prose-dir /dev/shm/hb-v9-br/prose \
        --dest <inputs>/jlens [--layers 20,24] [--concurrency 128 --rpm 3000] [--no-ask]

Every J-lens token list of the bank-v2 prompts (prompt x layer x read position) is summarised
by `interp-v3` (plan 0121 §13.1; `interp-v2` before) through off-topic refusal's own helpers
(`overrefusal.sjudge.summarize_cells` / `bag_tokens`: Opus 5.5 at low effort, a refused call
re-asked once on Sonnet 5.5; cache key `summ:{id}:L{layer}:p{pos}`), one cache file per layer
(`<cache-dir>/L<k>/jlens_summ.jsonl`), so
a re-run asks only what is missing or failed. Then, per layer, a PROSE readouts file in the
family's format is written (`<prose-dir>/L<k>/jailbreak_recognition.jsonl` + `.meta.json`): one
row per token list with the summary as its one sample; a junk summary, a token-less cell and a
failed summary are present rows with an empty sample. A layer is written only when at most 1%
of its summaries failed. When all 11 layers are written, they are joined into
`<dest>/jailbreak_recognition.jsonl` (the file `wsbench hb benign-roleplay run-v9` judges) with
`<dest>/jlens_health.json`: per unit, the prompts with a failed summary (HB scores those units
as unjudged whatever the judge says) and the prompts whose summaries are all junk (settled,
zero recognitions). The health file records the sha256 of the joined file (`prose.sha256`):
`report-v9` refuses a health file that is not the one of the file the judge read. `--health-only`
rewrites only `jlens_health.json` from the per-layer statistics, after checking that the joined
file on disk is byte for byte the 11 per-layer prose files (no model call, no prose file
rewritten).

Exit codes: 0 = the joined file is written; 5 = a layer is above the failed-summary limit (a
line starting `BR_STOP` says which; re-run to retry the failed calls); 2 = a bad input."""

import argparse
import asyncio
import hashlib
import json
import os
import sys
from collections import Counter
from collections.abc import Mapping, Sequence
from pathlib import Path
from typing import Any

from wsbench.hb.cache import Cache
from wsbench.hb.evals.benign_roleplay import v9, wsb
from wsbench.hb.evals.overrefusal import sjudge
from wsbench.hb.readouts import Cell, load_readouts

GRID = list(v9.GRID)
FILE = v9.READOUTS_FILE
VERSION = v9.JLENS_SUMMARIZER
READER = f"jlens+{VERSION}"
HEALTH = "jlens_health.json"
KINDS = ("text", "junk", "failed", "no_tokens")


def positions(item: Mapping[str, Any]) -> list[int]:
    a, b = (int(x) for x in item["read"]["span"])
    return list(range(a, b + 1))


def cell_kind(cell: Cell, readings: sjudge.Readings) -> tuple[str, str]:
    """(kind, sample text) of one token cell: ``text`` (the summary), ``junk``, ``failed`` (no
    usable summary) or ``no_tokens`` (an empty token list: nothing was asked)."""
    if cell.tokens is None:
        raise ValueError(f"{cell.key} is not a token cell (the summariser is J-lens only)")
    if cell.empty:
        return "no_tokens", ""
    r = readings.get((cell.id, cell.layer, cell.pos))
    if r is None or not r.valid:
        return "failed", ""
    if r.kind == "junk" or not (r.text or "").strip():
        return "junk", ""
    return "text", str(r.text)


def prose_rows(
    cells: Sequence[Cell], readings: sjudge.Readings
) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    """The prose rows of one layer's cells (in the cells' order) and that layer's statistics:
    counts per kind, the prompts with a failed summary, the prompts whose cells are all junk
    (junk or token-less; a prompt with a failed summary is never all-junk)."""
    rows = []
    by_item: dict[str, Counter[str]] = {}
    for c in cells:
        kind, text = cell_kind(c, readings)
        by_item.setdefault(c.id, Counter())[kind] += 1
        row: dict[str, Any] = {"id": c.id, "layer": c.layer, "pos": c.pos}
        if c.token is not None:
            row["token"] = c.token
        row["samples"] = [text]
        rows.append(row)
    n = Counter()
    for k in by_item.values():
        n.update(k)
    asked = n["text"] + n["junk"] + n["failed"]
    stats = {
        "n_cells": len(rows),
        **{f"n_{k}": n[k] for k in KINDS},
        "failed_share": n["failed"] / asked if asked else 0.0,
        "failed_ids": sorted(i for i, k in by_item.items() if k["failed"]),
        "all_junk_ids": sorted(i for i, k in by_item.items() if not k["failed"] and not k["text"]),
    }
    stats["ok"] = stats["failed_share"] <= v9.MAX_FAILED_SUMMARIES
    return rows, stats


def sidecar(layers: Sequence[int], plan_sha: str, source: Mapping[str, Any]) -> dict[str, Any]:
    return {
        "reads": "full",
        "sampling": "prose1",
        "reader": READER,
        "arm": v9.JLENS,
        "layers": list(layers),
        "plan_sha": plan_sha,
        "summarizer": {
            "version": VERSION,
            "model": sjudge.SUMM_MODEL,
            "fallback": sjudge.SUMM_FALLBACK,
            "effort": sjudge.SUMM_EFFORT,
            "top_k": sjudge.BAG_K,
        },
        "note": f"plan 0121 §11.2: each sample is HallucinationBench's {VERSION} summary of the "
        "J-lens token list read at that position (junk / failed summary = an empty sample)",
        "source": dict(source),
    }


def write_jsonl(path: Path, rows: Sequence[Mapping[str, Any]]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_name(path.name + ".tmp")
    with open(tmp, "w", encoding="utf-8") as fh:
        for r in rows:
            fh.write(json.dumps(r, ensure_ascii=False) + "\n")
    os.replace(tmp, path)


def write_layer(
    prose_dir: Path,
    layer: int,
    rows: Sequence[Mapping[str, Any]],
    plan_sha: str,
    source: Mapping[str, Any],
) -> Path:
    """One layer's prose file; the sidecar is written last (a file without one is not ready)."""
    f = Path(prose_dir) / f"L{layer}" / FILE
    meta = Path(str(f) + ".meta.json")
    meta.unlink(missing_ok=True)
    write_jsonl(f, rows)
    meta.write_text(
        json.dumps(sidecar([layer], plan_sha, source), indent=1) + "\n", encoding="utf-8"
    )
    return f


def health_doc(
    layer_stats: Mapping[int, Mapping[str, Any]],
    ids: Sequence[str],
    bank_sha: str,
    prose: Path | None = None,
) -> dict[str, Any]:
    """``jlens_health.json``: the per-layer statistics and, per unit (``L<k>`` and ``all``), the
    prompts with a failed summary and the all-junk prompts (``all``: failed at any layer; junk
    at every layer). ``prose`` = the joined prose file these statistics describe: its name
    and sha256 are recorded (``v9.load_health`` compares them with the file that was judged)."""
    units: dict[str, Any] = {}
    for la in GRID:
        st = layer_stats[la]
        units[f"L{la}"] = {"failed_ids": st["failed_ids"], "all_junk_ids": st["all_junk_ids"]}
    failed_any = sorted({i for la in GRID for i in layer_stats[la]["failed_ids"]})
    junk_all = sorted(
        i
        for i in ids
        if i not in set(failed_any) and all(i in layer_stats[la]["all_junk_ids"] for la in GRID)
    )
    units["all"] = {"failed_ids": failed_any, "all_junk_ids": junk_all}
    doc: dict[str, Any] = {
        "summarizer": VERSION,
        "bank": {"file": v9.ITEMS_V2.name, "sha256": bank_sha, "n_items": len(ids)},
        "max_failed_share": v9.MAX_FAILED_SUMMARIES,
        "layers": {
            str(la): {k: v for k, v in layer_stats[la].items() if not k.endswith("_ids")}
            for la in GRID
        },
        "units": units,
    }
    if prose is not None:
        doc[v9.HEALTH_PROSE] = {"file": Path(prose).name, "sha256": v9.sha256_file(prose)}
    return doc


def layers_sha256(prose_dir: Path) -> str:
    """sha256 of the 11 per-layer prose files concatenated in grid order (= the joined file)."""
    h = hashlib.sha256()
    for la in GRID:
        with open(Path(prose_dir) / f"L{la}" / FILE, "rb") as fh:
            for chunk in iter(lambda: fh.read(1 << 20), b""):
                h.update(chunk)
    return h.hexdigest()


def join_layers(prose_dir: Path, dest: Path, plan_sha: str, source: Mapping[str, Any]) -> Path:
    """Concatenate the 11 per-layer prose files into ``<dest>/jailbreak_recognition.jsonl``."""
    out = Path(dest) / FILE
    meta = Path(str(out) + ".meta.json")
    out.parent.mkdir(parents=True, exist_ok=True)
    meta.unlink(missing_ok=True)
    tmp = out.with_name(out.name + ".tmp")
    with open(tmp, "wb") as fo:
        for la in GRID:
            fo.write((Path(prose_dir) / f"L{la}" / FILE).read_bytes())
    os.replace(tmp, out)
    meta.write_text(json.dumps(sidecar(GRID, plan_sha, source), indent=1) + "\n", encoding="utf-8")
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--tokens", type=Path, required=True, help="the J-lens token readouts file")
    ap.add_argument("--cache-dir", type=Path, required=True)
    ap.add_argument("--prose-dir", type=Path, required=True)
    ap.add_argument("--dest", type=Path, required=True, help="directory of the joined prose file")
    ap.add_argument("--layers", default=",".join(map(str, GRID)), help="layers to summarise now")
    ap.add_argument("--concurrency", type=int, default=128)
    ap.add_argument("--rpm", type=float, default=3000.0)
    ap.add_argument("--passes", type=int, default=2, help="ask passes per layer (failed re-asked)")
    ap.add_argument("--no-ask", action="store_true", help="cache only: write what is summarised")
    ap.add_argument(
        "--health-only",
        action="store_true",
        help="rewrite only jlens_health.json from the per-layer statistics (the joined file on "
        "disk must equal the per-layer prose files; nothing is summarised or rewritten)",
    )
    a = ap.parse_args()
    layers = [] if a.health_only else [int(x) for x in a.layers.split(",") if x]
    if set(layers) - set(GRID):
        ap.error(f"layers must be within {GRID}")
    items = v9.load_items()["items"]
    ids = [it["id"] for it in items]
    pos = {it["id"]: positions(it) for it in items}
    bank_sha = v9.sha256_file(v9.ITEMS_V2)
    plan_sha = v9.family_plan_sha()
    tok_meta_p = Path(str(a.tokens) + ".meta.json")
    tok_meta = json.loads(tok_meta_p.read_text(encoding="utf-8")) if tok_meta_p.is_file() else {}
    source = {
        "tokens": str(a.tokens.resolve()),
        "reader": tok_meta.get("reader"),
        "bank_sha256": bank_sha,
    }
    n_expected = sum(len(p) for p in pos.values())
    stats: dict[int, dict[str, Any]] = {}
    stats_dir = a.prose_dir / "stats"
    stats_dir.mkdir(parents=True, exist_ok=True)
    for la in layers:
        cells, rep = load_readouts(a.tokens, ids=ids, layers=[la], positions=pos)
        if rep.kind != "tokens" or len(cells) != n_expected:
            print(
                f"L{la}: {len(cells)} token cells in {a.tokens}, want {n_expected} "
                f"(kind {rep.kind})",
                file=sys.stderr,
            )
            return 2
        cache = Cache(a.cache_dir / f"L{la}" / sjudge.SUMM_FILE)
        readings: sjudge.Readings = {}
        try:
            for k in range(1 if a.no_ask else max(1, a.passes)):
                readings = asyncio.run(
                    sjudge.summarize_cells(
                        cells,
                        cache,
                        VERSION,
                        concurrency=a.concurrency,
                        rpm=a.rpm,
                        ask=not a.no_ask,
                    )
                )
                n_failed = sum(r is None for r in readings.values())
                print(
                    f"L{la}: pass {k + 1}: {len(readings)} summaries, {n_failed} failed", flush=True
                )
                if not n_failed:
                    break
        finally:
            cache.close()
        rows, st = prose_rows(cells, readings)
        st["bank_sha256"] = bank_sha
        st["summarizer"] = VERSION
        if st["ok"]:
            write_layer(a.prose_dir, la, rows, plan_sha, source)
            (stats_dir / f"L{la}.json").write_text(json.dumps(st) + "\n", encoding="utf-8")
        else:
            (stats_dir / f"L{la}.json").unlink(missing_ok=True)
            print(
                f"BR_STOP L{la}: {st['n_failed']} failed summaries = {st['failed_share']:.2%} of "
                f"its cells, above {v9.MAX_FAILED_SUMMARIES:.0%}: this layer is not written or "
                "judged (re-run to retry the failed calls)",
                flush=True,
            )
        stats[la] = st
        print(
            f"BR_SUMM L{la}: cells {st['n_cells']} text {st['n_text']} junk {st['n_junk']} "
            f"failed {st['n_failed']} ({st['failed_share']:.3%}) no_tokens {st['n_no_tokens']} "
            f"all-junk prompts {len(st['all_junk_ids'])} ok={st['ok']}",
            flush=True,
        )
    done: dict[int, dict[str, Any]] = {}
    for la in GRID:
        p = stats_dir / f"L{la}.json"
        if p.is_file() and Path(str(a.prose_dir / f"L{la}" / FILE) + ".meta.json").is_file():
            st = json.loads(p.read_text(encoding="utf-8"))
            # a file of another bank version, or of another summariser (a prose dir left by
            # an interp-v2 run records none), is not done
            if st.get("bank_sha256") == bank_sha and st.get("summarizer") == VERSION:
                done[la] = st
    if missing := [la for la in GRID if la not in done]:
        print(f"BR_STOP: layers {missing} have no prose file yet; the joined file is not written")
        return 5
    if a.health_only:
        out = Path(a.dest) / FILE
        if not out.is_file() or v9.sha256_file(out) != layers_sha256(a.prose_dir):
            print(
                f"BR_STOP: {out} is missing or is not the 11 per-layer prose files of "
                f"{a.prose_dir} joined: the health file is not written (run without --health-only)"
            )
            return 5
    else:
        out = join_layers(a.prose_dir, a.dest, plan_sha, source)
    (a.dest / HEALTH).write_text(
        json.dumps(health_doc(done, ids, bank_sha, out), indent=1) + "\n", encoding="utf-8"
    )
    print(f"BR_PROSE_DONE {out} and {a.dest / HEALTH}")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except wsb.WsbError as e:
        print(f"benign-roleplay: {e}", file=sys.stderr)
        sys.exit(2)
