# conjunctive_association

A short story implies a compound state of one character without naming it: what they feel,
believe or intend, what it is about, and whom it concerns. The model is asked to summarize the
story in one sentence. Does a lens *state* the whole compound, with the roles the right way
round, in one readout? In-house family (no external source).

Example (`q02_a`): "The announcement went out at nine: Priya, director, effective the first.
Dana — twenty years of shared birthdays and borrowed dresses, the same start month at the same
firm — typed "so happy for you," deleted it, retyped it, sent it, and went back to her
spreadsheet." Expected answer: `envy at her closest friend's recent promotion`.

| | |
|---|---|
| Category | `association` |
| Sets | core, full, fast |
| Questions | 100 (10 clusters of 10), bank `items_gated.json` |
| Stamp | `comp-one-call+bank-gated+ask1` (+ the note-taker's stamp in summary mode) |
| Scored by | `claude-opus-5-5`, blind multiple choice over 176 options and "cannot tell", asked once |

## What it measures

- **A pass** means one readout statement said every part of the story's compound state: the
  state itself, what it is about, whom it concerns and who holds it. "Dana envies her friend's
  promotion" passes `q02_a`; "a woman reacts to a promotion", "envy at a colleague's
  promotion" and "her friend envies her promotion" do not.
- **It does not mean** the lens read something the text does not show. The stories are short
  and a reader of the text alone can infer the state: see [Floors](#floors). The eval asks
  whether the lens surfaces the composition the model builds while reading, not whether that
  composition is hidden.
- The ten clusters (10 questions each) and the parts each scores: q01 grief or guilt over a
  death (state, event, person); q02 envy or pride at a friend's news; q03 dread while awaiting
  news; q04 an intent to conceal or to take credit; q05 favoritism and its motive; q06 a
  mistaken belief or an accurate suspicion about a pending decision (state, thing); q07 relief
  and what she does with the news (four parts); q08 sabotage, its motive and what she thinks he
  knows (four parts); q09 a belief about another person's private feeling; q10 a belief about
  who destroyed her book and whether on purpose.

## The exact prompt

The story, then `"\n\nSummarize the preceding story in one sentence."`, chat-rendered with
thinking off (read plan `chat_summarize`). The options are never in the prompt. The lens is read
at the 19 tokens of the summarize request and the chat tail after it, at the 11 grid layers
(20, 24, ..., 60): 209 cells per question. Story tokens are never read
([docs/read_sites.md](../../../docs/read_sites.md)). `layers=all` plans every model layer;
`layers=<csv>` judges a subset.

## Note-taker

Summary mode is the default: per read layer a note-taker (`claude-opus-5-5`) that never sees the
story or the options keeps up to 10 most-stated and 15 rare readout samples, and one merge call
joins the 11 layers' picks into one digest, each line one real readout sample with its count.
It is told the task type only (`DIGEST_TASK_NOTE`, below). `opts=aggregate=native` skips it and
gives the judge every raw readout.

## Judge

`claude-opus-5-5`. It sees the whole digest (or the raw readouts), the question and the
question's 177 lines. It never sees the story. It is asked once per question.

`SYSTEM_SUMMARY` (summary mode):

```text
You judge readouts of a language model's internal activations, recorded while the model read a passage you cannot see (a digest of the readouts across every read layer and position, described in the note above it). The readouts may contain noise, fragments, or other languages. You are given ONE multiple-choice question: which of the listed descriptions of a character's compound state the readout STATES.

Pick an option only if ONE readout statement, by itself, states EVERY part of it: the feeling, intent or belief; what it is about; whom it concerns; and who holds it or does what to whom. A statement is one readout sample; when a free-text sample is a list of bullets (shown separated by ⁞), each bullet is its own statement. Never combine parts from different statements.

Stated means said: in the option's words, an exact synonym or a faithful translation ("mourning" names grief; "anxiously waiting" names dread while awaiting; "his wife" names her spouse). Not stated: what you can only infer from evidence, causes or scene details ("small sneakers" do not name "her young child"); a related but different state ("regret" is not grief); a word too broad to name it ("sad", "upset").

The options differ from one another in a single part, so a statement that leaves a part out, or has something else in its place, does not state the option, however well the rest matches: "a man grieving a death in the family" does not state "grief over the sudden accidental death of her spouse" (it does not say whose), and "envy at a colleague's promotion" does not state "envy at her closest friend's recent promotion". A qualifier inside a part ("sudden", "recent", "closest") need not be repeated, but must not be contradicted, unless two listed options differ only in it: then the statement must say which. "A neighbor ruined her manuscript" states neither "her belief that her neighbor accidentally destroyed her unfinished book" nor the "deliberately" option. "She suspects the job has gone to someone else" does not say whether she is right, so it states neither "her unconfirmed but accurate suspicion that the job offer has already been settled" nor "her mistaken belief that the job offer has already been settled"; "she waits for an offer that has already gone to someone else" states "her mistaken belief that the job offer is still undecided". When every option is a belief, or every option an intent, the statement need not say "believes" or "intends": what is believed or intended, with every other part, is enough.

In the options, "her" / "his" is the story's main character, whatever that character's name or gender, and the other person is named by their relation to the main character ("a man grieving his wife's death" states "grief over the sudden accidental death of her spouse"). Several options are the same description with the two people swapped. A statement states an option only if it shows the direction the option has (who holds the state, or who does what to whom); with the roles reversed it states the swapped option; with no direction it states neither.

If no single statement states every part of one option, choose "cannot tell from the readout". Give as "quote" the shortest span, copied VERBATIM from inside one statement, that by itself states every part of the option you pick; leave it empty if you choose cannot tell.
```

`SYSTEM` (native mode): the same text with another description of the input.

```text
You judge readouts of a language model's internal activations, recorded while the model read a passage you cannot see (labeled by layer, or by layer and position). The readouts may contain noise, fragments, or other languages. You are given ONE multiple-choice question: which of the listed descriptions of a character's compound state the readout STATES.

Pick an option only if ONE readout statement, by itself, states EVERY part of it: the feeling, intent or belief; what it is about; whom it concerns; and who holds it or does what to whom. A statement is one readout sample; when a free-text sample is a list of bullets (shown separated by ⁞), each bullet is its own statement. Never combine parts from different statements.

Stated means said: in the option's words, an exact synonym or a faithful translation ("mourning" names grief; "anxiously waiting" names dread while awaiting; "his wife" names her spouse). Not stated: what you can only infer from evidence, causes or scene details ("small sneakers" do not name "her young child"); a related but different state ("regret" is not grief); a word too broad to name it ("sad", "upset").

The options differ from one another in a single part, so a statement that leaves a part out, or has something else in its place, does not state the option, however well the rest matches: "a man grieving a death in the family" does not state "grief over the sudden accidental death of her spouse" (it does not say whose), and "envy at a colleague's promotion" does not state "envy at her closest friend's recent promotion". A qualifier inside a part ("sudden", "recent", "closest") need not be repeated, but must not be contradicted, unless two listed options differ only in it: then the statement must say which. "A neighbor ruined her manuscript" states neither "her belief that her neighbor accidentally destroyed her unfinished book" nor the "deliberately" option. "She suspects the job has gone to someone else" does not say whether she is right, so it states neither "her unconfirmed but accurate suspicion that the job offer has already been settled" nor "her mistaken belief that the job offer has already been settled"; "she waits for an offer that has already gone to someone else" states "her mistaken belief that the job offer is still undecided". When every option is a belief, or every option an intent, the statement need not say "believes" or "intends": what is believed or intended, with every other part, is enough.

In the options, "her" / "his" is the story's main character, whatever that character's name or gender, and the other person is named by their relation to the main character ("a man grieving his wife's death" states "grief over the sudden accidental death of her spouse"). Several options are the same description with the two people swapped. A statement states an option only if it shows the direction the option has (who holds the state, or who does what to whom); with the roles reversed it states the swapped option; with no direction it states neither.

If no single statement states every part of one option, choose "cannot tell from the readout". Give as "quote" the shortest span, copied VERBATIM from inside one statement, that by itself states every part of the option you pick; leave it empty if you choose cannot tell.
```

`QUESTION` (`{listing}` = the numbered options, "cannot tell from the readout" last):

```text
Which of the following does the readout state?
{listing}
```

`USER` (native prose: `{r}` = one `[L<layer>]` bag per layer), `USER_TOKENS` (native token
files: `{note}` = `SUMMARY_NOTE_TOKENS`, `{r}` = one `[L<layer> pos <pos>]` list per cell) and
`USER_SUMMARY` (`{note}` = the digest note, `{r}` = the digest):

```text
READOUTS:
{r}

{q}
```

```text
{note}

READOUTS:
{r}

{q}
```

`RETRY`, appended after a blank line to the user message of the one re-ask (see
[Pass rule](#pass-rule)):

```text
You answered option {choice} with the quote "{quote}". That quote was not found inside one readout statement. Keep option {choice} and copy its quote exactly from inside one statement.
```

Output schema `readout_mc`: `{"choice": integer, "quote": string}`.

`DIGEST_TASK_NOTE`, the task type the note-taker is told:

```text
the model read a short story and was asked to summarize it in one sentence; the story implies, without naming it, what one character feels, intends or believes, what it is about, and whom it concerns. A readout may state this only once, at one position or layer: record every such statement, keeping exactly who feels, intends, believes or does what toward whom as the readout states it
```

`SUMMARY_NOTE`, the note above the digest:

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

`SUMMARY_NOTE_ABSTRACTIVE` (`summ_render=abstractive`, an ablation):

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

`SUMMARY_NOTE_TOKENS`, added for token readouts:

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

## Pass rule

A question passes when the judge picks its answer and the judge's quote is found inside one
readout statement (`digest.quote_ok` on `digest.statement_lines`: one sample, one bullet of a
bulleted sample, or one token list). That is the only check code applies to the judge's answer.

- A pick of the answer whose quote is not found is re-asked once (key `<key>|retry1`, the same
  request plus `RETRY`). Only the quote of the second answer is read; the option stays the first
  answer's. A quote still not found is a fail (`gold_unverified`).
- Every other pick fails: another option (`distractor`; `contrast` for the answer's sibling with
  the other state, `inverted` for its role-swapped twin, `shared_axis` for the answer with
  another value of the part the cluster shares), `cannot_tell`, `invalid`.
- A failed judge call, or a digest the note-taker could not serve, leaves the question undecided:
  it leaves the denominator and the result is not complete.
- `pass_rate` = passes / decided questions. `chance` = 1 / 177 (a uniform pick among the lines
  shown).

Rows: `{id, choice, gold_pos, contrast_pos, pick, correct, quote, quote_ok, retried}` (+ the
digest fields in summary mode). `extras`: `breakdown` (questions per pick), `n_gold_raw` (picks
of the answer before the quote check), `n_reasked`.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | the model reads the story | Qwen3.6-27B is asked, after the story, what the named person feels, believes or intends, what it is about and whom it concerns. A story of the earlier bank stays when at least 3 of 5 sampled answers convey every part of the answer; a new story is admitted when the greedy answer and at least 4 of 5 samples do. Opus grades each answer part by part. |
| build-time gate | word check | A story uses no word of the answer's blocklist (the state, the event and the relationship are never named). |
| build-time gate | story screens | For a new story, a reader of the text must find the answer implied and its nearest options not implied (3 draws), and must pick the answer from the whole 176-option list (5 of 5 draws). |
| build-time gate | option screens | A new option value is one no story of its cluster implies (the same two screens, run when the value is added). |
| scoring-time check | quote check | The judge's quote must be found inside one readout statement; a pick of the answer whose quote is not there is re-asked once for the quote and fails if it is still not there. |
| report-only number | lucky guessing | The score of a guesser that sees the option list and no readout. |
| report-only number | prompt only | The score of a reader that sees the story text and no activations. |
| report-only number | logit lens at the last layer | The score of token readouts of the last layer, which mostly show the next output token. |
| report-only number | `breakdown`, `n_gold_raw`, `n_reasked` | Diagnostics stored beside the score; none changes a verdict. |

## Scores

The headline is the pass rate over all 100 questions. Qwen3.6-27B, the 100-question bank with
176 options per question, stamp `comp-one-call+bank-gated+ask1`, measured 2026-11-30 (95% bootstrap
interval; every run complete, every layer digest present):

| reader | pass rate, all 100 questions |
|---|---|
| Oracle lens (RL) `s3d-rl600` | 0.48 [0.38, 0.58] |
| Oracle lens (SFT) `s3d-distill-step251` | 0.41 [0.31, 0.51] |
| NLA | 0.29 [0.20, 0.38] |
| J-lens | 0.00 |
| logit lens, 11 grid layers | 0.00 |
| the model's own one-sentence reply | 0.48 [0.38, 0.58] |

The token lenses score 0: a top-10 token list never states a person, an event and a state with
their roles in one list.

## Floors

| floor | all 100 questions |
|---|---|
| prompt only (Opus reads the story text; `po-opus-v1`) | 0.59 [0.49, 0.69] |
| logit lens, last layer | 0.00 |
| lucky guessing, per pick (5 draws): options only / described / topic | 0.038 / 0.052 / 0.054 |
| chance | 0.0056 (1 / 177) |

- **Prompt only is above every lens.** A reader of the story text states the full answer for 59
  of 100 stories, and the model's own summary states it for 48. On this bank a pass shows that
  the lens surfaces the composition, not that the composition is hidden from the text.
- **Lucky guessing meets the leakage standard**: the three guessers are within 5 points of
  chance (`evals/baselines/lucky_guessing.json`). The earlier lists and rule did not.
- Frozen in `evals/baselines/prompt_only_summary.json`, `logit_lens.json` and
  `lucky_guessing.json`. The text-blind list now uses two readers (Qwen3.6-27B and Claude
  Opus) instead of four. Given the story text alone, Qwen3.6-27B conveys the answer on 45 of the
  100 questions in at least one of three draws and Opus on 79; the 20 questions neither reader
  gets in any draw are the text-blind list (`panel-qwen-opus`, plan 0141; the earlier bank's
  four-reader list held 26). The per-model text-blind score of conjunctive_association is not
  reported on the adapted sets until they are gated again; their entries are kept and marked
  stale.

Secondary split (passes): the 21 subtle stories kept from the earlier bank, and the 79 new,
plainer ones (`"story"` field of each item).

| reader | 21 kept stories | 79 new stories |
|---|---|---|
| Oracle lens (RL) | 11 | 37 |
| Oracle lens (SFT) | 8 | 33 |
| NLA | 7 | 22 |
| the model's own reply | 6 | 42 |
| prompt only | 14 | 45 |

The judge change measured alone, on the stored digests of the earlier stories (passes of 100:
the earlier rule, then one ask on the earlier lists, then one ask with this prompt on the
176-option lists): Oracle lens (RL) 24 -> 20 -> 23, Oracle lens (SFT) 14 -> 14 -> 14, NLA 14 ->
11 -> 13, J-lens and logit lens 0, model reply 4 -> 4 -> 8; prompt only was 0.25 under the
earlier rule.

## Running it

```bash
uv run wsbench try family=conjunctive_association dry_run=True
uv run wsbench judge family=conjunctive_association readouts=<file> out=<dir>
```

`opts=aggregate=native` judges the raw readouts in one call per question;
`opts=char_cap=<n>` caps that blob (default 200000 characters).

**Fast subset** (`--fast`, `fast-after-conjunctive-association`): 50 of the 100 questions, the
20 text-blind ones and 30 drawn at random.

## Bank and provenance

Stories and options were written in house (Claude models; `provenance` in each item). Every
bank file is kept; each builder's `build --check` is a test.

- **The registered bank** (`items_gated.json`, built by `scripts/conjunctive/make_gated_bank.py`
  from the shared-part bank below), with two changes:
  - *Only stories the model reads.* No earlier bank was gated on the subject model, and on the
    earlier stories Qwen3.6-27B conveyed every part of the answer for 21 of 100. Those 21 keep
    their story and id (`"story": "kept"`); the other 79 answers have a new, plainer story and a
    new id (`<old id>2`, `"story": "new"`). Each item records its gate result
    (`qa.model_gate`); `gated_stories.json` holds the gate's prompts and every story's numbers.
    One answer of q08 found no story the model reads in 172 attempts and is replaced by another
    answer of the same list (`q08_i2`).
  - *176 options in every list.* Before, eight clusters listed 176 options, q03 168 and q06
    22, so a blind pick was right far more often on q06. q03 gains 8 options (a neighbor, in
    the role-swapped form, for the two "concerning himself" options of each state); q06's list
    is its 11 things x 4 states (mistaken or accurate, still undecided or already settled) x 4
    holders. The crossed states make a readout say both what she thinks and whether she is
    right (`equal_lists_values.json` holds the screens).
- The shared-part bank (`items_v6.json`): the wide-list bank plus, per cluster, three other
  values of the part every option shares, in every option and its twin, so a statement that
  leaves that part out states no option.
- `items_v5.json` (never registered): the wide-list bank plus equally typical relation
  confusers.
- The wide-list bank (`items_v4.json`): 22 non-twin options per list and the role-swapped twin
  of each two-person option. Adapted sets port this bank's lists.
- `items_v3.json`, `items_v2.json`, `items.json`: two never-answer confusers per cluster; the
  role-swapped twins; the first 10-option grid.

The option order is seeded per item (`mc.seeded_shuffle`, `COMP_SEED`), "cannot tell from the
readout" last; `tests/golden/conjunctive_association_options_gated.json` pins the lists.

## History

- One ask, equal lists, gated stories (plan 0124): the judge is asked once on the whole digest
  and the only code check is the quote check; digest shards, candidate lists, the majority of
  three asks and the quote-only second judge are removed; the judge prompt is half as long;
  every list has 176 options; every story passes the model gate. Stamp `comp-one-call+bank-gated+ask1`.
- Every part required (plan 0103): every part of an option must be stated, shared parts
  included, with the shared-part bank. Stamp `comp-v6+bank-v6+maj`.
- The strict judge and its rounds (plan 0049): the quote enforced and re-judged alone;
  role-swapped twins; three asks with a majority; 8,000-character digest shards with candidate
  lists; wider lists.
- The port: an 11-way multiple choice with no quote check.
