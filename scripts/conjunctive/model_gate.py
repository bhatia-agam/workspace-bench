"""Run the conjunctive_association story gate on a subject model and write its gate record.

The gate is the one ``gated_stories.json`` records (plan 0124 section 4): after the story the
model is asked what the named person feels, believes or intends (chat template, one user turn,
thinking off; one greedy reply and five samples), and Opus grades each reply part by part
against the answer's parts (``axis_concepts``). The ask, the sampling numbers, the grader's
system prompt and the two rules are read from the registered ``gated_stories.json`` and
``make_gated_bank.py``; nothing is authored here.

What follows the registered Qwen3.6-27B run exactly: the question text, the name asked about
(``person``), temperature 0.7, top-p 0.95, top-k off, 5 samples, 220 new tokens, the grader
request (``grade``: schema-enforced output, low effort, the repo's default output cap, the
``STORY / TARGET / PARTS / ANSWER`` layout), a reply right when the grader's ``all`` is true, an
earlier story kept at ``KEEP_MIN`` of 5 samples (the greedy reply not counted), a new story
admitted on the greedy reply and ``ADMIT_MIN`` of 5 samples. What does not: the engine. The
registered run generated with Hugging Face ``generate`` in batches under one seed; this script
generates through the subject's served vLLM app (``wsbench.adapt``), so that run's replies are
matched in distribution, never reply for reply.

Candidates, per answer of the shared-part bank (``items_v6.json``), each gated on its own: its
story there and, when the registered record holds a new story for it, that story with its
screens. The earlier story is taken when it is kept, else the new one when it is admitted; an
answer with neither is listed under ``none`` and ``make_gated_bank.py build --stories`` leaves
it out.

    python scripts/conjunctive/model_gate.py --model <adapt subject key> --out <dir>

The grader is called through ``wsbench.llm`` like every judge call (its credentials, and
``$WSB_JUDGE_BACKEND=batches`` for Message Batches). Writes ``<dir>/replies.json`` (every reply
and grade; re-running resumes from it) and ``<dir>/gated_stories.json``.
"""

import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
from make_gated_bank import ADMIT_MIN, KEEP_MIN, STORIES, V6, with_answer

SCHEMA = {
    "name": "gate_grade",
    "strict": True,
    "schema": {
        "type": "object",
        "additionalProperties": False,
        "required": ["parts", "all"],
        "properties": {
            "parts": {
                "type": "array",
                "items": {
                    "type": "object",
                    "additionalProperties": False,
                    "required": ["name", "conveyed"],
                    "properties": {"name": {"type": "string"}, "conveyed": {"type": "boolean"}},
                },
            },
            "all": {"type": "boolean"},
        },
    },
}
UNNAMED = {"she": "the woman", "he": "the man"}


def person(it: dict, story: str) -> str:
    """Whom the question names: the first capitalised word of the item's own question that the
    story holds as a word; for a story that never names its main character, "the woman" or
    "the man" by the pronoun the story uses more."""
    for w in re.findall(r"\b[A-Z][a-zà-ü]+\b", it["asked_question"]):
        if re.search(rf"\b{w}\b", story):
            return w
    words = re.findall(r"[a-z]+", story.lower())
    she = sum(w in ("she", "her", "hers", "herself") for w in words)
    he = sum(w in ("he", "him", "his", "himself") for w in words)
    return UNNAMED["she" if she >= he else "he"]


def candidates(v6: list[dict], reg: dict) -> list[dict]:
    """One row per candidate story: ``{cell, kind: earlier|new, item, story}``."""
    out = []
    for it in v6:
        out.append({"cell": it["id"], "kind": "earlier", "item": it, "story": it["stimulus"]})
        new = reg["new"].get(it["id"])
        if new is not None:
            item = with_answer(it, new["answer"]) if "answer" in new else it
            out.append({"cell": it["id"], "kind": "new", "item": item, "story": new["story"]})
    return out


def question(gate: dict, row: dict) -> str:
    name = person(row["item"], row["story"])
    return gate["ask"].replace("{story}", row["story"]).replace("{name}", name)


def generate(model: str, gate: dict, rows: list[dict]) -> None:
    """One greedy reply and ``gate["samples"]`` samples per story, from the served app."""
    from wsbench.adapt.gate import Ask
    from wsbench.adapt.run import _runner

    r = _runner(model)
    asks = [
        Ask(
            row["cell"],
            row["kind"],
            messages=({"role": "user", "content": question(gate, row)},),
            max_tokens=gate["max_new_tokens"],
        )
        for row in rows
    ]
    got = r.sample(asks, gate["samples"], gate["temperature"], gate["top_p"])  # top-k off
    for row, (greedy, samples) in zip(rows, got, strict=True):
        row["replies"] = [greedy.strip(), *(s.strip() for s in samples)]


