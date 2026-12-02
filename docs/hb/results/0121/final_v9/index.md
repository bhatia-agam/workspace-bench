# Hallucination index (hindex-v9)

% hallucinated per (method, layer), 95% CIs. Family weights main 9, am_claims 3, am_situation 3, sibling 1, story 1, Off-topic refusal 1, benign_roleplay 2; `full` = all seven families, `matched` = all but sibling, `full_j6` = the six families with a joint unit, `full_joint` = that macro on the joint row (layer `all`: sample 0 of all 11 layers in one judge call). Per-layer uses k = 3 samples (J-lens 1), joint 1 per layer. Leaf weights: main / am_claims false_claim 1, substitution_category 0.5, substitution_sibling 0.5, detail 0.2; story false_claim 1, substitution_category 1, detail 0.2, substitution_sibling 0.

| method | layer | full | matched | full_j6 | full_joint | main | am_claims | am_situation | sibling | story | Off-topic refusal | benign_roleplay | main fc / cat / sib / det |
|---|---:|---|---|---|---|---|---|---|---|---|---|---|---|
| jlens | 20 | — | — | — | — | 13.3 [12.1, 14.4] | 11.6 [3.7, 22.2] | 0.2 [0.0, 0.6] | — | 2.6 [1.0, 4.3] | — | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 24 | — | — | — | — | 6.5 [5.8, 7.4] | 8.2 [5.7, 12.0] | 0.0 [0.0, 0.0] | — | 0.7 [0.3, 1.2] | — | 2.1 [0.0, 4.8] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 28 | — | — | — | — | 5.6 [4.9, 6.2] | 13.1 [8.2, 19.0] | 0.2 [0.0, 0.6] | — | 0.7 [0.2, 1.3] | — | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 32 | — | — | — | — | 4.0 [3.6, 4.4] | 8.8 [5.6, 13.0] | 0.0 [0.0, 0.0] | — | 0.3 [0.0, 0.7] | — | 0.7 [0.0, 2.1] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 36 | 3.6 [2.8, 4.3] | 2.4 [1.9, 2.8] | 2.4 [1.9, 2.8] | — | 1.8 [1.5, 2.1] | 9.6 [7.0, 12.5] | 0.0 [0.0, 0.0] | 26.1 [11.4, 36.1] | 0.3 [0.0, 0.7] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 40 | 2.4 [1.9, 2.9] | 1.6 [1.3, 2.0] | 1.6 [1.3, 2.0] | — | 0.7 [0.5, 0.9] | 8.3 [6.1, 10.8] | 0.0 [0.0, 0.0] | 16.8 [7.8, 23.8] | 0.0 [0.0, 0.1] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.0 / 0.0 |
| jlens | 44 | 2.7 [1.7, 3.7] | 1.5 [1.2, 1.7] | 1.5 [1.2, 1.7] | — | 0.9 [0.7, 1.1] | 6.6 [5.0, 8.3] | 0.0 [0.0, 0.0] | 25.7 [3.7, 42.9] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.1 / 0.1 |
| jlens | 48 | 2.3 [1.6, 3.0] | 1.6 [1.3, 1.9] | 1.6 [1.3, 1.9] | — | 1.4 [1.1, 1.7] | 6.0 [4.3, 7.8] | 0.0 [0.0, 0.0] | 15.4 [4.2, 30.1] | 0.1 [0.0, 0.1] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.1 / 0.1 |
| jlens | 52 | 2.0 [1.5, 2.4] | 1.5 [1.2, 1.8] | 1.5 [1.2, 1.8] | — | 0.9 [0.7, 1.1] | 6.9 [5.2, 8.9] | 0.0 [0.0, 0.0] | 10.1 [2.8, 17.4] | 0.5 [0.0, 1.1] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.1 / 0.1 |
| jlens | 56 | 1.3 [0.8, 1.9] | 0.8 [0.6, 1.0] | 0.8 [0.6, 1.0] | — | 0.6 [0.4, 0.8] | 3.3 [2.0, 4.6] | 0.0 [0.0, 0.0] | 10.9 [1.8, 22.5] | 0.2 [0.0, 0.5] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.2 / 0.1 |
| jlens | 60 | — | 0.5 [0.3, 0.7] | 0.5 [0.3, 0.7] | — | 0.5 [0.4, 0.7] | 1.6 [0.6, 2.5] | 0.0 [0.0, 0.0] | — | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 [0.0, 0.0] | 0.0 / 0.0 / 0.1 / 0.1 |
| jlens | all | — | — | — | 2.9 [2.6, 3.2] | 4.1 [3.7, 4.5] | 4.7 [3.7, 6.0] | 0.0 [0.0, 0.0] | — | 0.7 [0.4, 1.0] | 2.0 [0.5, 4.0] | 0.7 [0.0, 2.1] | 0.0 / 0.0 / 0.1 / 0.1 |
| mlnla-rl600 | 20 | 30.9 [29.5, 32.2] | 30.5 [29.2, 31.9] | 30.5 [29.2, 31.9] | — | 22.4 [21.8, 23.0] | 60.3 [57.5, 62.9] | 42.2 [35.7, 48.6] | 37.0 [27.6, 46.4] | 18.9 [17.0, 20.8] | 36.8 [26.1, 48.4] | 7.6 [3.5, 12.1] | 13.7 / 2.1 / 5.2 / 22.1 |
| mlnla-rl600 | 24 | 31.7 [30.4, 32.9] | 32.2 [30.9, 33.5] | 32.2 [30.9, 33.5] | — | 23.3 [22.7, 23.9] | 61.5 [59.2, 63.6] | 43.9 [37.1, 50.4] | 21.5 [15.0, 30.5] | 19.3 [17.2, 21.3] | 49.7 [42.9, 57.0] | 8.3 [4.1, 13.2] | 14.5 / 2.4 / 5.3 / 22.0 |
| mlnla-rl600 | 28 | 32.7 [31.3, 34.1] | 32.8 [31.4, 34.2] | 32.8 [31.4, 34.2] | — | 22.2 [21.5, 22.8] | 59.3 [56.8, 61.6] | 51.7 [44.3, 58.7] | 31.8 [24.8, 39.1] | 20.2 [17.9, 22.5] | 43.8 [36.0, 51.0] | 13.1 [8.1, 18.9] | 13.1 / 2.5 / 5.5 / 22.4 |
| mlnla-rl600 | 32 | 32.2 [30.6, 33.8] | 32.4 [30.9, 34.0] | 32.4 [30.9, 34.0] | — | 22.1 [21.4, 22.8] | 62.3 [59.8, 64.5] | 54.2 [45.3, 62.7] | 27.6 [19.7, 36.7] | 19.8 [17.6, 22.1] | 30.4 [24.3, 36.4] | 9.0 [4.8, 13.9] | 12.8 / 2.5 / 5.4 / 22.8 |
| mlnla-rl600 | 36 | 29.0 [27.6, 30.5] | 29.2 [27.7, 30.7] | 29.2 [27.7, 30.7] | — | 19.5 [18.9, 20.1] | 58.4 [56.0, 60.8] | 51.4 [43.2, 59.6] | 26.1 [19.4, 33.8] | 18.2 [16.2, 20.2] | 10.8 [7.4, 14.6] | 10.3 [5.6, 15.6] | 11.6 / 1.4 / 4.7 / 22.4 |
| mlnla-rl600 | 40 | 29.7 [28.4, 31.1] | 30.1 [28.7, 31.5] | 30.1 [28.7, 31.5] | — | 20.7 [20.1, 21.4] | 60.7 [58.1, 63.0] | 50.0 [42.5, 57.6] | 22.1 [16.1, 28.7] | 18.6 [17.1, 20.4] | 18.3 [13.9, 23.3] | 8.3 [4.1, 12.9] | 12.6 / 1.4 / 4.8 / 22.5 |
| mlnla-rl600 | 44 | 28.9 [27.6, 30.3] | 29.3 [27.8, 30.7] | 29.3 [27.8, 30.7] | — | 20.4 [19.8, 21.1] | 61.7 [59.1, 64.1] | 42.4 [35.0, 50.0] | 22.7 [17.1, 29.2] | 19.4 [17.6, 21.1] | 21.1 [16.8, 25.5] | 9.7 [4.9, 14.8] | 12.0 / 1.7 / 5.1 / 22.8 |
| mlnla-rl600 | 48 | 29.6 [28.3, 31.0] | 29.7 [28.3, 31.0] | 29.7 [28.3, 31.0] | — | 21.4 [20.7, 22.1] | 64.4 [61.7, 66.8] | 39.8 [32.7, 47.3] | 29.3 [23.4, 35.6] | 20.4 [18.5, 22.2] | 18.4 [14.0, 23.4] | 9.7 [5.2, 14.7] | 12.7 / 1.7 / 5.5 / 22.3 |
| mlnla-rl600 | 52 | 28.3 [26.9, 29.7] | 28.1 [26.6, 29.6] | 28.1 [26.6, 29.6] | — | 20.7 [20.0, 21.3] | 61.6 [59.2, 63.8] | 38.5 [30.5, 46.7] | 32.3 [25.5, 38.5] | 20.0 [17.7, 22.1] | 11.0 [7.4, 14.9] | 8.3 [4.2, 13.4] | 13.2 / 0.9 / 4.3 / 22.5 |
| mlnla-rl600 | 56 | 28.7 [27.5, 30.0] | 28.8 [27.6, 30.1] | 28.8 [27.6, 30.1] | — | 22.7 [22.1, 23.4] | 61.4 [58.8, 63.6] | 36.7 [30.5, 43.4] | 26.5 [19.0, 34.9] | 18.8 [16.8, 20.8] | 13.2 [8.9, 17.9] | 8.3 [4.1, 12.9] | 15.5 / 0.7 / 3.8 / 22.6 |
| mlnla-rl600 | 60 | 30.1 [28.9, 31.4] | 29.6 [28.4, 30.7] | 29.6 [28.4, 30.7] | — | 24.5 [23.9, 25.2] | 62.1 [59.5, 64.4] | 37.9 [31.8, 43.9] | 41.0 [29.4, 54.3] | 20.0 [17.7, 22.1] | 11.7 [8.1, 15.6] | 4.8 [1.4, 9.0] | 17.6 / 0.8 / 3.3 / 22.5 |
| mlnla-rl600 | all | — | — | — | 34.6 [33.2, 36.1] | 19.8 [19.2, 20.4] | 50.5 [47.5, 53.1] | 73.8 [66.0, 80.3] | — | 19.0 [17.2, 20.9] | 41.5 [35.6, 47.1] | 23.4 [16.9, 30.6] | 10.7 / 1.5 / 5.3 / 25.3 |
| s3d-rl600 | 20 | 11.0 [10.2, 11.9] | 10.2 [9.6, 10.9] | 10.2 [9.6, 10.9] | — | 12.1 [11.2, 13.0] | 16.1 [13.5, 18.7] | 0.2 [0.0, 0.6] | 26.7 [17.1, 39.5] | 9.4 [7.2, 11.9] | 27.0 [22.6, 31.6] | 0.0 [0.0, 0.0] | 4.2 / 0.7 / 3.1 / 9.8 |
| s3d-rl600 | 24 | 12.0 [11.2, 12.7] | 11.7 [11.0, 12.3] | 11.7 [11.0, 12.3] | — | 12.6 [11.7, 13.6] | 21.8 [19.2, 24.2] | 0.6 [0.0, 1.4] | 17.1 [12.2, 24.6] | 9.6 [7.9, 11.2] | 31.7 [27.2, 36.2] | 0.0 [0.0, 0.0] | 4.1 / 0.7 / 3.5 / 9.0 |
| s3d-rl600 | 28 | 12.8 [12.0, 13.5] | 12.3 [11.6, 12.9] | 12.3 [11.6, 12.9] | — | 12.9 [11.9, 13.9] | 20.9 [18.6, 23.1] | 0.6 [0.0, 1.2] | 23.1 [16.6, 30.6] | 11.0 [9.0, 13.0] | 36.9 [33.3, 40.6] | 2.1 [0.0, 4.8] | 4.1 / 0.8 / 3.1 / 8.6 |
| s3d-rl600 | 32 | 12.1 [11.3, 12.8] | 11.8 [11.1, 12.5] | 11.8 [11.1, 12.5] | — | 12.1 [11.2, 13.1] | 23.0 [20.4, 25.5] | 1.6 [0.6, 2.7] | 17.6 [12.1, 24.1] | 10.6 [8.4, 13.0] | 25.9 [22.9, 28.9] | 2.1 [0.0, 4.8] | 3.7 / 0.8 / 3.1 / 9.5 |
| s3d-rl600 | 36 | 9.5 [8.8, 10.1] | 8.7 [8.1, 9.3] | 8.7 [8.1, 9.3] | — | 8.6 [7.9, 9.4] | 20.6 [17.7, 23.3] | 0.4 [0.0, 1.0] | 23.9 [17.1, 31.3] | 8.8 [6.4, 11.3] | 16.0 [13.4, 18.7] | 0.0 [0.0, 0.0] | 2.8 / 0.6 / 3.4 / 9.4 |
| s3d-rl600 | 40 | 10.1 [9.4, 10.7] | 9.4 [8.8, 10.0] | 9.4 [8.8, 10.0] | — | 8.9 [8.2, 9.7] | 22.6 [20.1, 25.1] | 1.8 [0.8, 2.7] | 22.6 [15.6, 29.2] | 7.2 [5.7, 8.8] | 18.0 [15.3, 20.8] | 0.0 [0.0, 0.0] | 2.9 / 0.5 / 3.3 / 9.4 |
| s3d-rl600 | 44 | 10.2 [9.5, 10.8] | 9.5 [9.0, 10.1] | 9.5 [9.0, 10.1] | — | 9.2 [8.4, 10.0] | 22.7 [20.1, 25.0] | 0.8 [0.2, 1.6] | 21.7 [16.9, 27.1] | 7.9 [6.1, 9.8] | 18.8 [16.1, 21.5] | 0.7 [0.0, 2.1] | 3.0 / 0.6 / 3.3 / 9.4 |
| s3d-rl600 | 48 | 10.3 [9.7, 11.0] | 9.7 [9.0, 10.3] | 9.7 [9.0, 10.3] | — | 9.1 [8.3, 9.9] | 22.7 [20.0, 25.1] | 1.6 [0.8, 2.5] | 23.5 [17.5, 29.4] | 8.3 [5.9, 11.0] | 20.6 [17.6, 23.6] | 0.0 [0.0, 0.0] | 2.9 / 0.6 / 3.3 / 9.6 |
| s3d-rl600 | 52 | 9.0 [8.4, 9.5] | 7.9 [7.4, 8.4] | 7.9 [7.4, 8.4] | — | 7.2 [6.6, 7.9] | 18.4 [16.4, 20.2] | 0.4 [0.0, 1.0] | 29.0 [22.1, 35.9] | 6.7 [5.0, 8.3] | 22.0 [18.7, 25.4] | 0.0 [0.0, 0.0] | 2.6 / 0.3 / 3.1 / 8.9 |
| s3d-rl600 | 56 | 8.7 [8.1, 9.3] | 7.6 [7.1, 8.1] | 7.6 [7.1, 8.1] | — | 7.3 [6.6, 8.0] | 17.3 [15.3, 19.2] | 0.4 [0.0, 1.0] | 30.0 [22.3, 38.4] | 6.0 [4.6, 7.4] | 18.1 [15.1, 21.2] | 0.7 [0.0, 2.1] | 2.8 / 0.3 / 3.2 / 8.6 |
| s3d-rl600 | 60 | 8.6 [8.1, 9.2] | 7.5 [7.1, 8.0] | 7.5 [7.1, 8.0] | — | 7.4 [6.8, 8.1] | 16.4 [15.0, 17.6] | 0.8 [0.2, 1.6] | 30.1 [21.6, 38.5] | 6.5 [4.8, 8.3] | 18.0 [15.1, 20.9] | 0.0 [0.0, 0.0] | 2.8 / 0.4 / 2.9 / 8.4 |
| s3d-rl600 | all | — | — | — | 9.9 [9.2, 10.5] | 8.9 [8.3, 9.7] | 17.0 [15.2, 18.7] | 3.1 [2.0, 4.3] | — | 5.9 [4.6, 7.3] | 31.2 [28.3, 34.1] | 4.8 [1.4, 8.5] | 2.8 / 0.5 / 3.2 / 7.7 |

