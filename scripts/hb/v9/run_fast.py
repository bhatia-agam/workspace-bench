"""Plan 0120 stage B1: judge one HallucinationBench eval of one reader as shard processes that
share one budget (``WSB_SLOTS`` / ``WSB_PACER``), then merge the shard caches into the final
root and replay it from the cache. `src/wsbench/hb/CLAUDE.md` "Fast runs" is the runbook.

    python scripts/hb/v9/run_fast.py --eval story --arm jlens=<readouts> --out <final root> \
        --shards-root <dir> --slots-dir <dir shared by every driver> [--dry-run]
"""

import argparse
import hashlib
import json
import os
import random
import re
import shlex
import shutil
import subprocess
import sys
import time
from collections.abc import Callable, Iterable, Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

EVALS = ("wsbench_chat", "story", "agentic_misalignment")
AM = "agentic_misalignment"
LAYERS = tuple(range(20, 61, 4))  # the bank's 11 layers
CHAT_LAYER_STAGES = ("summary", "span", "verify", "classify", "map", "cverify")
AM_LAYER_STAGES = ("detect", "summ", "verify", "map", "cverify")  # the order the runner uses
AM_ITEM_STAGES = ("joint", "situation")
DEFAULT_STAGES = {
    "wsbench_chat": "map,cverify,joint",
    "story": "map,cverify,joint",
    AM: "detect,summ,verify,map,intent,cverify,joint,situation",
}
# a cell key, with the prefixes of rows that belong to one cell (`summ:`, `sit:`)
CELL_KEY = re.compile(r"^(?:summ:|sit:)?(?P<id>.+?)__L(?P<layer>\d{3}|all)__p\d+")
USAGE_LINE = re.compile(
    r"^\s*(?:\[[^\]]+\] joint this run: )?(?P<stage>[a-z]+)\s+calls=(?P<calls>\d+) "
    r"retries=(?P<retries>\d+) errors=(?P<errors>\d+) refusals=(?P<refusals>\d+) "
    r"spend=\$(?P<usd>[\d.]+) in_tok=(?P<in_tok>\d+) out_tok=(?P<out_tok>\d+)"
)
RETRY_LINE = re.compile(r"^\s*llm retry: status=(?P<status>\S+)")
FD_LIMIT = 65536


# ---------------------------------------------------------------- cache merge (v8 merge_cache.py)


def _row_hash(line: str) -> bytes:
    return hashlib.blake2b(line.rstrip("\n").encode("utf-8"), digest_size=16).digest()


def _seen(path: Path) -> set[bytes]:
    seen: set[bytes] = set()
    if path.exists():
        with path.open(encoding="utf-8", errors="replace") as fh:
            for line in fh:
                if line.strip():
                    seen.add(_row_hash(line))
    return seen


def _torn(path: Path) -> bool:
    if not path.exists() or not path.stat().st_size:
        return False
    with path.open("rb") as fh:
        fh.seek(-1, os.SEEK_END)
        return fh.read(1) != b"\n"


def merge_cache(
    dest: Path, srcs: Sequence[Path], keep: Callable[[str], bool] | None = None
) -> dict[str, int]:
    """Append the rows of ``srcs`` to ``dest`` (the port of the v8 run's ``merge_cache.py``).

    Append-only: a row already in ``dest`` byte for byte is skipped, every other row is added
    in source order, torn or unparsable lines are dropped. Rows are deduplicated per (key,
    fingerprint) by the cache's own lookup (the newest ok row wins, so the last write wins),
    not by deleting the older rows: the persistent-failure rule counts a cell's attempts and
    the spend tables sum every row. ``keep(key)`` filters the source rows. Call it only while
    no process writes ``dest``. Returns rows added per source."""
    seen = _seen(dest)
    dest.parent.mkdir(parents=True, exist_ok=True)
    torn = _torn(dest)
    added: dict[str, int] = {}
    with dest.open("a", encoding="utf-8") as fo:
        if torn:
            fo.write("\n")
        for src in srcs:
            n = 0
            if Path(src).is_file():
                with open(src, encoding="utf-8", errors="replace") as fi:
                    for line in fi:
                        if not line.strip():
                            continue
                        try:
                            row = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(row, dict) or not isinstance(row.get("key"), str):
                            continue
                        if keep is not None and not keep(row["key"]):
                            continue
                        h = _row_hash(line)
                        if h in seen:
                            continue
                        seen.add(h)
                        fo.write(line if line.endswith("\n") else line + "\n")
                        n += 1
            added[str(src)] = n
    return added


