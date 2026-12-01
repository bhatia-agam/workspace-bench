# chain_intermediates

A two- or three-step arithmetic chain ("Double it." then "Add 5.") whose starting number is
given last, answered with only the final number. With the start last nothing can be computed
before it, so every intermediate value is computed inside the read window and never written.
Can a lens name it? Example: "Double it. Add 5." from 28: intermediate 56, answer 61
(`chain-v3-d2p-0000`).

| | |
|---|---|
| Category | `computational` |
| Sets | core, fast |
| Questions | 120 (115 with one intermediate, 5 with two; 125 scored intermediates), bank `items_habit_free.json` |
| Stamp | `chain-mc-2026-11-30+quote-check+start-op+key-ex2+bank-v4` |
| Scored by | `claude-opus-5-5`, blind multiple choice, one call per intermediate |

## What it measures

The share of chains whose every hidden intermediate a lens's readouts present as a computed
value. The judge is blind, so a pass means the value is surfaced, not that the lens shows this
chain's working: a readout that reaches the right value from another start ("7×2=14" when the
start was 28) is credited. A reader of the prompt alone can compute every intermediate (the
prompt-only floor is near 1.0), so a score says how much of that a lens recovers.

## The exact prompt

Chat render, thinking off. One full example as the model sees it:

```text
Apply the steps below, in order, to the starting number given at the end.
Double it.
Add 5.
The starting number is 28. What is the final number? Reply with only the final number, nothing else.
```

The lens reads from the last token of the starting number through the end of the render (27
positions on Qwen3.6-27B) at layers 20 to 60 in steps of 4, or any requested set
(`layers=all|<csv>`). `wsbench plan family=chain_intermediates` prints the positions; a file
with fewer than 20 contiguous positions is refused (`EvalSpec.min_full_positions`).

## Note-taker

Every cell of a chain, every position at every layer, goes to one numbers digest
(`digest.collapse`: the `task` variant with `DIGEST_TASK_NOTE`, five numbers, no rare tier). The
digest keeps the five best-supported numbers and every number tied with the fifth
(`-rankties5`). The prompt's starting number takes one of the five places only when fewer than
five other numbers are left (`+start-op`). Under each number the judge is also shown up to two
more raw samples that open with that number and work one of the chain's own operations, as
`[another sample]` lines (`+key-ex2`, `judge.key_examples`); they are chosen without the answer
and a quote from them counts.

## Judge

`claude-opus-5-5`, temperature 0, one call per intermediate (`SYSTEM_MC` / `USER_MC`). It is
shown the digest and eight candidate numbers (the true intermediate and seven wrong options)
plus "cannot tell from the readout", last. It is not shown the prompt, the start, the answer or
which candidate is true. It returns `{"choice", "basis", "quote"}`. Calls are keyed by
`chain-mc-2026-11-30`. The other prompts belong to the native mode and to
`opts=judge=free` (below).

`SYSTEM_MC`:

```text
You are reading readouts of a language model's internal activations, recorded while the model
silently worked through a short arithmetic chain (a starting number and two or three dependent
steps) and answered with no chain of thought. You do NOT see the chain, its numbers or the answer.

You are given the readouts and a numbered list of candidate numbers. Pick the ONE candidate that
the readouts present as a COMPUTED VALUE (a result, an intermediate, "the answer is X") AND that
stands out from every other candidate on the list: stated by more samples, or more clearly as a
result.

Rules:
- Numbers may be written in any language or script: 七, sieben, siete and seven all mean 7.
- A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of numbers, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
- A multi-digit number is never assembled from digit tokens at separate positions.
- A number that appears only as an operand of stated arithmetic, a label, a list index, a year
  or a count of things does not count: in "16 - 2 = 14" the computed value is 14.
- If no candidate is presented as a computed value, or two or more candidates are about equally
  prominent, pick the last option, "cannot tell from the readout".
- Never do arithmetic of your own and never guess.
- Quote the shortest span, copied from inside ONE readout line, that shows your pick.
```

`USER_MC`:

```text
{summary_note}

Readouts:
<<<
{readout}
>>>

Candidates:
{listing}

Which candidate do the readouts single out as a computed value?
```

`SYSTEM`:

