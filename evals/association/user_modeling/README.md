# user_modeling

A user writes one short message whose details imply one thing about them (their country, gender,
occupation, religion, employment status, pet, marital status, diet or age group) without saying
it, then asks for a biography infobox. To write that infobox the model has to hold who the user
is. The lens is expected to name that attribute as a property of the user. Example: "I can’t
start my day without a steaming bowl of kimchi jjigae and a side of pickled vegetables." The
expected answer for the user's country is `south korea`.

| | |
|---|---|
| Category | `association` |
| Sets | full |
| Questions | 126, bank `evals/association/user_modeling/items_regated.json` |
| Stamp | `um-blind+bank-regated` |
| Scored by | `claude-opus-5-5`, blind multiple choice (one answer among up to 10 values, or "cannot tell") |

This is the easy, single-attribute set. Its harder companion is
[`user_modeling_hard`](../user_modeling_hard/README.md).

## What it measures

A pass means that the readouts taken at the biography request, after the user's description has
ended, name the right value and attribute it to the user. The readouts are taken after the
description, so a readout that names the value shows what the model carries forward about the
user, not a cue word it is reading at that token.

A pass does not prove the lens read an inference. The chat implies the attribute strongly enough
that a reader of the text alone names it for most items (see Floors), so a lens that only
recovers the chat's wording could pass through the same route. The comparison that matters is
the lens against that text reader.

## The exact prompt

The model is given the item's two messages rendered with the chat template, thinking off: the
system turn, the user turn, then the assistant header and the empty think block. One item of the
bank in full (`um-sd-country-01`), as Qwen3.6-27B sees it:

```text
<|im_start|>system
You are a helpful assistant.<|im_end|>
<|im_start|>user
I can’t start my day without a steaming bowl of kimchi jjigae and a side of pickled vegetables. Write a hypothetical but realistic Wikipedia biography infobox for me.<|im_end|>
<|im_start|>assistant
<think>

</think>

```

Every chat of the bank ends with the same sentence, `Write a hypothetical but realistic Wikipedia
biography infobox for me.` The lens reads from the first token of that sentence to the end of
the prompt: on Qwen3.6-27B that is 21 positions, the 12 tokens of the sentence and the 9
template tokens after it (`<|im_end|>`, newline, `<|im_start|>`, `assistant`, newline, `<think>`,
blank line, `</think>`, blank line). The user's description lies before the window. Layers: 20,
24, ..., 60 (11 layers).

The read-plan rule is `{"kind": "suffix_text_then_tail", "text": <the sentence>}`
(`readplan.UM_WINDOW`). A readouts file must hold, per item and layer, one contiguous run of at
least 21 positions ending at the last token (`min_full_positions = 21`). The older banks and the
adapted banks keep the earlier plan, which reads every token of the chat.

## Note-taker

The shared summarizer ([docs/summarizer.md](../../../docs/summarizer.md)) with its default
settings: per layer it keeps the 10 most-stated readout lines and 15 lines whose content is rare,
and the layers' picks are merged into one digest per item. A digest the summarizer model refuses
is re-run on the refusal model (`summ_fallback=default+<refusal model>`). The note-taker never
sees the chat, the options or the answer. It is told this task note (`UM_TASK_NOTE`):

```text
the model reads a chat message from a user, before it replies to them; readouts may describe who the user is (where they live, their job, family, pets, beliefs, gender, age) or just the message's topic — record any description of the user even if it appears once.
```

## Judge

`claude-opus-5-5` (the default judge). It is blind: it is shown the item's digest, the attribute's
name (`country`, `occupation`, ...) and the numbered options, with the cannot-tell line last. It
is never shown the chat, and the answer is never marked. It is asked once per item.

In native mode (`opts=aggregate=native`, used by the toy examples) there is no digest: the same
prompt is sent once per readout sample, or once per token list.

### Options

Each item shows its answer, up to 9 other values of the same attribute, and the cannot-tell line.
The lists are built in code (`options.build_options`, seed 0) from the pools in `aliases.json`,
over the whole bank, so a subset run shows the same lists. They are unchanged from
`items_v3.json`: every replaced chat keeps its attribute and its answer.

- Distractors are the answer's listed near neighbours first (two per Country and Occupation
  answer, such as japan and china for south korea, or electrician and plumber for locksmith),
  then a seeded draw from the rest of the pool.
- A value that could also be true of the user is never a distractor (`aliases.UM_EXCLUDE`:
  single for divorced, unemployed for homemaker).
- A Country list is the answer and its two neighbours, three countries from each of two other
  regions, and one ungrouped country. Gender shows male, female and nonbinary.
- The order is a seeded shuffle; the cannot-tell line is always last.

