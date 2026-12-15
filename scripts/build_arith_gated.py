"""Build the gated arithmetic_intermediates bank (``items_gated.json``) from bank v2, which stays
frozen.

What the gated bank changes (plan 0139):
- every question is gated on Qwen3.6-27B by ONE rule and stores its gate numbers: the greedy reply
  is correct, at least 8 of 10 sampled replies are correct, and no reply writes an intermediate;
- no hidden intermediate is a lens habit number (``HABIT``);
- ``fraccomp`` keeps one intermediate, ``a + b``: its second value ``(a + b) / c`` is not an
  integer and the model need not form it (the last factor is ``c * e``, so ``c`` cancels);
- a question that fails is replaced by a gated new question of the same variant;
- the variants ``fracsmall`` and ``subsubx`` are dropped (``DROPPED``) and their 76 slots go to
  eight of the other variants (``SIZES``), so the bank stays at 480;
- items carry only the fields code reads, plus ``gate`` (``tolerance`` is read by the
  adapted-set generator alone, ``wsbench.adapt.gen_arith``; the judge matches exactly).

Two steps, with the GPU job between them (replies are committed, so step 2 is reproducible):

    python scripts/build_arith_gated.py requests
    modal run -e agam scripts/arith_gate_modal.py \
        --requests evals/computational/arithmetic_intermediates/gate_replies/requests.jsonl \
        --out evals/computational/arithmetic_intermediates/gate_replies/replies.jsonl
    python scripts/build_arith_gated.py bank

A per-model set (``adapted/<model>/``) is rebuilt by the same two steps on its own bank and its
own model's replies and habit numbers:

    python scripts/build_arith_gated.py requests --source <the set's bank before the rebuild> \
        --also evals/computational/arithmetic_intermediates/items_gated.json \
        --gate-dir <dir> --habit <habit.json> --candidates 400
    modal run scripts/arith_gate_modal.py --model <hf id> --revision <sha> ...
    python scripts/build_arith_gated.py bank --source ... --also ... --gate-dir <dir> \
        --habit <habit.json> --out adapted/<model>/arithmetic_intermediates.json
    # write the set's report.json entry of the family (n_items = the rebuilt bank's), then:
    python scripts/build_arith_gated.py note --set adapted/<model>

``note`` writes the ``plan_0083`` note of that entry (``frac_note``): the rebuilt bank's header
lists ``frac`` under ``removed_variants``, and tests/test_arith_frac_removed.py then requires the
note. Nothing else of the rebuild writes it, and an entry written anew has lost the earlier one.

``--habit`` is a JSON file ``{"rule": text, "largest_share": {number: {"first_pick": share,
"in_first_five": share}}}`` measured on that model's lenses; ``--also`` banks add their questions
to the candidates, ahead of the generated ones; ``--tiers bank t1 t2`` also draws candidates from
the adapted-set generator's easier operand ranges, after the bank's own (for a variant the
source bank holds no question of, the ranges of the ``--also`` banks); ``--short`` lets a
variant keep fewer questions than its size when the model passes too few.
``--min-prompt-tokens N`` is the shortest render kept (default 34, the registered minimum of a
full read): a subject whose chat template is shorter than Qwen's renders the same prompts in
fewer tokens, its set records the span as ``adapt.min_grid_positions``, and the rebuilt bank
records its own shortest render there. A source bank whose items carry no pre-registered cell
(``cell.pos`` null, ``pos_qwen`` kept: a subject read at every position) keeps that shape.
"""

import argparse
import datetime as dt
import json
import random
import re
import sys
from pathlib import Path

from wsbench import gate_sampling
from wsbench.adapt import gate as adapt_gate
from wsbench.adapt import gen_arith, store

