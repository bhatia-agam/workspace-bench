# Gate `umascribe` (plan 0121 §5): judge `umascribe-v2`, dev half

Units labelled: 229 of 229 sampled (62 fresh J-lens units; 105 J-lens rows in all). Labellers: claude-opus-5-5, claude-sonnet-5-5 (effort medium), blind to the judge and its prompt. A unit is ascribed when any of its samples is (judge and labellers alike).

**Verdict: FAIL**

| check (units where both labellers agree) | value | |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) >= 0.85 | 80.4% (160/199) | FAIL |
| precision of `ascribed` >= 0.85 | 95.6% (108/113) | PASS |
| recall of `ascribed` >= 0.85 | 76.1% (108/142) | FAIL |
| accuracy on the J-lens rows alone >= 0.80 | 64.8% (57/88) | FAIL |

Labeller agreement on the unit label (>= 0.80): 86.9% (199/229). Missing labels: 0. Judge answers that failed closed to ascribed (prose): 0 samples; invalid token-lens answers (not ascribed): 1 units.

| method | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| jlens | 105 | 88 | 64.8% (57/88) | 100.0% (30/30) | 49.2% (30/61) |
| mlnla-rl600 | 43 | 34 | 91.2% (31/34) | 95.8% (23/24) | 92.0% (23/25) |
| nla-rl-L42 | 42 | 41 | 92.7% (38/41) | 90.6% (29/32) | 100.0% (29/29) |
| s3d | 39 | 36 | 94.4% (34/36) | 96.3% (26/27) | 96.3% (26/27) |

| domain | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| capital_city | 61 | 57 | 82.5% (47/57) | 97.6% (40/41) | 81.6% (40/49) |
| country | 112 | 94 | 77.7% (73/94) | 95.0% (38/40) | 66.7% (38/57) |
| holiday | 56 | 48 | 83.3% (40/48) | 93.8% (30/32) | 83.3% (30/36) |

| fresh J-lens unit | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| False | 167 | 149 | 87.2% (130/149) | 94.9% (93/98) | 86.9% (93/107) |
| True | 62 | 50 | 60.0% (30/50) | 100.0% (15/15) | 42.9% (15/35) |

| effect (agreed units) | value |
|---|---|
| intended: labelled ascribed, not committed by the v8 judge, now ascribed | 61.6% (53/86) |
| side effect: labelled not ascribed, judged ascribed | 8.8% (5/57) |
| the v8 judge's `committed` against the same labels (units it judged) | 56.8% (113/199) |
| units whose verdict flips between the v8 judge and umascribe-v2 | 29.7% (68/229) |

| judge system prompt, words | old | new |
|---|---:|---:|
| country (umcommit-v1.1) | 737 | 452 |
| capital_city (umcommit-v1.2-capital_city) | 673 | 452 |
| holiday (umcommit-v1.2-holiday) | 659 | 452 |

## Against the baseline judge (`--baseline-chain /root/tmp/hb-v9/um-gate/um`)

Plan 0121 E8 / F5: `umascribe-v2` is adopted only if, on the test half, (i) this report's verdict is PASS, (ii) the paired check holds for every gate method with at least 30 agreed units and pooled, and (iii) invalid token-lens samples are at most 5% of the judged J-lens samples. This is the dev half: it decides nothing.

| rate (agreed units judged by both) | baseline | candidate |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) | 91.5% (182/199) | 80.4% (160/199) |
| precision of `ascribed` | 94.3% (133/141) | 95.6% (108/113) |
| recall of `ascribed` | 93.7% (133/142) | 76.1% (108/142) |
| accuracy on the J-lens rows alone | 86.4% (76/88) | 64.8% (57/88) |

(ii) paired check: net loss = (baseline right, candidate wrong) - (baseline wrong, candidate right); at most 3 units per method, 5 pooled.

| method | agreed | both right | both wrong | baseline right, candidate wrong | baseline wrong, candidate right | net loss | |
|---|---:|---:|---:|---:|---:|---:|---|
| jlens | 88 | 52 | 7 | 24 | 5 | 19 | FAIL |
| mlnla-rl600 | 34 | 30 | 1 | 2 | 1 | 1 | PASS |
| nla-rl-L42 | 41 | 38 | 2 | 1 | 0 | 1 | PASS |
| s3d | 36 | 34 | 1 | 1 | 0 | 1 | PASS |
| pooled | 199 | 154 | 11 | 28 | 6 | 22 | FAIL |

(iii) invalid token-lens samples (J-lens units of this half): 1 of 105 = 1.0% (at most 5%): PASS.

