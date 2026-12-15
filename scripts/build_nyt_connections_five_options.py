"""Build nyt_connections' five-option bank from its first bank (``items.json``).

Per slot the options are Qwen's label, the NYT label the first bank kept for it (the group
sharing the most words), and red-herring labels up to five in all. A red herring is an
Opus-written wrong group of four of the puzzle's words that shares at least two words with the
slot's group, is no NYT group, and has a connection name; the first bank's own herring labels
come first. Dropped from the first bank: the label taken from another puzzle (off topic) and
every herring label equal to an NYT group name of the slot's own puzzle. Every label is upper
case. A same-meaning check (the bank's ``EQUIV`` prompt, verbatim) drops a herring that names
the connection of Qwen's label, of any NYT group of the puzzle (shown or not), or of a herring
already kept.

Claude replies are cached in ``--work`` (they hold puzzle words: keep that folder outside the
repository). ``--llm none`` asks nothing and builds from the cache.

    WSB_CACHE=... python scripts/build_nyt_connections_five_options.py --work <dir> [--llm none]

``--bank <file> --out <file>`` builds from another bank in the first bank's shape (a per-model
bank, ``adapted/<model>/nyt_connections.json``: the label of role ``qwen`` is that model's own).
"""

import argparse
import functools
import hashlib
import json
from collections import Counter
from collections.abc import Callable, Sequence
from pathlib import Path
from typing import Any

from wsbench import nyt
from wsbench.adapt import nyt_connections as adapt
from wsbench.adapt.selfans import JsonCache, pmap

REPO = Path(__file__).resolve().parents[1]
BANK_DIR = REPO / "evals/logical_processing/nyt_connections"
N_OPTIONS = 5
ASK_EXTRA = 3  # herrings asked for beyond the ones still needed (some fail a check)
ROUNDS = 3  # at most this many herring requests per slot
FROZEN = "2026-11-30"
# as in build_nyt_connections_bank.py; "origin" is a field name of a per-model bank's `adapt` block
SCHEMA_KEYS = frozenset({"pilot", "contract", "origin"})

HERRING = """Here is an NYT Connections puzzle and its correct solution.

Words: {words}

Correct solution:
{gold}

A solver formed this group: {members}
and named its connection: {label}

Write {n} plausible INCORRECT groups that a solver who falls for the puzzle's red herrings could form instead of it. Each must be 4 of the 16 words (spelled exactly as given), share at least 2 words with the solver's group, and differ from every group of the correct solution. Name each group's connection the way this solver names connections: the same kind of name as the solver's own (a plain category of things or meanings when the solver's name is one; a letter, spelling, hidden-word or fill-in-the-blank pattern only when the solver's name is one), about as long, in upper case, and as natural as a name the solver would give. The {n} connections must be clearly different ideas from each other and from these: {avoid}. Reply with JSON only: {{"groups": ["CONNECTION: WORD, WORD, WORD, WORD", ({n} lines)]}}"""  # noqa: E501

Ask = Callable[[str], Any]


name_index = functools.cache(adapt.name_index)  # folded NYT group name -> where it occurs


class Missing(SystemExit):
    """A reply the build needs is not in the cache and no model was given."""


def cached(path: Path, live: Ask | None) -> Ask:
    """``prompt -> JSON`` from the cache file, else from ``live`` (stored when not None)."""
    cache = JsonCache(path)

    def ask(prompt: str) -> Any:
        key = hashlib.sha256(prompt.encode()).hexdigest()
        if key in cache.d:
            return cache.d[key]
        if live is None:
            raise Missing(f"no cached reply for a prompt of this build ({path}); run with --llm")
        js = live(prompt)
        if js is not None:
            cache.put(key, js)
        return js

    return ask


def same(pairs: Sequence[tuple[str, Sequence[str]]], ask: Ask) -> list[list[bool]]:
    """The same-meaning check, per ``(anchor, labels)``: which labels name the anchor's
    connection. Every prompt is asked before any reply is read (the asks are independent)."""
    prompts = [
        adapt.EQUIV.format(
            qwen=anchor, labels="\n".join(f"{j + 1}. {lab}" for j, lab in enumerate(labels))
        )
        for anchor, labels in pairs
    ]
    out = []
    for (anchor, labels), js in zip(pairs, [ask(p) for p in prompts], strict=True):
        if not adapt.valid_equiv(len(labels))(js):
            raise SystemExit(f"same-meaning check: no usable reply for {anchor!r}")
        out.append([bool(x) for x in js["same"]])
    return out


def herring_lines(js: Any) -> list[str]:
    got = js.get("groups") if isinstance(js, dict) else None
    if not isinstance(got, list):
        raise SystemExit("herring request: no usable reply")
    return [str(x) for x in got]


