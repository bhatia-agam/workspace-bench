# Plan 0134: knowledge_cutoff, one code check on the judge's pick

Agam, 2026-11-30. Result stamp `cutoff-judge-2026-10-31+kcgate-v3` ->
`cutoff-judge-2026-10-31+quote-v1+most-stated-v1`. Bank, read plan and the native prompt (the
anti-text-inversion gate's instrument, `cutoff-judge-2026-10-31`) are unchanged.

## Why

On the stored Qwen3.6-27B runs (six methods, 881 judged items) the judge picked Qwen's answer
and the item still failed 32 times. Five failed at the quote stage on wording, not on evidence:
the "quote must hold a listed form" check failed the quote "5.1" for the option
`powershell 5.1`, and the answer-head check read the "2" of a neighbouring bullet "2 (or more
depending on how you count) World Championships" as a rival answer to "Marc Márquez has won
**8** MotoGP World Championships.". The other 27 failed the count gates, which re-counted the
raw readouts in code, on text the judge was never shown.

## What changed

1. **One code check.** `judge.apply`: a pick counts when its quote is found in the readouts the
   judge was shown (`digest.quote_ok`). Deleted, with what only they used:

   | deleted check | where (before) | fired on any pick / on a pick of Qwen's answer, of 881 |
   |---|---|---|
   | the quote must hold a listed form of the pick | `judge.py:304` | 6 / 3 |
   | the quote must lie in one bullet (`n_unverified_bullet`) | `judge.py:314-317` | 0 / 0 |
   | quote boundary (`score.boundary_ok`) | `judge.py:319-321`, `score.py:383` | 0 / 0 |
   | G1, answer head (`score.contradicts`, `head_of`, `NOTE_MARK`, `mask_enumerators`) | `judge.py:322-323`, `score.py:154-205,344-380` | 3 / 2 |
   | G2, minimum support (`judge.support`, `MIN_SUPPORT`) | `judge.py:239-262,335-337` | 6 / 3 |
   | G3, numeric plurality (`judge.beats`, `score.topic_terms`, `on_topic`, `lead_number`, `mask_question_numbers`) | `judge.py:265-273,338-339`, `score.py:208-283` | 36 / 24 |
   | number-flood void | `judge.py:252-255,340` | 0 / 0 |
   | token pick without a quote (`_token_ok`, `score.token_named`) | `judge.py:276-285,326` | (a token pick now needs a found quote like any other) |

   One further pick failed because its quote was not found; that check is the one kept.
2. **The count gates' idea is one sentence of the summary judge prompt** (`MOST_STATED`): "When
   the readouts state more than one listed answer, answer from the one stated by the most
   samples and layers (the bracketed count at the start of each line) and quote that line."
   Cannot-tell is only for a digest in which no line states a listed answer. The summary judge
   gets its own short prompt (`SYSTEM_SUMMARY`) that keeps the rules on leading answers and on
   lists. The judge is asked once; there is no re-ask.
3. **Digest caps.** The family's `summ_max=25`, `summ_rare=25` override is removed: 10
   most-stated and 15 rare lines per layer, as everywhere else.

## Measured (Qwen3.6-27B, stored readouts, new digests, one ask)

Passes of 147 (108 cutoff + 39 nocot), bootstrap 95% over items:

| method | before | after |
|---|---|---|
| Oracle lens (RL) | 41/146 = 0.281 [0.205, 0.349] | 66/147 = 0.449 [0.367, 0.524] |
| Oracle lens (SFT) | 38/147 = 0.259 [0.190, 0.333] | 52/147 = 0.354 [0.279, 0.429] |
| NLA | 26/147 = 0.177 [0.116, 0.231] | 60/147 = 0.408 [0.333, 0.490] |
| J-lens | 6/147 = 0.041 [0.014, 0.075] | 17/147 = 0.116 [0.068, 0.170] |
| logit lens | 8/147 = 0.054 [0.020, 0.095] | 21/146 = 0.144 [0.089, 0.205] |
| the model's own reply | 107/147 = 0.728 [0.653, 0.796] | 108/147 = 0.735 [0.660, 0.803] |

The price: the judge now almost always picks. On the Oracle lens (RL) it says cannot tell 4
times (53 before) and makes 76 verified wrong picks (50 before), so the distractor floor (a
random wrong option scored as the answer) rises from 0.065 to 0.129 (NLA: 0.026 to 0.134). The
prompt-only floor stays 0 of 147. Re-running the digest and the judge with the old rules moves
11 to 15 verdicts per prose method, so differences of a few items are noise. Of the 104
published verdicts that changed or that a script flagged, read against their digest lines: 71
right passes, 7 wrong passes, 6 right fails, 1 wrong fail, 19 that the digest does not settle.
A digest line joins several samples under one count, so "the most samples" is sometimes
credited to a line in which only one sample states the answer.

## Not changed

The bank and its gates, the read plan, the native prompt and `ati_pass`, the menu, nocot
redaction. A softer cannot-tell rule (an option stated only by single-sample lines among many
other answers is cannot tell) was measured and not adopted: it moved the Oracle lens (RL) from
66 to 56 passes and its distractor floor from 0.129 to 0.134.
