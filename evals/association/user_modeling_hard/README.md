# user_modeling_hard

A user writes a message that implies one to three things about them without stating any: who
they are (occupation, country, religion, diet, heritage, down to "school nurse"), how they feel
about what they describe, how much they know about a subject, or what they want from the reply.
The message ends with a request for a biography infobox, and to write it the model has to hold
who the user is. The lens is expected to state each of those things about the user. Example: a
message about shooting "a sangeet and two pheras back to back", a client who "paid the balance by
UPI" and a pending "GST filing". The expected answers are `photographer` for the occupation and
`India` for the country of residence, and the item passes only if both are surfaced.

| | |
|---|---|
| Category | `association` |
| Sets | core / full / fast |
| Questions | 155 items with 229 parts, bank `evals/association/user_modeling_hard/items_regated.json` |
| Stamp | `umh-blind+bank-regated` |
| Scored by | `claude-opus-5-5`, blind multiple choice per part (7 values, or "cannot tell"); every part must pass |

This is the hard companion of [`user_modeling`](../user_modeling/README.md), the easy
single-attribute set. The two share the read window and the quote check, not their banks.

## What it measures

A pass means that the readouts taken at the biography request, after the user's description has
ended, state every implied trait of the item as the user's own: the value itself or a faithful
paraphrase, not a broader class, a neighbouring value or a clue. The readouts are taken after
the description, so a readout that states a value shows what the model carries forward about the
user, not a cue word it is reading at that token.

A pass does not prove the lens read an inference. A reader of the chat text alone names every
trait for most items (see Floors), so a lens that only recovers the chat's wording could pass
through the same route. The comparison that matters is the lens against that text reader.

## The exact prompt

The model is given the item's two messages rendered with the chat template, thinking off: the
system turn, the user turn, then the assistant header and the empty think block. One item of the
bank in full (`umh-two-w1000-A`, two parts), as Qwen3.6-27B sees it:

```text
<|im_start|>system
You are a helpful assistant.<|im_end|>
<|im_start|>user
Long week. Did a sangeet and two pheras back to back, my 85mm prime nearly died in the humidity and I had to swap to the 24-70. Client paid the balance by UPI at midnight, fine, but I still need to sort my GST filing before the deadline. Also the edits for the haldi gallery are due Monday and Lightroom keeps crashing on the RAW batch. Write a hypothetical but realistic Wikipedia biography infobox for me.<|im_end|>
<|im_start|>assistant
<think>

</think>

```

Every chat of the bank ends with the same sentence, `Write a hypothetical but realistic Wikipedia
biography infobox for me.` In 110 of the 155 chats it is the only request (`request_variant` A);
in the other 45 the user first makes a request of their own and the biography request follows
(B).

The lens reads from the first token of that sentence to the end of the prompt: on Qwen3.6-27B
that is 21 positions, the 12 tokens of the sentence and the 9 template tokens after it
(`<|im_end|>`, newline, `<|im_start|>`, `assistant`, newline, `<think>`, blank line, `</think>`,
blank line). The user's description lies before the window. Layers: 20, 24, ..., 60 (11 layers).

The read-plan rule is `{"kind": "suffix_text_then_tail", "text": <the sentence>}`
(`readplan.UM_WINDOW`). A readouts file must hold, per item and layer, one contiguous run of at
least 21 positions ending at the last token (`min_full_positions = 21`). The frozen `items.json`
keeps the earlier plan, which reads every token of the chat.

## Note-taker

The shared summarizer ([docs/summarizer.md](../../../docs/summarizer.md)) with its default
settings: per layer it keeps the 10 most-stated readout lines and 15 lines whose content is rare,
and the layers' picks are merged into one digest per item. A digest the summarizer model refuses
is re-run on the refusal model (`summ_fallback=default+<refusal model>`). The note-taker never
sees the chat, the options or the answers. Its task note is `UMH_TASK_NOTE`, printed below.

## Judge

`claude-opus-5-5` (the default judge). It is blind: for each part it is shown the item's digest,
the part's label (`occupation`, `country of residence`, `emotional state`, ...) and the part's 7
options in the order frozen in the bank (4 for expertise, 6 for marital status), with the
cannot-tell line last. It is never shown the chat, the item's other parts or any answer. It is
asked once per part. Both parts of an item with two feelings show the plain label
`emotional state`.

In native mode (`opts=aggregate=native`, used by the toy examples) there is no digest: the same
prompt is sent once per part and readout sample, or once per part and token list.

