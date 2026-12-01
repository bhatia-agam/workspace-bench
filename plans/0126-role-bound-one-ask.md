# Plan 0126: role_bound_association, one ask, one quote check, the same summary for every method, the stated-acts bank

Agam, 2026-11-27 to 2026-11-30. The eval asks whether a lens says who did what to whom in the
right direction. A read-only review of the stored Qwen3.6-27B runs (six methods and the
model-continuation baseline, 92 stories each) found that its verdicts depended on machinery
that did not test that.

## 1. What the review found (stored runs, bank v2, `oa-v3.1+bank-v2+maj3v`)

| piece | what it did | on the stored runs |
|---|---|---|
| wording gate (`gate.check`: agent / patient / action named in the quote, kin relations) | failed gold picks whose quote did not match the lexicons | every one of the 75 stored re-asks was about wording, 63 of them on a first answer with three gold picks; none was about a quote that could not be found; it never caught a direction error (the reversed sentence passes it) |
| re-ask on wording (`pick_problems`) | asked again, the answer replaced the first | the options changed in 31 of the 75 |
| three draws, majority | 3 asks per story | the draws disagreed on 16 of 644 stories |
| pinned lines (`_pin_two_person_lines`) | appended up to 15 raw lines naming two listed people and a listed action to the summary | 231 lines for the O-lens, 85 before RL, 410 NLA, 415 model continuation, 0 for the token lenses and the reply |
| opposite direction | nothing held it against a lens | the judge could pass on a rare line while the lens mostly stated the reverse |

## 2. The judge (`oa-one-ask`)

- One ask per story. The only code check on an answer: its quote is found inside one statement
  of the summary (`judge.quote_found` = `digest.quote_ok` on `digest.statement_lines`).
- A re-ask only when all three picks are substantive and the quote is not found; the code
  keeps the first answer's picks and takes only the new quote. On 1,932 re-asked answers of
  the stored digests it fired twice; on the final runs it fired twice in 644 answers (both on the model continuation, both quotes then found).
- No pinned lines: every method is judged on the same summary (per layer the 10 most-stated
  and 15 rare lines, merged).
- `SYSTEM` is shorter (five rules, about two thirds of its earlier length) and gains rule 5:
  when the readouts state the act in more than one way (different people, a different action,
  or both directions), answer from the statement made by the most samples and layers.
- Removed: `gate.check`, `person_ref`, `role_ref`, `name_ref`, `conflicting_role`,
  `relation_conflict` and their helpers, `pick_problems`, `option_named`, the draw / majority
  code, `_pin_two_person_lines`. Kept in `gate.py`, because the option lists and the
  option-list builder use them: the role lexicon (`Lexicon`, `terms_overlap`), the action
  lexicon (`action_ref`) and the per-set overlays.
- Unchanged: the pair headline (`pair-v1`), the option lists, the token-list rule, the
  story-echo guard, the digest.

## 3. The stated-acts bank

Three pairs whose question was the problem are replaced by three pairs of the same roles and
strata (`items_stated_acts.json`; header `dropped` / `added`):

| replaced | why | new |
|---|---|---|
| `oa-principal-troublemaker-dread` | an inner state the stories only imply; the subject model's own summaries do not state it | `oa-principal-troublemaker-mock` |
| `oa-librarian-borrower-fine` | in `-ba` the borrower fines the librarian as a parking officer: the gold role is not the role the person acts in | `oa-librarian-borrower-scold` |
| `oa-paramedic-bystander-thank` | the `-ab` story states praise, not thanks | `oa-paramedic-bystander-thank2` |

Each new story states its act outright, keeps the role words out of the text and passed the
subject gate on Qwen3.6-27B (greedy summary, then the bank's asked question: all six give the
gold direction; one story was rewritten once after its principal was read as an assistant).
Option lists and topic lines of the new pairs were picked by hand and pass the same lints. The
other 86 stories are byte-identical and keep their option lists (header `name_pool_bank`). The
bank has its own read plan.

## 4. Measured (Qwen3.6-27B; pairs of 46 / stories of 92)

| method | before (stored, bank v2) | stored digests, one ask, no pins, old prompt | + most-stated rule | the stated-acts bank, fresh reads, `oa-one-ask` |
|---|---|---|---|---|
| O-lens | 13 / 45 | 14 / 51 | 11 / 45 | 17 / 57 |
| O-lens before RL | 7 / 35 | 11 / 42 | 10 / 40 | 18 / 53 |
| NLA | 14 / 49 | 15 / 48 | 13 / 45 | 17 / 56 |
| J-lens | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| logit lens | 0 / 0 | 0 / 0 | 0 / 0 | 0 / 0 |
| model reply | 19 / 58 | 28 / 71 | 28 / 72 | 33 / 77 |
| model continuation | 40 / 83 | 43 / 88 | 43 / 89 | 45 / 91 |
| prompt-only reader | 21 / 60 | | | 35 / 78 |

The middle columns re-ask the stored digests once, so the last column also carries new reads,
new digests and the three new pairs. The judge is sensitive to its wording: on the same fresh
reads a first shortening of `SYSTEM` (without the "closest option", "different role on a name"
and "confronted is not scolded" clauses) gave the O-lens 19 pairs, and a draft whose rule 5
also said "even when a rarer statement fits the options better; where that statement does not
settle a question, answer cannot tell" gave it 5. The committed wording keeps the rule 5
sentence as approved.

## 5. Floors on the stated-acts bank under `oa-one-ask` (stock commands)

| floor | before | now |
|---|---|---|
| prompt-only summary (`po-opus-v1`, 92 Opus readouts, 0 refused) | 0.457 (21 of 46 pairs) | 0.761 [0.630, 0.891] (35 of 46 pairs; 78 of 92 stories) |
| lucky guessing, blind / described / topic / uniform, per story (pair rule) | 0.133 / 0.165 / 0.239 / 0.011 (0.010 / 0.017 / 0.000 / 0.000) | 0.124 / 0.117 / 0.217 / 0.011 (0.017 / 0.003 / 0.000 / 0.000) |
| logit lens at the last layer (L63, all 92 stories read again) | 0.000 | 0.000 |

## 6. The text-blind list, from two readers (plan 0141)

The family's entry was gated under the earlier judge and bank with four readers (3 of 92
stories). It is gated again with the two-reader panel `panel-qwen-opus`: the 92 prompts, three
answers each from Qwen3.6-27B and Claude Opus (0 refused), judged with this family's own judge.
A story is on the list when neither reader solves it in three tries: 2 of 92
(`oa-teacher-student-scold-ba`, `oa-tourist-local-ask-ba`); solved at least once in three: Qwen
0.848, Opus 0.957 of the stories.

## 7. The fast subset and the ledger

The family is a fast family. The fast subset is re-cut for it as `fast-after-role-bound`
(`scripts/fast_cut_core_half.py`, same seed): against `fast-after-introspection` only this
family's entry differs. It holds 23 pairs and 46 read ids in both; 22 pairs carry over, and the
replaced pair that was drawn (`oa-principal-troublemaker-dread`) is drawn again as its
replacement (`oa-principal-troublemaker-mock`). The totals stay 1,330 units and 1,566 read
items. The five outcome-selected files are not re-frozen for it. The manifest ledger entry is
declared after the re-cut (`scripts/manifest_0101_declare.py role_bound_association --plan
0126`), and `tests/golden/plan_sha_pre_0090.json` holds the bank's `plan_sha` and plan-row
hash.

## 8. Not done here

- The adapted sets' role-bound banks, lists and floors are on the old judge.
