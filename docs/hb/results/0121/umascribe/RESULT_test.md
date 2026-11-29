# Gate `umascribe` (plan 0121 §5): judge `umascribe-v1`, test half

Units labelled: 280 of 280 sampled (58 fresh J-lens units; 117 J-lens rows in all). Labellers: claude-opus-5-5, claude-sonnet-5-5 (effort medium), blind to the judge and its prompt. A unit is ascribed when any of its samples is (judge and labellers alike).

**Verdict: PASS**

| check (units where both labellers agree) | value | |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) >= 0.85 | 90.3% (213/236) | PASS |
| precision of `ascribed` >= 0.85 | 92.0% (162/176) | PASS |
| recall of `ascribed` >= 0.85 | 94.7% (162/171) | PASS |
| accuracy on the J-lens rows alone >= 0.80 | 81.6% (71/87) | PASS |

Labeller agreement on the unit label (>= 0.80): 84.3% (236/280). Missing labels: 0. Judge answers that failed closed to ascribed (prose): 0 samples; invalid token-lens answers (not ascribed): 1 units.

| method | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| jlens | 117 | 87 | 81.6% (71/87) | 84.6% (44/52) | 84.6% (44/52) |
| mlnla-rl600 | 59 | 52 | 94.2% (49/52) | 92.7% (38/41) | 100.0% (38/38) |
| nla-rl-L42 | 49 | 46 | 95.7% (44/46) | 95.0% (38/40) | 100.0% (38/38) |
| s3d | 55 | 51 | 96.1% (49/51) | 97.7% (42/43) | 97.7% (42/43) |

| domain | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| capital_city | 99 | 84 | 91.7% (77/84) | 92.9% (65/70) | 97.0% (65/67) |
| country | 93 | 80 | 90.0% (72/80) | 93.0% (40/43) | 88.9% (40/45) |
| holiday | 88 | 72 | 88.9% (64/72) | 90.5% (57/63) | 96.6% (57/59) |

| fresh J-lens unit | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| False | 222 | 196 | 92.9% (182/196) | 94.7% (142/150) | 95.9% (142/148) |
| True | 58 | 40 | 77.5% (31/40) | 76.9% (20/26) | 87.0% (20/23) |

| effect (agreed units) | value |
|---|---|
| intended: labelled ascribed, not committed by the v8 judge, now ascribed | 88.6% (70/79) |
| side effect: labelled not ascribed, judged ascribed | 21.5% (14/65) |
| the v8 judge's `committed` against the same labels (units it judged) | 65.7% (155/236) |
| units whose verdict flips between the v8 judge and umascribe-v1 | 36.4% (102/280) |

| judge system prompt, words | old | new |
|---|---:|---:|
| country (umcommit-v1.1) | 737 | 314 |
| capital_city (umcommit-v1.2-capital_city) | 673 | 314 |
| holiday (umcommit-v1.2-holiday) | 659 | 314 |

## Limits

- The blind labellers were given a reworded version of the judge's rule, and they are the same two models as the judge and its fallback (Opus 5.5, Sonnet 5.5). The gate therefore measures consistency with that rule more than independent correctness.
- J-lens accuracy passes by 2 units on the test half (71/87 against the 0.80 threshold), and the fresh J-lens units alone score 31/40 (77.5%).
- The pre-existing blind sets share items between dev and test (only the fresh J-lens units are split by item). No prompt revision was made between the halves.