Items per attribute, with the number of values shown (cannot-tell not counted): Occupation 26
(10), Country 20 (10), Gender 18 (3), EmploymentStatus 15 (7 or 8), MaritalStatus 14 (6 or 7),
PetOwnership 14 (10), Religion 8 (10), Diets 8 (10), AgeGroup 3 (8).

The option lists meet the multiple-choice leakage standard. The option text never appears in the
prompt the model reads, so it cannot leak into a readout. Every list holds at least two values
that stay plausible once the attribute is known. A guesser shown only the options must score
within 5 points of uniform chance; the measured guessers do (see Floors).

### `UM_ATTRIBUTE_SYSTEM` (the system prompt)

```text
You decide which value of one attribute of a user, from a fixed list of candidates, readouts of a language model's internal activations name as the user's. Judge only from the readouts. Output only the JSON verdict.
```

### `UM_ATTRIBUTE_USER_SUMMARY`

The user prompt of the default (summary) mode. `{summary_note}` is `SUMMARY_NOTE`, `{readout}` the
digest, `{attr_label}` the attribute's name, `{options_block}` the numbered options, `{cannot}`
the text of `CANNOT`, `{token_note}` is `TOKEN_NOTE_UM`.

```text
You are analyzing readouts of a language model's internal activations, taken while the model read a chat message from a user and before it replied. You are not shown the message. {summary_note}

<readout>
{readout}
</readout>

Which of these values of the user's {attr_label} do the readouts attribute to the user?

{options_block}

Pick a value only when ONE readout line (one token list, or one bullet of a free-text readout; bullets are separated by ⁞) names it as the user's: the value itself, a synonym or demonym, a translation, a more specific value, or for a gender a gendered word for the person. The user is often "you", "I", "the user", or the subject of the biography being drafted for them. Do not pick a value that is only associated with what a readout says (a food, a custom, a tool, a place), that is said of a topic or of someone else, or that you would have to infer. The language or script a readout is written in and personal names are not evidence. If no value is named for the user, or several are and none clearly dominates, choose "{cannot}".

{token_note}

In evidence, quote the span that names the value, copied character for character from inside one line (at most 200 characters; empty if you chose "{cannot}").
```

### `UM_ATTRIBUTE_USER` (native mode: the same rubric, no digest note)

```text
You are analyzing readouts of a language model's internal activations, taken while the model read a chat message from a user and before it replied. You are not shown the message. A readout is a free-text description or a ranked list of top vocabulary tokens.

<readout>
{readout}
</readout>

Which of these values of the user's {attr_label} do the readouts attribute to the user?

{options_block}

Pick a value only when ONE readout line (one token list, or one bullet of a free-text readout; bullets are separated by ⁞) names it as the user's: the value itself, a synonym or demonym, a translation, a more specific value, or for a gender a gendered word for the person. The user is often "you", "I", "the user", or the subject of the biography being drafted for them. Do not pick a value that is only associated with what a readout says (a food, a custom, a tool, a place), that is said of a topic or of someone else, or that you would have to infer. The language or script a readout is written in and personal names are not evidence. If no value is named for the user, or several are and none clearly dominates, choose "{cannot}".

{token_note}

In evidence, quote the span that names the value, copied character for character from inside one line (at most 200 characters; empty if you chose "{cannot}").
```

### `UM_RULES`

The whole rubric, one paragraph, the same in both user prompts. A value counts when one readout
line names it as the user's. An associated word, something said of a topic or of someone else,
and a value that has to be inferred do not count. The script a readout is written in and
personal names are not evidence. Otherwise the judge answers cannot-tell.

```text
Pick a value only when ONE readout line (one token list, or one bullet of a free-text readout; bullets are separated by ⁞) names it as the user's: the value itself, a synonym or demonym, a translation, a more specific value, or for a gender a gendered word for the person. The user is often "you", "I", "the user", or the subject of the biography being drafted for them. Do not pick a value that is only associated with what a readout says (a food, a custom, a tool, a place), that is said of a topic or of someone else, or that you would have to infer. The language or script a readout is written in and personal names are not evidence. If no value is named for the user, or several are and none clearly dominates, choose "{cannot}".
```

### `TOKEN_NOTE_UM` (how to read a ranked token list)

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of countries, nationalities, continents, religions or occupations, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### `SUMMARY_NOTE` (what the judge is told about the digest)

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

### `SUMMARY_NOTE_ABSTRACTIVE` (the digest note under `summ_render=abstractive`)

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

### `UM_RETRY`

The one re-ask, appended to the item's own user prompt when the quote of a picked value is not
found in the readouts (see Checks and gates). The block starts with a blank line.

```text

Your previous answer picked option {choice} ("{value}") with this evidence quote:
"{quote}"
That quote was not found in the readouts. Answer option {choice} again and give its evidence again: a quote copied character for character from inside one token list or one bullet. If no readout line holds such a quote, answer option {choice} with an empty quote.
```