FAMILY = "arithmetic_intermediates"
DIR = Path(__file__).resolve().parents[1] / "evals/computational" / FAMILY
V2 = DIR / "items_v2.json"
GATED = DIR / "items_gated.json"
GATE_DIR = DIR / "gate_replies"
SEED = 20261128
CANDIDATES_PER_VARIANT = 100
MIN_SAMPLED_CORRECT = 8
MIN_PROMPT_TOKENS = 34  # EvalSpec.min_full_positions: the shortest render a full read accepts
DEFAULT_MIN_PROMPT_TOKENS = (
    MIN_PROMPT_TOKENS  # --min-prompt-tokens lowers it for a shorter template
)
TWO_INTERMEDIATES = ("fracint", "mulmid")  # both products / both quotients are forced
# Two variants are dropped (Agam, 2026-11-27); their 76 questions go to the eight variants
# below the three hard ones, 9 or 10 each.
DROPPED = {
    "fracsmall": "its intermediates are sums of two single digits, most of them habit numbers: "
    "5 of 16 questions were left, with answers 2 or 3 and a luck floor of 2 in 5",
    "subsubx": "a - (b - c) scored b - c, but the lenses named a - b more often (O-lens 9 "
    "against 4 of 60 on bank v2, luck floor 5): the model can go a - b + c and never form b - c",
}
SIZES = {  # v2 size + its share of the dropped variants' slots; 480 in all
    "absval": 25,
    "floordiv": 21,
    "fracadd": 63,
    "addmul": 43 + 10,
    "muladd": 35 + 10,
    "sign": 25 + 10,
    "signpair": 23 + 10,
    "fraccomp": 44 + 9,
    "fracint": 32 + 9,
    "mulmid": 33 + 9,
    "subsub": 60 + 9,
}
# Lens habit numbers. Rule: in the stored full runs of the five lenses (s3d-rl600,
# s3d-distill-step251, nla, jlens, logit_lens) on bank v2, judged with this eval's judge, a number
# is a habit number when for ANY lens it is the first pick on at least 5% of the questions, or
# among the first five picks on at least 10% of the questions, counting only questions whose
# intermediate it is not, in either of two runs of the judge. The larger share over lenses and
# runs is recorded below as (first pick, in the first five) and copied to the bank header.
HABIT_SHARES = {
    2: (0.092, 0.369),
    4: (0.033, 0.192),
    5: (0.023, 0.125),
    7: (0.035, 0.188),
    8: (0.025, 0.100),
    10: (0.010, 0.121),
    12: (0.073, 0.285),
    14: (0.021, 0.140),
    15: (0.027, 0.140),
    20: (0.025, 0.106),
    25: (0.015, 0.102),
    40: (0.056, 0.127),
    42: (0.410, 0.673),
    120: (0.031, 0.117),
    144: (0.021, 0.104),
}
HABIT = tuple(HABIT_SHARES)
HABIT_RULE = (
    "for any of the five lenses' stored full runs on bank v2 (s3d-rl600, "
    "s3d-distill-step251, nla, jlens, logit_lens; this eval's judge): the lens's first "
    "pick on >= 5% of the questions, or among its first five picks on >= 10%, counting "
    "only questions whose intermediate it is not, in either of two runs of the judge; no "
    "intermediate may be one"
)
ALSO: list[Path] = []  # other banks whose questions join the candidates (--also)
SHORT = False  # --short: a variant may keep fewer questions than its size
# --tiers: the operand ranges candidates are drawn from, in this order: the source bank's own,
# then the adapted-set generator's easier ranges (gen_arith.T1, T2) for a model that passes too
# few questions at the bank's ranges
TIERS = ["bank"]
FRAC_NOTE = (  # the plan_0083 note of a rebuilt set's report entry (``frac_note``)
    "the rebuilt bank never held a frac item (the variant is in the header's removed_variants "
    "only); the removal recorded on the bank before the rebuild is kept under before_rebuild"
)
KEPT_FIELDS = (
    "name", "variant", "expr", "prompt", "operands", "intermediates", "answer", "tolerance",
)  # fmt: skip


def intermediates(item: dict) -> list[str]:
    """The hidden intermediates the bank scores: both for the two-intermediate variants, else the
    first (``fraccomp`` and ``absval`` list a second, path-dependent value in the generator)."""
    xs = [str(x) for x in item["intermediates"]]
    return xs if item["variant"] in TWO_INTERMEDIATES else xs[:1]


def habit(item: dict) -> bool:
    return any(float(x) in HABIT for x in intermediates(item))


