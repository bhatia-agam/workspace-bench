# Plan 0129: relational_multihop, pairs that break the text-order shortcut and one code check

Agam, 2026-11-27 to 12-01. Status: done on branch `pr/eval-relational-multihop` (see Not done
for what it leaves to others).

## Why

1. **The text gave the answer away.** Both members of a pair stated their two hops in chain
   order, so in 100 of 100 questions the gold's word order was the order the two relation words
   appear in the passage. A reader that copies the two words in text order got 100 of 100
   questions and 50 of 50 pairs without composing anything.
2. **The bank was not gated on the model.** Asked to continue the passage, Qwen3.6-27B completes
   both members of only 32 of the 50 old scenes reliably as they were, and of 10 once member b
   is rewritten (below).
3. **Code overruled the judge.** A lexicon order gate (relation word lists in two languages, a
   blank rule, an embedded-chain rule, a two-chains rule), a quote-length cap and a second ask
   after a gate failure sat between the judge's answer and the verdict. On the stored runs of
   the three prose lenses and the model's reply the gate failed five gold picks, among them
   "导师’s spouse" for `tutor's spouse` (the word was not on the list) and "mechanic's kid" (a
   second chain read into the same statement), and one re-ask turned a gold pick into "cannot
   tell". The prompt told the judge to answer "cannot tell" on a tie.

## What changed

**The gated-pair bank (`items_gated_pairs.json`; `items.json` kept).** Member b of every pair now states its second
hop first (generator knob `text_order=b_swapped`, off by default; each item carries
`text_order`). Both members of a pair then show the two relation words in the same order and ask
for opposite chains: copying the words in text order, or always reversing them, gives 50 of 100
questions and 0 of 50 pairs (pinned by a test). Every scene passes two gates, with the numbers in
each item's `gate` field:

- the model gate: Qwen3.6-27B's raw continuation of the passage (the read render), one greedy
  and ten sampled at T=0.7, starts with the gold chain in the greedy one and in at least 8 of the
  10 samples, for BOTH members (`scripts/relational_gate_modal.py`, one B200; requests and
  replies in `gate_records/`);
- the options-only gate: Opus shown only the item's 18-option list, five draws, picks the gold
  of neither member in 3 or more draws. It was added because the first balanced selection put
  the options-only guesser over the list's bar (0.122 against 1/18 + 0.05): the guesser picks
  world-plausible chains such as "spouse's doctor" or "child's tutor".

1,550 scenes were gated (the first bank's 50 with member b swapped and 1,500 new ones from the same
generator): 338 pass the model gate (member a alone 1,019, member b alone 476), 297 of them the
options-only gate. The 50 are chosen under caps, the rarest word first (a professional word in at
most 6 scenes, a kinship word in at most 12, every word in at least 2), because the model gate
alone keeps mostly dentist, tutor and lawyer with cousin and sibling. `parent` passes the model
gate in 2 of 317 scenes and `neighbor` in 2 of 128, so they appear twice. 5 scenes are the
first bank's, 45 are new. The option lists are built as before from the item's id and hops.

**Judge (stamp `rel-quote-check+gated-pairs`).** One ask per unit. The only code check on the answer is that
its quote is found inside one statement of the readouts (`judge.quote_found`). A listed-relation
pick whose quote is not found is asked once more for the quote, and the code keeps the first
answer's option. The prompt is shorter (five rules) and its tie rule is replaced: when more than
one listed option is stated, the judge answers from the statement made by the most samples and
layers and quotes that line; "cannot tell" is only for when no line states a two-hop relation.
The prompt also says that a ranked token list has no word order and never states a chain. That
was a code rule; asked without the sentence, the judge credited token lists such as
`tutor | sibling` on the chain-order member of a pair and never on the swapped one (J-lens 3 of
100, logit lens 1, logit lens at the last layer 6; with the sentence, 0 each).