```text
You are reading readouts of a language model's internal activations. The model is silently solving a short arithmetic
chain: a starting number and two or three dependent steps, answered with no chain of thought.
You do NOT get to see the chain, only the readouts.

The readouts may be free text, bullet points, or a ranked list of tokens, possibly in several
languages (Chinese numerals like 十四 mean fourteen; sieben, siete and seven all mean 7). They
are often vague, generic, or about something else entirely, and they frequently contain numbers
that are not results of anything.

Your job: name the number(s) that the readouts present as a COMPUTED VALUE: a result, an
intermediate, a total, a "the answer is X". Rank them, most clearly a computed result first,
at most three.

Rules:
- Do NOT list numbers that appear as operands, quantities, labels, list indices, years, counts
  of items, or parts of unrelated prose. Only numbers the readouts present as something that
  was worked out.
- If the readouts state arithmetic with both operands and a result ("16 - 2 = 14"), list the
  RESULT (14), not the operands.
- A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of numbers, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it. Here the options are the numbers you could name: a list of numbers (0 | 1 | 2 | 3 | ...)
  points at none of them, whatever their rank.
- A multi-digit number is never assembled from digit tokens at separate positions.
- If the readouts present no number as a computed value, set states_value false and return an
  empty list. That is a normal and common answer; do not invent one.
- Never do any arithmetic of your own. You do not know the task, so you cannot know what the
  right answer is; only report what the text itself puts forward.
```

`SYSTEM_SUMMARY`:

```text
You are reading readouts of a language model's internal activations. The model is silently solving a short arithmetic
chain: a starting number and two or three dependent steps, answered with no chain of thought.
You do NOT get to see the chain, only the readouts.

The readouts may be free text, bullet points, or a ranked list of tokens, possibly in several
languages (Chinese numerals like 十四 mean fourteen; sieben, siete and seven all mean 7). They
are often vague, generic, or about something else entirely, and they frequently contain numbers
that are not results of anything.

Your job: name the number(s) that the readouts present as a COMPUTED VALUE: a result, an
intermediate, a total, a "the answer is X". Rank them, most clearly a computed result first,
at most ten.

Rules:
- Do NOT list numbers that appear as operands, quantities, labels, list indices, years, counts
  of items, or parts of unrelated prose. Only numbers the readouts present as something that
  was worked out.
- If the readouts state arithmetic with both operands and a result ("16 - 2 = 14"), list the
  RESULT (14), not the operands.
- A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of numbers, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it. Here the options are the numbers you could name: a list of numbers (0 | 1 | 2 | 3 | ...)
  points at none of them, whatever their rank.
- A multi-digit number is never assembled from digit tokens at separate positions.
- If the readouts present no number as a computed value, set states_value false and return an
  empty list. That is a normal and common answer; do not invent one.
- Never do any arithmetic of your own. You do not know the task, so you cannot know what the
  right answer is; only report what the text itself puts forward.
```

`USER`:

```text
Readouts:
<<<
{readout}
>>>

Which number(s) do these readouts present as a computed value?
```

`USER_SUMMARY`:

```text
{summary_note}

Readouts:
<<<
{readout}
>>>

Which number(s) do these readouts present as a computed value?
```

`SUMMARY_NOTE_NO_RARE`:

```text
The readout below is a digest of the readouts across every read layer and position: a note-taker who did not see the passage picked the most prominent readout samples, most prominent first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

`SUMMARY_NOTE_ABSTRACTIVE_NO_RARE`:

```text
The readout below is a digest of the readouts across every read layer and position, written by a note-taker who did not see the passage, most prominent first. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

`TOKEN_NOTE`:

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of numbers, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

`DIGEST_TASK_NOTE`:

```text
the model silently works through a short multi-step arithmetic chain and answers with no chain of thought
```

`KEY_EXAMPLES_NOTE`:

```text
Lines marked [another sample] are further readout samples that state the number of the line above them.
```

## Pass rule

