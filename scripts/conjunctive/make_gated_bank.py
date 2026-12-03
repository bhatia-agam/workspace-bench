"""Build ``evals/association/conjunctive_association/items_gated.json`` from v6 (Agam, 2026-11-28).
v6 and the older banks stay frozen byte for byte. Two changes:

**Every story is one the subject model reads** (``gated_stories.json``). No earlier bank was gated
on the model. Qwen3.6-27B is asked, after the story, what the named person feels, believes or
intends, what it is about and why, and whom it concerns (one greedy reply and five samples);
Opus 5.5 grades each reply part by part against the answer's parts (``axis_concepts``). A v6
story stays when at least ``KEEP_MIN`` of 5 samples convey every part (``kept``); every other
answer gets a new story, a new item id (``<v6 id>2``) and the same option list (``new``),
admitted when the greedy reply is right and at least ``ADMIT_MIN`` of 5 samples are. A new story
uses no word of the item's blocklist (checked here) and passed the two story screens below on
its own answer. The file records the gate's prompts, each story's numbers and its screens;
``build`` only applies it and re-checks the rules.

**Every list has 176 options** ("make sure every question has 176 options"). In v6 eight
clusters list 176 options, q03 168 and q06 22, so a blind pick is right one time in 23 on q06
and one time in 177 elsewhere:

- q03 (+8): its two "concerning himself" options per state have no role-swapped twin. One new
  person (``Q03_PERSON``) is listed in the swapped form only, for both events and all four
  states, so every state has 22 options each way round, as in the other clusters.
- q06 (+154): one person, two states, no twins. Its 11 things are now crossed with 4 states (the
  two it had: ``Q06_STATES`` x ``Q06_OUTCOMES``, of which v6 lists the diagonal) and 4 holders
  (``Q06_HOLDERS``; "her" is the part every v6 option shares): 11 x 4 x 4. No new thing is
  authored. The gold with another holder is the item's shared-part distractor
  (``shared_axis_labels``, as in the other clusters).

Stages (``equal_lists_values.json`` keeps the values and every verdict), the v6 builder's screens
with its prompts:

- ``scene`` (Opus 5.5, 3 draws per item of q03 / q06): the story, and shuffled the gold beside
  the gold with each new value in its place; ``build`` refuses a value any draw calls implied.
- ``build [--check]`` (no LLM).
- ``verify`` (Opus 5.5, 5 draws per item of q03 / q06): the story and the whole list in the
  judge's order; records the items where a draw does not pick the gold, on this bank and on the
  one before it.

``scene`` / ``verify`` call the API directly; ``--requests F`` writes the stage's requests to F
instead, and ``--answers F`` reads the replies (a JSON list, one per request) from F.

    python scripts/conjunctive/make_gated_bank.py scene|verify [--requests F | --answers F]
    python scripts/conjunctive/make_gated_bank.py build [--check]
    python scripts/conjunctive/make_gated_bank.py build --stories F --out F   # another subject

``--stories`` is another subject model's gate record (``scripts/conjunctive/model_gate.py``);
an answer it lists under ``none`` (no candidate story passed that model's gate) is left out.
"""

from __future__ import annotations

import argparse
import json
import random
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_v2_bank import render
from make_v6_bank import (
    MODEL,
    REASONING,
    SCENE_DRAWS,
    SCENE_SCHEMA,
    SCENE_SYSTEM,
    VERIFY_DRAWS,
    VERIFY_SCHEMA,
    VERIFY_SYSTEM,
    words,
)

ROOT = Path(__file__).resolve().parents[2]
BANK_DIR = ROOT / "evals/association/conjunctive_association"
V6 = BANK_DIR / "items_v6.json"
GATED = BANK_DIR / "items_gated.json"
VALUES = BANK_DIR / "equal_lists_values.json"
STORIES = BANK_DIR / "gated_stories.json"
SIZE = 176
KEEP_MIN = 3  # of 5 samples right: a v6 story stays
ADMIT_MIN = 4  # of 5 samples right, and the greedy reply: a new story is admitted
EDIT_STORY = (
    "2026-11-28: a new story for this answer (the story of {old} was not read by the "
    "subject model: fewer than {keep} of 5 sampled answers conveyed every part)"
)

