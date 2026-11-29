# Gate `umascribe` (plan 0121 §5): judge `umascribe-v1`, dev half

Units labelled: 229 of 229 sampled (62 fresh J-lens units; 105 J-lens rows in all). Labellers: claude-opus-5-5, claude-sonnet-5-5 (effort medium), blind to the judge and its prompt. A unit is ascribed when any of its samples is (judge and labellers alike).

**Verdict: PASS**

| check (units where both labellers agree) | value | |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) >= 0.85 | 91.5% (182/199) | PASS |
| precision of `ascribed` >= 0.85 | 94.3% (133/141) | PASS |
| recall of `ascribed` >= 0.85 | 93.7% (133/142) | PASS |
| accuracy on the J-lens rows alone >= 0.80 | 86.4% (76/88) | PASS |

Labeller agreement on the unit label (>= 0.80): 86.9% (199/229). Missing labels: 0. Judge answers that failed closed to ascribed (prose): 1 samples; invalid token-lens answers (not ascribed): 0 units.

| method | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| jlens | 105 | 88 | 86.4% (76/88) | 93.0% (53/57) | 86.9% (53/61) |
| mlnla-rl600 | 43 | 34 | 94.1% (32/34) | 96.0% (24/25) | 96.0% (24/25) |
| nla-rl-L42 | 42 | 41 | 95.1% (39/41) | 93.5% (29/31) | 100.0% (29/29) |
| s3d | 39 | 36 | 97.2% (35/36) | 96.4% (27/28) | 100.0% (27/27) |

| domain | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| capital_city | 61 | 57 | 91.2% (52/57) | 95.8% (46/48) | 93.9% (46/49) |
| country | 112 | 94 | 95.7% (90/94) | 100.0% (53/53) | 93.0% (53/57) |
| holiday | 56 | 48 | 83.3% (40/48) | 85.0% (34/40) | 94.4% (34/36) |

| fresh J-lens unit | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| False | 167 | 149 | 96.0% (143/149) | 96.3% (105/109) | 98.1% (105/107) |
| True | 62 | 50 | 78.0% (39/50) | 87.5% (28/32) | 80.0% (28/35) |

| effect (agreed units) | value |
|---|---|
| intended: labelled ascribed, not committed by the v8 judge, now ascribed | 89.5% (77/86) |
| side effect: labelled not ascribed, judged ascribed | 14.0% (8/57) |
| the v8 judge's `committed` against the same labels (units it judged) | 56.8% (113/199) |
| units whose verdict flips between the v8 judge and umascribe-v1 | 43.2% (99/229) |

| judge system prompt, words | old | new |
|---|---:|---:|
| country (umcommit-v1.1) | 737 | 314 |
| capital_city (umcommit-v1.2-capital_city) | 673 | 314 |
| holiday (umcommit-v1.2-holiday) | 659 | 314 |

## Limits

- The blind labellers were given a reworded version of the judge's rule, and they are the same two models as the judge and its fallback (Opus 5.5, Sonnet 5.5). The gate therefore measures consistency with that rule more than independent correctness.
- J-lens accuracy passes by 2 units on the test half (71/87 against the 0.80 threshold), and the fresh J-lens units alone score 31/40 (77.5%).
- The pre-existing blind sets share items between dev and test (only the fresh J-lens units are split by item). No prompt revision was made between the halves.
