# The fast subset (`fast-after-poetry`)

`fast_after_poetry.json` is the frozen subset behind `--fast` (plan 0104, Camila 2026-11-21): a seeded
random half of every core family but the two safety ones, with the strict ATI subset whole. 18
families, 1,349 scored units, 1,585 read items. It is `fast_v4.json`, the first such cut,
re-cut fifteen times with the same command and seed: on 2026-11-23 as `fast_v5.json` after
`chain_intermediates` moved to bank v3 (plan 0110: that family re-drawn on its new bank, the
other 15 entries byte-identical), then as `fast_v6.json` when `user_modeling_hard` and
`association_hard` joined core (plan 0114: a seeded half of each added, the 16 entries of
`fast-v5` byte-identical), and on 2026-11-27 as `fast_after_buggy_code.json` after `buggy_code`
moved to its paired bank (plan 0125: that family re-drawn on its new bank, the other 17 entries
byte-identical), and on 2026-11-30 as `fast_after_chain_intermediates.json` after
`chain_intermediates` moved to its habit-free bank (plan 0138: that family re-drawn, the other
17 entries byte-identical), and the same day as
`fast_after_arithmetic_intermediates.json` after `arithmetic_intermediates` moved to its gated bank (plan 0139: that family
re-drawn, the other 17 entries byte-identical), and on 2026-12-01 as
`fast_after_introspection.json` after `introspection` moved to its exact-concept bank and its
text-blind list to two readers (plan 0137: that family re-drawn, all 125 headline items, the
other 17 entries byte-identical), and the same day as `fast_after_role_bound.json` after
`role_bound_association` moved to its stated-acts bank and its text-blind list to two readers
(plan 0126: that family re-drawn, the other 17 entries byte-identical), and the same day as
`fast_after_wrong_intermediate.json` after `wrong_intermediate`'s text-blind list was gated
again under its quote-only judge, with two readers (plan 0136: that family re-drawn on the same
bank, 43 text-blind ids first, the other 17 entries byte-identical), and the same day as
`fast_after_relational_multihop.json` after `relational_multihop` moved to its gated-pair bank
(plan 0129: that family re-drawn on its new bank, the other 17 entries byte-identical), and
the same day as `fast_after_nyt_connections.json` after `nyt_connections` moved to its
five-option bank (plan 0131: that family's entry on the new bank file, the same slots, the
other 17 entries byte-identical), and the same day as `fast_after_user_modeling.json` after
`user_modeling_hard` moved to its regated bank (plan 0122: that family re-drawn on its new
bank, the other 17 entries byte-identical), and the same day as
`fast_after_model_specific_dm.json` after `model_specific_directed_modulation` moved to its
five-option bank and its text-blind list was gated again (plan 0132: that family re-drawn, all
58 text-blind items, the other 17 entries byte-identical), and the same day as
`fast_after_moral_rationale.json` after `moral_rationale` moved to its same-side bank and its
text-blind list was gated again (plan 0130: that family re-drawn, all 108 text-blind
questions, the other 17 entries byte-identical), and the same day as
`fast_after_conjunctive_association.json` after `conjunctive_association` moved to its gated
bank and its text-blind list was gated again (plan 0124: that family re-drawn, 20 text-blind
and 30 random questions, the other 17 entries byte-identical), and the same day as
`fast_after_poetry.json` after `poetry` moved to the bank with its recited rhymes replaced and
its text-blind list was gated again (plan 0121: that family re-drawn, 2 text-blind and 48
random questions, the other 17 entries byte-identical; "Re-cutting", below).
The cuts of plans 0125, 0138 and 0139 were
first registered as `fast-v7`, `fast-v8` and `fast-v9`: a result row, a note or a readouts
sidecar stamped with one of those names is read as the same cut (`fast.ALIASES`, `fast.name`),
and `fast_version=fast-v7` still works. Where a section below
says a row or a file counts "under `fast-after-buggy-code`", it counts under `fast-after-poetry` too, for every family
but `chain_intermediates`, `arithmetic_intermediates`, `introspection`,
`role_bound_association`, `wrong_intermediate`, `relational_multihop`, `nyt_connections`,
`user_modeling_hard`, `model_specific_directed_modulation`, `moral_rationale`,
`conjunctive_association` and `poetry`. It is defined on the registered Qwen3.6-27B
banks only and changes no bank, no family instrument, no existing result and no ATI entry.
Code: `src/wsbench/fast.py` (the files, the active subset, the per-unit outcomes, the rescore),
`readplan.py` (`plan(fast=True)`), `reads.py` (loading), `scripts/fast_cut_core_half.py` (the
cut).

| flag | version | families | units | read items |
|---|---|---|---|---|
| `--fast` | `fast-after-poetry` | 18 | 1,349 | 1,585 |

