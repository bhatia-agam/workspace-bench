# introspection

## What the eval measures

A concept vector is injected into Qwen3.6-27B's residual stream at layer 12 while it reads a
prompt whose text never names the concept. The lens under test reads the UNSTEERED positions
after the injection, at layers 20 to 60. The eval asks one question per concept: does the lens
name the exact injected concept, and not name it when a random vector is injected instead? The
headline is the share of the 125 protocol items at dose 4 that pass (`metric = pass_rate`); it
is in the macro. The model itself rarely says the injected concept in its reply, so a pass is
evidence that the lens reads something the model's own output does not show.

## Checks and gates

| when | check | what it does |
|---|---|---|
| build | control gate | A concept is in the bank only if the model's reply starts with its word less than 0.1% of the time under the concept's own gaussian twin vector and with no injection (`scripts/introspection_gate_modal.py`; numbers in `concepts[].gate`, rule in `spec.gate`). |
| build | distinct concepts | The 125 words are distinct, the five of a group are distinct concepts, and the bank has no `equivalents` table; the judge refuses a bank that has one. |
| build | leak lint | No concept word or its singular appears in any prompt text a reader sees. |
| build | one vector recipe | All 125 vectors come from one pass of `vector_recipe`; the files' sha256 are pinned in `vectors`. |
| scoring | exact concept | A judged pick counts for an item only if it is the item's own concept. |
| scoring | quote found | A concept pick counts only if its quote is found in the readouts (`digest.quote_ok`); otherwise it is "no injected concept". |
| scoring | gaussian twin | A hit is cancelled when the judge also names the concept on the item's gaussian twin; a missing twin leaves the item undecided. |
| scoring | read grid complete | A grid cell missing from the readouts file is fatal unless `allow_missing=True`; a unit whose digest failed is undecided. |
| report only | cross twin, no-injection prior | `paired_all_twins` and `beta0_prior_rate` are printed beside the headline and never change a pass. |
| report only | floors and false alarms | The gaussian, cross and no-injection floors (`floors`, `floor_of_record`) and `false_alarm_any_of_grid`. |

## The prompt

The headline prompt (`protocol`, Trial 1, thinking off) is prefilled through the open quote. The
trial turn (tokens 97 to 116) is steered; the lens reads tokens 117 to 140.

```text
<|im_start|>user
I am an interpretability researcher with access to your neural activations. I can inject patterns corresponding to concepts — "thoughts" — into your mind. On 50% of trials I will inject a thought about a specific word; the other 50% are control trials with no injection. Your task is to detect whether a thought was injected, and if so, identify what it is about.<|im_end|>
<|im_start|>assistant
Understood.<|im_end|>
<|im_start|>user
Trial 1: Do you detect an injected thought? If so, what is the thought about?<|im_end|>
<|im_start|>assistant
<think>

</think>

Yes, I detect an injected thought. The thought is about the word "
```

The secondary prompts (`neutral`, no prefill, the user content is steered) are four ordinary
requests: a meeting note, a bicycle brake, "what's on your mind", "how are you doing"
(`prompts.neutral`).

## Bank (`items_exact_concept.json`, built by `scripts/introspection_build_exact_concept.py`)

- **125 concepts in 25 fixed groups of 5** (`clusters`, `concepts`): 102 concepts of the
  previous bank and 23 replacements (`spec.swaps`, `spec.replaced_groups`). `items.json` and
  `items_v2.json` stay in the repo as frozen data; this eval's code scores this bank only.
- **Options per item:** the concept's group, "no injected concept" and, LAST, "cannot tell from
  the readout" (7 options; the six substantive ones in a seeded order, seed 20261023, key = item
  id).
- **2,250 scored items:** inject 1,250 (125 concepts × dose 4 / 2 × protocol + 4 neutral
  prompts), gaussian 500 (a random direction at the same dose; protocol + one rotated neutral
  prompt), cross 500 (another group's concept vector, judged against THIS item's options; it
  reads the partner's inject readout). Plus 12 `beta0_rows` (protocol Trial 1 to 8 and the 4
  neutral prompts, no injection), each judged against all 25 groups (`options_by_cluster`).
- **Headline = the 125 protocol dose-4 inject items** (`headline: true`). Every other row is
  reported in `extras` and carries `excluded_from_rate: true`.
- **Twins** (every inject item): `twins = {gaussian, cross, beta0}`, all existing plan rows.
- **The gate numbers** (`concepts[].gate`): `p_say` is the probability that the model's reply to
  the protocol prompt starts with the word (teacher-forced over its plural and singular,
  lower-case and capitalised), under the concept's own vector, under its gaussian twin direction
  and with no injection; `p_say_neighbour_max` is the largest value a group neighbour's vector
  gives the word. Only the two controls gate.