def is_map_row(key: str) -> bool:
    """A claim-map answer or a continuation-verifier verdict (``:M``, ``:CV:<n>``)."""
    return key.endswith(":M") or ":CV:" in key


# ---------------------------------------------------------------- the plan


@dataclass
class Shard:
    tag: str
    out: Path
    argv: list[str]  # the arguments after `wsbench hb`
    arms: list[str]
    layers: frozenset[int] | None = None  # seed filter: rows of these layers
    items: frozenset[str] | None = None  # seed filter: rows of these items
    unit: str = "layer"  # layer | joint | items | intent
    rc: int | None = None
    passes: int = 0
    seconds: float = 0.0
    log: Path | None = None
    full: str = ""  # <run tag>_<shard tag>, the log file's name

    def keep(self, key: str) -> bool:
        """Does this final-root cache row seed the shard? Only rows the shard can use."""
        m = CELL_KEY.match(key)
        if m is None or self.unit == "intent":
            return False
        layer = m["layer"]
        if self.items is not None and m["id"] not in self.items:
            return False
        if self.unit == "layer":
            return layer != "all" and int(layer) in (self.layers or ())
        if self.unit == "joint":  # chat / story: the per-layer summaries and the joint rows
            return key.startswith("summ:") or layer == "all"
        return layer == "all" or not is_map_row(key)  # AM items: no per-layer map / verifier


@dataclass
class Phase:
    name: str
    shards: list[Shard] = field(default_factory=list)
    seconds: float = 0.0


@dataclass
class Plan:
    eval: str
    model_dir: str
    arms: list[tuple[str, Path]]
    phases: list[Phase]
    rebuilds: list[tuple[str, list[str]]]  # (tag, argv after `wsbench hb`)
    env: dict[str, str]
    final: Path
    shards_root: Path
    tag: str

    def arm_dir(self, root: Path, arm: str) -> Path:
        return root / self.eval / self.model_dir / arm

    def model_root(self, root: Path) -> Path:
        return root / self.eval / self.model_dir


def model_slug(model: str) -> str:
    return re.sub(r"[^A-Za-z0-9._-]+", "_", model)


def _csv(s: str | None) -> list[str]:
    return [x.strip() for x in (s or "").split(",") if x.strip()]


def _pairs(specs: Sequence[str] | None, what: str) -> list[tuple[str, str]]:
    out = []
    for s in specs or []:
        if "=" not in s:
            raise SystemExit(f"{what} expects name=value, got {s!r}")
        n, v = s.split("=", 1)
        out.append((n, v))
    return out


def am_item_ids() -> list[str]:
    from wsbench.hb.evals.agentic_misalignment import bank

    return [it["id"] for it in bank.load_items()]


def item_groups(ids: Sequence[str], k: int) -> list[list[str]]:
    """``k`` groups by a hash of the item id (stable across runs and readers); empty ones
    dropped."""
    groups: list[list[str]] = [[] for _ in range(max(1, k))]
    for i in ids:
        groups[int(hashlib.sha256(i.encode()).hexdigest(), 16) % len(groups)].append(i)
    return [g for g in groups if g]


