"""relational_multihop, the gated-pair bank: member b of every pair states its second hop first,
and every scene is gated on the model and on an options-only guesser.

    python scripts/build_relational_gated_pairs.py requests   # -> gate_records/requests.jsonl
    modal run -e agam scripts/relational_gate_modal.py \
        --requests <gate_records>/requests.jsonl --out <gate_records>/replies.jsonl
    python scripts/build_relational_gated_pairs.py pool       # -> gate_records/pool.json
    # with pool.json as the bank: wsbench baseline kind=lucky_guessing variant=blind draws=5;
    # its picks per item -> gate_records/options_only.jsonl ({"key", "hits", "of"})
    python scripts/build_relational_gated_pairs.py bank       # -> items_gated_pairs.json

A per-model set (``adapted/<model>/``): the same steps with ``--gate-dir <dir>`` (the gate
records of that model), ``--also <the set's bank before the rebuild>`` (its scenes join the
candidates, member b rewritten with its second hop first), ``--candidates N``, the gate script's
``--model`` / ``--revision``, and for the last step ``--out adapted/<model>/relational_multihop.json
--adapt`` (each item records whether it is a scene of the registered bank) and ``--short`` (keep
what passes when fewer than 50 scenes do). ``--keep-guessed`` keeps the scenes the options-only
guesser picks (each item still records its numbers), for a set that reports the guesser's rate
beside its scores instead of dropping what it guesses.
"""

import argparse
import json
import random
import re
import zlib
from pathlib import Path

from wsbench.adapt.generate import relational_scene, relational_stimulus
from wsbench.registry import REPO_ROOT, family_rel

ROOT = REPO_ROOT / family_rel("relational_multihop")
GATE_DIR = ROOT / "gate_records"
OUT = ROOT / "items_gated_pairs.json"
ALSO: list[Path] = []  # other banks whose scenes join the candidates (--also)
SHORT = False  # --short: fewer than N_SCENES scenes may be kept
ADAPT = False  # --adapt: a per-model set's items record their origin
KEEP_GUESSED = False  # --keep-guessed: the options-only numbers are recorded, no scene is dropped
N_SCENES = 50
N_CANDIDATES = 1500  # new scenes drawn, in this order, as replacements
SEED = 20261128
MIN_SAMPLED = 8  # of the ten sampled continuations
# the mix: the gate alone keeps mostly the few relation pairs the model composes most reliably,
# so a relation word is in at most this many scenes, and each word with a passing scene in at
# least MIN_PER_WORD (kinship has five words, and "parent" rarely passes: its cap is higher)
MAX_PER_PROFESSIONAL = 6
MAX_PER_KINSHIP = 12
MIN_PER_WORD = 2
# the options-only gate: a guesser shown only an item's option list picks some golds from
# plausibility alone ("spouse's doctor", "child's tutor"); a scene is dropped when the guesser
# picks the gold of either member in this many of its five draws
MAX_GUESSED = 2


def completes(text: str, gold: str) -> bool:
    """The continuation starts with the gold chain and the chain ends there ("landlord's
    sibling's" and "landlord's sibling-in-law" are other chains)."""
    t = text.replace(chr(0x2019), "'").strip().lower()  # a curly apostrophe
    return t.startswith(gold) and not re.match(r"['\w-]", t[len(gold) :])


