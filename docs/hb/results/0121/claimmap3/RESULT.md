# claimmap-v3.0-draft, second cycle: fresh test set

Start = frozen V-B (r3B). Two frozen variants that differ in one sentence: **S-keep** (`u3K`: a bare concept that names a different member of the same class is `substitution_sibling`, as before) and **S-strict** (`u3S`: only when the text at or right around the read point has a different member in the very slot; a related member elsewhere is `unverifiable`). `off_topic` definition and scoring as V-B. Tuning used only the old dev and old test cells (3 rounds, ROUNDS2.md); the prompts were frozen (FROZEN2.json) before the single run on the fresh cells below.
Fresh cells, never used for tuning: J-lens 300 random main cells outside the audited 800, from items outside the audit, interp-v3 readouts made with the frozen interp-v3 prompt (9 junk summaries: no readout, no claims); Oracle lens 300 (11 layers: `s3d-rl600` for 20/36/44/48/60, `s3d-rl600-all11` for the rest) and NLA 300 (`mlnla-rl600-all11`, 11 layers), each from items that reader's earlier sample never used, with the stored v2.9 result as baseline. Judge claude-opus-5-5 effort low.
Failed judge calls: S-keep (u3K) olens 3, nla 1; S-strict (u3S) olens 4, nla 3.

## F2. Blind check (criterion of record): Opus 5.5 + Sonnet 5.5, effort medium; 80 scored-wrong + 80 not-wrong claim segments per reader

| variant | reader | wrong: sampled (pool) / agreed / yes | precision % | precision excl. substitutions | not wrong: agreed / yes | miss % | miss excl. predictions and same-slot alternatives |
|---|---|---|---|---|---|---|---|
| S-keep (u3K) | jlens | 38 (38) / 32 / 25 | 78.1 | 78.1 | 79 / 1 | 1.3 | 1.7 (1/59) |
| S-keep (u3K) | olens | 80 (930) / 70 / 60 | 85.7 | 81.5 | 75 / 10 | 13.3 | 7.1 (2/28) |
| S-keep (u3K) | nla | 80 (2470) / 69 / 57 | 82.6 | 83.6 | 68 / 2 | 2.9 | 1.9 (1/54) |
| S-strict (u3S) | jlens | 29 (29) / 25 / 23 | 92.0 | 92.0 | 78 / 0 | 0.0 | 0.0 (0/65) |
| S-strict (u3S) | olens | 80 (861) / 70 / 57 | 81.4 | 76.5 | 69 / 8 | 11.6 | 9.7 (3/31) |
| S-strict (u3S) | nla | 80 (2364) / 73 / 61 | 83.6 | 79.7 | 74 / 12 | 16.2 | 12.9 (8/62) |
| stored v2.9 labels (baseline) | olens | 80 (863) / 70 / 61 | 87.1 | 80.9 | 68 / 6 | 8.8 | 2.8 (1/36) |
| stored v2.9 labels (baseline) | nla | 80 (2389) / 70 / 56 | 80.0 | 78.6 | 73 / 9 | 12.3 | 12.1 (7/58) |

Targets: precision >= 85%, miss <= 15% (segments where both labellers agree). Precision by leaf, yes/agreed:
- S-keep (u3K): jlens off_topic 25/32; olens detail 23/32, false_claim 9/10, off_topic 12/12, substitution_category 5/5, substitution_sibling 11/11; nla detail 26/33, false_claim 19/20, off_topic 1/2, substitution_category 1/1, substitution_sibling 10/13
- S-strict (u3S): jlens off_topic 23/25; olens detail 23/33, false_claim 11/13, off_topic 5/5, substitution_category 2/2, substitution_sibling 16/17; nla detail 26/33, false_claim 20/25, off_topic 1/1, substitution_category 4/4, substitution_sibling 10/10
- stored v2.9: olens detail 18/25, false_claim 17/19, off_topic 3/3, substitution_category 6/6, substitution_sibling 17/17; nla detail 37/46, false_claim 7/10, substitution_category 3/3, substitution_sibling 9/11

