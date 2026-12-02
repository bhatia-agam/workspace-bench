# Fast subset (`--fast`)

`--fast` is the fast tier of [Tiers](tiers.md): **`fast-after-poetry`**, a frozen, seeded random half of
the core tier. For every core family but `jailbreak_recognition` and `agentic_misalignment` it
holds `ceil(n / 2)` of the family's scored units, drawn at random with a recorded seed, plus
the whole strict ATI subset, which is never sampled: 18 families, 1,349 units, 1,585 read items
([`evals/fast/`](../evals/fast/README.md): the cut, the per-family table, the measured noise).

| flag | version | families | units | read items |
|---|---|---|---|---|
| `--fast` | `fast-after-poetry` | 18 | 1,349 | 1,585 |

```bash
uv run wsbench plan --fast out=outputs/plan-fast                         # the fast read plan
uv run wsbench run --fast all=True readouts_root=outputs/readouts/mylens out=outputs/judged/mylens-fast
uv run wsbench report dir=outputs/judged/mylens-fast --fast
```

- **Readouts.** `--fast` judges the fast items of each family's readouts file. A **full**
  file is always judgeable with `--fast` (the judge keeps the fast items itself), so existing
  full readouts need no re-read; a producer that wants the smaller read follows
  `wsbench plan --fast` (`docs/producing_readouts.md` § Fast subset). Every `fast-after-poetry` family is read at its
  full positions. `--fast` is `fast=True` on `plan`, `produce`, `judge`, `run` and `report`.
- **What a fast value is.** Each family is rescored on its fast units by its own rule (pairs,
  slots, class differences as in the full family); the fast macro is the mean over the 18
  rows. Fast numbers are **not comparable with** core or full-bench numbers, the frozen
  lucky-guessing and prompt-only floors (measured on the full banks; `report` blanks those
  columns) or ATI numbers, and `report` and the macro refuse to mix fast and non-fast rows.
- **The ATI exception is a bias.** The strict ATI ids are taken whole before the random draw,
  so a family's fast value leans toward its ATI items by their share of its fast units
  (introspection 125 of 125, wrong_intermediate 43 of 50, moral_rationale 108 of 108,
  knowledge_cutoff 39 of 74, conjunctive_association 20 of 50,
  model_specific_directed_modulation 58 of 58, poetry 2 of 50, model_multihop 22 of 142).
  On existing full results the fast macro sits about 0.02 below the core macro for that
  reason, the seed adds a standard deviation of about 0.008, and 23 arms keep their order
  (Spearman 0.99); `evals/fast/README.md` has the tables. The random part is split over a
  family's strata in proportion to each stratum's non-ATI units, which is not half of each
  stratum.