def slot_options(item: dict[str, Any], slot: dict[str, Any], ask: Ask, stats: Counter) -> list:
    """One slot's five options: qwen, gold (when the first bank kept it), then herrings."""
    nid = int(item["nyt_id"])
    words, groups = nyt.words(nid), nyt.puzzle(nid)["groups"]
    mine = adapt.fset(nyt.members(nid, slot["members"]))
    own_names = {nyt.fold_label(g["name"]) for g in groups}
    gold_sets = [adapt.fset(g["members"]) for g in groups]
    index = name_index()
    keep = [o for o in slot["options"] if o["role"] in ("qwen", "gold")]
    anchors = [nyt.option_label(o, nid) for o in keep]
    need = N_OPTIONS - len(keep)
    other_qwen = {
        nyt.fold_label(nyt.option_label(o, nid))
        for s in item["mc"]
        for o in s["options"]
        if o["role"] == "qwen" and s["slot"] != slot["slot"]
    }
    shown = {nyt.fold_label(a) for a in anchors}
    seen = shown | own_names | other_qwen
    # the puzzle's NYT group names that are not options: a herring that means the same as one
    # of them names a real grouping of the puzzle, which the readouts may well state
    hidden = [g["name"] for g in groups if nyt.fold_label(g["name"]) not in shown]
    pool: list[str] = []  # candidate herring labels, the first bank's first

    def offer(label: str) -> bool:
        f = nyt.fold_label(label)
        if not f or f in seen:
            return False
        seen.add(f)
        pool.append(label.upper())
        return True

    for o in slot["options"]:
        if o["role"] != "alt":
            continue
        if "label" not in o and "nyt_id" not in o:
            stats["first_bank_alt_own_puzzle_nyt_name_dropped"] += 1
        elif offer(nyt.option_label(o, nid)):
            stats["first_bank_alt_kept_as_candidate"] += 1
    kept: list[str] = []

    def settle() -> None:
        """Move pool labels into ``kept``, in order, unless Qwen's label, an NYT group name of
        the puzzle, a kept herring or an earlier pool label that was kept means the same."""
        rest = list(pool)
        pool.clear()
        if not rest:
            return
        heads = [*anchors, *hidden, *kept]
        flags = same(
            [(h, rest) for h in heads] + [(rest[j], rest[j + 1 :]) for j in range(len(rest) - 1)],
            ask,
        )
        dropped = {j for row in flags[: len(heads)] for j, sm in enumerate(row) if sm}
        for j, label in enumerate(rest):
            if j in dropped:
                stats["same_meaning_dropped"] += 1
            elif len(kept) < need:
                kept.append(label)
                later = flags[len(heads) + j] if j < len(rest) - 1 else []
                dropped |= {j + 1 + t for t, sm in enumerate(later) if sm}

    for _round in range(ROUNDS):
        n = need - len(kept) + ASK_EXTRA
        avoid = "; ".join([*anchors, *kept, *pool, *(g["name"] for g in groups)])
        prompt = HERRING.format(
            words=", ".join(words),
            gold=adapt.fmt_answer(groups),
            members=", ".join(nyt.members(nid, slot["members"])),
            label=anchors[0],
            n=n,
            avoid=avoid,
        )
        stats["herring_requests"] += 1
        for g in adapt.parse_answer("\n".join(herring_lines(ask(prompt))), words):
            hs = adapt.fset(g["members"])
            ok = len(hs) == 4 and len(g["members"]) == 4 and not g["extra"]
            ok = ok and len(hs & mine) >= 2 and hs != mine and hs not in gold_sets
            if not ok:
                stats["herring_invalid_group"] += 1
            elif nyt.fold_label(g["name"]) in index:
                stats["herring_nyt_name_dropped"] += 1
            elif not offer(g["name"]):
                stats["herring_duplicate_label"] += 1
        settle()
        if len(kept) >= need:
            break
    out = [dict(o) for o in keep]
    for o in out:
        if "label" in o:
            o["label"] = o["label"].upper()
    out += [adapt.as_option("alt", lab, nid, index) for lab in kept]
    stats[f"slots_with_{len(out)}_options"] += 1
    return out