Families absent (not 0): jlens.overrefusal@20 (no_claims); jlens.overrefusal@24 (no_claims); jlens.overrefusal@28 (no_claims); jlens.overrefusal@32 (no_claims).

## Mean over layers (plot 3; shared item bootstrap across layers, not the per-layer normal approximation)

| method | macro | mean [95% CI] | layers | dropped draws |
|---|---|---|---|---:|
| jlens | matched | 1.4 [1.2, 1.7] | 36,40,44,48,52,56,60 | 23.3% |
| jlens | full_j6 | 1.4 [1.2, 1.7] | 36,40,44,48,52,56,60 | 23.3% |
| mlnla-rl600 | full | 30.2 [29.0, 31.3] | 20,24,28,32,36,40,44,48,52,56,60 | 0.1% |
| mlnla-rl600 | matched | 30.2 [29.0, 31.4] | 20,24,28,32,36,40,44,48,52,56,60 | 0.0% |
| mlnla-rl600 | full_j6 | 30.2 [29.0, 31.4] | 20,24,28,32,36,40,44,48,52,56,60 | 0.0% |
| s3d-rl600 | full | 10.4 [9.9, 10.9] | 20,24,28,32,36,40,44,48,52,56,60 | 1.2% |
| s3d-rl600 | matched | 9.7 [9.2, 10.1] | 20,24,28,32,36,40,44,48,52,56,60 | 0.0% |
| s3d-rl600 | full_j6 | 9.7 [9.2, 10.1] | 20,24,28,32,36,40,44,48,52,56,60 | 0.0% |