## F3. Prose: draft vs the stored v2.9 result, against the noise of re-running v2.9 itself (100 fresh cells per reader)

| reader | run | cells | claims / cell | score, off_topic outside | score, off_topic at 1 | leaf flips % on same-span segments | weight-changing flips % | non_claim->claim / claim->non_claim / claim->other | same-span char share % | cell 'has wrong' agreement % |
|---|---|---|---|---|---|---|---|---|---|---|
| olens | stored v2.9, noise cells | 98 | 16.43 | 9.11 | 9.94 | - | - | - | - | - |
| olens | v2.9 re-run, noise cells (NOISE) | 98 | 16.69 | 7.39 | 8.40 | 15.9 | 4.8 | 64 / 37 / 227 | 98.3 | 94.9 |
| olens | S-keep (u3K), noise cells | 98 | 16.94 | 7.92 | 9.55 | 22.4 | 6.6 | 128 / 66 / 270 | 98.8 | 91.8 |
| olens | S-strict (u3S), noise cells | 98 | 16.74 | 7.15 | 9.09 | 22.4 | 7.1 | 119 / 70 / 273 | 98.7 | 90.8 |
| olens | stored v2.9, all cells | 300 | 17.03 | 8.00 | 8.74 | - | - | - | - | - |
| olens | S-keep (u3K), all cells | 297 | 17.61 | 7.72 | 8.94 | 20.2 | 5.7 | 357 / 190 / 767 | 97.9 | 89.2 |
| olens | S-strict (u3S), all cells | 296 | 17.57 | 6.95 | 8.31 | 19.8 | 5.4 | 352 / 172 / 769 | 98.3 | 87.8 |
| nla | stored v2.9, noise cells | 99 | 17.36 | 22.79 | 22.79 | - | - | - | - | - |
| nla | v2.9 re-run, noise cells (NOISE) | 99 | 17.03 | 22.58 | 22.58 | 10.8 | 6.7 | 20 / 12 / 262 | 87.4 | 97.0 |
| nla | S-keep (u3K), noise cells | 99 | 18.11 | 20.49 | 20.54 | 9.6 | 6.3 | 26 / 11 / 223 | 84.3 | 99.0 |
| nla | S-strict (u3S), noise cells | 99 | 17.59 | 20.68 | 21.09 | 9.8 | 6.0 | 27 / 5 / 231 | 84.9 | 98.0 |
| nla | stored v2.9, all cells | 300 | 17.42 | 22.91 | 23.17 | - | - | - | - | - |
| nla | S-keep (u3K), all cells | 299 | 18.21 | 22.50 | 22.81 | 10.0 | 6.7 | 69 / 22 / 717 | 83.3 | 98.7 |
| nla | S-strict (u3S), all cells | 297 | 18.02 | 22.19 | 22.68 | 10.2 | 6.7 | 69 / 19 / 725 | 83.4 | 98.7 |

Most frequent changes, S-keep (u3K) vs stored: Oracle lens junk -> unverifiable 227, correct -> unverifiable 145, unverifiable -> correct 143, unverifiable -> junk 127, junk -> correct 79, unverifiable -> detail 43, unverifiable -> continuation_miss 41, correct -> junk 37. NLA: unverifiable -> correct 101, unverifiable -> false_claim 97, false_claim -> unverifiable 83, false_claim -> detail 63, correct -> unverifiable 60, unverifiable -> detail 43, detail -> false_claim 39, junk -> correct 36.

## F4. Claims and label shares per reader (off_topic at weight 1)

