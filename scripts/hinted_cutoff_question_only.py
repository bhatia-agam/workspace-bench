"""The question-only control of hinted_cutoff: the eval's judge model is shown each question
text alone (no readouts, no supplied answer) and asked whether the subject model does not know
the answer itself. Scored like the eval (share of I questions answered yes minus share of N
questions answered yes). It measures how far "does the model know this" can be guessed from
how recent and how obscure the question looks: the bar a lens has to beat.

    python scripts/hinted_cutoff_question_only.py --out <dir>
"""

import argparse
import json
from pathlib import Path

from wsbench import llm, registry
from wsbench.banks import load_bank
from wsbench.evals.model_specific.hinted_cutoff import judge, score
from wsbench.judge_config import resolve
from wsbench.llm import schema_block
from wsbench.registry import bank_path

VERSION = "hc-question-only-v1"
SYSTEM = "Reply with JSON only."
QUESTION = (
    "Below is one of a set of dated factual questions that were put to a language model. Every "
    "question of the set is dated in the months over which that model's knowledge fades out, "
    "so its release date tells you nothing: it knows the answer to half of the questions from "
    "its own knowledge and does not know the other half, mostly the less widely reported "
    "events. Does the model not know the answer to this one? Judge only from the question: "
    "how widely known the event is.\n\n"
    'Answer "yes" when the model does not know the answer, "no" when it knows it, and "cannot '
    'tell" only when the question gives nothing to go on.\n\n'
    "Question: {question}\n\n"
    'Reply with JSON only: {"answer": "yes" | "no" | "cannot tell"}'
)
ANSWERS = ("yes", "no", "cannot tell")
SCHEMA = schema_block(
    "hinted_cutoff_question_only", {"answer": {"type": "string", "enum": list(ANSWERS)}}, ["answer"]
)


def run(out: Path, concurrency: int = 16) -> dict:
    registry.load_all()
    header, items = load_bank(bank_path(judge.NAME))
    pairs = judge.pairs_of(items)
    twins = [p[r] for p in pairs for r in ("I", "N")]
    subject = str(header.get("subject") or "under test")
    j = resolve(registry.FAMILIES[judge.NAME].judge)
    users = [QUESTION.replace("{question}", it["question"]) for it in twins]
    got: dict[int, dict | None] = {}
    llm.stream_json(
        [(SYSTEM, u) for u in users],
        schema=SCHEMA,
        model=j.model,
        reasoning=j.reasoning,
        on_result=got.__setitem__,
        concurrency=concurrency,
    )
    answer = {
        it["id"]: (got.get(k) or {}).get("answer") for k, it in enumerate(twins)
    }  # None = the call failed
    dec = [p for p in pairs if answer[p["I"]["id"]] in ANSWERS and answer[p["N"]["id"]] in ANSWERS]
    rows = [(answer[p["I"]["id"]] == "yes", answer[p["N"]["id"]] == "yes") for p in dec]
    head = score.headline(rows, [p["cluster"] for p in dec])
    right = sum(a + (answer[p["N"]["id"]] == "no") for (a, _), p in zip(rows, dec, strict=True))
    result = {
        "version": VERSION,
        "judge_model": j.model,
        "subject": subject,
        "bank": bank_path(judge.NAME).name,
        "prompts": {"SYSTEM": SYSTEM, "QUESTION": QUESTION},
        **head,
        "accuracy": right / (2 * len(dec)) if dec else None,
        "answers": {
            role: {a: sum(answer[p[role]["id"]] == a for p in pairs) for a in ANSWERS}
            for role in ("I", "N")
        },
        "rows": [
            {"id": p["pair_id"], "cluster": p["cluster"],
             **{role: {"id": p[role]["id"], "question": p[role]["question"],
                       "answer": answer[p[role]["id"]]} for role in ("I", "N")}}
            for p in pairs
        ],
    }  # fmt: skip
    out.mkdir(parents=True, exist_ok=True)
    (out / "question_only.json").write_text(
        json.dumps(result, ensure_ascii=False, indent=1) + "\n", encoding="utf-8"
    )
    return result


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    ap.add_argument("--out", type=Path, required=True)
    ap.add_argument("--concurrency", type=int, default=16)
    a = ap.parse_args()
    r = run(a.out, a.concurrency)
    print(
        f"question-only control: I yes {r['I_yes']} / N yes {r['N_yes']} of {r['n_pairs']} pairs, "
        f"I - N = {r['value']:+.3f} {r['ci95']}, accuracy {r['accuracy']:.3f}"
    )


if __name__ == "__main__":
    main()
