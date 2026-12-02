# Plan 0143: the multilingual language leg reads a language named by a top-k token

Owner request (Agam, 2026-12-01): "if in multilingual the language is named but not inside a
phrase specifically that's fine", then "make a PR w the multilingual updates that makes sense".

The four multilingual evals (multilingual, multilingual_st, multilingual_typo,
multilingual_multihop) pass an item on a content leg AND a language leg. The language leg
(`regex.language_leg`, a code check on the raw samples, no judge call) held when at least one raw
sample named the passage's language in a naming context (`languages.naming_forms`): an English
name only inside a phrase ("in Greek", "Greek:", "(Greek)"), the Chinese name as it is, the
autonym's naming forms. A ranked token list cannot write a phrase, so the token lenses scored
about 0 on the leg whatever they read: on the stored Qwen3.6-27B runs the J-lens had the passage's
language as a bare top-10 token in 89 of 100 multilingual items and the leg in 7.

## The rule

On a token readout, a top-k token that IS the bare English name of the passage's language (the
whole token, surrounding space dropped: `languages.token_language`) also credits the leg, when
no other language of the table is named by as many tokens of the item's read window
(`regex.LanguageLeg.by_tokens`; `LANGUAGE_TOKEN_MIN = 1`). Prose samples are scored exactly as
before. Case is kept where the table says so ("Polish", never the verb "polish"); a word that
only contains a name ("Germanic", "Greeks", "-Greek") and a country ("Greece") are not names.

