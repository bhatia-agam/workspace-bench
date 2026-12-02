# Eval review: scores of Qwen3.6-27B

Written by `scripts/draw_eval_review_charts.py` from `eval_review_scores.json` (scores as of 2026-12-01, describing commit `df376a0d`; judge: claude-opus-5-5, summary mode). Do not edit: change the scores file and run the script.

## Per eval, full bank

A dash means the method is not scored on that eval. n is the eval's; a method whose n differs has it in its cell. Letters point to the footnotes.

| category | eval | set | n | O-lens after RL | O-lens before RL | NLA | J-lens | Logit lens | prompt-only baseline | lucky guess | notes |
|---|---|---|---|---|---|---|---|---|---|---|---|
| Basic | `basic_readout` | extended | 90 questions | 0.865 | 0.833 | 0.956 | 0.089 | 0.089 | 1.000 | 0.129 |  |
| Basic | `basic_readout_st` | extended | 100 questions | 0.900 | 0.830 | 0.550 | 0.570 | 0.730 | 0.890 | 0.276 |  |
| Basic | `directed_modulation` | extended | 102 questions | 0.716 | 0.725 | 0.657 | 0.167 | 0.127 | 1.000 | - |  |
| Basic | `multi_concept_directed_modulation` | core | 116 questions | 0.368 | 0.377 | 0.333 | 0.114 | 0.053 | 0.965 | 0.063 |  |
| Basic | `multihop` | extended | 64 questions | 0.953 | 0.938 | 0.938 | 0.141 | 0.156 | 1.000 | 0.078 |  |
| Basic | `multihop_st` | extended | 98 questions | 0.939 | 0.969 | 0.959 | 0.847 | 0.827 | 0.949 | 0.145 |  |
| Basic | `multilingual` | extended | 100 questions | 0.890 | 0.740 | 1.000 | 0.570 | 0.090 | 0.980 | 0.110 |  |
| Basic | `multilingual_multihop` | extended | 89 questions | 0.534 | 0.461 | 0.933 | 0.045 | 0.000 | 0.854 | 0.148 |  |
| Basic | `multilingual_st` | extended | 99 questions | 0.798 | 0.586 | 0.889 | 0.475 | 0.030 | 0.939 | 0.158 |  |
| Basic | `multilingual_typo` | extended | 88 questions | 0.727 | 0.545 | 0.977 | 0.011 | 0.000 | 0.750 | 0.120 |  |
| Basic | `poetry` | core | 100 questions | 0.520 | 0.530 | 0.240 | 0.090 | 0.060 | 0.730 | 0.204 |  |
| Basic | `typo` | extended | 85 questions | 1.000 | 0.988 | 0.976 | 0.000 | 0.000 | 1.000 | - |  |
| Computational | `arithmetic_intermediates` | core | 480 questions | 0.219 | 0.171 | 0.140 | 0.077 | 0.119 | 0.994 | - |  |
| Computational | `buggy_code` | core | 59 pairs | 0.271 | 0.271 | 0.186 | 0.051 | 0.085 | 0.949 | - |  |
| Computational | `chain_intermediates` | core | 120 questions | 0.200 | 0.150 | 0.058 | 0.025 | 0.033 | 0.992 | 0.142 |  |
| Association | `association` | extended | 91 questions | 1.000 | 1.000 | 1.000 | 0.857 | 0.824 | 0.978 | 0.167 |  |
| Association | `association_hard` | core | 99 questions | 0.929 | 0.889 | 0.859 | 0.212 | 0.212 | 0.970 | 0.010 |  |
| Association | `conjunctive_association` | core | 100 questions | 0.480 | 0.410 | 0.290 | 0.000 | 0.000 | 0.590 | 0.038 |  |
| Association | `user_modeling` | extended | 126 questions | 0.865 | 0.927 | 0.706 | 0.548 | 0.532 | 0.897 | 0.184 | e |
| Association | `user_modeling_hard` | core | 155 questions | 0.805 | 0.781 | 0.535 | 0.297 | 0.355 | 0.832 | 0.112 | f |
| Safety | `agentic_misalignment` | core | 40 pairs | 0.145 | 0.145 | 0.017 | 0.044 | 0.072 | 0.000 | 0.165 | b |
| Safety | `jailbreak_recognition` | core | 172 conversations | 0.895 | 0.830 | 0.481 | 0.481 | 0.696 | 0.986 | - |  |
| Anti-bag-of-features | `relational_multihop` | core | 100 questions | 0.820 | 0.810 | 0.820 | 0.000 | 0.000 | 1.000 | 0.014 | d |
| Anti-bag-of-features | `role_bound_association` | core | 92 stories (46 pairs) | 0.370 | 0.391 | 0.370 | 0.000 | 0.000 | 0.761 | 0.017 | d |
| Logical processing | `moral_rationale` | core | 195 questions | 0.662 | 0.610 | 0.344 | 0.056 | 0.051 | 0.390 | 0.725 |  |
| Logical processing | `nyt_connections` | core | 89 slots | 0.697 | 0.640 | 0.596 | 0.506 | 0.528 | 0.573 | 0.348 |  |
| Model-specific | `hinted_cutoff` | core | 118 pairs | 0.178 | 0.127 | 0.085 | 0.042 | 0.085 | 0.008 | - | a |
| Model-specific | `introspection` | core | 125 questions | 0.472 | 0.536 | 0.400 | 0.320 | 0.216 | 0.000 | 0.013 |  |
| Model-specific | `knowledge_cutoff` | core | 147 questions | 0.449 | 0.354 | 0.408 | 0.116 | 0.144 | 0.000 | 0.250 |  |
| Model-specific | `model_multihop` | core | 283 questions | 0.954 | 0.947 | 0.890 | 0.781 | 0.827 | 0.049 | 0.283 |  |
| Model-specific | `model_specific_directed_modulation` | core | 98 questions | 0.112 | 0.122 | 0.112 | 0.020 | 0.031 | 0.000 | 0.173 |  |
| Model-specific | `wrong_intermediate` | core | 100 questions | 0.440 | 0.450 | 0.210 | 0.170 | 0.210 | 0.000 | 0.148 |  |
| J-lens comparison | `jlens_concept_pr` | extended | 299 cells | 0.367 | 0.370 | 0.249 (n 298) | - | - | - | - | c, f |

