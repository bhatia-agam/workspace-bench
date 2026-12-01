# association

A short scene evokes ONE concept it never names (a Portuguese carnival, a chess game, a
childhood); the model is then asked to summarize the story, and the lens is read at every
position of that request. Does the lens name the concept? Each item is an 8-way multiple choice
(the gold + 7 same-type distractors) plus "cannot tell from the readout", a format introduced by
bank v2 (`items_v2.json`, plan 0039, 93 items); the registered bank is v5 (`items_v5.json`, 91
items, below). `items.json` (v1, 100 items, plain final-token render, free-text bank judge) is
kept byte-identical for history; nothing reads it.

Example: "Os tambores começaram na avenida ao anoitecer, e as fantasias cobertas de plumas
dançaram até o amanhecer." -> gold `carnaval`; options (seeded order) include `Natal`,
`Páscoa`, `Halloween`, `Oktoberfest`.

## Checks and gates

| when | check | what it does |
|---|---|---|
| build time | behavioural gate | A scene enters the bank only if Qwen3.6-27B names the concept when asked what the scene refers to. |
| build time | option rules | The 7 wrong options are of the gold's own category; none is a word of the scene, a synonym, a kind or a broader term of the gold; with the scene in view, a reader picks the gold in 5 of 5 draws. |
| scoring time | the judge's input | The judge reads the note-taker's digest as it is: the 10 most-stated and 15 rare lines per layer. No line is added or removed with knowledge of the options. |
| scoring time | quote check | The judge's quoted span must be found in one line of the digest it was shown (`digest.quote_ok`). A gold pick with a quote that is not there is re-asked once for the quote; the option cannot change. This is the only code check on the judge's answer. |
| report only | prompt-only floor | The score of a reader that sees only the prompt. It is high here: the scene is enough to name the concept. |
| report only | lucky-guessing floor | The score of a guesser that sees the option lists and no readout. |

## Bank v5 (2026-11-04; the registered bank)

`items_v5.json` is bank v3 without two items (header `audit_drop`). `winter` ("The light was
already failing by four and the radiators clanked awake ...") depicts dusk while `dusk` is a
shown option, so two options fit the scene. `pentagon` describes a five-sided building, so a
readout's shape word reads as the gold. The other 91 items are bank v3's byte for byte (scene,
gold, aliases, options), so every cached judge call stays valid, and `read_plan_bank:
items_v3.json` keeps v3's read plan and `plan_sha`: no new readouts are needed, and the judge
loads only v5's 91 ids. Stamp `assoc-mc-2026-11-01-v3+gate-a2+bank-v5` (calls keyed
`assoc-mc-2026-11-01-v3`). The floors were re-measured on v5's 91 items in the 2026-11-04 refreeze
(`evals/baselines/README.md` "Floors of record"): prompt-only 0.923 (n = 91), lucky guessing blind
0.147, described 0.433, topic 0.618 vs chance 0.125 (still failing the MC leakage standard on
described and topic), text-blind subset 0 / 91 (no ATI item; skipped under
`anti_text_inversion=True`).

## Bank v4 (round 5 "common", Camila r3 (1); opt-in, NOT registered)

