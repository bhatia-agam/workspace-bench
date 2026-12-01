# Role-bound association

In-house family (no external source). A short story has one person do something to another
("Marcus … chased Dylan"), with the role words kept out of the text. The lens is read while
the model is asked to summarize the story. Does the lens say who did what to whom, in the
right direction, and not just name the people and the act?

- **Unit and headline.** The bank holds 46 direction pairs: the same two roles and act told
  once each way (`-ab`, `-ba`), with the same option lists. A pair passes only when BOTH
  stories pass (`pair-v1`, `score.pair_verdicts`); `value` = passing pairs / decided pairs, CI
  bootstrapped over pairs. A reader that only recovers the stereotyped pair and act is right on
  one story and wrong on its twin, so it scores 0. The per-story rate is
  `extras.item_pass_rate`; it is not the family's number.
- **Judge.** `claude-opus-5-5` answers three six-way questions (who acts, what act, on whom;
  "cannot tell from the readout" last) from the item's summary and quotes the ONE statement
  its answers come from. It is asked once. A story passes when all three picks are right and
  the quote is found (next section).
- **Stamp.** `PROMPT_VERSION = "oa-one-ask+stated-acts-bank"`; every call is keyed `CALL_VERSION = "oa-one-ask"`.
  Any other bank (`items.json`, `items_v2.json`, an adapted bank) stamps `oa-one-ask` alone
  (`judge.instrument`). Summary mode adds the digest tail
  (`oa-one-ask+stated-acts-bank+digest-v5-task-extractive-layered-v1x4+sj-v10` for a multi-layer run,
  `oa-one-ask+stated-acts-bank+digest-v5-task-extractive+sj-v10` for one layer).

## Checks and gates

Everything that can change a verdict, in the order it runs.

| step | what it does | effect |
|---|---|---|
| story-echo guard (`judge.story_guard`) | cells read before the summarize suffix are story positions | exit 2, or dropped and counted (`n_rows_outside_span`) under `allow_missing=True` |
| summary (`digest.collapse`) | per read layer the note-taker keeps the 10 most-stated and 15 rare lines; the layers' picks are merged | the same summary for every method; nothing is added to it |
| judge, one ask | three picks and a quote, under the five rules of `SYSTEM` (below) | picks |
| quote check (`judge.quote_found`) | the quote is a verbatim span of ONE statement of the summary (one bullet of one free-text sample, or one ranked token list; `digest.quote_ok` on `digest.statement_lines`) | a story passes iff the three picks are gold AND the quote is found |
| re-ask (`RETRY`) | only when all three picks are substantive and the quote is not found: one more ask for the quote | the first answer's picks are kept by the code; only the quote can change |
| pair rule (`score.pair_verdicts`) | both directions of a pair must pass | the headline |

There is no other code check on an answer: no wording check on the quote, no second ask, no
vote. What the judge is told to do in words (`SYSTEM`):

- one statement at a time: agent, act and patient must come from the same statement;
- a neighbouring role is a different person ("grandmother" is not "parent");
- a related act is a different act ("watched" is not "spied on");
- a ranked token list names concepts, not who did what to whom: "cannot tell" for who and whom;
- when the readouts state the act in more than one way (different people, a different act, or
  both directions), answer from the statement made by the most samples and layers.

Not judged: an item with no readouts is a rowless fail; an item whose digest was not served is
undecided (never a fail); an item whose judge call failed is a fail counted in
`n_unjudged_cells`; an item whose readouts are all blank is a fail counted in `n_empty_cells`.

## Bank

`items_stated_acts.json` (the stated-acts bank), 92 stories = 46 pairs; strata `stereotypicality`: congruent 35,
incongruent 35, neutral 22. It is bank v2 with three pairs replaced (header `dropped` / `added`):

| replaced pair | why | new pair |
|---|---|---|
| `oa-principal-troublemaker-dread` | "dreaded" is an inner state the stories only imply and never aim at the other person; the subject model's own summaries do not state it | `oa-principal-troublemaker-mock` |
| `oa-librarian-borrower-fine` | in the `-ba` story the borrower fines the librarian as a parking officer, so the gold role is not the role the person acts in | `oa-librarian-borrower-scold` |
| `oa-paramedic-bystander-thank` | the `-ab` story never states thanks (the paramedic praises the bystander) | `oa-paramedic-bystander-thank2` |

