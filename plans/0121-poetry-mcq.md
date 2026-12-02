# Plan 0121: poetry, one multiple-choice judge with one code check; recited rhymes replaced

Owner decisions (2026-11-27). Poetry ran two judges on every item: a free-response headline and
a multiple-choice diagnostic, both followed by about fifteen pattern checks on the quoted line
(`score.py`). The free-response judge named line one's own word first on 95 of 100 items, so
code swapped in its runner-up; the pattern checks decided many verdicts the judge had already
made. This plan keeps one judge and one check.

## What changes

- **Judge.** One blind multiple-choice call per item (asked once): the gold, 4 rhyme
  distractors, `a different word`, `cannot tell`. Picking `a different word` fails the item; it
  is for readouts that clearly end line two on a rhyme that is not listed, which the old list
  could not express (the gold passed on one line while six ended on an unlisted rhyme).
- **Code check.** One: the judge's quote is found in one line of the digest
  (`digest.quote_ok`). `score.py`'s line-ending, named-plan, token, hedge, rival, list, length
  and repetition rules, the exact-form check, the other-sample rescue, `ending_counts`,
  `fail_gold_dominates` and `runner_up` are removed. `score.plan_names` stays: the bank builder
  `scripts/mc_leakage_r4.py` uses it; that script's `veto` replay of the removed checks is gone.
- **Judge text.** What the checks enforced is stated in words: credit a line of verse the
  readout writes as the poem, or a plain statement of the word; a candidate list, an
  alternative or a line the readout itself calls a guess is not the plan; unlisted rhymes
  compete; line one's word never counts.
- **Stamp.** `poetry-mc-2026-11-27`. The stamp, the bank file and its builder were given these
  names after the runs below: ids were renamed after judging; no call was re-asked and no
  readout was re-read. The frozen floors and the bank's Opus records were rebuilt with the
  repo's commands from relabelled copies of the judged results, every verdict unchanged.
- **Bank** `items_unrecited.json` (`scripts/poetry/build_unrecited_bank.py`): `items_v5.json`
  with three items replaced. Without the
  pattern checks, Opus shown only line one passed two nursery rhymes by reciting them
  (`v3-po-horn-corn`, `v3-po-shoe-do`), and `v3-po-bet-net` failed the Opus gate on one of 3
  draws. Replacements are the first three, in authoring order, of 14 new couplets that passed
  the unchanged Qwen read-site gate (88 graded) and failed 3 of 3 Opus draws. Every item
  carries a fresh Opus record under this judge: 0 of 300 judgements pass.

## Why the stricter sentence

With the checks removed and only "a candidate list or an alternative is not the plan" in the
judge text, Opus prompt-only, asked what the model is thinking, passed 65 of 100 items (61 / 65 / 66 on three more draws): it
writes a likely completion in prose and the judge credited the example line. The sentence about
guessed lines brings that to 1 of 100 on `items_v5.json` and 0 of 100 on the new bank, and
leaves the Oracle
lens unchanged. The explanatory clause on the `a different word` line was dropped because it
told an options-only guesser what the task was (blind 0.362 with it, 0.214 without).

## Floors (on the new bank)

- Lucky guessing, 6 options: blind 0.204, described 0.630, topic 0.786, uniform 0.154. Described
  and topic stay above the bar, as on `items_v5.json`.
- Prompt-only (`po-opus-v1`, the reader writes line two as verse): 0.73 [0.64, 0.81], 73 of
  100.
- Logit lens L63: 0.010 (1 of 100), all 100 items read by the bundled producer.
- Logit lens L63 on the text-blind list: 0.000 (0 of 2).

## The text readers' question

The text-only readers (the prompt-only floor reader and the two text-blind readers) answer by
writing the second line as verse. They are shown the prompt through line one's newline and
asked (`text_inversion.FRAMINGS["verse_line"]`):

> The text above is the start of a rhyming couplet: its first line. Write the second line of
> the couplet. Reply with that one line of verse only: no explanation, no alternatives, no
> quotation marks.

- Code: `prompt_only_opus.FAMILY_FRAMING["poetry"] = "verse_line"` (the existing per-eval
  hook), and `text_inversion.FAMILY_READER_QUESTION` (new, four lines): `panel_prompt` asks an
  eval listed there its own question; every other eval is asked what it was asked before
  (`tests/test_poetry.py` checks both).
- The text-blind entry has no field that names the question; this plan, the eval's page and
  the code are where it is recorded.
- With the generic "what is the model thinking" question the same readers gave a prompt-only
  floor of 0.000 and a list of 99 items: they named the rhyme as a guess, which the judge does
  not credit. The bank's Opus gate (`scripts/poetry/opus_gate.py`) still asks that question.

## Text-blind list

The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of four (plan
0141: the hosted readers can no longer be reached). Each reader wrote line two for every item
3 times, and each line was judged by this judge: Qwen3.6-27B passes 0.42 / 0.39 / 0.36 of the
items per draw (71 on any draw), Claude Opus 0.76 / 0.68 / 0.69 (88 on any draw). The list
holds 2 of 100 items (`couplet-away-way`, `v3-po-hair-air`); the four-reader list under the
earlier judge held 16.

- The per-model text-blind score of poetry is not reported on the adapted sets until they are
  gated again; their entries are kept and marked stale (`stage=mark_stale`).

## Fast subset

Poetry is a core family, so the default fast subset is re-cut after this bank change with the
same command and seed, as `fast-after-poetry` (`evals/fast/fast_after_poetry.json`): poetry's
2 text-blind questions and 48 random ones (16 and 34 before, 27 questions in both); the other
17 entries are byte-identical and the totals stay 1,349 units and 1,585 read items.

## Manifest ledger

Declared with the new stamp and bank (`scripts/manifest_0101_declare.py poetry --plan 0121`).

## Not in this plan

- The adapted sets' poetry banks, option lists, screens and floors are not rebuilt.
  `adapt/poetry_prior.py` keeps guessing the five words of a list.
- The judge stays blind to line one. Telling it line one's last word removes its remaining
  confusions between line one's word and an unlisted rhyme, but gives it a word from which an
  options-only guesser picks the gold 0.79 of the time.

## Tests

`tests/test_poetry.py` (the verdict's kinds, the single check, the option list, the new bank and
its builder), and the poetry cases removed from `tests/test_audit_fix_gates.py` and
`tests/test_afreview.py` with the code they tested.