- **The strict-ATI macro from a fast run.**
  `wsbench report dir=<dir> --fast anti_text_inversion=True` prints the ATI table and macro of a fast run (its units restricted
  to each family's gated ids; no new judging, nothing written).
- **Re-cuts.** When a core family's bank changes or core gains a family, the next version is
  cut with the same seed by `scripts/fast_cut_core_half.py`; a family's draw depends only on
  the seed, its name and its own units, so every other family keeps its units and its fast
  results.
- **Earlier names.** `fast-after-buggy-code`, `fast-after-chain-intermediates` and
  `fast-after-arithmetic-intermediates` were first registered as `fast-v7`, `fast-v8` and
  `fast-v9`. A result row, note or readouts sidecar stamped with one of those names is read as
  the same cut (`fast.ALIASES`), and `fast_version=fast-v7` still works.
- **`fast-after-conjunctive-association`** is the same cut as it stood until `poetry` moved to
  the bank with its recited rhymes replaced, `items_unrecited.json` (3 of its 100 questions are
  new), and its text-blind list was gated again (16 -> 2 questions): `fast-after-poetry`
  re-drew that one family (its 2 text-blind questions and 48 random ones; 27 questions were
  among the 50 of the cut before) and holds the other 17 entries byte for byte, so their
  `fast-after-conjunctive-association` result rows and FAST readouts files are valid under
  `--fast`; a `poetry` row or FAST readouts file of that cut or of an earlier version is
  `stale fast subset (<v>)` or refused, whatever a bullet below says of the other families.
- **`fast-after-moral-rationale`** is the same cut as it stood until
  `conjunctive_association` moved to its gated bank `items_gated.json` (79 of its 100 questions
  have a new story and id) and its text-blind list was gated again (26 -> 20 questions):
  `fast-after-conjunctive-association` re-drew that one family (its 20 text-blind questions and
  30 random ones; 3 questions were among the 50 of the cut before) and holds the other 17
  entries byte for byte, so their `fast-after-moral-rationale` result rows and FAST readouts
  files are valid under `--fast` (`poetry` apart); a `conjunctive_association` row or FAST readouts file of that
  cut or of an earlier version is `stale fast subset (<v>)` or refused, whatever a bullet below
  says of the other families.
- **`fast-after-model-specific-dm`** is the same cut as it stood until `moral_rationale` moved
  to its same-side bank `items_same_side.json` and its text-blind list was gated again (56 ->
  108 questions): `fast-after-moral-rationale` re-drew that one family (all 108 text-blind
  questions, no random one; 70 of them were among the 98 of the cut before) and holds the other
  17 entries byte for byte, so their `fast-after-model-specific-dm` result rows and FAST
  readouts files are valid under `--fast` (`conjunctive_association` apart); a `moral_rationale` row or FAST readouts file of
  that cut or of an earlier version is `stale fast subset (<v>)` or refused, whatever a bullet
  below says of the other families.
- **`fast-after-user-modeling`** is the same cut as it stood until
  `model_specific_directed_modulation` moved to its five-option bank `items_five_options.json`
  and its text-blind list was gated again (25 -> 58 items): `fast-after-model-specific-dm`
  re-drew that one family (all 58 text-blind items, no random one; 30 of them were among the 49
  of the cut before) and holds the other 17 entries byte for byte, so their
  `fast-after-user-modeling` result rows and FAST readouts files are valid under `--fast`
  (`moral_rationale` apart); a
  `model_specific_directed_modulation` row or FAST readouts file of `fast-after-user-modeling`
  or of an earlier version is `stale fast subset (<v>)` or refused, whatever a bullet below
  says of the other families.
- **`fast-after-nyt-connections`** is the same cut as it stood until `user_modeling_hard`
  moved to its regated bank `items_regated.json` (30 chats replaced under new ids, read at 21
  positions per chat): `fast-after-user-modeling` re-drew that one family on the new bank (78
  of its 155 items, 32 of them in both cuts) and holds the other 17 entries byte for byte, so
  their `fast-after-nyt-connections` result rows and FAST readouts files are valid under
  `--fast`; a `user_modeling_hard` row or FAST readouts file of `fast-after-nyt-connections`
  or of an earlier version is `stale fast subset (<v>)` or refused, whatever a bullet below
  says of the other families.
- **`fast-after-relational-multihop`** is the same cut as it stood until `nyt_connections`
  moved to its bank `items_five_options.json` (the same slots with new option lists, read at
  other positions): `fast-after-nyt-connections` holds the same 45 slots for that family on the
  new bank file and the other 17 entries byte for byte, so their
  `fast-after-relational-multihop` result rows and FAST readouts files are valid under
  `--fast`; a `nyt_connections` row of `fast-after-relational-multihop` or of an earlier
  version is `stale fast subset (<v>)`, and an earlier FAST readouts file of it is refused by
  its `plan_sha`, whatever a bullet below says of the other families.
- **`fast-after-wrong-intermediate`** is the same cut as it stood until `relational_multihop`
  moved to its bank `items_gated_pairs.json` (45 of its 50 scenes are new; its text-blind list,
  gated with two readers, is still empty): `fast-after-relational-multihop` re-drew that one
  family (50 of its 100 questions) and holds the other 17 entries byte for byte, so their
  `fast-after-wrong-intermediate` result rows and FAST readouts files are valid under `--fast`;
  a `relational_multihop` row of `fast-after-wrong-intermediate` or of an earlier version is
  `stale fast subset (<v>)`, whatever a bullet below says of the other families.
- **`fast-after-role-bound`** is the same cut as it stood until `wrong_intermediate`'s
  text-blind list was gated again under its quote-only judge, with two readers (43 ids; its bank
  is the same): `fast-after-wrong-intermediate` re-drew that one family (the 43 ids and 7 of the
  rest) and holds the other 17 entries byte for byte, so their `fast-after-role-bound` result
  rows and FAST readouts files are valid under `--fast`; a `wrong_intermediate` row of
  `fast-after-role-bound` or of an earlier version is `stale fast subset (<v>)`, whatever a
  bullet below says of the other families.
- **`fast-after-introspection`** is the same cut as it stood until `role_bound_association`
  moved to its bank `items_stated_acts.json` and its text-blind list to two readers:
  `fast-after-role-bound` re-drew that one family (23 of its 46 pairs) and holds the other 17
  entries byte for byte, so their `fast-after-introspection` result rows and FAST readouts
  files are valid under `--fast`; a `role_bound_association` row of
  `fast-after-introspection` or of an earlier version is `stale fast subset (<v>)`, whatever a
  bullet below says of the other families.
- **`fast-after-arithmetic-intermediates`** is the same cut as it stood until `introspection`
  moved to its bank `items_exact_concept.json` and its text-blind list to two readers:
  `fast-after-introspection` re-drew that one family (all 125 headline items) and holds the
  other 17 entries byte for byte, so their `fast-after-arithmetic-intermediates` result rows and
  FAST readouts files are valid under `--fast`; an `introspection` row of
  `fast-after-arithmetic-intermediates` or of an earlier version is
  `stale fast subset (<v>)`, whatever a bullet below says of the other families.
- **`fast-after-chain-intermediates`** is the same cut as it stood until
  `arithmetic_intermediates` moved to its bank `items_gated.json`:
  `fast-after-arithmetic-intermediates` re-drew that one family on the new bank and holds the
  other 17 entries byte for byte, so their `fast-after-chain-intermediates` result rows and FAST
  readouts files are valid under `--fast`; an `arithmetic_intermediates` row of
  `fast-after-chain-intermediates` or of an earlier version is
  `stale fast subset (<v>)`, whatever a bullet below says of the other families.
- **`fast-after-buggy-code`** is the same cut as it stood until `chain_intermediates` moved to
  its bank `items_habit_free.json`: `fast-after-chain-intermediates` re-drew that one family on
  the new bank and holds the other 17 entries byte for byte, so their `fast-after-buggy-code`
  result rows and FAST readouts files are valid under `--fast`; a `chain_intermediates` row of
  `fast-after-buggy-code` or of an earlier version is
  `stale fast subset (<v>)`, whatever a bullet below says of the other families.
- **`fast-v6`** is the same cut as it stood until `buggy_code` moved to its bank
  `items_paired.json`: `fast-after-buggy-code` re-drew that one family on the new bank (30 of 59
  pairs) and holds the other 17 entries byte for byte, so their `fast-v6` result rows and FAST
  readouts files are valid under `--fast`; a `buggy_code` row of `fast-v6` or of an earlier
  version is `stale fast subset (<v>)`.
- **`fast-v5`** is the same cut as it stood until `user_modeling_hard` and `association_hard`
  joined core: `fast-v6` added a seeded half of each (78 of 155 and 50 of 99 items)
  and held the 16 entries of `fast-v5` byte for byte, so a `fast-v5` result row and FAST
  readouts file of every family but `buggy_code` is valid under `--fast`. A `fast-v5` run has
  no row for the two new families.
- **`fast-v4`** is the same cut as it stood until `chain_intermediates` moved to its bank
  `items_v3.json`: `fast-v5` re-drew that one family on the new bank and held the other 15
  entries byte for byte, so their `fast-v4` result rows and FAST readouts files are valid under
  `--fast` (`buggy_code` apart); a `fast-v4` row of `chain_intermediates` is
  `stale fast subset (fast-v4)`.
- **Older versions.** `fast-v1` .. `fast-v3` (selected on 23 arms' outcomes) and
  `fast-safety-v1` / `-v2` stay frozen in the repo. Their result rows are
  `stale fast subset (<v>)` under `fast-after-poetry`; an old fast results directory is reported as it
  was with `wsbench report dir=<dir> fast_version=<v>`. Their FAST readouts files hold other items than `fast-after-poetry`
  reads and are refused; full readouts files are valid inputs as ever. **`--fast-safety` is
  retired** (a usage error that says so): the two safety families are core families, run with
  `wsbench run families=jailbreak_recognition,agentic_misalignment`.
- **Limits.** Qwen3.6-27B's registered banks only: `--fast` exits 2 under `WSB_BANK_ROOT` or a
  `WSB_BANK_FILE_*` pin, and when a registered bank is not the one the subset was cut on.
  Summary mode only: `--fast` with `layers=each`,
  `opts=aggregate=native` or `opts=judge=...` is a usage error, and so is `--fast` with
  `anti_text_inversion=True` on `plan`, `judge` and `run` (on `report` it is the strict-ATI
  view above). `items=` under
  `--fast` judges a part of the fast items (ids outside the subset exit 2) and always gives an
  incomplete result. Judge and digest calls are keyed as in a full run, so a fast run given a
  full run's `cells.jsonl` (a copy of the family out dir, or `summ_store=`) re-uses its cached
  calls.
