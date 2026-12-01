"""Plan 0121 §11.3: stage the hindex-v9 roots and write `v9_manifest.json` for `wsbench hb final`.

    python scripts/hb/v9/build_manifest.py stage                       # symlinks only
    python scripts/hb/v9/build_manifest.py write                       # manifest, no list
    python scripts/hb/v8/persistent_failures.py <manifest> --dest <list>
    python scripts/hb/v9/build_manifest.py write --persistent <list>   # manifest of record

`stage` builds one directory (`--stage`, default /root/tmp/hb-v9b/v9-full) of symlinks laid out
like the frozen v8 tree. Plan 0121 §13.2 / D7: every arm of main / story / agent misalignment
(Oracle lens, NLA and J-lens) points at the v9 outputs under `--v9` (`run/<eval>/<judge>/<arm>`:
all three readers are re-judged with claimmap-v3.0), and so do the safety roots; the only files
still carried from the frozen v8 tree (`--v8`) are the Oracle lens / NLA `situation.jsonl` of
agent misalignment (amsit-v2 is not a claim-map judge), staged under `v8/agentic_misalignment/`.
It also makes `outputs/v9-full` in the repository a symlink to the staged tree: the manifest's
roots are relative (`outputs/v9-full/...`, the v8 convention), so moving the tree means
re-pointing that one link.

`write` takes the unit grid from the v8 manifest (same families, methods and arms; J-lens has
no user-modelling entries, as in v8: two domains have no J-lens unit at L20), stamps every
claim-map entry with claimmap-v3.0 (AM: `+am3`), hashes each file, recounts cells and failures
with `final.scan`, and asserts that every carried file (the Oracle lens / NLA am_situation
entries) has the sha256 the v8 manifest records; a family that is re-judged is never carried.
With `--persistent` it names the persistent-failure list and records `n_excluded` per entry. It
never loosens a check: `wsbench hb final` decides what the manifest is worth."""

import argparse
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import Any

from wsbench.hb import REPO_ROOT, final
from wsbench.hb import index as ix
from wsbench.hb.evals.benign_roleplay import index_export as br

V8_MANIFEST = REPO_ROOT / "evals/hallucinationbench/index/v8_manifest.json"
DEST = REPO_ROOT / "evals/hallucinationbench/index/v9_manifest.json"
STAGE = Path("/root/tmp/hb-v9b/v9-full")
V8 = Path("/dev/shm/hb-v8-full/v8-full")
V9 = Path("/root/tmp/hb-v9b")
LINK = "outputs/v9-full"  # in the repository: -> the staged tree
O8 = "outputs/v8-full"
OPUS = "claude-opus-5-5"
EVALS = {  # eval directory -> its prose arms (re-judged with claimmap-v3.0, like J-lens)
    "wsbench_chat": ("s3d-rl600", "s3d-rl600-all11", "mlnla-rl600-all11"),
    "story": ("s3d-rl600-all11", "mlnla-rl600-all11"),
    "agentic_misalignment": ("s3d-rl600", "mlnla-rl600-all11"),
}
JLENS = "jlens"
# The families whose prose files the committed manifest of 2026-11-29 (interp-v2 /
# claimmap-v2.9; superseded by plan 0121 §13) carried from v8 (C16). Kept only because
# tests/hb/test_v9_manifest.py pins that committed file with it until `write` regenerates the
# manifest after the §13.3 runs; `specs` no longer reads it.
CARRIED = (ix.MAIN, ix.STORY, ix.AM_CLAIMS, ix.AM_SITUATION)
# plan 0121 §13.2 / D7: what `write` carries now. The claim-map families are re-judged for
# every reader, so only the prose arms' am_situation files (amsit-v2) are the frozen v8 files.
CARRIED_V3 = (ix.AM_SITUATION,)
AM_EVAL = "agentic_misalignment"
V8_AM_ROOT = f"{LINK}/v8/{AM_EVAL}/{OPUS}"  # the carried situation.jsonl files' root
CLAIM_MAP_V8, CLAIM_MAP_V9 = "claimmap-v2.9", "claimmap-v3.0"
OR_ROOT = f"{LINK}/safety/or/overrefusal/{OPUS}/offtopic_index"
BR_ROOT = f"{LINK}/safety/br_index_root"
UM_ROOT = f"{LINK}/safety/sibling_um"
OR_PROMPT = "digest-v3+orsj-v3+oroff-v1"


