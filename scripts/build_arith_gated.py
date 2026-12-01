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
"""

import json
import random
import re
import sys
from pathlib import Path

from wsbench import gate_sampling
from wsbench.adapt import gate as adapt_gate
from wsbench.adapt import gen_arith

FAMILY = "arithmetic_intermediates"
DIR = Path(__file__).resolve().parents[1] / "evals/computational" / FAMILY
V2 = DIR / "items_v2.json"
GATED = DIR / "items_gated.json"
GATE_DIR = DIR / "gate_replies"
SEED = 20261128
CANDIDATES_PER_VARIANT = 100
MIN_SAMPLED_CORRECT = 8
MIN_PROMPT_TOKENS = 34  # EvalSpec.min_full_positions: the shortest render a full read accepts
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
    seen = {it["expr"] for it in items}
    last = dict.fromkeys(header["variants"], 0)
    for it in items:
        last[it["variant"]] = max(last[it["variant"]], int(it["name"].rsplit("-", 1)[1]))
    out = []
    for variant in sorted(header["variants"]):
        rng = random.Random(f"{SEED}:{variant}")
        got = 0
        for _try in range(200_000):
            if got == CANDIDATES_PER_VARIANT:
                break
            c = gen_arith.build(variant, rng, ranges[variant], header)
            if c is None or c["expr"] in seen:
                continue
            c["intermediates"] = intermediates(c)
            if habit(c) or len(set(c["intermediates"])) != len(c["intermediates"]):
                continue
            seen.add(c["expr"])
            got += 1
            c["name"] = f"{variant}-{last[variant] + got:03d}"
            out.append(c)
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
        if not 0 <= need <= len(pool[v]):
            sys.exit(f"{v}: {need} new questions needed, {len(pool[v])} gated candidates")
        new = pool[v][:need]
        added[v] = [it["name"] for it in new]
        variants[v]["n_items"] = SIZES[v]
        items += sorted(kept[v] + new, key=lambda it: it["name"])
    reasons: dict[str, int] = {}
    for why in dropped.values():
        why = "fewer than 8 of 10 sampled replies correct" if "sampled" in why else why
        reasons[why] = reasons.get(why, 0) + 1
    header = {
        "family": FAMILY,
        "bank_version": 3,
        "supersedes": "items_v2.json (frozen; plan 0139)",
        "source": bank["source"]
        + "; gated bank (scripts/build_arith_gated.py): bank v2's questions re-gated, failures "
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
        "opts=cells=frozen,aggregate=native",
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
            "rule": "for any of the five lenses' stored full runs on bank v2 (s3d-rl600, "
            "s3d-distill-step251, nla, jlens, logit_lens; this eval's judge): the lens's first "
            "pick on >= 5% of the questions, or among its first five picks on >= 10%, counting "
            "only questions whose intermediate it is not, in either of two runs of the judge; no "
            "intermediate may be one",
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
    for it in items:
        it["gate"] = {k: v for k, v in it["gate"].items() if k != "pass"}
    GATED.write_text(
        json.dumps({**header, "items": items}, indent=1, ensure_ascii=False) + "\n",
        encoding="utf-8",
    )
    print(json.dumps(header["v2_questions"] | {"replaced_ids": len(dropped)}, indent=1)[:2000])
    print({v: (len(kept[v]), len(added[v]), len(pool[v])) for v in variants})


if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else ""
    if not re.fullmatch("requests|bank", cmd):
        sys.exit(__doc__)
    write_requests() if cmd == "requests" else build_bank()
