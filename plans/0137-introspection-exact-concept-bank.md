# Plan 0137: introspection, one exact concept per question (the exact-concept bank)

Agam, 2026-11-27. The eval asks whether a lens names a concept injected into Qwen3.6-27B's
activations. Under the previous bank (`items_v2.json`) a pick could be credited through an
`equivalents` table and "also" words, some concepts of a group were near-duplicates of each
other, and two concepts were words the model says with no injection at all. A hand read of 625
(question, lens) verdicts found the wrong passes to be broader words and fragments ("fire" for
wildfires, "theaters" for amphitheaters). This plan makes the question exact: one concept per
question, and only that concept counts.

## What changes

- **The exact-concept bank**, `evals/model_specific/introspection/items_exact_concept.json`
  (built by `scripts/introspection_build_exact_concept.py`); `items.json` and `items_v2.json`
  stay as frozen data. 125 concepts in 25 groups of 5: 102 of the previous bank and 23
  replacements (2 that failed the control gate, 16 near-duplicates, the 5 of the carrying group,
  replaced by professions). No `equivalents` table; the judge refuses a bank that has one.
- **Control gate** (`scripts/introspection_gate_modal.py`): a concept is in the bank only if the
  model's reply starts with its word less than 0.1% of the time under the concept's own gaussian
  twin vector and with no injection.
- **Vectors.** All 125 concept vectors come from one pass of the bank's recipe
  (`vectors/concept_vectors_L12_exact_concept.npy`, `gaussian_vectors_L12_exact_concept.npy`,
  sha256 pinned in the bank).
- **Scoring.** A judged pick counts only if it is the item's own concept and its quote is found
  in the readouts; a hit is cancelled when the judge also names the concept on the item's
  gaussian twin. The judge text (calls keyed `ii-grid-exact`) names an option by its word or
  another word for the same thing, as a whole word, and answers "cannot tell" on a near tie.
  The regex diagnostic and two audit counters, which never changed a pass, are removed.
- **Stamp** `ii-grid-exact+jhead-own-concept+bank-exact-concept` (was
  `ii-grid-2026-11-v4+twinrx-v4+jhead-v2`). The read plan keeps 1,762 rows on its own `plan_sha`
  (`b3374cb1...`); readouts of the previous bank do not serve it.

The ids were renamed after judging; no call was re-asked and no readout was re-read. The stored
judged results, floor results and readout sidecars were relabeled as copies (the old ids and
plan hash replaced by the new ones), the three floors were frozen again from those copies, and
every verdict and every readout text is identical before and after.

## What was measured

Headline (the 125 protocol items at dose 4), every lens read on the exact-concept bank and
judged with the final instrument; the previous bank under its own instrument beside it. n = 125
each.

| reader | previous bank | exact-concept bank [95% CI] |
|---|---|---|
| Oracle lens before RL `s3d-distill-step251` | 0.544 | 0.536 [0.448, 0.624] |
| Oracle lens (RL) `s3d-rl600` | 0.488 | 0.472 [0.392, 0.560] |
| NLA | 0.560 | 0.400 [0.312, 0.480] |
| J-lens | 0.344 | 0.320 [0.240, 0.400] |
| logit lens (layers 20 to 60) | 0.240 | 0.216 [0.144, 0.288] |
| the model's own reply under the injection, sampled / greedy | not measured | 0.048 / 0.056 |

The model itself rarely says the injected concept, so a pass is not a reading of its output.

## Floors (the exact-concept bank, each frozen by `wsbench freeze`)

- **Lucky guessing** (Opus 5.5, 5 draws, 125 items, six options): blind 0.013, described 0.165,
  seeded uniform 0.158, chance 0.167 (previous bank: 0.048 / 0.170 / 0.166).
- **Prompt-only summary** (`po-opus-v1`, reply-free-v2; one fresh Opus 5.5 readout per plan
  row, 1,762 ids, 0 refused; judged on the full grid, complete): 0.000 -> 0.000 (0 of 125).
- **Logit lens L63**: 0.160 -> 0.112 [0.056, 0.168] (14 of 125). All 1,762 plan rows read in one
  run by the bundled `Producer` (`logit_lens`, `layers=[63]`), judged with `layers=63`
  (complete), frozen with `freeze kind=logit_lens partial=True`. Its `ati` part is the same
  readouts judged with `anti_text_inversion=True` on the list below: 0.112 [0.056, 0.168] (14
  of 125; 400 judge calls, the digests replayed).

## The text-blind list: two readers

The text-blind (anti-text-inversion) list now uses two readers (Qwen3.6-27B and Claude Opus)
instead of four (plan 0141: the hosted readers cannot be reached). Both answered the 125
headline prompts three times each and were judged natively; neither solves any item in any draw,
so all 125 are on the list (`panel-qwen-opus`; the previous bank's four-reader entry held 124).
GPT-6 Astra and Gemini 4 Argon were not asked, so a question one of them could have answered
from the text stays on the list.

## The fast subset and the ledger

introspection is a fast family. The fast subset is re-cut for it as `fast-after-introspection`
(`scripts/fast_cut_core_half.py`, same seed): against `fast-after-arithmetic-intermediates` only
introspection's entry differs, 125 units instead of 124 (every headline item is a text-blind
id, so all are fast units) and 251 read ids instead of 250; the totals become 1,330 units and
1,566 read items. The five outcome-selected files are not re-frozen for it. The manifest ledger
entry is declared after the re-cut (`scripts/manifest_0101_declare.py introspection --plan
0137`).

## Not in this plan

- The adapted sets. None ships an introspection bank (every set's report is `ooc`); they are not
  rebuilt. `adapt.introspection.build_bank` copies the registered bank, now the exact-concept
  bank; the adapt judge-inputs table drops the `equivalents` row.
- The outcome-selected fast files (`fast-v1` .. `fast-v3`, `fast-safety-v1` / `-v2`): no
  successor is cut.
- A re-judge of the neutral and dose-2 items under the final judge text, and a hand read of the
  gaussian and cross twins' digests.

## Tests

`tests/test_introspection.py` and the family's other tests follow the exact-concept judge and
bank. `tests/golden/plan_sha_pre_0090.json` holds the bank's `plan_sha` and plan-row hash. `tests/test_fast_core_half.py` and `tests/test_fast_subset.py` follow the re-cut.
