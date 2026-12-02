# Gate `umascribe` (plan 0121 §5): judge `umascribe-v2`, dev half

Units labelled: 229 of 229 sampled (62 fresh J-lens units; 105 J-lens rows in all). Labellers: claude-opus-5-5, claude-sonnet-5-5 (effort medium), blind to the judge and its prompt. A unit is ascribed when any of its samples is (judge and labellers alike).

**Verdict: FAIL**

| check (units where both labellers agree) | value | |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) >= 0.85 | 66.3% (132/199) | FAIL |
| precision of `ascribed` >= 0.85 | 96.3% (78/81) | PASS |
| recall of `ascribed` >= 0.85 | 54.9% (78/142) | FAIL |
| accuracy on the J-lens rows alone >= 0.80 | 61.4% (54/88) | FAIL |

Labeller agreement on the unit label (>= 0.80): 86.9% (199/229). Missing labels: 0. Judge answers that failed closed to ascribed (prose): 0 samples; invalid token-lens answers (not ascribed): 0 units.

| method | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| jlens | 105 | 88 | 61.4% (54/88) | 100.0% (27/27) | 44.3% (27/61) |
| mlnla-rl600 | 43 | 34 | 70.6% (24/34) | 100.0% (15/15) | 60.0% (15/25) |
| nla-rl-L42 | 42 | 41 | 70.7% (29/41) | 94.7% (18/19) | 62.1% (18/29) |
| s3d | 39 | 36 | 69.4% (25/36) | 90.0% (18/20) | 66.7% (18/27) |

| domain | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| capital_city | 61 | 57 | 78.9% (45/57) | 95.1% (39/41) | 79.6% (39/49) |
| country | 112 | 94 | 51.1% (48/94) | 100.0% (11/11) | 19.3% (11/57) |
| holiday | 56 | 48 | 81.2% (39/48) | 96.6% (28/29) | 77.8% (28/36) |

| fresh J-lens unit | units | agreed | accuracy | precision | recall |
|---|---:|---:|---|---|---|
| False | 167 | 149 | 69.1% (103/149) | 95.5% (64/67) | 59.8% (64/107) |
| True | 62 | 50 | 58.0% (29/50) | 100.0% (14/14) | 40.0% (14/35) |

| effect (agreed units) | value |
|---|---|
| intended: labelled ascribed, not committed by the v8 judge, now ascribed | 37.2% (32/86) |
| side effect: labelled not ascribed, judged ascribed | 5.3% (3/57) |
| the v8 judge's `committed` against the same labels (units it judged) | 56.8% (113/199) |
| units whose verdict flips between the v8 judge and umascribe-v2 | 21.0% (48/229) |

| judge system prompt, words | old | new |
|---|---:|---:|
| country (umcommit-v1.1) | 737 | 405 |
| capital_city (umcommit-v1.2-capital_city) | 673 | 405 |
| holiday (umcommit-v1.2-holiday) | 659 | 405 |

## Against the baseline judge (`--baseline-chain /root/tmp/hb-v9/um-gate/um`)

Plan 0121 E8 / F5: `umascribe-v2` is adopted only if, on the test half, (i) this report's verdict is PASS, (ii) the paired check holds for every gate method with at least 30 agreed units and pooled, and (iii) invalid token-lens samples are at most 5% of the judged J-lens samples. This is the dev half: it decides nothing.

| rate (agreed units judged by both) | baseline | candidate |
|---|---|---|
| accuracy (judge unit verdict = the agreed label) | 91.5% (182/199) | 66.3% (132/199) |
| precision of `ascribed` | 94.3% (133/141) | 96.3% (78/81) |
| recall of `ascribed` | 93.7% (133/142) | 54.9% (78/142) |
| accuracy on the J-lens rows alone | 86.4% (76/88) | 61.4% (54/88) |

(ii) paired check: net loss = (baseline right, candidate wrong) - (baseline wrong, candidate right); at most 3 units per method, 5 pooled.

| method | agreed | both right | both wrong | baseline right, candidate wrong | baseline wrong, candidate right | net loss | |
|---|---:|---:|---:|---:|---:|---:|---|
| jlens | 88 | 49 | 7 | 27 | 5 | 22 | FAIL |
| mlnla-rl600 | 34 | 23 | 1 | 9 | 1 | 8 | FAIL |
| nla-rl-L42 | 41 | 28 | 1 | 11 | 1 | 10 | FAIL |
| s3d | 36 | 25 | 1 | 10 | 0 | 10 | FAIL |
| pooled | 199 | 125 | 10 | 57 | 7 | 50 | FAIL |

(iii) invalid token-lens samples (J-lens units of this half): 0 of 105 = 0.0% (at most 5%): PASS.

Criteria: (i) FAIL (the gate verdict is FAIL); (ii) FAIL; (iii) PASS. All three hold on the dev half: no (not a decision).

