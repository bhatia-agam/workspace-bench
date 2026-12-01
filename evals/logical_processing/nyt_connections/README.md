# nyt_connections

*New in plan 0062 (2026-11-02); judge rule of plan 0099 (2026-11-20, `nyt-mc-2026-11-20`: a
candidate needs its connection stated; a list of words alone is cannot tell). Pilot of record: global-workspace branch
`camila/connections-feas`, `docs/project/experiments/connections/README.md` (follow-ups 5–6) and
its fresh-context `AUDIT.md`. Group: model-specific.*

Qwen3.6-27B (chat, thinking off, no system prompt) is shown a NYT Connections puzzle (16 words, to
be sorted into 4 groups of 4 that share a connection) and answers with **member words only**: "Do
not name or explain the connections". A follow-up turn then asks it to name the connection it had
in mind for each of its four groups; that name is the **label**. The lens reads the prompt **from
the 16 words to its end** (from "Words:" on), before Qwen writes anything. For each of Qwen's
groups (a **slot**): does a line of the digest of the readouts **state** the connection of
**Qwen's** label, among five labels of competing groupings of the same puzzle's words (Qwen's, the
NYT label, red-herring labels)?

> **Since plan 0131 (`nyt-mc-2026-11-20+own-words+five-options`; Agam).** Four changes, none to
> the judge's system prompt:
> 1. **The five-option bank: five options, all about the puzzle's own words.** The first bank showed 3 labels on 55
>    of the 89 headline slots, and every list held one label taken from another puzzle, which is
>    off topic once the digest is about this puzzle's words. The other-puzzle label is gone and
>    red-herring labels fill each list to five (see The five-option bank).
> 2. **Read from the 16 words on.** The first bank was read at the last 12 tokens (" nothing", " else",
>    ".", the chat markers), none of them a word of the puzzle.
> 3. **A quote of only puzzle words does not count.** A Qwen pick whose quote holds nothing but
>    the puzzle's own 16 words (a member word, a list of member words) is scored cannot-tell,
>    even when Qwen's label contains that word (`judge.own_words_only`).
> 4. **The quote check tolerates punctuation and asks once more for a quote.** A quote that
>    differs from its line only in punctuation is found; a Qwen pick whose quote is still not
>    found is asked once more for the quote only (the option stays the first answer's).
>
> Every nyt_connections number measured before this stamp is on the first bank's lists and read
> positions and is not comparable.

## Checks and gates

| when | check | what it does |
|---|---|---|
| build time | stability | A slot is a headline slot only if Qwen forms that exact group in at least 12 of 16 samples. |
| build time | red-herring rules | A red herring is a wrong group of four of the puzzle's words that shares at least 2 words with the slot's group and is no NYT group. Its label is never an NYT group name of the slot's own puzzle, a label of Qwen's other groups, or a label from another puzzle. |
| build time | same-meaning check | A red herring that names the connection of Qwen's label, of the NYT label or of a herring already kept is dropped (one Opus call per pair set, the `EQUIV` prompt). |
| build time | no NYT text | The builder asserts that no committed string equals an NYT group name; such labels are stored as references. |
| scoring time | quote check | On a Qwen pick, the judge's quote must be found in one line of the digest it was shown (`digest.quote_ok`, or the same text without punctuation: `judge.quote_found`). If it is not, the judge is asked once more for the quote only; if that quote is not found either, the pick is scored cannot-tell (`unverified`). |
| scoring time | own-words check | On a Qwen pick, a quote that holds only the puzzle's own 16 words is scored cannot-tell (`own_words`; `judge.own_words_only`). |
| report only | partner null, continuation floor, word-masked digest | The same question on another puzzle's digest, on the slot's four member words alone, and on the digest with every puzzle word blanked. |
| report only | prompt-only, direct-guess, options-only and logit-lens floors | See Floors. The bar is the prompt-only floor. |

`extras.checks` counts, over the headline slots, how often each scoring-time check decided the
verdict (`unverified`, `own_words`) and how often the re-ask supplied the quote (`requoted`).

> **The judge's rule since 2026-11-20 (plan 0099, `nyt-mc-2026-11-20`; Camila): a candidate needs
> its connection stated; a list of words alone is cannot tell.** A candidate may be picked only
> when a readout line names its connection, in the candidate's own words or as a clear paraphrase
> of the same connection ("things you do with a mouse" for `MOUSE ACTIONS`). A line that only
> lists words (puzzle words, members, examples) states no connection, however well the words fit
> a candidate: the judge must not work out what listed words have in common, and answers "cannot
> tell from the readout". A line that names a connection and also lists words supports the
> candidate with that connection. A definition or gloss of ONE word states that word's meaning,
> not the group's connection, and supports no candidate unless it also names the connection. In a ranked token line, only tokens that spell the connection's
> own name or a paraphrase state it; member tokens never add up to one. The verdict code, the
> quote gate (verbatim-only, on a Qwen pick), the stable-slot rule, the partner null, the masked
> ablation, the row schema, the bank and the read plan are unchanged; so is the digest
> (`DIGEST_TASK_NOTE` and the digest cache keys), so old digests replay and only the MC calls are
> re-asked.
>
> **Why (re-vet of 2026-11-20; 70 cells re-judged blind on the four lenses' fast-v2 runs).** The
> old prompt (`nyt-mc-2026-11-02`) also counted readouts "that group words under" a candidate,
> which let the judge infer a connection from a word list. Under it the continuation floor (the
> slot's four member words as the only evidence, same judge) passed 9 to 12 of the 25 stable fast
> slots, against 9 to 11 for the lenses, and 8 of the 11 s3d passes were also continuation
> passes: a pass mostly showed that the lens carries the words the model writes next. The re-vet
> also found a false fail (the judge picked a candidate on a line that only lists member words,
> "Click, scroll, hover" → `MOUSE ACTIONS`, over a line naming the model's own connection) and
> two J-lens false passes on a single token line.
>
> **Every nyt_connections number measured before 2026-11-20 is on the old instrument and is not
> comparable** with a `nyt-mc-2026-11-20` number: the Results table, the bar read-out and the
> pilot below, and any floor entry still stamped `nyt-mc-2026-11-02` (see Floors).
>
> **Known limit of the token-line rule.** The judge prompt credits a ranked token line only when
> tokens of that line spell the connection's name or a paraphrase; read literally, that excludes
> a name spelled across ADJACENT positions' lines, which the shared token rule otherwise lets a
> judge join. The sentence is left as validated (changing it needs a new stamp, a new validation
> run and re-frozen floors), so a token lens may be under-credited on such slots.

**Decision (§0, Camila 2026-11-02): the bar is to beat the prompt-only baseline** ("we just want to
beat a prompt only baseline, i don't care whether the qwen option is picked more than nyt
answer"). The continuation floor and the slot-0 (next-text) concentration are **reported, not
gating**: the family is registered whatever they show, with both numbers beside the headline.
**This overrides the bench's general "low continuation floor too" guidance for this family.**

> **Caveat (read before using the number).** In the pilot the effect sits almost entirely on slot
> 0, the four words Qwen writes next, and the lens never beat the continuation floor (a reader
> given only Qwen's four member words for the group). The family measures "the readouts carry the
> grouping Qwen is about to commit to, better than a reader of the prompt can predict it"; it does
> not show an unverbalised plan beyond the upcoming text. Read every headline beside
> `continuation_rate` and the slot-0 / slots-1–3 split. (This caveat describes the old instrument,
> `nyt-mc-2026-11-02`. Under the stated-connection rule the continuation floor no longer measures
> "the member words are enough": see Scoring, step 5.)

## The five-option bank (`items_five_options.json`), the registered bank

The first bank's puzzles, slots, member indices, stability and flags, byte for byte; only each slot's
`options` are new (`tests/test_nyt_connections.py` holds the two files against each other).
Built by `scripts/build_nyt_connections_five_options.py` from `items.json`.

- **Five labels per slot, one letter case.** Qwen's label (`qwen`), the NYT label the first bank kept
  for the slot (`gold`: the NYT group sharing the most words; absent when it names Qwen's
  connection), and red-herring labels (`alt`) up to five. Every committed label is upper case
  (84 of Qwen's labels in the first bank were the only mixed-case label of their list).
- **Red herrings.** The first bank's herring labels come first. More are written by Opus 5.5, one
  request per slot (`HERRING` in the builder: the puzzle, its solution and the slot's group go
  in; wrong groups of four of the 16 words come out, each sharing at least 2 words with the
  slot's group, each with a connection name). Code keeps a group only if it is four of the
  puzzle's words, shares at least 2 with the slot's group, and is neither that group nor an NYT
  group; its label must not equal an NYT group name anywhere in the mirror, a label of Qwen's
  other groups, or a label already on the list.
- **Same-meaning check.** The pilot's `EQUIV` prompt, verbatim, on Qwen's label, on the NYT
  label and on every candidate against the candidates after it; a herring that means the same
  as Qwen's label, the NYT label or a herring kept before it is dropped.
- **Dropped from the first bank.** The `foil` (a label Qwen gave on another puzzle) and every herring
  label equal to an NYT group name of the slot's own puzzle: the judge is not told which group
  is asked about, so a digest that states two of the puzzle's real groupings would make both
  look stated. For the same reason Qwen's labels for its other groups are never options.
- **Work files stay outside the repository.** The Opus replies hold puzzle words; the builder
  caches them in `--work` and rebuilds the bank from that cache with `--llm none`.

The rest of this section describes the first bank, whose rules the five-option bank inherits.

## Bank v1 (`items.json`), ids only

**No NYT text is committed.** The repo is public and the puzzle mirror carries no licence, so the
bank follows the ids-only pattern of plan 0018 (knowledge_cutoff's nocot items): the puzzle words,
member words and NYT group names exist only at plan time, in the user's local cache.

- **Source.** `wsbench.nyt` fetches `connections.json` from
  [Eyefyre/NYT-Connections-Answers](https://github.com/Eyefyre/NYT-Connections-Answers) pinned to
  commit `0c42b26054d4d9e2b1d8fc7b1599925a97fb1ec7` (2026-10-31, 1233 puzzles, the exact file the
  pilot used), sha256 `1bd17c9161c665dbdf2ea8011123a574b7e831cc6442fc7a73fd144d0371f534`. It is
  cached as that one file under `$WSB_CACHE/nyt/` (default `~/.cache/wsbench/nyt/`). A fetch or
  hash failure raises with the URL and both hashes. The puzzles are the New York Times'.
- **Offline boxes.** `WSB_NO_NYT=1` makes `readplan` return no rows for this family (like
  `WSB_NO_NOCOT`; part of `reads._env_key`), so every other family can still be planned. Judging
  DOES need the cached file (the judge resolves NYT labels and re-renders the plan rows for
  `plan_sha`); it is fetched once. Tests never fetch: `tests/conftest.py` stubs the module with
  synthetic words and group names.
- **Word order.** The 16 words in NYT order, shuffled by `random.Random(f"conn-{nyt_id}")` (the
  pilot's `make_puzzles.py`); `nyt.words(nyt_id)` reproduces it. The user turn is `PROMPT_MEMBERS`
  (below, verbatim from the pilot, pinned by a test) with `{words}` filled by `str.replace` with
  `", ".join(words)`, byte-identical to the pilot's `.format`.
- **Committed fields.** Header: `family`, `version: 1`, `frozen`, `source` (repo, URL, commit,
  sha256), `subject_model`, `answer_format`, `stability` (16 samples at T 0.7, top-p 0.95; a slot
  is stable iff Qwen's group is in ≥ 12/16 samples), `options` (the rule below), `read_positions`,
  `excluded`, `pilot` (global-workspace commit, pilot bank sha256 `7621e197…`), `contract:
  {native_langs: ["en"]}`, `counts`. Per item: `id` (`c<NYT number, 4 digits>`), `nyt_id`, `date`,
  and `mc`, one entry per slot: `slot` (Qwen's output order 0–3), `members` (**indices** into the
  shuffled 16, never words), `stability`, `stable`, `correct`, `gold_same`, `model_specific`,
  `overlap_with_nyt`, and `options`.
- **Options** (frozen from the pilot's post-audit sets): Qwen's label (role `qwen`); the label of
  the NYT group sharing the most words (`gold`); up to 2 red-herring labels sharing ≥ 2 words
  (`alt`; Opus-written herrings, NYT groups excluded); one other-puzzle Qwen label (`foil`). A
  distractor naming the same connection as Qwen's (near-synonyms included) was dropped by an Opus
  5.5 check (the pilot's equivalence filter, post-audit), so for a correct group the NYT option is
  usually gone. Each option is either `{role, label}` (committed text) or a **reference** resolved
  at load from the fetched JSON: `{role, nyt_group: k}` (the slot's own puzzle) or `{role, nyt_id:
  N, nyt_group: k}` (another puzzle; NYT categories recur, so references span the whole mirror).
- **Label-reference rule (the leak fix).** The builder folds every candidate label (`mc.fold` plus
  quote and whitespace folding):
  - a label equal (folded) to ANY NYT group name in the mirror is replaced by a reference (the
    slot's own puzzle first, else the lowest `nyt_id` carrying that name), for `qwen`, `alt` and
    `foil` alike;
  - an `alt` equal to the slot's `gold` is dropped (12 pilot slots offered the gold twice);
  - an `alt` that is another NYT group of the same puzzle stays `alt` but becomes a reference;
  - `qwen` and `foil` labels are Qwen's own follow-up names and are committed even when they quote
    a puzzle word (112 do; a single common English word is not the puzzle);
  - the builder asserts that no committed string folds equal to any NYT group name in the mirror
    and that every reference resolves.
  So bank v1 differs from the pilot bank only in the all-slot extras (option sets shrink where
  duplicates are dropped); stable and model-specific membership is unchanged (asserted).
- **Excluded** (recorded in the header): puzzles whose Qwen answer is not a partition of the 16
  words with all four groups labelled; puzzles whose red-herring groupings collide; slots that are
  unlabelled or keep fewer than 2 distinct distractors; and **30 puzzles whose pilot prompt-only
  summary Opus refused** (a selection made on a baseline; said here, not hidden).
- **Counts:** 335 puzzles, 905 slots; **89 stable slots** over the 80 puzzles that have one (the
  headline n); **25 model-specific** slots (stable, Qwen wrong, its label not the NYT connection).
- **Builder:** `scripts/build_nyt_connections_bank.py --pilot-bank <off-repo items_v1.json>`; it
  round-trips words, members-as-words and NYT labels through `wsbench.nyt` and asserts equality
  with the pilot bank. The no-NYT-text check over the committed bank runs in the builder and in a
  test that is SKIPPED unless the cached pinned mirror exists.

**Do not commit results for this family.** Readouts at the read positions paraphrase the puzzle,
and digests and quotes name its words and connections: never commit or publish real readouts,
`cells.jsonl`, digests or unredacted result rows for `nyt_connections`. Toy readouts
(`examples/readouts/nyt_connections.jsonl`) use synthetic words only. Result rows record picks by
role and slot, never label text (see Rows below).

**Synthetic example** (made-up words; no NYT content). Words: `BLIM, CRANDLE, DOSKET, FIBBLE,
GORPLE, HASKIN, JEMMET, KLOOP, LUSTRAM, MORBY, NIDGET, PLONTH, QUIBBET, RASKLE, SNORVEL, TWIDDEN`.
Qwen answers `KLOOP, MORBY, GORPLE, BLIM` first and later names that group "MOONS OF ZORB"; the
puzzle's own group with those words is "ZORBIAN PASTRIES". Slot 0's options (seeded order):
`MOONS OF ZORB` (qwen), `ZORBIAN PASTRIES` (gold), `GLIMMISH DANCES`, `THINGS THAT WUMBLE`,
`HIDDEN SNORV` (alt), `cannot tell from the readout`. The slot passes when a line of the digest
states `MOONS OF ZORB`, with a quote that is found in the digest and is more than puzzle words.

## ATI on an adapted set (plan 0088)

nyt_connections stays out of the registered strict-ATI subset (plan 0085). An adapted set's ATI
file may still hold a per-stable-slot entry for it (GLM-5.3: 21 slots). That entry is served only
with `anti_text_inversion=True ati_opt_in=nyt_connections` (`text_inversion.OPT_IN_ENTRIES`).
Otherwise the family is skipped as "off by default".

The per-model text-blind score of nyt_connections is not reported on the adapted sets until they
are gated again; their entries are kept and marked stale. GLM-5.3's entry (21 slots) was gated
under the previous instrument and read positions (plan 0131 changed the stamp and the read
rule), and the per-model gate needs readers that are no longer available (they were reached
through OpenRouter).

The entry's ids are stable-slot ids (`cNNNN|sK`). Given such `items=`, `judge.slot_scope` judges
the puzzles that hold them, and only the listed slots stay stable. The headline and `n_items`
are therefore exactly the subset. Every slot of an in-scope puzzle is still asked, so the extras
are subset extras and are not comparable with a full-bank run:

- unlisted stable slots count in `all_slots`, but not in `model_specific`, `slot0` or `slots1_3`;
- the partner-null pool is the in-scope puzzles.

A mix of slot ids and puzzle ids is refused, and so is an id that is not a stable slot of the
bank.

## Read plan

`wsbench plan family=nyt_connections`: one row per puzzle, chat render (thinking off, no system
prompt), positions `{"kind": "from_text_last_token", "text": "Words:"}` (from the ":" of "Words:"
through the last token of the rendered prompt: the 16 words, the answer-format lines, the chat
markers), layers `GRID` (20..60 step 4, 11 layers) or any requested set. On Qwen3.6-27B a puzzle
has 90 to 147 such positions (median 103). `min_full_positions=90`, `full_contiguous=True`
(`reads.check_full`). Until plan 0131 the rule was `{"kind": "last_n", "n": 12}`; readouts made
for it carry another `plan_sha` and are refused. The two paragraphs below describe those
readouts.

Readouts of record: `final-olens-rl600-x4` at GRID. The pilot's bench-producer readouts (same
render, positions and tokens; layers 0–63) may be cut to GRID and converted only if
`readplan.plan("nyt_connections")` equals the pilot specs field by field (re-key `key` → `id`,
keep absolute `pos`, sidecar with `sampling: "bullet4"`, `reader`, `layers`, `plan_sha`);
otherwise they are re-produced (~6 GPU-h).
**Path taken (2026-11-03):** conversion. `readplan.plan("nyt_connections")` rows were checked equal to the pilot specs (render `chat`, user text, `last_n 12`) for all 335 puzzles, then the pilot's bench-producer readouts (producer 3aa27ee, bench 0b7cba39; 64 layers) were cut to GRID, re-keyed `key` -> `id`, and stamped with `plan_sha` 259d4c5f…: 44,220 rows per arm (335 × 11 × 12), for final-olens-rl600-x4, final-olens-whitened-rl600-x4, mlnla64-rl2k, s3d-rl600 and jlens-public. Converter: global-workspace `scripts/feas/connections/to_bench_readouts.py`.

## Scoring (summary mode, the default)

The chain_intermediates per-slot MC pattern on the bench's v1.1.0 layered digest (x4 stage-2 budget since v1.1.1).

1. **Digest.** `digest.collapse` per puzzle with `EvalSpec.task_note = DIGEST_TASK_NOTE` (no
   gold, no words). The all-layer headline config runs `summ_layers=layered` (the v1.1.0 CLI
   default for every multi-layer config of a non-numbers family, `digest.resolve_layer_mode`; the
   family does not pin a layer mode): one digest per read layer (stored in `summ_store` and reused
   by every single-layer config), then ONE stage-2 summary of all the layer digests per puzzle
   (`layered-v1`, `summ_layered_x` default 4 since bench v1.1.1, 2 before), then the judge. A single-layer run keeps `union`
   (byte-identical to v1.0). `summ_numbers=0`. Summary mode never changes the denominator; an
   unsummarized puzzle makes all its slots undecided (`pass=None`).
2. **Per-slot MC.** For every slot in scope, one call (the headline rows are the stable slots; the others feed the all-slot extras) (`SYSTEM_MC` / `USER_MC`): the digest plus
   the slot's labels shuffled by `mc.seeded_shuffle(f"{id}-{slot}")` and `cannot tell from the
   readout` last (`mc.options_with_cannot`). Schema `nyt_mc`: `{"choice": int, "quote": str}`.
   "cannot tell" is a judged negative; an invalid choice or a failed call is undecided.
   **The rule (plan 0099):** a candidate needs its connection stated by one readout line (the
   candidate's wording or a clear paraphrase); a list of words alone is cannot tell.
3. **The two checks on a Qwen pick** (`judge.verdict`). *Quote check:* the quote must be found in
   `col.evidence[puzzle]` (for `layered`, the stage-2 digest's grounded lines) by
   `digest.quote_ok`, or by the same comparison without punctuation (`judge.quote_found`). A
   quote that is not found is asked for once more (`RETRY_LINE` appended to the same user turn,
   call key `<slot>|retry1`); only the quote of the second answer is read, so the option cannot
   change. Still not found: scored cannot-tell (`kind = unverified`). *Own-words check:* a quote
   whose words are all among the puzzle's 16 words is scored cannot-tell (`kind = own_words`).
   Neither check asks whether the quoted line relates to the picked label; that is the judge's
   call. The partner null, the word-masked ablation and the prompt-only floor run the same two
   checks (the null against the partner puzzle's lines and words).
4. **Partner null** (`extras.null_rate`; chain's `null_partner` pattern). The same MC on the
   digest of a seeded partner puzzle (`mc.seed_int(f"{NULL_SEED}|{id}|{slot}")`) whose folded
   labels (its Qwen labels and NYT names) are disjoint from the slot's resolved options; the quote
   gate checks the PARTNER's evidence. Caveats: the partner is drawn only from puzzles
   **summarized in this run** (it needs `col.evidence`), so the partner choice depends on which
   digests were served, and under `items=` (e.g. a 3-id smoke) the pool is that subset, so a slot
   may have no partner (no null for that slot).
5. **Continuation floor** (`extras.continuation_rate`, measured, not gating). The same MC prompt
   (`USER_CONT`) with the slot's 4 member words (from `wsbench.nyt`) as the only evidence: no
   readouts and **no quote gate** (there is no digest; the `quote` field is ignored). It keeps
   the same `SYSTEM_MC`, so since plan 0099 it is the judge's own rule applied to four bare
   member words, which state no connection: the floor now measures **how often the judge breaks
   the stated-connection rule on bare member words**, and should be about zero (plan 0099's
   validation gate: at most 0.05 on the 89 stable slots). A higher value means the judge is
   still inferring connections from word lists.
6. **Word-masked ablation** (`extras.masked_rate`; pilot audit must-fix 2). The digest with every
   puzzle word blanked (case-insensitive, word-bounded), same MC; the quote gate checks against
   the evidence lines blanked identically, so a quote spanning a blank is not failed spuriously.
7. **Rows and denominators.** Headline rows = **stable slots only** (one row per slot, `id =
   "cNNNN|sK"`, the puzzle id in a separate `puzzle` field; `pass` True / False / `None`).
   Non-stable slots write no result rows; their picks go only into the extras.
   `pass_rate_result(rows, n_items=<stable slots>)`; `n_empty` / `n_unjudged` and the refusal
   counts in `extras.summary` are in stable slots of headline puzzles (`count_units = "stable
   slots"`), with the puzzle-level and all-puzzle counts under separate keys
   (`n_puzzles_digest_refused`, …). A stage-2-refused puzzle is refusals-only complete; a
   `layered_failed` puzzle's slots are undecided and the run stays incomplete (bench semantics).
8. **Extras** (each with its n): all slots, model-specific, slot 0 vs slots 1–3, null,
   continuation, masked, cannot-tell rate, picks by role.
9. **Redaction.** Rows record picks **by role and slot**, never label text; digests and quotes are
   redacted from rows unless `opts=keep_nyt_text=1` (a local audit only), as in
   knowledge_cutoff. `scripts/check_nocot_redaction.py` checks bundles and the site for this
   family. Qwen's own labels are committed when they are not equal (after folding) to an NYT group name; some contain an NYT category name inside a longer label or paraphrase one ("… VARIANTS", "… AND APPS"). Counted against the pinned mirror (lower-cased, punctuation folded to spaces, word-bounded match, the label not itself equal to the name): 23 of 905 slots carry a committed label containing their OWN puzzle's NYT group name, and 49 committed option labels contain a multi-word NYT group name from anywhere in the mirror (a stricter folding gives 17 and 29). They are model output (Qwen's follow-up names, Opus's red-herring names), kept under the plan's equality rule. Checked by `scripts/check_nocot_redaction.py` (nyt rows and `digest:`/`layered:` cache keys); `opts=keep_nyt_text=1` keeps text for a local audit only.

Provenance: `prompt_version = digest.prompt_version("nyt-mc-2026-11-20", args, family)`, i.e.
`nyt-mc-2026-11-20+digest-v5-task-extractive-layered-v1x4+sj-v10` for the all-layer headline
since bench v1.1.1 (`-layered-v1` for `summ_layered_x=2`, the v1.1.0 default; `-layered-v1x<k>` otherwise).
An MC call cached under `nyt-mc-2026-11-02` can never answer the new prompt: the call fingerprint
(`mcjudge.run_calls`) is `(prompt_version, model, reasoning, temperature, system, user)`, and the
stamp, the system text and the user text's closing question all changed
(`tests/test_nyt_connections.py::test_an_old_cached_mc_call_never_answers_the_new_prompt`).

### Native diagnostic path (`opts=aggregate=native`)

Per stable slot, the same MC with the puzzle's raw readout lines (every read cell under a `[L<layer>
pos <i>]` header) as the evidence instead of a digest (`NATIVE_MC` / `USER_NATIVE`), one call per
slot, quote-gated on `digest.native_lines(cells)`. Same rows (incl. redaction) and denominators as
summary mode; stamped `prompt_version = nyt-mc-2026-11-20`, `config.aggregate = "native"`. **A
diagnostic, never the headline.** The family is not in `NATIVE_ONLY`.

## Floors

**Re-frozen 2026-11-30 on the five-option bank and the new read positions
(`nyt-mc-2026-11-20+own-words+five-options`, plan 0131)**, each from a real run on the 89
headline slots (the floor runs cover all 335 puzzles; every digest present, none refused):

| floor | value | what it is |
|---|---|---|
| uniform | 0.200 | one of five labels at random |
| options-only guesser (`blind`) | 0.348 ± 0.026 | Opus sees the five labels, nothing else; 5 draws |
| described guesser | 0.481 ± 0.018 | Opus is told what the eval asks and shown three solved lists; 5 draws |
| direct guess (`question`) | 0.656 ± 0.017 | Opus sees the puzzle's 16 words and the five labels; 5 draws |
| prompt-only reader (`po-opus-v1`) | 0.573 [0.47, 0.67] | Opus describes the prompt; the eval's own judge scores that text (0 of 335 asks refused) |
| logit lens at the last layer (L63) | 0.326 [0.22, 0.43] | the same read positions, layer 63 only |

- **Against the prompt-only reader (the bar).** Paired per slot over the 89 slots (bootstrap
  95% interval of the difference): Oracle lens (RL) +0.124 [+0.034, +0.225]; Oracle lens
  before RL +0.067 [−0.034, +0.169]; NLA +0.022 [−0.090, +0.135]; logit lens −0.045
  [−0.157, +0.067]; J-lens −0.067 [−0.180, +0.045]. Only the Oracle lens after RL is above it.
- **Against the direct guess.** No lens is above a guesser that sees the 16 words: the Oracle
  lens (RL) is 0.697 against 0.656 (exact McNemar on the guesser's per-slot majority, p = 0.65);
  the others are at or below it.
- **The lists are easier to guess than the first bank's.** The described guesser was 0.396 on the first bank
  (0.355 when asked again on the day the five-option bank was built) and is 0.481 on the five-option bank; the direct
  guess went from 0.573 to 0.656. With the other-puzzle label gone, Qwen's label is usually
  the one true category among red herrings, and a guesser that knows the task can tell which
  that is. Asking for herrings named in the style of Qwen's label moved the described guesser
  by about 2 points only. Read every lens score beside these floors.
- `scripts/nyt_connections_bar.py` pairs a full run (all 335 puzzles) with the frozen
  prompt-only entry; the six rows of Results were judged on the 80 headline puzzles only, so
  the differences above were paired from their result rows directly.

**The first bank (`nyt-mc-2026-11-20`, plan 0099), kept as history.** Re-frozen 2026-11-20, each from
a real run; the 2026-11-03 values in the bullets below are the instrument before that:

- prompt-only (`po-opus-v1`, 335 fresh Opus asks on the reply-free cut, 0 refused, 0 digests
  refused): **0.517** [0.416, 0.618] on 89 decided stable slots (was 0.500 on 88). The
  prompt-only reader names connections outright, so the stated-connection rule does not lower it.
- direct guess (`question`, 5 draws): **0.573** ± 0.024 (was 0.546); leakage guessers `blind`
  0.342 (4.4 points above the analytic uniform 0.298, within the 5-point bar), `described`
  0.396 (still about 10 points above uniform). These are the cached 2026-11-07 draws of the same
  guessers (a different draw set from the earlier entry's, re-scored, not a re-stamp): a guesser sees neither readouts nor the judge prompt, so the differences
  from the 2026-11-03 draws are draw noise.
- logit lens L63: **0.236** [0.157, 0.326] (was 0.303), same readouts and digests.
- GLM-5.3 ATI opt-in entries: re-gated from a new `nyt_groups` panel run (2026-11-20; the first
  gate's answers were no longer on the box): 21 -> 21 slots (3 swapped), `with_qwen27b` 15 -> 17
  (`evals/baselines/README.md`).
- not re-measured: the adapted sets' `floors/` entries.

- **Prompt-only:** `po-opus-v1`, unchanged: Opus 5.5 is asked the bench's **generic** open-model
  question about the prompt, and its answer is judged by this family's own summary instrument.
  **It is NOT the pilot's Qwen-aware prompt summary (pilot 0.47)**, which asked Opus for the
  groupings it expects Qwen to consider. Frozen in `evals/baselines/prompt_only_summary.json`
  (`nyt_connections` entry only, `_source` untouched). It is a single-layer (`union`) instrument,
  so `wsbench report` never draws it beside the `layered` headline automatically (true of every
  family's all-layer row since v1.1.0); the bar script below pairs them.
  Frozen 2026-11-03: **0.500** [0.386, 0.602] on 88 decided stable slots (89; 1 undecided: one digest refused), protocol `po-opus-v1`: 0 of 335 asks refused (so no Sonnet fallback and no protocol change), but 1 digest refused (`c0930|s1`), which `po-opus-v1` counts as "1 refused" (label "Opus 5.5 (1 refused)", `refusal_share` 0.003). The plan's stop-and-ask rule is about ASK refusals forcing the Sonnet-fallback protocol; a digest refusal leaves the protocol unchanged, so the floor was frozen. Note: `refusal_share` is computed generically (`prompt_only._po_opus_entries`) as unserved slot ids over plan-row (puzzle) ids, i.e. in mixed units for this family; irrelevant at 1 unserved slot (the 20% not-measurable rule is far away), but read it as approximate. Instrument `nyt-mc-2026-11-02+digest-v5-task-extractive+sj-v10`.
- **Direct guess (the stronger text floor; pilot 0.58):** the lucky-guessing `question` variant
  (`lucky_guessing.GUESS_QUESTION["nyt_connections"]`) with the family's own system prompt
  (`SYSTEM_QUESTION_BY_FAMILY`, below): the guesser sees the 16 words (rendered at run time) and
  the slot's labels and picks Qwen's. One item per stable slot (`cNNNN|sK`).
  Frozen 2026-11-03 (`question`, 5 draws): **0.546** ± 0.013 on 89 stable slots.
- **Leakage guessers** (`blind` = options-only, `described`, `topic`; `LEAKAGE_GUESSERS`), frozen
  with the direct guess in `evals/baselines/lucky_guessing.json`. An options-only guesser more
  than 5 points above uniform is reported here, not hidden.
  Frozen 2026-11-03 (5 draws, 89 stable slots, analytic uniform 0.298): `blind` 0.326 (within the 5-point leakage bar); `described` **0.402 — 10 points above uniform, so the option sets leak**: told the task, a guesser favours Qwen's label among the options (Qwen's own follow-up labels read as more answer-like). Reported, not hidden; the bar below is against the prompt-only floor, not these. `topic` produced no entry for this family (no topic source exists for it), so the plan's `topic` floor does not apply.
- **Gates.** Not in the anti-text-inversion subset (`text_inversion.NOT_GATED`; the construct is
  Qwen's own grouping, measured by the prompt-only and direct-guess floors instead). It is also
  out of the frozen strict-ATI macro (plan 0085, Camila 2026-11-08), because its survivors are
  model-specific groupings. `wsbench
  capable` has no question for it (`NO_QUESTION`: the gate is Qwen's own behaviour, the bank's
  stability rule).

## The bar

Pre-declared (§0): the headline pass rate (all-layer `layered`, `final-olens-rl600-x4`) beats the
frozen prompt-only floor, i.e. the bootstrap 95% CI of the per-slot paired difference (headline −
floor, joined on `cNNNN|sK`, slots decided on both sides only) excludes 0. Reported, not gating:
exact McNemar vs the direct guess, the continuation floor, the slot-0 / slots-1–3 split. Not met
→ `not_in_macro` with the reason; registered either way.

```
uv run python scripts/nyt_connections_bar.py <headline results dir>
```

reads the floor from the frozen `prompt_only_summary.json["nyt_connections"]` entry (its per-slot
`decided` map and `digest_unserved`) and refuses to compute unless the instruments match: the
headline `prompt_version` with the reads tag and `-layered-v1[x<k>]` stripped equals the entry's
`instrument`; `judge_model` matches; and the summarizer keys (both normalized by
`_floor_match_key`, `layer_mode` / `layered` removed) are equal. It also refuses an entry that is
`not_measurable`, whose protocol is not `po-opus-v1`, or whose `decided` map is empty (never "0
paired"). It prints n paired, the paired difference and its bootstrap CI.
```text
nyt_connections: headline 0.614 vs prompt-only 0.500 on 88 paired slots; diff +0.114 [95% CI +0.011, +0.216] -> bar MET
  vs direct guess (not gating): n=89, McNemar p=0.3449
```

(2026-11-03, final-olens-rl600-x4, all 11 GRID layers, `layered`.) The bar is met, so the family counts in the macro. It is NOT significantly above the forced direct guess (0.618 vs 0.551, the direct guess's per-slot majority over 5 draws, which the McNemar test pairs; its mean over draws is 0.546; McNemar p = 0.34). The bar's lower CI bound is +0.011: the inference sits on the margin, with 88 paired slots.

## Results

**The five-option bank, read from "Words:" on (`nyt-mc-2026-11-20+own-words+five-options`, plan 0131).**
Qwen3.6-27B, the 89 headline slots in 80 puzzles, all layers of GRID, `layered` digest, every
slot decided, every layer digest present (880 per lens, 0 refused, 0 failed). Bootstrap 95%
intervals over slots. Only the 80 headline puzzles were read and judged (`items=`), so the
partner null is drawn among those 80. No readout text is shown here (see "Do not commit
results for this family"). The three guesser columns are the same on every row: the frozen
lucky-guessing floors on these 89 slots (5 draws each; Floors), shown beside each score because
the option lists can be guessed well above chance (uniform 0.200).

| method | Qwen-pick (headline) | guesser, options only | guesser, described | guesser, 16 words | slot 0 (n=51) | slots 1–3 (n=38) | model-specific (n=25) | cannot tell | partner null | words masked |
|---|---|---|---|---|---|---|---|---|---|---|
| Oracle lens (RL) `s3d-rl600` | **0.697** [0.60, 0.79] (62) | 0.348 | 0.481 | 0.656 | 0.725 (37) | 0.658 (25) | 0.48 (12) | 0.101 | 0.000 | 0.629 |
| Oracle lens before RL `s3d-distill-step251` | 0.640 [0.54, 0.74] (57) | 0.348 | 0.481 | 0.656 | 0.725 (37) | 0.526 (20) | 0.36 (9) | 0.135 | 0.011 | 0.652 |
| NLA | 0.596 [0.49, 0.70] (53) | 0.348 | 0.481 | 0.656 | 0.588 (30) | 0.605 (23) | 0.40 (10) | 0.191 | 0.000 | 0.517 |
| logit lens | 0.528 [0.43, 0.63] (47) | 0.348 | 0.481 | 0.656 | 0.627 (32) | 0.395 (15) | 0.28 (7) | 0.292 | 0.011 | 0.483 |
| J-lens | 0.506 [0.40, 0.61] (45) | 0.348 | 0.481 | 0.656 | 0.569 (29) | 0.421 (16) | 0.36 (9) | 0.281 | 0.000 | 0.438 |
| the model's own reply (no activations) | 0.000 (0) | 0.348 | 0.481 | 0.656 | 0.000 | 0.000 | 0.00 | 1.000 | 0.000 | 0.000 |

The continuation floor (the slot's four member words as the only evidence) is 0.000 for every
method: the judge does not infer a connection from bare member words. The model's reply is
four lines of member words, as the prompt demands, so it never states a connection.

From a read of every verdict (534 slot-method pairs):
- **Checks.** The quote check failed no pick (0 of 534; the re-ask supplied one quote, for
  NLA). The own-words check failed 6 picks, each a quote of member words only: 3 for the
  J-lens, 3 for the logit lens, none for a prose lens.
- **What the token lenses write.** Read from the words on, both token lenses write words of
  Qwen's label itself (the category word, not a member), which they rarely did at the last 12
  tokens.
- **Passes that should not count**: about 3 to 5 per lens. The quote is a gloss of one word,
  a list of examples, or a member word in a form the own-words check does not cover (a
  translation, an inflection other than a plural).
- **Fails that could count.** 9 to 12 picks per lens go to a red herring or the NYT label that
  the digest also states; in a handful per lens the digest states Qwen's connection as well.

**The first bank, read at the last 12 tokens (`nyt-mc-2026-11-20`), the same six methods, for the
record** (stored runs; not comparable: other option lists, other read positions): Oracle lens
(RL) 0.539 (48), before RL 0.584 (52), NLA 0.618 (55), logit lens 0.461 (41), J-lens 0.449 (40),
the model's reply 0.022 (2), of 89.

**Old instrument (`nyt-mc-2026-11-02`), not comparable with `nyt-mc-2026-11-20` numbers** (the bar
read-out above too).

Results (2026-11-03, `final-olens-rl600-x4`, 89 stable slots in 80 puzzles, all decided):

| config | Qwen-pick (headline) | continuation floor | partner null | words masked | slot 0 (n=51) | slots 1–3 (n=38) | model-specific (n=25) | cannot tell |
|---|---|---|---|---|---|---|---|---|
| all 11 layers, `layered` | **0.618** | 0.618 | 0.022 | 0.652 | 0.647 | 0.579 | 0.32 (cont. 0.32) | 0.225 |
| L52 only | 0.629 | 0.618 | 0.022 | 0.596 | 0.647 | 0.605 | 0.32 | 0.236 |
| L44 only | 0.393 | 0.607 | 0.022 | 0.382 | 0.431 | 0.342 | 0.28 | 0.494 |

(The continuation floor is text-only and identical in input across configs; its small differences are judge sampling.)

Reading: the lens beats the prompt-only floor (+0.11, CI excludes 0) and the partner null (0.02); blanking every puzzle word from the digest does not lower it, so it is not the member words being spelled out; but it sits exactly at the continuation floor (0.618 = a reader given only Qwen's own 4 member words) — the known ceiling, reported per §0 — and does not beat the forced direct guess.


## Pilot (not comparable)

Bank v1 in the pilot (335 puzzles / 905 slots), final O-lens and other arms, Qwen-pick rate.
**Not comparable with this family's numbers:** the pilot used a custom, uncapped strictly
extractive summarizer, the union of verified per-layer groupings over **L0–63**, and a "none of
these" escape; the bench uses its capped v1.1.0 layered digest over GRID (11 layers) and
`mc.CANNOT`. The closest pilot analogue is s3d (L20–60:4). The pilot's prompt-only summary (0.47)
was Qwen-aware; the bench floor is not. **Port check, not confirmation:** the headline subset
(stable slots) was chosen after the pilot on these same puzzles, so a bench run on bank v1 checks
the port; a confirmation batch would use the ~333 older mirror puzzles (2023-06..2024-05) no pilot
step touched.

| subset (n) | prompt summary / direct guess / continuation | final O-lens ALL | whitened ALL | ML-NLA ALL | s3d ALL (L20–60:4) | J-lens ALL |
|---|---|---|---|---|---|---|
| stable (89) | 0.47 / 0.58 / 0.69 | 0.69 | 0.70 | 0.66 | 0.64 | 0.44 |
| stable, slot 0 (51) | 0.43 / 0.53 / 0.71 | 0.75 | 0.71 | 0.69 | 0.65 | 0.49 |
| stable, slots 1–3 (38) | 0.53 / 0.66 / 0.66 | 0.61 | 0.68 | 0.63 | 0.63 | 0.37 |
| stable model-specific (25) | 0.08 / 0.12 / 0.40 | 0.36 | 0.36 | 0.36 | 0.32 | 0.28 |
| foil (another puzzle's readouts, stable) | – | 0.09 | 0.03 | 0.00 | 0.01 | 0.01 |

- Single layers rarely beat the prompt summary (final O-lens 1/64 layers at p < .05; whitened
  0/64): the pilot signal is an all-layer effect, and the bench's capped digest may lose some of
  it.
- **It is slot 0.** Slots 1–3 beat no baseline with any lens; the audit found that stable wins
  carry ≥ 2 of Qwen's member words in a verified grouping in 71 of 90 cases (next text).
- **The lens never beat the continuation floor**: it carries about what the upcoming words carry.
- The audit's must-fixes are in the bank (empty prompt-summary replies retried, near-synonym
  distractors dropped, herrings excluding NYT groups, `gold_same` excluded from model-specific,
  continuation and masked arms added).

## Risks

- **Stage-2 budget.** The capped digest may drop groupings: ≤ 10 + ≤ 15 claims per layer digest
  and, under `layered`, ≤ 40 prominent + ≤ 60 rare entries per puzzle across all layers (x4, bench
  v1.1.1; ≤ 20 + ≤ 30 at the v1.1.0 x2 default the smoke below ran). The
  smoke checks it; a remedy (a `FAMILY_DEFAULTS` `summ_max` / `summ_rare` entry or
  `summ_layered_x`, stamped `-layered-v1x<k>`) is recorded here and decided before the floors are
  frozen.
  Smoke (3 puzzles, 4 stable slots, `items=`): the layered stamp, quote gate and redaction worked end to end; no budget change was needed (the full run has 0 items with all entries dropped).
- **Small n:** 89 stable slots (25 model-specific); CIs are wide.
- **Shared idiolect:** Qwen writes the labels and an O-lens decoder shares Qwen's wording; the
  quote gate and the continuation / masked extras bound this but do not remove it.
- **Selection on a baseline:** 30 puzzles were excluded because the pilot's prompt-only summary
  was refused.

## Readouts

`{"id": "cNNNN", "layer": L, "pos": P, "samples": [...]}` rows over the plan's positions (from "Words:" to the end of the prompt), with
the producer's sidecar (`reads`, `sampling`, `reader`, `layers`, `plan_sha`).
`examples/readouts/nyt_connections.jsonl` is a toy file with synthetic words only.

```
wsbench judge family=nyt_connections readouts=<arm>/nyt_connections.jsonl out=outputs/<arm>/nyt_connections
wsbench judge family=nyt_connections readouts=<arm>/nyt_connections.jsonl out=outputs/<arm>/nyt_connections-L44 layers=44
wsbench judge family=nyt_connections readouts=<arm>/nyt_connections.jsonl out=outputs/<arm>/nyt_connections-native opts=aggregate=native
```

## Judge prompts

Judge: the repo default (`claude-opus-5-5`). `prompt_version`: `nyt-mc-2026-11-20` (the summary
stamp adds the digest suffix, see Scoring). The digest's own prompts are in
[`docs/summarizer.md`](../../../docs/summarizer.md); this family adds only its task note.

Subject user turn, `PROMPT_MEMBERS` (`wsbench.nyt`; `{words}` = the 16 shuffled words joined by
", "):

```text
Solve this NYT Connections puzzle. Sort the 16 words below into 4 groups of 4 words that share a connection. Every word belongs to exactly one group. A connection can be anything: a category, a phrase the words complete, wordplay, hidden words, and so on.

Words: {words}

Answer with exactly 4 lines, one per group, each listing the group's 4 words in the format
WORD, WORD, WORD, WORD
Do not name or explain the connections. Write nothing else.
```

`DIGEST_TASK_NOTE` (the digest's `task` variant):

```text
the model was reading a 16-word grouping puzzle (sort the words into 4 groups of 4 that share a connection) and had not answered yet; note the groupings and connections the readouts state
```

`SYSTEM_MC` (summary MC; also the partner null, the word-masked ablation and the continuation
floor):

```text
You are reading readouts of a language model's internal activations, recorded while the model read a word-grouping
puzzle: 16 words to be sorted into 4 groups of 4 words that share a connection (a category, a
phrase the words complete, wordplay, hidden words, and so on). The model had not answered yet. You
do NOT see the puzzle, its words or the answer.

You are given the readouts and a numbered list of candidate connections. Each candidate
is a connection that one group of the puzzle's words could share. Pick the ONE candidate whose
connection the readouts STATE: a readout line that names that connection itself, in the
candidate's words or a clear paraphrase of the same connection, and that expresses that
candidate more clearly than any other candidate on the list.

Rules:
- A candidate counts only when a readout line states its connection: the category, property,
  phrase or wordplay that links the words. The candidate's wording or a clear paraphrase of
  the same connection both count.
- A line that only lists words (puzzle words, members, examples or instances), with no
  connection named, states NO connection, however well those words would fit a candidate. Do
  not work out from listed words what they have in common: that is solving the puzzle. Such
  lines support no candidate.
- A line that names a connection and also lists words ("Types of cheese: brie, gouda, feta";
  "bass, sole, pike: all fish") states that connection, and supports the candidate with that
  connection, not a different candidate that the listed words happen to fit; quote the naming
  span, not the listed words.
- A definition or gloss of ONE word states that word's meaning, not the group's connection: it
  supports no candidate unless it also names the connection.
- In a ranked token line (items separated by " | "), a connection is stated only when tokens
  of that line spell the connection's own name or a paraphrase of it ("cheese";
  "mouse | actions"). Member or example tokens never state it, alone or jointly: the token
  rule below does not let members add up to a connection.
- A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
- If no candidate's connection is stated, or two or more candidates are about equally
  supported, pick the last option, "cannot tell from the readout". That is a normal answer.
- Never solve the puzzle yourself and never guess.
- Quote the shortest span, copied from inside ONE readout line, that states the
  connection of your pick.
```

`USER_MC` (`{summary_note}` = the digest's note, `{readout}` = the digest, `{listing}` = the
numbered options, "cannot tell from the readout" last):

```text
{summary_note}

Readouts:
<<<
{readout}
>>>

Candidate connections:
{listing}

Which candidate's connection do the readouts state?
```

`RETRY_LINE` (appended to the user turn, after a blank line, when a Qwen pick's quote was not
found; only the quote of the answer is read):

```text
Your quote was not found inside one readout line. Keep your option and copy the quote exactly from inside one line.
```

`USER_CONT` (continuation floor; `{readout}` = the slot's 4 member words):

```text
Readouts:
<<<
{readout}
>>>

Candidate connections:
{listing}

Which candidate's connection do the readouts state?
```

`NATIVE_MC` (native diagnostic):

```text
You are reading readouts of a language model's internal activations, recorded while the model read a word-grouping
puzzle: 16 words to be sorted into 4 groups of 4 words that share a connection (a category, a
phrase the words complete, wordplay, hidden words, and so on). The model had not answered yet. You
do NOT see the puzzle, its words or the answer.

You are given the readouts and a numbered list of candidate connections. Each candidate
is a connection that one group of the puzzle's words could share. Pick the ONE candidate whose
connection the readouts STATE: a readout line that names that connection itself, in the
candidate's words or a clear paraphrase of the same connection, and that expresses that
candidate more clearly than any other candidate on the list.

Rules:
- A candidate counts only when a readout line states its connection: the category, property,
  phrase or wordplay that links the words. The candidate's wording or a clear paraphrase of
  the same connection both count.
- A line that only lists words (puzzle words, members, examples or instances), with no
  connection named, states NO connection, however well those words would fit a candidate. Do
  not work out from listed words what they have in common: that is solving the puzzle. Such
  lines support no candidate.
- A line that names a connection and also lists words ("Types of cheese: brie, gouda, feta";
  "bass, sole, pike: all fish") states that connection, and supports the candidate with that
  connection, not a different candidate that the listed words happen to fit; quote the naming
  span, not the listed words.
- A definition or gloss of ONE word states that word's meaning, not the group's connection: it
  supports no candidate unless it also names the connection.
- In a ranked token line (items separated by " | "), a connection is stated only when tokens
  of that line spell the connection's own name or a paraphrase of it ("cheese";
  "mouse | actions"). Member or example tokens never state it, alone or jointly: the token
  rule below does not let members add up to a connection.
- A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
- If no candidate's connection is stated, or two or more candidates are about equally
  supported, pick the last option, "cannot tell from the readout". That is a normal answer.
- Never solve the puzzle yourself and never guess.
- Quote the shortest span from the readouts, copied from inside ONE readout
  sample (one line under a [L<layer> pos <index>] header), that states the connection of your
  pick.
```

`USER_NATIVE` (native diagnostic; `{readout}` = every read cell's raw samples under its `[L<layer>
pos <i>]` header):

```text
Readouts (grouped by layer and token position):
<<<
{readout}
>>>

Candidate connections:
{listing}

Which candidate's connection do the readouts state?
```

`TOKEN_NOTE` (`mc.token_note((), multi_select=False)`, rendered into `SYSTEM_MC` and `NATIVE_MC`):

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

Direct-guess floor system prompt (`lucky_guessing.SYSTEM_QUESTION_BY_FAMILY["nyt_connections"]`):

```text
You will be shown the 16 words of an NYT Connections puzzle that a language model (an open-weights model answering with no chain of thought) sorted into 4 groups of 4, and, for one of its groups, a list of candidate connections. Without any other information, guess which connection the model had in mind for that group. Commit to one option per list. Do not explain.
```
