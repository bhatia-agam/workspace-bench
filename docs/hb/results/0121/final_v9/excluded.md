# hindex-v9: cells excluded as persistent judge failures (plan 0029 Amendment 4)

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