def candidates(header: dict, items: list[dict]) -> list[dict]:
    """Fresh questions of every variant, drawn from the variant's own operand ranges in bank v2
    with the generator's rules (``gen_arith.build``), never an expression v2 holds, never a
    habit number, in a fixed order."""
    ranges = gen_arith.ranges_from_bank(items)
    if ALSO:  # a variant the source bank holds no question of: its ranges in the --also banks
        also = [it for p in ALSO for it in json.loads(p.read_text(encoding="utf-8"))["items"]]
        ranges = {**gen_arith.ranges_from_bank(also), **ranges}
    seen = {it["expr"] for it in items}
    last = dict.fromkeys(header["variants"], 0)
    for it in items:
        last[it["variant"]] = max(last[it["variant"]], int(it["name"].rsplit("-", 1)[1]))
    out = []
    for path in ALSO:  # another bank's questions, as they are
        for it in json.loads(path.read_text(encoding="utf-8"))["items"]:
            if it["expr"] in seen or it["variant"] not in header["variants"]:
                continue
            seen.add(it["expr"])
            last[it["variant"]] = max(last[it["variant"]], int(it["name"].rsplit("-", 1)[1]))
            out.append({**it, "tolerance": header["variants"][it["variant"]]["tolerance"]})
    tiers = {"bank": ranges, "t1": gen_arith.T1, "t2": gen_arith.T2}
    for tier in TIERS:
        for variant in sorted(header["variants"]):
            rng = random.Random(
                f"{SEED}:{variant}" if tier == "bank" else f"{SEED}:{variant}:{tier}"
            )
            got = 0
            for _try in range(200_000):
                if got == CANDIDATES_PER_VARIANT:
                    break
                c = gen_arith.build(variant, rng, tiers[tier][variant], header)
                if c is None or c["expr"] in seen:
                    continue
                c["intermediates"] = intermediates(c)
                if habit(c) or len(set(c["intermediates"])) != len(c["intermediates"]):
                    continue
                seen.add(c["expr"])
                got += 1
                c["name"] = f"{variant}-{last[variant] + got:03d}"
                out.append(c)
            last[variant] += got
    return out


def write_requests() -> None:
    bank = json.loads(V2.read_text(encoding="utf-8"))
    header = {k: v for k, v in bank.items() if k != "items"}
    rows = [
        {
            "key": it["name"],
            "prompt": it["prompt"],
            "seed": gate_sampling.seed(FAMILY, it["name"]),
            "candidate": i >= len(bank["items"]),
            "item": {k: it[k] for k in KEPT_FIELDS},
        }
        for i, it in enumerate(bank["items"] + candidates(header, bank["items"]))
    ]
    GATE_DIR.mkdir(exist_ok=True)
    (GATE_DIR / "requests.jsonl").write_text(
        "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows), encoding="utf-8"
    )
    print(f"{len(rows)} requests ({sum(r['candidate'] for r in rows)} candidates)")


def correct(text: str, answer: str) -> bool:
    """The reply's first number equals the answer (the adapt gate's ``grade_number``)."""
    got = adapt_gate._num(adapt_gate.first_line(text))
    return got is not None and got == float(answer)


def gate_of(item: dict, reply: dict) -> dict:
    """The stored gate numbers of one question, and ``pass`` by the one rule."""
    texts = [reply["greedy"], *reply["sampled"]]
    sampled_correct = sum(correct(t, item["answer"]) for t in reply["sampled"])
    wrote = any(adapt_gate.writes_forbidden(t, intermediates(item)) for t in texts)
    greedy_ok = correct(reply["greedy"], item["answer"])
    return {
        "greedy_reply": reply["greedy"].strip(),
        "greedy_ok": greedy_ok,
        "sampled_correct": sampled_correct,
        "sampled": len(reply["sampled"]),
        "wrote_intermediate": wrote,
        "pass": greedy_ok and sampled_correct >= MIN_SAMPLED_CORRECT and not wrote,
    }


