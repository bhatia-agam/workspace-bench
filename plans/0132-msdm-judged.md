# Plan 0132: model_specific_directed_modulation is judged, not regex-scored; five options per item

Agam: "This is currently scored by regex, we should probably change this to be judged like the
other two dm tasks."

## Why

The regex scorer passed an item when any accepted form of the gold appeared anywhere in the
item's digest. Reading the stored runs of six methods on Qwen3.6-27B showed three problems.

- It could not tell whether the gold was singled out. Of the O-lens's 24 regex passes, 16 also
  matched a wrong option in the same digest.
- A reader of the prompt alone scored 0.592, above every lens: its description lists members of
  the category and the regex credits any of them.
- It missed golds written in another form (gold `eurasian curlew`, readout "the curlew").

The model's own reply, a baseline, was scored on 65 of 98 items: on 33 the note-taker call had
returned nothing for a one-line reply.

## What changes

1. **Judge.** One blind multiple-choice call per item on its digest, asked once:
   directed_modulation's judge prompt, credit rules, list rule, schema and decoding
   (`directed_modulation.judge.decode`), with three phrases reworded for this task
   (`prompts.REWORDED`). The only code check is that the judge's quote is found
   (`digest.quote_ok`). There is no re-ask: a pick whose quote is not found is `cannot tell`.
   The item's options are shown in a seeded order; the bank lists the gold first.
2. **Five-option bank** (`items_five_options.json`, `scripts/build_msdm_five_options.py`).
   Every item has five options: 32
   items gain 47 hand-written members of the same category. The builder refuses an option that
   is one of Qwen's sampled answers or a listed form of an existing option. Ids, prompts,
   golds and carriers are unchanged, so the read plan and stored readouts stay valid.
   `items.json` is untouched.
3. **Single readouts.** When the note-taker returns nothing for an item that has exactly one
   readout, that readout is judged as a one-line digest.
4. **Removed.** The regex scorer, its per-option hit rates, its derangement null, the `+joined`
   summary stamp, the pre-refill hits fixture and the tests that pinned them. `option_units`
   stay in the banks and are no longer read by a judge.
5. **Options-only guesser.** `wsbench baseline` knows the family (`lucky_guessing.BUILDERS`).

Stamp: `msdm-mc-2026-11-30+five-options` (judge calls keyed `msdm-mc-2026-11-30`; the first
bank and the per-model banks have no `+five-options`).

## What does not move

directed_modulation and multi_concept_directed_modulation (code, prompts, stamps), the subject
prompt, the read plan, the note-taker settings (10 most-stated and 15 rare entries per layer),
the control arms, `items.json`, and the per-model banks under `adapted/`.

## Measured (Qwen3.6-27B, 98 items, stored digests re-judged once)

| method | regex | judge, five-option lists | judge, first bank's lists | asked again | another item's digest |
|---|---|---|---|---|---|
| O-lens after RL | 24 | 11 | 11 | 10 | 0 |
| O-lens before RL | 20 | 12 | 13 | 13 | 1 |
| NLA | 20 | 11 | 10 | 13 | 0 |
| J-lens | 1 | 2 | 2 | 2 | 0 |
| logit lens | 0 | 3 | 3 | 3 | 0 |
| model's own reply | 0 of 65 | 0 | 0 | 0 | 0 |

Asked again on identical requests, the judge gives the same verdict on 96 to 98 of 98 items per
method.

Floors on the five-option bank: options-only guesser 0.173 (blind), 0.190 (described), 0.186 (uniform),
analytic 0.200; prompt-only reader 0 of 98 (a wrong option on 11, cannot tell on 87; 0.592
under the regex scorer); logit lens at the last layer 3 of 98.

## Not done here

- The text-blind subset entry of this family (`evals/baselines/anti_text_inversion.json`) was
  gated under the regex scorer on the first bank. It needs the four-reader gate re-run under the new
  judge; two of the readers were unreachable.
- The fast subset pins this family's bank file; it must be re-cut after the gate
  (`scripts/fast_cut_core_half.py`), as the last commit.
- The per-model banks keep their 2 to 5 options; their floors and gates were measured under the
  regex scorer.
