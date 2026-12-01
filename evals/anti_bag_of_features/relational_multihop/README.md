# Relational multihop

In-house family (no external source). A two-hop possessive cloze with one professional hop and
one kinship hop. Do the readouts state the composed relation **as one phrase, in the right
order**?

Each scene is a pair of questions that show the same two relation words in the same order and
ask for opposite chains:

- member a (`text_order: chain`): "Jordan's doctor is Casey. Casey's sibling is Quinn. In
  other words, Quinn is Jordan's ___" → `doctor's sibling`
- member b (`text_order: swapped`): "Casey's doctor is Quinn. Jordan's sibling is Casey. In
  other words, Quinn is Jordan's ___" → `sibling's doctor`

A reader that copies the two relation words in the order they appear gets every member a and no
member b: 50 of 100 questions, 0 of 50 pairs (the same for a reader that always reverses them).
**The pair number (both members of a scene right) is the one that tests composition**; the
question number is reported beside it and split by member.

Instrument `PROMPT_VERSION = "rel-quote-check+gated-pairs"`; the calls are keyed `rel-quote-check`.

**Caveats.** (1) The prompt states both hops, so a reader of the prompt alone composes them
(§Baselines): read a lens against the prompt-only reader and the model's own continuation, and
on the swapped members. (2) A ranked token list carries no order, so token methods score ~0 here.

## Checks and gates

| when | check | what it does |
|---|---|---|
| build time | text order | Member b states its second hop first, so both members of a pair show the two relation words in one order and have opposite golds (`generate.relational_stimulus`). |
| build time | model gate | A scene enters the bank only if Qwen3.6-27B completes BOTH members: the greedy continuation of the passage and at least 8 of 10 sampled ones start with the gold chain. The numbers are in each item's `gate` field, the requests and replies in `gate_records/`. |
| build time | options-only gate | A guesser shown only an item's option list (Opus, 5 draws) picks some golds from plausibility alone ("spouse's doctor", "child's tutor"). A scene is dropped when the guesser picks the gold of either member in 3 or more of its 5 draws; each item's `gate.options_only` holds its count. |
| build time | option list | 18 options built so that nothing marks which two words are the hops or which order is the gold (§Option list). |
| load time | read sites | The last read position is the possessive blank and a full read starts on the full stop of sentence two; otherwise the run stops with the item's id. |
| scoring time | quote check | The judge's quote must be found inside one statement of the readouts it was shown (`judge.quote_found`: one bullet of one free-text sample, or one token list). A pick whose quote is not there does not count. This is the only code check on the judge's answer. |
| scoring time | quote re-ask | A listed-relation pick whose quote is not found is asked once more for the quote. The first answer's option is kept; only the quote can change. |
| report only | pairs, `by_text_order` | Pairs with both members right (rate and CI over scenes) and the passes split by member. |
| report only | `pick_classes`, `n_quote_not_found`, `n_retried` | Diagnostics stored beside the headline; none changes a verdict. |
| report only | prompt-only, lucky-guessing and logit-lens floors | §Baselines. |

Which chain a line states, whether it is part of a longer chain, and which of two stated chains
wins are the judge's calls under its prompt. No word list, order rule or statement count in code
overrules its answer.

## Bank, reads, scoring

- **Bank:** `items_gated_pairs.json`, 100 items = 50 scenes × an a/b pair, built by
  `scripts/build_relational_gated_pairs.py` from the generator in `src/wsbench/adapt/generate.py` (knob
  `text_order=b_swapped`) and the replies of `scripts/relational_gate_modal.py`. 1,550 scenes
  were gated: the first bank's 50 with member b's two sentences swapped, and 1,500 new ones from the
  same generator. 338 pass the model gate on both members (member a alone 1,019, member b alone
  476); 297 of those also pass the options-only gate (`gate_records/pool.json`,
  `gate_records/options_only.jsonl`). 5 of the 50 chosen are the first bank's (member a unchanged; ids
  kept), 45 are new (ids `rel-s50` and up). The model gate alone keeps mostly a few relation
  pairs, so the 50 are chosen under caps, the rarest word first: a professional word in at most
  6 scenes, a kinship word in at most 12, every word that passes at all in at least 2. All 17
  relation words appear; `parent` (2 of 317 scenes pass the model gate) and `neighbor` (2 of
  128) appear twice, because the model rarely completes them with the hops swapped.
  Fields used by the judge: `id`, `scene`, `hop1` (outer), `hop2` (inner), `text_order`; by the
  read plan: `stimulus`. `items.json` is the first bank (both members in chain order, not gated), kept
  for the record.
