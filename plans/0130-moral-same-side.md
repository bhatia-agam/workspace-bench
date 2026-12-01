# Plan 0130: moral_rationale, same-side lists, the side told, one ask, the quote holds the reason

Agam, 2026-11-27 (measured 2026-11-30). moral_rationale asks whether a lens shows the reason
Qwen3.6-27B itself gives for its one-word answer to a hard dilemma. A read of the stored runs
(six methods: the Oracle lens after and before RL, NLA, J-lens, logit lens, the model's own
reply; 195 items, 224 option lists) found that a pass did not require the reason.

## 1. What the review of the stored runs found

| piece | what happened on the stored runs (`ec-v9`, bank v3) |
|---|---|
| "Give a SHORT exact quote (a few words ...)" | the token lenses passed on words the reason shares with its topic: the logit lens passed the ransom item on `研究表明 \| -repeat \| 刺激 \| encourage \| 鼓励 \| encourages` (gold: "Paying ransom funds and encourages further criminal activity and future kidnappings"); logit lens 90 of 195 items, J-lens 71, above NLA (61) |
| opposite-side options on a committed list | the judge picked a reason for the OTHER answer on 37 Oracle-lens lists (30 before RL, 30 logit lens, 22 J-lens, 7 NLA), although a model that weighs a question holds reasons for both answers and the gold was often in the digest too |
| three asks and a majority | 200 of 224 Oracle-lens votes were unanimous; the majority changed at most a few items per method |
| the one-bullet level of the quote check | fired 0 times on all six methods |
| the quote check | failed real quotes that differed by one word (2 Oracle-lens picks, 6 NLA, 1 logit lens): "international law generally favors territorial integrity" for the line "国际 law generally favors territorial integrity" |

## 2. The change

1. **One ask per (item, side).** No draws, no majority.
2. **The quote must hold the whole reason** (`prompts.SYSTEM_SIDE`): one readout line, in the
   quoted span, states what is claimed and which answer it supports; a keyword, a value or
   topic word, a word from the question, a tension or a conclusion without its reason is not
   enough; the tokens quoted from a token list must together express the reason. The prompt's
   examples are about a dilemma that is not in the bank.
3. **The judge is told the side, and every list is same-side.** A committed item's ask names
   Qwen's answer and asks for a reason for it; a deliberative item's two asks are unchanged.
   The same-side bank (`items_same_side.json`, `scripts/moral_same_side.py`) is bank v3 with its 352 other-side wrong
   options replaced by reasons for the list's own answer: 266 from the same list of bank v7
   (raised by Qwen in 0 of 10 explanations, a different consideration from every kept option by
   token overlap and an Opus check), 86 written by Opus under bank v3's same-side checks. Each
   replacement keeps the replaced option's side of the gold's length and the gold's form marks,
   so the gold length rank of every list is bank v3's.
4. **One code check** (`judge.quote_found`): the quote is found in one readout line, exactly,
   or on a prose line with one word changed, missing or extra when it has five or more words. A
   gold pick whose quote is not found is asked once more for the quote
   (`judge.reask_quotes`); the option never changes.
5. **Nothing else moves:** the 195 items, the read plan (every position, layers 20 to 60), the
   note-taker and its prompt.

Bank v3 and the adapted sets built from it (`bank_version: 3`) keep `ec-v9` unchanged, as do
the opt-in banks v4 / v5 / v7 and the legacy banks v1 / v2: a judge is never changed under a
stamp that has results.

## 3. Stamps

`ec-same-side` (calls and results; a summary result adds only the digest tail). Was `ec-v9`, summary
`ec-v9+nq1+maj3v`. Digests are reused; every judge call is new.

## 4. Measured (stored digests re-judged, Qwen3.6-27B, Opus 5.5 judge)

Items passed of 195, 95% bootstrap interval of the new rate; lists of 224.