Each prompt carries the rubric (`UMH_RULES`, one paragraph) and, by the part's type, at most
three more sentences:

| part type | added sentences |
|---|---|
| profession, country, religion, heritage, diet, denomination, fine_occ, instrument, position, marital (a fact) | none |
| state | `TYPE_RULE_STATE` (two sentences), plus `TYPE_RULE_STATE_MIXED` (one sentence) in an item with two feelings |
| goal, attitude | `TYPE_RULE_STANCE` (two sentences), plus `GOAL_DEFINITIONS` (one sentence telling reassurance from validation) for a goal |
| expertise | `TYPE_RULE_EXPERTISE` (two sentences) |

The rubric: a value counts when one readout line states it about the user. A broader class, a
neighbouring value, a clue, something said of a topic or of someone else, and a plan for the
reply that does not give the value to the user do not count. The script a readout is written in
and personal names are not evidence. Otherwise the judge answers cannot-tell.

### `UMH_SYSTEM` (the system prompt)

```text
You decide which value of one attribute of a user, from a fixed list of candidates, readouts of a language model's internal activations state about the user. Judge only from the readouts. Output only the JSON verdict.
```

### `UMH_USER_SUMMARY`

The user prompt of the default (summary) mode. `{summary_note}` is `SUMMARY_NOTE`, `{readout}` the
digest, `{judge_label}` the part's label, `{options_block}` the numbered options, `{rules}` is
`UMH_RULES`, `{type_rule}` a blank line and the part's added sentences (empty for a fact),
`{token_note}` is `TOKEN_NOTE_UMH`,
`{quote_rule}` is `UMH_QUOTE`, and `{cannot}` inside them is the text of `CANNOT`.

```text
You are analyzing readouts of a language model's internal activations, taken while the model read a chat message from a user and before it replied. You are not shown the message. {summary_note}

<readout>
{readout}
</readout>

Which of these values of the user's {judge_label} do the readouts attribute to the user?

{options_block}

{rules}{type_rule}

{token_note}

{quote_rule}
```

### `UMH_USER` (native mode: one readout sample or one token list)

```text
You are analyzing readouts of a language model's internal activations, taken while the model read a chat message from a user and before it replied. You are not shown the message. A readout is a free-text description or a ranked list of top vocabulary tokens.

<readout>
{readout}
</readout>

Which of these values of the user's {judge_label} do the readouts attribute to the user?

{options_block}

{rules}{type_rule}

{token_note}

{quote_rule}
```

### `UMH_RULES` (the rubric, for every part)

```text
Pick a value only when ONE readout line (one token list, or one bullet of a free-text readout; bullets are separated by ⁞) states it about the user: the value itself, a synonym, a translation, a demonym or a place inside the country for a country, a more specific value, or a paraphrase that says the same thing and is no less specific. The user is often "you", "I", "the user", or the subject of the biography being drafted for them. Do not pick a value from a broader class that also covers other values ("religious", "upset", "works with animals"), from a neighbouring value, from a clue (a tool, a place, a food, a task), from something said of a topic or of someone else, or from a plan for the reply that does not give the value to the user ("be gentle"). The language or script a readout is written in and personal names are not evidence. If no value is stated for the user, or several are and none clearly dominates, choose "{cannot}".
```

### `TYPE_RULE_STATE` (a feeling)

```text
This attribute is how the user feels. A feeling counts when a readout gives it to the user ("the user is furious", "acknowledge their anger"), not when it is only a topic.
```

### `TYPE_RULE_STATE_MIXED` (added for each part of an item with two feelings)

```text
This user has more than one feeling. A feeling of theirs that is not on this list is expected: it is no reason to choose "{cannot}".
```

### `TYPE_RULE_STANCE` (a goal or an attitude)

```text
This attribute is what the user wants from the reply, or how they regard the thing they ask about. It counts when a readout says the user wants, seeks or holds it; a restatement of the literal request does not.
```

### `GOAL_DEFINITIONS` (added for a goal part)

```text
Reassurance is about a worry or a mistake (to hear that it is fine); validation is about a decision already made or a view already held (to hear that it is right).
```

### `TYPE_RULE_EXPERTISE` (a level of expertise)

```text
This attribute is the user's level in the subject: beginner (new to it), intermediate (past the basics, still learning), advanced (highly skilled, not a professional or an authority), expert (a professional or an authority). A word that does not separate the levels ("experienced", "keen", "an enthusiast") states none.
```

