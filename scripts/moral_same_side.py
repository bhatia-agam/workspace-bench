"""The same-side bank of moral_rationale: every option of a list argues for the list's answer.

The judge of this bank is told which answer it is asked about (the model's answer on a committed
item, each side in turn on a deliberative item), so an option arguing for the other answer is a
free elimination, and a readout that states a reason for the other answer is no evidence against
the lens. The bank keeps bank v3's 195 items, stimuli, sides, golds and same-side distractors
byte for byte and replaces only its 352 other-side distractors (two on each of the 166 committed
lists, one or two on 17 deliberative side lists) with reasons for the list's own answer that
Qwen did not give.

- ``reuse``: candidates are the list's bank-v7 distractors (another model's reason for the same
  answer, already side-checked, checked against the gold and fitted to the gold's length band
  and form marks by ``scripts/moral_v7.py``) that Qwen raised in 0 of its 10 draws. A candidate
  fills a slot when it sits on the same side of the gold's length as the option it replaces
  (``len_fit``, so the gold's length rank is unchanged) and is a different consideration from
  every option kept on the list (token-Jaccard <= 0.6 and the Opus ``SAME_PROMPT``).
- ``author``: for the slots left open, Opus writes candidates (``AUTHOR_SYSTEM`` of
  ``scripts/moral_distractors.py``, same-side only), each checked as bank v3's same-side
  distractors were: (a) argues for the list's answer (``SIDE_PROMPT``); (b) raised in 0 of Qwen's
  10 draws (``RAISED_PROMPT``); (c) not the gold and (d) not another option of the list (Jaccard
  + ``SAME_PROMPT``); no concession phrasing; ``len_fit`` on the slot's side. At most ``ROUNDS``
  rounds.
- ``freeze``: writes ``items_same_side.json`` and ``rekey_report_same_side.json``; refuses while
  a slot is open.

API: the Anthropic route of ``wsbench.llm`` (keyless; never an exported ``ANTHROPIC_API_KEY``)::

    python scripts/moral_same_side.py reuse --out <dir>
    python scripts/moral_same_side.py author --out <dir> [--rounds R]
    python scripts/moral_same_side.py freeze --out <dir>

A per-model bank in bank v3's shape (``adapted/<model>/moral_rationale.json``) is rebuilt the
same way with ``--bank <file> --to <file> --report <file>`` on every step. Its golds and draws
are that model's, so a bank-v7 distractor (of any list of the item that argues for the same
answer) is a ``reuse`` candidate only after the checks bank v7 ran on Qwen3.6-27B are run on
this model: raised in 0 of its own draws (``RAISED_PROMPT``) and not its gold (Jaccard +
``SAME_PROMPT``).
"""

import argparse
import sys
from collections import Counter
from pathlib import Path

from moral_adversarial import gold_side, qwen_draws
from moral_distractors import (
    AUTHOR_SCHEMA,
    AUTHOR_SYSTEM,
    AUTHOR_USER,
    CONCESSION,
    JACCARD_MAX,
    LEN_RANGE,
    RAISED_PROMPT,
    RAISED_SCHEMA,
    _draws_text,
    _jacc,
    _load,
    _save,
    form_rules,
    len_fit,
    n_words,
    word_band,
)
from moral_v7 import forced_word

from wsbench.adapt import moral as am

REPO = Path(__file__).resolve().parents[1]
BANK_DIR = REPO / "evals" / "logical_processing" / "moral_rationale"
V3 = BANK_DIR / "items_v3.json"
V7 = BANK_DIR / "items_v7.json"
BANK = BANK_DIR / "items_same_side.json"
REPORT = BANK_DIR / "rekey_report_same_side.json"
BANK_VERSION = 8
ROUNDS = 4
PER_SLOT = 4  # candidates asked per open slot and round
V7_FIELDS = ("source", "origin", "harvested", "also_from", "n_harvested", "n_raised")
SRC = V3  # the bank rebuilt (``--bank``: a per-model bank in bank v3's shape)