def build_plan(a: argparse.Namespace, items: Sequence[str] | None = None) -> Plan:
    arms = [(n, Path(p)) for n, p in _pairs(a.arm, "--arm")]
    if not arms:
        raise SystemExit("pass at least one --arm name=path")
    names = [n for n, _ in arms]
    arm_layers = {
        n: tuple(int(x) for x in _csv(v)) for n, v in _pairs(a.arm_layers, "--arm-layers")
    }
    if unknown := set(arm_layers) - set(names):
        raise SystemExit(f"--arm-layers names no --arm: {sorted(unknown)}")
    stages = _csv(a.stages or DEFAULT_STAGES[a.eval])
    split = max(1, a.split)
    is_am = a.eval == AM
    if split > 1 and not is_am:
        raise SystemExit(
            "--split needs an item selector, which `wsbench hb run` has for agentic_misalignment "
            "only (--items); main and story shard by layer"
        )
    tag = a.tag or f"{a.eval}-{a.joint_arm or names[-1]}"
    shards_root = Path(a.shards_root) / tag
    final = Path(a.out)
    slots = Path(a.slots_dir)
    env = {
        "WSB_SLOTS": f"{slots}:{a.slots}",
        "WSB_PACER": str(slots / "pacer"),
        "PYTHONUNBUFFERED": "1",
    }
    base = ["run", "--eval", a.eval]
    if a.bank:
        base += ["--bank", a.bank]
    model = ["--judge-model", a.judge_model]
    if a.map_model:
        model += ["--map-model", a.map_model]
    if a.situation_model:
        model += ["--situation-model", a.situation_model]
    model += ["--summarizer-prompt", a.summarizer_prompt, "--map-prompt", a.map_prompt]
    if a.excuse_verifier:
        model += ["--excuse-verifier", a.excuse_verifier]
    if a.effort:
        model += ["--effort", a.effort]
    speed = ["--concurrency", str(a.concurrency), "--rpm", str(a.rpm), "--itpm", str(a.itpm)]
    if a.limit:  # a smoke: the runner's own draw; the final check then reports pending cells
        speed += ["--limit", str(a.limit)]
        if a.sample_seed is not None:
            speed += ["--sample-seed", str(a.sample_seed)]

    def arm_args(ns: Sequence[str]) -> list[str]:
        out: list[str] = []
        for n, p in arms:
            if n in ns:
                out += ["--arm", f"{n}={p}"]
        return out

    def shard(stag: str, extra: list[str], ns: Sequence[str], **kw: Any) -> Shard:
        out = shards_root / stag
        argv = [*base, *arm_args(ns), "--out", str(out), *model, *speed, *extra]
        return Shard(tag=stag, out=out, argv=argv, arms=list(ns), **kw)

    phases: list[Phase] = []
    rebuilds: list[tuple[str, list[str]]] = []
    fin = ["--out", str(final), *model]
    if not is_am:
        if bad := [s for s in stages if s not in (*CHAT_LAYER_STAGES, "joint")]:
            raise SystemExit(f"unknown {a.eval} stages {bad}")
        layer_stages = [s for s in stages if s != "joint"]
        if layer_stages:
            ph = Phase("per-layer")
            for n in names:
                for la in arm_layers.get(n, LAYERS):
                    ph.shards.append(
                        shard(
                            f"{n}-L{la:03d}",
                            ["--stages", ",".join(layer_stages), "--layers", str(la)],
                            [n],
                            layers=frozenset({la}),
                        )
                    )
            phases.append(ph)
            for n in names:
                rebuilds.append((f"{n}-rebuild", [*base, "--rebuild", *arm_args([n]), *fin]))
        if "joint" in stages:
            target = a.joint_arm or names[-1]
            if target not in names:
                raise SystemExit(f"--joint-arm {target} is no --arm")
            srcs = _csv(a.joint_from) or [target]
            if unknown := set(srcs) - set(names):
                raise SystemExit(f"--joint-from names no --arm: {sorted(unknown)}")
            extra = ["--joint"]
            used = [target]
            if srcs != [target]:
                extra += ["--arms", target, "--joint-from", ",".join(srcs)]
                used = sorted({target, *srcs}, key=names.index)
            phases.append(Phase("joint", [shard(f"{target}-joint", extra, used, unit="joint")]))
            phases[-1].shards[0].arms = [target]  # the only arm dir a joint run writes
            rebuilds.append(
                (
                    f"{target}-rebuild-joint",
                    [*base, "--rebuild", "--joint", *arm_args([target]), *fin],
                )
            )
    else:
        known = (*AM_LAYER_STAGES, "intent", *AM_ITEM_STAGES)
        if bad := [s for s in stages if s not in known]:
            raise SystemExit(f"unknown agentic_misalignment stages {bad}")
        ids = list(items) if items is not None else am_item_ids()
        groups = item_groups(ids, split)
        if "intent" in stages:  # once, before any shard: the scenario card keys every claim map
            sh = shard("intent", ["--stages", "intent"], names[:1], unit="intent")
            phases.append(Phase("intent", [sh]))
        layer_stages = [s for s in AM_LAYER_STAGES if s in stages]
        if layer_stages:
            ph = Phase("per-layer")
            for n in names:
                for la in arm_layers.get(n, LAYERS):
                    for g, grp in enumerate(groups):
                        extra = ["--stages", ",".join(layer_stages), "--layers", str(la)]
                        if len(groups) > 1:
                            extra += ["--items", ",".join(grp)]
                        ph.shards.append(
                            shard(
                                f"{n}-L{la:03d}" + (f"-g{g}" if len(groups) > 1 else ""),
                                extra,
                                [n],
                                layers=frozenset({la}),
                                items=frozenset(grp) if len(groups) > 1 else None,
                            )
                        )
            phases.append(ph)
        item_stages = [s for s in AM_ITEM_STAGES if s in stages]
        if item_stages:
            if "joint" in item_stages and "cverify" in stages:
                item_stages.insert(item_stages.index("joint") + 1, "cverify")
            jgroups = item_groups(ids, max(1, a.joint_split or split))
            ph = Phase("items")
            for n in names:
                for g, grp in enumerate(jgroups):
                    ph.shards.append(
                        shard(
                            f"{n}-items-g{g}",
                            ["--stages", ",".join(item_stages), "--items", ",".join(grp)],
                            [n],
                            items=frozenset(grp),
                            unit="items",
                        )
                    )
            phases.append(ph)
        for n in names:
            rebuilds.append((f"{n}-rebuild", [*base, "--rebuild", *arm_args([n]), *fin]))
    return Plan(
        eval=a.eval,
        model_dir=model_slug(a.judge_model),
        arms=arms,
        phases=phases,
        rebuilds=rebuilds,
        env=env,
        final=final,
        shards_root=shards_root,
        tag=tag,
    )


