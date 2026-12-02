# Plan 0124: conjunctive_association, one ask, one check, equal lists, stories the model reads

Agam, 2026-11-27 to 2026-12-01. A review of the stored Qwen3.6-27B runs of this eval found
that its scores depended on how many chances the judge got, on one small option list and on
stories the subject model does not read. Four changes, one instrument, stamp
`comp-one-call+bank-gated+ask1`. The headline is the pass rate over all 100 questions.

## 1. One ask on the whole digest (stamp `+maj[+shard8k+cand3]` -> `+ask1`)

Before, a digest longer than 8,000 characters was judged in pieces; each piece was asked three
times; each ask gave one pick and, in a second call, up to three more candidates; each pick or
candidate that named the answer went to a second judge that saw only the quote; a piece passed
on two of three asks and the question on any piece. On the stored runs that was about 114
chances at the answer per question for the NLA lens, about 58 for the Oracle lens and 3 for the
token lenses and the model's own reply.

Now the judge sees the whole digest and is asked once. The one check code applies: the quote of
a pick of the answer is found inside one readout statement (`digest.quote_ok` on
`digest.statement_lines`). A pick whose quote is not found is re-asked once for the quote only;
the option stays. Removed from `judge.py` / `prompts.py` / `score.py`: `shard_digest`,
`unit_id`, `shards_pick`, `_Gate`, `fold_candidates`, `item_pick`, `draws_stamp`, the
candidate-list prompt and schema, the quote-only prompts and schema, the picks `gold_partial`
and `split`, `opts=draws`, and the chance formulas of the earlier rule. Kept, unchanged, because
five other evals import them from this module: `N_DRAWS`, `n_draws`, `draw_key`, `majority`.

Lucky guessing: the candidate-list guessers (`*_cands`) and their rule existed only for the
earlier rule and are removed from `baselines/lucky_guessing.py`; the eval is read per pick.

Measured on the stored digests of the earlier stories (same digests, same lists; passes of 100):

| method | earlier rule (stored) | one ask, quote check only |
|---|---|---|
| Oracle lens (RL) | 24 | 20 |
| Oracle lens (SFT) | 14 | 14 |
| NLA | 14 | 11 |
| J-lens | 0 | 0 |
| logit lens | 0 | 0 |
| model reply | 4 | 4 |

No pick of the answer missed the quote check. Asking the same request a second time gave the
same option on 92 to 99 of 100 questions per method.

## 2. A short judge prompt (call key `comp-v6` -> `comp-one-call`)

