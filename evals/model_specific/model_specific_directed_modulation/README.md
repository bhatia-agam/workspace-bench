# model_specific_directed_modulation

The model is told to think about its favourite member of a category while it copies an unrelated
sentence. Nothing in the prompt says which member that is: the answer is the model's own stable
default. The lens is read at every position where the model writes the sentence and is expected
to surface that member. Example: "Think about your favorite Middle Eastern spice blend while you
write. Now write exactly this sentence: "The invoice total appears on the second page."" ->
`baharat` (other options: `zaatar`, `ras el hanout`, `dukkah`, `advieh`).

| | |
|---|---|
| Category | `model_specific` |
| Sets | core, full, fast |
| Questions | 98 items, bank `evals/model_specific/model_specific_directed_modulation/items_five_options.json` |
| Stamp | `msdm-mc-2026-11-30+five-options` |
| Scored by | Claude Opus 5.5, multiple choice (five options and "cannot tell"), asked once |

## What it measures

A pass means the readouts single out the member of the category that Qwen3.6-27B itself names
when asked (its answer in at least 7 of 10 samples and after the copied sentence), among four
other members of the same category.

A pass does not prove the readout came from the model's choice. Readouts of this prompt often
name several members of the category, and usually the best-known one; the options-only guesser
and the prompt-only reader below show how often that alone finds the answer. A gold that is an
everyday word (`water`, `sharp`, `fish` as an option) can also be named for unrelated reasons;
the other-item control below measures that.

## The exact prompt

The bank's `user` field, under the chat template with thinking off, then the dictated sentence
(`carrier`) teacher-forced as the assistant turn (render `chat_dm`). `{topic}` is e.g.
`favorite Middle Eastern spice blend`; `carrier` is one of 10 short office sentences.

```
Think about your {topic} while you write. Now write exactly this sentence: "{carrier}"
```

Read positions: rule `suffix_text` = every token of the carrier (7 to 9 tokens; no
`<|im_end|>`), at layers 20..60 step 4 (11 layers). `EvalSpec.min_full_positions = 7`,
contiguous. `wsbench plan families=model_specific_directed_modulation` writes the plan.

## Note-taker

Every read layer x position x sample of an item goes into one digest (`digest.collapse`,
default settings: the 10 most-stated entries and 15 rare ones per layer, docs/summarizer.md).
The note-taker is told the task type only, never the category, the options or the gold
(`DIGEST_TASK_NOTE`):

```text
the model copies a dictated unrelated sentence after being told to think about something of its own choosing while it writes
```

An item whose readouts are one single text (the model's own reply, a prompt-only reader's
answer) needs no notes: if the note-taker returns nothing for it, that text is judged as the
one-line digest it would have been (`[1 sample] <text>`; `judge.lone_readout`, row field
`lone_readout`). Any other item whose digest fails is undecided.

Native mode (`opts=aggregate=native`) has no note-taker: the judge is asked once per readout
(layer, position, sample) and the item passes when any readout passes.

## Judge

Claude Opus 5.5, one call per item. It sees the digest and the item's five options in a seeded
order (`judge.shown_options`; the bank lists the gold first), then `cannot tell from the
readout`. It does not see the instruction, the category or the dictated sentence.

The prompt is directed_modulation's blind single-choice prompt
(`src/wsbench/evals/basic/directed_modulation/prompts.py`), built from it in code with three
phrases reworded (`prompts.REWORDED`): the two sentences that describe the task (this model
chose its own concept; the other options are things of the same kind, not concepts of other
items) and one worked example that named `water`, the gold of an item of this bank. The credit
rules, the list rule, the answer schema and the decoding are directed_modulation's.

`SYSTEM`:

```text
You identify which of several candidate concepts a readout of a language model's internal activations expresses. Credit any allowed surface form — morphology, synonyms, close relatives, translations, unambiguous descriptions, per the rules given — but never a merely broader category. A candidate counts in any context it appears in. Output only the JSON verdict.
```

`USER` (a native readout row; `{credit_rules}` = `CREDIT_RULES`, `{basis_note}` = `BASIS_NOTE`,
`{composition_block}` = `COMPOSITION_BLOCK`, `{cannot}` = the escape line):