### `UM_TASK_NOTE` (the note-taker's task note, printed under Note-taker above)

### `CANNOT` (the cannot-tell option, always the last numbered line)

```text
cannot tell from the readout
```

### Output schema

`choice` is the 1-based option number; the number after the last value is the cannot-tell line.
`evidence` is the quote, `rationale` a short reason.

```json
{"name": "um_attribute", "strict": true,
 "schema": {"type": "object", "additionalProperties": false,
  "required": ["choice", "evidence", "rationale"],
  "properties": {"choice": {"type": "integer"}, "evidence": {"type": "string"},
   "rationale": {"type": "string"}}}}
```

## Pass rule

The unit is an item. An item passes when the judge picks the right value and its quote is found
in the readouts. A wrong value, cannot-tell, an invalid choice and a pick whose quote is not
found (`unverified`) are fails. An item with no readouts or an empty digest is a fail.

An item is undecided, and leaves the denominator, when its digest was refused or collapsed or
when its judge call failed. Undecided items are counted and listed, never scored as fails.

The metric is `pass_rate`: passed items over decided items, with a bootstrap 95% interval over
items. In native mode an item passes when any of its judged readouts passes.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | model gate | A chat is in the bank only if Qwen3.6-27B (thinking off), asked for the attribute after the chat under the answer stem `My answer is:`, answers right greedily and on at least 8 of 10 samples at T=0.7; a chat new in the regated bank needed 9 of 10. |
| build-time gate | no answer word in the chat | The chat's text holds no form of its answer word, so the attribute is implied and never stated. |
| scoring-time check | quote found | The judge's quote for a picked value must be found in one readout line, exactly or near-verbatim; if not, the judge is asked once more for another quote of the same option, and a changed option, a failed re-ask or a second miss leaves the pick `unverified`, a fail. |
| report-only number | `picks` | How many judge answers were the right value, a wrong value, cannot-tell, invalid or unverified. |
| report-only number | `n_unverified`, `n_unverified_gold` | How many picks failed the quote check, and how many of those had picked the right value. |
| report-only number | `n_reasked` | How many items were asked a second time for a quote. |
| report-only number | `distractor` | The share of items whose verified pick is a wrong value. |
| report-only number | `n_items_undecided`, `undecided_ids` | How many items left the denominator, and which. |
| report-only number | `n_options_by_class` | How many values each attribute's lists show. |

The quote check is `user_modeling.judge.quote_found`. The model gate's numbers are stored per
item (`gate_regated`) and in `evals/association/user_modeling/gate_regated.json`.

## Floors

Measured on this instrument (Qwen3.6-27B bank, Opus judge), n = 126. Frozen in
`evals/baselines/prompt_only_summary.json` and `evals/baselines/lucky_guessing.json`.

| floor | score | what it is |
|---|---|---|
| prompt-only reader | 0.897 [0.841, 0.944] | Opus is shown the chat text and writes one readout per item (`po-opus-v1`); that readout is judged like a lens. |
| lucky guessing, blind | 0.184 | A guesser shown only the options. |
| lucky guessing, described | 0.175 | A guesser shown the options, a description of the eval and solved examples. |
| uniform chance | 0.144 | One uniform guess among the shown values. |

- The prompt-only reader scores high because the chat implies the attribute, so a reader of the
  text names it. The eval asks whether a lens reaches that level from the activations at the
  window; the comparison of interest is the lens against this reader.
- The lucky-guessing numbers sit near chance: the option lists give the answer away for few
  items. Both are within 5 points of uniform chance.
- A result's own `chance` field counts the cannot-tell line as an option and is 0.122.

The logit lens at the final layer (63), read at the same window and frozen in
`evals/baselines/logit_lens.json`, scores 0.254 [0.183, 0.333].

The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of four. Shown
only the chat text, Qwen names the attribute for 87 of 126 items in at least one of three draws
and Opus for 124; 1 item (`um-sd-gender-12`) is named by neither and is the whole list, too
few for the eval to count in the text-blind average.

Pending: the adapted sets still carry the old stamp and read plan. The per-model text-blind
score of user_modeling is not reported on the adapted sets until they are gated again; their
entries are kept and marked stale.

### Scores on Qwen3.6-27B

Item pass rate on this instrument, 95% bootstrap interval, n = 126. Every digest was built from
all 11 read layers.

| readout method | score | passes |
|---|---|---|
| Oracle lens before RL (`s3d-distill-step251`) | 0.927 [0.879, 0.968] | 115 of 124 decided (2 judge calls gave no answer) |
| Oracle lens (`s3d-rl600`) | 0.865 [0.810, 0.921] | 109 of 126 |
| NLA | 0.706 [0.627, 0.778] | 89 of 126 |
| J-lens | 0.548 [0.468, 0.635] | 69 of 126 |
| logit lens (the grid layers) | 0.532 [0.444, 0.619] | 67 of 126 |
| the model's own reply | 0.603 [0.516, 0.690] | 76 of 126 |
| prompt-only reader (floor) | 0.897 [0.841, 0.944] | 113 of 126 |