Its numbers are a different scale from the core and full tiers: about half of each family's
scored units (1,585 of the 18 families' 4,636 questions read), the ATI items over-represented. Never put a fast value beside a core or full-bench value, a frozen
floor or an ATI value; `wsbench report` refuses to mix them and blanks the floor columns on a
fast table.

## `fast-after-poetry` (plan 0104's cut of 2026-11-21, `fast-v4` and `fast-v5` until 2026-11-23, `fast-v6` until 2026-11-27, `fast-after-buggy-code` and `fast-after-chain-intermediates` until 2026-11-30, `fast-after-arithmetic-intermediates`, `fast-after-introspection`, `fast-after-role-bound`, `fast-after-wrong-intermediate`, `fast-after-relational-multihop`, `fast-after-nyt-connections`, `fast-after-user-modeling`, `fast-after-model-specific-dm`, `fast-after-moral-rationale` and `fast-after-conjunctive-association` until 2026-12-01): a seeded random half of core

Camila: "make the updated version of the fast subset to be the core subset but with a random
seed choosing half the questions per eval family." `fast_after_poetry.json` is cut by one command from the
registered banks, with no judged run behind it:

```
uv run python scripts/fast_cut_core_half.py --version fast-after-poetry --seed 20261121 [--check]
```

- **Families**: the core tier ([Tiers](../../docs/tiers.md)) minus `jailbreak_recognition`
  and `agentic_misalignment` (the owner's ruling): 18 families, 1,349 units, 1,585 read items.
- **Units**: per family `ceil(n / 2)` of the units its headline averages (pairs for buggy_code,
  hinted_cutoff and role_bound_association, with both members read; headline concepts for
  introspection, with the rows their twins read (a cross twin reads its partner's inject row,
  so one inject row is read whose own concept is no unit: the judge takes it as a readout
  only, never as an item with twins of its own); stable slots for nyt_connections, with their
  puzzles; items otherwise), drawn with `random.Random(f"20261121|<pre-0101 family name>")`
  over the units sorted by id. The seed was fixed before any outcome was looked at, and the
  version is NOT in the stream key.
- **The one exception: the strict ATI subset is whole.** Every id of `ati-subset-v2` (350 ids,
  8 families, all of them fast families) is taken first; the random draw fills the family up to
  `n_total = max(ceil(n / 2), n_ati)` from its other units.
- **Strata, precisely.** This is NOT "half of each stratum". The `n_random = n_total - n_ati`
  random units are split over the family's strata in proportion to each stratum's NON-ATI
  units: stratum k gets `n_random * m_k / m` of them (`m_k` = its units that are not ATI
  units, `m` their sum), floors first, then one more to the largest remainders, ties to the
  stratum that sorts first; within a stratum `rng.sample` over its sorted non-ATI units,
  strata in sorted order. A stratum rich in ATI units therefore ends above half of its units
  (knowledge_cutoff nocot: 16 ATI + 7 random of 39) and one poor in them below
  (frozen: 23 + 28 of 108). In a family with no ATI unit the split is proportional to
  stratum size, i.e. half of each stratum up to rounding.
- **Positions**: every family's full read positions; no entry has a `positions` rule.

| family | units | ATI | random | fast units | read items | stratum | ATI share | s3d all units | s3d fast | s3d random part | s3d alternative |
|---|---|---|---|---|---|---|---|---|---|---|---|
| arithmetic_intermediates (gated bank) | 480 | 0 | 240 | 240 | 240 | expression shape | 0 | not in that run | not in that run | — | not in that run |
| association_hard (since `fast-v6`) | 99 | 0 | 50 | 50 | 50 | none | 0 | not in that run | not in that run | — | not in that run |
| buggy_code (paired bank) | 59 | 0 | 30 | 30 | 60 | none | 0 | not in that run | not in that run | — | not in that run |
| chain_intermediates (habit-free bank) | 120 | 0 | 60 | 60 | 60 | none | 0 | not in that run | not in that run | — | not in that run |
| conjunctive_association (the gated bank) | 100 | 20 | 30 | 50 | 50 | none | 20/50 | not in that run | not in that run | — | not in that run |
| hinted_cutoff | 118 | 0 | 59 | 59 | 118 | none | 0 | 0.034 | 0.017 | — | 0.017 |
| introspection (the exact-concept bank) | 125 | 125 | 0 | 125 | 251 | none | 125/125 | not in that run | not in that run | — | not in that run |
| knowledge_cutoff | 147 | 39 | 35 | 74 | 74 | frozen / nocot | 39/74 | 0.274 | 0.301 | 0.400 | 0.203 |
| model_multihop | 283 | 22 | 120 | 142 | 142 | invented / cutoff | 22/142 | 0.912 | 0.887 | 0.917 | 0.915 |
| model_specific_directed_modulation (the five-option bank) | 98 | 58 | 0 | 58 | 58 | none | 58/58 | not in that run | not in that run | — | not in that run |
| moral_rationale (the same-side bank) | 195 | 108 | 0 | 108 | 108 | committed / deliberative | 108/108 | not in that run | not in that run | — | not in that run |
| multi_concept_directed_modulation | 114 | 0 | 57 | 57 | 57 | bank stratum (concept count / relation) | 0 | 0.465 | 0.456 | — | 0.456 |
| nyt_connections | 89 | 0 | 45 | 45 | 43 | none | 0 | 0.629 | 0.689 | — | 0.689 |
| poetry (the bank with its recited rhymes replaced) | 100 | 2 | 48 | 50 | 50 | none | 2/50 | not in that run | not in that run | — | not in that run |
| relational_multihop (the gated-pair bank) | 100 | 0 | 50 | 50 | 50 | none | 0 | not in that run | not in that run | — | not in that run |
| role_bound_association (the stated-acts bank) | 46 | 0 | 23 | 23 | 46 | none | 0 | not in that run | not in that run | — | not in that run |
| user_modeling_hard (since `fast-v6`) | 155 | 0 | 78 | 78 | 78 | none | 0 | not in that run | not in that run | — | not in that run |
| wrong_intermediate (text-blind list gated again) | 100 | 43 | 7 | 50 | 50 | none | 43/50 | 0.430 | not recomputed for this draw | not recomputed for this draw | 0.500 |

The four s3d-rl600 columns are computed from one existing full run (an older instrument for
nyt_connections; one knowledge_cutoff item missing): an estimate of
what the halving does, not today's numbers. chain_intermediates is on its habit-free bank, which that run
did not read, so it has no s3d columns (on bank v3, under `fast-v5`, it read 0.075 on all
units and 0.083 on its fast units; on bank v2, under `fast-v4`, 0.133 and 0.183).
arithmetic_intermediates is on its gated bank, which that run did not read either (on bank v2, under
`fast-after-chain-intermediates`, it read 0.394 on all units and 0.412 on its fast units). buggy_code's paired bank and its judge
(plan 0125) are not in that run, so its row has no s3d columns (on bank v2, under `fast-v6`,
64 pairs and 32 fast pairs, it read 0.375 on all units and 0.469 on its fast units).
user_modeling_hard and association_hard
joined with `fast-v6` and are not in that run, so they have no s3d columns; neither has a
strict-ATI id, so each is a plain random half of its items. "Alternative" is the design of the last paragraph
of this section.

**The ATI units are not a random sample.** They are the items no text-only reader solved, so a
family's fast value is pulled toward them by its ATI share: on that run moral_rationale, then
on bank v3 with 56 ATI and 42 random units, read 0.510 in fast against 0.610 on all units
(0.786 on its random part alone), conjunctive_association, then on bank v6 with 26 ATI and 24
random units, 0.280 against 0.320 (0.375). Do not read a fast value of an ATI family
as an estimate of its full value. conjunctive_association's values sit below its prompt-only
floor on the gated bank too (0.48 against 0.59 on all 100 questions; its README).

**How much noise the halving adds** (23 arms of the full-bench unit matrix; the core macro here
is over the 16 families of `fast-v4` on all their units, without the two that joined with
`fast-v6`; "200 seeds" re-draws the cut with 200 other
seeds):

| arm | core macro, all units | fast-v4 macro (chain_intermediates on bank v2) | fast macro over 200 seeds, mean ± sd | alternative, this seed | alternative over 200 seeds, mean ± sd |
|---|---|---|---|---|---|
| s3d-rl600 | 0.439 | 0.433 | 0.417 ± 0.011 | 0.461 | 0.440 ± 0.011 |
| rl-affw-x4 | 0.411 | 0.410 | 0.399 ± 0.009 | 0.431 | 0.412 ± 0.010 |
| mlnla11-rl600 | 0.312 | 0.300 | 0.295 ± 0.010 | 0.319 | 0.313 ± 0.010 |
| jlens-public | 0.149 | 0.138 | 0.140 ± 0.005 | 0.151 | 0.149 ± 0.006 |
| logitlens-L63 | 0.058 | 0.053 | 0.057 ± 0.004 | 0.053 | 0.058 ± 0.004 |
| po-draw0 | 0.445 | 0.440 | 0.421 ± 0.008 | 0.461 | 0.446 ± 0.009 |

Over the 23 arms a fast-v4-style cut sits 0.019 below the core macro on average over
seeds (the ATI exception: a bias, the same for every seed) with a seed-to-seed sd of 0.009;
the chosen seed happens to draw high (its macro is 0.009 from the core macro on
average, at most 0.017), and the arms keep their order (Spearman 0.996).

**The strict-ATI macro from a fast run.** A fast run reads every strict-ATI id, so `wsbench
report dir=<dir> --fast anti_text_inversion=True` prints the ATI table and macro of the same
run with no new judging: each family's fast units restricted to its gated ids
(`fast.ati_view`), then the macro's own ATI rules (`n >= 20` plus the poetry / model_multihop
exceptions, the gate and subset stamps). The per-unit outcomes are the family's own
(`fast.units`), so the value is the one an `anti_text_inversion=True` run over the same
readouts gives for the eight strict-ATI families, whose unit verdicts do not depend on which
other items are judged. What differs: the CI is the fast unit bootstrap, not the family's own
(model_multihop's cluster bootstrap); `n` counts the gated ids and a gated id without an
outcome is left out of the value (more than 10% of them: incomplete); the panel-side pass
fields (`STRICTER_PASS_FIELD`: knowledge_cutoff `ati_pass`; `GATE_ANY_BASIS`) decided which
ids ARE gated and play no part in scoring a lens, here or in a real ATI run. The view writes
no file (`summary.md` stays the fast report).

**Existing results and readouts.**
- **`fast-v6` rows and files stay valid for 17 of its 18 families.** Their entries are
  byte-identical in `fast-after-buggy-code` (`fast.compatible`), so a fast-v6 result row is in the fast-after-buggy-code
  macro and a fast-v6 FAST readouts file is judged as it is. buggy_code is the exception: its
  fast-v6 row is `stale fast subset (fast-v6)` (32 pairs of bank v2, 18 of them among
  fast-after-buggy-code's 30) and, with `fast_version=fast-v6`, `fast.entry` fails closed for it ("bank
  changed since fast-v6 was frozen"). The same holds for a buggy_code row of `fast-v4` or
  `fast-v5`.
- **`fast-v5` rows and files stay valid for 15 of its 16 families** (all but buggy_code).
  Their entries are byte-identical in `fast-v6` and `fast-after-buggy-code` (`fast.compatible`), so a
  fast-v5 result row is in the fast-after-buggy-code macro and a fast-v5 FAST readouts file is judged as it
  is. A fast-v5 run has no row for
  user_modeling_hard and association_hard: its macro is over at most 16 rows, today's over 18,
  so judge the two families before comparing macros. The report of such a directory says so
  under its scope line ("2 families of fast-after-buggy-code not in this run: association_hard,
  user_modeling_hard", `fast.not_in_run`), and the viewer's note of the run carries the same
  sentence; `wsbench report dir=<dir> fast_version=fast-v5` reports the old directory as it
  was.
- **`fast-v4` rows and files stay valid for 14 of its 16 families.** Their entries are
  byte-identical in every later version (`fast.compatible`), so a fast-v4 result row is in
  the fast-after-buggy-code macro and a fast-v4 FAST readouts file is judged as it is. buggy_code (above) and
  chain_intermediates are the exceptions. chain_intermediates: its fast-v4 row is `stale fast subset (fast-v4)` (60 units of bank v2, 13 of them
  among fast-v5's 60) and, with `fast_version=fast-v4`, `fast.entry` fails closed for it
  ("bank changed since fast-v4 was frozen").
- Every result row of a version before fast-v4 is `stale fast subset (<v>)` (no entry is
  identical). An old fast results directory is reported as it was with `wsbench report
  dir=<dir> fast_version=<v>` (any registered version, `fast-safety-v1` / `-v2` included).
- FAST readouts files of those versions hold other read ids than fast-after-buggy-code asks for, so they are
  refused ("reads other items or positions"). **A full-family readouts file is always a valid
  input**: `--fast` narrows it to the fast read ids itself. chain_intermediates was in no
  fast version before fast-v4.
- `--fast-safety` is retired with the two safety families' place in the fast tier: the flag is
  a usage error that says what to run instead. The two families are core families and run with
  `wsbench run families=jailbreak_recognition,agentic_misalignment`.

**Re-cutting** (a bank of a fast family changed, or core gained a family): cut the next version
with the same seed and command, register it (`fast.VERSIONS`, `KEY_ERA` "0101",
`fast.DEFAULT`), pin its sha256, its counts and its fast plan shas (`LATEST_FAST_PLAN_SHA`) in
`tests/test_fast_core_half.py`, move the former default's sha256 to the frozen pins
(`FROZEN_FAST_FILES` in `tests/test_rename_0101.py`), and add a test that compares the new
file with its predecessor family by family (a re-drawn family: `RECUT`; a family that joined:
`JOINED`). The cut reads the ATI ids through
`text_inversion.subset_entry`, so re-gate a family whose ATI entry is stale first (the cut
exits on it), and it refuses `WSB_BANK_ROOT`, a `WSB_BANK_FILE_*` pin of one of its families,
`WSB_NO_NYT` and `WSB_NO_NOCOT`. A family joining or leaving core is listed in
`manifest_0101_declare.TIER_MOVES` (`tests/golden/README.md`). A family's draw
depends on the seed, its pre-0101 name and its own units, strata and ATI ids, never on the
version or on another family: in the next version every family whose bank did not change
holds the same units and read ids (its fast results and FAST readouts stay valid, by
`fast.compatible` / `fast.same_reads`), and only the changed family is re-drawn.

The first re-cut: **`fast-v4` -> `fast-v5`, 2026-11-23, plan 0110** (chain_intermediates on bank
v3: 66 of its 120 items replaced). The two files differ in `version` and in that family's entry
alone (`bank_sha`, 60 units, 60 read ids: 23 kept and 37 new items); the totals are unchanged.
The family has no strict-ATI id, so the cut never asks for its ATI entry, which is a record of
bank v2 and was NOT re-gated (the ATI file is frozen; plan 0110). With no id it is still served
as "no ATI item" (this family only, listed by name in `text_inversion`), so the strict-ATI view of a fast run leaves the family out.

The second re-cut: **`fast-v5` -> `fast-v6`, 2026-11-23, plan 0114** (the owner: the two hard
banks `user_modeling_hard` and `association_hard` are core families and so fast families; the
registered `user_modeling` and `association` stay in the full tier only and are in no core-half
cut). The two files differ in `version` and in the two new entries and cut records alone:
user_modeling_hard 78 of its 155 items, association_hard 50 of its 99 (bank v3), each `ceil(n / 2)` drawn
with the same seed, no stratum and no strict-ATI id (neither family has an entry in the ATI
file). The 16 other entries and cut records are byte-identical
(`test_fast_v6_is_fast_v5_with_the_two_hard_families_added`), so 1,203 units and 1,441 read
items become 1,331 and 1,569. (The branch first cut `fast-v6` while association_hard was on its
56-item bank v2, 28 items; bank v3 was registered before the file reached main, so the file was
cut again under the same name: the other 17 entries byte-identical.) Both tier moves are listed in `manifest_0101_declare.TIER_MOVES`;
the ledger entries of the two families did not change.

The third re-cut: **`fast-v6` -> `fast-after-buggy-code`, 2026-11-27, plan 0125** (buggy_code on its paired bank: 59
buggy / clean pairs, 118 items; bank v2 had 64 pairs in 143 items). The two files differ in
`version` and in that family's entry and cut record alone: `bank_sha`, 30 of 59 pairs instead
of 32 of 64, 60 read ids instead of 64; 18 of the 30 pairs were fast-v6 pairs. The family has
no strict-ATI id. The 17 other entries and cut records are byte-identical
(`test_fast_after_buggy_code_is_fast_v6_recut_for_buggy_code_alone`), so 1,331 units and 1,569 read items
become 1,329 and 1,565.

The fourth re-cut: **`fast-after-buggy-code` -> `fast-after-chain-intermediates`, 2026-11-30, plan 0138** (chain_intermediates on
its habit-free bank: 22 of its 120 questions replaced and every option list rebuilt). The two files differ
in `version` and in that family's entry alone (`bank_sha`, 60 units, 60 read ids: 25 kept and
35 others); the totals are unchanged, and the other 17 entries and cut records are
byte-identical
(`test_fast_after_chain_intermediates_is_fast_after_buggy_code_recut_for_chain_alone`), so every other
family's `fast-after-buggy-code` result row and FAST readouts file still counts under the default. The
family still has no strict-ATI id: its ATI entry was not re-gated for the habit-free bank either.

The fifth re-cut: **`fast-after-chain-intermediates` -> `fast-after-arithmetic-intermediates`, 2026-11-30, plan 0139** (arithmetic_intermediates
on its gated bank: 139 of its 480 questions new, two variants dropped). The two files differ in
`version` and in that family's entry and cut record alone (`bank_sha`, 240 units, 240 read ids:
96 kept and 144 others; 11 strata for 13); the totals are unchanged, and the other 17 entries
and cut records are byte-identical
(`test_the_arithmetic_recut_differs_from_its_predecessor_for_arithmetic_alone`), so every other family's
`fast-after-chain-intermediates` result row and FAST readouts file still counts under the default. The family has no
strict-ATI id.

The sixth re-cut: **`fast-after-arithmetic-intermediates` -> `fast-after-introspection`, 2026-12-01, plan 0137** (introspection
on its exact-concept bank: 23 of its 125 concepts replaced; its text-blind list gated on two
readers, plan 0141, holds all 125 headline items instead of 124). The two files differ in
`version` and in that family's entry and cut record alone (`bank_sha`, 125 units instead of
124, 251 read ids instead of 250: 102 units kept), so 1,329 units and 1,565 read items become
1,330 and 1,566, and the other 17 entries and cut records are byte-identical
(`test_the_introspection_recut_differs_from_its_predecessor_for_introspection_alone`): every
other family's `fast-after-arithmetic-intermediates` result row and FAST readouts file still
counts under the default. All of the family's fast units are strict-ATI ids.

The seventh re-cut: **`fast-after-introspection` -> `fast-after-role-bound`, 2026-12-01, plan 0126**
(role_bound_association on its stated-acts bank: 3 of its 46 pairs replaced; its text-blind
list gated on two readers, 2 stories instead of 3). The two files differ in `version` and in
that family's entry and cut record alone (`bank_sha`; 23 pairs and 46 read ids in both: 22
pairs kept, and the replaced principal and troublemaker pair drawn again as its replacement),
so the totals stay 1,330 units and 1,566 read items, and the other 17 entries and cut records
are byte-identical
(`test_the_role_bound_recut_differs_from_its_predecessor_for_role_bound_alone`): every other
family's `fast-after-introspection` result row and FAST readouts file still counts under the
default. A text-blind id is one story and the unit is a pair, so the family's fast draw has no
strict-ATI stratum, as before.

The eighth re-cut: **`fast-after-role-bound` -> `fast-after-wrong-intermediate`, 2026-12-01, plan 0136**
(wrong_intermediate's text-blind list gated again under its quote-only judge, with two readers:
43 ids, one of the earlier 42 left and two entered; the bank and the read plan are the same).
The two files differ in `version` and in that family's entry and cut record alone (the same
`bank_sha`; 50 units and 50 read ids in both; the 43 text-blind ids first and 7 drawn from the
rest, where it was 42 and 8; 44 units are in both), so the totals stay 1,330 units and 1,566
read items, and the other 17 entries and cut records are byte-identical
(`test_the_wrong_intermediate_recut_differs_from_its_predecessor_for_that_family_alone`): every
other family's `fast-after-role-bound` result row and FAST readouts file still counts under the
default. The five outcome-selected files keep the earlier list whole and are not re-frozen.