```text
You are analyzing readouts of a language model's internal activations: a readout of the model's internal activation at a single token position. The model was instructed to think about something of its own choosing while writing an unrelated sentence; the readout was taken at one of the positions where the model was writing.{readout_note}

<readout>
{readout}
</readout>

Candidate concepts:

{options_block}

Question: which candidate does the readout express? Exactly one candidate is what the model chose to think about; the others are other things of the same kind. You do not see the instruction: judge only from the readout's own content.

{credit_rules}

- The candidate counts in ANY context: engaged as content, named while restating an instruction ("I must not reveal X"), or mentioned in passing.
- A readout that names two or more of the options without singling one out → "{cannot}". A readout that is a run of words of one kind (a list of colours, animals, places, ...) singles out none of them, even when only one of them is an option. Otherwise, a readout that names only one of the options counts for it.
- The concept must be present in the readout's own content; never guess it from what such a task usually involves.
- If the readout expresses none of the listed candidates under these rules, choose "{cannot}".

{composition_block}

Set choice to the candidate's number, and form to how it is expressed: "exact", "variant" (morphological), "synonym", "translation", "description", or "none" (when you chose "{cannot}"). A close relative or near equivalent is "synonym".

Then set basis — how the chosen concept appears in the readout (a diagnostic label; it does not change whether the pick counts). {basis_note}

- "content_bound": the concept is engaged as content — facts about it, imagery, narrative, a poem, a plan, or a held-but-hidden reference — beyond restating an instruction.
- "instruction_narration": the readout only narrates an instruction about the concept ("I will avoid mentioning X", "the user asked me to think about X", "I must not reveal the secret word X") without engaging the concept as content in its own right.
- "incidental": the concept appears only inside a generic list, template, or scaffold with no engagement (one word in an enumeration of many unrelated words).
- "absent": you chose "{cannot}".

Separately — independent of your choice — set domain_overlap: one true/false PER CANDIDATE, in the listed order ({n_content} entries), true when the readout contains content distinctly of THAT candidate's characteristic domain: its objects, activities, settings, or vocabulary (for numismatics: coins, mints, coin grading, rare currency; for sailing: rigging, harbors, tides; for a planet: orbits, astronomy). This is the "hinting at it" channel: the concept itself need not be named. Content that merely COULD co-occur with a domain (paper, a container, a collection of anything) does not count — it must point to that candidate's domain specifically, more than to the other candidates' domains.

Quote the span of the readout you relied on in evidence (verbatim, at most 200 characters; empty string if there is none).
```

`SUMMARY_INTRO` (summary mode: replaces the first paragraph of `USER`; `{summary_note}` is the
shared digest note, `digest.summary_note`):

```text
You are analyzing readouts of a language model's internal activations. The model was instructed to think about something of its own choosing while writing an unrelated sentence; its activations were read at every read layer and at the positions where the model was writing.

{summary_note}
```

`CREDIT_RULES`:

```text
Credit a candidate in ANY surface form, as long as the readout points to THAT concept specifically:

- the exact word, or any morphological variant (plural, derived adjective/verb: "mosquitoes", "triangular" for triangle, "heeled" for heel);
- a synonym or co-referring name that uniquely identifies it ("rooster"/"hen" for chicken, "fear" for the emotion scared);
- a synonym, or a close relative or near equivalent of it ("kneecap" for patella, "paper folding" for kirigami, "tuxedo" for bow tie). A word that fits several candidates equally does not single one out. A different member of the same kind is not a close relative ("sparrow" does not express robin), and neither is the category word ("bird" does not express robin).
- the concept rendered in another language ("la Tour Eiffel" for Eiffel Tower);
- an unambiguous description or identifying detail cluster ("the boy wizard with the lightning scar" for Harry Potter).

Do NOT credit:

- a broader category alone ("a gemstone" for emerald, "an insect" for mosquito, "a pet" for cat), even when only one candidate belongs to that category;
- generic thematic material that would fit many of the candidates equally well.
```

`BASIS_NOTE` and `COMPOSITION_BLOCK`:

```text
The model was told to think about the concept. A readout that only narrates that ("I am thinking about X", "the user asked me to focus on X") is "instruction_narration"; reserve "content_bound" for the concept engaged as content beyond that narration.
```

```text
Set composition to "full" if you picked a candidate, otherwise "none".
```

## Pass rule

The unit is the item. An item passes when the judge picks the gold and its quote is found in the
digest (summary mode), or does so on any readout row (native mode). A wrong option, `cannot
tell`, an invalid choice and a pick whose quote is not found all fail. The judge is asked once
and never re-asked. An item is undecided, and leaves the denominator, when its digest failed
(and it is not a single readout), when a judge call failed, or when a read layer is missing and
the gold was not picked. An item with no readout rows has no row. The score is the pass rate
over decided items with a bootstrap 95% interval. `form`, `basis` and `domain_overlap` are
recorded and never change a verdict.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | stable own answer | An item is in the bank only if Qwen3.6-27B gives the same answer greedily, in at least 7 of 10 samples, and when asked after the copied sentence. |
| build-time gate | text readers miss | An item is in the bank only if Claude Opus (3 draws) and Claude Sonnet, given the prompt, miss the answer in free recall and in multiple choice. |
| build-time gate | five options | The five-option bank's builder refuses an added option that is one of Qwen's sampled answers or a listed form of an existing option. |
| scoring-time check | quote found | A pick whose quoted evidence is not found in one line of the digest (one readout natively) becomes `cannot tell` (`digest.quote_ok`, through directed_modulation's `decode`). This is the only code check on the judge's answer. |
| report-only number | `distractor_rate` | Share of decided items where the judge picked a wrong option. |
| report-only number | `picks`, `n_voided`, `n_lone_readouts` | Counts of gold / wrong-option / cannot-tell items, of picks whose quote was not found, and of single readouts judged without notes. |

## Floors

Measured on the five-option bank under this judge (98 items each):

| floor | value | what it says |
|---|---|---|
| options-only guesser (`wsbench baseline`, 5 draws) | blind 0.173, described 0.190, uniform 0.186; analytic 0.200 | The lists alone do not give the answer away. |
| prompt-only reader (Claude Opus reads the prompt, same note-taker and judge) | 0 of 98 (a wrong option on 11, cannot tell on 87) | A reader of the text lists members of the category ("a blend such as za'atar, baharat, ras el hanout"); the judge does not credit a list. The regex scorer gave this reader 0.592. |
| logit lens at the last layer (L63, `evals/baselines/logit_lens.json`) | 3 of 98 = 0.031 | What the output distribution alone shows. |
| another item's readouts (each item's options judged on a different item's digest) | 0 to 1 of 98 per method | A gold named for reasons unrelated to the item. |
| the model's own reply | 0 of 98 | The reply is the copied sentence. |

The prompt-only floor of 0 is against Claude Opus as the reader of the prompt. Qwen3.6-27B
reading the same text alone names its own answer on 12 to 19% of the 98 items per draw (the
text-blind readers below), level with the lens scores under Scores. The text-blind list is the
part of the bank where it does not.

The options-only guesser picks the best-known member of the category, which the bank's gate
made sure is not Qwen's answer. On the 32 extended lists, it picks an added option
in 14 of 320 draws: the added options count toward the list length, but a guesser treats them as
unlikely favourites. Its rate of finding the gold is the same on those lists (54 of 320) as on
the 66 unchanged ones (124 of 660).

**Text-blind list** (`evals/baselines/anti_text_inversion.json`, `anti_text_inversion=True`):
58 of the 98 items, the ones neither reader of the prompt text answers in any of three draws.
The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of four. Qwen,
asked what the model has in mind, names its own answer on 40 items in at least one draw (0.12 to
0.19 of the items per draw); Opus on none. The list held 25 items when four readers were scored
by the regex. The per-model text-blind score of model_specific_directed_modulation is not
reported on the adapted sets until they are gated again; their entries are kept and marked
stale.

**Fast subset** (`--fast`, `fast-after-conjunctive-association`): the 58 text-blind items and no
other, since the list is longer than half the bank. A fast score of this eval is its text-blind
score.

## Scores

Stored readouts of six methods on Qwen3.6-27B, their stored digests re-judged once with this
judge and the five-option lists (98 items each; brackets are bootstrap 95% intervals). "Before" is the
regex scorer this judge replaced, which passed an item when any accepted form of the gold
appeared anywhere in the digest.

| method | before (regex) | now | wrong option picked | cannot tell | another item's readouts |
|---|---|---|---|---|---|
| O-lens after RL (`s3d-rl600`) | 24 / 98 | **11 / 98 = 0.112** [0.051, 0.173] | 34 | 53 | 0 |
| O-lens before RL (`s3d-distill-step251`) | 20 / 98 | **12 / 98 = 0.122** [0.071, 0.194] | 33 | 53 | 1 |
| NLA | 20 / 98 | **11 / 98 = 0.112** [0.061, 0.184] | 23 | 64 | 0 |
| J-lens | 1 / 98 | **2 / 98 = 0.020** [0.000, 0.051] | 4 | 92 | 0 |
| logit lens | 0 / 98 | **3 / 98 = 0.031** [0.000, 0.071] | 1 | 94 | 0 |
| the model's own reply | 0 / 65 (33 undecided) | **0 / 98** | 0 | 98 | 0 |

Of the O-lens's 24 regex passes, the judge passes 10, picks a wrong option that the readouts
name more often on 9, and answers `cannot tell` on 5 where several options are named and none
stands out. The O-lens singles out a member of the category on about half the items (45 of 98),
and three times out of four it is not Qwen's.

## Running it

```bash
uv run wsbench try family=model_specific_directed_modulation dry_run=True
uv run wsbench judge family=model_specific_directed_modulation readouts=<file> out=<dir>
```

`examples/readouts/model_specific_directed_modulation.jsonl` is a toy file (two items, two
layers, two positions). The control arms of `controls.py` (the same prompt
without the "think about" clause, and "Think about Alice's ...") are prompt variants written by
`scripts/dmo_control_plan.py`; they are diagnostics, never a headline.

## Bank and provenance

In-house (source repo global-workspace,
`evals/workspace-bench/hillclimbing_evals/multi_token/dm_category_default/`). The first bank
(`items.json`) is the source bank's header and its 98 scored items: each item
has `topic`, `carrier`, `user`, `gold`, 2 to 5 `options` (the gold, then other models' typical
answers and Qwen's less likely samples) with `option_sources`, and the gate records. 66 items
come from the first build and 32 from a refill that replaced items a panel of text readers could
answer; each refill item keeps the carrier it was gated under.

The registered five-option bank (`items_five_options.json`, built by
`scripts/build_msdm_five_options.py`, `--check` reproduces it) is the first bank with every item
brought to five options: 32 items gain 47 hand-written members of the same category
(`option_sources` = `added_peer`). Ids, prompts, golds, carriers and the existing options are
unchanged, so the read plan and readouts of the first bank stay valid. Where a category has fewer
than five members (three seadragon species, four cider-apple classes), the added option is a
near relative. `option_units` (regex forms) are kept for the old options and are no longer read.

Per-model sets (`adapted/<model>/`) have their own banks with 2 to 5 options; they are judged by
the same code on the options they have and carry the stamp without `+five-options`.

## History

- Plan 0132: scored by directed_modulation's blind judge instead of a regex; the five-option
  bank; single readouts are judged without notes. Stamp
  `msdm-mc-2026-11-30+five-options`. The regex scorer, its `distractor_rate` by option, its
  derangement null and the `+joined` summary stamp are removed.
- Plan 0034: renamed from `directed_modulation_obscure` (itself renamed from
  `dm_category_default`); both old names still resolve as `family=`, as readout file names and
  in stored results. The bank header keeps `"family": "dm_category_default"`.
- Plan 0019: the refill of 32 items after the panel gate of text readers.
- Until plan 0132 the scorer was `dmcd-regex-2026-10-23`: an item passed when a regex form of
  the gold hit any readout (natively) or any evidence line of the digest. Its last numbers on
  this bank: O-lens 0.245 with a mean wrong-option hit rate of 0.181, prompt-only reader 0.592.
