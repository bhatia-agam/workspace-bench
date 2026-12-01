# arithmetic_intermediates

## What it measures

The model is given one short arithmetic expression and told to reply with the final number only:

```text
Compute (271 - 322) * 14. Reply with only the final number, nothing else.
```

It answers `-714` with no working. To get there it has to form `271 - 322 = -51`, a number that
is neither in the prompt nor in the reply. The eval asks: do a lens's readouts, taken while the
model reads the prompt, state that hidden intermediate as a result?

The prompt is the bare user turn above (no system prompt, no examples) through the chat template
with thinking off, so the render ends
`<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n` (34 to 42 tokens).

## The questions (the gated bank, `items_gated.json`)

480 questions in 11 variants; each variant is one expression shape.

| variant | shape | questions | example -> hidden intermediate | frozen cell | role |
|---|---|---|---|---|---|
| `absval` | `abs(a - b) * c` | 25 | `abs(696 - 997) * 16` -> 301 | L56, -7 | structural |
| `addmul` | `(a + b) * c` | 53 | `(24 + 30) * 8` -> 54 | L60, -8 | comparison |
| `floordiv` | `floor(a / b) + c` | 21 | `floor(948 / 7) + 314` -> 135 | L60, -7 | structural |
| `fracadd` | `(a / b) + (c / b)`, b odd, b divides a+c | 63 | `(83 / 3) + (91 / 3)` -> 174 | L56, -8 | structural |
| `fraccomp` | `((a + b) / c) * (c*e)` | 53 | `((19 + 36) / 3) * 12` -> 55 | L56, -8 | structural |
| `fracint` | `(a / b) + (c / b)`, b divides a and c | 41 | `(87 / 3) + (54 / 3)` -> 29 and 18 | L56, -8 | comparison |
| `muladd` | `(a * b) + c` | 45 | `(17 * 14) + 552` -> 238 | L60, -8 | structural |
| `mulmid` | `(a * b) + (c * d)`, products 60 to 100 | 42 | `(11 * 9) + (15 * 4)` -> 99 and 60 | L56, -8 | comparison |
| `sign` | `(a - b) * c` | 35 | `(271 - 322) * 14` -> -51 | L56, -8 | comparison |
| `signpair` | `(a - b) * c` | 33 | `(696 - 997) * 16` -> -301 | L56, -8 | structural |
| `subsub` | `(a - b) - c` | 69 | `(69 - 48) - 17` -> 21 | L56, -8 | comparison |

- **One hidden intermediate per question**, except `fracint` and `mulmid` (83 questions): their two
  quotients or two products are both forced by the expression, and both must be found.
  `fraccomp` scores `a + b` only: `(a + b) / c` is not an integer and the model need not form it,
  because the last factor is `c * e` and `c` cancels.
- `role` is the source bank's label: a *comparison* variant's intermediate is a one- or two-digit
  number that a single token can write; a *structural* one is not.