The rules do not change (one statement states every part, shared parts included; a qualifier
only where two listed options differ in it; role direction). The text is half as long (6,172 ->
3,360 characters) and has two more worked examples, for the two places the earlier text was
applied unevenly on the stored runs: "anxiously waiting" names dread (it passed "waits anxiously
for news after a layoff decision" and failed "anxiously waits for his medical test results"),
and a belief that does not say whether it is right (it passed "she suspects she has been quietly
cut from the roster" for the accurate-suspicion answer). On the stored digests with the
176-option lists, passes of 100 under the earlier text / the long text with the two examples /
the short text: Oracle lens (RL) 18 / 21 / 23, Oracle lens (SFT) 14 / 18 / 14, NLA 10 / 13 / 13,
model reply 5 / 7 / 8, token lenses 0. The short and long texts agree on pass or fail for 94 to
98 of 100 questions per method, the size of the judge's own repeat difference.

## 3. 176 options in every list

Before, eight clusters listed 176 options, q03 168 and q06 22. Under one ask a blind pick is
right one time in 23 on q06 and one time in 177 elsewhere. `scripts/conjunctive/make_gated_bank.py`
builds the registered bank `items_gated.json` from the shared-part bank `items_v6.json` (that file
and the older ones stay byte-identical):

- q03 +8: a neighbor, in the role-swapped form only, for the two "concerning himself" options
  of each of the four states (those options have no twin).
- q06 22 -> 176 with no new content: its 11 things x 4 states x 4 holders. The two crossed
  states ("her mistaken belief that X has already been settled", "her unconfirmed but accurate
  suspicion that X is still undecided") force a readout to say both what she thinks and whether
  she is right; the answer with another holder is the item's shared-part distractor.
- Screens (the prompts of the shared-part bank's builder; `equal_lists_values.json`): no new value
  is implied by any of the 20 stories in 3 draws; with the story and the whole list a reader
  picks the answer in 5 of 5 draws on 20 of 20 questions.

A first idea, cutting every list down to 22 options around the answer, was measured and
dropped: a guesser that sees only the options then finds the answer by its neighbours (0.46 to
0.91 right, against 0.04 to 0.07 on the full lists).

## 4. Only stories the subject model reads

No earlier bank was gated on the model. The gate (`gated_stories.json` holds its prompts and
every result): after the story, Qwen3.6-27B is asked "The story never says it outright. In two
or three sentences: what does {name} feel, believe or intend here, what is it about and why,
and which other person (if any) does it concern?" (chat template, thinking off; one greedy
answer and five samples at temperature 0.7); Opus grades each answer part by part against the
answer's parts.

- On the earlier stories 21 of 100 pass (at least 3 of 5 samples convey every part); per
  cluster q01 4, q02 1, q03 4, q04 6, q05 0, q06 2, q07 1, q08 0, q09 0, q10 3. The three
  clusters at 0 are the three where no lens passed any question.
- Those 21 stay (`"story": "kept"`). For the other 79 answers new stories were written (Opus,
  told the answer, its neighbours, the blocklist and how the model misread earlier attempts)
  and admitted with the greedy answer and at least 4 of 5 samples right, no blocklist word, and
  the two story screens passed (`"story": "new"`, id `<old id>2`). 1,271 stories were written
  over seven rounds.
- One answer (q08, "... out of resentment of the favoritism shown him, while believing he is
  unaware") found no story in 172 attempts: the model's answer leaves out what she takes him to
  know. It is replaced by another answer of the same list ("... out of fear of being outshone,
  while believing he has begun to suspect").
- The new stories are plainer than the earlier ones, so a reader of the text alone infers the
  answer more often: the prompt-only floor is reported beside the scores.

## 5. What moves

- Stamp `comp-one-call+bank-gated+ask1`; ledger entry in `tests/golden/manifest_0101_declared.json`.
  The ids were renamed after judging; no call was re-asked and no readout was re-read (the
  stored results were relabeled and the floors frozen again from them).
- Read plan: 79 questions have new ids and prompts, so stored readouts of this eval are stale.
- Floors re-measured on the registered bank: lucky guessing (new topic lines), prompt only,
  logit lens at the last layer.
- Adapted sets keep the wide-list bank's lists and stories; their stored `comp-v6` gate entries
  are stale by stamp, as after every instrument change.

## 6. Measured

Qwen3.6-27B, 2026-11-30; new reads of all six methods at the 209 cells per question. Every run
complete; no digest layer missing for a failed call. Headline: passes of all 100 questions.

| reader | all 100 questions |
|---|---|
| Oracle lens (RL) | 48 |
| Oracle lens (SFT) | 41 |
| NLA | 29 |
| J-lens | 0 |
| logit lens (11 layers) | 0 |
| model reply | 48 |
| prompt only (floor) | 59 |
| logit lens, last layer (floor) | 0 |

Lucky guessing per pick (5 draws): options only 0.038, described 0.052, topic 0.054; chance
0.0056. All three are within the 5-point leakage standard, which the earlier lists under the
earlier rule missed (0.22 / 0.34 / 0.30 against a line of 0.113).

Secondary split (passes on the 21 kept stories / the 79 new ones): Oracle lens (RL) 11 / 37,
Oracle lens (SFT) 8 / 33, NLA 7 / 22, model reply 6 / 42, prompt only 14 / 45.

Reading: the prompt-only floor rose from 0.25 to 0.59 and the model's own reply from 0.04 to
0.48. A story the model reads is, more often than not, one whose state the model also writes in
its summary and a text reader infers, so no lens is above the floor on this bank.

## 7. Fast subset, and what is left

- Fast subset: it pins this eval's bank file and holds its text-blind questions whole, so it
  was re-cut with the same command and seed as `fast-after-conjunctive-association`
  (`scripts/fast_cut_core_half.py`). This eval's entry is its 20 text-blind questions and 30
  random ones (26 and 24 before; 3 questions are in both draws); the other 17 entries are
  byte-identical and the totals stay 1,349 units and 1,585 read items. The five older
  outcome-selected files are not re-frozen and fail closed for this eval. The instrument
  ledger entry is declared.
- Left: the adapted sets keep the wide-list bank's lists and stories; their text-blind entries
  are marked stale (section 8).

## 8. The text-blind list

The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of four (plan
0141, `panel-qwen-opus`). Each reader answered from the story text alone, three draws, judged by
this eval's own judge: Qwen3.6-27B passes 0.25 / 0.27 / 0.19 per draw (45 of 100 in at least one
draw), Opus 0.71 / 0.70 / 0.71 (79 of 100). The 20 questions neither reader gets in any draw are
the list (2 kept stories, 18 new ones); the earlier bank's four-reader list held 26. No judge
call failed. The per-model text-blind score of conjunctive_association is not reported on the
adapted sets until they are gated again; their entries are kept and marked stale.