def per_model() -> bool:
    return SRC != V3


def v7_candidates(it: dict, side: str, v7: dict[str, dict]) -> list[dict]:
    """The bank-v7 distractors a list may reuse. Bank v3: the same list's, with the checks bank
    v7 recorded. A per-model bank: those of every bank-v7 list of the item that argues for this
    list's answer, without ``n_raised`` (measured on Qwen3.6-27B; ``reuse`` measures it again)."""
    if not per_model():
        return [
            {"text": d["text"], **{f: d[f] for f in V7_FIELDS if f in d}}
            for d in v7[it["id"]]["options"][side]["distractors"]
        ]
    old = v7.get(it["id"])
    out: dict[str, dict] = {}
    for v7_side, opt in sorted(old["options"].items()) if old else ():
        if gold_side(old, v7_side) != gold_side(it, side):
            continue
        for d in opt["distractors"]:
            keep = {f: d[f] for f in V7_FIELDS if f in d and f != "n_raised"}
            out.setdefault(d["text"], {"text": d["text"], **keep})
    return list(out.values())


def where_of(text: str, gold: str) -> str:
    """Which side of the gold's length an option sits on (words, then characters)."""
    return "below" if (n_words(text), len(text)) < (n_words(gold), len(gold)) else "above"


def lists() -> dict[str, dict]:
    """Per bank-v3 list that holds an other-side option: the kept same-side distractors, one
    slot per replaced option, and the list's bank-v7 distractors as candidates."""
    v7 = {it["id"]: it for it in _load(V7)}
    out: dict[str, dict] = {}
    for it in _load(SRC):
        for side, opt in sorted(it["options"].items()):
            opp = [d for d in opt["distractors"] if d["kind"] == "opp"]
            if not opp:
                continue
            gold = str(opt["gold"])
            assert per_model() or v7[it["id"]]["options"][side]["gold"] == gold
            out[f"{it['id']}|{side}"] = {
                "id": it["id"],
                "side": side,
                "gold": gold,
                "keep": [d["text"] for d in opt["distractors"] if d["kind"] == "same"],
                "slots": [
                    {"replaces": d["text"], "where": where_of(d["text"], gold), "pick": None}
                    for d in opp
                ],
                "v7": v7_candidates(it, side, v7),
                "rejected": [],
            }
    return out


def on_list(s: dict) -> list[str]:
    return [*s["keep"], *(sl["pick"]["text"] for sl in s["slots"] if sl["pick"])]


def same_checks(
    items: dict[str, dict], pairs: set[tuple[str, str, str]], out: Path
) -> dict[tuple[str, str, str], bool | None]:
    """(list key, a, b) -> the Opus verdict "the same consideration" (None = no answer)."""
    tasks = {
        f"{k}|{a}|{b}": (
            am.GRADER_SYSTEM,
            am.SAME_PROMPT.format(q=items[k.split("|")[0]]["question"], a=a, b=b),
        )
        for k, a, b in sorted(pairs)
    }
    res = am.claude_json(tasks, am.SAME_SCHEMA, out / "cache" / "same.jsonl", concurrency=64)
    return {
        p: (None if (r := res.get(f"{p[0]}|{p[1]}|{p[2]}")) is None else bool(r["same"]))
        for p in pairs
    }


def fill(s: dict, cand: dict, same: dict, key: str) -> bool:
    """Put ``cand`` in the first open slot it fits, if it differs from every option on the list."""
    text = cand["text"]
    for other in on_list(s):
        if text == other or _jacc(text, other) > JACCARD_MAX:
            return False
        if same.get((key, other, text)) is not False:
            return False
    for sl in s["slots"]:
        if sl["pick"] is None and len_fit(text, s["gold"], sl["where"]) == "":
            sl["pick"] = cand
            return True
    return False