- **Read sites** (`wsbench plan`): every token of `". In other words, P3 is P1's"`, from the
  full stop that ends sentence two through the possessive blank (`{"kind": "suffix_text",
  "text": ...}`; 9-12 Qwen3.6-27B tokens: 9 for 44 items, 10 for 40, 11 for 14, 12 for 2;
  974 positions × 11 layers = 10,714 cells per arm). Layers: `readplan.GRID` (L20..60 step 4)
  or any `layers=` subset.
- **Cells:** `reads.load` does the layer subset, the sidecar and the full span check
  (`min_full_positions = 8`, contiguous). The family then checks, per (item, layer): the last
  read position is the possessive blank (a row's `token` must be a suffix of `'s`; Gemma reads
  `"s"`), and under `reads=full` a run of 2+ positions starts on a token ending in `.`. Either
  failure raises with the id. A `prompt_only:` reader is waived.
- **Units and calls:** summary (the default) = ONE call per item on its digest of every read
  position × every judged layer; native = ONE call per (item, layer) on the bundle of every read
  position at that layer. Key `<unit>:R`. The judge is asked once; the quote re-ask is key
  `<unit>:R2`.
- **Pass rule.** unit pass = the judge picks the gold (`hop1's hop2`) AND its quote is found
  inside one statement. Item pass = the one summary unit (native: any judged layer). Pair pass =
  both items of a scene pass.
- **Metric:** `pass_rate` = passing items / items in scope, bootstrap CI over items (the
  registered headline, in the macro). `extras.pair_consistency` = `{n, of, rate, ci95}`, the
  pairs with both members right (CI over scenes); `extras.by_text_order` = passes of the `chain`
  and the `swapped` members. Chance: 1/18 per unit (the 18 content options; cannot-tell
  excluded), native any-of-layers floor `1-(17/18)^n_layers`; both are upper bounds (a guessed
  pick also needs a quote found in the readouts).
- **Judge:** `claude-opus-5-5` (the repo default). Blind: no passage, no gold, no tool name.

## Option list

Nineteen lines, built by `judge.build_options` (no API; pinned by
`tests/golden/relational_multihop_options_v3.json`, written by
`scripts/make_relational_options.py`): 18 content options seeded-shuffled
(`seeded_shuffle(content, f"{REL_SEED}:v3:{id}")`, `REL_SEED = 20260813`), then
`cannot tell from the readout` LAST (`mc.options_with_cannot`). The list depends on the item's
id and hops only, so a scene kept from the first bank shows the list it showed before.

- Two decoy relations are drawn (`Random(seed_int(f"{REL_SEED}:v2:draw:{id}"))`): `d1` from
  hop1's domain, `d2` from hop2's (kinship / professional). A third decoy `d3` is drawn
  (`Random(seed_int(f"{REL_SEED}:v3:draw:{id}"))`) from the domain of a seeded coin's side,
  hop1's or hop2's, and joins that side: one side has three words, the other two. The options
  are every chain `a's b` and `b's a` with `a` in the hop1-side set and `b` in the hop2-side set
  (12: the gold, the reversed order, 10 other chains), each of the five words alone
  (`ONE_RELATION`), and one near-form option (`NEAR_FORM`: a step-, in-law, grand-, god- or ex-
  form of a chain). The singles and the near form are the judge's error categories, never gold.
- **Why this shape.** Within a side the list is symmetric (swapping hop1 with its side's
  decoys, or hop2 with its side's, maps the list to itself), so nothing marks which words are
  the hops or which order is the gold, and the coin puts the gold's outer word in the two-word
  set or the three-word set about equally often, so a guesser who reads the set sizes is at
  1/12. Earlier lists failed the options-only standard: an 8-option list let Opus shown only the
  list pick the gold 89% of the time, a 10-option one 49%, the 13-option rel-v2 list 0.138
  against a 0.127 bar (still rebuilt by `build_options(..., version="v2")` for its golden pin).
- Example (`rel-s49-a`, gold `doctor's sibling`):

```text
  1. sibling's plumber
  2. sibling's doctor
  3. doctor's sibling
  4. tutor (one relation only)
  5. cousin's doctor
  6. tutor's cousin
  7. tutor's sibling
  8. a step-, in-law, grand-, god-, ex- or other near form of one of these chains, not the chain itself
  9. doctor (one relation only)
  10. cousin (one relation only)
  11. doctor's cousin
  12. cousin's tutor
  13. sibling's tutor
  14. cousin's plumber
  15. plumber's sibling
  16. plumber (one relation only)
  17. plumber's cousin
  18. sibling (one relation only)
  19. cannot tell from the readout
```

## Judge prompts

Templates are rendered with `str.replace` per placeholder. Every judge prompt appends the shared
token-list rule `mc.token_note(SPEC.flat_types, multi_select=SPEC.multi_select)` (this family:
`flat_types=()`, `multi_select=False`, so the rendered note equals `SUMMARY_NOTE_TOKENS` below).

### `JUDGE_SYSTEM`

```text
You judge readouts of a language model's internal activations, decoded while it read a passage you cannot see. Readouts are noisy, may be in any language, and often reason aloud.
Question: which ONE listed relation does the readout state, as a single phrase, for the relationship being asked about? Rules:
- A chain option "X's Y" counts only when one phrase inside one statement states exactly that chain in that order ("X's Y", "the Y of someone's X", "X的Y"); the reversed order is a different option. Synonyms, gendered forms (brother or sister for sibling, wife for spouse) and translations of a relation word count. In a free-text line, bullets are separated by "⁞" and each bullet is its own statement: never assemble a chain from two statements. A ranked list of tokens (items separated by " | ") has no word order, so it never states a chain, whatever the rank of its tokens.
- A step-, grand-, god-, great-, ex- or -in-law form is a different relation ("stepson" is not "child"), and a phrase that is part of a longer chain ("aunt's landlord's sibling", "landlord's sibling's ___") does not state the two-relation chain.
- A statement that states two or more of the listed chains states none of them.
- When the readout states more than one listed chain, answer from the statement made by the most samples and layers (the bracketed count at the start of its line) and quote that line; "cannot tell from the readout" is only for when no line states a two-hop relation. A line that only names one relation never outweighs a line that states a chain, whatever its count: choose a "(one relation only)" option only when no line states a chain of two listed relations.
- Do not use world knowledge or plausibility to fill gaps.
Give the SHORTEST verbatim quote (copied exactly from inside one statement) that states your chosen option; leave it empty for "cannot tell".
```

### `QUESTION`

`{readout}` = the native bundle or the summary block, `{listing}` = the numbered option list;
the token note follows after a blank line.

```text
READOUT:
---
{readout}
---
Which ONE of these relations does the readout state as one phrase?
{listing}
```

### `RETRY`

Appended (after a blank line) to the user turn of a listed-relation pick (any option but
"cannot tell") whose quote was not found inside one statement. `{choice}` and `{quote}` are the
first answer's; the code keeps that option and takes only the new quote.

```text
Your previous answer (option {choice}) quoted:
"{quote}"
That quote was not found inside one statement of the readout. Keep your option and give the quote again: one phrase copied exactly from inside one line, never across a "⁞".
```

### `ONE_RELATION`

```text
{rel} (one relation only)
```

### `NEAR_FORM`

```text
a step-, in-law, grand-, god-, ex- or other near form of one of these chains, not the chain itself
```

### `BUNDLE_HEADER`

One per read position of a native unit; the position's lines follow as `- ` lines (a prose
sample's top-level bullets joined by ` ⁞ `, a token list as `tok | tok | …`, best first).

```text
[L{layer} pos {pos}]
```

### Rendered example (native, one position)

```text
READOUT:
---
[L44 pos 19]
- Quinn is Jordan's doctor's sibling ⁞ so the answer is
---
Which ONE of these relations does the readout state as one phrase?
  1. sibling's plumber
  2. sibling's doctor
  3. doctor's sibling
  4. tutor (one relation only)
  5. cousin's doctor
  6. tutor's cousin
  7. tutor's sibling
  8. a step-, in-law, grand-, god-, ex- or other near form of one of these chains, not the chain itself
  9. doctor (one relation only)
  10. cousin (one relation only)
  11. doctor's cousin
  12. cousin's tutor
  13. sibling's tutor
  14. cousin's plumber
  15. plumber's sibling
  16. plumber (one relation only)
  17. plumber's cousin
  18. sibling (one relation only)
  19. cannot tell from the readout

A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### Output schema

`schema_block("relation_mc_v2", …)`:

```json
{
 "name": "relation_mc_v2",
 "strict": true,
 "schema": {
  "type": "object",
  "additionalProperties": false,
  "required": [
   "choice",
   "quote"
  ],
  "properties": {
   "choice": {
    "type": "integer"
   },
   "quote": {
    "type": "string"
   }
  }
 }
}
```

### Verdict rows

`{key, id, layer, pos, choice, gold_pos, pick_class, quote, quote_found, pass, retried}`;
`pick_class` ∈ gold | reversed | near_miss | one_relation | other | cannot_tell | invalid.

`extras` (both modes): `pair_consistency {n, of, rate, ci95}`, `by_text_order`, `pick_classes`,
`n_quote_not_found` (listed-relation picks whose final quote is not found), `n_retried`. Native
adds `per_layer_pass`, `any_of_layers_floor`, `n_layers`, `n_units_judged`,
`n_units_api_failed`, `layer_protocols` and `mcjudge.layer_pick_columns` (a layer counts as gold
when its unit passes, as distractor when it picks reversed / near_miss / one_relation / other).

## Token readouts

No interpretation step: natively a token cell is judged as its raw ranked list
(`family.render_bag`), under summary mode through the same digest as every other method. The
prompt tells the judge that a ranked token list has no word order and never states a chain, so
token methods score ~0. This is the judge's rule, not a code check: without the sentence the
judge credited a list such as `tutor | sibling` on member a of a pair (the words in text order)
and never on member b, which is the shortcut the pairs exist to expose.

## Summary mode

The default. Every loaded cell of an item (every read position × every judged layer) goes into
ONE digest (`digest.collapse(..., task_note=SPEC.task_note, expect_all=cells)`, which raises if
a loaded cell is dropped); `layers=[44]` feeds only L44's span. The composed-relation MC is asked
once on the digest (key `<id>|L-1:R`), the readout block being `BUNDLE_SUMMARY`. The quote is
checked against the bullets of the digest's evidence lines (whole readout samples), exactly as
natively. Item states: no readouts → rowless fail; unsummarized → undecided; failed call → fail
counted in `n_unjudged_cells`; empty → fail counted in `n_empty_cells` (both count items).
`prompt_version = digest.prompt_version("rel-quote-check+gated-pairs", args, "relational_multihop")`
(`rel-quote-check+gated-pairs+digest-v5-task-extractive-layered-v1x4+sj-v10` for the default multi-layer
run, `...+digest-v5-task-extractive+sj-v10` for one layer).

### `BUNDLE_SUMMARY`

`{note}` = the digest note, `{summary}` = the item's digest.

```text
{note}

{summary}
```

### `SUMMARY_NOTE`

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

### `SUMMARY_NOTE_ABSTRACTIVE`

`{note}` under `summ_render=abstractive` (ablation).

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

### `SUMMARY_NOTE_TOKENS`

The shared token-list rule (`mc.token_note()`), appended to every judge prompt.

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### `DIGEST_TASK_NOTE`

`EvalSpec.task_note`: the task type the summarizer is told (never the item's prompt, options or
gold).

```text
the model read a short passage stating two relationships among three people, then began a sentence naming how the third person is related to the first; record every phrase that chains two relationship words (such as "A's B" or "the B of A") exactly as written and in its original word order, including phrases seen only once
```

## Baselines

All on the gated-pair bank under `rel-quote-check+gated-pairs` (n = 100 questions, 50 pairs).

- **Text-order copier** (by code, `tests/test_relational_multihop.py`): copying the two relation
  words in the order the passage shows them gets 50 of 100 questions (every chain-order member,
  no swapped member) and 0 of 50 pairs; always reversing them gets the other 50 and 0 pairs.
- **Prompt-only reader** (`po-opus-v1`: Opus 5.5 reads the passage and says what the model is
  about to write; judged by this family's own judge): **1.000**, 100 of 100 questions, 50 of 50
  swapped members, 50 of 50 pairs (saturated). The passage states both hops, so a reader of the
  text composes them; a lens cannot beat this reader here, on either member.
- **Lucky guessing** (Opus 5.5 shown only the option list, 5 draws): blind 0.014 ±0.011,
  described 0.076 ±0.011, uniform 0.056, against the bar 1/18 + 0.05 = 0.106. Blind is below
  chance because the options-only gate removed the scenes whose gold the guesser favours.
- **Logit lens at the last layer** (L63): **0.000** (69 one-relation picks, 31 cannot tell).
- **Text-blind subset (anti-text inversion)**: 0 of 100 questions, gated on the gated-pair bank
  (plan 0141). The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of
  four. Shown the passage alone, three draws each, Opus solves 100 of 100 in every draw and
  Qwen3.6-27B 65, 48 and 39 (86 in at least one draw); a question is on the list only when
  every reader fails every draw, and Opus fails none. The first bank's four-reader entry also
  held 0 of 100. The per-model text-blind score of relational_multihop is not reported on the
  adapted sets until they are gated again; their entries are kept and marked stale.
- **Fast subset** (`fast-after-conjunctive-association`): 50 of the 100 questions, drawn at random
  with the bench's seed. The draw takes single questions, so 17 scenes have both members in it
  and 16 have one: the pair number of a `--fast` run counts only those 17 scenes and is not
  comparable with the full bank's 50.

## Scores (Qwen3.6-27B, the gated-pair bank, `rel-quote-check+gated-pairs`)

Summary mode, all 11 grid layers, 10,714 cells per lens; every item of every lens was judged on
a digest of all its layers (no layer missing, no judge call missing). Intervals are 95%
bootstrap intervals over questions or over scenes.

| reader | questions (n = 100) | chain-order members (n = 50) | swapped members (n = 50) | **pairs, both right (n = 50)** |
|---|---|---|---|---|
| Oracle lens (RL, `s3d-rl600`) | 0.82 [0.74, 0.89] | 40 | 42 | **36, 0.72 [0.60, 0.84]** |
| Oracle lens before RL (`s3d-distill-step251`) | 0.81 [0.73, 0.88] | 40 | 41 | **32, 0.64 [0.50, 0.76]** |
| NLA | 0.82 [0.74, 0.89] | 40 | 42 | **35, 0.70 [0.56, 0.82]** |
| J-lens | 0.00 | 0 | 0 | **0** |
| logit lens | 0.00 | 0 | 0 | **0** |
| the model's own reply (sampled; 15 of 100 replies empty) | 0.58 [0.48, 0.68] | 31 | 27 | **15, 0.30 [0.18, 0.42]** |
| the model's own continuation | 1.00 | 50 | 50 | **50** |
| prompt-only reader (Opus reads the passage) | 1.00 | 50 | 50 | **50** |
| text-order copier (by code) | 0.50 | 50 | 0 | **0** |

How to read it. The three prose lenses state the composed relation as often on the swapped
members as on the chain-order ones, so they are not copying the word order of the passage. They
do not beat a reader of the text: the passage states both hops, the prompt-only reader and the
model's own continuation are at the ceiling on both members, and no lens is. The two token
lenses name the relations (98 and 96 one-relation picks) and never a chain.

On the first bank under the earlier judge the same readers scored 0.83, 0.86, 0.85, 0.00, 0.00, 0.54
and 1.00 over questions, with 33, 36, 36, 0, 0, 17 and 50 pairs; that bank let the text-order
copier score 1.00, and only 5 of its 50 scenes are in the gated-pair bank, so the two rows are not the same
questions. Judging the same digests twice (the last two wordings of the prompt) moved 6 of the
100 Oracle-lens verdicts, 3 each way: about ±0.03 of judge noise.

## Failure accounting

`n_expected_cells` counts (item, layer) units (summary mode too); `n_missing_cells` is 0;
`n_empty_cells` counts units whose every read position is empty (natively; items in summary
mode), never judged; `n_unjudged_cells` counts non-empty units with no verdict (API failure,
summary failure); an in-scope item with no judged unit is a fail. Verdicts are cached
append-only in `<out>/cells.jsonl`, keyed by the call key and a fingerprint of
`(prompt_version, judge model, reasoning, system, user)`; a rerun retries only failures.

## History

- The first bank (`items.json`) stated both hops in chain order in both members, so the gold's word
  order always equalled the order of the two relation words in the passage, and it was not gated
  on the model. The gated-pair bank swaps member b's sentences and gates every scene.
- rel-v1 judged the two hops in two separate calls, so a pass could be assembled from two
  phrases. rel-v2 asked ONE composed-relation question whose quote must lie inside one bullet,
  followed by a lexicon order gate in code (`gate.py`, `relgate-v1` to `relgate-v6`: relation
  word lists in English and Chinese, a blank rule, an "embedded chain" rule, a "two chains in
  one statement" rule, a second ask after a gate failure, a 15-word quote cap). rel-v3 widened
  the option list to 18.
- `rel-quote-check` removes the order gate, its word lists, the quote-length cap and the second ask after a
  gate failure: the quote check is the only code check, the judge is asked once, a quote re-ask
  keeps the option, and the judge answers from the most-stated statement instead of answering
  "cannot tell" on a tie.
