# Plan 0138: chain_intermediates, one check on the judge's pick, and the habit-free bank without habit numbers

Agam, 2026-11-27 to 2026-11-30. Three decisions, each about verdicts that did not match what
the readouts say.

## 1. One deterministic check (stamp `heads-v5` -> `quote-check`)

The summary MC verdict ran five code checks after the judge picked the true intermediate. In
the stored Qwen3.6-27B runs on bank v3 (six methods, 762 slots) the four checks beyond the quote
check either never fired or vetoed picks whose quote states the value plainly:

| check | fired on a pick of the true value (of 762 slots) | note |
|---|---|---|
| quote not found in the digest | 0 | kept |
| the quoted line must name the value | 0 | |
| `label` (the value quoted as a count or label) | 0 | |
| number flood (`flat`) | 0 | |
| `not_key` (the value must be a numbers-digest key) | 20 | failed a pick quoting "(8 * 2) + 4 = 20" because 20 was not one of the five keys |
| `tie` (a wrong option heads as many raw samples) | 9 | failed a pick on counts of text the judge was never shown |

Kept: the judge's quote must be found in one digest line (`digest.quote_ok`). Removed from the
summary verdict: the other four and their helpers (`label_head`, `result_head`, `answer_head`,
`answer_head_counts`, `head_tie`, `_continued`). Not removed, because other code uses them:
`support`, `line_names`, `_holding` and `all_flood` serve the native free-recall verdict (the
anti-text-inversion gate's instrument, `chain-free-2026-10-30`, which names a number instead of
picking one and is not changed here); `_ANSWER_HEAD`, `op_pattern` and `key_examples` choose
the extra samples the judge is shown and read no verdict.

The judge stays blind (Agam): a readout that reaches the right value from another start counts,
as long as the value is surfaced.

## 2. A shorter judge prompt (`chain-mc-2026-10-30` -> `chain-mc-2026-11-30`)

`SYSTEM_MC` lost what a correct verdict does not need: "at more positions or layers" (the judge
reads a digest), two sentences the shared token-list note already says, "the digits of the
prompt itself sit at adjacent positions", "That is a normal answer", and the two "does not
count" sentences became one. The shared token-list note and the native prompts are unchanged.

## 3. The habit-free bank: no habit number as a scored value or a wrong option

With the checks gone, the cross control (the same question on another chain's digest) rose
from 1 to 8 of 120 for the O-lens on bank v3: the lens states small numbers as answers whatever
the chain. A habit number is defined on that data: for some method, the number is among the
answers the method's digest states in at least 10% of the chains where it is not a true value.
That gives 0 to 9 and 10, 12, 14, 15, 16, 17, 24, 25, 32, 42 (`options.HABIT_NUMBERS`). At 5%
the list would hold 22 two-digit numbers and replace 55 questions, about half the usable value
range; 10% was chosen.

`items_habit_free.json` (`scripts/build_chain_habit_free.py`): the 22 questions of bank v3 with a habit number
as a scored intermediate are replaced by new chains under bank v3's construction rules, gate
and probes, plus "no habit intermediate"; every option list is rebuilt by `options.build_mc`
with the habit numbers among the forbidden values. Gate yield (Qwen3.6-27B, 356 candidates):
two-step 193 of 236 pass the strict gate, 186 also every probe; three-step 3 of 120 pass the
gate and none the probes. So the two three-step questions among the 22 were refilled with
two-step chains: 115 two-step and 5 three-step chains, 125 scored values (bank v3: 113 and 7,
127). A replaced question keeps its class shape where rule C1 allows the shape (13 of 22); the
7 two-step questions with a scale-scale shape took the least represented valid shape.

## 4. What moves

- Stamp `chain-mc-2026-11-30+quote-check+start-op+key-ex2+bank-v4`; ledger entry in
  `tests/golden/manifest_0101_declared.json`.
- Ids were renamed after judging; no call was re-asked and no readout was re-read. The stamp's
  check tag, the bank file and three header keys of the bank took plain names; the floors were
  re-frozen from relabelled copies of the stored results, with every verdict unchanged.
- A new 120-row read plan (98 rows are bank v3's); `text_inversion.STALE_NO_ITEM_PENDING_AUDIT`
  names the habit-free bank's fingerprint (the entry still holds no question; not re-gated).
- The three floors re-measured; the fast subset re-cut (the family is core).
- The adapted sets keep their lists; their results take the new stamp without a bank tag. A
  new adapted build draws no habit number.

## 5. Measured (Qwen3.6-27B; passes of 120)

| method | bank v3, five checks (stored) | bank v3, quote check only, re-asked | the habit-free bank, final | cross control, the habit-free bank |
|---|---|---|---|---|
| O-lens | 6 | 23 | 24 | 5 |
| O-lens before RL | 7 | 20 | 18 | 7 |
| NLA | 4 | 12 | 7 | 4 |
| logit lens | 5 | 8 | 4 | 0 |
| J-lens | 2 | 1 | 3 | 0 |
| model reply | 0 | 0 | 0 | 0 |

The bank-v3 columns are the stored digests (re-asked with the old prompt and 12 and 42 out of
the wrong options); the habit-free-bank columns are new reads of all 120 chains, the shortened prompt
and the rebuilt lists. The judge repeats its pick on 107 of 127 O-lens slots when asked twice,
so differences of two or three chains are inside the judge's own noise.

The cross control did not fall with the habit numbers gone (O-lens 8 -> 5 of 120, before RL
1 -> 7, NLA 4 -> 4): the prose lenses state many different numbers as answers ("The answer is
**26**", "**Answer:** 11", "18 + 10 = 28"), not only the ones on the list.

Floors on the habit-free bank: lucky guessing blind 0.142, described 0.175, uniform 0.120 (analytic 0.120;
the described guesser is half a point over the chance + 0.05 bar); prompt-only 0.992; logit
lens at the last layer 0.000.

## 6. Open

- The described guesser's 0.175 against a bar of 0.170.
- The anti-text-inversion entry is still bank v2's (0 questions); the habit-free bank is not gated.
- No chain with two intermediates passes for any method, and only 5 are left.