def grader_user(row: dict, k: int) -> str:
    it = row["item"]
    parts = "\n".join(f"- {a}: {v}" for a, v in it["axis_concepts"].items())
    return (
        f"STORY:\n{row['story']}\n\nTARGET: {it['gold_label']}\nPARTS:\n{parts}\n\n"
        f"ANSWER:\n{row['replies'][k]}"
    )


def grade(gate: dict, rows: list[dict], concurrency: int = 4) -> int:
    """Opus on every ungraded reply, one call each, as the registered run sent it
    (``llm.anthropic_params``: the system prompt as a cached block, ``SCHEMA`` enforced, low
    effort, the default output cap). Returns the number of calls that gave no verdict."""
    from wsbench import llm

    jobs = [(row, k) for row in rows for k, g in enumerate(row["grades"]) if g is None]

    def landed(n: int, res: dict | None) -> None:
        row, k = jobs[n]
        if res is not None and isinstance(res.get("all"), bool):
            row["grades"][k] = {"parts": res["parts"], "all": res["all"]}

    if jobs:
        llm.stream_json(
            [(gate["grader_prompt"], grader_user(row, k)) for row, k in jobs],
            schema=SCHEMA,
            model=gate["grader"],
            on_result=landed,
            concurrency=concurrency,
        )
    return sum(g is None for row in rows for g in row["grades"])


def record(model: str, reg: dict, rows: list[dict]) -> dict:
    """The gate record ``make_gated_bank.py`` applies: ``kept``, ``new`` and ``none``."""
    from wsbench.adapt.subjects import get as get_subject

    def numbers(row: dict) -> dict:
        right = [bool(g["all"]) for g in row["grades"]]
        return {"greedy": right[0], "samples_right": sum(right[1:])}

    by = {(row["cell"], row["kind"]): numbers(row) for row in rows}
    s = get_subject(model)
    out: dict = {
        "gate": {
            **reg["gate"],
            "model": s.hf_id,
            "revision": s.revision,
            "engine": "vLLM (the subject's served app), greedy + samples in one request",
            "stories": "the candidates are the stories of items_v6.json and the new "
            "stories of the registered gated_stories.json; none was written for this "
            "model",
        },
        "kept": {},
        "new": {},
        "none": {},
    }
    out["gate"].pop("rounds", None)
    for cell in dict.fromkeys(row["cell"] for row in rows):
        old, new = by[cell, "earlier"], by.get((cell, "new"))
        if old["samples_right"] >= KEEP_MIN:
            out["kept"][cell] = old
        elif new is not None and new["greedy"] and new["samples_right"] >= ADMIT_MIN:
            out["new"][cell] = {**reg["new"][cell], **new, "earlier_story": old}
        else:
            out["none"][cell] = {"earlier_story": old, "new_story": new}
    return out


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--model", required=True, help="the subject's key in wsbench.adapt.subjects")
    ap.add_argument("--out", required=True)
    ap.add_argument("--concurrency", type=int, default=4, help="live grader calls in flight")
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    reg = json.loads(STORIES.read_text(encoding="utf-8"))
    rows = candidates(json.loads(V6.read_text(encoding="utf-8")), reg)
    raw = out / "replies.json"

    def save() -> None:
        keep = ("cell", "kind", "story", "replies", "grades")
        text = json.dumps([{k: row[k] for k in keep} for row in rows], indent=1, ensure_ascii=False)
        raw.write_text(text + "\n", encoding="utf-8")

    if raw.exists():
        old = {(x["cell"], x["kind"]): x for x in json.loads(raw.read_text(encoding="utf-8"))}
        for row in rows:
            row.update({k: old[row["cell"], row["kind"]][k] for k in ("replies", "grades")})
    else:
        generate(a.model, reg["gate"], rows)
        for row in rows:
            row["grades"] = [None] * len(row["replies"])
        save()
    try:
        failed = grade(reg["gate"], rows, a.concurrency)
    finally:
        save()
    if failed:
        print(f"{failed} grader calls gave no verdict: run again (replies are kept)")
        return 1
    rec = record(a.model, reg, rows)
    text = json.dumps(rec, indent=1, ensure_ascii=False) + "\n"
    (out / "gated_stories.json").write_text(text, encoding="utf-8")
    print({k: len(rec[k]) for k in ("kept", "new", "none")})
    return 0


if __name__ == "__main__":
    sys.exit(main())