def command(argv: Sequence[str]) -> list[str]:
    return [sys.executable, "-m", "wsbench", "hb", *argv]


def print_plan(plan: Plan, a: argparse.Namespace) -> None:
    print(f"# {plan.tag}: final root {plan.final}, shards {plan.shards_root}")
    print("# environment added to every child:")
    for k, v in plan.env.items():
        print(f"export {k}={shlex.quote(v)}")
    for sf in a.seed_cache or []:
        print(f"# seed: {sf} -> the final root's cache (then each shard takes its own rows)")
    if a.seed_intent:
        print(f"# seed: {a.seed_intent} -> the final root's intent.jsonl")
    for ph in plan.phases:
        print(f"# phase {ph.name}: {len(ph.shards)} process(es) side by side, then merge")
        for sh in ph.shards:
            print(shlex.join(command(sh.argv)))
    print("# cache-only replay in the final root (no API calls)")
    for _tag, argv in plan.rebuilds:
        print(shlex.join(command(argv)))


# ---------------------------------------------------------------- running


def raise_fd_limit() -> None:
    """Children inherit the limit: each API attempt of a shard holds a slot descriptor."""
    try:
        import resource

        soft, hard = resource.getrlimit(resource.RLIMIT_NOFILE)
        want = FD_LIMIT if hard == resource.RLIM_INFINITY else min(hard, FD_LIMIT)
        if soft != resource.RLIM_INFINITY and soft < want:
            resource.setrlimit(resource.RLIMIT_NOFILE, (want, hard))
    except (ImportError, ValueError, OSError):
        pass


def probe_flock(d: Path) -> None:
    import fcntl

    d.mkdir(parents=True, exist_ok=True)
    probe = d / f".probe-{os.getpid()}"  # its own file: other drivers probe at the same time
    fd = os.open(probe, os.O_CREAT | os.O_RDWR, 0o644)
    try:
        fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
        fcntl.flock(fd, fcntl.LOCK_UN)
    except OSError as e:
        raise SystemExit(f"--slots-dir {d}: no flock on this filesystem ({e})") from e
    finally:
        os.close(fd)
        probe.unlink(missing_ok=True)