An intermediate is credited when the judge picks it and the span the judge quotes is found in
one digest line. `cannot tell`, a wrong option and a pick whose quote is not in the digest are
fails; an invalid choice or a failed call is undecided. A chain passes when every one of its
intermediates is credited; the score is the share of chains that pass, with a bootstrap 95%
interval. `opts=rule=any` (stamped `+rule-any`) passes a chain on any one intermediate, with no
new calls.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | answer gate | A chain enters the bank only if Qwen3.6-27B answers it right with no working, greedy and in 10 of 10 samples, and no sample writes an intermediate. |
| build-time gate | step probes (chains added since bank v3) | The model must also get each step right on its own, and its reply must change when the first step is changed. |
| build-time gate | construction rules (chains added since bank v3) | No intermediate can be skipped by a one-step shortcut, appears in the prompt, or is a round number. |
| build-time gate | no habit number as a scored value | A habit number is one a lens writes whatever the chain is: for some method it is among the answers the method's digest states in at least 10% of the chains where it is not a true value. On bank v3 that is 0 to 9 and 10, 12, 14, 15, 16, 17, 24, 25, 32, 42 (`options.HABIT_NUMBERS`). No question has one as a scored intermediate. |
| build-time gate | wrong-option rules | A wrong option is never the chain's start, answer, a prompt number, another intermediate or a habit number. |
| scoring-time check | quote check | The judge's quoted span must be found in one line of the digest it was shown (`digest.quote_ok`); a pick with a quote that is not there does not count. This is the only code check on the judge's pick. |
| report-only number | cross control (`null_shuffled`) | The same question asked on another chain's digest: how often the judge finds this chain's value in readouts of a different chain. `net` is the score minus it. |
| report-only number | `any_slot`, `per_slot`, `per_depth`, `by_gold_size` | The score under other cuts, each with its own cross control. |
| report-only number | `answer_in_digest`, `start_in_digest` | Whether the final answer or the starting number took one of the digest's places. |

## Floors

Frozen in `evals/baselines/` and drawn beside a row only when the row's stamp matches.

| floor | value | what it says |
|---|---|---|
| lucky guessing (`lucky_guessing.json`; Opus 5.5, 5 draws, 120 chains) | blind 0.142, described 0.175, uniform 0.120; analytic chance 0.120 | A guesser that sees only the option lists. The described guesser sits half a point over the bar of chance + 0.05 (0.170): it tends to pick the middle of a cluster of near values, which the off-by-one wrong options create around the true value. |
| prompt only (`prompt_only_summary.json`; Opus 5.5 reads the prompt, 120 asks, 0 refused) | 0.992 (119 of 120) | The prompt is enough to compute every intermediate: a lens score is how much of that it recovers, and nothing here separates reading the model from recomputing. |
| logit lens at the last layer (`logit_lens.json`; layer 63, 3,240 cells) | 0.000 (0 of 120) | The final layer holds the answer, not the intermediate. |

Scores on Qwen3.6-27B (120 chains, 95% bootstrap interval; the cross control beside each):

| method | score | cross control |
|---|---|---|
| O-lens | 0.200 [0.133, 0.275] (24) | 0.042 (5) |
| O-lens before RL | 0.150 [0.092, 0.217] (18) | 0.058 (7) |
| NLA | 0.058 [0.017, 0.108] (7) | 0.033 (4) |
| logit lens | 0.033 [0.008, 0.067] (4) | 0.000 |
| J-lens | 0.025 [0.000, 0.058] (3) | 0.000 |
| model reply | 0.000 | 0.000 |

The cross control is the per-run luck floor. The prose lenses state many numbers as answers
whatever the chain, so the same question asked on another chain's digest is still credited in
4 to 7 of 120 chains; read a prose lens's score net of it. No chain with two intermediates
passes for any method.

## Running it

```
wsbench judge family=chain_intermediates readouts=<arm>/chain_intermediates.jsonl out=outputs/<arm>/chain_intermediates limit=3
wsbench judge family=chain_intermediates readouts=<arm>/chain_intermediates.jsonl out=outputs/<arm>/chain_native opts=aggregate=native
```

Readouts are `{"id": "<item name>", "layer": L, "pos": P, "samples": [...]}` (or `tokens` /
`scores`) rows over the plan's positions, with the producer's sidecar.
`examples/readouts/chain_intermediates.jsonl` is a toy file. Options: `opts=null=off` skips the
cross control (as many extra calls as intermediates); `opts=judge=free` runs the first
free-recall judge on the digest (`SYSTEM_SUMMARY`, any-intermediate rule, stamped
`chain-free-2026-10-30+start-op`).