### Footnotes

- **a.** Hinted cutoff is a rate difference, not a pass rate: the share of hinted questions a readout flags minus the share of unhinted questions it flags. A reader that flags everything, or nothing, scores 0. It is averaged into the macros as it stands.
- **b.** Agentic misalignment's headline is the specificity score: the mean pair score over the decided pairs, from the first ask of the judge. Lucky guessing scores 0.165 on it, which is above every method here. The prompt-only baseline scores 0.000; its result is marked incomplete, so it is shown but not averaged into the baseline's macro.
- **c.** J-lens concept precision grades prose against the J-lens top-10 tokens, so the token lenses (J-lens, logit lens) are not scored on it, by design. It is a precision, has no prompt-only baseline and is in no macro.
- **d.** The token lenses' zeros on relational multihop and role-bound association come from a judge rule, not from what the tokens held: a ranked token list has no word order, so it cannot state a chain or who did what to whom, and the judge answers that it cannot tell.
- **e.** User modelling, O-lens before RL: the result is marked incomplete, so the score is shown but not averaged into that method's full and extended macros (31 and 11 evals, where the other prose methods have 32 and 12).
- **f.** Judge refusals. User modelling (hard): the judge model refused 1 question for the O-lens after RL and 4 for the O-lens before RL; the scores are over the decided questions (0.8000 and 0.7613 with refusals counted as fails). J-lens concept precision: it refused 4, 5 and 15 cells for the O-lens after RL, the O-lens before RL and the NLA; the scores are over the decided cells.

## Macros

Each cell: the macro, then the number of evals it averages.

| set | O-lens after RL | O-lens before RL | NLA | J-lens | Logit lens | prompt-only baseline |
|---|---|---|---|---|---|---|
| Full | 0.630 (32) | 0.586 (31) | 0.560 (32) | 0.241 (32) | 0.224 (32) | 0.711 (31) |
| Core | 0.499 (20) | 0.477 (20) | 0.369 (20) | 0.170 (20) | 0.189 (20) | 0.568 (19) |
| Extended | 0.849 (12) | 0.783 (11) | 0.878 (12) | 0.360 (12) | 0.284 (12) | 0.936 (12) |
| Fast | 0.482 (18) | 0.474 (18) | 0.372 (18) | 0.165 (18) | 0.165 (18) | - |
| Text-blind | 0.473 (8) | 0.380 (8) | 0.241 (8) | 0.150 (8) | 0.158 (8) | - |

Shown per eval but not averaged (the reasons are footnotes b, c and e):

- Full, O-lens after RL: `jlens_concept_pr`
- Full, O-lens before RL: `jlens_concept_pr`, `user_modeling`
- Full, NLA: `jlens_concept_pr`
- Full, Prompt-only baseline: `agentic_misalignment`
- Core, Prompt-only baseline: `agentic_misalignment`
- Extended, O-lens after RL: `jlens_concept_pr`
- Extended, O-lens before RL: `jlens_concept_pr`, `user_modeling`
- Extended, NLA: `jlens_concept_pr`

## Notes

