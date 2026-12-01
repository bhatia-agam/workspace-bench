# Plan 0139: arithmetic_intermediates, one judge call and the gated bank

Agam, 2026-11-27 / 30. Status: done on branch `pr/eval-arithmetic-intermediates`.

## Why

The O-lens scored 41% on arithmetic_intermediates, but most of that was not reading. Three things
inflated it:

1. **The judge named inputs as well as results, and any hit among up to 55 numbers passed.** The
   digest keeps five numbers per layer over 11 layers; the summary judge was asked for "every
   number the readout uses in a calculation", and a question passed when any kept number matched.
2. **Habit numbers.** The prose lenses answer "42" to a third of all questions whatever is asked
   (first pick on 41% of questions for the pre-RL O-lens, among the first five on 67%), and 12, 2,
   7, 4 and a few others on 10 to 37%. Eight questions had 42 or 12 as their intermediate.
3. **The bank was not gated uniformly.** Only 351 of 480 questions recorded a sampled gate; 31
   fail one when it is applied to all.

Layers of code had grown around the old rule (a 2% then 5% tolerance that never applied because
every scored intermediate is an integer, numeral verification, a digest-key filter, a flat-list
void, a quote that vouched for the top value only, a batched per-layer native call).

## What changed

**Judge (stamp `arith-results-2026-11-28+no-habit+gated-bank`).** One blind call per question in
every mode. The judge lists the numbers the readouts present as a RESULT, most prominent first,
at most ten, with one quote per number. Code then does three things: keeps a number only if its
quote is found in one readout line (`digest.quote_ok`, the one check), removes the question's
operands and final answer and the bank's 15 habit numbers, and reads the first five that remain. The question passes when every hidden intermediate
is among them, exact match. Report-only: the same rule on the first one and first three
(`top1`, `top3`), the luck floor (the same picks against another question's intermediates, a
fixed-seed partner inside the variant) for each, `either` / `first` on two-intermediate
questions, and the numbers the quote check dropped. The note-taker (five numbers per layer) is
unchanged. Native modes (`cells=frozen`, `cells=all`) use the same call on the cells' own lines.

Deleted with their tests and README text: `TOLERANCES`, `item_tolerance`, `tolerance_ok`,
`quantities`, `supports`, `verified`, `_quote_values`, `_quote_vouches`, the digest-key filter,
the flood void and its extras, the batched `cells=all` prompt and schema, the accuracy bands and
the per-layer protocols of this family. Shared helpers other evals use are untouched
(`digest.number_flood`, `key_values`, `number_keys`, `gate_texts`, the summary notes,
`mc.token_note`).

**The gated bank (`items_gated.json`; bank v2 frozen).** `scripts/build_arith_gated.py` writes
gate requests for the 480 questions of bank v2 and 1,200 fresh candidates (100 per variant, the variant's own operand
ranges, `gen_arith.build`), `scripts/arith_gate_modal.py` (Modal app `wsb-arith-gate`, one B200,
3 minutes) collects Qwen3.6-27B's replies, and the builder keeps a question only if

- the greedy reply is correct, at least 8 of 10 sampled replies (T 0.7) are correct and none of
  the 11 replies writes an intermediate (numbers stored per question in `gate`);
- no intermediate is a habit number: 2, 4, 5, 7, 8, 10, 12, 14, 15, 20, 25, 40, 42, 120, 144.
  Rule: for any of the five lenses' stored full runs on bank v2, judged twice with the new judge,
  the number is the first pick on at least 5% of questions or among the first five on at least
  10%, counting only questions whose intermediate it is not.

Two variants are dropped (Agam, after the first results): `fracsmall` (its intermediates are
sums of two single digits, mostly habit numbers; 5 questions were left, answers 2 or 3) and
`subsubx` (`a - (b - c)` scored `b - c`, but the lenses named `a - b` more often: the model can
go `a - b + c`). Their 76 slots go to eight variants: `addmul`, `muladd`, `sign`, `signpair` 10
each, `fraccomp`, `fracint`, `mulmid`, `subsub` 9 each; the hard variants `absval`, `floordiv`
and `fracadd` keep their size. 11 variants, 480 questions.

