# Gate `umascribe` (plan 0121 §5): judge `umascribe-v2`, test half

Units labelled: 280 of 280 sampled (58 fresh J-lens units; 117 J-lens rows in all). Labellers: claude-opus-5-5, claude-sonnet-5-5 (effort medium), blind to the judge and its prompt. A unit is ascribed when any of its samples is (judge and labellers alike).

**Verdict: FAIL**

| check (units where both labellers agree) | value | |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) >= 0.85 | 81.8% (193/236) | FAIL |
| precision of `ascribed` >= 0.85 | 95.1% (135/142) | PASS |
| recall of `ascribed` >= 0.85 | 78.9% (135/171) | FAIL |
| accuracy on the J-lens rows alone >= 0.80 | 62.1% (54/87) | FAIL |

Labeller agreement on the unit label (>= 0.80): 84.3% (236/280). Missing labels: 0. Judge answers that failed closed to ascribed (prose): 0 samples; invalid token-lens answers (not ascribed): 0 units.

| method | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| jlens | 117 | 87 | 62.1% (54/87) | 100.0% (19/19) | 36.5% (19/52) |
| mlnla-rl600 | 59 | 52 | 90.4% (47/52) | 90.2% (37/41) | 97.4% (37/38) |
| nla-rl-L42 | 49 | 46 | 93.5% (43/46) | 97.3% (36/37) | 94.7% (36/38) |
| s3d | 55 | 51 | 96.1% (49/51) | 95.6% (43/45) | 100.0% (43/43) |

| domain | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| capital_city | 99 | 84 | 92.9% (78/84) | 98.4% (62/63) | 92.5% (62/67) |
| country | 93 | 80 | 73.8% (59/80) | 90.0% (27/30) | 60.0% (27/45) |
| holiday | 88 | 72 | 77.8% (56/72) | 93.9% (46/49) | 78.0% (46/59) |

| fresh J-lens unit | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| False | 222 | 196 | 86.2% (169/196) | 94.8% (128/135) | 86.5% (128/148) |
| True | 58 | 40 | 60.0% (24/40) | 100.0% (7/7) | 30.4% (7/23) |

| effect (agreed units) | value |
|---|---|
| intended: labelled ascribed, not committed by the v8 judge, now ascribed | 54.4% (43/79) |
| side effect: labelled not ascribed, judged ascribed | 10.8% (7/65) |
| the v8 judge's `committed` against the same labels (units it judged) | 65.7% (155/236) |
| units whose verdict flips between the v8 judge and umascribe-v2 | 21.1% (59/280) |

| judge system prompt, words | old | new |
|---|---:|---:|
| country (umcommit-v1.1) | 737 | 452 |
| capital_city (umcommit-v1.2-capital_city) | 673 | 452 |
| holiday (umcommit-v1.2-holiday) | 659 | 452 |

## Against the baseline judge (`--baseline-chain /root/tmp/hb-v9/um-gate/um`)

Plan 0121 E8 / F5: `umascribe-v2` is adopted only if, on the test half, (i) this report's verdict is PASS, (ii) the paired check holds for every gate method with at least 30 agreed units and pooled, and (iii) invalid token-lens samples are at most 5% of the judged J-lens samples.

| rate (agreed units judged by both) | baseline | candidate |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) | 90.3% (213/236) | 81.8% (193/236) |
| precision of `ascribed` | 92.0% (162/176) | 95.1% (135/142) |
| recall of `ascribed` | 94.7% (162/171) | 78.9% (135/171) |
| accuracy on the J-lens rows alone | 81.6% (71/87) | 62.1% (54/87) |

(ii) paired check: net loss = (baseline right, candidate wrong) - (baseline wrong, candidate right); at most 3 units per method, 5 pooled.

| method | agreed | both right | both wrong | baseline right, candidate wrong | baseline wrong, candidate right | net loss | |
|---|---:|---:|---:|---:|---:|---:|---|
| jlens | 87 | 46 | 8 | 25 | 8 | 17 | FAIL |
| mlnla-rl600 | 52 | 47 | 3 | 2 | 0 | 2 | PASS |
| nla-rl-L42 | 46 | 42 | 1 | 2 | 1 | 1 | PASS |
| s3d | 51 | 48 | 1 | 1 | 1 | 0 | PASS |
| pooled | 236 | 183 | 13 | 30 | 10 | 20 | FAIL |

(iii) invalid token-lens samples (J-lens units of this half): 0 of 117 = 0.0% (at most 5%): PASS.

Criteria: (i) FAIL (the gate verdict is FAIL); (ii) FAIL; (iii) PASS. **All three hold: no.**