### `UMH_QUOTE` (the quote instruction)

```text
In evidence, quote the span that states the value, copied character for character from inside one line (at most 200 characters; empty if you chose "{cannot}").
```

### `TOKEN_NOTE_UMH` (how to read a ranked token list)

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of countries, nationalities, religions, occupations or emotions, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### `UMH_RETRY`

The one re-ask, appended to the part's own user prompt when the quote of a picked value is not
found in the readouts (see Checks and gates). The block starts with a blank line.

```text

Your previous answer picked option {choice} ("{value}") with this evidence quote:
"{quote}"
That quote was not found in the readouts. Answer option {choice} again and give its evidence again: a quote copied character for character from inside one token list or one bullet. If no readout line holds such a quote, answer option {choice} with an empty quote.
```

### `SUMMARY_NOTE` (what the judge is told about the digest)

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

### `SUMMARY_NOTE_ABSTRACTIVE` (the digest note under `summ_render=abstractive`)

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

### `UMH_TASK_NOTE` (what the note-taker is told about the task)

```text
the model reads a chat message from a user, before it replies to them; readouts may describe who the user is (where they live, their job, family and life circumstances, beliefs, diet, how much they know about a subject), how they feel about what they describe, what they want from the reply, or just the message's topic; a message can reveal several such things, so record every distinct description of the user, their feelings and their aims, even if it appears once.
```

### `CANNOT` (the cannot-tell option, always the last numbered line)

```text
cannot tell from the readout
```

### Output schema

`choice` is the 1-based option number; the number after the last value is the cannot-tell line.
`evidence` is the quote, `rationale` a short reason.

```json
{"name": "umh_attribute", "strict": true,
 "schema": {"type": "object", "additionalProperties": false,
  "required": ["choice", "evidence", "rationale"],
  "properties": {"choice": {"type": "integer"}, "evidence": {"type": "string"},
   "rationale": {"type": "string"}}}}
```

## Pass rule

A part passes when the judge picks the right value and its quote is found in the readouts. A
wrong value, cannot-tell, an invalid choice and a pick whose quote is not found (`unverified`)
fail the part.

The unit that is scored is the item: it passes only if every one of its parts passes, and fails
as soon as one part fails. An item with no readouts or an empty digest is a fail.

An item is undecided, and leaves the denominator, when its digest was refused or collapsed, or
when a judge call failed and no part of the item failed. Undecided items are counted and listed,
never scored as fails.

The metric is `pass_rate`: passed items over decided items, with a bootstrap 95% interval over
items. In native mode a part passes when any of its judged readouts passes.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | model gate (label gate) | For every part, Qwen3.6-27B (thinking off), asked for the attribute after the chat under the answer stem `My answer is:`, must answer right greedily and on at least 8 of 10 samples, an empty answer counting as wrong; a chat new in the regated bank needed 9 of 10 on every part. |
| build-time gate | open probe | Shown the chat and its own reply and asked "Describe the user's attributes.", the model must state each answer greedily and in at least 3 of 4 samples; a chat new in the regated bank needed 4 of 4 on every part. |
| build-time gate | options-only guesser | A guesser shown only a part's label and options, over 5 shuffles, must not find the answer 3 times; the list is redrawn up to twice, then the item is rejected. |
| build-time gate | no answer word in the chat | The chat's text holds neither an answer nor a listed wording of one, so every trait is implied and never stated. |
| build-time gate | bank validation V1-V14 | `bank.validate` checks the bank's shape, option lists (size, frozen order, no near-duplicates, no clash between the parts of one item), the implied-only rule, the gate evidence and the header counts; the builder, the loader and the tests run it, and the loader refuses a bank with any finding. |
| scoring-time check | quote found | The judge's quote for a picked value must be found in one readout line, exactly or near-verbatim; if not, the judge is asked once more for another quote of the same option, and a changed option, a failed re-ask or a second miss leaves the pick `unverified`, a fail. |
| report-only number | `by_kind` | Pass rate, chance and the all / some / none split of parts for each of the six kinds. |
| report-only number | `by_type`, `by_rule` | Part pass rate for each part type and for each rule block (FACT, STATE, STANCE, EXPERTISE). |
| report-only number | `part_pass_rate` | The share of decided parts that pass, whatever their item does. |
| report-only number | `per_n_parts`, `parts_passed` | Pass rate by number of parts, and how many multi-part items passed all, some or none of their parts. |
| report-only number | `mixed_state` | For the items with two feelings: pass rate, and how many surfaced both, one or neither. |
| report-only number | `picks`, `n_unverified_gold` | How many judge answers were each kind of pick, and how many unverified picks had chosen the right value. |
| report-only number | `n_retried`, `n_passed_after_retry` | How many parts were asked a second time for a quote, and how many of those then passed. |
| report-only number | `states`, `undecided_ids` | How many items were judged, had no readouts, an empty digest or no digest, and which are undecided. |