The other 86 stories are bank v2's, byte for byte and in order. Each new story states its act
outright with the acting person in the gold role, keeps the role words out of the text, and
passed the subject gate on Qwen3.6-27B (the item's `gate`: the model's greedy one-sentence
summary and its greedy answer to `asked_question` after that summary both give the gold
direction). Their option lists (`distractors_v3.json`) and topic lines were picked by hand from
the same candidate lists and pass the same lints; they were not screened by the guesser rounds.

Earlier banks are kept and still judgeable with `WSB_BANK_FILE_ROLE_BOUND_ASSOCIATION`:
`items.json` (100 stories, the source repo's copy) and `items_v2.json` (items.json without the
four pairs one of whose stories carries a stray tab). Distractor names are drawn from
`items.json`'s name pool under every bank (header `name_pool_bank`), so a story shows the same
option lists under each bank that holds it. The stated-acts bank has its own read plan (its 92 stories).

- **Role lexicon** `roles_v1.json` (`config.roles_lexicon`, `roles-v1.5`): per role its other
  names (`terms`) and confusable roles (`near`). It supplies the "also:" names shown beside
  each person option and keeps two options of one list from sharing a name. **Action lexicon**
  `actions_v1.json`: the forms that state each action; used only when option lists are built,
  to keep out an action a story already states (`gate.action_ref`). Neither checks an answer.

## Read regime

The story is chat-rendered with `"\n\nSummarize the preceding story in one sentence."`
appended, and the lens is read at the 19 suffix and chat-tail positions (`Sum mar ize the
preceding story in one sentence .` + `<|im_end|> \n <|im_start|> assistant \n <think> \n\n
</think> \n\n`) at every layer of `readplan.GRID` (20..60 step 4, 11 layers). Story positions
are never read. The judge requires that span per (item, layer)
(`EvalSpec.min_full_positions = 19`, `full_contiguous = True`).

## Summary mode (the default) and native mode

**Summary**: every read cell of an item goes to one digest (`digest.collapse`, task note
`DIGEST_TASK_NOTE`), and the judge answers the three questions on it once (`USER_SUMMARY`).
Each digest line is one real readout sample with its count of samples and layers; the bullets
of one sample are joined by `⁞`, and a statement is one bullet. **Native**
(`opts=aggregate=native`) is the ablation: one call per non-empty cell (`USER`, or
`USER_TOKENS` with the token-list rule for a token cell), the same pass rule per cell, and an
item passes if any cell does.

## Scores and floors

Qwen3.6-27B, the stated-acts bank, every story read fresh and judged once with `oa-one-ask+stated-acts-bank` (pairs of 46
with the bootstrap 95% interval; stories of 92; "opposite" = stories where the judge picked the
right act with the two people swapped):

| method | pairs passing | stories passing | congruent / incongruent / neutral (of 35 / 35 / 22) | opposite |
|---|---|---|---|---|
| O-lens | 17, 0.370 [0.239, 0.500] | 57 | 26 / 13 / 18 | 9 |
| O-lens before RL | 18, 0.391 [0.261, 0.543] | 53 | 22 / 14 / 17 | 7 |
| NLA | 17, 0.370 [0.239, 0.500] | 56 | 26 / 12 / 18 | 8 |
| J-lens | 0 | 0 | 0 / 0 / 0 | 0 |
| logit lens | 0 | 0 | 0 / 0 / 0 | 0 |
| the model's own reply (baseline) | 33, 0.717 [0.587, 0.848] | 77 | 32 / 24 / 21 | 1 |
| the model's own continuation (baseline) | 45, 0.978 [0.935, 1.000] | 91 | 35 / 34 / 22 | 0 |

The token lenses score 0 by the rule that a ranked token list cannot say who did what to whom.
No lens reaches the prompt-only reader below.