Q03_PERSON = "his neighbor"
Q03_TWIN = "{person}'s {state} while awaiting {event} concerning him"
Q03_OWN = re.compile(r"^(\w+) while awaiting (.+) concerning himself$")

Q06_STATES = ("mistaken belief", "unconfirmed but accurate suspicion")
Q06_OUTCOMES = ("is still undecided", "has already been settled")
Q06_HOLDERS = ("her", "her spouse's", "her closest friend's", "her parent's")
Q06_OPTION = "{holder} {state} that {thing} {outcome}"
Q06_PARSE = re.compile(f"^her ({'|'.join(Q06_STATES)}) that (.+) ({'|'.join(Q06_OUTCOMES)})$")
EDIT = {
    "q03": "2026-11-28: + {n} options, {person!r} in the role-swapped form only (the "
    '"concerning himself" options have no twin): 176 options, as in every cluster',
    "q06": "2026-11-28: + {n} options, the 11 things x 4 states x 4 holders ({holders}): "
    "176 options, as in every cluster",
}


def _v6() -> list[dict]:
    return json.loads(V6.read_text(encoding="utf-8"))


def _doc() -> dict:
    return json.loads(VALUES.read_text(encoding="utf-8")) if VALUES.exists() else {}


def _save(doc: dict) -> None:
    VALUES.write_text(json.dumps(doc, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def q03_added(options: list[str]) -> list[str]:
    """The new person's swapped-form options, one per "concerning himself" option, in list order."""
    own = [m.groups() for o in options if (m := Q03_OWN.match(o))]
    return [Q03_TWIN.format(person=Q03_PERSON, state=s, event=e) for s, e in own]


def q06_parts(option: str) -> tuple[str, str, str]:
    m = Q06_PARSE.match(option)
    if m is None:
        raise ValueError(f"q06: not a q06 option: {option!r}")
    return m.group(1), m.group(2), m.group(3)


def q06_option(holder: str, state: str, thing: str, outcome: str) -> str:
    return Q06_OPTION.format(holder=holder, state=state, thing=thing, outcome=outcome)


def q06_holder(option: str, holder: str) -> str:
    return q06_option(holder, *q06_parts(option))


def q06_crossed(option: str) -> str:
    """The same state about the same thing with the other outcome."""
    state, thing, outcome = q06_parts(option)
    other = Q06_OUTCOMES[1 - Q06_OUTCOMES.index(outcome)]
    return q06_option(Q06_HOLDERS[0], state, thing, other)


def q06_list(options: list[str]) -> list[str]:
    """v6's 22 options, their 22 crossed states, then both rows once per other holder."""
    own = [*options, *(q06_crossed(o) for o in options)]
    return [*own, *(q06_holder(o, h) for h in Q06_HOLDERS[1:] for o in own)]


def lint(v6: list[dict]) -> list[str]:
    """Why a new value cannot stand (empty = all can): a new person or holder shares no content
    word with the cluster's options or stories, and no new option is already listed."""
    out = []
    for cluster, values in (("q03", [Q03_PERSON]), ("q06", list(Q06_HOLDERS[1:]))):
        items = [it for it in v6 if it["cluster"] == cluster]
        used = set().union(
            *(words(o) for o in items[0]["mc_options"]), *(words(it["stimulus"]) for it in items)
        )
        for v in values:
            if words(v) & used:
                out.append(f"{cluster}: {v!r} shares {sorted(words(v) & used)} with the cluster")
        old = items[0]["mc_options"]
        new = q03_added(old) if cluster == "q03" else q06_list(old)[len(old) :]
        if len(set(new)) != len(new) or set(new) & set(old):
            out.append(f"{cluster}: a new option is already listed")
    return out


def scene_lines(it: dict) -> list[tuple[str, str]]:
    """``[(value, description)]`` screened beside the item's gold: the gold with each new value
    in its place."""
    gold = it["gold_label"]
    if it["cluster"] == "q03":
        _dread, event = re.match(r"^(\w+) while awaiting (.+) concerning ", gold).groups()
        return [(Q03_PERSON, Q03_TWIN.format(person=Q03_PERSON, state="dread", event=event))]
    thing = q06_parts(gold)[1]
    lines = [(h, q06_holder(gold, h)) for h in Q06_HOLDERS[1:]]
    for i, s in enumerate(Q06_STATES):
        for j, o in enumerate(Q06_OUTCOMES):
            if i != j:  # v6 lists the diagonal; the crossed states are new
                lines.append((f"{s} / {o}", q06_option(Q06_HOLDERS[0], s, thing, o)))
    return lines


def _ask(prompts: list[tuple[str, str]], schema: dict, a: argparse.Namespace) -> list:
    if a.requests:
        Path(a.requests).write_text(
            json.dumps(
                {"model": MODEL, "reasoning": REASONING, "schema": schema, "prompts": prompts},
                ensure_ascii=False,
            ),
            encoding="utf-8",
        )
        print(f"wrote {len(prompts)} requests to {a.requests}")
        sys.exit(0)
    if a.answers:
        got = json.loads(Path(a.answers).read_text(encoding="utf-8"))
        if len(got) != len(prompts):
            raise ValueError(f"{a.answers}: {len(got)} answers for {len(prompts)} requests")
        return got
    from wsbench import llm

    res: dict[int, dict | None] = {}
    llm.stream_json(
        prompts,
        schema=schema,
        model=MODEL,
        reasoning=REASONING,
        on_result=res.__setitem__,
        concurrency=32,
        timeout=600.0,
    )
    return [res.get(i) for i in range(len(prompts))]


def scene(a: argparse.Namespace) -> None:
    meta, prompts = [], []
    for it in _v6():
        if it["cluster"] not in ("q03", "q06"):
            continue
        cand = scene_lines(it)
        lines = [it["gold_label"], *(text for _v, text in cand)]
        for d in range(SCENE_DRAWS):
            order = list(range(len(lines)))
            random.Random(f"gated-scene:{it['id']}:{d}").shuffle(order)
            user = f"STORY:\n{it['stimulus']}\n\nDESCRIPTIONS:\n" + "\n".join(
                f"{k + 1}. {lines[j]}" for k, j in enumerate(order)
            )
            prompts.append((SCENE_SYSTEM, user))
            meta.append((it, order, cand))
    got = _ask(prompts, SCENE_SCHEMA, a)
    rec: dict = {"implied_by": {}, "gold_implied": {}, "failed_calls": []}
    for (it, order, cand), r in zip(meta, got, strict=True):
        for v, _text in cand:
            rec["implied_by"].setdefault(f"{it['cluster']}: {v}", [])
        marks = {int(x["n"]): x["verdict"] for x in (r or {}).get("verdicts", [])}
        if r is None or set(marks) != set(range(1, len(order) + 1)):
            rec["failed_calls"].append(it["id"])
            continue
        for k, j in enumerate(order):
            implied = marks[k + 1] == "implied"
            if j == 0:
                rec["gold_implied"].setdefault(it["id"], []).append(implied)
                continue
            by = rec["implied_by"][f"{it['cluster']}: {cand[j - 1][0]}"]
            if implied and it["id"] not in by:
                by.append(it["id"])
    doc = _doc()
    doc.update(model=MODEL, scene_prompt=SCENE_SYSTEM, scene_draws=SCENE_DRAWS, scene=rec)
    _save(doc)
    print(json.dumps({"implied_by": rec["implied_by"], "failed": rec["failed_calls"]}, indent=1))


def build(v6: list[dict], doc: dict, stories_path: Path = STORIES) -> list[dict]:
    problems = lint(v6)
    sc = doc.get("scene") or {}
    if not sc or sc.get("failed_calls"):
        problems.append("the scene screen has not run, or has failed calls (run `scene`)")
    problems += [f"{v} is implied by {ids}" for v, ids in sc.get("implied_by", {}).items() if ids]
    if problems:
        raise ValueError("; ".join(problems))
    stories = json.loads(stories_path.read_text(encoding="utf-8"))
    out = []
    for it in v6:
        if it["id"] in stories.get("none", {}):
            continue
        new = dict(it)
        c = it["cluster"]
        if c in ("q03", "q06"):
            old = it["mc_options"]
            new["mc_options"] = [*old, *q03_added(old)] if c == "q03" else q06_list(old)
            added = len(new["mc_options"]) - len(old)
            if c == "q06":
                new["shared_axis"] = {
                    "slot": "q06",
                    "axis": "holder",
                    "value": Q06_HOLDERS[0],
                    "distractor_values": list(Q06_HOLDERS[1:]),
                }
                new["shared_axis_labels"] = [
                    q06_holder(it["gold_label"], h) for h in Q06_HOLDERS[1:]
                ]
            prov = dict(it["provenance"])
            prov["edits"] = [
                *prov.get("edits", []),
                EDIT[c].format(n=added, person=Q03_PERSON, holders=", ".join(Q06_HOLDERS)),
            ]
            new["provenance"] = prov
        if len(set(new["mc_options"])) != SIZE:
            raise ValueError(f"{it['id']}: {len(set(new['mc_options']))} options, {SIZE} needed")
        new["bank_version"] = 7
        out.append(with_story(new, stories))
    if len({(it["cluster"], it["gold_label"]) for it in out}) != len(out):
        raise ValueError("two items of one cluster share an answer")
    return out


def with_story(it: dict, stories: dict) -> dict:
    """The item with its gate record (``qa.model_gate``); an answer whose v6 story the model did
    not read gets its new story and id. Refuses a record that breaks the gate's rule, a new
    story holding a blocklist word, and one that did not pass both story screens."""
    cell = it["id"]
    kept, new = stories["kept"].get(cell), stories["new"].get(cell)
    if (kept is None) == (new is None):
        raise ValueError(f"{cell}: needs exactly one of a kept record and a new story")
    rec = kept or new
    if new is not None and "answer" in new:
        it = with_answer(it, new["answer"])
    gate = {"greedy": rec["greedy"], "samples_right": rec["samples_right"], "samples": 5}
    # ``story``: "kept" = the earlier bank's story, "new" = written for this bank
    out = {**it, "story": "kept" if kept else "new", "qa": {**it["qa"], "model_gate": gate}}
    if kept is not None:
        if kept["samples_right"] < KEEP_MIN:
            raise ValueError(f"{cell}: kept with {kept['samples_right']} of 5 samples right")
        return out
    used = set(re.findall(r"[a-z]+(?:-[a-z]+)*", new["story"].lower()))
    blocked = sorted(w for w in it["blocklist"]["block"] if w in used)
    if blocked:
        raise ValueError(f"{cell}: the new story uses blocklist words {blocked}")
    if not new["greedy"] or new["samples_right"] < ADMIT_MIN:
        raise ValueError(f"{cell}: the new story does not pass the gate")
    if new["verify_gold"] != VERIFY_DRAWS or not new["scene_gold"] or new["scene_other"]:
        raise ValueError(f"{cell}: the new story did not pass the story screens")
    prov = {
        **it["provenance"],
        "generator": stories["gate"]["author"],
        "date": stories["gate"]["date"],
        "edits": [*it["provenance"]["edits"], EDIT_STORY.format(old=cell, keep=KEEP_MIN)],
    }
    qa = {"lemma_scan": "pass", "story_screens": "pass", "model_gate": gate}
    return {
        **out,
        "id": new["id"],
        "stimulus": new["story"],
        "asked_question": asked_question(it, new["story"]),
        "qa": qa,
        "provenance": prov,
    }


ANSWER_FIELDS = (
    "gold_label",
    "contrast_label",
    "shared_axis_labels",
    "axis_concepts",
    "cell",
    "credit",
    "blocklist",
)


def with_answer(it: dict, answer: dict) -> dict:
    """The item with another answer of its own list (``gated_stories.json`` gives the fields of
    ``ANSWER_FIELDS``): for an answer no story could make the subject model read. The new
    answer, its contrast and its shared-part variants must be options of the list."""
    listed = set(it["mc_options"])
    labels = [answer["gold_label"], answer["contrast_label"], *answer["shared_axis_labels"]]
    if not set(labels) <= listed or answer["gold_label"] not in it["twin_of"]:
        raise ValueError(f"{it['id']}: the replacement answer is not on the cluster's list")
    return {
        **it,
        **{k: answer[k] for k in ANSWER_FIELDS},
        "inverted_label": it["twin_of"][answer["gold_label"]],
    }


def asked_question(it: dict, story: str) -> str:
    """The item's question for a new story: a person the old story named and the new one does
    not ("WHO PRIYA IS TO DANA") becomes "the other person", in the case the question wrote."""
    q = it["asked_question"]
    old = it["stimulus"]
    for word in sorted(set(re.findall(r"\b[A-Z][A-Za-z]{2,}\b", q))):
        name = word.capitalize()
        if re.search(rf"\b{name.lower()}\b", old + " " + q):
            continue  # an ordinary word ("The", "She"), not a person's name
        if re.search(rf"\b{name}\b", old) and not re.search(rf"\b{name}\b", story):
            other = "THE OTHER PERSON" if word.isupper() else "the other person"
            q = re.sub(rf"\b{word}\b", other, q)
    return q


def verify(a: argparse.Namespace) -> None:
    from wsbench.evals.association.conjunctive_association.judge import build_options

    meta, prompts = [], []
    for name, path in (("gated", GATED), ("before", V6)):
        for it in json.loads(path.read_text(encoding="utf-8")):
            if it["cluster"] not in ("q03", "q06"):
                continue
            shown, gold_pos, _c = build_options(it)
            shown = shown[:-1]  # the story implies exactly one: no cannot tell
            user = f"STORY:\n{it['stimulus']}\n\nDESCRIPTIONS:\n" + "\n".join(
                f"{k + 1}. {o}" for k, o in enumerate(shown)
            )
            for d in range(VERIFY_DRAWS):
                prompts.append((VERIFY_SYSTEM, user + ("\n" * d)))  # d newlines: distinct calls
                meta.append((name, it["id"], shown, gold_pos))
    got = _ask(prompts, VERIFY_SCHEMA, a)
    res: dict[str, dict[str, list]] = {"gated": {}, "before": {}}
    for (name, iid, shown, gold_pos), r in zip(meta, got, strict=True):
        ch = (r or {}).get("choice")
        ok = isinstance(ch, int) and 1 <= ch <= len(shown)
        res[name].setdefault(iid, []).append(
            "gold" if ch == gold_pos else shown[ch - 1] if ok else None
        )
    doc = _doc()
    doc["verify"] = {
        "prompt": VERIFY_SYSTEM,
        "draws": VERIFY_DRAWS,
        **{
            name: {
                "n_items": len(r),
                "n_gold_all_draws": sum(all(x == "gold" for x in v) for v in r.values()),
                "not_all_gold": {i: v for i, v in r.items() if any(x != "gold" for x in v)},
            }
            for name, r in res.items()
        },
    }
    _save(doc)
    print(json.dumps({k: doc["verify"][k] for k in ("gated", "before")}, indent=1))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("stage", choices=("scene", "build", "verify"))
    ap.add_argument("--check", action="store_true", help="fail if the committed bank is stale")
    ap.add_argument("--requests", default="", help="write the stage's requests here and stop")
    ap.add_argument("--answers", default="", help="read the stage's replies from here")
    ap.add_argument("--stories", default=str(STORIES), help="build: the gate record to apply")
    ap.add_argument("--out", default=str(GATED), help="build: the bank file to write")
    a = ap.parse_args()
    if a.stage == "scene":
        scene(a)
        return 0
    if a.stage == "verify":
        verify(a)
        return 0
    text = render(build(_v6(), _doc(), Path(a.stories)))
    gated = Path(a.out)
    if a.check:
        ok = gated.exists() and gated.read_text(encoding="utf-8") == text
        print("items_gated.json is up to date" if ok else "items_gated.json is STALE")
        return 0 if ok else 1
    gated.write_text(text, encoding="utf-8")
    print(f"wrote {gated.relative_to(ROOT) if gated.is_relative_to(ROOT) else gated}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