def frac_note(entry: dict, bank: dict) -> dict | None:
    """The ``plan_0083`` note the report entry ``entry`` of a set must carry for its bank
    ``bank`` (tests/test_arith_frac_removed.py): none when the header does not list ``frac``
    under ``removed_variants``; the entry's own for a bank this script did not build, and for a
    rebuilt bank whose note already counts its questions; else ``{"dropped_frac": 0, "before": n,
    "after": n, "note": FRAC_NOTE}`` with the note recorded before the rebuild (the entry's own,
    or the one under its ``before_rebuild``) as ``before_rebuild``."""
    old = entry.get("plan_0083")
    if "frac" not in bank.get("removed_variants", []):
        return None
    if bank.get("bank_version") != 3:  # not a bank of build_bank: its note is the set's own
        return old
    n = len(bank["items"])
    if any(it["variant"] == "frac" for it in bank["items"]):
        raise ValueError("the bank holds a frac question: the variant is retired")
    if entry.get("n_items") != n:
        raise ValueError(f"the entry counts {entry.get('n_items')} questions, the bank holds {n}")
    if old and old.get("dropped_frac") == 0 and old.get("before") == old.get("after") == n:
        return old
    old = old or (entry.get("before_rebuild") or {}).get("plan_0083")
    if old and old.get("note") == FRAC_NOTE:  # an earlier rebuild's: keep what it kept
        old = old.get("before_rebuild")
    note = {"dropped_frac": 0, "before": n, "after": n, "note": FRAC_NOTE}
    return {**note, "before_rebuild": old} if old else note


def write_note(set_dir: Path) -> dict | None:
    """Bring the ``plan_0083`` note of ``set_dir``'s report entry to ``frac_note`` (written only
    when it changes) and return it. The entry must exist and count the rebuilt bank."""
    bank = json.loads((set_dir / f"{FAMILY}.json").read_text(encoding="utf-8"))
    report = json.loads((set_dir / "report.json").read_text(encoding="utf-8"))
    entry = (report.get("families") or {}).get(FAMILY)
    if not entry:
        raise ValueError(f"{set_dir / 'report.json'} has no {FAMILY} entry: write it first")
    note = frac_note(entry, bank)
    if note != entry.get("plan_0083"):
        if note is None:
            del entry["plan_0083"]
        else:
            entry["plan_0083"] = note
        store.write_json(set_dir / "report.json", report)
    return note