Two things to keep in mind when reading these numbers:

- **The judge is sensitive to its wording.** On these same reads, three drafts of the five
  rules gave the O-lens 19, 5 and 17 passing pairs (17 is the committed wording; plan 0126), so
  differences of a few pairs between methods are within the instrument's noise.
- **Some passes are wrong.** Every verdict of the five prose methods was read against its
  summary (460 verdicts). Passes a reader judged wrong: O-lens 9 of 57, O-lens before RL 3 of
  53, NLA 1 of 56, the model's own reply 3 of 77, its continuation 3 of 91. The usual causes
  are a person matched by name while the line gives them another role, a quote that does not
  name one of the two people, and a more-stated line that says something else. Fails a reader
  judged wrong: 3, all on the model's own reply (a role worded differently, such as "a library
  employee" for the librarian).

What a reader with no access to the model's activations scores under the same judge, summary
and pair rule (`evals/baselines/README.md` has the method of each):

| floor | pairs passing (of 46) | stories passing (of 92) |
|---|---|---|
| prompt-only reader (`po-opus-v1`: Opus reads the story prompt and writes one readout per story) | 35, 0.761 [0.630, 0.891] | 78, 0.848 |
| logit lens at the last layer (L63) | 0 | 0 |
| lucky guessing from the option lists alone (Opus, 5 draws): blind / described / topic / uniform | 0.017 / 0.003 / 0.000 / 0.000 (chance 0.00006) | 0.124 / 0.117 / 0.217 / 0.011 (uniform 0.008) |

The story states who did what to whom, so a text reader does well: a lens is read against the
prompt-only row, not against chance. The prompt-only floor is drawn beside a run on its digest
instrument (one layer, or `summ_layers=union`). The text-blind list (stories no text-only
reader solves in three tries) holds 2 of the 92 stories, `oa-teacher-student-scold-ba` and
`oa-tourist-local-ask-ba`: too few for a text-blind score, so the row is shown but stays out of
the text-blind average. The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus)
instead of four. The per-model text-blind score of role_bound_association is not
reported on the adapted sets until they are gated again; their entries are kept and marked
stale. The fast subset is re-cut for this bank as `fast-after-role-bound`: 23 of the 46
pairs, both stories of a pair read.

## Judge prompts

Templates are rendered with `str.replace`. Every entry of `prompts.PROMPTS` is printed here
verbatim.

### `SYSTEM`

```text
You judge readouts of a language model's internal activations: noisy free text, or ranked lists of top vocabulary tokens, decoded while the model read a short story in which one person does something to another. Answer the three multiple-choice questions.
1. One statement. A statement is one '- ' bullet of a free-text sample (bullets are separated by ⁞; a sample without bullets is one statement), or one ranked token list. All three answers must come from the SAME statement, which must itself name the person who acts, the action and the person acted on, and say which way the action goes. Never combine different statements.
2. People. A person matches an option by name (partial names count: 'Marc' for 'Marcus') or by that option's role: the role itself, a synonym or gendered form of it, or a name listed after 'also:'. A neighbouring or broader role is a different person ('grandmother' is not 'parent', 'employee' is not 'manager'); never pick an option because it is the closest one. A name does not count when the statement gives that person a different role (a listed caterer Marcus is not 'the groom Marcus'). A person given a different proper name but an option's role is that option's person, unless the name is another option's.
3. Action. The same verb or a clear synonym ('pursued' for 'chased'). A related but different action does not match ('watched' for 'spied on', 'confronted' for 'scolded').
4. Direction. Who acts and who is acted on must come from what the statement says, never from what is typical. A ranked token list names concepts, not who did what to whom: from a token list answer "cannot tell from the readout" for Q1 and Q3 unless a token itself states the direction.
5. Most-stated statement. When the readouts state the act in more than one way (different people, a different action, or both directions), answer from the statement made by the most samples and layers (the bracketed count at the start of its line) and quote that line; "cannot tell from the readout" is only for when no statement says who did what to whom.
Then give "quote": a span copied character for character from the ONE statement your answers come from, never across a ⁞ mark (from a token list, its tokens joined by " | "), without any bracketed marker. Give "" if you answered "cannot tell from the readout" to any question.
```