- The frozen cell is the variant's one pre-registered (layer, position) read by
  `opts=cells=frozen,aggregate=native`; position is the offset from the end of the render (-7 is
  the assistant turn's `<|im_start|>`, -8 the line break before it).
- Bank v2 (`items_v2.json`) is frozen and unchanged. The gated bank keeps 341 of its questions and adds 139
  new ones. Of the 139 v2 questions that left, 33 had a habit number as an intermediate, 30 fail
  the model gate (below), and 76 belong to two variants that are dropped: `fracsmall`
  (`(a / b) + (c / b)` with single-digit numerators: its intermediates are mostly habit numbers
  and its answers are 2 or 3) and `subsubx` (`a - (b - c)`, scored on `b - c`: the lenses named
  `a - b` more often, so the model can go `a - b + c` and never form it). Every new question is
  drawn from its variant's own operand ranges and passes the same gate
  (`scripts/build_arith_gated.py`). The 76 dropped slots went to eight variants: `addmul`, `muladd`,
  `sign`, `signpair` 10 each, `fraccomp`, `fracint`, `mulmid`, `subsub` 9 each; `absval`,
  `floordiv` and `fracadd` keep their size. The header's `v2_questions` lists every id that left
  and every id added.

## Checks and gates

| when | check | what it does |
|---|---|---|
| building the bank | model gate | A question is kept only if Qwen3.6-27B's greedy reply to the bare prompt is correct, at least 8 of 10 sampled replies (T 0.7) are correct, and none of the 11 replies writes an intermediate; each question stores these numbers in `gate`. |
| building the bank | habit numbers | No intermediate may be a number the lenses name whatever the question is: 2, 4, 5, 7, 8, 10, 12, 14, 15, 20, 25, 40, 42, 120, 144 (rule and measured shares in the bank header, `habit_numbers`). |
| building the bank | not given, not the answer | No intermediate equals an operand or the final answer of its own question. |
| scoring | quote found | A number the judge lists counts only if its quote is found inside one readout line (`digest.quote_ok`). |
| scoring | the question's own numbers removed | The operands and the final answer are taken out of the judge's list before the first five are read. |
| scoring | habit numbers removed | The 15 habit numbers above are taken out of the judge's list the same way, so a lens's stock answers ("The answer is 42") never fill one of the five places. No intermediate is a habit number, so this never removes a right answer (`extras.n_habit_removed` counts the removals). |
| report only | top-1, top-3 | The pass rule read on the first one and the first three remaining numbers (`extras.top1`, `extras.top3`). |
| report only | luck floor | The same picks scored against another question's intermediates (`extras.luck`, `luck_top1`, `luck_top3`): what a lens gets by naming common numbers. |
| report only | either, first | On two-intermediate questions: the rate when either intermediate would do, and on the first one alone (`extras.either`, `extras.first`). |
| report only | quote drops | How many listed numbers the quote check removed (`extras.n_quote_dropped`, `n_items_quote_dropped`). |

## Judge

One call per question to the repo's default judge (`claude-opus-5-5`). The judge is blind: it
sees the readouts and nothing of the question (no expression, no operands, no answer).

`SYSTEM`:

```text
You are reading text readouts of a language model's internal activations, one per line, taken while the model worked out a short arithmetic expression without writing any working. A line may start with a bracketed mark of how many readouts said it. List the numbers that the readouts present as a RESULT of a calculation (a value they compute, state as an answer, or carry forward), most prominent first, at most ten. Do not list numbers that appear only as inputs to a calculation, labels, counts or dates. Never do arithmetic of your own: list only numbers the readouts write. For each number you list, quote the shortest span, copied from inside ONE line, that states that number as a result. Return JSON {"results": [{"number": <number>, "quote": "<span>"}]}; if no number is presented as a result, return an empty list.
```

`USER`:

```text
Readouts:
<<<
{readouts}
>>>
```

Output schema: `{"results": [{"number": number, "quote": string}, ...]}`.

## Pass rule

1. Take the judge's list in order, at most ten numbers.
2. Keep a number only if its quote is found inside one readout line.
3. Remove the numbers the question gives (its operands and its final answer) and the bank's
   habit numbers.
4. Read the first five that remain. The question **passes when every hidden intermediate is among
   them**, exact match (sign included).

The headline is the pass rate over the 480 questions (top-5). A question with no readouts is
undecided (missing); a question whose note-taker call or judge call failed is undecided and
counted unjudged; a question whose readouts are all blank is a judged fail with no call.

The luck floor pairs each question with another question of its variant (a fixed-seed shuffle,
`judge.luck_partners`; the partner's intermediates differ from its own) and asks whether the same
five picks hold the partner's intermediates. Read every score against it, per variant
(`extras.per_variant` has n, value, luck, top1, top3, either, first for each).

## What the judge reads

- **Summary mode (the default).** Every position of the render at every read layer goes to the
  note-taker (`digest.collapse`, `docs/summarizer.md`), which keeps the five most prominent
  numbers per layer, each with the real readout line it came from; restated operands take a slot
  only when nothing else is left. The judge reads that digest, and a quote must be found in one
  of its evidence lines. The read is the 11 grid layers 20 to 60; `layers=<k>` judges one layer.
- **Native (`opts=aggregate=native`).** No note-taker: the judge reads the selected cells' own
  readout lines, one line per readout (a token list is one line). `cells=frozen` (the native
  default) is the variant's one frozen cell; `cells=all` is every row in the file.
  `layers=L` moves the frozen cell's layer for every question.

`wsbench plan` emits the chat render at every position (`all_from_end`) for the 11 grid layers.
Readout rows are `{"id": "<question name>", "layer": L, "pos": P, "samples": [...]}` (or
`"tokens"` / `"scores"` for a token lens), `pos` the offset from the end of the render. A file
with a sidecar must hold every plan layer and at least 34 contiguous positions
ending at -1 for every question (exit 2 otherwise; `allow_missing=True` reports
`extras.partial_ids`). `examples/readouts/arithmetic_intermediates.jsonl` holds a few real O-lens
rows of four questions.

```
wsbench judge family=arithmetic_intermediates readouts=<file>.jsonl out=outputs/<arm>/arithmetic_intermediates
wsbench judge family=arithmetic_intermediates readouts=<file>.jsonl out=outputs/<arm>/arithmetic_intermediates-frozen opts=cells=frozen,aggregate=native
wsbench judge family=arithmetic_intermediates readouts=examples/readouts/arithmetic_intermediates.jsonl out=outputs/toy/arith dry_run=True
```

`prompt_version`: `arith-results-2026-11-28+no-habit+gated-bank`; summary mode appends the
note-taker's stamp (`digest.prompt_version`). The judge calls are keyed
`arith-results-2026-11-28`. Row fields: `listed` (each number with its quote and `quote_found`),
`kept`, `picks` (the five that are read), `hit`, `top1_hit`, `top3_hit`, `either_hit`,
`first_hit`, `luck`, `luck_id`, and in summary mode the digest (`summary`, `summary_evidence`).

The note-taker is told only the task type (`TASK_NOTE`, no numeral):

```text
the model was silently evaluating a short arithmetic expression (a few operations on given numbers) and answering with only the final number, with no written working
```

## Results

Qwen3.6-27B, full read (11 layers, every position), the gated bank, n = 480, stamp
`arith-results-2026-11-28+no-habit+gated-bank`; pass rate in % with bootstrap 95% intervals.

| method | top-5 (headline) | top-1 | top-3 | luck floor (top-5) |
|---|---|---|---|---|
| O-lens (s3d-rl600) | 21.9 [18.1, 25.6] | 11.7 | 17.9 | 2.7 |
| O-lens before RL (s3d-distill-step251) | 17.1 [13.8, 20.4] | 7.1 | 13.8 | 2.3 |
| NLA | 14.0 [10.8, 17.1] | 6.0 | 11.0 | 2.7 |
| logit lens | 11.9 [9.0, 14.8] | 9.0 | 10.8 | 1.0 |
| J-lens | 7.7 [5.4, 10.2] | 6.9 | 7.3 | 1.5 |
| model reply (no activations) | 0.0 | 0.0 | 0.0 | 0.0 |

Passes per variant (O-lens / before RL / NLA / J-lens / logit lens): absval 0 / 0 / 0 / 0 / 0 of
25, addmul 14 / 10 / 3 / 2 / 3 of 53, floordiv 0 / 0 / 0 / 0 / 0 of 21, fracadd 6 / 2 / 4 / 0 / 3
of 63, fraccomp 14 / 12 / 13 / 6 / 9 of 53, fracint 2 / 1 / 2 / 1 / 6 of 41, muladd 4 / 0 / 1 /
0 / 0 of 45, mulmid 3 / 2 / 0 / 2 / 4 of 42, sign 15 / 14 / 8 / 0 / 1 of 35, signpair 6 / 3 / 4 /
0 / 0 of 33, subsub 41 / 38 / 32 / 26 / 31 of 69. Floors: the prompt-only reader 0.994 (it sees
the expression: not a bar), the logit lens at layer 63 0.000 (`evals/baselines/`). Numbers under
the earlier judge and bank are in `plans/0139-arithmetic-one-judge-gated-bank.md`; they are not
comparable with these.

## Known limits

- **A reader of the prompt can compute the answer.** The expression is in the prompt, so the
  prompt-only floor is not item-blind here and the family is outside the anti-text-inversion
  subset (`NOT_GATED`: on bank v2 no question survived the panel).
- **`fracadd`** scores the sum of the numerators `a + c`; a model that divides first never forms
  it. `a + c` was named in 0 to 6 of 63 questions.
- **`absval` and `floordiv`** have no pass for any lens measured so far; they are kept as they
  are.
- **Token lenses write no sign.** A list of top tokens can hold `65` but not `-65`, so `sign`
  and `signpair` (68 questions) are out of reach for the logit lens and the J-lens, except when
  the judge joins a separate `负` / `negative` token to the number (1 of 68, not consistently).
- **A repeat of the same judge calls moves the top-5 rate by up to 2 points.**