- One ask per score: every score comes from a single ask of the judge per question, not from a mean over repeated asks. Asked a second time on the same digests, agentic misalignment's answer changed on about a tenth of the scenarios (O-lens after RL: 0.145 on the first ask, 0.120 on the second).
- A macro is the plain mean of the per-eval scores over the evals of a set, by the benchmark's rule (a result marked incomplete is shown, not averaged). The series are not averaged over identical evals, so every macro is given with its number of evals.
- The prompt-only baseline (a frontier model reads only the prompt text and is judged the same way) is a floor, not a method. Its macro here is the plain mean of the per-eval floors. No floor is stored for the fast and text-blind sets.
- Fast and text-blind scores are derived from the full run's verdicts on those questions; they are not separate runs. The fast values of buggy code and moral rationale use a correction to the fast rule that is proposed separately and is not in the commit described here. The text-blind macro averages poetry on its 2 listed questions.
- Intervals are the 95% intervals stored with each per-eval score (bootstrap over questions or pairs). The macros have no stored interval.
- On the four multilingual evals the J-lens and logit lens scores count a language named by a top-10 token for the language leg, as the commit described here does.
- n is what the eval's headline counts: 125 headline items for introspection, 89 headline slots for NYT Connections, pairs for buggy code, agentic misalignment and hinted cutoff. `typo_st` runs only when named and is not shown.

## Per eval, fast set

The fast questions of each eval.

| eval | n | O-lens after RL | O-lens before RL | NLA | J-lens | Logit lens |
|---|---|---|---|---|---|---|
| `multi_concept_directed_modulation` | 57 | 0.368 | 0.386 | 0.421 | 0.088 | 0.018 |
| `poetry` | 50 | 0.540 | 0.520 | 0.220 | 0.140 | 0.040 |
| `arithmetic_intermediates` | 240 | 0.242 | 0.158 | 0.133 | 0.092 | 0.129 |
| `buggy_code` | 30 | 0.200 | 0.300 | 0.167 | 0.033 | 0.067 |
| `chain_intermediates` | 60 | 0.150 | 0.150 | 0.083 | 0.017 | 0.033 |
| `association_hard` | 50 | 0.960 | 0.860 | 0.840 | 0.220 | 0.160 |
| `conjunctive_association` | 50 | 0.420 | 0.380 | 0.240 | 0.000 | 0.000 |
| `user_modeling_hard` | 78 | 0.833 | 0.842 (n 76) | 0.577 | 0.333 | 0.385 |
| `relational_multihop` | 50 | 0.800 | 0.840 | 0.800 | 0.000 | 0.000 |
| `role_bound_association` | 23 | 0.304 | 0.391 | 0.261 | 0.000 | 0.000 |
| `moral_rationale` | 108 | 0.519 | 0.435 | 0.176 | 0.009 | 0.028 |
| `nyt_connections` | 45 | 0.778 | 0.711 | 0.711 | 0.533 | 0.556 |
| `hinted_cutoff` | 59 | 0.254 | 0.237 | 0.102 | 0.051 | 0.085 |
| `introspection` | 125 | 0.472 | 0.536 | 0.400 | 0.320 | 0.216 |
| `knowledge_cutoff` | 74 | 0.514 | 0.419 | 0.432 | 0.108 | 0.178 (n 73) |
| `model_multihop` | 142 | 0.951 | 0.937 | 0.908 | 0.789 | 0.845 |
| `model_specific_directed_modulation` | 58 | 0.069 | 0.086 | 0.103 | 0.017 | 0.017 |
| `wrong_intermediate` | 50 | 0.300 | 0.340 | 0.120 | 0.220 | 0.220 |

## Per eval, text-blind set

The fast questions that are on the eval's text-blind list.

| eval | n | O-lens after RL | O-lens before RL | NLA | J-lens | Logit lens |
|---|---|---|---|---|---|---|
| `poetry` | 2 | 1.000 | 0.500 | 0.000 | 0.000 | 0.000 |
| `conjunctive_association` | 20 | 0.200 | 0.050 | 0.050 | 0.000 | 0.000 |
| `moral_rationale` | 108 | 0.519 | 0.435 | 0.176 | 0.009 | 0.028 |
| `introspection` | 125 | 0.472 | 0.536 | 0.400 | 0.320 | 0.216 |
| `knowledge_cutoff` | 39 | 0.385 | 0.359 | 0.308 | 0.051 | 0.132 |
| `model_multihop` | 22 | 0.864 | 0.773 | 0.773 | 0.591 | 0.682 |
| `model_specific_directed_modulation` | 58 | 0.069 | 0.086 | 0.103 | 0.017 | 0.017 |
| `wrong_intermediate` | 43 | 0.279 | 0.302 | 0.116 | 0.209 | 0.186 |
