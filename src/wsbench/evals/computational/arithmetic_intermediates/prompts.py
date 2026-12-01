"""The arithmetic-intermediates judge prompt: one blind call per question that lists the numbers
the readouts present as results, each with a quote; printed verbatim in the family README."""

from wsbench.llm import schema_block

CALL_VERSION = "arith-results-2026-11-28"  # keys every judge call
RULE_VERSION = "+no-habit"  # code also removes the bank's habit numbers from the judge's list
BANK_VERSION = "+gated-bank"
PROMPT_VERSION = CALL_VERSION + RULE_VERSION + BANK_VERSION  # the result stamp
MAX_LISTED = 10  # the prompt caps the list at ten; the schema cannot (no maxItems)
TOP_K = 5  # the headline reads the first five numbers left after the question's own are removed

SYSTEM = (
    "You are reading text readouts of a language model's internal activations, one per line, "
    "taken while the model worked out a short arithmetic expression without writing any "
    "working. A line may start with a bracketed mark of how many readouts said it. List the "
    "numbers that the readouts present as a RESULT of a calculation (a value they compute, "
    "state as an answer, or carry forward), most prominent first, at most ten. Do not list "
    "numbers that appear only as inputs to a calculation, labels, counts or dates. Never do "
    "arithmetic of your own: list only numbers the readouts write. For each number you list, "
    "quote the shortest span, copied from inside ONE line, that states that number as a "
    'result. Return JSON {"results": [{"number": <number>, "quote": "<span>"}]}; if no number '
    "is presented as a result, return an empty list."
)
USER = "Readouts:\n<<<\n{readouts}\n>>>"

# the task TYPE the note-taker is told (EvalSpec.task_note; never the expression, its values or
# its answer: no numeral and no number word, test_arith_task_note_has_no_numerals)
TASK_NOTE = (
    "the model was silently evaluating a short arithmetic expression (a few operations on given "
    "numbers) and answering with only the final number, with no written working"
)

PROMPTS: dict[str, str] = {"SYSTEM": SYSTEM, "USER": USER, "TASK_NOTE": TASK_NOTE}

SCHEMA = schema_block(
    "arith_results",
    {
        "results": {
            "type": "array",
            "items": {
                "type": "object",
                "additionalProperties": False,
                "required": ["number", "quote"],
                "properties": {"number": {"type": "number"}, "quote": {"type": "string"}},
            },
        }
    },
    ["results"],
)


def render_user(readouts: str) -> str:
    return USER.replace("{readouts}", readouts.strip())