def build_bank() -> None:
    bank = json.loads(V2.read_text(encoding="utf-8"))
    reqs = [
        json.loads(x) for x in (GATE_DIR / "requests.jsonl").read_text().splitlines() if x.strip()
    ]
    replies = {
        r["key"]: r for r in map(json.loads, (GATE_DIR / "replies.jsonl").read_text().splitlines())
    }
    meta = json.loads((GATE_DIR / "replies.meta.json").read_text())
    variants = {v: spec for v, spec in bank["variants"].items() if v not in DROPPED}
    # a set read at every position (wsbench.adapt: Subject.arith_all_positions): every item of
    # the source bank has cell.pos null and the 27B's offset under pos_qwen
    no_cell = all(
        isinstance(it.get("cell"), dict)
        and it["cell"].get("pos") is None
        and "pos_qwen" in it["cell"]
        for it in bank["items"]
    )
    # a set whose cells were re-anchored on the subject's own render (wsbench.adapt:
    # _restamp_arith_cells): its items carry the subject's offset as cell.pos and the 27B's as
    # pos_qwen; a rebuilt item takes the offset the source bank records for its 27B offset
    moved: dict[int, int] = {}
    if not no_cell and all(
        isinstance(it.get("cell"), dict) and "pos_qwen" in it["cell"] for it in bank["items"]
    ):
        seen: dict[int, set] = {}
        for it in bank["items"]:
            seen.setdefault(it["cell"]["pos_qwen"], set()).add(it["cell"]["pos"])
        if any(len(v) != 1 for v in seen.values()):
            sys.exit(f"the source bank maps one 27B cell offset to several offsets: {seen}")
        if any(v != {q} for q, v in seen.items()):
            moved = {q: next(iter(v)) for q, v in seen.items()}
    pool: dict[str, list[dict]] = {v: [] for v in variants}  # gated candidates, request order
    kept: dict[str, list[dict]] = {v: [] for v in variants}
    dropped: dict[str, str] = {}
    n_candidates_failed = 0
    for r in reqs:
        it = dict(r["item"])
        if it["variant"] in DROPPED:
            if not r["candidate"]:
                dropped[it["name"]] = "variant dropped"
            continue
        it["intermediates"] = intermediates(it)
        it["cell"] = dict(variants[it["variant"]]["cell"])
        if no_cell:  # as the source bank's items: no pre-registered cell on this subject
            it["cell"] = {**it["cell"], "pos": None, "pos_qwen": it["cell"]["pos"]}
        elif moved:  # as the source bank's items: the subject's own offset, the 27B's kept
            if it["cell"]["pos"] not in moved:
                sys.exit(f"{it['name']}: the source bank has no offset for cell {it['cell']}")
            it["cell"] = {
                **it["cell"],
                "pos": moved[it["cell"]["pos"]],
                "pos_qwen": it["cell"]["pos"],
            }
        it["role"] = variants[it["variant"]]["role"]
        it["gate"] = gate_of(it, replies[r["key"]])
        ok = it["gate"]["pass"] and replies[r["key"]]["n_prompt_tokens"] >= MIN_PROMPT_TOKENS
        if r["candidate"]:
            if ok and not habit(it):
                pool[it["variant"]].append(it)
            else:
                n_candidates_failed += 1
        elif habit(it):
            dropped[it["name"]] = "habit number"
        elif not ok:
            g = it["gate"]
            dropped[it["name"]] = (
                "wrote an intermediate"
                if g["wrote_intermediate"]
                else "greedy reply wrong"
                if not g["greedy_ok"]
                else f"{g['sampled_correct']} of {g['sampled']} sampled replies correct"
            )
        else:
            kept[it["variant"]].append(it)
    # fill every variant to its size with gated candidates, in request order
    items, added = [], {}
    for v in variants:
        need = SIZES[v] - len(kept[v])
        if not 0 <= need <= len(pool[v]) and not (SHORT and need > 0):
            sys.exit(f"{v}: {need} new questions needed, {len(pool[v])} gated candidates")
        new = pool[v][:need]
        added[v] = [it["name"] for it in new]
        variants[v]["n_items"] = len(kept[v]) + len(new)
        items += sorted(kept[v] + new, key=lambda it: it["name"])
    reasons: dict[str, int] = {}
    for why in dropped.values():
        why = "fewer than 8 of 10 sampled replies correct" if "sampled" in why else why
        reasons[why] = reasons.get(why, 0) + 1
    header = {
        "family": FAMILY,
        "bank_version": 3,
        "supersedes": f"{V2.name} (frozen; plan 0139)",
        "source": bank["source"]
        + "; gated bank (scripts/build_arith_gated.py): "
        + ("bank v2" if V2.name == "items_v2.json" else "the earlier bank")
        + "'s questions re-gated, failures "
        "and habit-number "
        "questions replaced within their variant by gen_arith candidates, fracsmall and subsubx "
        "dropped and their slots filled the same way in eight other variants",
        "variants": variants,
        "tolerance_note": "variants[*].tolerance is the adapted-set generator's separation rule "
        "(wsbench.adapt.gen_arith); the judge matches exactly and never reads it",
        "removed_variants": sorted([*bank["removed_variants"], *DROPPED]),
        "removed_variant_notes": {
            **bank["removed_variant_notes"],
            **{v: f"removed 2026-11-27 (Agam, plan 0139): {why}" for v, why in DROPPED.items()},
        },
        "read": "every position of the rendered prompt (bare prompt through the chat template "
        "with an empty think block) at the 11 grid layers 20..60; "
        "cell = the variant's pre-registered (layer, offset from the end of the render) read by "
        "opts=cells=frozen,aggregate=native"
        + (
            "; this subject has no pre-registered cell (cell.pos null, the 27B's offset kept as "
            "pos_qwen): judge with opts=cells=all"
            if no_cell
            else "; cell.pos is the offset on this subject's own render, as the set's bank before "
            "this build recorded it (the 27B's offset kept as pos_qwen; variants[*].cell holds the "
            "27B's)"
            if moved
            else ""
        ),
        "intermediates": "one hidden intermediate per question, except fracint and mulmid, whose "
        "two quotients / products are both forced by the expression and both required; fraccomp "
        "scores a + b only",
        "gate": {
            "rule": "greedy reply correct AND at least 8 of 10 sampled replies correct AND no "
            "reply (greedy or sampled) writes an intermediate; a reply is correct when the first "
            "number of its first line equals the answer",
            "model": meta["model"],
            "revision": meta["revision"],
            "thinking": "off",
            "sampling": meta["sampling"],
            "max_tokens": meta["max_tokens"],
            "requests": len(reqs),
            "candidates": sum(r["candidate"] for r in reqs),
            "candidates_failed": n_candidates_failed,
        },
        "habit_numbers": {
            "rule": HABIT_RULE,
            "numbers": list(HABIT),
            "largest_share": {
                str(n): {"first_pick": a, "in_first_five": b} for n, (a, b) in HABIT_SHARES.items()
            },
        },
        "v2_questions": {
            "kept": sum(len(x) for x in kept.values()),
            "replaced": len(dropped),
            "replaced_by_reason": dict(sorted(reasons.items())),
            "replaced_ids": dict(sorted(dropped.items())),
            "added_ids": added,
        },
    }
    if "adapt" in bank:  # a per-model set: its record, and the date of this build
        header["adapt"] = {**bank["adapt"], "frozen": str(dt.date.today())}
        shortest = min(
            (replies[it["name"]]["n_prompt_tokens"] for it in items),
            default=DEFAULT_MIN_PROMPT_TOKENS,
        )
        if shortest < DEFAULT_MIN_PROMPT_TOKENS:  # the span a full read of this set accepts
            header["adapt"]["min_grid_positions"] = shortest
    for it in items:
        it["gate"] = {k: v for k, v in it["gate"].items() if k != "pass"}
    GATED.write_text(
        json.dumps({**header, "items": items}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(header["v2_questions"] | {"replaced_ids": len(dropped)}, indent=1)[:2000])
    print({v: (len(kept[v]), len(added[v]), len(pool[v])) for v in variants})
    if "adapt" in bank:
        print("a per-model set: write its report.json entry, then run `note --set <the set>`")


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not re.fullmatch("requests|bank|note", cmd):
        sys.exit(__doc__)
    if cmd == "note":
        ap = argparse.ArgumentParser()
        ap.add_argument("--set", type=Path, required=True, dest="set_dir", help="adapted/<model>")
        try:
            print(json.dumps(write_note(ap.parse_args(sys.argv[2:]).set_dir), indent=1))
        except ValueError as e:
            sys.exit(str(e))
        sys.exit(0)
    ap = argparse.ArgumentParser()
    ap.add_argument("--source", type=Path, default=V2, help="the bank whose questions are gated")
    ap.add_argument("--also", type=Path, nargs="*", default=[])
    ap.add_argument("--out", type=Path, default=GATED)
    ap.add_argument("--gate-dir", type=Path, default=GATE_DIR)
    ap.add_argument("--habit", type=Path, help="measured habit numbers (default: HABIT_SHARES)")
    ap.add_argument("--candidates", type=int, default=CANDIDATES_PER_VARIANT)
    ap.add_argument("--short", action="store_true")
    ap.add_argument("--tiers", nargs="*", choices=("bank", "t1", "t2"), default=TIERS)
    ap.add_argument("--min-prompt-tokens", type=int, default=MIN_PROMPT_TOKENS)
    a = ap.parse_args(sys.argv[2:])
    V2, GATED, GATE_DIR, ALSO, SHORT = a.source, a.out, a.gate_dir, a.also, a.short
    CANDIDATES_PER_VARIANT, TIERS = a.candidates, a.tiers
    MIN_PROMPT_TOKENS = a.min_prompt_tokens
    if a.habit:
        measured = json.loads(a.habit.read_text(encoding="utf-8"))
        HABIT_RULE = measured["rule"]
        HABIT_SHARES = {
            (int(n) if float(n).is_integer() else float(n)): (s["first_pick"], s["in_first_five"])
            for n, s in measured["largest_share"].items()
        }
        HABIT = tuple(HABIT_SHARES)
    write_requests() if cmd == "requests" else build_bank()
