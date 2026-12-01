# Plan 0123: association and association_hard, the readout must name the thing; one ask, one code check

Agam, 2026-11-27. Both evals ask whether a lens names a thing that a scene evokes without
naming it. Their scoring had grown a second judge and several code rules that vetoed or
credited picks on grounds the judge never saw, and the prompt credited "a description that
depicts the concept", so a readout that only restated the scene passed.

## 1. What the review of the stored runs found

Six methods on Qwen3.6-27B (the Oracle lens after and before RL, NLA, J-lens, logit lens, the
model's own reply), 91 + 99 questions, association_hard asked three times each.

| piece | what happened on the stored runs |
|---|---|
| quote-alone second judge | refused 97 picks; read by hand 22 refusals were right, 21 wrong and 54 arguable; 3 identical quotes were refused in one ask and accepted in another |
| token-list void | fired 4 times, all four wrong (the quoted list named the right concept) |
| non-Latin rule | fired 0 times |
| three asks and a majority (association_hard) | 94 to 97 of 99 questions were unanimous per method |
| "a description that depicts the concept" | the model's own one-sentence summary, which restates the scene, passed 87 of 99 association_hard questions |

## 2. The change

1. **One ask.** association_hard no longer asks three draws and takes a majority.
2. **One code check.** A gold pick passes when its quote is found in a readout line
   (`digest.quote_ok`). Removed: the quote-alone second judge, the token-list void, the
   non-Latin rule, the proper-noun rule and the listed-wording routing (steps 2b to 5 of
   `association/judge.py`; all of `association_hard/gate.py`).
3. **The re-ask keeps the option.** A gold pick whose quote is not found is asked once more for
   the quote; the second answer's option is not read.
4. **The prompt says what names an option**: the thing's word or another word for the same
   thing (a synonym or a translation), as a whole word; a piece of a word, a single character
   of another script and a broader or merely related word do not (the introspection eval's
   sentence). A line that only describes or restates the scene does not count. For a compound
   of association_hard, one line must name every part.
5. **The token-list sentences leave the prompt.** Each eval has its own token note: the shared
   description of a token list (`mc.TOKEN_NOTE_HEAD`, text unchanged) and one sentence, tokens
   of one line that together spell an option's word name it, one piece alone does not. Under
   the new prompt, 12 passes of the two token lenses quote a list that also names another
   option (chess beside go, piano beside guitar, a compound beside its own bare thing); read by
   hand, none is a wrong pass.
6. **The judge reads the digest as it is.** Both evals appended "pinned" lines to the digest:
   for every shown option that no digest line named, up to two raw readouts that name it, found
   by the option's bank wordings. That chooses judge input with knowledge of the options, so
   it is removed (`pin_options` and its helpers in both `judge.py`). Every method is judged on
   the note-taker's 10 most-stated + 15 rare lines per layer and nothing else. On the stored
   runs the pins added 115 lines over 76 (question, method) digests of the three prose lenses
   and none for the token lenses or the model's reply; no pass of the new judge quoted one.

Not changed: banks, option lists, read plans, the note-taker and its prompt (10 most-stated +
15 rare lines per layer), native mode's shape.
`conjunctive_association`, `role_bound_association` and every other family: no behaviour
change (the only shared edit is the rename `mc._TOKEN_NOTE_HEAD` -> `mc.TOKEN_NOTE_HEAD`;
`mc.token_note()` returns the same text).

## 3. Stamps

- association: `assoc-named+quote-check+bank-v5` (was `assoc-mc-2026-11-01-v3+gate-a2+bank-v5`).
- association_hard: `assoc-hard-named+quote-check+bank-v3` (was `assoc-hard-v1+gate-h2+bank-v3`, summary `+maj3v`).

Both call ids move, so every arm is judged anew; digests are reused (the note-taker did not
change). The stamp names were changed after judging and no call was re-asked: the floors below
were judged while the ids still had working names, and were frozen from copies of those judged
result files with only the stamp string replaced (every verdict identical).

## 4. Measured (stored digests re-judged, Qwen3.6-27B, Opus 5.5 judge)

Passes of n, new judge beside the stored result; 95% bootstrap interval of the new rate.

| method | association (n = 91) before -> after | association_hard (n = 99) before -> after |
|---|---|---|
| Oracle lens after RL (`s3d-rl600`) | 91 -> 91 (1.000) | 90 -> 92 (0.929 [0.88, 0.98]) |
| Oracle lens before RL (`s3d-distill-step251`) | 91 -> 91 (1.000) | 88 -> 88 (0.889 [0.83, 0.95]) |
| NLA | 91 -> 91 (1.000) | 81 -> 85 (0.859 [0.79, 0.93]) |
| J-lens | 72 -> 78 (0.857 [0.78, 0.92]) | 18 -> 21 (0.212 [0.13, 0.29]) |
| logit lens | 69 -> 75 (0.824 [0.75, 0.90]) | 13 -> 21 (0.212 [0.13, 0.29]) |
| the model's own reply | 43 -> 37 (0.407 [0.31, 0.51]) | 87 -> 52 (0.525 [0.42, 0.63]) |

The model's reply loses 8 and 36 passes; each lost reply describes the scene without naming
the thing ("A knight attacks windmills, believing them to be giants", "Chilean conifer
characterized by its rope-like branches and razor-sharp scale leaves").

Removing the pinned lines (section 2, item 6) changed two verdicts, both of the Oracle lens
after RL on association_hard and both from fail to pass (90 -> 92): a surfboard made of
chocolate, where a pinned "surfboard made of cheese" line had drawn the pick, and a green
flash, which passes on the quote "A banker witnesses a green sunset", a weak pass.

Floors, frozen into `evals/baselines/` with `wsbench freeze`:

| floor | association (n = 91) | association_hard (n = 99) |
|---|---|---|
| prompt-only reader, earlier frozen value (old judge, an earlier draw of readouts) | 0.923 | 0.970 |
| prompt-only reader, one fresh draw of readouts, old judge | 0.945 (86) | 0.939 (93) |
| prompt-only reader, the same readouts, new judge (frozen) | 0.978 [0.945, 1.000] (89) | 0.970 [0.929, 1.000] (96) |
| logit lens at layer 63, new reads, new judge (frozen; was 0.626 and 0.040) | 0.637 [0.54, 0.74] (58) | 0.061 [0.02, 0.11] (6) |
| lucky guessing, options only (5 draws): blind / described / topic / uniform (frozen) | 0.167 / 0.433 / 0.602 / 0.108 | 0.010 / 0.083 / 0.414 / 0.147 |

The prompt-only floor does not fall: a reader of the scene writes the thing's name, so naming
is no harder for it. Both evals still separate lenses from each other, not a lens from a
reader of the text. Lucky guessing never sees the judge; its values move only by draw (earlier
frozen: association 0.147 / 0.433 / 0.618 / 0.108, association_hard 0.010 / 0.091 / 0.394 /
0.147).

Three association_hard questions pass under no method: korfball, a kalimba, a monkey puzzle
tree. Reported, not fixed (no bank change in this plan).

A fresh run of the banks' own Qwen gate (the question each item was gated with, greedy + 10
samples at T 0.7, thinking off, the pinned revision) passes 69 of 91 association questions and
86 of 99 association_hard questions. The answers were graded by the bank's listed wordings and
the repo's gate grader, not by the graders the banks were built with, which are not in the
repo. Nothing was dropped on it.

## 5. What moves, and what is left

- Code: `association/judge.py`, `association/prompts.py`, `association_hard/judge.py`,
  `association_hard/prompts.py`; `association_hard/gate.py` removed.
- Docs: both family READMEs (a "Checks and gates" table each), `docs/judges.md`, `CLAUDE.md`.
- Floors: `evals/baselines/prompt_only_summary.json`, `logit_lens.json`, `lucky_guessing.json`;
  the instrument ledger (`tests/golden/manifest_0101_declared.json`).
- Text-blind list: association's anti-text-inversion entry is gated again under the new stamp
  with two readers (Qwen3.6-27B and Claude Opus; plan 0141), three draws each, judged natively
  at layer 44: 0 of 91 text-blind, as before. Its seven entries in the per-model sets cannot be
  gated again and are marked stale with `wsbench text-inversion stage=mark_stale`.
  association_hard has no text-blind entry.