341 questions of bank v2 are kept and 139 are new: 76 for the dropped variants, 33 for a habit number,
28 below 8 of 10 sampled, 2 greedy wrong. `fraccomp` keeps one intermediate (`a + b`): its second
value `(a + b) / c` is not an integer and the model need not form it. `fracint` and `mulmid` keep
two, and both are required. Items carry only the fields code reads plus `gate`.

**Anti-text-inversion.** The family moves to `NOT_GATED` and its frozen entry is dropped: the
prompt is the expression, every panel reader computed the intermediate, and 0 of 480 survived on
bank v2.

**Fast subset.** The bank change makes the frozen fast subset stale for this family, so the
branch's last commit re-cuts it as `fast-after-arithmetic-intermediates` with the documented
command and seed (`scripts/fast_cut_core_half.py`); only this family's 240 units move.

## Flagged, not changed

- `fracadd` scores the sum of numerators `a + c`; a model that divides first never forms it.
- `absval` and `floordiv` are at 0 to 1 passes for every lens; kept as they are (Agam).
- Token lenses write no sign, so `sign` and `signpair` (68 questions) are out of their reach.

## Pending

- The adapted per-model sets are not rebuilt. They still list `fraccomp`'s second, non-integer
  intermediate, which the every-intermediate rule can never match, and they carry no habit rule
  and no stored gate numbers; rebuild them with the gated bank's rules before reading their arithmetic row
  under the new stamp.
- `text_inversion.ALL_POSITIONS` / `NATIVE_LAYERS` still name the family for the adapted sets'
  recorded gates.

## Measured

Qwen3.6-27B, full read (11 layers, every position), n = 480, pass rate in % with bootstrap 95%
intervals. "Before" is bank v2 under the earlier judge; "new judge, bank v2" re-judges the same
stored digests without the habit rule; the last four columns are this code on the gated bank
(the kept questions' stored reads plus a fresh read of the new questions).

| method | before | new judge, bank v2 | gated bank: top-5 | top-1 | top-3 | luck floor (top-5) |
|---|---|---|---|---|---|---|
| O-lens (s3d-rl600) | 41.2 | 18.3 [15.0, 21.9] | 21.9 [18.1, 25.6] | 11.7 | 17.9 | 2.7 |
| O-lens before RL (s3d-distill-step251) | 38.5 | 15.0 [11.9, 18.3] | 17.1 [13.8, 20.4] | 7.1 | 13.8 | 2.3 |
| NLA | 34.2 | 14.6 [11.5, 17.9] | 14.0 [10.8, 17.1] | 6.0 | 11.0 | 2.7 |
| J-lens | 4.8 | 9.6 [7.1, 12.5] | 7.7 [5.4, 10.2] | 6.9 | 7.3 | 1.5 |
| logit lens | 10.2 | 14.2 [11.2, 17.5] | 11.9 [9.0, 14.8] | 9.0 | 10.8 | 1.0 |
| model reply (no activations) | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 | 0.0 |

A repeat of the same judge calls on bank v2 moved the top-5 rate by 0.2 to 2.1 points. Floors on
the gated bank: the prompt-only reader 0.994 (it sees the expression: not a bar), the logit lens at
layer 63 0.000.

The habit rule in the judge came from reading every question: without it, 42 was among the five
picks in 66% of the O-lens questions, with 2, 12, 120, 144 and 14 behind it, and the hidden
number then sat at judge places 6 to 10. Removing the habit numbers moved 10 to 20 kept
questions per prose lens from fail to pass and none from pass to fail.

The bank file, the stamp and the fast subset's name were renamed after judging; no call was
re-asked and no readout was re-read.