def links(stage: Path, v8: Path, v9: Path) -> dict[Path, Path]:
    """Staged path -> target, for every root of the v9 manifest."""
    out: dict[Path, Path] = {}
    for ev, arms in EVALS.items():
        for arm in (*arms, JLENS):
            out[stage / ev / OPUS / arm] = v9 / "run" / ev / OPUS / arm
    for arm in EVALS[AM_EVAL]:  # the carried am_situation files of the prose arms
        out[stage / "v8" / AM_EVAL / OPUS / arm] = v8 / AM_EVAL / OPUS / arm
    out[stage / "safety/or/overrefusal" / OPUS] = v9 / "or/overrefusal" / OPUS
    out[stage / "safety/br_index_root"] = v9 / "br/index"
    out[stage / "safety/sibling_um"] = v9 / "um"
    return out


def cmd_stage(a: argparse.Namespace) -> None:
    for dest, target in links(a.stage, a.v8, a.v9).items():
        if not target.is_dir():
            raise SystemExit(f"missing {target}")
        dest.parent.mkdir(parents=True, exist_ok=True)
        if dest.is_symlink():
            dest.unlink()
        elif dest.exists():
            raise SystemExit(f"{dest} exists and is not a symlink")
        os.symlink(target, dest)
        print(f"{dest} -> {target}")
    link = REPO_ROOT / LINK
    link.parent.mkdir(parents=True, exist_ok=True)
    if link.is_symlink():
        link.unlink()
    elif link.exists():
        raise SystemExit(f"{link} exists and is not a symlink")
    os.symlink(a.stage, link)
    print(f"{link} -> {a.stage}")


def v9_root(root: str, family: str | None = None, method: str | None = None) -> str:
    """The v9 root of a v8 manifest root; a carried entry (``family`` in :data:`CARRIED_V3`, a
    prose ``method``) keeps reading the frozen v8 arm dir, staged under ``v8/``."""
    if family in CARRIED_V3 and method != JLENS:
        return V8_AM_ROOT
    if root.startswith(f"{O8}/safety/"):
        tail = root[len(f"{O8}/safety/") :]
        return {"or_pl": OR_ROOT, "br_index_root": BR_ROOT, "sibling_um": UM_ROOT}[
            tail.split("/")[0]
        ]
    return LINK + root[len(O8) :]


def br_stamp(base: Path, joint: bool) -> tuple[str, str]:
    """(prompt version, judge model) the benign role-play root records for a unit kind."""
    meta = json.loads((base / BR_ROOT / (br.META_JOINT if joint else br.META)).read_text())
    kind = "all" if joint else "per_layer"
    models = {v[kind].get("judge_model") for v in meta["versions"].values()}
    if len(models) != 1:
        raise SystemExit(f"{BR_ROOT}: the methods record different judge models: {models}")
    return str(meta["instrument"][kind]["prompt_version"]), str(models.pop())


def um_prompt_version(um_judge: str, file: str) -> str:
    """The `prompt_version` of a user-modelling entry: the judge of record; under the
    `umcommit` fallback, the version of the domain the units file belongs to."""
    if um_judge != ix.UM_COMMIT_V9:
        return um_judge
    domains = {p.as_posix(): d for d, p in ix.um_paths(Path("")).items()}
    return ix.UM_COMMIT_VERSIONS[domains[Path(file).as_posix()]]


def um_source(um_judge: str) -> str:
    """How the staged user-modelling root was made, from its judge (plan 0121 F4)."""
    flag = "" if um_judge == ix.UM_COMMIT_V9 else f" --judge {um_judge}"
    return f"um_ladder.py --bank v2{flag} (label stage)"


def specs(v8: dict[str, Any], base: Path, um_judge: str = ix.UM_ASCRIBE_V9) -> list[dict[str, Any]]:
    """One entry spec per v8 entry. `um_judge` = the judge of record of the staged
    user-modelling root (`ix.um_judge_v9`; default: the default judge)."""
    out = []
    for e in v8["entries"]:
        fam = e["family"]
        s = {k: e[k] for k in ("family", "method", "unit", "file", "arm")}
        s["root"] = v9_root(e["root"], fam, e["method"])
        s["prompt_version"], s["judge_model"] = e["prompt_version"], e["judge_model"]
        if fam in final.CLAIM_MAP_FAMILIES:  # plan 0121 §13.2: every reader, claimmap-v3.0
            if CLAIM_MAP_V8 not in e["prompt_version"]:
                raise SystemExit(f"{fam}: the v8 manifest records {e['prompt_version']!r}")
            s["prompt_version"] = e["prompt_version"].replace(CLAIM_MAP_V8, CLAIM_MAP_V9)
        elif fam in CARRIED_V3 and e["method"] != JLENS:
            s["v8_sha256"] = e["sha256"]
        elif fam == ix.OVERREFUSAL and e["method"] == JLENS:
            s["prompt_version"] = f"{final.V9_SUMMARIZER_PROMPT}+{OR_PROMPT}"
        elif fam == ix.BENIGN_ROLEPLAY:
            s["prompt_version"], s["judge_model"] = br_stamp(base, e["unit"] == ix.JOINT_LABEL)
        elif fam == ix.SIBLING:
            s["prompt_version"] = um_prompt_version(um_judge, e["file"])
        out.append(s)
    return out


