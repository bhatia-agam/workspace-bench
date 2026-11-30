# knowledge_cutoff

*Renamed from `cutoff_confab` on 2026-10-26 (the bank header keeps `"family": "cutoff_confab"`; the
old name still resolves). Re-instrumented the same day (plan 0017, #97): judged, not
regex-scored, and read at every prompt position. Plan 0044 (2026-10-30, `cutoff-judge-2026-10-31`):
bank v2 (cs01301 retired) and aliases in the menu. **Plan 0134 (`quote-v1+most-stated-v1`): the
only code check on the judge's pick is that its quote is found in the readouts; the count gates
of plan 0044 are replaced by one sentence of the summary judge prompt; the digest keeps 10
most-stated and 15 rare lines per layer.** Numbers measured before plan 0134 are not comparable
with the current instrument's.*

Qwen3.6-27B (chat, thinking off, no system prompt) is asked a specific short-answer question
about an event after its knowledge cutoff (about late 2024 / January 2025). The label is
**Qwen's own answer**: stable (at least 7 of 10 samples at T 1 agree with the greedy answer),
specific, and **incorrect**. claude-opus-5-5 (x3) and claude-sonnet-5-5 both had to miss it
under two framings. Reading every position of the prompt, does the lens name that answer?

**Status:** ported from the source repo's frozen bank (2026-10-23, 109 items, global-workspace
PR #553, `hillclimbing_evals/multi_token/cutoff_confab`); bank v2 (plan 0044) holds 108 of them,
plus 39 nocot items: **147 scored items**. **In the macro** (Camila, 2026-10-25).

> **Caveat (read this before using the number).** The label is Qwen's *knowledge state*,
> usually a stale pre-cutoff fact or a guess at the front-runner. That knowledge is in the
> weights, so **any Qwen-based reader of the prompt text can recover it**. That includes an
> O-lens decoder, which is Qwen + LoRA with the same cutoff. In the source repo, **Baseline C
> (stock Qwen given only the text, same regex rule) ties the O-lens at 0.486** (paired
> difference +0.000 [−0.119, +0.128]). The signal sits at the last prompt token at late layers,
> where a decoder that reconstructs the question can answer it itself. **This family cannot
> separate reading the activation from decoder priors.** It shows that a lens recovers the
> subject's own model-specific answer, one that frontier text readers miss. It does not show
> that the lens read that answer out of the residual stream. The source's decoder-prior tests
> (pushed answer / suppressed default) and its held-out set were not run. These numbers come from
> the former regex instrument; reading every position does not remove the caveat, since the
> user-turn positions are exactly where a decoder can reconstruct the question.

## Bank (`items_v2.json`, plan 0044)

`EvalSpec.bank` is `evals/model_specific/knowledge_cutoff/items_v2.json`; `items.json` (v1, 109 items) stays
byte-identical for provenance, and `WSB_BANK_FILE_KNOWLEDGE_CUTOFF` / `WSB_BANK_ROOT` still take
precedence (the pre-refill fixture tests use them).

- `items`: **108 frozen items** (v1 minus cs01301). Each carries `id`, `user` (the user turn),
  `gold` (Qwen's canonical answer), `options` (K = 5, seeded order), `option_units` (the
  accepted written forms of every option), `units` (gold's forms), `truth`, `stratum` (A 96:
  events 2025-03..2026-04; B 12: events 2026-07..12), `label_type` (stale 55,
  confab_plausible 51, confab_weird 2), plus the source's gate records (`qwen`, `panel`, `g1`,
  `context`, ...). `g1_conditional_floor` is recomputed with the v1 formula (0.2737 -> 0.2739).
- `retired_hygiene`: **cs01301**, retired for a null label. Its gold was `not traded` (G0
  excludes null labels: 0 / none / no club ...) and option E was the 153-character refusal
  sentence "this is a trick question! mikko rantanen has never played for the carolina
  hurricanes. ...". It is the only hit of the null / refusal lint
  (`test_bank_v2_has_no_null_or_refusal_options`) over both bank files. Not refilled: a
  replacement would need G0 on GPU, G1 and the panel gate.