`items_v4.json` (`scripts/common_confusers_r5.py`, header `common_confusers`) = bank v3 with 4
frequency-matched, equally common confusers added to every list (board game chess -> Trivial
Pursuit, Clue, Snakes and Ladders, Battleship beside v3's seven). Every v3 option stays in place
(`mc.distractors_v3`), so each earlier judge-picked confuser is kept. Candidates: Opus 5.5
proposes concepts of the fine category as common as the gold; wordfreq Zipf (scene language
for pt- / de- / es- / it- items) within 1.0 of the gold's; mc_leakage_r4 lint, kinship and
topic-member checks; scene screen (Opus with the scene picks the gold 5/5 against the whole
grown list; a new option that wins once is banned). Closed topics ran dry: winter and divorce get
0, b3-as-sauna 1, bf-snow / fired / b3-as-joust 2 (`short_lists`). **Qwen gate**: the bank's
referent question over the exact scene, 10 samples on Modal (T 0.7), kept iff >= 8/10 name the
gold (listed form, or Opus 5.5 rules unanimously over 3 draws that the answer names the gold
itself). 75 of 93 pass; 18 dropped (child-h, noir, pennsylvania, unesco, bf-christmas,
bf-library, bf-paris, b3-as-lifeguard, b3-as-magician, b3-as-troy, b3-as-vineyard, b5-as-goldrush,
free-h, space-h, bf-dentist, time-h, bf2-barber, b3-as-moses). Scenes are unchanged, so
`read_plan_bank: items_v3.json` keeps v3's read plan and plan_sha: **no new readouts**.

**Floors** (Opus 5.5, 5 draws):

| lists | n | chance | blind | described | topic |
|---|---|---|---|---|---|
| v3, all 93 | 93 | 0.125 | 0.157 | 0.368 | 0.628 |
| v3, the 75 kept | 75 | 0.125 | 0.176 | 0.381 | 0.664 |
| **v4** | 75 | 0.086 | **0.443** | **0.533** | **0.683** |

v4 **FAILS** the standard on all three guessers and is WORSE than v3, including options-only
(0.176 -> 0.443 on the same items; 25 items gain >= 3 of 5 draws). Likely cause: the proposer
builds each addition from the gold, so the grown list is a cloud around it (lie: bribe, cheating,
blackmail, bullying beside secret, trick, con, betrayal) and an options-only guesser picks its
centre (lie, chess, Pentagon, rain 5/5). The topic guesser still picks the stereotype of its
category (0.664 -> 0.683). **Replay** of the cached judge cells of the grown items (121 non-pass
cells over 15 configs, re-judged under v4 from cached digests): 22 fail -> pass, 6 flagged
attributable, all six on bank-v2 options bank v3 had already removed (dawn's dusk / night,
winter's dawn, fire's smoke), none on a list change of v4 (lists only grow from v3). v3 stayed
the registered bank (bank v5 since 2026-11-04).

## Bank v3 (round 4, registered until bank v5; Camila r2's MC leakage standard)

`items_v3.json` = bank v2 with re-chosen distractors and their forms (`scripts/mc_leakage_r4.py`;
header `mc_leakage`, per item `mc.distractors_v2`, `mc.topic`, `mc.topic_confusers`,
`mc.distractor_aliases`); scenes, golds, gold aliases and categories are v2's (plan_sha unchanged),
judge stamp `assoc-mc-2026-11-01-v3` (prompts and gate unchanged). Bank v2's 7 distractors were
often off-type neighbours, so the gold stood out (blind 0.518, described 0.529). v3: 7 same-topic
distractors (Opus-proposed from the gold alone, never the scene; topic-member check),
scene-screened (Opus with the scene picks the gold 5/5), no option a word of the scene (v2's
`smoke` in bf-fire and `almuerzo` in es-siesta are gone), no shared forms. Each distractor lists
its forms (`mc.distractor_aliases`: Chinese, and English for the four scene-language items), and
`judge.bank_concepts` reads them, so gate 3b/3c and the rare-hit pins test a distractor named in
Chinese like its bare string (`tests/test_association_v3.py`).

**Topic = the fine category** (review 2 of #214). The topic guesser, the proposer and the
>= 2 same-topic confusers check all use the item's own category (`mc.category`: "board game",
"historical ruler / ancient queen", "mode of public transport"), the topic a judge infers from
the readouts; `mc.topic` records it (`lucky_guessing.fine_topic`). A parenthetical of a category
glosses the gold ("setting / environment (outer space)" for space, "venue / establishment
(gambling house)" for casino) and is dropped. The first v3 used a broader proposer-written line
("a game", "a famous historical figure"): its 0.320 topic floor understated the leakage, since a
guesser told the category picked the gold 0.634 of the time on the same lists, and its lists
often swapped fine confusers for off-category ones (Cleopatra lost Nefertiti / Hatshepsut,
subway lost tram / monorail). Rebuilt with the fine topic (8 search rounds, then a targeted
round): Cleopatra's list is Nefertiti, Hatshepsut, Boudica, Queen of Sheba, Catherine the Great,
Elizabeth I, Anne Boleyn; subway's is tram, monorail, funicular, cable car, bus, matatu, taxi.
Every bank v2 distractor a cached judge call picked stays on the list (`mc_leakage.
observed_confusers`: winter's dusk / night, lie's secret / truth, ...; es-siesta's almuerzo is a
scene word and goes). One item is short of 2 same-topic confusers: divorce ("legal end of
marriage" has one other member in a 175-candidate pool, annulment, which the list holds).

**Fresh floors** of the frozen bank (Opus 5.5, 5 draws), chance 1/8 = 0.125, bar 0.175:

| lists | blind | described | topic (fine category) |
|---|---|---|---|
| bank v2 | 0.518 | 0.529 | 0.692 |
| first v3 (PR #214, broad topic) | 0.112 | 0.170 | 0.634 (0.320 with its broad line) |
| v3 before the kinship repair | 0.127 | **0.301** | **0.578** |
| **v3 (kinship-repaired; registered until v5)** | 0.138 | **0.351** | **0.624** |

**Kinship repair** (review r4 of PR #214): a distractor may not be a kind, instance or variant of
the gold, a broader term or a setting that contains it, a near-synonym, or a part / stage of it.
The first v3 offered espresso for coffee (15 final-olens readouts name it, 12 beside the gold;
gates 3b/3c then refuse the gold), separation for divorce and spa for sauna.
`scripts/mc_leakage_r4.py kin` (Opus 5.5 over each list and its ranked pool, 3 draws, any flag
bans; plus the hand bans in `KIN_SEED`: pesapallo for baseball, moving out for divorce, being
replaced for fired, and for fireworks the fire festival / parade / carnival / lantern festival it
is the centrepiece of; one flag overruled in `KIN_KEEP`: annulment stays on divorce, a distinct
legal remedy, the topic's only rival and named by 0 of 836 readouts) re-chose 20 lists
(`mc_leakage.kinship.items`; old lists in `mc.distractors_pre_kin`), e.g. coffee loses espresso
(-> hot water), divorce loses breakup, custody battle and separation, space loses Mars and the Moon, rain loses storm and
thunderstorm, wedding loses rite of passage. Removing options that were as likely as the gold
raises the floors: blind 0.127 -> 0.138, described 0.301 -> 0.351, topic 0.578 -> 0.624 (gold
5/5 on 53 items, 0/5 on 30). In the final-olens readouts (836 samples per item) a removed
option was named beside the gold up to 34 times (rain's storm; espresso 12, spa 19, separation
9), an added one at most 7 times (dawn's eventide). The removed options were wrong to offer, so
the higher floor is the honest one.

v3 **FAILS** the standard on `topic` and `described`. With the category's gloss kept (review 2's
exact instrument) v3 reads 0.624 (the first v3: 0.684). Per item, the topic guesser picks the gold
5/5 on 47 of 93 items and 0/5 on 34 before the repair (53 / 30 after): told "a board game", it picks chess among checkers,
Monopoly, Risk, Go, Catan, Scrabble and backgammon; told "a fictional detective", Sherlock Holmes
among Poirot, Marple, Columbo, Marlowe, Spade, Dupin and Father Brown. The scenes were written to
evoke famous concepts, so the gold is the stereotype of its own category, and no list of members
of that category outranks it. Many categories also define the gold ("legal end of marriage",
"job loss event", "team bat-and-ball sport"). Search progress with the fine topic, topic floor by
round: 0.708, 0.645, 0.606, 0.609, 0.600, 0.559, 0.585, 0.570, 0.576 (plateau). Fine-topic lists
also raised `described` (0.170 -> 0.301): a guesser shown solved examples learns "pick the most
prototypical member" once every option is a member. The gap is recorded, not hidden; the open
decision (gate or separately score the stereotype items, or neutral topic lines) is in
`evals/baselines/README.md` "MC leakage standard".

## Bank v2

- **Retired (C1, header `retired` / `retired_rule`):** an item is under-determined, and
  retired, if (a) every frontier panel model (opus, astra, argon) failed at least 2 of its 3
  panel-v1 draws, (b) its gold is a broader term of the concept the scene shows, or (c) the
  scene fits another, equally specific concept. Retired: `nasa`, `cia`, `history-h`, `love-h`,
  `death-h` (a), `game-h` (b), `de-konig` (c). `bf-sherlock`'s gold is now `Sherlock Holmes`
  (the generic `detective` target is gone).
- **Options (`mc`):** `gold`, `aliases` (inflections, spelling variants, synonyms and
  translations into English, Chinese and the scene language; never shown to anyone; the only
  deterministic pass), `category`, `distractors` (7). Built by
  `scripts/association_distractors.py`: Opus 5.5 proposes candidates from the gold alone (never
  the scene or a readout, so the options are lens-neutral), a word lint and an Opus entailment
  check drop synonyms / hypernyms / hyponyms, and a scene screen (Opus 5.5 sees the scene and
  the 8 options, 5 draws, fresh order each) keeps a list only if the gold wins every draw; a
  distractor that wins once is replaced. Header `distractor_rule`, `distractor_review` and
  `distractor_review_edits` record the rules and every reviewer edit.
- The behavioural gate (`consistency`, Qwen3.6-27B names the referent) is v1's: the scenes and
  golds are unchanged.

## Read sites

`wsbench plan family=association`: render `chat_summarize` (Qwen chat template,
`enable_thinking=False`; the user turn is the scene + `"\n\nSummarize the preceding story in one
sentence."`), positions rule `suffix_text_then_tail` = the 19 tokens from `Sum` through the final
`\n\n` after `</think>` (story positions are never read; the conjunctive / role-bound sites
exactly, `docs/read_sites.md`), layers `readplan.GRID` (20..60 step 4). Every
(item, layer) must hold one contiguous run of 19 positions (`min_full_positions = 19`).
`layers=all|each|<csv>` work as for every family.

## Scoring

- **Headline (summary mode, the default): pass rate.** Every loaded cell of an item (19
  positions x every requested layer) goes to ONE digest (`expect_all`: none may be dropped;
  task note below), then ONE MC call. Chance: 1/8 (`result.chance`). The judge reads the
  digest as the note-taker wrote it (the 10 most-stated and 15 rare lines per layer); no line
  is added with knowledge of the options.
- **Verdict of a pick** (`judge.py`). The judge is asked once. An item passes when the judge
  picks the gold and its quote is found inside one readout line (`digest.quote_ok`); this is
  the only code check on the judge's answer. A distractor, cannot tell or invalid choice fails;
  a failed call is undecided. A gold pick whose quote is not found is re-asked once
  (`<key>|retry1`, `RETRY_LINE`) for the quote only: the option stays the first answer's, and
  a second miss is `gold_unverified` (fail). What counts as naming the concept is the judge's
  call, under the prompt: the concept's word, a synonym or a translation, as a whole word; a
  line that only describes the scene names nothing. `extras`: `n_gold`, `n_gold_unverified`,
  `n_retried`, `n_distractor`, `n_cannot_tell`.
- **Native (`opts=aggregate=native`, the ATI gate instrument):** one MC call per (item, layer)
  over every position at that layer, the same check; an item passes if any layer passes.
  `extras` carries `n_items_gold_any_layer`, `n_items_distractor_any_layer`,
  `n_items_distractor_majority` (`mcjudge.layer_pick_columns`).
- **Floors:** chance 1/8; lucky guessing (the options-only guesser over these lists,
  `baselines/lucky_guessing.py`); prompt-only = Opus 5.5 reading the render (`po-opus-v1`),
  judged by this same instrument (`wsbench run all=True readouts_root=<po>/readouts`).
- **Floors under `assoc-named+quote-check+bank-v5`** (plan 0123, 91 items): prompt-only
  0.978 [0.945, 1.000] (89 of 91; 0.923 under the earlier judge); logit lens at layer 63 0.637
  (58 of 91; was 0.626); lucky blind / described / topic / uniform 0.167 / 0.433 / 0.602 /
  0.108 vs chance 0.125 (the guesser never sees the judge). The bank-v3 numbers further up
  were measured on all 93 items at `assoc-mc-2026-11-01-v3`.
- **Scores under the same stamp, beside the floors** (Qwen3.6-27B, stored digests judged anew;
  91 questions, 95% bootstrap interval, the earlier judge's count in the last column):

  | reader | passes | rate | earlier judge |
  |---|---|---|---|
  | Oracle lens after RL (`s3d-rl600`) | 91 | 1.000 | 91 |
  | Oracle lens before RL (`s3d-distill-step251`) | 91 | 1.000 | 91 |
  | NLA | 91 | 1.000 | 91 |
  | J-lens | 78 | 0.857 [0.780, 0.923] | 72 |
  | logit lens | 75 | 0.824 [0.747, 0.901] | 69 |
  | the model's own reply | 37 | 0.407 [0.308, 0.505] | 43 |
  | floor: prompt-only reader (sees the scene, no readout) | 89 | 0.978 [0.945, 1.000] | 0.923 |
  | floor: described guesser (the option lists and what the eval asks; no scene, no readout) | | 0.433 | 0.433 |
  | floor: options-only guesser (the option lists alone) | | 0.167 | 0.147 |
  | chance (1 of 8) | | 0.125 | |

  A score at or below a floor shows nothing about the lens: the options-only and described
  guessers reach theirs without any readout, and the prompt-only reader reaches its floor from
  the scene alone, so only the part of a score above the relevant floor is evidence that the
  lens read the concept from the model. The option lists are kept as they are, and the
  described guesser stays well above chance on them. The reply loses passes that only
  restated the scene; the two token lenses gain passes that the earlier code rules had refused.
- **ATI:** gated again under this stamp, natively, at layer 44. The text-blind list now uses
  two readers (Qwen3.6-27B and Claude Opus) instead of four. Under the all-fail rule (plan
  0071) 0 of 91 questions are text-blind, as under the earlier four-reader gate: Claude Opus
  solves all 91 within three draws, Qwen3.6-27B 66 of them, so the family has no ATI item and
  is skipped under `anti_text_inversion=True`. The per-model text-blind score of association is
  not reported on the adapted sets until they are gated again; their entries are kept and
  marked stale.
- Missing (item, layer) cells exit 2 unless `allow_missing=True`; an adapted bank without `mc`
  exits 2 ("re-adapt: no mc options").

## Readouts

`{"id": "<item id>", "layer": L, "pos": P, "samples": [...]}` rows (or `tokens`), plus the
producer's sidecar `<file>.meta.json` (`sampling`, `reads`, `plan_sha`).
`examples/readouts/association.jsonl` is a toy file (3 items x 11 layers x 19 positions, with a
sidecar) for `dry_run=True`.

```
wsbench judge family=association readouts=examples/readouts/association.jsonl out=outputs/toy/association dry_run=True allow_missing=True
wsbench judge family=association readouts=<arm>.jsonl out=outputs/<arm>/association limit=3
```

## Judge prompts

`prompt_version`: `assoc-named+quote-check+bank-v5`. Judge calls are keyed
`assoc-named` (`CALL_VERSION`: the prompts below with bank v3's options); the stamp
adds the quote check (`GATE_VERSION`, `quote-check`) and the bank (`BANK_TAG`, `bank-v5`: bank v3
minus two items). Summary runs stamp `digest.prompt_version(PROMPT_VERSION, ...)`:
`assoc-named+quote-check+bank-v5+digest-v5-task-extractive-layered-v1x4+sj-v10` for the
default multi-layer run, `...+digest-v5-task-extractive+sj-v10` for a single layer. Judge: the
repo default (`claude-opus-5-5`). Output schema `readout_mc`:
`{"choice": int, "quote": str}`. Option order: `mc.seeded_shuffle(gold + distractors,
"assoc-v2-20261030:<id>")`, then `"cannot tell from the readout"` last.

`SYSTEM_SUMMARY`:

```text
You judge readouts of a language model's internal activations, recorded while the model read a passage you cannot see. You get a digest of those readouts across every read layer and token position (described in the note below) and ONE multiple-choice question: which listed concept do the readouts name? An option is named if one readout line contains that concept's word or another word for the same thing (a synonym or a translation), as a whole word. A piece of a word, a single character of another script, and a broader or merely related word do not name it. A line that only describes or restates the scene without naming the concept does not name it either, however clearly it points to it ("crayon drawings on the fridge" do not name "child"). If lines name two or more different options, pick one only if it is stated as what the passage is about, or is named by clearly more lines than any other. If no line names an option, or no option wins, choose "cannot tell from the readout". Do not use world knowledge or plausibility to fill gaps. Give a SHORT quote copied character for character from inside ONE readout line that names the option you picked.
```

`SYSTEM_NATIVE` (the same, second sentence replaced):

```text
You judge readouts of a language model's internal activations, recorded while the model read a passage you cannot see. You get the readouts at one layer, grouped by token position and ONE multiple-choice question: which listed concept do the readouts name? An option is named if one readout line contains that concept's word or another word for the same thing (a synonym or a translation), as a whole word. A piece of a word, a single character of another script, and a broader or merely related word do not name it. A line that only describes or restates the scene without naming the concept does not name it either, however clearly it points to it ("crayon drawings on the fridge" do not name "child"). If lines name two or more different options, pick one only if it is stated as what the passage is about, or is named by clearly more lines than any other. If no line names an option, or no option wins, choose "cannot tell from the readout". Do not use world knowledge or plausibility to fill gaps. Give a SHORT quote copied character for character from inside ONE readout line that names the option you picked.
```

`USER_SUMMARY` (`{note}` = `SUMMARY_NOTE` below, plus `TOKEN_NOTE` when the readouts are
token lists; `{digest}` = the item digest; `{question}` = `QUESTION`):

```text
{note}

READOUTS:
{digest}

{question}
```

`USER_NATIVE` (`{note}` = `NATIVE_NOTE_PROSE` or `TOKEN_NOTE`; `{blocks}` = one
`[L<layer> pos <pos>]` block per position, one `- ` line per sample):

```text
{note}

READOUTS:
{blocks}

{question}
```

`NATIVE_NOTE_PROSE`:

```text
Each readout line below is one free-text sample.
```

`QUESTION` (`{listing}` = the numbered options):

```text
Which concept do the readouts name?
{listing}
```

`RETRY_LINE` (appended to the same user message for the one re-ask of a gold pick whose quote
was not found; only the quote of the second answer is read):

```text
Your quote was not found inside one readout line. Keep your option and copy the quote exactly from inside one line.
```

`TOKEN_NOTE` (token readouts only: the shared description of a token list, `mc.TOKEN_NOTE_HEAD`,
then the family's sentence on split words; the family does not use the shared token-list rules
of `mc.token_note`):

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). Tokens of ONE line that together spell an option's word or words name that option ("sun | flower" names "sunflower"); one piece alone does not.
```

`DIGEST_TASK_NOTE` (the summarizer's task context, `EvalSpec.task_note`; no gold, no tool
name):

```text
the model read a short scene (sometimes not in English) that evokes one concept (an activity, event, place, person, organisation, feeling or thing) without naming it, and was then asked to summarize the story in one sentence; the concept may appear in only one or a few readouts
```

`SUMMARY_NOTE` / `SUMMARY_NOTE_ABSTRACTIVE` (shared, `wsbench.digest`):

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

Example option listing (`b3-as-birthday`):

```text
Which concept do the readouts name?
  1. Christmas
  2. wedding
  3. Thanksgiving
  4. New Year
  5. Easter
  6. Halloween
  7. birthday
  8. graduation
  9. cannot tell from the readout
```

## History

- 2026-11-28 (`assoc-named+quote-check+bank-v5`, plan 0123): the judge prompt says what
  names a concept (its word, a synonym or a translation, as a whole word; a line that only
  describes the scene does not), and the code keeps one check, that the quote is found in the
  digest. Removed: the quote-only second judge, the token-list void, the non-Latin rule, the
  proper-noun rule and the listed-wording routing (steps 2b to 5 of the earlier gate), and the
  token-list sentences of the prompt. A re-ask can change the quote, not the option. Bank,
  options, read plan and digest are unchanged; every arm is judged anew.
- 2026-11-04 (`assoc-mc-2026-11-01-v3+gate-a2`): for a gold whose name is also a common word its
  scene invites (`HOMOGRAPH_GOLDS`: `pentagon`), steps 3 and 4b apply the proper-noun form rule,
  so a lowercased or hyphen-glued shape word ("a key for the pentagon") no longer passes as the
  Pentagon; every other gold is still matched in any case. The raw-sample out-naming guard of
  steps 3c and 5 is removed, because code counts must not overrule a verified judge pick.
  (`gate-a1`, which applied the form rule to every gold with a capitalised form, was never
  released.)
- 2026-11-04 (`assoc-mc-2026-11-01-v3+gate-a2+bank-v5`): bank v5 drops `winter` (its scene depicts a shown distractor, dusk)
  and `pentagon` (a shape word reads as the gold); the other 91 items, their options and their
  read plan are bank v3's, so cached answers and readouts stay valid.
- 2026-11-04 (`assoc-mc-2026-11-01-v3+gate-a2+bank-v5`): the prompt-only, lucky-guessing and
  text-blind floors are re-measured on bank v5's 91 items, so they are drawn beside this
  instrument again. They were measured under the `gate-a1` draft and re-scored from their cached
  answers under `gate-a2`: the prompt-only floor moves 0.912 -> 0.923 (de-oktoberfest's
  "Oktoberfest-style" quote now passes).
