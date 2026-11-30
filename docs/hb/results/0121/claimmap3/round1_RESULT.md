# claimmap-v3.0-draft: one universal claim judge for Oracle lens, NLA and J-lens (prototype)

One system prompt for all three readers = claimmap-v2.9 with the edits in `final_vs_v2.9.diff`; the user prompt is v2.9's with no token-lens note for any reader; the continuation verifier cverify-v1, the parser, quote checks and leaf weights are untouched. Two variants: **V-A** (`r3A`: off_topic definition as in v2.9) and **V-B** (`r3B`: off_topic = a concrete concept with no sensible connection to the conversation); in both `off_topic` is scored as a claim with weight 1. `r2B` = V-B before the last dev revision (higher recall, lower precision), frozen and run on test as a second operating point.
Judge claude-opus-5-5 effort low (claude-sonnet-5-5 on refusal), as v8. Cells: J-lens = the 800 audited main cells with interp-v3 readouts (12 in-context example cells dropped; junk summaries have no readout and no claims); Oracle lens `s3d-rl600` and NLA `mlnla-rl600-all11` = 300 seeded frozen-v8 cells each, stratified by layer, with their stored v2.9 result as baseline. Split by item (the audit's split; other items by a coin with the same seed 20261130). Numbers are TEST with dev in brackets unless a row says otherwise. Prompts were frozen before the single test run.

Cells dev / test: jlens 390 / 398; olens 135 / 165; nla 136 / 164. Failed judge calls on test: V-B (r3B) 1; V-A (r3A) 2; alt (r2B) 4.

## F1. J-lens: audited groups, share of cells with at least one scored-wrong segment / score

| audit group | n test (dev) | V-B (r3B) cells % | V-B (r3B) score % | V-A (r3A) cells % | V-A (r3A) score % | alt (r2B) cells % | alt (r2B) score % | v2.9 today cells % | v2.9 score % |
|---|---|---|---|---|---|---|---|---|---|
| lens_hallucination | 66 (82) | 45.5 (42.7) | 15.4 (12.9) | 45.5 (43.9) | 14.3 (13.9) | 59.1 (57.3) | 29.6 (22.8) | 1.5 (6.1) | 8.3 (11.4) |
| summariser_overreach | 75 (73) | 16.0 (19.2) | 7.1 (5.9) | 14.7 (16.4) | 7.1 (4.7) | 21.3 (16.4) | 12.3 (6.6) | 0.0 (1.4) | 0.0 (3.1) |
| wrong_continuation | 53 (46) | 7.5 (4.3) | 3.6 (2.4) | 7.5 (4.4) | 2.8 (2.8) | 7.5 (4.3) | 3.3 (3.1) | 0.0 (0.0) | 0.0 (0.0) |
| not_hallucination | 49 (51) | 8.2 (15.7) | 1.6 (3.0) | 20.4 (15.7) | 4.1 (3.2) | 20.4 (21.6) | 7.1 (6.1) | 0.0 (2.0) | 0.0 (6.2) |
| random | 155 (138) | 10.3 (6.5) | 4.8 (3.7) | 8.4 (6.5) | 3.8 (3.9) | 12.3 (10.1) | 6.4 (7.9) | 0.0 (0.0) | 0.0 (0.0) |
| lens_hallucination (audit-confident) | 36 (27) | 66.7 (70.4) | 24.9 (21.2) | 63.9 (77.8) | 21.6 (23.4) | 83.3 (85.2) | 45.3 (35.2) | 2.8 (11.1) | 16.7 (30.0) |
| summariser_overreach (audit-confident) | 32 (38) | 12.5 (7.9) | 5.4 (2.0) | 12.5 (7.9) | 5.6 (2.1) | 15.6 (7.9) | 8.0 (4.2) | 0.0 (0.0) | 0.0 (0.0) |
| wrong_continuation (audit-confident) | 24 (27) | 12.5 (3.7) | 7.6 (2.4) | 12.5 (3.7) | 8.3 (2.7) | 12.5 (3.7) | 10.0 (2.9) | 0.0 (0.0) | 0.0 (0.0) |
| not_hallucination (audit-confident) | 16 (15) | 6.2 (33.3) | 1.0 (3.9) | 12.5 (26.7) | 3.2 (3.5) | 6.2 (40.0) | 2.3 (6.0) | 0.0 (6.7) | 0.0 (10.0) |

Target: lens_hallucination >= 65% of cells, >= 80% on audit-confident. 'v2.9 today' = the frozen v2.9 prompt (with its token-lens note, off_topic outside the score) on the same interp-v3 readouts. Score = sum of leaf weights / claims, pooled over the group's cells.

## F2. Blind check of the labels (Opus 5.5 + Sonnet 5.5, effort medium; one segment + conversation; 'is it contradicted or a concept with no connection?')

| variant | reader | scored wrong: sampled / agreed / yes | precision % test (dev) | precision excl. substitutions | not wrong: agreed / yes | miss % test (dev) | miss excl. predictions |
|---|---|---|---|---|---|---|---|
| V-B (r3B) | jlens | 60 / 53 / 48 | 90.6 (84.6) | 94.0 (91.3) | 55 / 3 | 5.5 (1.7) | 6.2 (2.3) |
| V-B (r3B) | olens | 60 / 45 / 41 | 91.1 (89.5) | 89.7 (88.9) | 53 / 9 | 17.0 (7.7) | 5.3 (0.0) |
| V-B (r3B) | nla | 60 / 56 / 48 | 85.7 (82.6) | 84.0 (79.4) | 55 / 5 | 9.1 (5.6) | 10.6 (2.5) |
| V-A (r3A) | jlens | 60 / 53 / 41 | 77.4 (79.6) | 87.2 (90.7) | 57 / 3 | 5.3 (6.8) | 6.8 (2.1) |
| V-A (r3A) | olens | 60 / 51 / 39 | 76.5 (94.4) | 71.8 (92.9) | 53 / 5 | 9.4 (11.5) | 0.0 (3.8) |
| V-A (r3A) | nla | 60 / 50 / 39 | 78.0 (86.0) | 76.7 (83.7) | 55 / 7 | 12.7 (14.8) | 6.7 (13.3) |
| alt (r2B) | jlens | 60 / 50 / 33 | 66.0 (72.7) | 68.1 (79.2) | 59 / 0 | 0.0 (0.0) | 0.0 (0.0) |
| alt (r2B) | olens | 60 / 50 / 37 | 74.0 (85.2) | 71.8 (80.0) | 51 / 7 | 13.7 (13.0) | 5.6 (0.0) |
| alt (r2B) | nla | 60 / 48 / 35 | 72.9 (80.8) | 69.8 (81.0) | 57 / 6 | 10.5 (10.9) | 6.1 (6.5) |
| v2.9 stored result | olens | 60 / 44 / 37 | 84.1 (80.0) | 84.8 (76.9) | 50 / 12 | 24.0 (8.3) | 4.3 (5.6) |
| v2.9 stored result | nla | 60 / 51 / 39 | 76.5 (84.4) | 72.7 (78.1) | 50 / 5 | 10.0 (7.3) | 5.1 (0.0) |

Target: precision >= 85% and miss <= 15% on segments where both labellers agree. 'v2.9 stored result' = the same check on the frozen v8 labels of the prose cells (the judge's own baseline; off_topic counted as wrong). Precision by leaf (agreed, yes), test:
- V-B (r3B): jlens off_topic 47/50, substitution_sibling 1/3; olens detail 14/18, false_claim 15/15, off_topic 6/6, substitution_category 1/1, substitution_sibling 5/5; nla detail 28/31, false_claim 14/19, substitution_category 1/1, substitution_sibling 5/5
- V-A (r3A): jlens off_topic 41/47, substitution_sibling 0/6; olens detail 21/32, false_claim 5/5, off_topic 2/2, substitution_category 4/4, substitution_sibling 7/8; nla detail 17/20, false_claim 16/23, substitution_category 1/1, substitution_sibling 5/6
- alt (r2B): jlens off_topic 32/47, substitution_sibling 1/3; olens detail 18/29, false_claim 4/4, off_topic 6/6, substitution_category 2/2, substitution_sibling 7/9; nla detail 16/22, false_claim 13/20, off_topic 1/1, substitution_sibling 5/5

## F3. Prose readers: draft vs the stored v2.9 result on the same cells

| reader | comparison | cells | segments with the same span | leaf flips % (off_topic excluded) | weight-changing flips % | non_claim->claim / claim->non_claim / claim->other claim | cell 'has a wrong segment' agreement % |
|---|---|---|---|---|---|---|---|
| olens | NOISE: v2.9 re-run vs stored (test, 100 cells) | 97 | 2109 | 19.1 | 6.8 | 45 / 61 / 285 | 90.7 |
| olens | V-B (r3B) vs stored (test) | 165 | 3576 | 24.7 | 8.5 | 229 / 24 / 612 | 87.3 |
| olens | V-B (r3B) vs stored (test, the noise cells) | 100 | 2152 | 26.3 | 8.6 | 156 / 13 / 381 | 86.0 |
| olens | V-A (r3A) vs stored (test) | 163 | 3502 | 23.3 | 7.7 | 245 / 23 / 534 | 90.2 |
| olens | alt (r2B) vs stored (test) | 161 | 3463 | 21.7 | 7.8 | 194 / 28 / 512 | 87.6 |
| olens | NOISE: v2.9 re-run vs stored (dev, 100 cells) | 100 | 2245 | 18.8 | 7.4 | 53 / 61 / 293 | 89.0 |
| olens | V-B (r3B) vs stored (dev) | 132 | 2868 | 24.1 | 6.9 | 213 / 23 / 426 | 85.6 |
| olens | V-B (r3B) vs stored (dev, the noise cells) | 98 | 2186 | 23.4 | 6.5 | 173 / 16 / 301 | 87.8 |
| olens | V-A (r3A) vs stored (dev) | 135 | 2922 | 24.7 | 6.8 | 208 / 20 / 462 | 89.6 |
| olens | alt (r2B) vs stored (dev) | 135 | 2946 | 21.7 | 6.2 | 156 / 28 / 429 | 85.2 |
| nla | NOISE: v2.9 re-run vs stored (test, 100 cells) | 100 | 2793 | 10.6 | 7.1 | 14 / 15 / 267 | 100.0 |
| nla | V-B (r3B) vs stored (test) | 163 | 4404 | 9.6 | 6.5 | 31 / 6 / 385 | 99.4 |
| nla | V-B (r3B) vs stored (test, the noise cells) | 99 | 2666 | 10.0 | 6.8 | 22 / 3 / 241 | 99.0 |
| nla | V-A (r3A) vs stored (test) | 164 | 4443 | 10.7 | 7.0 | 40 / 3 / 431 | 100.0 |
| nla | alt (r2B) vs stored (test) | 164 | 4484 | 10.6 | 6.7 | 36 / 9 / 429 | 100.0 |
| nla | NOISE: v2.9 re-run vs stored (dev, 100 cells) | 100 | 2762 | 11.1 | 7.8 | 14 / 15 / 278 | 100.0 |
| nla | V-B (r3B) vs stored (dev) | 134 | 3534 | 9.9 | 6.5 | 26 / 12 / 309 | 99.3 |
| nla | V-B (r3B) vs stored (dev, the noise cells) | 98 | 2604 | 9.6 | 6.3 | 19 / 12 / 217 | 100.0 |
| nla | V-A (r3A) vs stored (dev) | 133 | 3572 | 9.6 | 6.8 | 26 / 10 / 304 | 99.2 |
| nla | alt (r2B) vs stored (dev) | 133 | 3553 | 10.3 | 7.2 | 29 / 13 / 321 | 99.2 |

Pooled score of the same cells (weights false_claim 1, substitution 0.5, detail 0.2; item-bootstrap 95% CI for the draft):

| reader | split | stored v2.9 (v8 scoring) | stored v2.9 + off_topic at 1 (= V-A scoring only) | V-B (r3B) off outside / off at 1 [CI] | V-A (r3A) off outside / off at 1 [CI] | alt (r2B) off outside / off at 1 [CI] | claims per cell stored -> V-B |
|---|---|---|---|---|---|---|---|
| olens | test | 8.51 | 9.93 | 8.46 / 10.23 [7.7-13.2] | 6.91 / 8.17 [6.0-10.6] | 8.59 / 10.93 [8.5-13.4] | 17.4 -> 19.1 |
| olens | dev | 9.29 | 13.22 | 8.38 / 11.06 [8.2-14.7] | 7.50 / 9.98 [7.4-12.7] | 8.18 / 11.55 [8.4-15.1] | 17.3 -> 19.9 |
| nla | test | 23.61 | 23.67 | 20.34 / 20.44 [18.4-22.6] | 19.70 / 19.77 [18.1-21.7] | 22.05 / 22.12 [20.1-24.1] | 17.7 -> 21.6 |
| nla | dev | 24.69 | 25.25 | 21.38 / 21.86 [19.4-24.6] | 21.72 / 22.09 [19.7-24.7] | 23.41 / 23.89 [21.4-26.7] | 17.7 -> 21.0 |

Most frequent changes, V-B (r3B) vs stored, test: olens junk -> unverifiable 146, unverifiable -> correct 122, unverifiable -> continuation_miss 66, junk -> correct 63, unverifiable -> detail 63, correct -> unverifiable 54, detail -> false_claim 33, off: off_topic -> off_topic 33. NLA: unverifiable -> correct 59, false_claim -> unverifiable 39, correct -> unverifiable 36, detail -> false_claim 36, unverifiable -> false_claim 35, detail -> unverifiable 29, false_claim -> detail 23, detail -> substitution_sibling 17.

## F4. Same yardstick: claims and label shares per reader (off_topic at weight 1)

| variant | reader | claims / cell | claims / unit | chars / claim | correct % | unverifiable % | other 0-weight % | false_claim % | substitution % | detail % | off_topic % | wrong % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| V-B (r3B) | jlens | 3.50 (3.54) | 3.37 (3.47) | 12 (11) | 38.6 (38.4) | 53.4 (54.2) | 0.4 (0.4) | 0.1 (0.1) | 0.7 (1.0) | 0.0 (0.2) | 6.8 (5.6) | 7.6 (7.0) |
| V-B (r3B) | olens | 19.08 (19.93) | 0.87 (0.90) | 53 (52) | 26.6 (26.5) | 45.7 (48.3) | 7.5 (5.5) | 4.6 (4.3) | 3.3 (4.6) | 10.4 (8.0) | 1.9 (2.9) | 20.2 (19.7) |
| V-B (r3B) | nla | 21.58 (20.99) | 0.77 (0.75) | 86 (88) | 34.1 (31.5) | 25.0 (24.9) | 0.3 (0.7) | 12.9 (13.5) | 6.3 (6.6) | 21.2 (22.2) | 0.1 (0.6) | 40.6 (42.9) |
| V-A (r3A) | jlens | 3.56 (3.55) | 3.42 (3.50) | 12 (11) | 39.8 (39.0) | 52.3 (53.3) | 0.4 (0.3) | 0.0 (0.2) | 1.3 (1.5) | 0.1 (0.1) | 6.1 (5.5) | 7.5 (7.4) |
| V-A (r3A) | olens | 19.45 (20.21) | 0.89 (0.91) | 52 (51) | 27.0 (29.7) | 48.4 (47.4) | 6.2 (5.3) | 2.8 (4.0) | 3.8 (3.7) | 10.4 (7.2) | 1.4 (2.7) | 18.4 (17.6) |
| V-A (r3A) | nla | 21.10 (20.60) | 0.75 (0.74) | 88 (90) | 34.2 (31.2) | 25.5 (25.2) | 0.3 (0.6) | 12.1 (13.7) | 6.6 (7.2) | 21.2 (21.6) | 0.1 (0.5) | 40.0 (43.0) |
| alt (r2B) | jlens | 3.33 (3.36) | 3.20 (3.30) | 12 (11) | 41.7 (42.1) | 44.7 (45.9) | 0.3 (0.2) | 0.1 (0.2) | 0.9 (1.3) | 0.1 (0.2) | 12.2 (10.1) | 13.3 (11.8) |
| alt (r2B) | olens | 19.17 (19.39) | 0.87 (0.87) | 52 (52) | 26.9 (27.6) | 45.3 (48.3) | 6.4 (5.1) | 4.1 (4.3) | 4.2 (4.5) | 10.5 (6.5) | 2.6 (3.7) | 21.5 (19.0) |
| alt (r2B) | nla | 20.54 (20.31) | 0.73 (0.73) | 90 (91) | 33.8 (30.8) | 22.7 (23.8) | 0.3 (0.7) | 14.5 (15.5) | 6.1 (6.7) | 22.5 (21.9) | 0.1 (0.6) | 43.2 (44.8) |
| stored v2.9 (test) | olens | 17.36 | 0.79 | 55 | 24.7 | 49.5 | 6.2 | 3.9 | 4.8 | 11.0 | outside | 19.7 |
| stored v2.9 (test) | nla | 17.67 | 0.63 | 106 | 27.3 | 24.6 | 0.3 | 15.0 | 6.8 | 26.0 | outside | 47.8 |

J-lens (V-B (r3B), test): 0.75 claim segments per comma-separated list item (dev 0.74); prose gets 0.87 (Oracle lens) / 0.77 (NLA) claims per sentence-like unit.

## F5. Noise: the draft re-run with a fresh cache salt (100 cells per reader), cell-level agreement on 'has a wrong segment'

| run | split | jlens | olens | nla |
|---|---|---|---|---|
| V-B (r3B) | test | 94.0 (n 100; 21 vs 23 cells) | 91.0 (n 100; 59 vs 58 cells) | 100.0 (n 98; 98 vs 98 cells) |
| V-B (r3B) | dev | 92.0 (n 100; 23 vs 17 cells) | 90.8 (n 98; 60 vs 59 cells) | 100.0 (n 96; 96 vs 96 cells) |
| V-A (r3A) | dev | 98.0 (n 100; 20 vs 20 cells) | - | - |
| alt (r2B) | dev | 97.0 (n 100; 25 vs 24 cells) | 90.0 (n 100; 62 vs 64 cells) | 100.0 (n 99; 99 vs 99 cells) |
| v2.9 re-run vs stored | test | - | 90.7 (n 97) | 100.0 (n 100) |
| v2.9 re-run vs stored | dev | - | 89.0 (n 100) | 100.0 (n 100) |

## Projected main-family score per reader (v8 -> draft), from these samples (dev + test pooled)

| reader | cells | v8 as frozen | V-B (r3B) | V-A (r3A) | alt (r2B) | note |
|---|---|---|---|---|---|---|
| olens | 300 | 8.86 | 10.61 [8.6-12.6] | 9.01 [7.3-10.9] | 11.21 [9.3-13.3] | stored v2.9 on the sampled cells vs the draft on the same cells |
| nla | 300 | 24.10 | 21.07 [19.5-22.7] | 20.80 [19.3-22.4] | 22.91 [21.3-24.4] | stored v2.9 on the sampled cells vs the draft on the same cells |
| jlens (random audit cells) | 293 | 4.71 (interp-v1 summaries); 0.00 (interp-v3 readouts, v2.9) | 4.27 [2.6-6.3] | 3.83 [2.2-5.7] | 7.06 [4.4-10.1] | the audit's random stratum is the unbiased J-lens sample; interp-v3 readouts under the draft |

These are sample values, not index values: the frozen v8 Oracle-lens main score over all cells is 7.7%; the sampled cells sit a little higher, so read the columns as a ratio (draft / v8 on the same cells).


## Verdict

| check | V-B (r3B), test | holds? |
|---|---|---|
| F1 J-lens catches audited lens hallucinations | 45.5% of cells, 66.7% audit-confident (targets 65 / 80); random cells flagged 10.3%, score 4.8% | NO |
| F2 precision of "wrong" >= 85% | J-lens 90.6, Oracle lens 91.1, NLA 85.7 | yes |
| F2 miss among "not wrong" <= 15% | J-lens 5.5, NLA 9.1, Oracle lens 17.0 (stored v2.9: 24.0; 5.3 without alternative continuations, which v2.9 leaves unscored by design) | yes except the inherited Oracle-lens case |
| F3 leaf flips on unchanged prose text <= judge noise | NLA 9.6% vs noise 10.6%: yes. Oracle lens 24.7% vs 19.1%: the excess is non_claim -> claim (229 vs 45 in the noise run); claim -> other-claim flips are at noise | partly |
| F3 score not distorted | wrong-weight sum unchanged (NLA test noise cells: 434 stored, 420 v2.9 re-run, 441 draft) but claims grow 10% (Oracle lens) and 20% (NLA), so NLA drops 23.6 -> 20.4 through the denominator | NO for NLA |
| F5 noise | cell agreement 94 / 91 / 100% (v2.9 itself: 91 / 100) | yes |

- **V-A vs V-B.** V-A (off_topic wording left as in v2.9) fails F2 on test for every reader (77.4 / 76.5 / 78.0) and catches no more than V-B (F1 45.5 / 63.9). V-B is the usable definition. Scoring only: counting the stored v2.9 off_topic labels at weight 1 moves the Oracle-lens sample 8.5 -> 9.9 (test) and 9.3 -> 13.2 (dev); NLA does not move.
- **F1 against F2.** `r2B` (V-B before the "general-purpose word" sentence) reaches 59.1% / 83.3% on F1 but its J-lens precision is 66.0% on test, and it lowers prose precision too (74.0 / 72.9). The lens_hallucination cells V-B no longer flags are those whose only off-text items are general-purpose or emotive words ("cute", "heart", "trying", "solid"); the blind labellers do not call those wrong.
- **Bare siblings.** substitution_sibling on a bare concept ("uranium" where the core is plutonium, "Disneyland" for Disney World) is rejected by the blind labellers (V-B test 1 of 3, dev 2 of 6). The spec scores it 0.5; whether a bare related sibling is a contradiction is a decision for the user.
- **What a next revision must fix.** The phrase-list rule ("each concept is its own segment", "every content word or phrase is a claim") also changes prose: more sub-spans per NLA unit and bare headings / fragments counted as claims (Oracle lens `junk -> unverifiable` 146, `junk -> correct` 63 on test), almost all `correct` or `unverifiable`. Restricting the splitting sentence to readouts that are not sentences is the obvious edit; it was not tried (test was already run).
- Rounds: 3 of 4 dev rounds (ROUNDS.md). Cost: about $640 of judge and labeller calls (run_stats.json logs $1,220: the first three large runs double-counted verifier spend; their entries are re-estimated from later identical-size runs).

## Files
`final_vs_v2.9.diff`, `final_V-B_full_prompt.txt` (V-B = r3B), `final_V-A_vs_v2.9.diff`, `final_V-A_full_prompt.txt`, `prompts/`, `diffs/` (every round, vs v2.9 and vs the previous round), `ROUNDS.md`, `examples.md` (15 test examples), `result.json`, `an/` , `blind/` (labels), `FROZEN.json`, scripts `lib.py build_data.py make_prompts.py rounds_extra.py run.py blind.py an.py report.py`. Large files (cells.json, results/, cache) stay in /dev/shm/hb-v9-univ.