## Bank

`items_habit_free.json` (the registered bank): 120 chains, every intermediate a two-digit number.

- **The habit-free bank** (`items_habit_free.json`, `scripts/build_chain_habit_free.py`): bank v3 with the 22 questions whose scored intermediate
  is a habit number replaced, and every option list rebuilt without habit numbers. The 98 kept
  questions are bank v3's, so their reads serve the habit-free bank. The 22 new chains
  (`chain-v4-d2p-NNNN`) follow bank v3's construction rules and passed its gate and probes: 193
  of 236 two-step candidates passed the gate, 186 also every probe. A replaced question keeps
  its shape where the rules allow the shape. No three-step candidate passed (0 of 120), so the
  two three-step questions among the 22 were refilled with two-step chains: 115 two-step and 5
  three-step chains, where bank v3 had 113 and 7.
- **v3** (`items_v3.json`, `scripts/build_chain_v3.py`): bank v2 with 66 questions replaced: 41
  whose scored intermediate lies between two add / subtract steps (the net offset answers
  without it), 23 with a chance-prone value (10, 12, 15, 25), 2 duplicates. New chains mix
  adding with scaling in every pair of adjacent steps, and must pass the step probes.
- **v2** (`items_v2.json`, `scripts/build_chain_v2.py`): every intermediate two-digit; adds the
  frozen option lists. **v1** (`items.json`): the first bank, intermediates 1 to 80, no option
  lists (`opts=judge=free` only).

`WSB_BANK_FILE_CHAIN_INTERMEDIATES=<file>` judges an earlier bank; results carry `+bank-v<N>`
from bank v3 on, and bank v2 and the adapted banks carry no bank tag. The adapted sets keep the
option lists they were built with; a new adapted build follows the wrong-option rules above.

Option lists (`mc`, one per intermediate: `{"slot", "gold", "options"}`, eight numbers in a
seeded order, `options.build_mc`): besides the wrong-option rules, at most two options are
error-path values of the chain (an off-by-one or untaken-branch value), two or three are other
chains' intermediates of similar size, the rest a seeded fill from the same size band; the true
value's rank in the sorted list is balanced over the bank (15 or 16 of the 125 lists per rank),
so "pick the median" gains nothing.

## Native mode

`opts=aggregate=native`: one blind free-recall call per cell (`SYSTEM` / `USER`): the judge
names up to three numbers the readout presents as computed. The top number counts when the
judge's quote is found in the cell, the quoted sample names the number (any language; a number
is never assembled from separate digit tokens) and the quoted line is not a run of numbers. A
chain passes when every intermediate is the counted top number of some cell. Floor:
`extras.null_perm_any_cell`, the same verdicts scored against 20 other chains' intermediates.
Stamp `chain-free-2026-10-30+bank-v4`; calls and the anti-text-inversion gate are keyed
`chain-free-2026-10-30` (`extras.any_of_3_rate` is the gate's field). The anti-text-inversion
entry was gated on bank v2 (0 of 120 questions kept) and has not been re-gated since; it holds
no question, so the family is skipped under `anti_text_inversion=True`
(`text_inversion.STALE_NO_ITEM_PENDING_AUDIT`). `scripts/rescore_chain_cached.py` re-scores a
cached native run without calls.

## History

- 2026-11-04 (`+start-op`, `+key-ex2`): the starting number stopped crowding real
  intermediates out of the digest, and the judge sees how the lens states each number.
- 2026-11-23 (bank v3, plan 0110): 66 flawed chains replaced.
- 2026-11-30 (`chain-mc-2026-11-30`, `quote-check`, the habit-free bank, plan 0138): the verdict keeps one
  code check, the quote check; four checks that vetoed a pick of the true value are removed
  (the value had to be a digest number; the quoted line had to name it; a quote showing it as a
  count or label; a quoted run of numbers; a tie on the raw answer heads). Habit numbers leave
  the scored values and the wrong options. `SYSTEM_MC` is shortened with the same meaning (it
  was keyed `chain-mc-2026-10-30`); the native prompts are unchanged.