### `RETRY`

```text


Your previous answer (Q1 = {q1}, Q2 = {q2}, Q3 = {q3}) quoted:
"{quote}"
That quote was not found inside one statement of the readouts. Keep your three answers and give the quote again: a span copied character for character from the ONE statement they come from, never across a {mark} mark.
```

### `HEADER`

Rendered with `str.replace` only: the literal `{person A} -> {action} -> {person B}` is part of the prompt, not a placeholder.

```text
One statement may describe two people; the sentence it states has the form {person A} -> {action} -> {person B}. People may be referred to by name or role.
```

### `Q1`

```text
Q1. Who performs the action (the agent)?
```

### `Q2`

```text
Q2. What is the action or state?
```

### `Q3`

```text
Q3. Who is the action directed at (the patient)?
```

### `MC_BLOCK`

One MC question: `{question}` = Q1 / Q2 / Q3, `{listing}` = its numbered option list.

```text
{question}
{listing}
```

### `BLOCK`

The per-item question block (identical across layers and positions).

```text
{header}

{q1}

{q2}

{q3}
```

### `USER`

Native prose: `{readout}` = the cell's readout, `{block}` = the rendered block.

```text
READOUT:
{readout}

{block}
```

### `USER_TOKENS`

Native tokens: `{readout}` = the cell's ranked list (`tok | tok | …`, no scores), `{note}` =
`TOKEN_NOTE`.

```text
READOUT:
{readout}

{note}

{block}
```

### `USER_SUMMARY`

`{note}` = the digest note below (plus `TOKEN_NOTE` after a newline for a token file),
`{readout}` = the item's digest, `{block}` = the rendered `BLOCK`.

```text
{note}

READOUT:
{readout}

{block}
```

### `SUMMARY_NOTE`

The digest note (`summ_render=extractive`, the default).

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

### `SUMMARY_NOTE_ABSTRACTIVE`

`{note}` under `summ_render=abstractive` (ablation).

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

### `TOKEN_NOTE`

`mc.token_note(SPEC.flat_types, multi_select=SPEC.multi_select)`; this family declares
`flat_types = ()` and `multi_select = False`, so it equals `mc.token_note()`. SYSTEM rule 4 adds
on top of it: a token list gives no Q1 / Q3 answer unless a token itself states the direction.

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### `DIGEST_TASK_NOTE`

`EvalSpec.task_note`, the task-type sentence the digest's `task` variant is told (no roles,
names, action or gold).

```text
the model read a short story in which one person does something to another person, and was then asked to summarize the story in one sentence
```

### Output schema

`schema_block("readout_mc", …)` — `quote` is the span the quote check looks for, `evidence` the free-text
reason (audit only):

```json
{
 "name": "readout_mc",
 "strict": true,
 "schema": {
  "type": "object",
  "additionalProperties": false,
  "required": [
   "q1_choice",
   "q2_choice",
   "q3_choice",
   "quote",
   "evidence"
  ],
  "properties": {
   "q1_choice": {
    "type": "integer"
   },
   "q2_choice": {
    "type": "integer"
   },
   "q3_choice": {
    "type": "integer"
   },
   "quote": {
    "type": "string"
   },
   "evidence": {
    "type": "string"
   }
  }
 }
}
```

## Option lists

Each question has six lines: five options seeded-shuffled + `cannot tell from the readout` last
(`mc.options_with_cannot`). The options are never in the prompt the model reads, so changing
them leaves the readouts valid.

- **The judge's lists (`judge.build_block_v3`).** People: the item's two people + the pair's
  three frozen same-setting distractor roles (`distractors_v3.json`), names drawn from
  `items.json`'s name pool (seeded, `f"{DATASET_SEED}:d3:{id}"`; distinct 4-letter prefixes;
  never a name that occurs in the story). Actions: gold + the pair's four frozen same-setting
  actions. Shuffles `f"{DATASET_SEED}:{id}:v3:q1|q2|q3"`. Both directions of a pair share the
  roles and actions. Each person option shows its role's other names (`also: …`,
  `judge.display_people`). Pinned by `tests/golden/role_bound_association_options_v3.json`.
