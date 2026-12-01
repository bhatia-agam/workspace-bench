# Plan 0131: nyt_connections, five same-puzzle options, read from the words, a quote that is more than puzzle words

Agam, 2026-11-28. Four decisions after a read of every stored verdict of six methods on the 89
headline slots (stamp `nyt-mc-2026-11-20`, the first bank, read at the last 12 prompt tokens).

## 1. What was wrong

- **The option lists.** 55 of the 89 headline slots showed 3 labels, 28 showed 4, 6 showed 5.
  Every list held one label taken from another puzzle. Once the digest is about this puzzle's
  words that label is off topic, so a 3-label list was a choice between two. Some lists gave the
  answer away: 84 of Qwen's labels were the only mixed-case label of their list.
- **The read positions.** The last 12 tokens of the prompt are " nothing", " else", ".", and the
  chat markers. None is a word of the puzzle.
- **Member words counted as a stated connection.** The judge prompt says "Member or example
  tokens never state it", yet some passes of the token lenses quoted nothing but a member word
  of a label that contains that word (in the README's made-up vocabulary: the token `KLOOP` for
  the label `KINDS OF KLOOP`), and Qwen's labels often contain a member word.
- **The quote check failed one pick on punctuation** (the quote ended a word with a closing
  quotation mark where the line had a comma before it).

## 2. What changes

1. **The five-option bank** (`items_five_options.json`, `scripts/build_nyt_connections_five_options.py`). The first bank's 335
   puzzles and 905 slots, unchanged apart from `options`. Per slot: Qwen's label, the NYT label
   the first bank kept, and red-herring labels up to five; all upper case. The first bank's herring labels come
   first; more are written by Opus 5.5 (one request per slot: wrong groups of four of the
   puzzle's words that share at least 2 words with the slot's group, each named in the style of
   Qwen's label) and filtered by code (four puzzle words, at least 2 of the slot's, not the
   slot's group, not an NYT group, the label not an NYT group name) and by the bank's
   same-meaning prompt (`EQUIV`, verbatim) against Qwen's label, every NYT group name of the
   puzzle (shown or not) and the herrings kept before. 901 of the 905 slots, and all 89
   headline slots, have five options; four other slots ran out of distinct herrings (three
   have four options, one has two). Gone:
   the label from another puzzle, and herring labels equal to an NYT group name of the slot's
   own puzzle. Never used: Qwen's labels for its other groups (the judge is not told which
   group is asked about, so a digest that states two real groupings would make both look
   stated).
2. **Read rule** `{"kind": "from_text_last_token", "text": "Words:"}`: from the ":" of "Words:"
   through the last token of the prompt. `min_full_positions` 12 -> 90 (the shortest puzzle).
   The note-taker is unchanged (10 most-stated and 15 rare lines per layer, x4 at stage 2).
3. **Own-words check** (`judge.own_words_only`): a Qwen pick whose quote holds only words of
   the puzzle's 16 is scored cannot-tell (`kind = own_words`). Words are compared after the
   digest's quote folding, split on non-letters, a plural `s` ignored; a word that is not one
   of the 16 (another inflection, a translation, a word fragment) is not caught.
4. **Quote check** (`judge.quote_found`): `digest.quote_ok`, or the quote inside one prose line
   when both are read without punctuation. A Qwen pick whose quote is not found is asked once
   more with `RETRY_LINE` appended; only the second answer's quote is read.

The judge's system prompt is unchanged. Stamp
`nyt-mc-2026-11-20+own-words+five-options`.

## 3. What moves

- The registered bank (`items_five_options.json`), the read plan (`plan_sha`), the stamp, the frozen
  floors of this family (prompt-only, direct guess, options-only, described, logit lens L63),
  the ledger entry in `tests/golden/manifest_0101_declared.json`, and the fast subset, which
  pins the bank by file hash (re-cut as `fast-after-nyt-connections` with the repo's command and
  seed: that family's entry on the new bank file, the same slots, every other entry
  byte-identical).
- Not moved: the first bank (`items.json`, kept as the builder's input), the digest prompts, the
  judge's system and user prompts, the stability rule, the 89 headline slots.
- Stale until re-made: the adapted sets' nyt_connections banks, readouts and floors
  (`adapted/<model>/`). Their banks still carry the first bank's option rule; their readouts were made
  at the last 12 tokens and are refused by the new plan.

## 4. Measured

The numbers of record are in the family README (Results, Floors): six methods on the 89
headline slots (new reads of the 80 headline puzzles, 93,104 readouts per lens), the guessers,
the prompt-only reader and the last-layer logit lens on the five-option bank. Two things the measurement
showed that the design did not intend:

- **The new lists are easier to guess.** The described guesser and the guesser that sees the
  16 words both rose against the first bank. Without the other-puzzle label, Qwen's label is the one
  true category among red herrings.
- **Only the Oracle lens after RL is above the prompt-only reader, and no lens is above the
  guesser that sees the 16 words.**

The bank file, the builder, the stamp and the fast subset were renamed after judging; no call
was re-asked and no readout was re-read.

Not done here: the adapted sets (their banks, readouts and floors of this family).

GLM-5.3's opt-in text-blind entry of this family (`adapted/glm-5.3/anti_text_inversion*.json`,
21 and 17 stable slots) is kept and marked stale in both files (`text-inversion
stage=mark_stale`). The new stamp and read positions put it out of date, and it cannot be gated
again now: the per-model gate's readers were reached through OpenRouter. The per-model
text-blind score of this family is not reported until that set is gated again.