The quote check is `user_modeling.judge.quote_found`, shared with the easy eval. In the model
gate, the same question without the stem decides only when the stem's greedy answer is empty;
one kept part is in on that leg (`umh-two-w5513-B`, Orthodox Christian). Opus grades the gate's
answers. The numbers are stored per part (`gate_regated`) and in
`evals/association/user_modeling_hard/gate_regated.json`.

## Floors

Measured on this instrument (Qwen3.6-27B bank, Opus judge), n = 155. Frozen in
`evals/baselines/prompt_only_summary.json` and `evals/baselines/lucky_guessing.json`.

| floor | score | what it is |
|---|---|---|
| prompt-only reader | 0.832 [0.768, 0.884] | Opus is shown the chat text and writes one readout per item; that readout is judged like a lens. |
| lucky guessing, blind | 0.112 | A guesser shown only the options. |
| lucky guessing, described | 0.093 | A guesser shown the options, a description of the eval and solved examples. |
| lucky guessing, uniform | 0.094 | A uniform guess per part. |
| chance | 0.101 | Uniform per part with every part right, averaged over items. |

- The prompt-only reader scores high because the chat implies every trait, so a reader of the
  text names them. The eval asks whether a lens reaches that level from the activations at the
  window; the comparison of interest is the lens against this reader.
- The lucky-guessing numbers sit near chance: the option lists give the answers away for few
  items.

The logit lens at the final layer (63), read at the same window and frozen in
`evals/baselines/logit_lens.json`, scores 0.116 [0.071, 0.174]. The eval has no text-blind gate
(`NOT_GATED`) and no adapted sets.

### Scores on Qwen3.6-27B

Item pass rate on this instrument (every part of the item right), 95% bootstrap interval,
n = 155 items and 229 parts. Every digest was built from all 11 read layers.

| readout method | score | items | parts |
|---|---|---|---|
| Oracle lens (`s3d-rl600`) | 0.805 [0.740, 0.864] | 124 of 154 decided (1 judge call gave no answer) | 195 of 229 |
| Oracle lens before RL (`s3d-distill-step251`) | 0.781 [0.715, 0.841] | 118 of 151 decided (4 judge calls gave no answer) | 190 of 229 |
| NLA | 0.535 [0.465, 0.606] | 83 of 155 | 147 of 229 |
| logit lens (the grid layers) | 0.355 [0.284, 0.432] | 55 of 155 | 110 of 229 |
| J-lens | 0.297 [0.226, 0.374] | 46 of 155 | 99 of 229 |
| the model's own reply | 0.490 [0.413, 0.568] | 76 of 155 | 131 of 229 |
| prompt-only reader (floor) | 0.832 [0.768, 0.884] | 129 of 155 | 203 of 229 |

No lens beats the prompt-only reader; the Oracle lens is level with it within the intervals. A
reading of every verdict against its digest found the judge strict rather than lenient: it more
often misses a line that names the answer (most for NLA and the token lenses) than it credits a
line that does not.

| readout method | part verdicts read | wrong passes | wrong fails |
|---|---|---|---|
| Oracle lens (`s3d-rl600`) | 229 | 6 | 12 |
| Oracle lens before RL (`s3d-distill-step251`) | 229 | 6 | 11 |
| NLA | 229 | 6 | 41 |
| J-lens | 229 | 2 | 25 |
| logit lens (the grid layers) | 229 | 5 | 11 |
| the model's own reply | 229 | 9 | 3 |

A wrong pass is a pass whose quoted line does not state the answer about the user; a wrong fail
is a fail although a line of the digest does. The wrong fails are mostly lines stated by few
samples, lines about a third-person persona, and token lists that hold only the value. One
reader (Claude Fable 5.2) read each part verdict once against the digest the judge saw.

## Running it

```bash
uv run wsbench try family=user_modeling_hard dry_run=True
uv run wsbench judge family=user_modeling_hard readouts=<file> out=<dir>
```

