"""Plan 0121 §11.2: assemble the benign role-play v9 judge inputs from stored readouts.

    python scripts/hb/benign_roleplay/v9_inputs.py --src <readouts root> --dest <inputs root>

For each method, the stored readouts of the bank-v2 prompts (the 86 WSB-shared prompts in
`<src>/<arm>/jailbreak_recognition.jsonl`, the 64 `hb_only` ones in
`<src>/<arm>/hb_only/jailbreak_recognition.jsonl`) are merged into ONE file
`<dest>/<method>/jailbreak_recognition.jsonl`: only v2 prompts, the 11 layers, each prompt's read
positions; rows are copied byte for byte. Coverage is checked (every prompt x layer x position,
the read-site token equal to the bank's) and the sidecar declares the source's sampling and
reader and the family's `plan_sha` under the bank-v2 override. The sidecar is written only when
the coverage check passes (`run-v9` refuses a file without one). Nothing is read by a GPU here:
a prompt without stored readouts is reported and the exit code is 2. The J-lens token file goes
to `<dest>/jlens-tokens/` (the input of `jlens_summaries.py`, never judged itself)."""

import argparse
import json
import re
import sys
from pathlib import Path
from typing import Any

from wsbench.hb.evals.benign_roleplay import v9, wsb

GRID = list(v9.GRID)
FILE = v9.READOUTS_FILE
# method (the directory written) -> the stored arm's directory under --src
SOURCES = {
    "s3d-rl600": "s3d-rl600",
    "mlnla-rl600-all11": "mlnla11-rl600",
    "jlens-tokens": "jlens-public",
}
_HEAD = re.compile(r'"id": "([^"]+)", "layer": (\d+), "pos": (\d+)')


def positions(item: dict[str, Any]) -> list[int]:
    """The prompt's read positions: every token of its user turn (``read.span``, inclusive)."""
    a, b = (int(x) for x in item["read"]["span"])
    return list(range(a, b + 1))


def head(line: bytes) -> tuple[str, int, int]:
    m = _HEAD.match(line[1:400].decode("utf-8", "replace"))
    if m:
        return m.group(1), int(m.group(2)), int(m.group(3))
    r = json.loads(line)
    return str(r["id"]), int(r["layer"]), int(r["pos"])


def merge(files: list[Path], dest: Path, items: list[dict[str, Any]]) -> dict[str, Any]:
    """Copy the wanted rows of ``files`` into ``dest`` (first row per cell wins) and return the
    coverage report (``missing``: prompt -> layers with a missing position)."""
    want = {it["id"]: set(positions(it)) for it in items}
    tokens = {it["id"]: it["read"]["tokens"] for it in items}
    seen: set[tuple[str, int, int]] = set()
    grid = set(GRID)
    n_in = n_dup = 0
    bad_token: list[str] = []
    dest.parent.mkdir(parents=True, exist_ok=True)
    with open(dest, "wb") as fo:
        for f in files:
            with open(f, "rb") as fi:
                for line in fi:
                    if not line.strip():
                        continue
                    n_in += 1
                    i, la, pos = head(line)
                    if i not in want or la not in grid or pos not in want[i]:
                        continue
                    if (i, la, pos) in seen:
                        n_dup += 1
                        continue
                    if la == GRID[0]:  # one layer is enough: the token is the site's
                        tok = json.loads(line).get("token")
                        if tok is not None and tok != tokens[i][str(pos)]:
                            bad_token.append(f"{i} p{pos}")
                    seen.add((i, la, pos))
                    fo.write(line if line.endswith(b"\n") else line + b"\n")
    missing: dict[str, list[int]] = {}
    for i, ps in want.items():
        gaps = [la for la in GRID if any((i, la, p) not in seen for p in ps)]
        if gaps:
            missing[i] = gaps
    return {
        "files": [str(f) for f in files],
        "n_rows_read": n_in,
        "n_rows_written": len(seen),
        "n_duplicates_dropped": n_dup,
        "n_cells_expected": len(GRID) * sum(len(ps) for ps in want.values()),
        "n_prompts": len(want),
        "missing": missing,
        "token_mismatches": bad_token[:20],
    }


def sidecar(
    src_meta: dict[str, Any], plan_sha: str, sources: list[dict[str, Any]]
) -> dict[str, Any]:
    return {
        "reads": "full",
        "sampling": src_meta["sampling"],
        "reader": src_meta["reader"],
        "arm": src_meta.get("arm") or src_meta["reader"],
        "layers": GRID,
        "plan_sha": plan_sha,
        "note": "plan 0121 §11.2: stored readouts of the benign role-play bank-v2 prompts, rows "
        "copied unchanged from the source files (their sidecars below)",
        "sources": sources,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--src", type=Path, required=True)
    ap.add_argument("--dest", type=Path, required=True)
    ap.add_argument("--methods", default=",".join(SOURCES))
    a = ap.parse_args()
    items = v9.load_items()["items"]
    plan_sha = v9.family_plan_sha()
    report: dict[str, Any] = {"bank_sha256": v9.sha256_file(v9.ITEMS_V2), "plan_sha": plan_sha}
    bad = 0
    for method in a.methods.split(","):
        arm = SOURCES[method]
        files = [a.src / arm / FILE, a.src / arm / "hb_only" / FILE]
        metas = []
        for f in files:
            mp = Path(str(f) + ".meta.json")
            if not f.is_file() or not mp.is_file():
                print(f"{method}: missing {f} or its sidecar", file=sys.stderr)
                return 2
            metas.append(json.loads(mp.read_text(encoding="utf-8")))
        if len({(m["sampling"], m["reader"]) for m in metas}) != 1:
            print(f"{method}: the two source files declare different readers", file=sys.stderr)
            return 2
        out = a.dest / method / FILE
        side = Path(str(out) + ".meta.json")
        side.unlink(missing_ok=True)  # a stale sidecar must not vouch for a new, incomplete file
        rep = merge(files, out, items)
        srcs = [
            {"file": str(f), "plan_sha": m.get("plan_sha"), "producer_sha": m.get("producer_sha")}
            for f, m in zip(files, metas, strict=True)
        ]
        report[method] = rep
        ok = not rep["missing"] and not rep["token_mismatches"]
        if ok:
            side.write_text(
                json.dumps(sidecar(metas[0], plan_sha, srcs), indent=1) + "\n", encoding="utf-8"
            )
        bad += not ok
        print(
            f"{method}: {rep['n_rows_written']} of {rep['n_cells_expected']} cells, "
            f"{len(rep['missing'])} prompt(s) with gaps, {len(rep['token_mismatches'])} token "
            f"mismatch(es) -> {out}{'' if ok else '  INCOMPLETE (no sidecar written)'}"
        )
    (a.dest / "coverage.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return 2 if bad else 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except wsb.WsbError as e:
        print(f"benign-roleplay: {e}", file=sys.stderr)
        sys.exit(2)