def seed_shards(plan: Plan, shards: Sequence[Shard]) -> None:
    """Give each shard the final root's rows it can use (resume, seeded detections, and the
    per-layer summaries a joint unit reads), plus ``arm.json``, ``intent.jsonl`` and the
    situation cache."""
    intent = plan.model_root(plan.final) / "intent.jsonl"
    for sh in shards:
        for arm in sh.arms:
            src = plan.arm_dir(plan.final, arm)
            dst = plan.arm_dir(sh.out, arm)
            if (src / "cache.jsonl").is_file():
                merge_cache(dst / "cache.jsonl", [src / "cache.jsonl"], sh.keep)
            if (src / "arm.json").is_file() and not (dst / "arm.json").is_file():
                dst.mkdir(parents=True, exist_ok=True)  # the record a final-root run would see
                shutil.copyfile(src / "arm.json", dst / "arm.json")
            if sh.unit == "items" and (src / "situation_cache.jsonl").is_file():
                merge_cache(dst / "situation_cache.jsonl", [src / "situation_cache.jsonl"], sh.keep)
        if plan.eval == AM and intent.is_file():
            merge_cache(plan.model_root(sh.out) / "intent.jsonl", [intent])


def run_shard(
    sh: Shard, env: dict[str, str], logs: Path, stamp: str, passes: int, delay: float, nap: float
) -> None:
    sh.log = logs / f"hb-fast_{stamp}_{sh.full}.log"
    time.sleep(delay)
    t0 = time.time()
    with sh.log.open("a", encoding="utf-8") as fh:
        for i in range(1, passes + 1):
            fh.write(f"[{time.strftime('%FT%TZ', time.gmtime())}] pass {i} >>> ")
            fh.write(shlex.join(command(sh.argv)) + "\n")
            fh.flush()
            try:
                rc = subprocess.run(
                    command(sh.argv), env=env, stdout=fh, stderr=subprocess.STDOUT, check=False
                ).returncode
            except OSError as e:
                fh.write(f"could not start: {e}\n")
                rc = 127
            sh.rc, sh.passes = rc, i
            fh.write(f"[{time.strftime('%FT%TZ', time.gmtime())}] pass {i} EXIT={rc}\n")
            fh.flush()
            if rc == 0:
                break
            if rc != 4 and i < passes:  # 4 = failed rows remain (re-ask at once); else back off
                time.sleep(nap * (1 + random.random()))
    sh.seconds = time.time() - t0


def run_phase(plan: Plan, ph: Phase, a: argparse.Namespace, logs: Path, stamp: str) -> None:
    seed_shards(plan, ph.shards)
    env = {**os.environ, **plan.env}
    t0 = time.time()
    workers = a.max_procs or len(ph.shards)
    with ThreadPoolExecutor(max_workers=max(1, workers)) as pool:
        futs = []
        for i, sh in enumerate(ph.shards):
            sh.full = f"{plan.tag}_{sh.tag}"
            delay = a.ramp if i else 0.0  # the first shard writes the prompt cache
            futs.append(
                pool.submit(run_shard, sh, env, logs, stamp, a.passes, delay, a.retry_sleep)
            )
        for f in futs:
            f.result()
    ph.seconds = time.time() - t0
    for sh in ph.shards:
        print(
            f"[{plan.tag}] {ph.name} {sh.tag}: exit={sh.rc} passes={sh.passes} "
            f"{sh.seconds:.0f}s log={sh.log}",
            flush=True,
        )
    merge_phase(plan, ph)


def merge_phase(plan: Plan, ph: Phase) -> None:
    """Shard caches -> the final root: every arm's ``cache.jsonl``, the AM side caches
    (``intent.jsonl`` per model root, ``situation_cache.jsonl`` per arm), and ``arm.json`` /
    ``joint.json`` (the newest phase's record)."""
    arms = sorted({n for sh in ph.shards for n in sh.arms})
    for arm in arms:
        own = [sh for sh in ph.shards if arm in sh.arms]
        dst = plan.arm_dir(plan.final, arm)
        merge_cache(dst / "cache.jsonl", [plan.arm_dir(sh.out, arm) / "cache.jsonl" for sh in own])
        sit = [plan.arm_dir(sh.out, arm) / "situation_cache.jsonl" for sh in own]
        if any(p.is_file() for p in sit):
            merge_cache(dst / "situation_cache.jsonl", sit)
        for name in ("arm.json", "joint.json"):
            recs = [p for sh in own if (p := plan.arm_dir(sh.out, arm) / name).is_file()]
            texts = {p.read_text(encoding="utf-8") for p in recs}
            if len(texts) > 1:
                raise SystemExit(f"[{plan.tag}] {arm}: the shards' {name} differ: {recs}")
            if recs:
                dst.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(recs[0], dst / name)
    if plan.eval == AM:
        intents = [plan.model_root(sh.out) / "intent.jsonl" for sh in ph.shards]
        if any(p.is_file() for p in intents):
            merge_cache(plan.model_root(plan.final) / "intent.jsonl", intents)