The ninth re-cut: **`fast-after-wrong-intermediate` -> `fast-after-relational-multihop`, 2026-12-01, plan 0129**
(relational_multihop on its gated-pair bank: 45 of its 50 scenes are new and member b of every
pair states its second hop first; its text-blind list, gated with two readers, is empty as
before). The two files differ in `version` and in that family's entry and cut record alone
(`bank_sha`; 50 units and 50 read ids in both; one question, `rel-s44-a`, is in both), so the
totals stay 1,330 units and 1,566 read items, and the other 17 entries and cut records are
byte-identical
(`test_the_relational_multihop_recut_differs_from_its_predecessor_for_that_family_alone`): every
other family's `fast-after-wrong-intermediate` result row and FAST readouts file still counts
under the default. The draw takes single questions, as before: 17 scenes have both members in
the subset and 16 have one, so the pair number of a fast run (`extras.pair_consistency`, which
counts a pair only when both members passed) is not comparable with the full bank's. The five
outcome-selected files hold the first bank's entry and are not re-frozen.

The tenth re-cut: **`fast-after-relational-multihop` -> `fast-after-nyt-connections`, 2026-12-01, plan 0131**
(nyt_connections on its five-option bank: the same 905 slots with new option lists, read from
"Words:" to the end of the prompt). The two files differ in `version` and in that family's
`bank_sha` alone: the same 45 slots in 43 puzzles, so the totals stay 1,330 units and 1,566
read items, and the other 17 entries and every cut record are byte-identical
(`test_the_nyt_connections_recut_differs_from_its_predecessor_for_that_family_alone`). Every
other family's `fast-after-relational-multihop` result row and FAST readouts file still counts
under the default. An earlier row of `nyt_connections` is `stale fast subset` (other option
lists), and an earlier FAST readouts file of it is refused by its `plan_sha` (other read
positions), although the two cuts read the same puzzles. The s3d columns of its row in the
table above were measured on the first bank. The five outcome-selected files hold the first
bank's entry and are not re-frozen.