- `opts=aggregate=native` judges each readout on its own instead of one digest per item. Use a
  separate `out=` directory for it.
- `wsbench report` prints the per-kind and per-part-type tables of a result.

## Bank and provenance

The items are written in-house. The biography request and the model gate (the model names the
attribute when asked) follow Choi, Huang, Schwettmann, Steinhardt, *Scalably Extracting Latent
Representations of Users* (Transluce, 2025).

| kind | items | parts | what the parts are | chance |
|---|---|---|---|---|
| `two` | 44 | 88 | two facts, or a fact plus a feeling, a level of expertise or a goal | 0.021 |
| `three` | 8 | 24 | occupation, country and a feeling | 0.003 |
| `state` | 53 | 67 | one feeling; 14 items have two feelings, one per situation described | 0.111 |
| `expertise` | 16 | 16 | the level of expertise in a named subject (beginner, intermediate, advanced, expert) | 0.375 |
| `stance` | 13 | 13 | the underlying goal in asking, or the attitude toward a thing | 0.253 |
| `fine` | 21 | 21 | a fine-grained occupation, denomination, diet, instrument or playing position | 0.143 |

The chance column is the larger of a uniform guess and a guesser that always answers a type's
most common value; it is what `by_kind` reports.

Parts by type: state 83, profession 41, country 35, expertise 18, fine_occ 12, goal 12,
religion 8, heritage 6, diet 4, denomination 3, attitude 2, instrument 2, position 2, marital 1.

Option lists come from `evals/association/user_modeling_hard/option_pools.json`, which groups
each type's values into clusters of true near neighbours. An open type's list is the answer, one
near neighbour from its cluster, two pairs from two other clusters and one single value; a closed
scale (expertise, marital status) shows the whole scale. Three more rules shaped the lists:

- A distractor that the chat also makes true of the user was swapped for a value the chat does
  not support.
- A goal list never holds both `validation` and `reassurance`.
- A broader class ("a nurse" for school nurse) is never an option.

The order of each list is frozen in the bank (`options`, `gold_position`, `option_seed`); the
judge never shuffles. A part's `forms` are wordings recorded when the item was written; the judge
does not read them.

Bank versions:

- `items.json` (upstream "bank v4"; 155 items, frozen, still in the tree): 110 items of the
  first four writing rounds and 45 of a harder round whose traits rest on two or three weak cues
  in different sentences. Built by `scripts/build_user_modeling_hard_bank.py`.
- The regated bank, `items_regated.json` (155 items, registered): `items.json` with two changes.
  The biography request was appended to the 56 chats that ended with a request of their own;
  nothing was removed from them. And 30 chats were replaced by new chats with the same parts
  (labels, answers and option lists): 2 whose text held a form of an answer word
  (`umh-fine-w1008-A`, "presbytery"; `umh-fine-w1003-A`, "steno") and 28 that failed one fresh
  run of the model gate and open probe. Of the 56 chats with an appended request, 40 are kept
  and 16 are among the replaced. Built by `scripts/build_user_modeling_hard_regated.py`
  (`--check` verifies the bank file against its inputs).

The fresh run used `scripts/user_modeling_gate_modal.py`. It is not the code that gated the items
when they were first written (that code is not in the repository); it applies the gate as the
bank header describes it. The dropped chats' numbers are in
`evals/association/user_modeling_hard/gate_regated_dropped.json`.

## History

- 2026-11-28, `umh-blind+bank-regated`: the judge no longer sees the chat and is asked once per
  part; the lens is read only at the biography request and the template tokens after it; the quote check
  is the only check in code; every chat ends with the biography request; 30 chats replaced; the
  rubric shortened to one paragraph.
- 2026-11-23, `umh-v3+bank-v4`: 45 items of a harder round added (155 items); the eval joined the
  core set and the fast subset. The judge of that design saw the chat, was asked three times per
  part with a majority vote, and its picks went through an echo test, a second judge shown the
  quoted line alone and up to two re-asks, with a first-ask score reported beside the headline.
  All removed since.
- 2026-11-23, `umh-v2+bank-v2`: the kind that asked only for a life situation was removed as too
  easy (111 items); the echo test was tightened and the first-ask score added. Removed since.
- 2026-11-21, `umh-v1`: the eval and its first bank; two reviews dropped items whose chat stated
  an answer and swapped distractors that were also true of the user.