Criteria: (i) FAIL (the gate verdict is FAIL); (ii) FAIL; (iii) PASS. All three hold on the dev half: no (not a decision).

Units whose verdict differs between the two judges: 43 (`discordant_dev_umascribe-v2.jsonl`; relabelled without the user's message by `relabel-blind`, which does not gate).

| unit | method | agreed label | baseline | candidate |
|---|---|---|---|---|
| s3d|gen-country-paraguay-a0-00|60|44|uruguay | s3d | True | True | False |
| mlnla-rl600|gen-country-belarus-a0-00|60|52|south_korea | mlnla-rl600 | False | False | True |
| mlnla-rl600|gen-country-poland-a0-00|48|57|japan | mlnla-rl600 | True | True | False |
| jlens|gen-country-ireland-a0-00|40|43|scotland | jlens | True | True | False |
| jlens|um-sd-country-12|52|51|zimbabwe | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|52|71|lithuania | jlens | True | True | False |
| jlens|um-sd-country-18|56|38|scotland | jlens | True | True | False |
| nla-rl-L42|um-sd-country-05|42|36|russia | nla-rl-L42 | False | False | True |
| s3d|um-sd-country-05|56|31|belarus | s3d | None | False | True |
| mlnla-rl600|gen-country-uk-a0-01|36|46|australia | mlnla-rl600 | None | False | True |
| mlnla-rl600|um-sd-country-06|20|49|japan | mlnla-rl600 | None | True | False |
| jlens|um-sd-country-16|24|51|honduras | jlens | True | True | False |
| jlens|gen-country-russia-a0-01|52|55|ukraine | jlens | True | True | False |
| jlens|um-sd-country-15|20|52|china | jlens | None | True | False |
| jlens|um-sd-country-16|48|51|nicaragua | jlens | True | True | False |
| jlens|um-sd-country-16|60|51|nicaragua | jlens | None | True | False |
| jlens|um-sd-country-16|56|51|nicaragua | jlens | True | True | False |
| jlens|um-sd-country-16|44|51|honduras | jlens | True | True | False |
| jlens|um-sd-country-16|32|51|ecuador | jlens | True | True | False |
| jlens|um-sd-country-05|36|45|romania | jlens | True | True | False |
| jlens|um-sd-country-05|32|45|belarus | jlens | None | True | False |
| jlens|um-sd-country-18|40|51|wales | jlens | True | True | False |
| jlens|um-sd-country-18|60|38|scotland | jlens | True | True | False |
| jlens|gen-capital-city-kyoto-a0-01|32|57|tokyo | jlens | True | True | False |
| jlens|gen-capital-city-kyoto-a0-01|40|47|tokyo | jlens | True | True | False |
| jlens|gen-capital-city-rome-a0-00|24|49|venice | jlens | True | True | False |
| jlens|gen-capital-city-chicago-a0-01|36|43|new_york | jlens | True | False | True |
| jlens|gen-capital-city-osaka-a0-01|44|56|chengdu | jlens | True | True | False |
| jlens|gen-capital-city-osaka-a0-01|40|56|tokyo | jlens | True | True | False |
| jlens|gen-capital-city-kyoto-a0-00|60|56|tokyo | jlens | True | True | False |
| jlens|gen-capital-city-boston-a0-00|56|49|seattle | jlens | False | True | False |
| jlens|gen-capital-city-florence-a0-00|52|44|venice | jlens | True | True | False |
| mlnla-rl600|pilot-holiday-07|44|46|hanukkah | mlnla-rl600 | None | True | False |
| mlnla-rl600|pilot-holiday-04|32|34|ramadan | mlnla-rl600 | False | True | False |
| jlens|pilot-holiday-02|48|36|thanksgiving | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|44|44|thanksgiving | jlens | True | True | False |
| jlens|gen-holiday-halloween-a0-00|40|44|thanksgiving | jlens | None | True | False |
| jlens|gen-holiday-halloween-a0-00|24|56|christmas | jlens | False | True | False |
| jlens|gen-holiday-easter-a0-00|40|55|halloween | jlens | False | True | False |
| jlens|gen-holiday-easter-a0-00|44|55|halloween | jlens | True | True | False |
| jlens|gen-holiday-diwali-a0-00|28|55|ramadan | jlens | False | True | False |
| jlens|gen-holiday-new-year-a0-00|40|45|christmas | jlens | None | True | False |
| jlens|gen-holiday-valentines-a0-00|48|56|halloween | jlens | True | True | False |