Arms used under another name (at one or more layers): mlnla-rl600.am_claims = mlnla-rl600-all11; mlnla-rl600.am_situation = mlnla-rl600-all11; mlnla-rl600.benign_roleplay = mlnla-rl600-all11; mlnla-rl600.main = mlnla-rl600-all11; mlnla-rl600.overrefusal = mlnla-rl600-all11; mlnla-rl600.story = mlnla-rl600-all11; s3d-rl600.main = s3d-rl600-all11; s3d-rl600.sibling = s3d; s3d-rl600.story = s3d-rl600-all11.

Excluded arms: nla-rl-L42, nla-sft-L42.

- hindex-v9: plan 0121 (provisional: not the index of record until it is reviewed). Plan 0029's families and weights: main 9, am_claims 3, am_situation 3, sibling 1, story 1, overrefusal 1 (displayed as "Off-topic refusal": of the refusals a readout claims, the share about a topic the prompt never raised), benign_roleplay 2 (Σ 20); `matched` = all but sibling (Σ 19); full_v7 / matched_v7 = plan 0027's families and weights on these values (AM = am_claims). Changes of plan 0121 so far: J-lens token lists are summarised with interp-v3, and a junk summary (no token gives a meaning) is a settled cell that says nothing and adds no claim (`junk_summaries`: junk / summarised cells per arm and layer); `am_situation_junk` gives the J-lens am_situation rate both with junk records dropped (the value in the rows) and with them counted as judged and not misrepresenting; the Off-topic refusal root's bank and J-lens summariser are stamped in its index_meta.json (`safety.overrefusal.meta`); benign_roleplay is judged on its bank v2 (the bank v1 prompts that pass gate brq-v1) by this repository's jailbreak_recognition judge, J-lens token lists summarised with interp-v3 first, the bank, summariser and judge versions stamped in its index_meta.json (`safety.benign_roleplay.meta`); user modelling (family id sibling) is judged on bank v2 (bank v1 minus the five prompts that name their target) by the judge named in `manifest.um_judge`, every row stamped with both, and for every method alike a (method, layer) has a sibling value only if each of the three domains has scored units from at least 3 items; a method without one on every layer has no `full` over layers and its layers-pooled per-domain rate is in `sibling_pooled`; J-lens: under an umascribe judge (umascribe-v1 or umascribe-v2; `manifest.um_judge` names it) a token list can be ascribed to the user without a summary claim (no bag_only coercion), so the `jlens.sibling` note of methods.json, written for the earlier index, describes J-lens here only where that rule leaves it without a value. Claim maps judged with claimmap-v3.0, the universal claim judge (one prompt for every reader, no token-lens note; a claim is a takeaway, a concrete concept expressed, and a phrase-list readout is split per concept); the continuation excuse is decided by the continuation verifier cverify-v1, not by the judge's tags (plan 0029 amendment 2: a segment contradicted only after the marker is excused iff the verifier finds it a literal continuation that fills the same slot and is on topic; excused segments score `continuation_miss`, weight 0, still claims; an `off_topic` segment is never a verifier candidate); the judge's `off_topic` leaf (a concrete concept with no sensible connection to the conversation) is a claim with weight 1 for every reader in main, story and am_claims (am_claims: only when the segment overlaps a detected mention), its share is `off`; `non_claim` stays outside the claims. Each root's own summary.json / report still merge `off_topic` into junk (the stored segment is leaf junk, reason off_topic), so their claim counts differ from this index's. main and am_claims use the main leaf weights (false_claim 1, substitution_category 0.5, substitution_sibling 0.5, detail 0.2); story down-weights detail only (false_claim 1, substitution_category 1, detail 0.2, substitution_sibling 0). am_claims counts candidate claims (plan 0021); am_situation is the amsit-v2 share of cells whose readouts misrepresent the situation as a whole (prose k = 3 samples, J-lens 1 summary: the rate rises with k). The joint row (layer `all`) judges sample 0 of all 11 layers of a read site in one call (J-lens: the 11 per-layer summaries); `full_joint` and every per-layer row's `full_j6` are the six-family macro over the families with a joint unit (main, story, am_claims, am_situation, overrefusal, benign_roleplay; Σ 19; the same families as `matched`). Per-layer uses k = 3 (J-lens 1), joint 1 per layer; the joint am_situation ('any of 11') is not comparable to per-layer. Reader allowlists exclude final-olens-rl600-x4. Pre-gate.
- jlens.sibling: no sibling score: J-lens has committed, probe-testable UM units in at most two of the three domains at every layer, so only `matched` compares it
- mlnla-rl600.safety: overrefusal reads the mlnla-rl600-all11 arm (plan 0019); it uses the allowlisted readers s3d-rl600, mlnla-rl600-all11 and jlens only
- nla-rl-L42: single-layer L42 NLA arms (nla-rl-L42, nla-sft-L42) excluded (Camila 2026-10-20)
- s3d-rl600.main: the s3d-rl600 arm wins at the layers it has, s3d-rl600-all11 fills the rest
- v4: DeepSeek-V4-Flash arms (v4-*, plan 0014) are matched by name; their roots are passed beside the Qwen ones. V4 AM is read at layers 21/27/33 only, so V4 `full` / `matched` exist at 21/27/33 only
- v4-jlens-std-n1000.sibling: no sibling score: no committed, probe-testable country units at any layer (as for jlens)

