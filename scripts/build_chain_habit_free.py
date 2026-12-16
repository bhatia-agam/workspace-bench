"""The habit-free bank of chain_intermediates (plan 0138): bank v3 minus the questions whose scored
intermediate is a habit number (``options.HABIT_NUMBERS``), refilled depth for depth with new
gated chains, and every option list rebuilt so that no habit number is a wrong option.
``items_v3.json`` is never touched. The construction rules, the gate and its probes are bank
v3's (``build_chain_v3``), plus one rule: no intermediate of a new item is a habit number.

    python scripts/build_chain_habit_free.py candidates --out $D/candidates.json
    python scripts/build_chain_habit_free.py requests --candidates $D/candidates.json \
        --out $D/req.jsonl --probes $D/probes.json
    # sample req.jsonl on Qwen3.6-27B (scripts/qwen_sample_modal.py) -> $D/samples.jsonl
    python scripts/build_chain_habit_free.py freeze --candidates $D/candidates.json \
        --probes $D/probes.json --samples $D/samples.jsonl [--gate-log FILE]
    python scripts/build_chain_habit_free.py check

A per-model set (``adapted/<model>/``): every step with ``--source <the set's bank before the
rebuild> --habit <habit.json>`` (``{"rule": text, "numbers": [...]}``, measured on that model's
lenses), ``candidates`` also with ``--scale N`` (N times the candidates per shape) and
``--bank adapted/<model>/chain_intermediates.json`` (the file the rebuilt bank replaces: not an
"earlier bank" for rule C6), the requests sampled on that model, and ``freeze`` with ``--out
FILE --model <hf id>`` and, when the model passes too few chains, ``--short``. A set's bank was
never vetted, so its questions with a vetting flaw (``build_chain_v3.flaws``: an intermediate
between two add / subtract steps, a gold in 10 / 12 / 15 / 25) are replaced as well, and new ids
start with ``chain-gated-``. For a set, rule C6's earlier banks are also every registered bank of
the family (each ``items*.json`` of its folder), so no new question of a set has a registered
question's prompt or id; a question the set carries from a registered bank stays as it is.
"""

import argparse
import datetime as dt
import json
import sys
from collections import Counter, defaultdict
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO / "src"))
sys.path.insert(0, str(REPO / "scripts"))

import build_chain_v2 as v2gen  # noqa: E402
import build_chain_v3 as b3  # noqa: E402

from wsbench.evals.computational.chain_intermediates import options as mcopt  # noqa: E402

V3 = b3.V3
BANK = b3.FAMILY_DIR / "items_habit_free.json"
SEED = 20261128
# the option-list seed and the new items' id prefix say "v4": ids key the reads and another seed
# draws other lists, so neither is renamed
MC_SEED = "chain-v4"
HABIT = mcopt.HABIT_NUMBERS
HABIT_RULE = (
    "a number is a habit number when, for some method (Qwen3.6-27B, bank "
    "v3, six methods), it is one of the answers the method's digest states in at "
    "least 10% of the chains where it is not a true value"
)
SOURCE = V3  # the bank whose questions are screened (--source: a per-model set's bank)
ID_PREFIX = "chain-v4"
# candidates per class shape (A = add / subtract, M = double / triple, H = halve)
PER_SHAPE = {
    2: {"AM": 60, "AH": 60, "MA": 60, "HA": 90},
    3: {"AMA": 60, "AHA": 60, "MAM": 60, "MAH": 60, "HAM": 60, "HAH": 60},
}
# a replaced question keeps its depth and its shape; a shape rule C1 bans for a new item
# (scale-scale: MM, MH, HM, HH, MMM, AHM) is refilled from the least represented valid shape
VALID = {2: ("AH", "AM", "HA", "MA"), 3: tuple(PER_SHAPE[3])}


def dropped(items: list[dict[str, Any]]) -> dict[str, list[int]]:
    """name -> the habit numbers among its scored intermediates, for every such item."""
    out = {}
    for it in items:
        hit: list[Any] = sorted(set(map(int, it["intermediates"])) & HABIT)
        if SOURCE != V3:  # a set's bank was never vetted
            hit += b3.flaws(it)
        if hit:
            out[it["name"]] = hit
    return out