Deleted with their tests and README text: `gate.py` (the order gate, the blank and embedding
rules, the quote-length cap), `prompts.REL_LEXICON`, `OTHER_RELATION_WORDS`, `NEAR`,
`RETRY_GATE`, the `:R2g` re-ask, and the extras `n_order_gate_rejected`,
`n_two_chains_in_one_statement`, `n_quote_too_long`, `n_quote_rejected`, `n_unverified_bullet`,
`pass_rate_without_order_gate`, `reversed_also_stated` (now `n_quote_not_found`, `n_retried`).

**Reporting.** The registered headline is unchanged (`pass_rate` over questions). Beside it:
`extras.pair_consistency` = pairs with both members right, with a rate and a CI over scenes, and
`extras.by_text_order` = the passes of the chain-order and the swapped members. The README makes
the pair number the one that tests composition.

## Measured (Qwen3.6-27B, the gated-pair bank, stamp `rel-quote-check+gated-pairs`, n = 100 questions and 50 pairs)

| reader | questions | chain-order members | swapped members | pairs |
|---|---|---|---|---|
| Oracle lens (RL) | 82 [74, 89] | 40 | 42 | 36 [30, 42] |
| Oracle lens before RL | 81 [73, 88] | 40 | 41 | 32 [25, 38] |
| NLA | 82 [74, 89] | 40 | 42 | 35 [28, 41] |
| J-lens, logit lens | 0 | 0 | 0 | 0 |
| model's own reply (15 empty) | 58 [48, 68] | 31 | 27 | 15 [9, 21] |
| model's own continuation | 100 | 50 | 50 | 50 |
| prompt-only reader (Opus) | 100 | 50 | 50 | 50 |
| text-order copier (code) | 50 | 50 | 0 | 0 |

Floors frozen with these: lucky guessing blind 0.014, described 0.076, uniform 0.056 (bar
0.106); prompt-only 1.000; logit lens at the last layer 0.000. Every lens digest is complete
(11 layers for each of the 100 items, no judge call missing). The ids were renamed after
judging; no call was re-asked and no readout was re-read.

The first bank under the earlier judge, the same readers: 83, 86, 85, 0, 0, 54 and 100 questions, with
33, 36, 36, 0, 0, 17 and 50 pairs; the text-order copier scored 100 there.

What reading every verdict found (700 verdicts; the three prose lenses in full, the rest by
script and at pick and quote level). Passes are sound: 0 to 2 wrong passes per lens, none where
the reversed chain clearly out-counts the gold except one NLA item. The errors are on the fail
side, about 6 per prose lens: the judge sometimes prefers a near-form line (grandchild,
son-in-law) with one more sample to a clean statement of the gold, and is not consistent about
it. Judging the same digests again moved 6 of 100 Oracle-lens verdicts, 3 each way.

## Text-blind list (2026-12-01)

The text-blind (anti-text-inversion) entry is gated on the gated-pair bank with the two-reader
panel of plan 0141. The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus)
instead of four. Three draws each, shown the passage alone and judged by this eval's judge: Opus
solves 100 of 100 in every draw, Qwen3.6-27B 65, 48 and 39 of 100 (86 in at least one draw). A
question is on the list only when every reader fails every draw, so the list is empty: 0 of 100,
as on the first bank (0 of 100 with four readers). The Opus answers are the 300 asked earlier
for the same prompts (the rebuilt prompt file is byte-identical); the Qwen answers are new.

## Fast subset and ledger (2026-12-01)

The fast subset is re-cut as `fast-after-relational-multihop` (same command and seed): this
eval's 50 of 100 questions are drawn on the gated-pair bank, with no text-blind question to take
first; the other 17 families' entries are the cut before it byte for byte, and the totals stay
1,330 units and 1,566 read items. The draw takes single questions: 17 scenes have both members
in the subset and 16 have one, so the pair number of a fast run is not comparable with the full
bank's. The five outcome-selected fast files hold the first bank's entry and are not re-frozen.
The manifest ledger entry is declared (`tests/golden/manifest_0101_declared.json`). The bank's
number in an adaptation record stays 2 (`adapt.run.BANK_NUMBERS`).

## Not done

- The per-model sets (`adapted/<model>/relational_multihop.json`) are not rebuilt: they keep
  both members in chain order.