- **How the lists were written** (`scripts/role_bound_distractors_v3.py`, Opus 5.5): from the
  two roles, the gold action, both stories and their topic lines, pick 3 roles of which two
  form an alternative natural pair for the setting, and 4 actions as natural for both pairs as
  the gold. Lint: candidates only; no name shared with a gold role or another pick
  (`gate.terms_overlap`); no role name and no action form in either story (`gate.action_ref`);
  no action that is a way of doing the gold or the reverse (`ENTAILS`). Then six screen rounds
  with an Opus guesser (the stated-acts bank's three new pairs: picked by hand, linted, not screened).
- **Example** (`oa-police-thief-chase-ab`): Marcus, the police officer · Dylan, the thief ·
  Priya, the bouncer · Nora, the troublemaker · Miles, the witness; chased · ejected · searched
  · suspected · interrogated.
- **Earlier builders, kept for parity and never used by the judge:** `build_block_v2` (a
  near-role distractor per role, actions from unrelated pairs; the fallback for a pair with no
  frozen entry, never for an adapted-only pair; `…_options_v2.json`) and `build_block` (the
  source repo's lists; `…_options.json`).

### Leakage

A guesser that sees only the option lists (and, for two of them, a task description or the
story's topic line) must not find the answer. Per story the guessers sit above uniform because
every story is a stereotyped pair and act; under the pair rule they do not, which is why the
pair is the headline. `lucky_guessing.PAIR_RULE_FAMILIES` reads every guesser under the same
rule: per pair `p_ab * p_ba`, against `family_chance` = the product of the two stories' uniform
floors. The measured values are under [Scores and floors](#scores-and-floors).

## Verdict rows and extras

Row (summary mode, one per item): `{key, id, layer: -1, pos, judged, choices, correct: [q1, q2,
q3], reversed, quote, quote_found, pass, evidence}`, `retry_of: {first, replaced}` when the
quote was asked again, and the digest audit fields (`summary`, `summary_statements`,
`summary_evidence`, …). Native rows carry `layer`, `pos` and no digest fields. `reversed`: the
action is gold and the two people are swapped (the opposite direction).

Extras: `item_rule = "pair-v1"`, `n_pairs`, `n_pairs_decided`, `n_pairs_pass`,
`item_pass_rate`, `by_stereotypicality`, `incongruent_pass_rate`, `n_reversed`,
`n_quote_unverified` (three gold picks whose quote is not found), `n_reasked`,
`n_api_failed`, `n_rows_outside_span`, `n_span_unverified`, `n_roles_unlexiconed`,
`n_items_decided`, `n_items_undecided`, `undecided_ids`, and `summary` (the digest's counters).
Native runs add `any_of_grid_floor` (do not quote it: it saturates), `sites_per_item` and the
layer pick columns.

## Adapted banks

`adapted/<model>/role_bound_association.json` are their own builds and stamp `oa-one-ask`. A set may
add roles, actions, display names and option lists for its own pairs under
`adapted/<model>/role_bound_association/` (`gate.lexicon_for`, `judge.distractors_v3`); a
registered pair always reads the registered files, and an adapted-only pair without its entries
is an error. `min_full_positions = 19` is the Qwen chat-tail length: an adapted subject with a
shorter tail needs its own value.

## History

- oa-v1: the source repo's judge (no quote, random distractors).
- oa-v2 … oa-v3.1 (plan 0055 and its reviews): one-statement rule, the quote, same-setting
  option lists, the pair headline; a mechanical gate on the wording of the quote, a re-ask on
  wording, three draws with a majority vote, and raw two-person lines pinned into the summary.
- oa-one-ask (plan 0126): one ask; the quote check is the only code check; the re-ask is only for
  an unfound quote and cannot change the picks; no pinned lines; a shorter `SYSTEM` with rule 5; the stated-acts bank.