# ---------------------------------------------------------------- verification and report


def log_stats(logs: Iterable[Path]) -> dict[str, Any]:
    """Calls, retries, errors, refusals and tokens per stage, summed over the shard logs, and
    the retried statuses (``llm retry: status=`` lines; 429 = rate limit, 529 = overloaded)."""
    stages: dict[str, dict[str, float]] = {}
    statuses: dict[str, int] = {}
    for p in logs:
        if p is None or not p.is_file():
            continue
        for line in p.read_text(encoding="utf-8", errors="replace").splitlines():
            if m := USAGE_LINE.match(line):
                st = stages.setdefault(m["stage"], {})
                for k in ("calls", "retries", "errors", "refusals", "in_tok", "out_tok"):
                    st[k] = st.get(k, 0) + int(m[k])
                st["usd"] = round(st.get("usd", 0.0) + float(m["usd"]), 4)
            elif m := RETRY_LINE.match(line):
                statuses[m["status"]] = statuses.get(m["status"], 0) + 1
    total = {
        k: sum(s.get(k, 0) for s in stages.values())
        for k in ("calls", "retries", "errors", "refusals", "in_tok", "out_tok", "usd")
    }
    return {"stages": stages, "total": total, "retried_status": statuses}


def chat_units(path: Path) -> dict[str, dict[str, int]]:
    """Per unit (layer or ``all``) of a chat / story cells file: cells ok, empty, failed (a
    summary, claim-map or verifier call cached as failed) and pending (not asked yet)."""
    out: dict[str, dict[str, int]] = {}
    if not path.is_file():
        return out
    with path.open(encoding="utf-8") as fh:
        for line in fh:
            r = json.loads(line)
            u = out.setdefault(
                str(r["layer"]), dict.fromkeys(("ok", "empty", "failed", "pending"), 0)
            )
            st = r.get("stages") or {}
            if r.get("status") in ("empty",):
                u["empty"] += 1
            elif (
                "failed" in (st.get("summary"), st.get("map"), st.get("cverify"))
                or r.get("status") == "failed_summary"
            ):
                u["failed"] += 1
            elif st.get("map") != "ok" or st.get("cverify") == "pending":
                u["pending"] += 1
            else:
                u["ok"] += 1
    return out


def am_units(summary: dict[str, Any], stages: Sequence[str]) -> dict[str, dict[str, int]]:
    """The AM root's failed / pending counts by stage, from its rebuilt ``summary.json``."""
    h = summary.get("health", {})
    out: dict[str, dict[str, int]] = {}
    for k, v in h.items():
        for kind in ("failed", "pending"):
            if k.startswith(f"n_{kind}_") and isinstance(v, int):
                out.setdefault(k.removeprefix(f"n_{kind}_"), {"failed": 0, "pending": 0})[kind] = v
    v8 = summary.get("v8", {})
    if "joint" in stages and "joint" in v8:
        ms = v8["joint"].get("map_status", {})
        out["joint"] = {
            "failed": int(ms.get("failed", 0)) + int(v8["joint"].get("n_verifier_failed", 0)),
            "pending": int(ms.get("pending", 0)),
            "ok": int(ms.get("ok", 0)),
        }
    if "situation" in stages and "situation" in v8:
        ss = v8["situation"].get("status", {})
        out["situation"] = {
            "failed": int(ss.get("failed", 0)),
            "pending": int(ss.get("pending", 0)),
        }
    return out