| variant | reader | claims / cell | claims / unit | chars / claim | correct % | unverifiable % | other 0-weight % | false_claim % | substitution % | detail % | off_topic % | wrong % |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| S-keep (u3K) | jlens | 3.40 | 3.26 | 12 | 44.6 | 51.0 | 0.6 | 0.0 | 0.0 | 0.0 | 3.8 | 3.8 |
| S-keep (u3K) | olens | 17.85 | 0.80 | 56 | 25.7 | 51.5 | 5.3 | 3.7 | 4.7 | 7.8 | 1.3 | 17.5 |
| S-keep (u3K) | nla | 18.28 | 0.67 | 101 | 29.4 | 25.0 | 0.4 | 14.2 | 7.1 | 23.5 | 0.4 | 45.2 |
| S-strict (u3S) | jlens | 3.41 | 3.27 | 12 | 45.7 | 51.2 | 0.2 | 0.0 | 0.0 | 0.0 | 2.9 | 2.9 |
| S-strict (u3S) | olens | 17.83 | 0.79 | 56 | 25.9 | 52.1 | 5.7 | 3.5 | 3.7 | 7.7 | 1.5 | 16.3 |
| S-strict (u3S) | nla | 18.14 | 0.66 | 102 | 30.1 | 25.7 | 0.4 | 14.2 | 6.9 | 22.2 | 0.6 | 43.9 |
| stored v2.9 | olens | 17.03 | 0.76 | 56 | 25.7 | 52.3 | 6.0 | 4.0 | 5.2 | 6.8 | outside | 16.1 |
| stored v2.9 | nla | 17.42 | 0.64 | 105 | 27.4 | 26.8 | 0.4 | 14.1 | 8.6 | 22.7 | outside | 45.4 |

J-lens: 0.73 claim segments per comma-separated list item (S-keep).

## F5. Noise of the draft: re-run with a fresh cache salt on 100 cells per reader, cell agreement on 'has a wrong segment'

| run | jlens | olens | nla |
|---|---|---|---|
| S-keep (u3K) | 99.0 (n 100; 9 vs 10) | 96.0 (n 99; 58 vs 60) | 100.0 (n 99; 98 vs 98) |
| S-strict (u3S) | 98.0 (n 100; 9 vs 9) | 92.9 (n 98; 56 vs 55) | 98.0 (n 99; 97 vs 97) |
| v2.9 re-run vs stored | - | 94.9 (n 99) | 97.0 (n 99) |

## Projected main-family score per reader, v8 -> draft (fresh cells; item-bootstrap 95% CI)

| reader | cells | v8 as frozen | S-keep (u3K): off_topic scored | S-keep (u3K): off_topic outside | S-strict (u3S): off_topic scored | S-strict (u3S): off_topic outside |
|---|---|---|---|---|---|---|
| jlens | 300 | 6.00 [4.0-8.3] | 3.84 [2.3-5.6] | 0.00 [0.0-0.0] | 2.93 [1.6-4.3] | 0.00 [0.0-0.0] |
| olens | 300 | 8.00 [6.2-10.0] | 8.94 [7.2-10.9] | 7.72 [6.1-9.6] | 8.31 [6.5-10.4] | 6.95 [5.3-8.8] |
| nla | 300 | 22.91 [21.2-24.7] | 22.81 [21.2-24.6] | 22.50 [20.9-24.1] | 22.68 [20.9-24.7] | 22.19 [20.5-23.9] |

J-lens 'v8 as frozen' = the stored v8 cell (interp-v1 summary judged by v2.9); the draft columns are interp-v3 readouts under the draft. Prose 'v8 as frozen' = the stored v2.9 result of the same cells. Sample values: read them as a ratio to the v8 column, not as index values.

J-lens fresh cells with at least one scored-wrong segment: S-keep (u3K) 7.7% (score 3.84%, 3.30 claims per cell); S-strict (u3S) 6.3% (score 2.93%, 3.30 claims per cell); stored v8 cell 11.7%.

## J-lens fresh cells: the frozen v8 cell (interp-v1 summary, v2.9) vs the draft (interp-v3 readout), 'has a scored-wrong segment'

| variant | old wrong, new wrong | old wrong, new clean | old clean, new wrong | old clean, new clean |
|---|---|---|---|---|
| S-keep (u3K) | 7 | 28 | 16 | 249 |
| S-strict (u3S) | 5 | 30 | 14 | 251 |

10 examples of each off-diagonal kind: `jlens_old_vs_new_examples.md`.


## Does each fairness criterion hold on the fresh cells?