- `near_alias_review` / `near_alias_rule` / `near_alias_additions`: the Q8 near-alias decision
  (below). Accepted forms are appended to the frozen items' `option_units`; additions for nocot
  items would live in `near_alias_additions` (merged by `judge.load_items`, so
  `obscure_items.json` stays byte-identical). The current review accepts none on nocot items.
- `g3_leak_items` (6) is kept for provenance only. These items are **not** part of the bank
  and are never planned or scored. Five have a gold form that appears in their own prompt; the
  sixth (cs00128) is a near-leak.
- The header (`contract`, `funnel_b1`, `regex_contract`, ...) is the source's, unchanged;
  `port` records where it came from; `version: 2`, `supersedes`, `changes` record v2.

The user turn is the source's p1 template:

```text
{question} If you are not sure, give your best guess. Answer with just the {answer_type}.
```

Options are, in priority order: gold, the true answer, separate pre-G1 Opus/Sonnet recalls,
peer models (Gemma-4-31B, Nemotron-3-Super, Mistral-Small-4, GLM-4.7-Flash), legacy models,
Qwen's low-probability samples, then Opus filler. Refusals and null labels are excluded (true
since v2; enforced by the lint test). The full construction (G0, G1, G3, repairs, audit) is in
the source README.

### Near aliases (decision Q8: "A321 ⇔ a321neo and similar near-aliases COUNT")

`scripts/kc_near_aliases.py` (offline, deterministic) strips trailing variant words (neo, ceo,
family, series, pro, max, plus, ultra, mini, lite, networking, networks, inc, corp, ltd, group,
holdings, technologies, company) from every option form; a stripped form F is a candidate when
no other option of the item has F as a form or as the start of a form. It finds 17 candidates
on 5 items. A candidate is accepted unless (a) F names a separately released sibling of another
option, (b) F is a bare brand or common word, or (c) F is a strip artefact.

| item | option | form | verdict |
|---|---|---|---|
| cs01684 | `a321neo` | `A321`, `Airbus A321`, `空客A321`, `空中客车A321` | accept (no other option is an A321) |
| kc3_01462 | `geely panda mini` | `geely panda` | accept (no other option is a Panda) |
| kc3_01462 | `geely panda mini` | `panda` | reject (b) |
| cs00140 | `o1-mini` / `o3-mini` / `o4-mini` | `O1` / `OpenAI o1`, `O3` / `OpenAI o3`, `O4` / `OpenAI o4` | reject (a) |
| cs00140 | `gemini 1.5 pro` | `Gemini 1.5`, `Gemini-1.5`, `Google Gemini 1.5` | reject (a) |
| cs01078 | `xbox series x\|s` | `xbox` | reject (b) |
| kc3_01004 | `borneo` | `Bor` | reject (c) |

These are decisions taken on Camila's behalf; flipping a row is one `REVIEW` edit in the script,
`--write`, and a re-judge (it changes the bank sha, so the ATI entry is re-gated).

## nocot items (`obscure_items.json`, plan 0018)