Why not a bare name everywhere. Scoring the bare English name as a whole word in every sample
(prose too) was measured first. It added 34 passes to the two O-lenses over the four evals, and a
hand read of all 34 found 0 where the readout names the passage's language: 30 are adjectives of
something else in a made-up continuation ("a Polish village", "the Greek basketball team", "a
Korean surgeon", "the Russian Far East"; in one item "ancient Greek scholar" in 43 samples, from
the passage's own topic) and 4 are unclear. That is the case the naming contexts were written
for, so prose keeps them.

Why the rival guard. A hand read of 48 newly passing token-lens items (J-lens and logit lens)
found 36 where the name sits in lists of the language's own country and culture tokens over
several layers ("Greece | Greek | Athens", "Israeli | Israel | Hebrew"), 12 where it is in one
list only, and 0 that name a wrong language. Other languages' names are rare as tokens on the
three single-fact evals (J-lens: some other language is a token in 24 of 100, 10 of 99 and 31 of
88 items, and never as often as the passage's language on multilingual and multilingual_st) but
common on multilingual_multihop, whose passages are about foreign people and places (65 of 89
items; 25 of the 80 items that hold the passage's language as a token hold another language at
least as often, e.g. "Chinese | China | Beijing | ... | Vietnamese" on a Vietnamese passage about
a Chinese mountain). The guard makes the leg pass for one language at most. It costs one item
the hand read called deserved (mlmh-tr-paslanmaz-sheffield: "Turkish" in 5 tokens, "German" in
15).

## Scores, Qwen3.6-27B (the stored full runs of 2026-11-24; passes of n decided items)

No judge call, no new read: the content legs are the stored rows', and the language leg is
recomputed on the stored readouts with this branch's code. With the earlier rule the recomputed
leg equals the stored one in all 2,236 rows. Result files in the repo's format and the hand-read
table are kept outside the repo (PR text).

| method | multilingual (100) | multilingual_st (99) | multilingual_typo (88) | multilingual_multihop (89) |
|---|---|---|---|---|
| O-lens after RL | 89 -> 89 | 79 -> 79 | 64 -> 64 | 47 -> 47 (of 88) |
| O-lens before RL | 74 -> 74 | 58 -> 58 | 48 -> 48 | 41 -> 41 |
| NLA | 100 -> 100 | 88 -> 88 | 86 -> 86 | 83 -> 83 |
| J-lens | 1 -> 57 | 18 -> 47 | 1 -> 1 | 1 -> 4 |
| logit lens (layers 20 to 60) | 0 -> 9 | 0 -> 3 | 0 -> 0 | 0 -> 0 (of 88) |
| model reply | 0 -> 0 | 0 -> 0 (of 98) | 0 -> 0 | 0 -> 0 |

The J-lens language leg alone: 7 -> 89, 32 -> 73, 7 -> 62, 10 -> 58; the logit lens: 0 -> 13,
0 -> 3, 0 -> 20, 0 -> 19. Where the pass count stays near 0 (multilingual_typo,
multilingual_multihop) the content leg is what the token lenses miss (1 and 5 items for the
J-lens), not the language.

## Floors

- **Logit lens at layer 63** (`evals/baselines/logit_lens.json`): a token readout, so it is
  measured again. All 376 items of the four banks were read again at layer 63 (the repo's
  `wsbench produce method=logit_lens layers=63`, one B200) and scored with `wsbench run
  layers=63`, first under the earlier rule (to compare with the frozen entries), then under this
  plan's rule from the same digests and content answers (no call), and frozen with `wsbench
  freeze kind=logit_lens partial=True`.

  | family | n | frozen before | new reads, earlier rule | new reads, this plan's rule |
  |---|---|---|---|---|
  | multilingual | 100 | 0.000 | 0.000 | 0.000 |
  | multilingual_st | 99 | 0.000 | 0.000 | 0.000 |
  | multilingual_typo | 88 | 0.000 | 0.000 | 0.000 |
  | multilingual_multihop | 89 | 0.000 | 0.000 | 0.000 |

  The new reads reproduce the frozen 0.000 under the earlier rule, and the floor stays 0.000
  under this plan's rule: at layer 63 the top-10 tokens are continuations of the passage (in its
  own script), and in none of the 376 items is one of them the English name of the passage's
  language (content leg alone: 4, 9, 2 and 1 items). Every item was summarized (no partial or
  refused layer; the scoring was repeated until no call failed).

- **Prompt-only** (`evals/baselines/prompt_only_summary.json`): unchanged, 0.980 / 0.939 / 0.750
  / 0.854 (multilingual / multilingual_st / multilingual_typo / multilingual_multihop). The
  reader writes prose, and prose samples are scored as before, so no row can change; the four
  entries are restamped. The 376 prompt-only reads were made again on 2026-12-01 with the repo's
  commands (`wsbench baseline kind=prompt_only_opus stage=build / ask / readouts`; 0 refused, 0
  failed) and are kept unscored (Modal volume `wsb-multilingual-floors-bare-name`, `po/`; a copy
  under `/workspace/agam/bench/token-list-rule-test/floors/vol/po/`). To score them later (376
  digests and 188 multiple-choice calls): `wsbench run
  families=multilingual,multilingual_st,multilingual_typo,multilingual_multihop
  readouts_root=<po>/readouts out=<po>/judged allow_missing=True`.
- **Lucky guessing and text-blind**: restamped, not measured again
  (`scripts/restamp_multilingual_token_names.py`, with the prompt-only entries: 46 entries in
  the registered files and seven adapted sets' text-blind files). A lucky guesser sees only the
  option lists, which did not change, and the language is never guessed from a list. The
  text-blind gate reads these families' content units alone (`text_inversion.STRICTER_PASS_FIELD`,
  `content_hit`), and scores prose answers.

## Stamps

- `regex.LANGUAGE_LEG_VERSION`: `langleg-v1` -> `langleg-token-names` (the stamps of multilingual
  and multilingual_typo carry it).
- `prompts.MCRX_VERSION`: `mcrx-2026-11-03e` -> `mcrx-2026-12-01a` (multilingual_st,
  multilingual_multihop). `MCRX_CALL_VERSION` is unchanged: the MC prompts and inputs did not
  change, so cached content answers are re-scored.
- Rows gain `language_name_tokens` and `language_rival_tokens`.

- Ledger: `tests/golden/manifest_0101_declared.json` gains the four families' entries
  (`scripts/manifest_0101_declare.py`; the manifest keys are `multilingual` for the single-token
  family and `multilingual_mt` for the multi-token one).
- Fast subset: none of the four families is in `fast-after-poetry`; nothing is re-cut.
- The adapted sets' own floors and lens scores keep the stamps they were measured under.

## Tests

`tests/test_multilingual_language_tokens.py` (the token reader, the leg on token and prose cells,
the rival guard, the case-kept name, all four families), `tests/test_restamp_multilingual_token_names.py`
(the restamped entries and the script's refusals).
