# Plan 0142: three evals' banks, stamps and fast subsets named for what they are

The owner asked that nothing is named with a number. Three evals merged with numbered names for
the things they added: buggy_code (plan 0125), chain_intermediates (plan 0138) and
arithmetic_intermediates (plan 0139). Each also re-cut the fast subset, so their renames touch
the same pins; this plan renames all three at once. Plan 0140 made the code accept such names.

Names only: no score changed, no call was re-asked, no readout was re-read. Item ids, seeds and
upstream's numeric header fields stay.

## Old -> new

| eval | was | is |
|---|---|---|
| buggy_code | `items_v3.json` | `items_paired.json` (header: `"bank": "paired"`, `"read_positions": "all"`, build record `build`; no `version`) |
| | `gate_v3.json`, `twins_v3.json` | `gate_paired.json`, `twins_minimal.json` |
| | `scripts/build_buggy_v3.py` | `scripts/build_buggy_paired_bank.py` |
| | `tests/test_buggy_code_bank_v3.py` | `tests/test_buggy_code_paired_bank.py` |
| | `plans/0125-buggy-code-v3.md` | `plans/0125-buggy-code-paired-bank.md` |
| | stamp `buggy-realbug-2026-11-27+bank-v3` | `buggy-realbug-2026-11-27+paired-bank` |
| | fast subset `fast-v7`, `fast_v7.json` | `fast-after-buggy-code`, `fast_after_buggy_code.json` |
| chain_intermediates | `items_v4.json` | `items_habit_free.json` (header keys `habit_free`, `gate_habit_free`) |
| | `scripts/build_chain_v4.py` | `scripts/build_chain_habit_free.py` |
| | `tests/test_chain_bank_v4.py` | `tests/test_chain_habit_free_bank.py` |
| | `plans/0138-chain-quote-only-bank-v4.md` | `plans/0138-chain-quote-only-habit-free-bank.md` |
| | stamp tag `quote-v1` | `quote-check` |
| | fast subset `fast-v8`, `fast_v8.json` | `fast-after-chain-intermediates`, `fast_after_chain_intermediates.json` |
| arithmetic_intermediates | `items_v3.json`, `gate_v3/` | `items_gated.json`, `gate_replies/` |
| | `scripts/build_arith_v3.py` | `scripts/build_arith_gated.py` |
| | `plans/0139-arithmetic-one-judge-bank-v3.md` | `plans/0139-arithmetic-one-judge-gated-bank.md` |
| | stamp `arith-results-2026-11-28+no-habit+bank-v3` | `arith-results-2026-11-28+no-habit+gated-bank` |
| | fast subset `fast-v9`, `fast_v9.json` | `fast-after-arithmetic-intermediates`, `fast_after_arithmetic_intermediates.json` |

Prose says "the paired bank", "the habit-free bank", "the gated bank".

Kept as they are: chain's header `"version": 4` with the stamp tag `+bank-v4` it gives
(`judge.bank_tag`, upstream's rule), its item ids `chain-v4-...` and its option seed; arithmetic's
header field `"bank_version": 3`; buggy_code's judge and its `buggy-realbug-2026-11-27` part of
the stamp. `adapt/run.py` `BANK_NUMBERS` lists `items_gated.json` and `items_paired.json` as 3,
so the number an adaptation records for those banks does not move.

## What moves with a name

- **Bank files.** Each bank's header names its builder or carries renamed keys, so the file's
  sha256 changes; the items are identical and every `plan_sha` is unchanged.
- **buggy_code reads every token** because the header says `"read_positions": "all"`
  (`readplan.py`); before, the header's `version >= 3` said so. `judge.instrument()` takes the
  stamp's bank tag from the header's `bank`. The judge and its prompts are untouched.
- **Fast subset files.** `fast_after_buggy_code.json` and `fast_after_chain_intermediates.json`
  are copies of the frozen `fast_v7.json` and `fast_v8.json` in which `version` was replaced by
  the new key and the `bank_sha` of each renamed bank (buggy_code in both, chain_intermediates
  in the second) by the hash of the renamed bank file; the cut script could not make them,
  because it cuts on today's banks and these two are the cuts before arithmetic_intermediates'
  bank changed. `tests/test_fast_renamed_cuts.py` holds their units and read ids to the files
  they replace. The
  default `fast_after_arithmetic_intermediates.json` is re-cut by
  `scripts/fast_cut_core_half.py --version fast-after-arithmetic-intermediates --seed 20261121`
  and differs from the file it replaces in the same lines only. Units and read ids are identical
  in all three, and two consecutive cuts still differ in one family.
- **Old keys stay readable.** `fast.ALIASES` maps `fast-v7`, `fast-v8` and `fast-v9` to the new
  keys and `fast.name()` resolves them wherever a stored stamp is read (`fast.subset`, `use`,
  `compatible`, `same_reads`, `not_in_run`, `report fast_version=`, a readouts sidecar's
  declared subset, the viewer's row membership). A sidecar's `plan_sha` is still checked with the
  name the sidecar declares. A test holds each alias.
- **Floors.** The stored floor results were copied, the stamp string replaced in the copies,
  and the entries re-frozen with `wsbench freeze` (lucky guessing for chain; prompt-only and
  logit lens L63 for all three). Only `instrument` and `written` changed in the frozen files;
  every rate is the same.
- **Ledger.** The three entries of `tests/golden/manifest_0101_declared.json` are re-declared
  with `scripts/manifest_0101_declare.py`.