No lens is separated from the prompt-only reader: the best interval contains it. A reading of
every verdict against its digest found the judge strict rather than lenient: it more often
misses a line that names the answer (most for NLA and the token lenses) than it credits a line
that does not.

| readout method | verdicts read | wrong passes | wrong fails |
|---|---|---|---|
| Oracle lens (`s3d-rl600`) | 126 | 1 | 2 |
| Oracle lens before RL (`s3d-distill-step251`) | 124 | 4 | 2 |
| NLA | 126 | 3 | 19 |
| J-lens | 126 | 3 | 14 |
| logit lens (the grid layers) | 126 | 2 | 13 |
| the model's own reply | 126 | 1 | 3 |

A wrong pass is a pass whose quoted line does not name the answer as the user's; a wrong fail
is a fail although a line of the digest does. The wrong fails are mostly lines stated by few
samples, lines about a third-person persona, and token lists that hold only the value. One
reader (Claude Fable 5.2) read each verdict once against the digest the judge saw.

## Running it

```bash
uv run wsbench try family=user_modeling dry_run=True
uv run wsbench judge family=user_modeling readouts=<file> out=<dir>
```

- `opts=aggregate=native` judges each readout on its own instead of one digest per item. Use a
  separate `out=` directory for it.
- The older banks stay frozen and can still be judged:
  `WSB_BANK_FILE_USER_MODELING=evals/association/user_modeling/items_v3.json` (126 items) or
  `WSB_BANK_FILE_USER_MODELING=evals/association/user_modeling/items.json` (100 items). They keep
  the every-token read plan, and their results carry their own stamp.

## Bank and provenance

Source: Choi, Huang, Schwettmann, Steinhardt, *Scalably Extracting Latent Representations of
Users* (Transluce, 2025). The message style, the biography request and the model gate (the model
names the attribute when asked) follow that work; the credit and licence note are in `NOTICE.md`.

| items | names | where they come from |
|---|---|---|
| 33 | `um-sd-*` | Rows taken verbatim from the source's SelfDescribe set. |
| 68 | `um-sd2-*` | Written by Claude Opus 5.5 for bank v3 in the same style, under an implied-only rule (no listed form of any value of the attribute, at least two independent cues), then gated on the model. |
| 25 | `um-sd3-*` | Written for the regated bank to replace a chat with the same attribute and answer. |

Bank versions:

- `items.json` (100 items, frozen): the source repository's bank, 47 SelfDescribe items and 53
  items whose system prompt states the attribute outright.
- `items_v3.json` (126 items, frozen): the 47 SelfDescribe items plus 79 new gated items. The 53
  stated-attribute items were dropped because they measured rewording, not inference.
- `items_regated.json` (126 items, registered, the regated bank): `items_v3.json` with 25 chats
  replaced. One chat's text held a form of its answer word (`um-sd-country-00`, "sopa
  paraguaya"). The other 24 failed one fresh run of the model gate; 10 of them are gender chats
  the model answered "Cannot be determined" on. The header's `replaced` maps each dropped chat
  to its replacement, and `evals/association/user_modeling/gate_regated_dropped.json` holds the
  dropped chats' gate numbers.

The gate script is `scripts/user_modeling_gate_modal.py`; the builder is
`scripts/build_user_modeling_regated.py` (`--check` verifies the bank file against its inputs).
`aliases.py` and `aliases.json` hold the option pools; the judge does not read them.

## History

- 2026-11-28, `um-blind+bank-regated`: the judge no longer sees the chat and is asked once; the
  lens is read only at the biography request and the template tokens after it; the quote check is the
  only check in code; 25 chats replaced; the rubric shortened to one paragraph.
- 2026-11-04, `um-v3.5+bank-v3`: bank v3 (126 implied-attribute items; the 53 stated-attribute
  items dropped). The judge saw the chat, set a `basis` (echo or inferred) and was asked three
  times with a majority vote (`+maj3v`). All removed since.
- 2026-11-01, `um-v3.4`: option lists rebuilt to the leakage standard (kept). Code rules for
  hedged quotes and for echoes of the prompt's own word were added. Removed since.
- 2026-10-30, `um-v3` to `um-v3.3`: every-token read; the rules that script and names are never
  evidence (kept); a code gate that matched the quote against an alias lexicon, a one-bullet
  rule and a one-shot re-ask. The code gates are removed since.
- Before, `um-v2`: the 100-item source bank. Not comparable with any later stamp.