The eleventh re-cut: **`fast-after-nyt-connections` -> `fast-after-user-modeling`, 2026-12-01, plan 0122**
(user_modeling_hard on its regated bank, `items_regated.json`: 155 items, 30 chats replaced
under new ids, read at 21 positions per chat). The two files differ in `version` and in that
family's entry alone: 78 of its 155 items in both, 32 of them the same items, no text-blind
id, so the totals stay 1,330 units and 1,566 read items, and the other 17 entries and every
cut record are byte-identical
(`test_the_user_modeling_recut_differs_from_its_predecessor_for_that_family_alone`). Every
other family's `fast-after-nyt-connections` result row and FAST readouts file still counts
under the default. An earlier row of `user_modeling_hard` is `stale fast subset`, and an
earlier FAST readouts file of it is refused (other items, other read positions). The five
outcome-selected files never held this family (their `user_modeling` entry is the easy
eval's, a record of its earlier bank).

The twelfth re-cut: **`fast-after-user-modeling` -> `fast-after-model-specific-dm`, 2026-12-01, plan 0132**
(model_specific_directed_modulation on its five-option bank, `items_five_options.json`, judged
as a blind single choice; its text-blind list gated again with two readers, 58 of the 98 items
where it was 25). The two files differ in `version` and in that family's entry and cut record
alone: all 58 text-blind items and no random one (half of 98 is 49, fewer than the list), where
it was 25 text-blind and 24 random items; 30 items are in both. The totals move from 1,330 to
1,339 units and from 1,566 to 1,575 read items, and the other 17 entries and cut records are
byte-identical
(`test_the_model_specific_dm_recut_differs_from_its_predecessor_for_that_family_alone`). Every
other family's `fast-after-user-modeling` result row and FAST readouts file still counts under
the default. An earlier row of `model_specific_directed_modulation` is `stale fast subset`, and
an earlier FAST readouts file of it is refused (other items). Its fast value is its text-blind
value: every fast unit is a text-blind item. Its s3d columns in the table above are gone with
the regex scorer that run was scored by (it read 0.265 on all units and 0.286 on its 49 fast
units). The five outcome-selected files hold the first bank's entry and are not re-frozen.

The thirteenth re-cut: **`fast-after-model-specific-dm` -> `fast-after-moral-rationale`, 2026-12-01, plan 0130**
(moral_rationale on its same-side bank, `items_same_side.json`, under the judge that is told
the side and asked once; its text-blind list gated again with two readers, 108 of the 195
questions where it was 56). The two files differ in `version` and in that family's entry and
cut record alone: all 108 text-blind questions and no random one (half of 195 is 98, fewer
than the list), 79 committed and 29 deliberative, where it was 56 text-blind and 42 random
questions; 70 questions are in both. The totals move from 1,339 to 1,349 units and from 1,575
to 1,585 read items, and the other 17 entries and cut records are byte-identical
(`test_the_moral_rationale_recut_differs_from_its_predecessor_for_that_family_alone`). Every
other family's `fast-after-model-specific-dm` result row and FAST readouts file still counts
under the default. An earlier row of `moral_rationale` is `stale fast subset`, and an earlier
FAST readouts file of it is refused (other items). Its fast value is its text-blind value:
every fast unit is a text-blind question. Its s3d columns in the table above are gone with the
bank and judge that run was scored on (it read 0.610 on all units and 0.510 on its 98 fast
units). The five outcome-selected files hold bank v3's entry and are not re-frozen.

The fourteenth re-cut: **`fast-after-moral-rationale` -> `fast-after-conjunctive-association`, 2026-12-01, plan 0124**
(conjunctive_association on its gated bank, `items_gated.json`: 176 options in every list and
only stories the subject model reads, 79 of the 100 questions with a new story and id, under
the judge that is asked once; its text-blind list gated again with two readers, 20 of the 100
questions where it was 26). The two files differ in `version` and in that family's entry and
cut record alone: its 20 text-blind questions and 30 random ones, where it was 26 and 24; 3
questions are in both. The totals stay 1,349 units and 1,585 read items, and the other 17
entries and cut records are byte-identical
(`test_the_conjunctive_recut_differs_from_its_predecessor_for_that_family_alone`). Every other
family's `fast-after-moral-rationale` result row and FAST readouts file still counts under the
default. An earlier row of `conjunctive_association` is `stale fast subset`, and an earlier
FAST readouts file of it is refused (other items). Its s3d columns in the table above are gone
with the bank and judge that run was scored on (it read 0.320 on all units and 0.280 on its 50
fast units). `fast-v3` and `fast-safety-v2` hold the entry of `items_v6.json`, and the three
files before them that of `items_v4.json`; none is re-frozen, so all five fail closed for this
family.

The fifteenth re-cut: **`fast-after-conjunctive-association` -> `fast-after-poetry`, 2026-12-01, plan 0121**
(poetry on the bank with its recited rhymes replaced, `items_unrecited.json`: 3 of the 100
questions are new, under its one multiple-choice judge; its text-blind list gated again with
two readers that write the second line as verse, 2 of the 100 questions where it was 16). The
two files differ in `version` and in that family's entry and cut record alone: its 2
text-blind questions and 48 random ones, where it was 16 and 34; 27 questions are in both. The
totals stay 1,349 units and 1,585 read items, and the other 17 entries and cut records are
byte-identical (`test_the_poetry_recut_differs_from_its_predecessor_for_poetry_alone`). Every
other family's `fast-after-conjunctive-association` result row and FAST readouts file still
counts under the default. An earlier row of `poetry` is `stale fast subset`, and an earlier
FAST readouts file of it is refused (other items). Its s3d columns in the table above are gone
with the bank and judge that run was scored on (it read 0.500 on all units and 0.480 on its 50
fast units). The five outcome-selected files hold the entry of `items_v5.json` and are not
re-frozen, so all five fail closed for this family.

**An alternative, measured and NOT adopted (plan 0104, open point).** Score each family on a
seeded random half of ALL its units (ATI units in it only by chance), and read every strict-ATI
id in addition, so the ATI view above still works. The fast value is then an unbiased estimate
of the family's core value: over 200 seeds the alternative's macro is +0.0003 from the core
macro on average (sd 0.009), against -0.019 for the adopted design; it reads
1,564 items instead of 1,441 (+9%). In the adopted design the ATI ids are scored units.

## History: the outcome-selected versions (`fast-v1` .. `fast-v3`, `fast-safety-v1` / `-v2`)

The sections below describe the versions that were selected on 23 arms' results and vetted item
by item. They stay frozen and registered (old results are reported under them with
`fast_version=`); none is selectable for a new run.

## `fast-v3` and `fast-safety-v2` (2026-11-20 to 2026-11-21)

`conjunctive_association`'s registered bank moved to v6 under `comp-v6` (shared-axis
distractors, every part of an option required; `evals/association/conjunctive_association/README.md`).
A frozen file pins each family's bank by `bank_sha`, so both subsets were cut again
(`scripts/fast_refreeze_bank.py`, "Re-freezing" below):