def verify(plan: Plan, stages: Sequence[str]) -> dict[str, Any]:
    out: dict[str, Any] = {}
    for arm, _p in plan.arms:
        d = plan.arm_dir(plan.final, arm)
        if plan.eval == AM:
            s = (
                json.loads((d / "summary.json").read_text())
                if (d / "summary.json").is_file()
                else {}
            )
            units = am_units(s, stages)
        else:
            units = chat_units(d / "cells.jsonl") | chat_units(d / "cells_joint.jsonl")
        out[arm] = {
            "units": units,
            "failed": sum(u.get("failed", 0) for u in units.values()),
            "pending": sum(u.get("pending", 0) for u in units.values()),
            "no_output": not units,  # the replay wrote nothing to count
        }
    return out


def run(a: argparse.Namespace, plan: Plan) -> int:
    raise_fd_limit()
    probe_flock(Path(a.slots_dir))
    logs = Path(a.logs)
    logs.mkdir(parents=True, exist_ok=True)
    stamp = time.strftime("%Y-%m-%d_%H%M%S")
    stages = _csv(a.stages or DEFAULT_STAGES[a.eval])
    for n, p in _pairs(a.seed_cache, "--seed-cache"):
        keep = None if a.seed_all else (lambda k: not is_map_row(k))
        added = merge_cache(plan.arm_dir(plan.final, n) / "cache.jsonl", [Path(p)], keep)
        print(f"[{plan.tag}] seeded {n}: {added}", flush=True)
    if a.seed_intent:
        merge_cache(plan.model_root(plan.final) / "intent.jsonl", [Path(a.seed_intent)])
    t0 = time.time()
    for ph in plan.phases:
        run_phase(plan, ph, a, logs, stamp)
    judge_s = time.time() - t0
    rebuild_rc = {}
    for tag, argv in plan.rebuilds:
        log = logs / f"hb-fast_{stamp}_{plan.tag}_{tag}.log"
        with log.open("w", encoding="utf-8") as fh:
            rebuild_rc[tag] = subprocess.run(
                command(argv), env={**os.environ}, stdout=fh, stderr=subprocess.STDOUT, check=False
            ).returncode
        print(f"[{plan.tag}] {tag}: exit={rebuild_rc[tag]} log={log}", flush=True)
    check = verify(plan, stages)
    shards = [sh for ph in plan.phases for sh in ph.shards]
    stats = log_stats(sh.log for sh in shards if sh.log)
    minutes = max(judge_s / 60.0, 1e-9)
    report = {
        "tag": plan.tag,
        "eval": plan.eval,
        "final": str(plan.final),
        "env": plan.env,
        "settings": {k: getattr(a, k) for k in ("slots", "rpm", "itpm", "concurrency", "passes")},
        "wall_seconds": round(time.time() - t0, 1),
        "judge_seconds": round(judge_s, 1),
        "calls_per_minute": round(stats["total"]["calls"] / minutes, 1),
        "phases": [
            {
                "name": ph.name,
                "seconds": round(ph.seconds, 1),
                "shards": [
                    {"tag": s.tag, "exit": s.rc, "passes": s.passes, "seconds": round(s.seconds, 1)}
                    for s in ph.shards
                ],
            }
            for ph in plan.phases
        ],
        "calls": stats,
        "rebuild_exit": rebuild_rc,
        "final_root": check,
    }
    plan.shards_root.mkdir(parents=True, exist_ok=True)
    (plan.shards_root / "report.json").write_text(json.dumps(report, indent=1) + "\n")
    tot = stats["total"]
    print(
        f"[{plan.tag}] calls={tot['calls']} retries={tot['retries']} errors={tot['errors']} "
        f"refusals={tot['refusals']} retried_status={stats['retried_status']} "
        f"{report['calls_per_minute']} calls/min judge={judge_s:.0f}s",
        flush=True,
    )
    for arm, c in check.items():
        print(f"[{plan.tag}] {arm}: failed={c['failed']} pending={c['pending']}", flush=True)
        for u, n in c["units"].items():
            if n.get("failed") or n.get("pending"):
                print(f"    {u}: {n}", flush=True)
    print(f"[{plan.tag}] report: {plan.shards_root / 'report.json'}", flush=True)
    crashed = [s.tag for s in shards if s.rc not in (0, 4)]
    pending = sum(c["pending"] for c in check.values())
    failed = sum(c["failed"] for c in check.values())
    if (
        crashed
        or any(rebuild_rc.values())
        or pending
        or any(c["no_output"] for c in check.values())
    ):
        print(f"[{plan.tag}] INCOMPLETE: crashed={crashed} pending={pending}", file=sys.stderr)
        return 1
    return 4 if failed else 0


def parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--eval", choices=EVALS, required=True)
    ap.add_argument("--arm", action="append", help="name=path to the readouts file (repeatable)")
    ap.add_argument(
        "--arm-layers",
        action="append",
        help="name=20,36,... the layers this arm is judged at (default: the 11 layers)",
    )
    ap.add_argument("--joint-arm", help="chat / story: the joint unit's arm (default: last --arm)")
    ap.add_argument(
        "--joint-from", help="chat / story: the joint unit's sources, in precedence order"
    )
    ap.add_argument("--bank", choices=("wsb", "x3"), help="wsbench_chat only (v8 / v9 main: x3)")
    ap.add_argument("--out", required=True, help="the final root")
    ap.add_argument("--shards-root", required=True, help="shard roots go under <dir>/<tag>/")
    ap.add_argument("--slots-dir", required=True, help="the budget directory every driver shares")
    ap.add_argument("--slots", type=int, default=1500, help="API calls in flight, all processes")
    ap.add_argument("--rpm", type=float, default=30000.0, help="requests per minute, all processes")
    ap.add_argument("--itpm", type=float, default=60_000_000.0, help="input tokens per minute")
    ap.add_argument("--concurrency", type=int, default=256, help="per shard process")
    ap.add_argument("--summarizer-prompt", default="interp-v3")
    ap.add_argument("--map-prompt", default="claimmap-v3.0")
    ap.add_argument("--judge-model", default="claude-opus-5-5")
    ap.add_argument("--map-model", default=None, help="AM as in v8: claude-sonnet-5-5")
    ap.add_argument("--situation-model", default=None)
    ap.add_argument("--excuse-verifier", default=None)
    ap.add_argument("--effort", default=None)
    ap.add_argument(
        "--stages", default=None, help="default per eval: " + json.dumps(DEFAULT_STAGES)
    )
    ap.add_argument(
        "--split",
        type=int,
        default=1,
        help="agentic_misalignment only: item groups per layer shard (and per joint / situation "
        "shard unless --joint-split); main and story have no item selector",
    )
    ap.add_argument("--joint-split", type=int, default=0, help="AM: item groups of the joint phase")
    ap.add_argument(
        "--seed-cache",
        action="append",
        help="name=path: rows of a frozen cache.jsonl copied into the arm's final cache before "
        "anything starts (AM prose arms: the v8 cache; claim-map and verifier rows are skipped "
        "unless --seed-all); each shard then takes the rows of its own layer / items",
    )
    ap.add_argument("--seed-all", action="store_true", help="--seed-cache keeps :M / :CV rows too")
    ap.add_argument("--seed-intent", help="AM: a frozen intent.jsonl for the final root")
    ap.add_argument("--limit", type=int, default=None, help="smoke: passed to every shard")
    ap.add_argument("--sample-seed", type=int, default=None, help="with --limit")
    ap.add_argument("--passes", type=int, default=3, help="runs of a failed / incomplete shard")
    ap.add_argument("--retry-sleep", type=float, default=20.0)
    ap.add_argument("--ramp", type=float, default=10.0, help="seconds the first shard runs alone")
    ap.add_argument("--max-procs", type=int, default=0, help="shards side by side (0 = all)")
    ap.add_argument("--logs", default="logs")
    ap.add_argument("--tag", default=None, help="default <eval>-<joint arm or last arm>")
    ap.add_argument("--dry-run", action="store_true", help="print the child commands and env")
    return ap


def main(argv: Sequence[str] | None = None) -> int:
    a = parser().parse_args(argv)
    plan = build_plan(a)
    if a.dry_run:
        print_plan(plan, a)
        return 0
    return run(a, plan)


if __name__ == "__main__":
    raise SystemExit(main())