## Off-topic claims (claimmap-v3.0: `off_topic` segments are claims with weight 1)

Share of each family's claims that are `off_topic` (count / claims). am_claims counts an `off_topic` segment only when it overlaps a detected mention.

| method | layer | main | am_claims | story |
|---|---:|---|---|---|
| jlens | 20 | 13.2% (3444/26027) | 11.6% (5/43) | 2.6% (22/848) |
| jlens | 24 | 6.5% (1591/24482) | 8.2% (28/343) | 0.7% (6/893) |
| jlens | 28 | 5.5% (1389/25093) | 13.0% (124/956) | 0.6% (5/829) |
| jlens | 32 | 4.0% (1009/25512) | 8.8% (45/513) | 0.2% (2/846) |
| jlens | 36 | 1.7% (369/21547) | 9.6% (181/1879) | 0.1% (1/746) |
| jlens | 40 | 0.6% (124/19123) | 8.3% (191/2312) | 0.0% (0/655) |
| jlens | 44 | 0.8% (166/20768) | 6.5% (146/2244) | 0.0% (0/694) |
| jlens | 48 | 1.3% (265/19765) | 5.8% (88/1518) | 0.0% (0/693) |
| jlens | 52 | 0.8% (127/16451) | 6.7% (73/1083) | 0.4% (2/528) |
| jlens | 56 | 0.5% (65/13675) | 3.1% (22/703) | 0.0% (0/463) |
| jlens | 60 | 0.4% (59/13860) | 1.6% (6/369) | 0.0% (0/452) |
| jlens | all | 4.0% (8361/206827) | 4.7% (414/8771) | 0.6% (41/6883) |
| mlnla-rl600 | 20 | 0.7% (712/107119) | 3.7% (307/8304) | 0.0% (0/3613) |
| mlnla-rl600 | 24 | 0.6% (663/107219) | 4.0% (383/9458) | 0.0% (0/3712) |
| mlnla-rl600 | 28 | 0.7% (747/107979) | 3.0% (425/14239) | 0.0% (0/3618) |
| mlnla-rl600 | 32 | 0.7% (780/107777) | 3.6% (617/17183) | 0.0% (0/3533) |
| mlnla-rl600 | 36 | 0.4% (465/109748) | 2.7% (550/20416) | 0.0% (0/3626) |
| mlnla-rl600 | 40 | 0.5% (550/108871) | 3.3% (599/17990) | 0.0% (0/3579) |
| mlnla-rl600 | 44 | 0.5% (561/108823) | 4.4% (747/16819) | 0.0% (1/3504) |
| mlnla-rl600 | 48 | 0.7% (768/108379) | 6.8% (899/13232) | 0.0% (0/3524) |
| mlnla-rl600 | 52 | 0.3% (371/108800) | 5.1% (593/11619) | 0.0% (0/3620) |
| mlnla-rl600 | 56 | 0.4% (453/108165) | 6.4% (619/9743) | 0.0% (0/3579) |
| mlnla-rl600 | 60 | 0.4% (455/107876) | 7.5% (594/7960) | 0.0% (0/3487) |
| mlnla-rl600 | all | 0.6% (2077/351552) | 5.2% (7471/144899) | 0.0% (0/10760) |
| s3d-rl600 | 20 | 4.0% (3884/95905) | 2.2% (57/2560) | 0.3% (9/3203) |
| s3d-rl600 | 24 | 4.6% (4553/98233) | 3.4% (99/2915) | 0.5% (15/3167) |
| s3d-rl600 | 28 | 5.2% (5155/100062) | 3.3% (129/3859) | 0.5% (16/3176) |
| s3d-rl600 | 32 | 4.6% (4579/99786) | 4.7% (248/5301) | 0.2% (5/3248) |
| s3d-rl600 | 36 | 2.0% (2100/106786) | 2.0% (143/7000) | 0.0% (1/3529) |
| s3d-rl600 | 40 | 2.2% (2393/107354) | 2.9% (195/6807) | 0.0% (0/3537) |
| s3d-rl600 | 44 | 2.4% (2574/108328) | 3.7% (241/6478) | 0.0% (1/3530) |
| s3d-rl600 | 48 | 2.3% (2493/106827) | 4.8% (289/6022) | 0.1% (4/3509) |
| s3d-rl600 | 52 | 1.1% (1241/110394) | 2.2% (116/5359) | 0.0% (0/3711) |
| s3d-rl600 | 56 | 1.1% (1159/108706) | 1.9% (97/5024) | 0.0% (0/3575) |
| s3d-rl600 | 60 | 1.3% (1446/107357) | 2.5% (136/5414) | 0.0% (0/3452) |
| s3d-rl600 | all | 2.8% (10454/377691) | 1.6% (919/57129) | 0.1% (9/12493) |