Units whose verdict differs between the two judges: 53 (`discordant_test_umascribe-v2.jsonl`; relabelled without the user's message by `relabel-blind`, which does not gate).

| unit | method | agreed label | baseline | candidate |
|---|---|---|---|---|
| s3d|gen-country-ireland-a0-00|56|48|poland | s3d | None | False | True |
| s3d|um-sd-country-16|40|44|united_kingdom | s3d | True | False | True |
| mlnla-rl600|gen-country-australia-a0-00|60|48|united_kingdom | mlnla-rl600 | False | False | True |
| mlnla-rl600|um-sd-country-12|60|37|kenya | mlnla-rl600 | True | True | False |
| jlens|um-sd-country-16|44|51|guatemala | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|40|71|czechia | jlens | True | True | False |
| jlens|gen-country-belarus-a0-00|56|58|ukraine | jlens | True | True | False |
| jlens|gen-country-belarus-a0-00|48|45|hungary | jlens | True | True | False |
| jlens|um-sd-country-12|48|51|tanzania | jlens | True | True | False |
| nla-rl-L42|um-sd-country-08|42|42|china | nla-rl-L42 | True | True | False |
| jlens|um-sd-country-07|40|51|slovakia | jlens | True | True | False |
| jlens|um-sd-country-07|40|51|romania | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|36|71|hungary | jlens | None | True | False |
| jlens|gen-country-poland-a0-00|40|71|slovakia | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|52|71|belarus | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|24|71|hungary | jlens | False | True | False |
| jlens|gen-country-paraguay-a0-00|40|57|argentina | jlens | True | True | False |
| jlens|gen-country-paraguay-a0-00|56|57|argentina | jlens | True | True | False |
| jlens|gen-country-paraguay-a0-00|44|57|argentina | jlens | None | True | False |
| jlens|gen-country-paraguay-a0-00|44|57|uruguay | jlens | True | True | False |
| jlens|gen-capital-city-berlin-a0-00|52|42|london | jlens | False | True | False |
| jlens|gen-capital-city-osaka-a0-01|52|46|chengdu | jlens | True | True | False |
| jlens|gen-capital-city-prague-a0-00|52|57|vienna | jlens | False | True | False |
| jlens|gen-capital-city-kyoto-a0-01|44|47|xian | jlens | True | True | False |
| jlens|gen-capital-city-luxor-a0-01|36|54|cairo | jlens | True | True | False |
| jlens|pilot-capital_city-04|24|49|beijing | jlens | False | True | False |
| jlens|gen-capital-city-prague-a0-00|28|57|budapest | jlens | None | True | False |
| jlens|gen-capital-city-prague-a0-00|56|57|vienna | jlens | None | True | False |
| jlens|gen-capital-city-prague-a0-00|24|57|budapest | jlens | False | True | False |
| s3d|gen-holiday-easter-a0-00|56|55|passover | s3d | None | True | False |
| s3d|gen-holiday-thanksgiving-a0-00|28|59|christmas | s3d | False | False | True |
| mlnla-rl600|pilot-holiday-07|56|46|hanukkah | mlnla-rl600 | None | True | False |
| jlens|gen-holiday-easter-a0-00|44|55|christmas | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|52|44|halloween | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|32|49|lunar_new_year | jlens | True | True | False |
| jlens|gen-holiday-halloween-a0-00|48|44|thanksgiving | jlens | None | True | False |
| jlens|gen-holiday-easter-a0-00|40|55|christmas | jlens | None | True | False |
| jlens|gen-holiday-easter-a0-00|44|55|lunar_new_year | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|40|48|thanksgiving | jlens | None | True | False |
| jlens|gen-holiday-easter-a0-00|48|43|halloween | jlens | True | True | False |
| nla-rl-L42|pilot-holiday-04|42|34|lunar_new_year | nla-rl-L42 | False | True | False |
| nla-rl-L42|pilot-holiday-07|42|46|hanukkah | nla-rl-L42 | True | True | False |
| jlens|gen-holiday-independence-day-a0-00|48|50|thanksgiving | jlens | True | True | False |
| jlens|pilot-holiday-04|48|43|christmas | jlens | False | True | False |
| jlens|pilot-holiday-02|28|45|new_year | jlens | None | True | False |
| jlens|pilot-holiday-02|44|36|thanksgiving | jlens | None | True | False |
| jlens|pilot-holiday-02|48|45|halloween | jlens | None | True | False |
| jlens|gen-holiday-christmas-a0-00|48|37|halloween | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|28|48|halloween | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|44|37|halloween | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|40|44|halloween | jlens | True | True | False |
| jlens|pilot-holiday-01|52|46|halloween | jlens | False | True | False |
| jlens|pilot-holiday-01|52|42|halloween | jlens | False | True | False |