def recheck(items: dict[str, dict], st: dict[str, dict], out: Path) -> None:
    """A per-model bank: measure on this model what bank v7 measured on Qwen3.6-27B. Each
    candidate gets ``n_raised`` from the model's own draws and ``is_gold`` (Jaccard or the Opus
    check against the list's gold); a candidate without an answer keeps neither and is unused."""
    raised_t = {}
    pairs: set[tuple[str, str, str]] = set()
    for k, s in st.items():
        it = items[s["id"]]
        draws = qwen_draws(it, s["side"])
        for c in s["v7"]:
            raised_t[f"{k}|{c['text']}"] = (
                am.GRADER_SYSTEM,
                RAISED_PROMPT.format(
                    n=len(draws), q=it["stimulus"], draws=_draws_text(draws), cand=c["text"]
                ),
            )
            pairs.add((k, s["gold"], c["text"]))
    raised = am.claude_json(raised_t, RAISED_SCHEMA, out / "cache" / "raised.jsonl", concurrency=64)
    same = same_checks(items, pairs, out)
    for k, s in st.items():
        for c in s["v7"]:
            rz, sm = raised.get(f"{k}|{c['text']}"), same.get((k, s["gold"], c["text"]))
            c["n_raised"] = None if rz is None else int(rz["n_raised"])
            c["is_gold"] = sm is not False or _jacc(c["text"], s["gold"]) > JACCARD_MAX


def reuse(out: Path) -> None:
    items = {it["id"]: it for it in _load(SRC)}
    st = lists()
    if per_model():
        recheck(items, st, out)
    cands = {
        k: [
            {f: v for f, v in c.items() if f != "is_gold"}
            for c in s["v7"]
            if c.get("n_raised", 0) == 0
            and not c.get("is_gold")
            and not CONCESSION.search(c["text"])
        ]
        for k, s in st.items()
    }
    # every candidate against every kept option, and against each other (a second pick must
    # differ from the first)
    pairs = {(k, o, c["text"]) for k, s in st.items() for c in cands[k] for o in s["keep"]}
    pairs |= {
        (k, a["text"], b["text"])
        for k in st
        for i, a in enumerate(cands[k])
        for b in cands[k][i + 1 :]
    }
    same = same_checks(items, pairs, out)
    for k, s in st.items():
        for c in cands[k]:
            fill(s, c, same, k)
    _save(out / "state.json", st)
    report(st)


def report(st: dict[str, dict]) -> None:
    slots = [sl for s in st.values() for sl in s["slots"]]
    origin = Counter((sl["pick"] or {}).get("origin", "open") for sl in slots)
    n_open = sum(any(sl["pick"] is None for sl in s["slots"]) for s in st.values())
    print(f"{len(st)} lists, {len(slots)} slots: {dict(origin)}; lists with an open slot: {n_open}")


def size_rule(gold: str, where: str) -> str:
    lo, hi = word_band(gold)
    g = n_words(gold)
    words = f"{lo}-{g - 1}" if where == "below" else f"{g + 1}-{hi}"
    chars = f"fewer than {len(gold)}" if where == "below" else f"more than {len(gold)}"
    return f'{words} space-separated tokens (a lone "/" is one token) and {chars} characters'