def habit_free(it: dict[str, Any]) -> bool:
    return not set(map(int, it["intermediates"])) & HABIT


def registered_values(field: str) -> set[Any]:
    """``field`` (``prompt``, ``name``) of every question of every registered bank of the
    family: each ``items*.json`` of its folder, found by listing it."""
    banks = sorted(b3.FAMILY_DIR.glob("items*.json"))
    return {it[field] for p in banks for it in json.loads(p.read_text())["items"]}


def earlier_prompts(replaced: str | None) -> set[str]:
    """Rule C6's earlier banks: ``build_chain_v3.earlier_prompts`` without the bank file this
    build replaces (``--bank``; its questions are the source's, added by the caller). For a
    per-model set (``--source``) every registered bank is an earlier bank too: the candidates
    are drawn from the registered build's seed, so they repeat its questions."""
    if not replaced:
        seen = b3.earlier_prompts()
    else:
        banks = [b3.V1, b3.V2, *map(Path, sorted(REPO.glob("adapted/*/chain_intermediates.json")))]
        banks = [p for p in banks if p.resolve() != Path(replaced).resolve()]
        seen = {it["prompt"] for p in banks for it in json.loads(p.read_text())["items"]}
    return seen if SOURCE == V3 else seen | registered_values("prompt")


def cmd_candidates(a: argparse.Namespace) -> None:
    v3 = json.loads(SOURCE.read_text())["items"]
    gone = dropped(v3)
    kept = [it for it in v3 if it["name"] not in gone]
    seen = earlier_prompts(a.bank) | {it["prompt"] for it in v3}
    per_shape = {d: {s: n * a.scale for s, n in v.items()} for d, v in PER_SHAPE.items()}
    kept_first = {(it["start"], it["steps"][0]) for it in kept}
    rng = b3.WideRng(SEED)
    out: list[dict[str, Any]] = []
    per_first: Counter[tuple[int, str]] = Counter()
    per_kinds: Counter[tuple[str, ...]] = Counter()
    for depth in (2, 3):
        got: Counter[str] = Counter()
        tries = 0
        while any(got[s] < n for s, n in per_shape[depth].items()) and tries < 3_000_000:
            tries += 1
            it = v2gen.build(rng, depth)
            if it is None or it["prompt"] in seen or b3.violations(it) or not habit_free(it):
                continue
            sh, first = b3.shape(it), (it["start"], it["steps"][0])
            if got[sh] >= per_shape[depth][sh] or first in kept_first:
                continue
            if per_first[first] >= 2 * a.scale:
                continue
            kt = tuple(it["kinds"])
            if per_kinds[kt] >= -(-per_shape[depth][sh] // b3.N_KIND_TUPLES[depth]) + 2:
                continue
            seen.add(it["prompt"])
            per_first[first] += 1
            per_kinds[kt] += 1
            got[sh] += 1
            it["name"] = f"{ID_PREFIX}-d{depth}p-{len(out):04d}"
            out.append(it)
    body = {"family": b3.FAMILY, "seed": SEED, "start_range": b3.START, "items": out}
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    Path(a.out).write_text(json.dumps(body, indent=1))
    by = Counter(f"d{it['depth']}:{b3.shape(it)}" for it in out)
    print(f"[candidates] {len(out)} -> {a.out}  {dict(sorted(by.items()))}")


def select(
    passed: list[dict[str, Any]],
    kept: list[dict[str, Any]],
    gone: list[dict[str, Any]],
    short: bool = False,
) -> list[dict[str, Any]]:
    """One new item per replaced question: its depth and shape where rule C1 allows the shape
    and a passer exists, else the least represented valid shape of that depth, else (depth 3
    only) of depth 2. Each is admitted by bank v3's rule C6 against the kept and chosen items;
    within a shape the passers are taken round-robin over step-kind tuples, in candidate order."""
    gold_n = Counter(int(v) for it in kept for v in it["intermediates"])
    new_gold: Counter[int] = Counter()
    first_used = {(it["start"], it["steps"][0]) for it in kept}
    first_value = {(it["start"], int(it["intermediates"][0])) for it in kept}
    chosen: list[dict[str, Any]] = []

    def bank_ok(it: dict[str, Any]) -> bool:
        inter = [int(g) for g in it["intermediates"]]
        return (
            (it["start"], it["steps"][0]) not in first_used
            and (it["start"], inter[0]) not in first_value
            and len(set(inter)) == len(inter)
            and all(
                gold_n[g] + 1 <= b3.GOLD_CAP and new_gold[g] + 1 <= b3.NEW_GOLD_CAP for g in inter
            )
        )

    queues: dict[tuple[int, str], list[dict[str, Any]]] = {}
    for depth, shapes in VALID.items():
        for sh in shapes:
            by: dict[tuple[str, ...], list[dict[str, Any]]] = defaultdict(list)
            for it in passed:
                if it["depth"] == depth and b3.shape(it) == sh:
                    by[tuple(it["kinds"])].append(it)
            q: list[dict[str, Any]] = []
            while any(by.values()):
                for k in sorted(by):
                    if by[k]:
                        q.append(by[k].pop(0))
            queues[(depth, sh)] = q

    def take(depth: int, sh: str) -> bool:
        q = queues[(depth, sh)]
        while q:
            it = q.pop(0)
            if bank_ok(it):
                first_used.add((it["start"], it["steps"][0]))
                first_value.add((it["start"], int(it["intermediates"][0])))
                for g in it["intermediates"]:
                    gold_n[int(g)] += 1
                    new_gold[int(g)] += 1
                chosen.append(it)
                return True
        return False

    def fill(depth: int) -> bool:
        cnt = Counter(b3.shape(i) for i in kept + chosen if i["depth"] == depth)
        return any(take(depth, sh) for sh in sorted(VALID[depth], key=lambda s: (cnt[s], s)))

    later = []
    for it in gone:  # the questions whose own shape a new item may have, first
        if not (b3.shape(it) in VALID[it["depth"]] and take(it["depth"], b3.shape(it))):
            later.append(it)
    for it in later:
        if not (fill(it["depth"]) or fill(2)):
            if short:  # the model passes too few chains: the bank stays short
                break
            raise SystemExit(f"no admissible passer left to replace {it['name']}")
    return sorted(chosen, key=lambda i: (i["depth"], i["name"]))


def dump(obj: Any) -> str:
    return json.dumps(obj, indent=1, ensure_ascii=False) + "\n"


def cmd_freeze(a: argparse.Namespace) -> None:
    raw = SOURCE.read_text()
    v3 = json.loads(raw)
    assert SOURCE != V3 or dump(v3) == raw, "items_v3.json is not in the writer's canonical form"
    gone = dropped(v3["items"])
    kept = [it for it in v3["items"] if it["name"] not in gone]
    cands = {it["name"]: it for it in json.loads(Path(a.candidates).read_text())["items"]}
    table = json.loads(Path(a.probes).read_text())
    outs: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for line in Path(a.samples).read_text().splitlines():
        if line.strip():
            r = json.loads(line)
            outs[r["key"]].append(r)
    graded = b3.grade_all(cands, table, outs)
    passed = [cands[n] for n in cands if n in graded and graded[n]["ok"] and habit_free(cands[n])]
    admitted = passed
    if SOURCE != V3:  # a set: a passer with a registered question's prompt or id is never taken
        taken, ids = registered_values("prompt"), registered_values("name")
        admitted = [it for it in passed if it["prompt"] not in taken and it["name"] not in ids]
        print(f"[freeze] {len(passed) - len(admitted)} passer(s) repeat a registered question")
    chosen = select(admitted, kept, [it for it in v3["items"] if it["name"] in gone], a.short)
    new = []
    for it in chosen:
        g = graded[it["name"]]["gate"]
        last = {k: g[k] for k in ("ok", "greedy_ok", "correct", "n", "perfect")}
        new.append({**it, "gate": {"last": last}})
        if "adapt" in v3:  # a per-model set marks what it generated
            new[-1]["adapt"] = {
                "origin": "generated",
                "change": "plan 0138: built under "
                "construction_v3, strict-gated and probe-gated on the subject",
            }
    items = [{k: v for k, v in it.items() if k != "mc"} for it in kept] + new
    mc = mcopt.build_mc(items, seed=MC_SEED)
    items = [{**it, "mc": mc[it["name"]]} for it in items]
    header = {k: v for k, v in v3.items() if k != "items"}
    registered = json.loads(V3.read_text())
    for key in ("construction_v3", "gate_v3"):  # the rules a new item is built and probed under
        header.setdefault(key, registered[key])
    if "adapt" in header:
        header["adapt"] = {**header["adapt"], "frozen": str(dt.date.today())}
    source_name = "v3" if SOURCE == V3 else "the earlier bank"
    depth_gone = Counter(it["depth"] for it in v3["items"] if it["name"] in gone)
    depth_new = Counter(it["depth"] for it in new)
    header.update(
        {
            "n": len(items),
            "version": 4,
            "supersedes": SOURCE.name,
            "selection": {
                **header["selection"],
                "habit_free": (
                    f"{source_name}'s {len(kept)} items with no habit number among their scored "
                    f"intermediates, in {source_name} order and unchanged but for their option "
                    "lists; the "
                    f"{len(gone)} with one (depth 2: {depth_gone[2]}, depth 3: {depth_gone[3]}) "
                    f"replaced by {len(new)} new seed-last plain chains (depth 2: "
                    f"{depth_new[2]}, depth 3: {depth_new[3]}) built under `construction_v3` "
                    f"plus `habit_free`, strict-gated and probe-gated on {a.model.split('/')[-1]}; "
                    "a replaced question keeps its depth and class shape where rule C1 allows the "
                    "shape"
                ),
                "dropped_v3": gone,
            },
            "habit_free": {
                "numbers": sorted(HABIT),
                "rule": HABIT_RULE,
                "applies": "no new item has one as an intermediate, no question of this bank has "
                "one as a scored intermediate, and none is a wrong option of any list",
            },
            "gate_habit_free": {
                **v2gen.GATE,
                "model": f"{a.model} (vLLM on Modal)",
                "probes": header["gate_v3"]["probes"],
                "n_candidates": len(cands),
                "n_graded": len(graded),
                "n_passed": {
                    f"depth_{d}": sum(1 for it in passed if it["depth"] == d) for d in (2, 3)
                },
            },
            "mc": {
                **header["mc"],
                "habit_free": "every list rebuilt by options.build_mc over this bank with the "
                f"habit numbers among the forbidden values, rng seed {MC_SEED}",
            },
        }
    )
    out = Path(a.out) if a.out else BANK
    if out.exists():
        raise SystemExit(f"{out} exists: a frozen bank is never rewritten (pass --out)")
    out.write_text(dump({**header, "items": items}))
    if a.gate_log:
        Path(a.gate_log).write_text(json.dumps(graded, indent=1))
    by = Counter(f"d{it['depth']}:{b3.shape(it)}" for it in new)
    print(f"[freeze] {len(kept)} kept + {len(new)} new -> {out}  new: {dict(sorted(by.items()))}")
    print(check(out) or "check: ok")


def check(path: Path = BANK) -> str:
    """Problems of a frozen bank file, one per line (empty = none)."""
    v3, bank = json.loads(SOURCE.read_text()), json.loads(path.read_text())
    items = bank["items"]
    bad: list[str] = []
    if dump(bank) != path.read_text():
        bad.append("not in the writer's canonical form")
    gone = dropped(v3["items"])
    kept = [it for it in v3["items"] if it["name"] not in gone]
    strip = lambda it: {k: v for k, v in it.items() if k != "mc"}  # noqa: E731
    if [strip(it) for it in items[: len(kept)]] != [strip(it) for it in kept]:
        bad.append("the kept items are not v3's, in v3 order")
    if bank["selection"]["dropped_v3"] != gone or set(gone) & {it["name"] for it in items}:
        bad.append("the drop table and the bank disagree")
    new = items[len(kept) :]
    names = [it["name"] for it in items]
    if len(new) != len(gone) or len(items) != bank["n"] != len(v3["items"]):
        bad.append("counts")
    if len(set(names)) != len(names) or len({it["prompt"] for it in items}) != len(items):
        bad.append("duplicate id or prompt")
    earlier = earlier_prompts(str(path)) | {it["prompt"] for it in v3["items"]}
    ids = registered_values("name") if SOURCE != V3 else set()  # a set's new ids are its own
    for it in new:
        own_id = it["name"].startswith(f"{ID_PREFIX}-") and it["name"] not in ids
        if it["prompt"] in earlier or not own_id:
            bad.append(f"{it['name']}: prompt or id of an earlier bank")
        vals, x = [], int(it["start"])
        for k, t in zip(it["kinds"], it["steps"], strict=True):
            x = b3.apply(k, b3.operand(t), x)
            vals.append(x)
        if vals != [*it["intermediates"], it["answer"]] or it["depth"] != len(vals):
            bad.append(f"{it['name']}: values")
        if it["prompt"] != b3.render(it["steps"], it["start"]):
            bad.append(f"{it['name']}: render")
        if v := b3.violations(it):
            bad.append(f"{it['name']}: {v}")
        g = it["gate"]["last"]
        if not (g["ok"] and g["greedy_ok"] and g["perfect"] and g["correct"] == g["n"] == 10):
            bad.append(f"{it['name']}: gate record")
    bad += [f"{it['name']}: habit intermediate" for it in items if not habit_free(it)]
    bad += [f"{it['name']}: {f}" for it in items if (f := b3.flaws(it))]
    for key, what in (
        (lambda it: (it["start"], it["steps"][0]), "(start, first step)"),
        (lambda it: (it["start"], int(it["intermediates"][0])), "(start, first intermediate)"),
    ):
        groups: dict[Any, list[str]] = defaultdict(list)
        for it in items:
            groups[key(it)].append(it["name"])
        new_names = {it["name"] for it in new}
        bad += [f"{g}: share {what}" for g in groups.values() if len(g) > 1 and set(g) & new_names]
    bad += [
        f"{it['name']}: {p}" for it in items for s in it["mc"] if (p := mcopt.check_slot(it, s))
    ]
    if {it["name"]: it["mc"] for it in items} != mcopt.build_mc(
        [strip(it) for it in items], seed=MC_SEED
    ):
        bad.append("the option lists are not what options.build_mc gives")
    ranks = Counter(mcopt.sorted_rank(s) for it in items for s in it["mc"])
    if max(ranks.values()) / sum(ranks.values()) > mcopt.MAX_RANK_SHARE:
        bad.append(f"sorted-rank share over {mcopt.MAX_RANK_SHARE}: {dict(ranks)}")
    return "\n".join(bad)


def main() -> None:
    global SOURCE, HABIT, HABIT_RULE, ID_PREFIX
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--source", type=Path, default=V3)
    ap.add_argument("--habit", type=Path, help="measured habit numbers (default: the registered)")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("candidates")
    c.add_argument("--out", required=True)
    c.add_argument("--scale", type=int, default=1)
    c.add_argument("--bank")
    r = sub.add_parser("requests")
    r.add_argument("--candidates", required=True)
    r.add_argument("--out", required=True)
    r.add_argument("--probes", required=True)
    f = sub.add_parser("freeze")
    f.add_argument("--candidates", required=True)
    f.add_argument("--probes", required=True)
    f.add_argument("--samples", required=True)
    f.add_argument("--out")
    f.add_argument("--gate-log")
    f.add_argument("--model", default="Qwen/Qwen3.6-27B")
    f.add_argument("--short", action="store_true")
    k = sub.add_parser("check")
    k.add_argument("--bank", type=Path, default=BANK)
    a = ap.parse_args()
    SOURCE = a.source
    if SOURCE != V3:
        ID_PREFIX = "chain-gated"
    if a.habit:
        measured = json.loads(a.habit.read_text())
        HABIT_RULE = measured["rule"]
        # the option rules read the module's list (options.forbidden)
        HABIT = mcopt.HABIT_NUMBERS = frozenset(int(n) for n in measured["numbers"])
    if a.cmd == "candidates":
        cmd_candidates(a)
    elif a.cmd == "requests":
        b3.cmd_requests(a)
    elif a.cmd == "freeze":
        cmd_freeze(a)
    elif bad := check(a.bank):
        raise SystemExit(bad)
    else:
        print("check: ok")


if __name__ == "__main__":
    main()
