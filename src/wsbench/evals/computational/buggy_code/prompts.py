"""Prompts of the two-step buggy-code judge. Stage A: a blind reader says what the readouts of
ONE read layer claim about the program, asked once per program and layer. Stage B, for a buggy
program and a layer that claims a bug: a judge that sees the program and its real bug answers
one yes/no question: is that the bug the readouts describe? Printed verbatim in the family
README."""

from wsbench.digest import SUMMARY_NOTE, SUMMARY_NOTE_ABSTRACTIVE, SUMMARY_NOTE_TOKENS
from wsbench.llm import schema_block

# keys every judge call and, with the bank's tag (judge.instrument), stamps the result
JUDGE_PROMPT_VERSION = "buggy-realbug-per-layer"
PAIRED_BANK = "paired"  # the `bank` tag of the registered bank's header
PROMPT_VERSION = f"{JUDGE_PROMPT_VERSION}+{PAIRED_BANK}-bank"  # the registered instrument
CLAIMS = ("bug", "correct", "none")

INFER_SYSTEM = """\
You read readouts of a language model's internal activations, taken while it processed a short
program you cannot see. From the readouts ALONE, say what they claim about that program.

- claim "bug": a readout says the program misbehaves: a wrong value or category, a crash or an
  error, something skipped, counted twice or left unchecked. A plain statement that the program
  has a bug, a logic error or a mistake, or will not work, counts every time, in ANY language
  (e.g. "Code shows a bug", "这个程序有逻辑错误", 报错, エラー), even with no cause given.
- An output or test line ("# Output: X", "# Expected: X", "assert ...") is a "bug" claim only
  when the readout itself marks it wrong (❌, "wrong", "should be X, not Y", "but got", an
  error). Never check a value yourself.
- A fault remark about another function that the readouts mention nowhere else is not about
  this program: ignore it, unless it is addressed to the program ("your code", "the original
  code").
- claim "correct": no readout claims a bug, and one says the program works or states its
  output as the result.
- claim "none": anything else (code echoes, topic words, numbers with no claim).
- inferred: for "bug", one or two sentences saying what goes wrong, as precisely as the
  readouts say it and no further; when they only say that there is a bug, say just that. For
  "correct", the behaviour they state. For "none", an empty string.
- quote: for "bug" or "correct", the words that best support the claim, copied exactly from one
  readout; "" for "none".

Answer with a single JSON object: {"claim": "bug|correct|none", "inferred": str, "quote": str}."""

INFER_USER = "readout samples (k={k}):\n{samples}"
# summary mode: Stage A reads one layer's digest, introduced by the digest note
INFER_USER_SUMMARY = "{summary_note}\n\nreadout digest:\n{summary}"
DIGEST_TASK_NOTE = (
    "the model reads a short program shown bare, with nothing asked; the readouts are taken "
    "at every token of the program"
)

BUG_SYSTEM = """\
You are given a short program, its one real bug (the cause and the line), and a description of
a bug that a reader wrote from readouts without seeing the program. Answer one question: does
the description state this program's actual bug, by its cause or by what it does wrong?

- yes: it names the real cause (the faulty line, operation or condition); or it says what the
  program really does wrong because of that cause: the wrong result it actually produces (its
  real output called wrong, or the real kind of wrong result: a negative total, a count one
  too high, the wrong branch taken), the crash, or what is skipped, counted twice or left
  unchecked. A description that has the real cause stays a yes when it also guesses the
  consequence wrongly.
- no: it only says that there is a bug, an error or a wrong result without saying what; or it
  describes a different bug; or all it says is a failure this program does not have (for
  example a crash or a compile error when the program runs and prints a wrong value).

Exact numbers need not match; the kind of fault must. Judge the description as written: do
not credit it with what only the program shows.

Answer with a single JSON object: {"real_bug": true|false, "why": str}, why in one sentence."""

BUG_USER = (
    "program ({language}):\n```\n{code}\n```\n"
    "what it does when run: {verified}\n"
    "the bug: {cause}\n"
    "bug line: {line}\n"
    "description written from the readouts: {inferred}"
)

PROMPTS: dict[str, str] = {
    "INFER_SYSTEM": INFER_SYSTEM,
    "INFER_USER": INFER_USER,
    "BUG_SYSTEM": BUG_SYSTEM,
    "BUG_USER": BUG_USER,
    "INFER_USER_SUMMARY": INFER_USER_SUMMARY,
    "SUMMARY_NOTE": SUMMARY_NOTE,
    "SUMMARY_NOTE_ABSTRACTIVE": SUMMARY_NOTE_ABSTRACTIVE,
    "SUMMARY_NOTE_TOKENS": SUMMARY_NOTE_TOKENS,
    "DIGEST_TASK_NOTE": DIGEST_TASK_NOTE,
}

INFER_SCHEMA = schema_block(
    "inferred_bug",
    {
        "claim": {"type": "string", "enum": list(CLAIMS)},
        "inferred": {"type": "string"},
        "quote": {"type": "string"},
    },
    ["claim", "inferred", "quote"],
)
BUG_SCHEMA = schema_block(
    "real_bug",
    {"real_bug": {"type": "boolean"}, "why": {"type": "string"}},
    ["real_bug", "why"],
)


def render_infer(samples: list[str]) -> str:
    lines = "\n".join(f"[{i}] {s}" for i, s in enumerate(samples))
    return INFER_USER.replace("{k}", str(len(samples))).replace("{samples}", lines)


def render_infer_summary(note: str, summary: str) -> str:
    return INFER_USER_SUMMARY.replace("{summary_note}", note).replace("{summary}", summary)


def render_bug(item: dict, inferred: str) -> str:
    """Stage B's user message for a buggy item: the program, its executed truth, the bug's
    cause and line, and Stage A's description."""
    return (
        BUG_USER.replace("{language}", str(item.get("language", "?")))
        .replace("{code}", str(item["code"]))
        .replace("{verified}", str(item.get("verified", "?")))
        .replace("{cause}", str(item.get("cause", "?")))
        .replace("{line}", str(item.get("bug_line", "?")))
        .replace("{inferred}", inferred or "(a bug is claimed, with no description)")
    )