def scenes() -> list[tuple[bool, list[dict]]]:
    """``(candidate, [a, b])`` per scene: the first bank's 50 scenes with member b's sentences
    swapped,
    then the candidate scenes in draw order (ids from rel-s50)."""
    v1 = json.loads((ROOT / "items.json").read_text(encoding="utf-8"))
    out: list[tuple[bool, list[dict]]] = []
    seen = set()
    for a, b in zip(v1[::2], v1[1::2], strict=True):
        assert a["scene"] == b["scene"] and a["id"].endswith("-a") and b["id"].endswith("-b")
        b = {**b, "stimulus": relational_stimulus(b["names"], b["hop1"], b["hop2"], "swapped")}
        out.append((False, [{**a, "text_order": "chain"}, {**b, "text_order": "swapped"}]))
        seen.add((*a["names"], a["hop1"], a["hop2"]))
    rng = random.Random(SEED)
    while len(out) < N_SCENES + N_CANDIDATES:
        pair = relational_scene(rng, {"text_order": "b_swapped"})
        if pair is None or (key := (*pair[0]["names"], pair[0]["hop1"], pair[0]["hop2"])) in seen:
            continue
        seen.add(key)
        scene = f"s{len(out):02d}"
        items = []
        for it in pair:
            it = {k: v for k, v in it.items() if k != "scene_key"}
            items.append({"id": f"rel-{scene}-{it.pop('_suffix')}", "scene": scene, **it})
        out.append((True, items))
    given = []  # another bank's scenes (--also), member b with its second hop first
    for path in ALSO:
        bank = json.loads(path.read_text(encoding="utf-8"))
        for a, b in zip(bank[::2], bank[1::2], strict=True):
            assert a["scene"] == b["scene"] and a["id"].endswith("-a") and b["id"].endswith("-b")
            if (key := (*a["names"], a["hop1"], a["hop2"])) in seen:
                continue
            seen.add(key)
            fields = ("id", "scene", "stimulus", "names", "hop1", "hop2", "gold", "gold_alt")
            a, b = ({k: it[k] for k in (*fields, "flipped")} for it in (a, b))
            b["stimulus"] = relational_stimulus(b["names"], b["hop1"], b["hop2"], "swapped")
            given.append((True, [{**a, "text_order": "chain"}, {**b, "text_order": "swapped"}]))
    return out[:N_SCENES] + given + out[N_SCENES:]


def write_requests() -> None:
    GATE_DIR.mkdir(exist_ok=True)
    rows = [
        {
            "key": it["id"],
            "prompt": it["stimulus"],
            "seed": zlib.crc32(f"{SEED}:{it['id']}".encode()),
            "candidate": candidate,
            "item": it,
        }
        for candidate, pair in scenes()
        for it in pair
    ]
    text = "".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows)
    (GATE_DIR / "requests.jsonl").write_text(text, encoding="utf-8")
    print(f"{len(rows)} requests -> {GATE_DIR / 'requests.jsonl'}")


def model_passing() -> tuple[list[list[dict]], int]:
    """The scenes whose two members the model completes (the first bank's first, in gate order),
    each
    item with its ``gate`` numbers; and the number of scenes gated."""
    reqs = [json.loads(x) for x in (GATE_DIR / "requests.jsonl").read_text().splitlines()]
    replies = {
        # split on "\n" only: a continuation may hold U+2028, which str.splitlines() breaks on
        r["key"]: r
        for r in map(json.loads, filter(None, (GATE_DIR / "replies.jsonl").read_text().split("\n")))
    }
    passing: list[list[dict]] = []
    for a, b in zip(reqs[::2], reqs[1::2], strict=True):
        pair = []
        for r in (a, b):
            it, rep = r["item"], replies[r["key"]]
            gate = {
                "greedy": completes(rep["greedy"], it["gold"]),
                "sampled": sum(completes(s, it["gold"]) for s in rep["sampled"]),
                "of": len(rep["sampled"]),
            }
            pair.append({**it, "gate": gate})
        if all(it["gate"]["greedy"] and it["gate"]["sampled"] >= MIN_SAMPLED for it in pair):
            passing.append(pair)
    return passing, len(reqs) // 2


def write_pool() -> None:
    passing, n = model_passing()
    items = [it for pair in passing for it in pair]
    out = GATE_DIR / "pool.json"
    out.write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"{len(passing)} of {n} gated scenes pass the model gate -> {out}")