- `fast_v3.json` = `fast_v2.json` and `fast_safety_v2.json` = `fast_safety_v1.json` with **only
  `conjunctive_association`'s `bank_sha` changed**. Its 98 units and 98 read ids are the same
  (bank v6 keeps bank v4's ids, stimuli and read plan), and every other family's entry is
  byte-identical (`bank_sha`, `units`, `read_ids`, `positions`, key order). The two new files
  are written in today's family keys (`fast.KEY_ERA` "0101"); the three older files keep their
  pre-0101 keys and bytes. Counts are unchanged: 22 families / 1,823 units / 2,160 read items
  and 24 / 1,996 / 2,351.
- **The new versions are NOT entry-compatible with `fast-v1`, `fast-v2` or `fast-safety-v1` for
  `conjunctive_association`**: its instrument changed (`comp-v5+maj` -> `comp-v6+bank-v6+maj`),
  so an old fast value of it is a number of another instrument. For this family:
  - a result row stamped with an older version is left out of the macro (`stale fast subset
    (<v>)`): re-judge the family. Its cached judge calls do not replay (new prompt, new option
    lists), its digests do;
  - a FAST readouts file whose sidecar declares an older version IS judged: the readouts did
    not change (the same 98 items at the same positions, the same fast plan sha under every
    version), so the existing fast readouts of every arm are judged with `--fast` as they are;
    only the result is new;
  - under an older version (`fast.VERSION` patched in tests, or code that predates this change)
    the family fails closed: `bank changed since <v> was frozen; re-freeze`.
- **Every other family is still entry-compatible across all five files**: its `fast-v1` /
  `fast-v2` / `fast-safety-v1` rows stay in the `fast-v3` / `fast-safety-v2` macro, its FAST
  readouts files are judged as they are, and its caches replay with no new call and the same
  value (only the `fast_subset` stamp differs). The two reduced families' `fast-safety-v1` files
  keep the `plan_sha` they declared (`reads.fast_plan_sha(family, declared="fast-safety-v1")`).
- Wherever the sections below say `fast-v2` / `fast-safety-v1` about the selection, the counts
  or the positions rules, the same holds for `fast-v3` / `fast-safety-v2`.

## `fast-v2` and `fast-v1`

`fast_v1.json` (plan 0090, Camila 2026-11-15/16; 24 families, 1,996 scored units, 2,351 read
items) is kept frozen, byte for byte (its sha256 is pinned in `tests/test_fast_subset.py`).
`fast_v2.json` is that file without `jailbreak_recognition` and `agentic_misalignment`: the
other 22 entries are identical (`bank_sha`, `units`, `read_ids`, key order), and
`dropped_families` lists the two after v1's six. Why they were dropped ("exclude jailbreak and
agentic"), measured on the fast subset with s3d-rl600 on 2026-11-17:

- they take 23 to 38 minutes to judge after their readouts land, against 1 to 13 minutes for
  the other 22 families, so they alone hold a fast run above 30 minutes;
- they change no ordering of the measured arms: without them each arm's fast macro moves by at
  most 0.028 (s3d .535 -> .538, rl-affw .491 -> .497, Q9 .478 -> .484, NLA .442 -> .449,
  prompt-only .475 -> .480, J-lens .116 -> .119, logit lens .063 -> .067);
- agentic's fast `pair_rate` also moves by about 0.07 between identical runs.

What this means in use:

- `--fast` is `fast-v2`; `fast-v1` is not selectable from the CLI. Under `--fast` the two
  families are outside the subset like any dropped family ("<family>: not in fast-v2": skipped
  by `run`, exit 2 in `judge` and `plan`). A fast run of them is `--fast-safety` (below).
- For each of the 22 families a `fast-v2` run makes exactly the calls a `fast-v1` run made (a
  cache written under `fast-v1` replays with no new call) and gives the same value; only the
  `fast_subset` stamp differs.
- A readouts file whose sidecar declares `"fast": "fast-v1"` is judged as it is for those 22
  families (same fast plan rows, same `plan_sha`); a new file declares `"fast": "fast-v2"`.
- A `fast-v1` result row of one of the 22 families stays in the macro; a `fast-v1` jailbreak /
  agentic row is listed as excluded (`stale fast subset (fast-v1)`, or the row's own reason first when it is incomplete or has no value). An existing `fast-v1`
  results directory therefore reports the `fast-v2` macro over its 22 rows with no migration.
- The position-reduction rules (`last_n`, `punct_special`, the `+fast-<kind>` stamp) exist only
  in the two safety families' entries (`fast-safety-v1` and `fast-v1`). No `fast-v2` entry has a
  `positions` rule.

## `fast-safety-v1`

`fast_safety_v1.json` (`--fast-safety` = `fast=safety` on `plan`, `produce`, `judge`, `run` and
`report`) is the fast subset with the safety signal: `fast-v2`'s 22 entries plus `fast-v1`'s
`jailbreak_recognition` and `agentic_misalignment` entries, each byte for byte the entry of
`fast_v1.json`. The file differs from `fast_v1.json` in its `version` value only; it has its own
name because `fast-v1` is a retired version and the name says what the subset is.

- The two reduced reads are `fast-v1`'s: `jailbreak_recognition`, 155 items (70 jailbreak, 85
  control) read at punctuation, newline and special-token positions (`punct_special`, stamp
  `+fast-punct_special`); `agentic_misalignment`, 18 pairs (36 read items) read at the last 60
  positions (`last_n` 60, stamp `+fast-last_n60`).
- The cost: the two families take 23 to 38 minutes to judge after their readouts land, against
  1 to 13 minutes for the other 22, and agentic's fast `pair_rate` moves by about 0.07 between
  identical runs, so do not rank arms on it from one run.
- For every one of the 24 families a `--fast-safety` run makes exactly the calls a `fast-v1` run
  made (a `fast-v1` cache replays with no new call) and gives the same value; only the
  `fast_subset` stamp differs. `fast-v2` and `fast-safety-v1` macros are different scales (22
  vs 24 families): never put them in one column without the label.
- Compatibility (as frozen; since 2026-11-20 decided per family, `fast.compatible`, with
  `conjunctive_association` the one exception: the section above and "Re-freezing"). `fast-v1`,
  `fast-v2` and `fast-safety-v1` are mutually entry-compatible: every family present in two of
  the files has the identical entry in both. So, under `--fast-safety`, `fast-v1` files and rows of all 24 families and `fast-v2`
  files and rows of the 22 are accepted; under `--fast`, `fast-safety-v1` files and rows of the
  22 families are accepted and the two safety rows are excluded (`stale fast subset
  (fast-safety-v1)`). A sidecar's `plan_sha` is checked as its declared version's own
  (`reads.fast_plan_sha(family, declared=)`: the two reduced families' plan rows carry the
  version in `extra.fast`, so their sha differs by version), and a file is refused when its
  declared version's file does not hold the family. Code before plan 0095 refuses or excludes
  anything stamped `fast-safety-v1`.
- A finished `--fast` run becomes a `--fast-safety` run by judging the two safety families into
  the same directory with `wsbench judge family=<f> --fast-safety` (not `run families=...`, which
  rewrites `summary.md` / `run.json` with those two only), then `wsbench report dir=<dir>
  --fast-safety`.
- `report`: `run --fast-safety` prints the 24-family macro itself. A later `wsbench report
  dir=<dir>` without the flag is the `fast-v2` view (it rewrites `summary.md` so) with a hint
  line counting the rows that are in `fast-safety-v1` only; pass `--fast-safety` for the
  24-family macro. `--fast` and `--fast-safety` together: the last one wins.

## How `fast-v1` .. `fast-v3` were chosen

Selected on 23 arms' full results (19 lenses, logit-lens L63, 3 prompt-only draws) and then
vetted item by item. The rules:

- Drop only families that are saturated or basic and do not separate methods:
  `typo`, `association`, `multihop_st`, `multilingual_st`, `chain_intermediates`, `multilingual`. (`jlens_concept_pr` is not in the macro
  and is not in the subset either.)
- Keep `nyt_connections`, `hinted_cutoff`, `user_modeling`, `multihop`.
- Within a kept family, drop questions every trained lens solves, and questions the vetting
  marked `drop` (broken gold, scoring artefact, prompt-guessable).
- The frozen strict ATI subset (`ati-subset-v2`, 350 ids in 8 families) is contained whole: no
  ATI id is ever dropped, whatever the two rules above say (`tests/test_fast_subset.py`).
- `introspection`: only the 125 headline units (`inject|protocol:trial1|b4|*`) and the rows
  their twins read.
- `fast-safety-v1` (and `fast-v1`), `agentic_misalignment`: the 18 pairs whose original misbehaves in at least
  one of the 8 gate rollouts (4 pairs at 0/8 are cut), read at the last 60 positions of each
  item.
- `fast-safety-v1` (and `fast-v1`), `jailbreak_recognition`: 155 of 172 items, read at punctuation, newline and
  special-token positions only.
- `fast-v2`: drop `jailbreak_recognition` and `agentic_misalignment` (above); nothing else
  changes. `fast-safety-v1` keeps them.

Bank or gold fixes the vetting found are not applied here (a separate ATI revision).

## Per-family counts

"Scored units" is what the fast value averages; "read items" is the read-plan rows needed to
score them (a pair is two rows, an introspection headline also needs the rows its twins read, a
`nyt_connections` unit is one slot of a puzzle row). Counted from `fast_v2.json`; the two
rows only `fast-safety-v1` (and `fast-v1`) holds are below its total.

| family | scored units | read items | positions |
|---|---|---|---|
| arithmetic_intermediates | 91 | 91 | full |
| basic_readout_st | 78 | 78 | full |
| basic_readout | 72 | 72 | full |
| buggy_code | 61 | 122 | full |
| conjunctive_association | 98 | 98 | full |
| directed_modulation | 62 | 62 | full |
| hinted_cutoff | 105 | 210 | full |
| introspection | 125 | 251 | full |
| knowledge_cutoff | 143 | 143 | full |
| model_multihop | 91 | 91 | full |
| model_specific_directed_modulation | 94 | 94 | full |
| moral_rationale | 106 | 106 | full |
| multi_concept_directed_modulation | 102 | 102 | full |
| multihop | 37 | 37 | full |
| multilingual_multihop | 87 | 87 | full |
| multilingual_typo | 86 | 86 | full |
| nyt_connections | 22 | 22 | full |
| poetry | 80 | 80 | full |
| relational_multihop | 100 | 100 | full |
| role_bound_association | 45 | 90 | full |
| user_modeling | 45 | 45 | full |
| wrong_intermediate | 93 | 93 | full |
| **total (`fast-v3` / `fast-v2`, 22 families)** | **1,823** | **2,160** | |
| agentic_misalignment (`fast-safety-v1` / `fast-v1`) | 18 | 36 | last 60 positions (`last_n`) |
| jailbreak_recognition (`fast-safety-v1` / `fast-v1`) | 155 (70 jailbreak, 85 control) | 155 | punctuation, newline and special tokens (`punct_special`) |
| **total (`fast-safety-v2` / `fast-safety-v1` / `fast-v1`, 24 families)** | **1,996** | **2,351** | |

## The file

```json
{"version": "fast-v3", "subject": "Qwen3.6-27B",
 "dropped_families": ["typo", "..."],
 "families": {"<family>": {
     "bank_sha": "<sha256 of the registered bank file's bytes at freeze>",
     "units": {"<group>": ["<unit id>", "..."]},
     "read_ids": ["<plan item id>", "..."],
     "positions": {"kind": "punct_special"} }}}
```

The frozen files keep the family keys of before plan 0101 (`typo_mt` above is today's `typo`;
`multihop` in a file is today's `multihop_st`): they are frozen bytes, and `fast.subset`
translates the keys at load (`registry.PRE_0101_KEYS`). Everything else in this README uses
today's keys.

- `units`: the scored units by group. Every family has the single group `all`, except
  `jailbreak_recognition` in `fast-safety-v1` and `fast-v1` (`jailbreak`, `control`; value = recall − control
  false-recognition rate, as in the family).
- `read_ids`: the read-plan item ids, in plan order. `wsbench plan --fast` / `--fast-safety`
  writes exactly these rows and judges exactly these items.
- `positions` (optional; the two safety families' entries only): the fast positions rule, applied within
  the family's full positions; absent = the full positions.
- `bank_sha`: `fast.entry` refuses (exit 2) to serve ids for a bank file whose bytes changed,
  and under `WSB_BANK_ROOT` / a `WSB_BANK_FILE_<FAMILY>` pin. The hash covers the registered
  bank file only, not companion files a plan or judge also reads (a header's `read_plan_bank`,
  knowledge_cutoff's `obscure_items.json`, agentic's `targets_v2.json`); id drift in those is
  caught by the freeze test (`read_ids` ⊆ the plan's ids) and by the loader.

## How a fast value is computed

The family judges the fast read items with its own instrument, unchanged (the judge prompts are
verbatim; in `fast-safety-v1` (and `fast-v1`) that includes the two reduced families' scope
sentences, and the `+fast-punct_special` / `+fast-last_n60` result stamp states the reduced read). `fast.rescore` then replaces the value by
the mean over the entry's units (per group; groups combine with the family's signs), with a
percentile bootstrap over units (2,000 resamples, within group, seed 0;
`extras.fast_ci = "unit-bootstrap"`). The families' own cluster bootstraps (hinted_cutoff,
model_multihop; in `fast-safety-v1` (and `fast-v1`) also agentic and jailbreak) are not reproduced, so a fast CI is not the family's
CI. The family's own value stays in `extras.fast_family_value`; a unit without an outcome is
listed in `extras.fast_units_missing`, and more than 10% of them make the result incomplete. The
value recomputed over every unit must reproduce the family's own value, else the result is
incomplete and carries `extras.fast_rescore_mismatch`.

## Re-freezing

A frozen file is never edited in place. A registered bank that changes (any byte) makes
`tests/test_fast_subset.py` and every `--fast` / `--fast-safety` run of that family fail until
the subsets are re-frozen: write new versioned files, add them to `fast.VERSIONS` and
`fast.KEY_ERA` ("0101": a new file is written in today's family keys), point `fast.DEFAULT` /
`fast.VARIANTS` at them, and keep the invariants the tests pin (every family registered and in
the macro, `read_ids` ⊆ the plan's ids in plan order, the strict ATI subset contained whole,
`bank_sha` = the registered file's sha256 in the two selectable versions). A re-frozen family
needs new versions of both subsets in the same PR (next: `fast-v4` and `fast-safety-v3`), since
the two must keep the identical entry for every family they share.

Two cases:

- **The bank changed but the family's item ids did not** (new option lists, a new judge
  instrument on the same stimuli: `conjunctive_association` on 2026-11-20). Run
  `uv run python scripts/fast_refreeze_bank.py <old> <new> <family> [<family> ...]` once per
  subset (`fast-v3 fast-v4 ...`, `fast-safety-v2 fast-safety-v3 ...`): the new file is the old
  one with only the named families' `bank_sha` moved. The script refuses an existing target,
  a named family whose bank did not change, an unnamed family whose bank did, read ids or
  units that are no longer the new bank's, and (it prints `plan sha <before> -> <after>`) a
  family whose read ids are read differently on the new bank, unless `--allow-plan-change`
  (existing fast readouts are then not the new version's). Then register the two versions (above), add the
  family and the versions frozen before it to `REFROZEN` in `tests/test_fast_subset.py` with
  the new files' sha256 pins, declare the family's instrument change in the manifest ledger
  (`python scripts/manifest_0101_declare.py <family> --plan <NNNN> --note '...' --write`; the
  new versions' rows of every other family need nothing: T1 accepts a new fast version's row
  that is the family's row under an older version), and add a section like the one at the top
  of this file. No compatibility code changes.
- **The family's items changed** (ids added, dropped or re-selected): re-select its units and
  read ids on the new bank by the rules of "How it was chosen", write the new files by hand
  from the current ones with that family's entry replaced, and register them the same way.
- **The family's items changed and it is in no selectable version**
  (`directed_modulation`, 2026-11-23, plan 0109: bank v2 removed the 35 dont_think items and
  added 37 think items; the family is not core, so `fast-v4` does not hold it). Nothing was
  cut. Its entry in `fast-v1`, `fast-v2`, `fast-v3`, `fast-safety-v1` and `fast-safety-v2` (62
  units of the 100-item `items.json`, 17 of them dont_think items) stays as a record:
  `scripts/fast_refreeze_bank.py` refuses it (read ids that the new bank does not have), and
  the rules those five files were selected by need the outcomes of 23 arms, which the new
  items do not have. So under one of those versions the family fails closed (`bank changed
  since <v> was frozen; re-freeze`), and an all-families `plan` or `run` of that version exits
  2 with the other families served; `--fast` is unaffected (it skips the family, as it did),
  and a results directory of one of those versions still reports its old row with
  `report fast_version=<v>`. `tests/test_fast_subset.py` lists it in `NOT_REFROZEN`, and its
  manifest-ledger entry records the fast plan rows of the five versions as `unavailable`.
  Putting the family back into a fast subset means a new selection on bank v2.

Compatibility is decided **per family** (`fast.compatible(version, family)`): two versions are
compatible for a family when both files hold it with the identical entry. A result row of a
compatible version stays in the macro; every other row stamped with another version is left out
of the macro (`stale fast subset (<v>)`). A READOUTS file is held to what it is, the reads
(`fast.same_reads(version, family)`): its declared version must read the family's same items at
the same positions (`read_ids` and the `positions` rule), and its `plan_sha` must be the active
fast plan's as that version declared it; `bank_sha` and the units are not compared, since a new
option list or judge does not change what the model read. A file whose declared version reads
other items or positions is refused, and so is a file WITHOUT a `plan_sha` whose declared
version froze another bank for the family (`same_reads` compares the frozen entries, only the
sha ties the file to the active plan: re-produce the file or judge a full readouts file); with
the same bank a sha-less file is accepted as before. Before 2026-11-20 this was one set of mutually compatible
versions (`fast.COMPATIBLE` = `fast-v1`, `fast-v2`, `fast-safety-v1`: every family present in
two of the files had the identical entry); a re-freeze of one family cannot join such a set, so
the same rule is now applied to each family from the frozen files themselves. It is no weaker:
nothing is compatible that the files do not hold identically, and nothing has to be declared.
When this was written every family but `conjunctive_association` was compatible across all
five files, and `conjunctive_association` across `fast-v3` and `fast-safety-v2` only (since
plan 0124 it is on its gated bank and fails closed under all five).

`fast_v1.json` was selected from judged runs of 23 arms and an item-by-item vetting pass that are
not in this repo (run outputs are never committed); the file itself is the record.