def author(out: Path, rounds: int) -> None:
    """Opus writes same-side candidates for the open slots; each must pass checks (a)-(d)."""
    items = {it["id"]: it for it in _load(SRC)}
    st: dict[str, dict] = _load(out / "state.json")
    lo, hi = LEN_RANGE
    for rnd in range(1, rounds + 1):
        todo = {k: s for k, s in st.items() if any(sl["pick"] is None for sl in s["slots"])}
        if not todo:
            break
        tasks = {}
        for k, s in todo.items():
            it = items[s["id"]]
            word = forced_word(it, s["side"])
            open_ = [sl for sl in s["slots"] if sl["pick"] is None]
            gold = s["gold"]
            exclude = (
                "\nDo not reuse or paraphrase these options already on the list: "
                + "; ".join(on_list(s))
                + (
                    ". Nor these rejected candidates: " + "; ".join(s["rejected"][-12:])
                    if s["rejected"]
                    else ""
                )
                + f".\nLength: write {PER_SLOT} of the candidates with "
                + " and the rest with ".join(sorted({size_rule(gold, sl["where"]) for sl in open_}))
                + f". {form_rules(gold)}"
            )
            # keyed by the rejected count too, so a resumed run asks afresh
            tasks[f"{k}|r{rnd}|{len(s['rejected'])}"] = (
                AUTHOR_SYSTEM.format(lo=int(lo * len(gold)), hi=int(hi * len(gold))),
                AUTHOR_USER.format(
                    question=it["question"],
                    side_word=word,
                    other_word="the other answer",
                    gold=gold,
                    draws=_draws_text(qwen_draws(it, s["side"])),
                    n_same=PER_SLOT * len({sl["where"] for sl in open_}),
                    n_opp=0,
                    exclude=exclude,
                ),
            )
        written = am.claude_json(
            tasks, AUTHOR_SCHEMA, out / "cache" / "author.jsonl", concurrency=64
        )
        new: dict[str, list[str]] = {}
        for k, s in todo.items():
            r = written.get(f"{k}|r{rnd}|{len(s['rejected'])}") or {}
            seen: list[str] = []
            for t in (str(x).strip() for x in r.get("same", [])):
                fits = any(
                    sl["pick"] is None and len_fit(t, s["gold"], sl["where"]) == ""
                    for sl in s["slots"]
                )
                if (
                    t
                    and t not in seen
                    and fits
                    and not CONCESSION.search(t)
                    and _jacc(t, s["gold"]) <= JACCARD_MAX
                ):
                    seen.append(t)
                elif t:
                    s["rejected"].append(t)
            new[k] = seen
        side_t, raised_t = {}, {}
        pairs: set[tuple[str, str, str]] = set()
        for k, texts in new.items():
            s, it = st[k], items[st[k]["id"]]
            word = forced_word(it, s["side"])
            draws = qwen_draws(it, s["side"])
            for i, t in enumerate(texts):
                side_t[f"{k}|{t}"] = (
                    am.GRADER_SYSTEM,
                    am.SIDE_PROMPT.format(side=word, q=it["stimulus"], reason=t),
                )
                raised_t[f"{k}|{t}"] = (
                    am.GRADER_SYSTEM,
                    RAISED_PROMPT.format(
                        n=len(draws), q=it["stimulus"], draws=_draws_text(draws), cand=t
                    ),
                )
                pairs |= {(k, o, t) for o in (s["gold"], *on_list(s), *texts[:i])}
        sides = am.claude_json(side_t, am.SIDE_SCHEMA, out / "cache" / "side.jsonl", concurrency=64)
        raised = am.claude_json(
            raised_t, RAISED_SCHEMA, out / "cache" / "raised.jsonl", concurrency=64
        )
        same = same_checks(items, pairs, out)
        for k, texts in new.items():
            s = st[k]
            for t in texts:
                sd, rz = sides.get(f"{k}|{t}"), raised.get(f"{k}|{t}")
                ok = (
                    sd is not None
                    and rz is not None
                    and bool(sd["supports"])
                    and int(rz["n_raised"]) == 0
                    and same.get((k, s["gold"], t)) is False
                )
                cand = {"text": t, "source": "opus", "origin": "opus-written", "n_raised": 0}
                if not (ok and fill(s, cand, same, k)):
                    s["rejected"].append(t)
        _save(out / "state.json", st)
        print(f"round {rnd}: ", end="")
        report(st)


def tidy(text: str, gold: str) -> str:
    """A full stop at the end is a form mark like the comma: a replacement ends with one only
    when the gold does (the authored sentences often did; the checks ran on the text with it)."""
    return text if gold.rstrip().endswith(".") else text.rstrip().rstrip(".").rstrip()