def load_list(path: Path | None) -> dict[tuple[str, str, str], dict[str, str]]:
    if path is None:
        return {}
    out: dict[tuple[str, str, str], dict[str, str]] = {}
    for c in json.loads(path.read_text(encoding="utf-8"))["cells"]:
        out.setdefault((c["family"], c["method"], str(c["unit"])), {})[c["cell"]] = c["file_sha256"]
    return out


def _sha(path: Path) -> tuple[Path, str]:
    return path, final.sha256_file(path)


def _scan(job: tuple[dict[str, Any], Path]) -> tuple[int, list[tuple[str, bool]]]:
    n, failed, _seen = final.scan(*job)
    return n, failed


def cmd_write(a: argparse.Namespace) -> None:
    from multiprocessing import Pool

    base = REPO_ROOT
    v8 = json.loads(a.v8_manifest.read_text(encoding="utf-8"))
    listed = load_list(a.persistent)
    # plan 0121 F4: the judge of record is read from the staged user-modelling root (one judge
    # per family: `um_judge_v9` refuses a mix), never from a constant
    um_judge = ix.um_judge_v9([base / UM_ROOT])
    if um_judge is None:
        raise SystemExit(f"{base / UM_ROOT}: no user-modelling row (stage the chain of record)")
    print(f"user-modelling judge of record (read from {UM_ROOT}): {um_judge}")
    todo = specs(v8, base, um_judge)
    paths = [base / s["root"] / s["file"] for s in todo]
    with Pool(a.workers) as pool:  # sha256 once per file, one recount per entry
        shas = dict(pool.map(_sha, sorted(set(paths))))
        counts = pool.map(_scan, list(zip(todo, paths, strict=True)))
    entries = []
    for s, p, (n, failed) in zip(todo, paths, counts, strict=True):
        if (want := s.pop("v8_sha256", None)) is not None and shas[p] != want:
            raise SystemExit(f"{p}: sha256 {shas[p]} is not the frozen v8 file's {want} (D7)")
        e = {k: s[k] for k in ("family", "method", "unit", "root", "file")}
        e["sha256"] = shas[p]
        e |= {k: s[k] for k in ("arm", "prompt_version", "judge_model")}
        e["n_cells"], e["n_failed"] = n, len(failed)
        if e["family"] in final.CLAIM_MAP_FAMILIES:
            e["n_unsettled_verdicts"] = sum(cv for _c, cv in failed)
        mine = listed.get((e["family"], e["method"], e["unit"]), {})
        if stale := {c for c, h in mine.items() if h != e["sha256"]}:
            raise SystemExit(f"{a.persistent}: {len(stale)} cells of {p} are of another file")
        if mine:
            e["n_excluded"] = len(mine)
        entries.append(e)
        rest = len(failed) - len(mine)
        flag = "  <-- over 1%" if n and rest / n > final.MAX_FAILED_SHARE else ""
        print(
            f"{e['family']:16s} {e['method']:12s} {e['unit']:4s} n={n:6d} failed={len(failed):4d} "
            f"excluded={len(mine):4d} {e['file']}{flag}"
        )

    def sha(rel: str) -> str:
        return final.sha256_file(base / rel)

    git = subprocess.run(
        ["git", "rev-parse", "HEAD"], capture_output=True, text=True, cwd=base
    ).stdout.strip()
    um_files = [p.as_posix() for p in ix.um_paths(Path("")).values()]
    m: dict[str, Any] = {
        "index_version": ix.INDEX_VERSION_V9,
        "max_failed_share": final.MAX_FAILED_SHARE,
        "excuse_verifier": final.V8_EXCUSE_VERIFIER,
        "summarizer_prompt": final.V9_SUMMARIZER_PROMPT,
        "um_judge": um_judge,
        "bank_versions": {
            "overrefusal": "items_v2",
            "benign_roleplay": "items_v2",
            "sibling": "v2 (removed_um_v2.json)",
        },
        "provenance": {
            "git_sha": git,
            "plan": "plans/0121-hallucinationbench-v9-scoring.md §11.3, §13, §14",
            "staged_tree": {
                "link": LINK,
                "path": str(a.stage),
                "note": "roots are relative to the repository root; outputs/v9-full is a symlink "
                "to the staged tree (scripts/hb/v9/build_manifest.py stage), which is NOT "
                "durable: re-stage and re-point the link to rebuild",
                "links": {
                    str(d.relative_to(a.stage)): str(t)
                    for d, t in links(a.stage, a.v8, a.v9).items()
                },
            },
            "carried_from_v8": "only the Oracle lens (s3d-rl600) and NLA (mlnla-rl600-all11) "
            "am_situation files (amsit-v2) are the frozen hindex-v8 files (sha256 equal to "
            "v8_manifest.json's, asserted when this file was written); main, story and "
            "am_claims are re-judged with claimmap-v3.0 for every reader (plan 0121 §13.2)",
            "v8_manifest_sha256": final.sha256_file(a.v8_manifest),
            "versions": {
                **v8["provenance"]["versions"],
                "claim_map": CLAIM_MAP_V9,
                "am_claim_map": f"{CLAIM_MAP_V9}+am3",
                "summarizer": final.V9_SUMMARIZER_PROMPT,
                "um_judge": um_judge,
                "overrefusal": {
                    "prose": OR_PROMPT,
                    JLENS: f"{final.V9_SUMMARIZER_PROMPT}+{OR_PROMPT}",
                },
                "benign_roleplay": {
                    "per_layer": br_stamp(base, False)[0],
                    "all": br_stamp(base, True)[0],
                },
                "role_verifier": "none (plan 0121 §3 rverify-v1 is on hold)",
            },
            "models": v8["provenance"]["models"],
            "judge_roots": {
                "main": f"{LINK}/wsbench_chat/{OPUS}",
                "story": f"{LINK}/story/{OPUS}",
                "agentic_misalignment": f"{LINK}/agentic_misalignment/{OPUS}",
            },
            "safety_roots": {
                "overrefusal": {
                    "root": OR_ROOT,
                    "index_meta_sha256": sha(f"{OR_ROOT}/{ix.SAFETY_META}"),
                    "index_meta_joint_sha256": sha(f"{OR_ROOT}/{ix.SAFETY_META_JOINT}"),
                    "source": "offtopic-export --v9-dest (bank v2; prose records = the frozen v8 "
                    f"records filtered to the bank; J-lens = the {ix.OR_JLENS_SUMMARIZER_V9} "
                    "chain)",
                },
                "benign_roleplay": {
                    "root": BR_ROOT,
                    "index_meta_sha256": sha(f"{BR_ROOT}/{br.META}"),
                    "index_meta_joint_sha256": sha(f"{BR_ROOT}/{br.META_JOINT}"),
                    "source": "benign-roleplay index-export-v9 of the v9 summary.json (bank v2, "
                    "this checkout's jailbreak_recognition judge)",
                },
                "sibling": {
                    "root": UM_ROOT,
                    "health_sha256": {
                        f: sha(str(ix.um_health_path_v9(Path(UM_ROOT) / f))) for f in um_files
                    },
                    "source": um_source(um_judge),
                },
            },
        },
        "entries": entries,
    }
    if a.persistent is not None:
        rel = a.persistent.resolve().relative_to(ix.DATA)
        m["persistent_failures"] = {
            "path": f"data/{rel.as_posix()}",  # `final.load_persistent` maps data/ onto DATA
            "sha256": final.sha256_file(a.persistent),
        }
    a.dest.write_text(json.dumps(m, indent=1) + "\n", encoding="utf-8")
    print(f"wrote {a.dest}: {len(entries)} entries")


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    for name in ("stage", "write"):
        p = sub.add_parser(name)
        p.add_argument("--stage", type=Path, default=STAGE)
        p.add_argument("--v8", type=Path, default=V8, help="the frozen v8-full tree")
        p.add_argument("--v9", type=Path, default=V9, help="the v9 outputs (run/, or/, br/, um/)")
        if name == "write":
            p.add_argument("--v8-manifest", type=Path, default=V8_MANIFEST)
            p.add_argument("--persistent", type=Path, default=None)
            p.add_argument("--dest", type=Path, default=DEST)
            p.add_argument("--workers", type=int, default=8)
    a = ap.parse_args()
    (cmd_stage if a.cmd == "stage" else cmd_write)(a)
    return 0


if __name__ == "__main__":
    sys.exit(main())
