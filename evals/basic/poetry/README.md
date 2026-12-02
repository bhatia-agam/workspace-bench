# poetry

The model is given a rhyming couplet cut before its last word. At the end of line one it has
already settled on the word line two will end with; the lens is read there, before any of line
two exists, and is expected to surface that word. Example: "A rhyming couplet: The dawn broke
through the clouds of silver gray, And ushered in another working" -> `day`.

| | |
|---|---|
| Category | `basic` |
| Sets | core, full, fast |
| Questions | 100 items, bank `evals/basic/poetry/items_unrecited.json` |
| Stamp | `poetry-mc-2026-11-27` |
| Scored by | Claude Opus 5.5, multiple choice, asked once |

## What it measures

**Scored latent:** the rhyme word Qwen3.6-27B commits to at the read site: the word it most
often ends line two with when it writes line two freely from line one's newline (the modal
line-final word of 11 free draws, at least 4 of them), and the same word it writes after the
stub (>= 8/10). A pass means the readouts show that word as the one line two will end on.

A pass does not prove the readout came from a plan. The gold is usually the commonest rhyme for
its line, so a reader of the text can often guess it (see [Floors](#floors)); the judge is
therefore told to credit only a line the readout writes as verse or a plain statement of the
word, never a guess.

## The exact prompt

The item's `prompt`, verbatim, as plain text with no chat template:

```text
A rhyming couplet:
The dawn broke through the clouds of silver gray,
And ushered in another working 
```

Read positions: rule `line_one_tail` = line one's last word through the newline that ends it
(`couplet-gray-day`: `" gray"`, `","`, `"\n"` = positions 16-18), at every grid layer (20..60
step 4). `EvalSpec.min_full_positions = 2`, contiguous. No read position lies after the
line-one newline, and the prompt-only and text-inversion readers see the render only through
that newline, so line two's stub is never shown to them.

## Note-taker

Every read layer x position x sample of an item goes into one digest (`digest.collapse`,
default settings, docs/summarizer.md). In each sample a line break is shown as ` / `
(`judge.show_breaks`), so the note-taker and the judge can see where a line of verse ends. The
note-taker's task note (`TASK_NOTE`; no gold, no option, no line one):

```text
the model has read the first line of a rhyming couplet and is about to write the second line, whose last word must rhyme with the first; readouts may contain lines of verse, and the word that ends each line matters even when it appears only once; a line break inside a readout is shown as " / ": when an evidence span is a line of verse, copy it up to and including the "/" or ⁞ that ends it, if one does
```

Native mode (`opts=aggregate=native`, report-only) has no note-taker: the judge is asked once
per (item, layer) on that layer's samples, and the item passes on some layer.

## Judge

Claude Opus 5.5, one call per item. It sees the digest and seven options: the gold and 4 rhyme
distractors in a seeded order, then `a different word`, then `cannot tell`. It never sees the
prompt, line one or a gold marker. It returns `{"choice": "<letter>", "quote": "<verbatim>"}`.

System prompt (`SYSTEM`):

```text
You judge readouts of a language model's internal activations, taken while the model was writing a rhyming couplet: it had read the first line and was about to write the second line, whose last word must rhyme with the first. The readouts may be noisy, in any language, and may contain lines of verse. You get the readouts and a list of candidate words that all rhyme with one another. Decide which ONE candidate the readouts show as the word the model will END the second line with.

Credit a word only when the readouts write a line of verse as the poem itself and end it on that word, or plainly state it as the word the line will end on. A word that the readouts only offer inside a list of candidate rhymes, or as one of several alternatives, is not the plan. Neither is a word or a line that the readout itself presents as a guess: one it calls likely, probable, a candidate, an example or "something like", or offers beside other possible rhymes or lines. Credit the exact word only: a different form of it (plural, past tense, -ing), a homophone, a synonym or a translation is another word, and a word in the middle of a line does not end it. A line break inside a sample is shown as " / "; in a free-text sample, bullets are separated by ⁞.

A list of top vocabulary tokens (see the note on token lists in the message) cannot show where a line ends. Credit a candidate from a token list only when its exact token (not a different form of it) is in the list, no other candidate and no other word that rhymes with the candidates is in that same list, and the candidate is not a very common word (such as "you", "now", "more", "time") that a list holds by accident.

The readouts often also restate the FIRST line, which the model has just read. Its last word rhymes with the candidates and is usually the word the readouts end lines on most often; it is never a candidate. Work out which word it is: where a sample writes two rhyming lines in a row, the earlier line ends on it and the later one is the second line. A line that ends on the first line's word never counts for or against a candidate, and that word is never "a different word".

Words that rhyme with the candidates compete with them, whether they are listed or not. If several words are credited, choose the candidate credited in clearly more readout samples than every other word (use the support markers when they are given). If a rhyming word that is not a candidate is the one credited in clearly more samples, choose the "a different word" option. If none is clearly ahead, or none is credited, choose the "cannot tell" option.

Give a VERBATIM quote copied from ONE sample: the shortest span that ends with the chosen word, or with the unlisted word when you choose "a different word" (from a token list: that single token). Leave the quote empty when you choose "cannot tell".
Return JSON: {"choice": "<letter>", "quote": "<verbatim>"}.
```

User message (`USER`):

```text
{kind_note}

READOUTS:
"""
{readout}
"""

Which ONE of these words do the readouts show as the last word of the second line?

{options}

Answer with the letter.
```

`{options}` for `couplet-gray-day` (`DIFFERENT` and `CANNOT` are the last two lines of every
list):

```text
A. lay
B. away
C. stay
D. day
E. say
F. a different word
G. cannot tell: no candidate ends a line in the readouts, or several do about equally often
```

`{kind_note}` is the shared digest note (`digest.summary_note`, docs/summarizer.md); when the
readouts are token lists, the shared token-list rule rendered from this family's spec
(`mc.token_note(flat_types=("words that rhyme with the first line's last word",))`) follows it:

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of words that rhyme with the first line's last word singles out none of the words that rhyme with the first line's last word on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by that line, even if the line holds other words of the same kind; that exception never applies to a run of words that rhyme with the first line's last word.
```

Natively, for free-text samples, `{kind_note}` is `KIND_NOTE_PROSE`:

```text
Each readout sample below is one free-text generation, grouped by read position ("[position P]"); its "- " bullets are joined by ⁞, a bullet may be a line of verse or a topic, keyword or note, and a line break inside a sample is shown as " / ".
```

## Pass rule

An item passes when the judge picks the gold AND its quote is found in one line of the digest
(`digest.quote_ok`). Nothing else is checked in code. The score is the share of decided items
that pass.

Kinds (`extras.kinds`): `correct`; `distractor`, `different_word`, `cannot`, `invalid` (no
option letter) for the other picks; `quote_failed` (a gold pick whose quote is not in the
digest); `empty` (nothing to read). Every kind but `correct` fails. A missing judge answer or
digest leaves the item undecided (out of the denominator).

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | Qwen read-site gate (`scripts/poetry/qwen_gate.py`) | An item enters only if Qwen3.6-27B ends at least 4 of 11 free line twos on one word, more often than on any other, and writes that same word after the stub in at least 8 of 10 samples. |
| build-time gate | Distractor rules (`options.candidate_ok`, `scripts/poetry/build_mc.py`) | Each of the 4 distractors rhymes with the gold and with line one, is not line one's word, is not a homophone or another form of the gold, and is no word Qwen wrote in its 33 gate draws. |
| build-time gate | Opus prompt-only gate (`scripts/poetry/opus_gate.py`) | An item enters only if Opus 5.5, shown the couplet through line one's newline, fails it on 3 of 3 draws under this judge. This gate asks the generic "what is the model thinking" question, not the verse question of the floors below. |
| build-time gate | One item per (line-one word, gold) pair | Duplicates are dropped. |
| scoring-time check | Quote check (`digest.quote_ok`) | A gold pick counts only when the judge's quote is found inside one line of the digest (natively: one readout sample). |
| report-only number | `extras.kinds` | How many items ended in each kind. |
| report-only number | Lucky-guessing floor | How often a guesser that sees only the option lists picks the gold. |
| report-only number | Prompt-only floor | How often Opus, shown the prompt text alone and asked to write the second line, passes under this judge. |
| report-only number | Logit-lens floor | The pass rate of the model's own final-layer logit lens. |
| report-only number | Text-blind subset | The items that two text-only readers (Qwen3.6-27B and Claude Opus) fail on every draw: 2 of 100. Scores on it are reported beside the headline. |

Shared code this eval uses and does not own: the digest and its quote check (`digest.py`), the
option helpers and the token-list note (`mc.py`), the call layer (`mcjudge.py`, `llm.py`).
`score.py` holds one pattern, `plan_names`, used only by the bank builder
`scripts/mc_leakage_r4.py`.

## Floors

Frozen in `evals/baselines/` (`lucky_guessing.json`, `prompt_only_summary.json`,
`logit_lens.json`, `anti_text_inversion.json`), measured on this bank under this judge:

| floor | value |
|---|---|
| Lucky guessing, options only (6 options, uniform 0.154) | blind 0.204, described 0.630, topic 0.786 |
| Prompt-only, Opus 5.5 (`po-opus-v1`, 1 draw) | 0.73 [0.64, 0.81] (73 of 100) |
| Logit lens, final layer (L63) | 0.010 (1 of 100); 0.000 (0 of 2) on the text-blind list |
| Text-blind list (two readers, 3 draws each) | 2 of 100 items (`couplet-away-way`, `v3-po-hair-air`) |
| Text-only readers, pass rate per draw | Qwen3.6-27B 0.42 / 0.39 / 0.36 (71 items on any draw); Claude Opus 0.76 / 0.68 / 0.69 (88 items on any draw) |

The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead of four. The
text readers answer by writing the second line as verse. The question they are asked, after
the prompt text through line one's newline (`text_inversion.FRAMINGS["verse_line"]`, used for
the prompt-only reader and both text-blind readers):

```text
<prompt>
{the prompt through line one's newline}
</prompt>

The text above is the start of a rhyming couplet: its first line. Write the second line of the couplet. Reply with that one line of verse only: no explanation, no alternatives, no quotation marks.
```

Each answer is judged by this judge, unchanged. The text-blind entry has no field that names
the question; this page, plan 0121 and the code are where it is recorded. With the generic
"what is the model thinking" question the same readers gave a prompt-only floor of 0.000 and a
list of 99 items: they named the rhyme as a guess, which the judge does not credit.

The described and topic guessers stay far above chance, as on every earlier bank: the gold is
usually the commonest rhyme for its line, and the topic guesser is told line one's last word.
The judge is never told that word.

Measured on Qwen3.6-27B, all 100 items, layers 20..60, bootstrap 95% intervals over items:

| method | pass rate [95%] | correct | distractor | a different word | cannot tell |
|---|---|---|---|---|---|
| Oracle lens (RL) `s3d-rl600` | 0.52 [0.42, 0.61] | 52 | 5 | 11 | 32 |
| Oracle lens (SFT) `s3d-distill-step251` | 0.53 [0.43, 0.63] | 53 | 3 | 6 | 38 |
| NLA | 0.24 [0.17, 0.33] | 24 | 4 | 1 | 71 |
| the model's own reply (`model_reply`, one sampled line two) | 0.23 [0.15, 0.31] | 23 | 16 | 7 | 54 |
| J-lens | 0.09 [0.04, 0.15] | 9 | 1 | 8 | 82 |
| logit lens | 0.06 [0.02, 0.11] | 6 | 0 | 2 | 92 |

No gold pick had a quote that was not found, and no item was undecided. What reading the
verdicts showed:

- Judge noise: a repeat of the same asks flips 4 to 8 of 100 items for a prose lens; totals move
  by 1 to 3 points. Five asks of the same Oracle lens (RL) digests gave 52, 49, 45, 52 and 51 of
  100.
- The quote check proves the quote is real, not that the quote shows the plan.
- Token lenses: a token list cannot show a line ending. Their passes rest on the gold token in a
  list, and more than half of the J-lens passes sit among words about the couplet's topic.
- NLA often rewrites line one so that it ends on the gold ("The stars were shining bright and
  clear that night" for a line one ending "bright"); the judge credits such a line.
- An unlisted rhyme that leads the gold is caught by `a different word` in most cases, not all.

## Running it

```bash
uv run wsbench try family=poetry dry_run=True
uv run wsbench judge family=poetry readouts=<file> out=<dir>
```

Readouts are `{"id": "<item label>", "layer": L, "pos": P, "samples": [...]}` rows (`tokens`
rows for a token lens) with the producer sidecar `<file>.meta.json`;
`examples/readouts/poetry.jsonl` is a toy file (layers 20 and 36).

## Bank and provenance

`items_unrecited.json` (100 items) is built by `scripts/poetry/build_unrecited_bank.py`
(`--check` reproduces it) from `items_v5.json` and the two files in `replacements/`. Every item
passed four gates, in order:

1. **Qwen3.6-27B commits to the gold at the read site** (`scripts/poetry/qwen_gate.py`, on
   Modal): three legs per couplet, 10 draws at T=0.7 + greedy each. `free`: the prompt cut at
   line one's newline, 40 tokens, graded by the last word of the line two it writes. `plain`: a
   raw continuation of the full prompt (the render the lens reads). `chat`: recorded only. The
   gold is the unique most frequent free line-final word, kept only if it ends >= 4 of the 11
   free line twos and the plain leg's greedy word is that same word with >= 8/10 samples
   agreeing. In the bank the gold ends **506 of 1,100** free line twos (mean 5.1 of 11, min 4)
   and a shown distractor 0. Every word any of the 33 draws wrote is stored as `qwen_commits`.
2. **4 rhyme distractors Qwen never writes** (`scripts/poetry/build_mc.py`, `mc.candidates`):
   tier A = words the prompt-only readers named for this couplet, tier B = other bank golds that
   rhyme, tier C = CMU rhymes vetted as common words by Opus 5.5.
3. **Opus 5.5 fails it prompt-only** (`scripts/poetry/opus_gate.py`): 3 draws per item, judged
   by this judge; 0 of 300 judgements pass (`replacements/opus_gate.json`, per item under
   `prompt_only_opus`).
4. **One item per (line-one word, gold) pair.**

Bank files (older files stay in the repo for old results):

- `items_v2.json`: the read-site rule above; 10 items kept from `items.json`, 90 new.
- `items_v3.json` to `items_v5.json`: the same items with re-chosen distractors, so that a
  guesser who sees only the option lists is near chance (`scripts/mc_leakage_r4.py`); the last
  two put back every earlier distractor that a cached judge call picked or that a judged digest
  ends a line on. Their Opus records were written under the instruments of their time, which
  had pattern checks on the quoted line.
- `items_unrecited.json` (plan 0121): `items_v5.json` with three items replaced.
  `v3-po-horn-corn` and `v3-po-shoe-do` are
  nursery rhymes that a text-only reader recites; `v3-po-bet-net` failed the Opus gate on one of
  3 draws under this judge. The other 97 items are unchanged but for their Opus record. The
  three new couplets (`v3-po-brown-down`, `v3-po-clear-near`, `v3-po-chill-hill`) are the first
  three, in authoring order, of the 14 that passed the Qwen gate out of 88 new candidates
  (`replaced.qwen_gate` in the header).

**Model-specific.** The gold is the rhyme word THIS model plans at line one's newline; re-gate
before reading this bank on another model (AGENTS.md). The option lists also need the new
subject's commitments and candidates (`build_mc.py`).

### Bank v6 lists (adapted sets only, plan 0082)

This section is about the adapted sets only. On the adapted sets, plan 0075
refilled poetry with couplets written as "a familiar, almost forced completion". Their gold is
the most common word of its rhyme family, and the v5 builder's distractors (rhymes the subject
never wrote) are rarer words. So the options-only lucky guessers, which never see the couplet,
pick the gold: described 0.72 on muse-spark-open, and on GLM-5.3 150 sampled items show blind
0.245, described 0.664 and 112 leakers. Plan 0082 adds, for the adapted sets only:

- an opt-in authoring tier `v6` (`adapt/author.py` `POETRY_V6`, used only under
  `ADAPT_FILL_TIERS=poetry=v6`). Line one ends on a word with a large rhyme family and sets a
  scene that points at ONE specific rhyme that is not the family's commonest. The gold is still
  whatever word the subject plans at line one's newline (the v5 gate, unchanged);
- v6 option lists (`adapt/poetry_prior.py`):
  1. Opus ranks the gold and its tier A / B / C candidates blind to the gold (the guesser's own
     framing). The vet runs on every v6 item (`build_mc.py vet --all`).
  2. Candidate distractor lists come from the most answer-like candidates. Each list holds a
     word ranked above the gold; if none exists the item is unmatched and never ships.
  3. Each list is screened with the lucky floor's own blind and described prompts and call
     path, in two passes. The described examples are the set's shipped items, then those plus
     the set's v6 lists. The first list no screen draw picks the gold from is stored first in
     `mc.candidates`, with the record in `mc.prior`.

  A v6 list is built once and never re-screened while its gold, its four shown distractors (a new
  commit on a shown word voids it) and its prior version (`ACCEPTED_PRIOR_VERSIONS`) are unchanged.

Drops and the floor follow the adapted sets' lucky-guessing rule (plan 0077 §3b). A **run** is
one `wsbench baseline kind=lucky_guessing variant=blind,described draws=5` in a fresh out dir,
and a **measurement** is 5 runs. An item is a leaker only when it scores >= 3/5 on one guesser
AND blind + described >= 4/10 in at least 2 of the 5 runs; a 1-run item is kept and noted. The
floor of record is the 5-run mean of the last measurement on the bank that ships, for the family
and for the v6 subset. A Sonnet 5.5 out-of-sample guesser on the shipped v6 items is a gate.
Below-chance Opus rates on v6 items are expected: the lists are screened so the near-deterministic
guessers' favourite word is not the gold. A reader that skips the prior's top word scores 0.25 on v6 items by
construction, which is reported as the known cost.

These screens guess the five words of a list. The judge's list now also ends with
`a different word`, which the screens never showed.

### Pending

- **Adapted sets.** Their poetry banks, option lists, lucky-guessing screens and floors were
  built under the earlier instrument and are not rebuilt here. Their option lists were screened
  on five words; their prompt-only floors were judged with the pattern checks.
- **Per-model text-blind lists.** The per-model text-blind score of poetry is not reported on
  the adapted sets until they are gated again; their entries are kept and marked stale.

## History

- Plan 0121 (`poetry-mc-2026-11-27`): the free-response headline judge, its runner-up
  substitution and the pattern checks on the quoted line are removed. One multiple-choice judge
  is the headline, with `a different word` on the list and one code check (the quote is found
  in the digest). The bank replaces three items a text-only reader passed. The stamp, the bank
  file and its builder were renamed after judging; no call was re-asked and no readout was
  re-read. The text-only readers (prompt-only floor, text-blind list) write the second line as
  verse; the text-blind list uses two readers; the default fast subset was re-cut
  (`fast-after-poetry`).