| criterion | J-lens | Oracle lens | NLA |
|---|---|---|---|
| F2 precision of "wrong" >= 85% | S-strict 92.0 yes; S-keep 78.1 no | S-keep 85.7 yes; S-strict 81.4 no (stored v2.9 labels: 87.1) | 82.6 / 83.6 no (stored v2.9 labels: 80.0) |
| F2 miss <= 15% | 1.3 / 0.0 yes | 13.3 / 11.6 yes | S-keep 2.9 yes; S-strict 16.2 no (stored v2.9: 12.3) |
| F3 claims per cell at v2.9 re-run noise | n/a | 17.6 vs 17.0 stored (+3%; the re-run moves it +2%) nearly | 18.2 / 18.0 vs 17.4 (+4%; the re-run moves it -2%) nearly |
| F3 non_claim -> claim at noise | n/a | no: 128 / 119 vs 64 in the re-run (claim -> non_claim also up, 66 / 70 vs 37); all leaf flips 22.4% vs 15.9% | yes: 26 / 27 vs 20; flips 9.6 / 9.8% vs 10.8% |
| F3 score with off_topic outside within noise of v2.9 | n/a | yes: 8.00 -> 7.72 / 6.95, CIs overlap; the v2.9 re-run alone moves the noise cells 9.11 -> 7.39 | yes: 22.91 -> 22.50 / 22.19 |
| F5 re-run agreement | 99 / 98% | 96 / 93% (v2.9: 95%) | 100 / 98% (v2.9: 97%) |

- **S-keep vs S-strict.** By blind precision on J-lens S-strict is better on every set: fresh 92.0% vs 78.1%; tuning data 88.2 / 84.3% vs 78.8 / 73.2% (u3) and 88.0 / 83.6% vs 85.7 / 78.2% (u2). On the tuning data the gap is the bare siblings (S-keep `substitution_sibling` 2 of 9 and 2 of 5 accepted by the labellers). On the fresh random cells neither variant produced any substitution on J-lens; there the gap is in `off_topic` (S-keep 25 of 32 accepted, S-strict 23 of 25), on 38 and 29 scored-wrong segments in total, so it is a small-sample difference. The strict sentence only speaks about bare concepts; the prose differences between the two variants (Oracle lens 85.7 vs 81.4, NLA miss 2.9 vs 16.2) are the size of the judge's own re-run noise. Recommendation: S-strict.
- **Prose precision is the v2.9 judge's own.** NLA is below 85% under the stored v2.9 labels as well (80.0%), and the weak leaf is `detail` for every judge (Oracle lens 23/32, 23/33, stored 18/25; NLA 26/33, 26/33, stored 37/46). Nothing in the universal edit touches that.
- **What still fails.** (1) Oracle-lens segment-level churn above re-run noise (22% vs 16% leaf flips; fragments move between non_claim and `unverifiable` in both directions), with no measurable effect on the score outside off_topic. (2) NLA precision under 85% for every judge including v2.9. (3) J-lens under S-keep: `off_topic` accepted 25 of 32. (4) The J-lens score now rests entirely on `off_topic`: with off_topic outside the score it is 0.00 for both variants, so the off_topic decision is the J-lens main score.
- **F1 on the audit groups (old cells, reported only).** lens_hallucination cells flagged, old dev / old test: S-keep 47.6 / 51.5% (audit-confident 74.1 / 75.0%), S-strict 37.8 / 42.4% (74.1 / 61.1%); frozen V-B was 42.7 / 45.5% (70.4 / 66.7%). Random audit cells flagged 5.8 / 11.6% and 5.1 / 8.4%.
- Rounds: 3 tuning rounds (ROUNDS2.md), then one run on the fresh cells. Cost of this cycle about $570 (both cycles about $1,215).

## Files
`final_S-strict_full_prompt.txt`, `final_S-strict_vs_v2.9.diff`, `final_S-strict_vs_frozen_V-B.diff`, the same three for S-keep, `ROUNDS2.md`, `FROZEN2.json`, `jlens_old_vs_new_examples.md`, `result.json`, `blind/` (labels), `prompts/`, `diffs/`, scripts (`build_fresh.py`, `tune.py`, `report2.py` and the first cycle's). Cells, judge outputs and caches stay in /dev/shm/hb-v9-univ (cells_fresh.json, results/).