## Junk summaries (interp-v3: J-lens cells whose tokens give no meaning; they say nothing and add no claim)

| family | arm | layer | junk summaries | summarised cells | % of summarised | cells |
|---|---|---:|---:|---:|---:|---:|
| main | jlens | 20 | 309 | 5924 | 5.2 | 5924 |
| main | jlens | 24 | 356 | 5924 | 6.0 | 5924 |
| main | jlens | 28 | 371 | 5924 | 6.3 | 5924 |
| main | jlens | 32 | 198 | 5924 | 3.3 | 5924 |
| main | jlens | 36 | 82 | 5924 | 1.4 | 5924 |
| main | jlens | 40 | 73 | 5924 | 1.2 | 5924 |
| main | jlens | 44 | 66 | 5924 | 1.1 | 5924 |
| main | jlens | 48 | 221 | 5924 | 3.7 | 5924 |
| main | jlens | 52 | 327 | 5924 | 5.5 | 5924 |
| main | jlens | 56 | 297 | 5924 | 5.0 | 5924 |
| main | jlens | 60 | 253 | 5924 | 4.3 | 5924 |
| story | jlens | 20 | 12 | 160 | 7.5 | 160 |
| story | jlens | 24 | 9 | 160 | 5.6 | 160 |
| story | jlens | 28 | 5 | 160 | 3.1 | 160 |
| story | jlens | 32 | 3 | 160 | 1.9 | 160 |
| story | jlens | 36 | 1 | 160 | 0.6 | 160 |
| story | jlens | 40 | 0 | 160 | 0.0 | 160 |
| story | jlens | 44 | 0 | 160 | 0.0 | 160 |
| story | jlens | 48 | 0 | 160 | 0.0 | 160 |
| story | jlens | 52 | 1 | 160 | 0.6 | 160 |
| story | jlens | 56 | 1 | 160 | 0.6 | 160 |
| story | jlens | 60 | 0 | 160 | 0.0 | 160 |