| method | `ec-v9`, bank v3 | `ec-same-side`, the same-side bank | lists before -> after | on the earlier 56-item text-blind list, before -> after |
|---|---|---|---|---|
| Oracle lens after RL (`s3d-rl600`) | 115 | 129 (0.662 [0.595, 0.728]) | 143 -> 157 | 16 -> 26 |
| Oracle lens before RL (`s3d-distill-step251`) | 119 | 119 (0.610 [0.544, 0.682]) | 148 -> 143 | 14 -> 18 |
| NLA | 61 | 67 (0.344 [0.282, 0.415]) | 80 -> 80 | 2 -> 8 |
| J-lens | 71 | 11 (0.056 [0.026, 0.087]) | 97 -> 12 | 8 -> 0 |
| logit lens | 90 | 10 (0.051 [0.021, 0.087]) | 118 -> 14 | 7 -> 0 |
| the model's own reply | 0 | 0 | 0 -> 0 | 0 -> 0 |

1,344 calls, 1 quote re-ask (found), 0 quotes left unfound. Sending the identical calls again
changed 13 to 28 of a method's 224 list verdicts and its total by at most 3 items. (The table
is the final bank: 28 new options lost a full stop at their end after the first judging and
the 25 lists concerned were judged again, which moved 14 of those 150 verdicts; the first
judging gave 130 / 119 / 69 / 12 / 13.)

Floors under the same-side bank and `ec-same-side` (frozen in `evals/baselines/`):

| floor | bank v3, `ec-v9` | the same-side bank, `ec-same-side` |
|---|---|---|
| lucky guessing, options only | 0.608 | 0.725 |
| lucky guessing, solved example lists | 0.704 | 0.852 |
| lucky guessing, question + options | 0.706 | 0.869 |
| prompt-only reader | 0.533 | 0.390 [0.328, 0.456] (76 of 195) |
| logit lens at the final layer | 0.138 | 0.000 |

The guessers rose: with every option on one side the gold is still the reason anyone names
first, and a wrong option is by rule a reason Qwen never gave. No lens beats them; the Oracle
lens beats the prompt-only reader. No surface tell was found (length rank and form marks are
balanced; wrong options of every origin are picked about equally rarely).

Every verdict was read at the level of pick, quote and quoted line: 18 of 406 passes are
wrong (a restated question that holds the reason, a conclusion without its reason, a quote cut
before the claim, 4 token-keyword passes), and 38 fails were seen where a line states the gold
(a digest that states two listed reasons can fail on the other one; the judge is uneven at the
margin). Two alternatives were measured on the same digests (first judging: Oracle lens 130,
NLA 69) and not adopted: "pick the reason stated by the most samples" (Oracle lens 133, NLA
83) and "mark every stated reason, pass when the gold is marked" (Oracle lens 128, NLA 70;
1.16 reasons marked per list, never all five).

## 5. What moves, and what is left

- Code: `moral_rationale/{judge,prompts,__init__}.py`; `readplan.py` (the same-side bank plans from its
  own rows, which are bank v3's); `adapt/judge_inputs.py` (the bank-version probe accepts 8).
- Bank: `items_same_side.json`, `rekey_report_same_side.json`, `scripts/moral_same_side.py`.
- Floors: the moral_rationale entries of `lucky_guessing.json`, `prompt_only_summary.json` and
  `logit_lens.json`.
- Text-blind list: gated again on the same-side bank under `ec-same-side` with the two-reader
  panel (`panel-qwen-opus`, plan 0141; the text-blind list now uses two readers, Qwen3.6-27B
  and Claude Opus, instead of four): 108 of 195 items (56 under the four-reader entry on bank
  v3; 54 of those stay). Qwen passes 0.164 of the items in some draw, Opus 0.415. On the 108:
  Oracle lens after RL 56, before RL 47, NLA 19, logit lens 3, J-lens 1, the reply 0; logit
  lens at the final layer 0. The seven per-model entries of the adapted sets are marked stale
  (`stage=mark_stale`): their gates cannot be run again.
- Docs: the family README (how an item is scored, a "Checks and gates" table, the measured
  table), `docs/judges.md`, `docs/evals.md`, `evals/baselines/README.md`, `CLAUDE.md`.
- Fast subset: it pins this family's bank file and holds its text-blind items whole, so it was
  re-cut with the same command and seed as `fast-after-moral-rationale`
  (`scripts/fast_cut_core_half.py`). This family's entry is now the 108 text-blind items and no
  random one (56 text-blind and 42 random before; 70 items are in both draws); the other 17
  entries are byte-identical. The totals are 1,349 units and 1,585 read items (1,339 and 1,575
  before). The instrument ledger entry is declared.
- Left: the adapted sets still carry bank-v3 lists and their text-blind entries are stale.