def write_bank() -> None:
    passing, n = model_passing()
    guessed = {
        r["key"]: r
        for r in map(json.loads, (GATE_DIR / "options_only.jsonl").read_text().splitlines())
    }
    unguessed: list[list[dict]] = []
    for pair in passing:
        for it in pair:
            g = guessed[it["id"]]
            it["gate"]["options_only"] = {"guessed": g["hits"], "of": g["of"]}
        if KEEP_GUESSED or all(it["gate"]["options_only"]["guessed"] <= MAX_GUESSED for it in pair):
            unguessed.append(pair)
    chosen = select(unguessed)
    if len(chosen) != N_SCENES and not SHORT:
        raise SystemExit(f"only {len(chosen)} scenes selected; draw more candidates")
    items = [it for pair in chosen for it in pair]
    if ADAPT:
        registered = {it["id"] for it in json.loads((ROOT / "items_gated_pairs.json").read_text())}
        for it in items:
            it["adapt"] = {"origin": "original" if it["id"] in registered else "generated"}
    out = OUT
    out.write_text(json.dumps(items, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    first = {it["scene"] for it in json.loads((ROOT / "items.json").read_text(encoding="utf-8"))}
    n_first = sum(pair[0]["scene"] in first for pair in chosen)
    print(
        f"{len(passing)} of {n} gated scenes pass the model gate, {len(unguessed)} of them the "
        f"options-only gate; {n_first} scenes of the first bank and {len(chosen) - n_first} new "
        f"ones selected -> {out}"
    )


def select(passing: list[list[dict]]) -> list[list[dict]]:
    """N_SCENES passing scenes under the per-word caps: first each relation word's first
    MIN_PER_WORD passing scenes, then the earliest scenes that fit, both word by word from the
    rarest word to the commonest (so a rare word is not crowded out by the caps of the others)."""
    words = [w for pair in passing for w in (pair[0]["hop1"], pair[0]["hop2"])]
    count = dict.fromkeys(words, 0)
    chosen: dict[str, list[dict]] = {}

    def fits(pair: list[dict]) -> bool:
        pro, kin = pair[0]["hop1"], pair[0]["hop2"]
        return (
            pair[0]["scene"] not in chosen
            and len(chosen) < N_SCENES
            and count[pro] < MAX_PER_PROFESSIONAL
            and count[kin] < MAX_PER_KINSHIP
        )

    def take(pair: list[dict]) -> None:
        chosen[pair[0]["scene"]] = pair
        count[pair[0]["hop1"]] += 1
        count[pair[0]["hop2"]] += 1

    rarest_first = sorted(count, key=lambda w: (words.count(w), w))
    for word in rarest_first:
        for pair in passing:
            if count[word] >= MIN_PER_WORD:
                break
            if word in (pair[0]["hop1"], pair[0]["hop2"]) and fits(pair):
                take(pair)
    for word in rarest_first:
        for pair in passing:
            if word in (pair[0]["hop1"], pair[0]["hop2"]) and fits(pair):
                take(pair)
    return [pair for pair in passing if pair[0]["scene"] in chosen]


if __name__ == "__main__":
    p = argparse.ArgumentParser()
    steps = {"requests": write_requests, "pool": write_pool, "bank": write_bank}
    p.add_argument("step", choices=list(steps))
    p.add_argument("--gate-dir", type=Path, default=GATE_DIR)
    p.add_argument("--out", type=Path, default=OUT)
    p.add_argument("--also", type=Path, nargs="*", default=[])
    p.add_argument("--candidates", type=int, default=N_CANDIDATES)
    p.add_argument("--short", action="store_true")
    p.add_argument("--adapt", action="store_true")
    p.add_argument("--keep-guessed", action="store_true")
    a = p.parse_args()
    GATE_DIR, OUT, ALSO, N_CANDIDATES = a.gate_dir, a.out, a.also, a.candidates
    SHORT, ADAPT, KEEP_GUESSED = a.short, a.adapt, a.keep_guessed
    steps[a.step]()