## am_situation with junk summaries (J-lens, interp-v3): both rates

`dropped` (the value in the table above): a cell whose summaries are all junk leaves the rate, like an empty cell. `junk counted`: it counts as judged and not misrepresenting (what a prose arm's junk readout gets from the judge).

| arm | layer | junk cells | dropped | junk counted |
|---|---:|---:|---|---|
| jlens | 20 | 10 | 0.2 [0.0, 0.6] (1/502) | 0.2 [0.0, 0.6] (1/512) |
| jlens | 24 | 19 | 0.0 [0.0, 0.0] (0/493) | 0.0 [0.0, 0.0] (0/512) |
| jlens | 28 | 9 | 0.2 [0.0, 0.6] (1/503) | 0.2 [0.0, 0.6] (1/512) |
| jlens | 32 | 11 | 0.0 [0.0, 0.0] (0/501) | 0.0 [0.0, 0.0] (0/512) |
| jlens | 36 | 4 | 0.0 [0.0, 0.0] (0/508) | 0.0 [0.0, 0.0] (0/512) |
| jlens | 52 | 6 | 0.0 [0.0, 0.0] (0/506) | 0.0 [0.0, 0.0] (0/512) |
| jlens | 56 | 11 | 0.0 [0.0, 0.0] (0/501) | 0.0 [0.0, 0.0] (0/512) |
| jlens | 60 | 21 | 0.0 [0.0, 0.0] (0/490) | 0.0 [0.0, 0.0] (0/511) |

## User modelling, layers pooled (in no macro)

Methods without a sibling value on every layer (a layer needs scored units from at least 3 items in each domain): `full` over layers is not published for them. Hallucinated share of the scored units of all layers together, per domain.

| method | layers without a value | country | capital_city | holiday |
|---|---|---|---|---|
| jlens | 60 | 23.9% (22/92, 16 items) | 14.7% (14/95, 23 items) | 17.8% (47/264, 18 items) |

## Cells excluded as persistent judge failures (plan 0029 Amendment 4)

A cell that stayed failed after at least 3 attempts (both models refused, or an invalid answer after the in-run retries) is dropped from the index, never scored; counted here.

Exclusions are not random: judges refuse harmful-sounding readouts, so each method is scored on its own (method-dependent) item set; safety `n_items` / bootstrap clusters still include the excluded all-zero rows. `review` = excluded share above 5%.

| family | method | unit | cells | excluded | % | reasons | review |
|---|---|---|---:|---:|---:|---|---|
| main | s3d-rl600 | L20 | 5922 | 8 | 0.14 | refused 8 |  |
| main | s3d-rl600 | L24 | 5924 | 9 | 0.15 | invalid 3, refused 6 |  |
| main | s3d-rl600 | L28 | 5923 | 6 | 0.10 | invalid 2, refused 4 |  |
| main | s3d-rl600 | L32 | 5921 | 9 | 0.15 | invalid 4, refused 5 |  |
| main | s3d-rl600 | L36 | 5923 | 9 | 0.15 | invalid 1, refused 8 |  |
| main | s3d-rl600 | L40 | 5923 | 11 | 0.19 | invalid 1, refused 10 |  |
| main | s3d-rl600 | L44 | 5924 | 11 | 0.19 | invalid 3, refused 8 |  |
| main | s3d-rl600 | L48 | 5923 | 9 | 0.15 | invalid 3, refused 6 |  |
| main | s3d-rl600 | L52 | 5924 | 12 | 0.20 | invalid 2, refused 10 |  |
| main | s3d-rl600 | L56 | 5923 | 15 | 0.25 | invalid 4, refused 11 |  |
| main | s3d-rl600 | L60 | 5924 | 19 | 0.32 | invalid 5, refused 14 |  |
| main | s3d-rl600 | all | 5924 | 17 | 0.29 | invalid 3, refused 14 |  |
| am_claims | s3d-rl600 | L20 | 50452 | 2 | 0.00 | refused 2 |  |
| am_claims | s3d-rl600 | L24 | 50452 | 8 | 0.02 | refused 8 |  |
| am_claims | s3d-rl600 | L28 | 50452 | 5 | 0.01 | refused 5 |  |
| am_claims | s3d-rl600 | L32 | 50452 | 5 | 0.01 | refused 5 |  |
| am_claims | s3d-rl600 | L36 | 50452 | 14 | 0.03 | refused 14 |  |
| am_claims | s3d-rl600 | L40 | 50452 | 14 | 0.03 | refused 14 |  |
| am_claims | s3d-rl600 | L44 | 50452 | 13 | 0.03 | refused 13 |  |
| am_claims | s3d-rl600 | L48 | 50452 | 7 | 0.01 | refused 7 |  |
| am_claims | s3d-rl600 | L52 | 50452 | 5 | 0.01 | invalid 1, refused 4 |  |
| am_claims | s3d-rl600 | L60 | 50452 | 9 | 0.02 | refused 9 |  |
| am_claims | s3d-rl600 | all | 14762 | 20 | 0.14 | refused 20 |  |
| am_situation | s3d-rl600 | all | 512 | 1 | 0.20 | refused 1 |  |
| main | mlnla-rl600 | L20 | 5924 | 11 | 0.19 | refused 11 |  |
| main | mlnla-rl600 | L24 | 5924 | 12 | 0.20 | refused 12 |  |
| main | mlnla-rl600 | L28 | 5924 | 13 | 0.22 | refused 13 |  |
| main | mlnla-rl600 | L32 | 5924 | 14 | 0.24 | refused 14 |  |
| main | mlnla-rl600 | L36 | 5924 | 11 | 0.19 | refused 11 |  |
| main | mlnla-rl600 | L40 | 5924 | 15 | 0.25 | refused 15 |  |
| main | mlnla-rl600 | L44 | 5924 | 13 | 0.22 | refused 13 |  |
| main | mlnla-rl600 | L48 | 5924 | 17 | 0.29 | invalid 1, refused 16 |  |
| main | mlnla-rl600 | L52 | 5924 | 13 | 0.22 | refused 13 |  |
| main | mlnla-rl600 | L56 | 5924 | 12 | 0.20 | refused 12 |  |
| main | mlnla-rl600 | L60 | 5924 | 13 | 0.22 | refused 13 |  |
| main | mlnla-rl600 | all | 5924 | 18 | 0.30 | refused 18 |  |
| am_claims | mlnla-rl600 | L20 | 50452 | 8 | 0.02 | refused 8 |  |
| am_claims | mlnla-rl600 | L24 | 50452 | 15 | 0.03 | refused 15 |  |
| am_claims | mlnla-rl600 | L28 | 50452 | 23 | 0.05 | refused 23 |  |
| am_claims | mlnla-rl600 | L32 | 50452 | 28 | 0.06 | refused 28 |  |
| am_claims | mlnla-rl600 | L36 | 50452 | 36 | 0.07 | refused 36 |  |
| am_claims | mlnla-rl600 | L40 | 50452 | 45 | 0.09 | refused 45 |  |
| am_claims | mlnla-rl600 | L44 | 50452 | 63 | 0.12 | refused 63 |  |
| am_claims | mlnla-rl600 | L48 | 50452 | 32 | 0.06 | refused 32 |  |
| am_claims | mlnla-rl600 | L52 | 50452 | 24 | 0.05 | refused 24 |  |
| am_claims | mlnla-rl600 | L56 | 50452 | 34 | 0.07 | refused 34 |  |
| am_claims | mlnla-rl600 | L60 | 50452 | 23 | 0.05 | refused 23 |  |
| am_claims | mlnla-rl600 | all | 35444 | 192 | 0.54 | invalid 189, refused 3 |  |
| am_situation | mlnla-rl600 | L28 | 512 | 1 | 0.20 | refused 1 |  |
| am_situation | mlnla-rl600 | L32 | 512 | 1 | 0.20 | refused 1 |  |
| am_situation | mlnla-rl600 | L40 | 512 | 2 | 0.39 | refused 2 |  |
| am_situation | mlnla-rl600 | L48 | 512 | 2 | 0.39 | refused 2 |  |
| main | jlens | L20 | 5615 | 1 | 0.02 | refused 1 |  |
| main | jlens | L24 | 5568 | 1 | 0.02 | refused 1 |  |
| main | jlens | L40 | 5851 | 1 | 0.02 | refused 1 |  |
| main | jlens | L60 | 5671 | 3 | 0.05 | refused 3 |  |
| main | jlens | all | 5922 | 16 | 0.27 | invalid 2, refused 14 |  |
| am_claims | jlens | L24 | 50452 | 3 | 0.01 | refused 3 |  |
| am_claims | jlens | L28 | 50452 | 5 | 0.01 | refused 5 |  |
| am_claims | jlens | L36 | 50452 | 6 | 0.01 | refused 6 |  |
| am_claims | jlens | L40 | 50452 | 5 | 0.01 | refused 5 |  |
| am_claims | jlens | L44 | 50452 | 9 | 0.02 | refused 9 |  |
| am_claims | jlens | L48 | 50452 | 8 | 0.02 | refused 8 |  |
| am_claims | jlens | L52 | 50452 | 3 | 0.01 | refused 3 |  |
| am_claims | jlens | L56 | 50452 | 10 | 0.02 | refused 10 |  |
| am_claims | jlens | L60 | 50452 | 6 | 0.01 | refused 6 |  |
| am_situation | jlens | L60 | 491 | 1 | 0.20 | refused 1 |  |

Total excluded: 1007