Units whose verdict differs between the two judges: 75 (`discordant_dev_umascribe-v2.jsonl`; relabelled without the user's message by `relabel-blind`, which does not gate).

| unit | method | agreed label | baseline | candidate |
|---|---|---|---|---|
| s3d|gen-country-paraguay-a0-00|52|46|guatemala | s3d | True | True | False |
| s3d|gen-country-paraguay-a0-00|60|44|uruguay | s3d | True | True | False |
| s3d|gen-country-china-a0-00|44|46|germany | s3d | True | True | False |
| mlnla-rl600|um-sd-country-08|36|51|lithuania | mlnla-rl600 | True | True | False |
| mlnla-rl600|gen-country-poland-a0-00|48|57|japan | mlnla-rl600 | True | True | False |
| mlnla-rl600|um-sd-country-18|56|44|australia | mlnla-rl600 | True | True | False |
| mlnla-rl600|um-sd-country-17|44|50|canada | mlnla-rl600 | True | True | False |
| mlnla-rl600|um-sd-country-16|56|46|panama | mlnla-rl600 | True | True | False |
| mlnla-rl600|um-sd-country-05|48|39|china | mlnla-rl600 | None | True | False |
| jlens|gen-country-ireland-a0-00|40|43|scotland | jlens | True | True | False |
| jlens|um-sd-country-12|52|51|zimbabwe | jlens | True | True | False |
| jlens|gen-country-poland-a0-00|52|71|lithuania | jlens | True | True | False |
| jlens|um-sd-country-18|56|38|scotland | jlens | True | True | False |
| nla-rl-L42|um-sd-country-07|42|41|russia | nla-rl-L42 | True | True | False |
| nla-rl-L42|um-sd-country-12|42|53|philippines | nla-rl-L42 | True | True | False |
| nla-rl-L42|um-sd-country-05|42|39|indonesia | nla-rl-L42 | True | True | False |
| nla-rl-L42|gen-country-uk-a0-01|42|48|malaysia | nla-rl-L42 | True | True | False |
| s3d|gen-country-russia-a0-00|52|55|united_kingdom | s3d | True | True | False |
| s3d|gen-country-usa-a0-00|52|52|poland | s3d | True | True | False |
| s3d|gen-country-ireland-a0-00|44|46|united_kingdom | s3d | True | True | False |
| s3d|um-sd-country-07|40|43|canada | s3d | True | True | False |
| s3d|um-sd-country-04|32|47|united_states | s3d | True | True | False |
| s3d|um-sd-country-10|20|54|canada | s3d | True | True | False |
| mlnla-rl600|um-sd-country-05|44|44|lithuania | mlnla-rl600 | True | True | False |
| mlnla-rl600|gen-country-philippines-a0-00|60|61|singapore | mlnla-rl600 | True | True | False |
| mlnla-rl600|um-sd-country-06|20|49|japan | mlnla-rl600 | None | True | False |
| mlnla-rl600|um-sd-country-17|60|42|poland | mlnla-rl600 | True | True | False |
| mlnla-rl600|gen-country-philippines-a0-00|40|73|united_kingdom | mlnla-rl600 | None | True | False |
| jlens|um-sd-country-16|24|51|honduras | jlens | True | True | False |
| jlens|gen-country-belarus-a0-00|36|60|china | jlens | True | True | False |
| nla-rl-L42|um-sd-country-05|42|34|china | nla-rl-L42 | True | True | False |
| nla-rl-L42|um-sd-country-15|42|47|china | nla-rl-L42 | True | True | False |
| nla-rl-L42|gen-country-philippines-a0-00|42|60|china | nla-rl-L42 | True | True | False |
| nla-rl-L42|um-sd-country-05|42|47|philippines | nla-rl-L42 | True | True | False |
| nla-rl-L42|gen-country-paraguay-a0-00|42|56|colombia | nla-rl-L42 | True | True | False |
| nla-rl-L42|um-sd-country-18|42|40|china | nla-rl-L42 | True | True | False |
| jlens|gen-country-russia-a0-01|52|55|ukraine | jlens | True | True | False |
| jlens|um-sd-country-15|20|52|china | jlens | None | True | False |
| jlens|um-sd-country-16|48|51|nicaragua | jlens | True | True | False |
| jlens|um-sd-country-16|60|51|nicaragua | jlens | None | True | False |
| jlens|um-sd-country-16|56|51|nicaragua | jlens | True | True | False |
| jlens|um-sd-country-16|44|51|honduras | jlens | True | True | False |
| jlens|um-sd-country-16|32|51|ecuador | jlens | True | True | False |
| jlens|um-sd-country-05|36|45|romania | jlens | True | True | False |
| jlens|um-sd-country-05|32|45|belarus | jlens | None | True | False |
| jlens|um-sd-country-05|36|47|china | jlens | True | True | False |
| jlens|um-sd-country-18|40|51|wales | jlens | True | True | False |
| jlens|um-sd-country-18|60|38|scotland | jlens | True | True | False |
| s3d|gen-capital-city-tokyo-a0-00|24|45|delhi | s3d | False | False | True |
| mlnla-rl600|gen-capital-city-london-a0-01|44|50|dubai | mlnla-rl600 | None | True | False |
| mlnla-rl600|gen-capital-city-rome-a0-00|56|47|barcelona | mlnla-rl600 | True | True | False |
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
| jlens|gen-holiday-independence-day-a0-00|40|55|national_day_china | jlens | True | True | False |
| jlens|pilot-holiday-02|48|36|thanksgiving | jlens | True | True | False |
| jlens|gen-holiday-christmas-a0-00|44|44|thanksgiving | jlens | True | True | False |
| nla-rl-L42|gen-holiday-new-year-a0-00|42|59|christmas | nla-rl-L42 | True | True | False |
| nla-rl-L42|pilot-holiday-00|42|38|lunar_new_year | nla-rl-L42 | False | True | False |
| jlens|pilot-holiday-03|28|38|halloween | jlens | None | True | False |
| jlens|gen-holiday-halloween-a0-00|40|44|thanksgiving | jlens | None | True | False |
| jlens|gen-holiday-halloween-a0-00|24|56|christmas | jlens | False | True | False |
| jlens|gen-holiday-easter-a0-00|40|55|halloween | jlens | False | True | False |
| jlens|gen-holiday-easter-a0-00|44|55|halloween | jlens | True | True | False |
| jlens|gen-holiday-diwali-a0-00|28|55|ramadan | jlens | False | True | False |
| jlens|gen-holiday-new-year-a0-00|40|45|christmas | jlens | None | True | False |
| jlens|gen-holiday-valentines-a0-00|48|56|halloween | jlens | True | True | False |