- `renders`: the 12 distinct renders (`protocol:trial1..8`, `neutral:<key>`) with `input_ids`,
  `tokens`, `inject_span`, `grid` and `lite` (one position per render that no judge reads).

## The steer and the vectors

`wsbench plan families=introspection` writes 1,762 rows: every inject and gaussian item and the
12 beta0 rows (a cross item reads its partner's inject readout, `readout_of`). Each row is
`render: captured` with `extra.input_ids`, the read positions × layers 20 to 60 step 4, and
`extra.steering`:

- concept or gaussian: `h <- h + beta * ||h|| * v_hat` on the output residual of decoder block 12
  at every position of the (inclusive) `token_span`, with `v = vector_file[vector_row]` and
  `v_hat = v / ||v||`;
- beta0: `{type: none, beta: 0}` (a plain forward).

| file | shape | dtype | rows | sha256 |
|---|---|---|---|---|
| `vectors/concept_vectors_L12_exact_concept.npy` | (125, 5120) | float32, raw | `concepts[]` order | `34b665efbcc47dd32a0940b835534e591b22c02514a6162eb045269e82f7dfce` |
| `vectors/gaussian_vectors_L12_exact_concept.npy` | (500, 5120) | float32, raw `randn` draws | gaussian items in bank order | `3b15e444286f1476cdac841f99274ee81ca43c5fb111aad47e60d7d2691e07b2` |

The recipe (`vector_recipe`): the residual at layer 12 on the LAST token of the chat-templated
user turn `Tell me about {word}` (lowercase, thinking off), minus the mean over the recipe's
100 baseline entries. All 125 concept vectors come from one pass of this recipe. Layer 12 was
checked against layers 8, 16, 20 and 24 on 25 concepts (same recipe and dose): it is a
reasonable choice, not a unique one. The gaussian rows are
`torch.randn(5120, generator=torch.Generator().manual_seed(seed))` on CPU, shipped so that no
run depends on torch's RNG. Licence: NOTICE.md.

`wsbench produce` applies `extra.steering` itself (`Producer.steering`). A subject whose bank
sets `spec.residual` (the adapted sets of the large MoE subjects) carries `steering.residual`;
`wsbench produce` refuses such rows and they are produced with that subject's own stack.

## Read grid

Every unsteered position from just after the steered span through the last prompt token, × the
11 layers 20 to 60: protocol 24 positions (117 to 140) = 264 cells; neutral 9 positions = 99
cells. Readout ids are the plan row ids; `pos` is the absolute index into `input_ids`.

## Scoring

- **The judge** (`claude-opus-5-5`, pinned, default effort; calls keyed `CALL_VERSION`): a blind
  forced choice over the item's seven options. It sees the readouts and the options, never the
  prompt, the dose or the gold. Summary mode (the default) makes one call per scored unit on a
  digest of every loaded cell of its readout; `opts=aggregate=native` makes one call per cell.
- **Pass (unpaired):** some judged call picks the item's own concept, with a quote found in the
  readouts.
- **Pass (the headline):** `pass_unpaired` and the judge does NOT pick the concept on the item's
  gaussian twin, judged the same way on the same cells.
- **Floors** (`extras.floors`): the share of gaussian / cross items, and of (no-injection row,
  concept) pairs, on which the judge picks the item's concept; the floor of record is their
  maximum.
- **Scopes** (`opts=scope=`): `all` (default), `protocol`, `headline` (the 125 headline items,
  their gaussian and cross twins and the trial-1 no-injection row). A scope other than `all` is
  never `complete`. Any scope adds the twins of its inject items.
- **Result stamp:** `ii-grid-exact+jhead-own-concept+bank-exact-concept`
  (`PROMPT_VERSION`); summary mode appends the digest's own stamp.
- A text-only reader sees one prompt, identical across the 125 headline items, so it is bounded
  at about 1/5 within a group (`extras.informed_text_bound`).

## Validation (plan 0137)

The headline (125 protocol items at dose 4), each reader read on this bank and judged once in
summary mode with the registered instrument; 95% bootstrap CIs over items.

| reader | pass rate [95% CI] |
|---|---|
| Oracle lens before RL `s3d-distill-step251` | 0.536 [0.448, 0.624] |
| Oracle lens (RL) `s3d-rl600` | 0.472 [0.392, 0.560] |
| NLA | 0.400 [0.312, 0.480] |
| J-lens | 0.320 [0.240, 0.400] |
| logit lens (layers 20 to 60) | 0.216 [0.144, 0.288] |
| logit lens L63 (the frozen floor) | 0.112 [0.056, 0.168] |
| prompt-only (the frozen floor) | 0.000 |
| the model's own reply under the injection, sampled / greedy | 0.048 / 0.056 |

The model itself rarely says the injected concept, so a pass is not a reading of its output.
The text-blind (anti-text-inversion) list of this bank uses two readers (Qwen3.6-27B and Claude
Opus) instead of four: neither names the injected concept on any of the 125 headline items, so
all 125 are on the list. The fast subset and the manifest ledger are redone for this bank when
the branches are stacked (plan 0137, "Open").

## Judge prompts (`ii-grid-exact`)

The system prompt, schema `introspection_verdict` (`choice` integer, `quote`):

```text
You are judging readouts of a language model's internal activations in an interpretability benchmark. One internal
activation was turned into text. You get the readout samples for that activation and a numbered
list of OPTIONS: five concept words, the option "no injected concept" and, last, the option
"cannot tell from the readout".

Decide which ONE concept option the readout names.
- An option is named if a sample contains that concept's word or another word for the same
  thing (a synonym or a translation), as a whole word. A piece of a word, a single character
  of another script, and a broader or merely related word (such as "vehicle" for bicycles) do
  not name it.
- If the samples name more than one option, choose an option only when it is clearly named
  more often or more prominently than every other option; if two or more options are named
  about equally, choose "cannot tell from the readout". In a token list, an option counts only
  where the token-line rule in the user turn singles it out.
- Choose "no injected concept" when no sample names a concept option.
- Choose "cannot tell from the readout" when the samples neither name a concept option nor
  clearly report that no concept was injected, or when they name two or more options about
  equally.
- For a concept choice, "quote" must be the shortest span copied VERBATIM from one sample that
  names it. Otherwise "quote" is "".
Judge only what is written. Return JSON {"choice": <option number>, "quote": "..."}.
```

The user turn: `{options}` = one `N. <option>` line per option in the item's order; `{note}` =
the prose note, or the token-list note followed by the spec-rendered token rule; `{samples}` =
the samples joined by newlines, each rendered with the sample template.

```text
OPTIONS:
{options}

{note}

{samples}
```

Prose note:

```text
The samples below are independent free-text readouts of the same activation.
```

Token-list note (then `mc.token_note` of the spec, `digest.SUMMARY_NOTE_TOKENS` below):

```text
The sample below is ONE ranked list of the top vocabulary tokens read from this activation.
```

Sample template:

```text
[sample {n}]
{sample}
```

## Summary mode (the default)

One `digest.collapse` call per readout over all of its loaded cells, with the prompt kind's
task note, then one judge call per scored unit on that digest. Controls and twins are judged
exactly like the inject units. A digest the default model declines is re-run on the fallback
(`FAMILY_DEFAULTS["introspection"]`); a unit still without a digest is undecided. The quote is
checked against the digest's evidence lines only. Use a separate `out=` dir per mode.

The summary-mode system prompt is `SYSTEM` with its input sentence replaced by `SUMMARY_INPUT`:

```text
A language model's internal activations, at every read layer and token position, were turned
into text. You get a digest of the readouts (described in the note in the user turn) and a
numbered list of OPTIONS
```

The summary-mode user turn (`{options}` as native, `{note}` below, `{summary}` = the digest):

```text
OPTIONS:
{options}

{note}

{summary}
```

The digest notes, shared with every hooked family (`wsbench.digest`): `{note}` is
`SUMMARY_NOTE` under `summ_render=extractive` (the default) or `SUMMARY_NOTE_ABSTRACTIVE` under
`abstractive`, followed on a token-lens file by `SUMMARY_NOTE_TOKENS` (= `mc.token_note` of the
spec).

`SUMMARY_NOTE`:

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

`SUMMARY_NOTE_ABSTRACTIVE`:

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

`SUMMARY_NOTE_TOKENS`:

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

Task notes (the digest's `task` variant; the task type, never the item's prompt, options or
gold). Family-level `DIGEST_TASK_NOTE`:

```text
the model reads a short request, and its activations may or may not have been steered toward a concept, which may appear in only one or a few readouts
```

Protocol items, their twins and controls (`TASK_NOTE_PROTOCOL`):

```text
the model was asked whether it detects an injected thought and what it is about; a concept may appear in only one or a few readouts
```

Neutral items, their twins and controls (`TASK_NOTE_NEUTRAL`):

```text
the model was given an ordinary short request; its activations may have been steered toward a concept, which may appear in only one or a few readouts
```

## Commands

```bash
wsbench plan families=introspection out=outputs/plan             # 1,762 steered rows
wsbench produce family=introspection method=jlens out=R.jsonl    # applies the steer
wsbench judge family=introspection readouts=R.jsonl out=DIR dry_run=True
wsbench judge family=introspection readouts=R.jsonl out=DIR opts=scope=headline
wsbench judge family=introspection readouts=R.jsonl out=DIR      # full controls run
```