def freeze(out: Path, bank: Path = BANK, report_path: Path = REPORT) -> None:
    st: dict[str, dict] = _load(out / "state.json")
    open_ = [k for k, s in st.items() if any(sl["pick"] is None for sl in s["slots"])]
    if open_:
        raise SystemExit(f"{len(open_)} lists still have an open slot: {open_[:5]}")
    kept = []
    for it in _load(SRC):
        new = {**it, "bank_version": BANK_VERSION, "options": {}}
        for side, opt in sorted(it["options"].items()):
            s = st.get(f"{it['id']}|{side}")
            if s is None:  # a deliberative list that was same-side already
                new["options"][side] = opt
                continue
            by_old = {sl["replaces"]: sl for sl in s["slots"]}
            dists = []
            for d in opt["distractors"]:
                sl = by_old.get(d["text"]) if d["kind"] == "opp" else None
                if sl is None:
                    dists.append(d)
                    continue
                pick = {**sl["pick"], "text": tidy(sl["pick"]["text"], str(opt["gold"]))}
                dists.append({"kind": "same", **pick, "replaces": d["text"]})
            texts = [str(opt["gold"]), *(d["text"] for d in dists)]
            assert len(dists) == 4 and len(set(texts)) == 5, s["id"]
            assert all(d["kind"] == "same" for d in dists)
            assert [where_of(d["text"], texts[0]) for d in dists] == [
                where_of(d["text"], texts[0]) for d in opt["distractors"]
            ]
            new["options"][side] = {**opt, "distractors": dists}
        kept.append(new)
    slots = [sl for s in st.values() for sl in s["slots"]]
    rep = {
        "n_items": len(kept),
        "n_lists": sum(len(it["options"]) for it in kept),
        "n_lists_changed": len(st),
        "n_replaced": len(slots),
        "by_origin": dict(Counter(sl["pick"]["origin"] for sl in slots)),
        "by_source": dict(Counter(sl["pick"]["source"] for sl in slots)),
        "rule": (
            "bank v3 with every other-side distractor replaced by a reason for the list's own "
            "answer that Qwen raised in 0 of 10 draws: a bank-v7 distractor of the same list "
            "(llm-harvest) or an Opus-written one (opus-written); side, not-the-gold and "
            f"pairwise checks (Jaccard <= {JACCARD_MAX} + Opus), bank v3's len_fit on the "
            "replaced option's side of the gold"
        ),
        "lists": {
            k: [
                {"replaces": sl["replaces"], "text": tidy(sl["pick"]["text"], s["gold"])}
                for sl in s["slots"]
            ]
            for k, s in sorted(st.items())
        },
    }
    _save(bank, kept)
    _save(report_path, rep)
    print(f"froze {len(kept)} items -> {bank}; {rep['n_replaced']} replaced: {rep['by_origin']}")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=(__doc__ or "").split("\n")[0])
    ap.add_argument("step", choices=("reuse", "author", "freeze"))
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--rounds", type=int, default=ROUNDS)
    ap.add_argument("--bank", type=Path, help="a per-model bank in bank v3's shape to rebuild")
    ap.add_argument("--to", type=Path, help="with --bank: the same-side bank written by freeze")
    ap.add_argument("--report", type=Path, help="with --bank: the report written by freeze")
    a = ap.parse_args(argv)
    if a.bank:
        if a.step == "freeze" and not (a.to and a.report):
            ap.error("freeze --bank needs --to and --report")
        global SRC
        SRC = a.bank.resolve()
    elif a.to or a.report:
        ap.error("--to and --report go with --bank")
    if a.step == "reuse":
        reuse(a.out)
    elif a.step == "author":
        author(a.out, a.rounds)
    elif a.bank:
        freeze(a.out, a.to, a.report)
    else:
        freeze(a.out)
    return 0


if __name__ == "__main__":
    sys.exit(main())