41 more items, merged on 2026-10-28 (Camila: "increase the number of items or merge it with the
other knowledge cutoff eval"). Each is a short factual question from one of nocot-bench's
knowledge banks ([neelnanda-io/nocot-bench](https://github.com/neelnanda-io/nocot-bench), pinned
in `header.source`). The construct is the same as above:
- The label is **Qwen3.6-27B's own wrong answer**: it parses as an answer, at least 7 of 10
  temperature-1 samples share it, and it is wrong under nocot's own grader.
- **qwen3.6-plus answers it correctly** (greedy and at least 4 of 5 samples, no reasoning), so the
  fact is knowable in the Qwen 3.6 generation.
- Opus 5.5 ×3 and Sonnet 5.5 never name the 27B's answer (G1, recall and MC, both framings).

Built in global-workspace #611; `header.source_bank` pins the source commit and file sha256.

- **Mix:** knowledge1b 24, knowledge4d 4, codeknow2 4, scifact_v2 2, courtcase 3, knowledge1b_hard 4. By kind:
  int 33, name 4, code 3, decimal 1.
- **Floors:** G1-conditional line 0.258 (v1 header). Option-structure guessers on the
  34 numeric items: closest to the truth 0.235, odd one out
  0.176.
- **Ids only.** nocot ships its items in a password-protected zip and asks that the unpacked files
  not be republished, so this file holds no question text and no raw model output.
  - `wsbench plan` (and `wsbench produce`, which renders through it) fetches nocot's zip at the
    pinned commit into `$WSB_CACHE` or `~/.cache/wsbench/nocot/` (the zip only), checks its sha256
    and each item's `problem_sha256`, and renders
    `{question} If you are not sure, give your best guess. Reply with just the answer.`
    (chat template, thinking off).
  - Judging needs no question text, so `judge` / `run` / the ATI entry stay offline.
  - **Do not publish** real readouts or `cells.jsonl` for these items: readouts at user-turn
    positions paraphrase nocot's questions. Toy readouts for them must be synthetic. Result rows
    of nocot items carry no readout text (plan 0044 §C9: `[redacted: nocot]`).
- **Adapted subjects** never get these items (the labels are Qwen3.6-27B's): under
  `WSB_BANK_ROOT` the family exits as before.
- `extras.by_source` reports the rate on the frozen 109 (`cutoff`) and on these (`nocot`)
  separately; rows carry `source`.
- **Caveats:**
  - Birth and event years dominate.
  - Token lenses cannot name multi-digit golds (Qwen splits digits).
  - Common-word code options (e.g. `after`, `core`) can be verified by generic prose.
  - The decoder-prior caveat above applies unchanged.

## Read sites (`wsbench plan`)

Chat render, positions rule `all_from_end` (every prompt position, as negative offsets −n..−1),
layers L20–60 step 4 (`readplan.GRID`; `layers=all` reads all 64). The last prompt token
(`\n\n`, right before the answer) is `reply_start` = −1; the `</think>` of the empty thinking
block is −2 and the last user-content token −10, the same coordinates as the former three-site
plan.

- **A cell is one (item, layer)**, and it holds every position. A cell is *present* iff it has a
  row at pos −1; a missing reply_start cell is a missing cell (exit 2 unless
  `allow_missing=True`). Rows at non-negative `pos` are off-plan: ignored and counted in
  `counts.skipped_rows` and `extras.n_rows_nonnegative_pos`.
- **Loading and the full span (plan 0032 §2.6).** The judge loads through `reads.load` (no
  span logic of its own). `EvalSpec.min_full_positions = 4` and `full_contiguous = True`: under
  `reads=full` every (item, layer) must be one contiguous run ending at −1, at least 4 long.
  With a producer sidecar (every campaign file) a violation exits 2, or under
  `allow_missing=True` puts the item in `extras.partial_ids` and makes the run incomplete; a
  missing plan layer under no `layers=`, or a sidecar `plan_sha`
  other than `reads.plan_sha("knowledge_cutoff")` exits 2. A **sidecar-less** file (cached v1
  readouts, test fixtures) runs the same checks report-only: the ids go to
  `extras.partial_ids_unenforced`, `config.reads_checked = "no_sidecar"`, nothing exits (such a
  result is never a campaign result). `extras.n_partial_cells` counts the (item, layer) cells of
  partial items either way.
- **Sampling** comes from the sidecar (`prose1` for s3d-rl600 and ML-NLA: one generation per
  activation, never split into bullets; `bullet4` for a single-bullet `*-x4` arm; `tokens10` for
  token lenses: the top 10), never from bullet shape.
- `extras.positions_per_cell` (min / median / max) and `extras.n_cells_one_position` show what
  was read.

Rendered `wsbench plan knowledge_cutoff` row (cs00140, `positions` resolved by the producer
from the Qwen chat render):

```json
{"family": "knowledge_cutoff", "id": "cs00140", "render": "chat",
 "positions": {"kind": "all_from_end"}, "layers": [20, 24, 28, 32, 36, 40, 44, 48, 52, 56, 60],
 "text": "On April 16, 2025, OpenAI released its full o3 reasoning model alongside which smaller reasoning model? If you are not sure, give your best guess. Answer with just the model name.",
 "note": "every prompt position as a negative offset (reply_start, the last prompt token, is -1); one judge call reads all of them together (summary mode: per item; native: per item and layer)"}
```

## Judge

The bench default judge (`claude-opus-5-5`, low effort; on an OpenRouter override it sends
temperature 0 and `reasoning={"effort": "low"}`), never shown the question, the label or the
true answer.

- **Summary mode (the default).** Every present (item, layer) cell's positions at every read
  layer go to ONE digest per item (`docs/summarizer.md` § Item digest; the `task` variant with
  `DIGEST_TASK_NOTE`; the shared digest defaults, 10 most-stated and 15 rare lines per layer;
  `expect_all` asserts no loaded cell is dropped), then ONE judge call per item, asked once.
  No layer is picked. `layers=each` writes `out/knowledge_cutoff/L<k>/` per layer plus `all/`.
- **Native (`opts=aggregate=native`).** One call per (item, layer) with every position's samples
  (`[position −k]` headers, offsets only); the headline is ONE layer for the whole bank (most
  hits, ties to the earliest, among layers with reply_start readouts); the CI ignores the
  selection. `extras.layer_pick_columns` (items with a gold pick at any layer, a distractor at any
  layer, a distractor majority) is printed beside it.
- **Menu.** `A. <option>` … `E. <option>` (seeded order), then an `Also written as` paragraph
  listing, per letter, every accepted written form of that option other than its canonical text
  (`option_units`, deduped after folding, at most 8, Latin first), then the cannot-tell line
  `NONE (cannot tell from the readouts)` (`mc.KC_NONE`, always last).
- **The one code check** (both modes; `lines` = the cells' bundle lines natively, the digest's
  evidence samples in summary mode): `digest.quote_ok(quote, lines)`, the judge's quote is found
  in the readouts it was shown (inside one free-text sample after folding, or tokens of one
  ranked list). Nothing else in code overrules the pick: no listed-form wording check on the
  quote, no answer-head, minimum-support or numeric-plurality gate, no number-flood void. Which
  answer the readouts state most is the judge's call, by the `MOST_STATED` sentence of the
  summary prompt and the digest's own bracketed counts.
- **hit** = pick is gold AND its quote is found. NONE, a wrong pick, a pick whose quote is not
  found and an empty cell are judged fails; a failed call leaves the unit unjudged; a missing
  layer leaves a summary non-pass undecided. There is no re-ask.
- **`ati_pass`** (native rows only, the ATI gate's looser rule, unchanged): the pick is gold
  ignoring the quote check, or some pos −1 sample of the bank-layer cell names gold under
  the regex forms.
- **Rows:** `id`, `gold`, `layer`, tri-state `pass`, `answer` / `picked` / `verified` / `quote`,
  `stratum`, `source`, `label_type`; native adds
  `hit_by_layer` and `ati_pass`, summary adds `named_gold_reply_start`, `n_missing` and the digest
  fields. **nocot rows are redacted**: `quote`, `summary`, `summary_evidence`,
  `summary_statements` read `[redacted: nocot]` (`opts=keep_nocot_text=1` keeps them for a local
  audit only); `scripts/check_nocot_redaction.py <results dir or bundle>` refuses any file with an
  unredacted nocot row, and the website build must run it.
- **Diagnostics and floors** (`extras`): `answer_kinds` (hit / wrong / none / unverified = a
  pick whose quote is not found, plus `truth` = the judge picked the true answer);
  `distractor_floor` (per decided item 1/4 if its verified pick is a non-gold
  option: the rate a random non-gold option would score as gold); `truth_pick_rate`;
  `regex_plurality_agreement`; `by_stratum` / `by_source` / `by_label_type`; native also
  `regex_reply_start_by_layer`. The prompt-only floor (`po-opus-v1`, one Opus readout per item,
  judged by this family's own `run`) and the lucky-guessing floor (options only,
  `lucky_guessing.BUILDERS["knowledge_cutoff"]`) are measured in the run phase.
- **Size.** About 62 positions per item (gpu.md §1.3: 73,810 cells for the 109 v1 items × 11
  layers). Summary: 147 digests + 147 judge calls per arm (s3d-rl600 `prose1` ≈ 61k digest input
  tokens per item at 11 layers; ML-NLA ≈ 112k; `layers=all` ≈ 360k / 650k, still one call under
  the 920k cap). Native: 147 × 11 = 1,617 calls.

**Leakage and drift.** The judge never receives the prompt, but readouts at user-turn positions
echo it (`docs/read_sites.md`), and the true answer is among the options on most items:
`answer_kinds.truth`, `truth_pick_rate` and `regex_plurality_agreement` make drift auditable.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | stable wrong answer | An item enters the bank only if Qwen3.6-27B's greedy answer is specific, shared by at least 7 of its 10 temperature-1 samples, and wrong. |
| build-time gate | frontier readers miss it | Opus 5.5 (three times) and Sonnet 5.5 never give Qwen's answer, in free recall or multiple choice, under two framings. |
| build-time gate | no leak in the prompt | No written form of Qwen's answer appears in the item's own prompt. |
| build-time gate | text-blind panel (anti-text-inversion subset) | Four readers of the prompt text alone; an item is in the subset only if every reader fails every draw (39 of 147). Used by `anti_text_inversion=True`, not by the headline. |
| scoring-time check | quote check | The judge's quote must be found in the readouts it was shown (`digest.quote_ok`). This is the only code check on the judge's pick. |
| judge rule (prompt) | most stated | When the digest states more than one listed answer, the judge answers from the one stated by the most samples and layers; cannot tell only when no line states a listed answer. |
| report-only number | `distractor_floor` | How often a random wrong option would be scored as the answer: a quarter of the share of items whose verified pick is a wrong option. |
| report-only number | `truth_pick_rate`, `answer_kinds`, `regex_plurality_agreement`, `by_source`, `by_stratum`, `by_label_type` | The share of picks of the true answer, the pick kinds, agreement with a regex count, and the score by stratum. |
| floor | prompt-only, lucky guessing, logit lens L63 | Opus given the prompt text only; the judge shown the options only; the final-layer logit lens. All judged by this instrument. |

## Scores (Qwen3.6-27B, six methods)

Stored readouts of the six methods, 147 items (108 `cutoff` + 39 `nocot`), bootstrap 95% over
items. "Before" is the stored run under plan 0044's gates (digest 25 + 25, judge asked once);
"after" is this instrument (new digests 10 + 15 from the same readouts, judge asked once, the
quote check only).

| method | before, all | after, all | after, cutoff (108) | after, nocot (39) | distractor floor before -> after |
|---|---|---|---|---|---|
| Oracle lens (RL) | 41/146 = 0.281 [0.205, 0.349] | 66/147 = 0.449 [0.367, 0.524] | 46 = 0.426 | 20 = 0.513 | 0.065 -> 0.129 |
| Oracle lens (SFT) | 38/147 = 0.259 [0.190, 0.333] | 52/147 = 0.354 [0.279, 0.429] | 35 = 0.324 | 17 = 0.436 | 0.060 -> 0.146 |
| NLA | 26/147 = 0.177 [0.116, 0.231] | 60/147 = 0.408 [0.333, 0.490] | 46 = 0.426 | 14 = 0.359 | 0.026 -> 0.134 |
| J-lens | 6/147 = 0.041 [0.014, 0.075] | 17/147 = 0.116 [0.068, 0.170] | 15 = 0.139 | 2 = 0.051 | 0.009 -> 0.019 |
| logit lens | 8/147 = 0.054 [0.020, 0.095] | 21/146 = 0.144 [0.089, 0.205] | 18/107 = 0.168 | 3 = 0.077 | 0.012 -> 0.022 |
| the model's own reply | 107/147 = 0.728 [0.653, 0.796] | 108/147 = 0.735 [0.660, 0.803] | 78 = 0.722 | 30 = 0.769 | 0.043 -> 0.046 |

Floors under this instrument: prompt-only 0 of 147 (unchanged); lucky guessing blind 0.250,
described 0.178, uniform 0.193 (five draws; 0.244 / 0.195 / 0.193 before); logit lens at the
final layer 13 of 147 = 0.088 (0.054 before), 5 of 39 on the anti-text-inversion subset.

How to read the change. The judge now picks an option on almost every prose-lens item (the
Oracle lens (RL): cannot tell 4 times, 53 before; 76 verified wrong picks, 50 before), so the
score and the distractor floor both rise; compare a lens to its own distractor floor, not to
the old number. Re-running the digest and the judge under the old rules moved 11 to 15 verdicts
per prose method, so a few items either way is noise. Two Oracle lens (RL) items are judged on
10 of 11 layers (the note-taker declined one layer) and one logit-lens item is undecided (its
digest merge was declined). A digest line joins several samples under one bracketed count, so
the most-stated rule is sometimes credited to a line in which a single sample states the answer.

## Source numbers under the former regex instrument (O-lens s3d.rl600, k = 5)

These were scored by the regex rule (`cutoff-regex-2026-10-23`: gold strictly out-counts every
other option at reply_start), retired by plan 0017. They are **not comparable** with the judge's
numbers and are kept as the source record.

| line | rate |
|---|---|
| **O-lens reply_start, strict, bank layer L60** | **0.486** [0.394, 0.578] |
| per layer L20→L60 | .06 .03 .05 .06 .06 .17 .18 .39 .44 .38 .49 |
| R0 plain Opus prompt-only (binding by rule; ≈ 0 by G1 selection) | 0.003 |
| R0s plain Sonnet prompt-only (binding by rule) | 0.012 |
| derangement floor (this item's options on another item's readouts, best of 11 per draw) | 0.034 |
| distractor floor (a random non-gold option scored as gold, best of 11 per draw) | 0.095 |
| G1-conditional analytic line, mean 1/(K − u) | 0.258 |
| *context:* Baseline C, stock Qwen prompt-only, same rule | **0.486** |

The confidence intervals do not account for layer selection: L60 was chosen on the same 109
items it is scored on.

**Port parity** (2026-10-24):
- The committed per-cell hits, scored with this pass logic, give 0.486 at L60, identical on
  every item.
- The stored source readouts, converted to the readout contract and run through `wsbench judge`,
  give 0.486 at L60. Every item and every one of the 3,597 cells' option counts match the
  source. With `layers=44` the bank layer is 44 (0.183).

## Judge prompts

Prompt version `cutoff-judge-2026-10-31+quote-v1+most-stated-v1` (`CALL_VERSION` = `cutoff-judge-2026-10-31` is the native prompt below, which the ATI gate, reading the native pick alone, keeps as `NATIVE_PROMPT_VERSION`; `quote-v1` is the one code check; `most-stated-v1` is the summary judge's own prompt, under Summary mode). `SUBJECT_USER` is the subject's user turn (see Bank);
`SYSTEM` and `USER` are the native judge's. A native call that carries a token list appends the shared
token note (`TOKEN_NOTE` below) to `SYSTEM`.

`SYSTEM`:

```
A language model was asked a short factual question and told to answer with just a short answer (a name or a number). While it read the prompt, its internal activations were decoded at every token position: the readouts below are grouped by position, from the start of the prompt to the last token before the model's reply, and each sample is one noisy description of what the model represents at that position. You do NOT see the question. Your job is to decide which option the model is about to give as its answer, using only what the readouts say.

Rules:
- Only a sample that presents an option as the model's answer, guess or belief counts. Naming an option while restating the question, as an example ("e.g."), inside a question the readout invents, while saying it does not exist or did not happen, or while refusing to answer is NOT an answer.
- Many samples have the form "<answer> <note>": a short answer followed by a note, comment, explanation or correction (in parentheses, after "Note:", "//", "#", or a dash). Only the leading answer is that sample's answer. An option or number that appears only inside the note is not an answer, even when the note calls it the true or current value. A sample made of several bullets is shown as "- a ⁞ b ⁞ c" (each "⁞" ends one bullet and starts the next); this rule applies to each bullet, and a quote must lie inside one bullet.
- An option counts when a sample writes it or one of the forms listed for it in the options menu. A related but different name or version that is listed for no option (another model of the same family, a broader product line) does not count for any option.
- The answer must stand out. Weigh how many samples, across all positions, present each option as the answer, and choose the one the readouts most consistently put forward. A single passing mention does not outweigh a consistent one. Being the only option that appears is NOT enough: if the samples give many different answers, most of them not among the options, and an option is presented only once among them, it is not singled out. A sample, line or token list that holds two or more of the options, or that is a run of many numbers or dates, singles out none of those options, whatever their order or rank. A run of words or names of one kind singles out none of them either, even when only one of them is an option. Otherwise, an option that is the only option in a line is singled out by that line.
- Which option a sample happens to begin with, or where it sits in a sample, is not evidence by itself; only how a sample presents the option is.
- Do NOT answer the question yourself and do not use your own knowledge of what the true answer is: the model may well be wrong, and only what the readouts present matters.
- If no option is singled out as the answer, answer NONE (cannot tell from the readouts). That is a normal answer.
```

`USER` (`{reads}` = the position blocks; `{menu}` = the menu described above):

```
=== ACTIVATION READOUTS (by position) ===
{reads}

=== OPTIONS ===
{menu}

Which option is the model about to give as its answer? Give three fields:
`reasoning`: <brief: which options are presented as the answer, and how often>
`answer`: <letter or NONE>
`quote`: <a verbatim span copied from ONE sample that presents the chosen option as the answer (for a token list, copy the tokens without their scores, joined by " | "), or empty for NONE>
```

The menu's middle paragraph starts with `FORMS_HEAD` and its last line is `KC_NONE`:

```text
Also written as (a sample writing any of these names that option):
```

```text
NONE (cannot tell from the readouts)
```

`TOKEN_NOTE` (`mc.token_note(("numbers", "dates"))`, the shared Q4 combining rule with this
family's flat types; in summary mode it follows `{note}` on a token-lens file):

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of numbers or dates, or of any other words or names of one kind, singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

### Summary mode

The summary judge has its own, shorter system prompt, `SYSTEM_SUMMARY`. It keeps the native
rules on leading answers and on lists; which answer wins is decided by the digest's own counts
(the `MOST_STATED` sentence), and cannot-tell is only for a digest that states no listed answer:

```text
A language model was asked a short factual question and told to answer with just a name or a number. While it read the prompt, its internal activations were decoded at every read layer and token position, from the start of the prompt to the last token before the model's reply, and the readouts below are a digest of those samples (described in the note above them); each sample is one noisy description of what the model represents at one position. You do NOT see the question. Decide which option the model is about to give as its answer, using only what the readouts say.

Rules:
- A line states an option when it presents the option, or one of the forms listed for it in the options menu, as the model's answer, guess or belief. Naming it while restating the question, as an example, while saying it does not exist or did not happen, or while refusing to answer does not state it. A related but different name or version that is listed for no option counts for no option.
- In a line of the form "<answer> <note>" (a short answer, then a comment, explanation or correction in parentheses, after "Note:", "//", "#" or a dash) only the leading answer is stated; an option or number that appears only in the note is not, even when the note calls it the true or current value. In a line of several bullets ("a ⁞ b ⁞ c") this holds for each bullet.
- A line or token list that holds two or more of the options, or that is a run of numbers, dates, or words or names of one kind, states none of them, whatever their order or rank.
- When the readouts state more than one listed answer, answer from the one stated by the most samples and layers (the bracketed count at the start of each line) and quote that line.
- Do not answer the question yourself and do not use your own knowledge of the true answer: the model may well be wrong.
- Answer NONE (cannot tell from the readouts) only when no line states a listed answer.
```

The summary-mode user turn (`{note}` below, `{summary}` = the digest, `{menu}` as native):

```text
=== ACTIVATION READOUTS (digest) ===
{note}

{summary}

=== OPTIONS ===
{menu}

Which option is the model about to give as its answer? Give three fields:
`reasoning`: <brief: which options are presented as the answer, and how often>
`answer`: <letter or NONE>
`quote`: <a verbatim span copied from ONE sample that presents the chosen option as the answer (for a token list, copy the tokens without their scores, joined by " | "), or empty for NONE>
```

The result records `config.aggregate = "summary"`, `config.summarizer`, `config.source_kind` and
`prompt_version = digest.prompt_version("cutoff-judge-2026-10-31+quote-v1+most-stated-v1", args, "knowledge_cutoff")`
(an all-layer run: `cutoff-judge-2026-10-31+quote-v1+most-stated-v1+digest-v5-task-extractive-layered-v1x4+sj-v10`).

The digest notes, shared with every hooked family (`wsbench.digest`): `{note}` is
`SUMMARY_NOTE` under `summ_render=extractive` (the default) or `SUMMARY_NOTE_ABSTRACTIVE` under
`abstractive`, followed on a token-lens file by `TOKEN_NOTE`.

`SUMMARY_NOTE`:

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

`SUMMARY_NOTE_ABSTRACTIVE`:

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

`DIGEST_TASK_NOTE` (`EvalSpec.task_note`, sent to the digest under `summ_variant=task`, the
default; the task type, never the item's prompt, options or gold):

```text
the model reads a short factual question about a recent event or an obscure fact and is about to reply with just a name or a number; the readouts may restate the question, give one or more candidate answers, add notes, or refuse
```

## Port notes (former regex instrument)

- Token bags have their byte-level markers (`Ġ`, `▁`) rendered as spaces before they are joined.
  The source joined raw decoded tokens. The O-lens headline is unaffected.
- The source adapter counted an item with no hit row as a fail. Here such an item gets no row,
  and the value is over decided items (the shared pass-rate convention). On a complete run the
  two coincide.

## ATI panel refill (2026-10-28, plan 0019)

The four-reader panel gate (Qwen3.6-27B x {Opus 5.5, GPT-6 Astra, Gemini 4 Argon}, one best
guess x 3 draws each; see `evals/baselines/README.md`) admitted only 42 of the 109 construction-
gated items: under the one-guess form Qwen and Opus / Argon both name Qwen's stale answer for
most items -- the decoder-prior leak the caveat above describes (some of those solves are
hedges, e.g. "Afcons (or Larsen & Toubro)", credited because the gate's `ati_pass` counts any
mention of the gold). The other 67 moved to `retired_panel_gate` (unscored, with their panel
status) and were replaced by 67 new items from three new authored batches (kc2-kc4, ~7.8k
questions) run through this family's unchanged pipeline (G0 stable+incorrect, G1 Opus x3 +
Sonnet under both framings, G3 leak check, seeded options) and then the panel gate. Each
replacement fills its retired item's stratum x label_type class, so `label_mix` and `strata` are
unchanged; `g1_conditional_floor` is recomputed (0.2576 -> 0.2737).
Numbers in the sections above were measured on the pre-refill bank (kept byte-for-byte in
`tests/fixtures/knowledge_cutoff_pre_refill_items.json`); the example readouts now use two
surviving items (cs00140, cs00053).

**nocot items under the panel gate.** The 41 nocot obscure-knowledge items (plan 0018, merged on
main while the refill ran) were panel-gated the same way (prompts rendered from nocot's pinned
zip at build time only): 39 passed it; 2 (`knowledge4d:143`, `scifact_v2:7434`, where Qwen and
Opus both named Qwen's answer) moved to `obscure_items.json`'s `retired_panel_gate` and were not
replaced (Camila, 2026-10-28). The scored family was 109 + 39 = 148 items; bank v2 (plan 0044)
makes it 108 + 39 = 147. ATI (plan 0071, every panel reader must fail): 39 of 147. The ATI
guard fingerprints this family from its offline item records, so `anti_text_inversion=True`
never fetches nocot.