def build(
    first: dict[str, Any],
    ask: Ask,
    stats: Counter,
    workers: int = 16,
    source: Path = BANK_DIR / "items.json",
) -> dict[str, Any]:
    jobs = [(it, s) for it in first["items"] for s in it["mc"]]
    done = pmap(lambda j: slot_options(j[0], j[1], ask, stats), jobs, workers)
    by_slot = {(it["id"], s["slot"]): o for (it, s), o in zip(jobs, done, strict=True)}
    items = [
        {**it, "mc": [{**s, "options": by_slot[(it["id"], s["slot"])]} for s in it["mc"]]}
        for it in first["items"]
    ]
    header = {k: v for k, v in first.items() if k != "items"}
    header["version"] = 2
    header["frozen"] = FROZEN
    header["options"] = (
        f"per slot, {N_OPTIONS} labels about the puzzle's own words: Qwen's label (role qwen) + "
        "the label of the NYT group sharing the most words (gold; absent when it names Qwen's "
        "connection, as in the first bank) + red-herring labels (alt): Opus-written wrong groups "
        "of four of the puzzle's words sharing >= 2 words with the slot's group, never an NYT "
        "group, the first bank's herring labels first. No label from another puzzle, no NYT group "
        "name of the "
        "slot's own puzzle other than gold, no label of Qwen's other groups. A herring naming "
        "the connection of Qwen's label, of gold or of a kept herring is dropped (the EQUIV "
        "prompt). Every label is upper case. A label that folds equal to an NYT group name of "
        "another puzzle is a reference ({role, nyt_id, nyt_group}). The judge shuffles by "
        "mc.seeded_shuffle('<id>-<slot>') and adds mc.CANNOT last"
    )
    header["read_positions"] = (
        'from the ":" of "Words:" through the end of the rendered prompt (readplan rule '
        'from_text_last_token "Words:"): the 16 words, the answer-format lines and the chat '
        "markers, before Qwen writes anything"
    )
    header["built_from"] = {
        "bank": source.name,
        "sha256": hashlib.sha256(source.read_bytes()).hexdigest(),
        "builder": "scripts/build_nyt_connections_five_options.py",
    }
    return {**header, "items": items}


def check(bank: dict[str, Any], first: dict[str, Any]) -> None:
    """Slots and their fields equal the first bank apart from ``options``; no committed string folds
    equal to an NYT group name; per slot one qwen option, no option of another role than
    qwen / gold / alt, no folded duplicate, every label upper case."""
    names = set(name_index())
    committed: list[str] = []

    def walk(x: Any) -> None:
        if isinstance(x, str):
            committed.append(x)
        elif isinstance(x, dict):
            for k, v in x.items():
                if k not in SCHEMA_KEYS:
                    committed.append(str(k))
                walk(v)
        elif isinstance(x, list):
            for v in x:
                walk(v)

    walk(bank)
    leaked = sorted({s for s in committed if nyt.fold_label(s) in names})
    assert not leaked, f"committed strings equal to NYT group names: {len(leaked)}"
    for it, old in zip(bank["items"], first["items"], strict=True):
        assert {k: v for k, v in it.items() if k != "mc"} == {
            k: v for k, v in old.items() if k != "mc"
        }
        for s, s1 in zip(it["mc"], old["mc"], strict=True):
            assert {k: v for k, v in s.items() if k != "options"} == {
                k: v for k, v in s1.items() if k != "options"
            }
            roles = [o["role"] for o in s["options"]]
            assert roles.count("qwen") == 1 and set(roles) <= {"qwen", "gold", "alt"}
            labels = [nyt.option_label(o, it["nyt_id"]) for o in s["options"]]
            assert len({nyt.fold_label(x) for x in labels}) == len(labels)
            assert all(x == x.upper() for x in labels), f"{it['id']}: a label is not upper case"
            assert not any(o["role"] == "alt" and "label" not in o and "nyt_id" not in o
                           for o in s["options"])  # fmt: skip


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--work", required=True, type=Path, help="reply cache folder (off-repo)")
    ap.add_argument("--llm", default="claude-opus-5-5", help="a Claude id, or none (cache only)")
    ap.add_argument("--out", type=Path, default=BANK_DIR / "items_five_options.json")
    ap.add_argument("--bank", type=Path, default=BANK_DIR / "items.json",
                    help="the bank built from (default: the first bank)")  # fmt: skip
    ap.add_argument("--workers", type=int, default=16, help="slots built at once")
    ap.add_argument(
        "--max-tokens",
        type=int,
        default=4000,
        help="output cap of a request (a reply cut inside its thinking is unusable)",
    )
    a = ap.parse_args()
    live = None
    if a.llm.lower() != "none":
        from wsbench.adapt.selfans import claude_json

        live = claude_json(a.llm, max_tokens=a.max_tokens)
    first = json.loads(a.bank.read_text(encoding="utf-8"))
    stats: Counter = Counter()
    bank = build(first, cached(a.work / "replies.jsonl", live), stats, a.workers, a.bank)
    check(bank, first)
    a.out.write_text(json.dumps(bank, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"wrote {a.out}: {bank['counts']}")
    for k in sorted(stats):
        print(f"  {k}: {stats[k]}")


if __name__ == "__main__":
    main()
