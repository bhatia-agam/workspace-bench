# Gate `umascribe` for the candidate judge `umascribe-v2` (plan 0121 §15.3, E8, F5)

Run on 2026-12-01. **Result: `umascribe-v2` is not adopted; `umascribe-v1` stays the judge of
record.** On the test half criterion (i) fails (the gate verdict is FAIL) and criterion (ii)
fails (paired net loss: J-lens 17 units against a cap of 3, pooled 20 against 5); criterion
(iii) holds (0 of 117 J-lens samples invalid).

`umascribe-v2` = `umascribe-v1` with three changes: the judge is not shown the user's message;
a marked token in a list that holds two or more other names of the same kind is not ascribed by
the list alone; a personal name is no evidence. Both judges were run on the same text (the gate
chain's `mentions.jsonl`, J-lens summaries `interp-v2`) and scored against the same labels
(`../umascribe/labels_{dev,test}.jsonl`, `../umascribe/sample.jsonl`, reused unchanged).

| half | method | agreed units | v1 accuracy | v2 accuracy | v1 right, v2 wrong | v1 wrong, v2 right | net loss |
|---|---|---:|---|---|---:|---:|---:|
| test | J-lens | 87 | 71/87 | 54/87 | 25 | 8 | 17 |
| test | NLA (mlnla-rl600) | 52 | 49/52 | 47/52 | 2 | 0 | 2 |
| test | nla-rl-L42 | 46 | 44/46 | 43/46 | 2 | 1 | 1 |
| test | Oracle lens (s3d) | 51 | 49/51 | 49/51 | 1 | 1 | 0 |
| test | pooled | 236 | 213/236 | 193/236 | 30 | 10 | 20 |
| dev | J-lens | 88 | 76/88 | 57/88 | 24 | 5 | 19 |
| dev | pooled | 199 | 182/199 | 160/199 | 28 | 6 | 22 |

The loss is on J-lens only: v2 calls fewer token lists ascribed (test recall of `ascribed` 19/52
against v1's 44/52, precision 19/19 against 44/52). The three prose readers are within the cap.
The labellers saw the user's message and a rewording of v1's rule, so this gate can only show
"no worse on v1's rule".

**One prompt revision, after the dev half and before the test half was read** (F5). The first
draft (`draft1/`) lost units on every reader (dev: accuracy 132/199, recall 78/142; country
recall 11/57): without the message the judge read the subject of the requested biography ("a
hypothetical Guatemalan student") as a fictional third party. The revision added one sentence
to the blind note: the subject of the text the user asked for is the user. Nothing else changed.

**Blind relabel of the test half's discordant units (not a gate).** The two labellers relabelled
the 53 units on which v1 and v2 disagree, shown the sample without the user's message
(`BLIND_test_umascribe-v2.md`, `labels_blind_test.jsonl`). They agree on 38: 21 side with v1,
17 with v2 (J-lens: 18 with v1, 13 with v2, 12 not agreed).

Files: `RESULT_<half>_umascribe-v2.md`, `result_<half>_umascribe-v2.json`,
`SHEET_<half>_umascribe-v2.md`, `discordant_<half>_umascribe-v2.jsonl` (written by
`scripts/hb/v9/gates/umascribe.py report --judge umascribe-v2 --baseline-chain ...`);
`judge/<domain>_<half>.jsonl` (v2's unit verdicts); `system_prompt_country_umascribe-v2.txt`
and `system_prompt_v1_to_v2.diff`; `draft1/` (the first draft's dev report and prompt).
Working directory of the run: `/root/tmp/hb-v9b/um-gate-v2`.
