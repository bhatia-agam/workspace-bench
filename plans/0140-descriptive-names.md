# Plan 0140: a bank or a fast subset may be named for what it is

The owner asked that new things are named for what they are, not with a number: a bank file
`items_paired.json`, a fast subset `fast-after-buggy-code`. Four places in the code and tests
read a number out of such a name and stop working, or silently give a wrong answer, when the
name has none. This plan makes each accept both kinds of name. Nothing that exists is renamed,
and no stored result, stamp, hash or floor moves.

## The four places

| where | what it assumed | what it does now |
|---|---|---|
| `tests/test_bank_versions.py::test_bank_file_naming_rule` | a registered bank is `items.json` or `items_v<N>.json` | also a bank named in lower-case words, `items_<word>(_<word>)*.json` |
| `viewer/query.py`, `FAST_STAMP` | a fast subset named in a stored note is `fast-v<N>` | also `fast-after-<eval>`; without it the page does not see which subset a note names |
| `viewer/ingest/wsb.py`, `version_key` | the newer of two fast subsets is the one with the larger number; a name without a number sorts first | a subset named `fast-after-<eval>` is newer than every numbered one, and two of them are ordered as `fast.VERSIONS` registers them |
| `adapt/run.py`, `bank_version` | the bank's number is in the file name, else 1 | `bank_number(path)`, below |

## A bank's number (`adapt/run.py`)

`adapt freeze` records `bank_version` in a set's `report.json`. `bank_number(path)` resolves it
in this order:

1. `BANK_NUMBERS[<file name>]`, a table that ships empty. An eval whose bank is a bare list
   named for what it is adds its row there.
2. `items_v<N>.json` gives N and `items.json` gives 1, whatever the file holds.
3. For any other name: the header's whole-number `version`; else the items' own `bank_version`
   when every item has the same whole number; else 1.

Step 2 comes before the header on purpose. Two registered banks named `items.json` carry a
header `version` above 1 (`model_multihop` 2, `user_modeling_hard` 4), and the per-model sets
record 1 for `model_multihop`. Reading the header first would change that recorded number at
the next freeze. A test holds every registered bank to the number its file name gave before.

## Other places that read a number from a name, left as they are

- `runner.adapted_bank_stamp` and `multitoken/mcrx.py` (`_BANK_STAMP`) rewrite a `+bank-v<N>`
  tag inside a result stamp. A stamp without that tag is returned unchanged, so a stamp named
  for what it is works; it is then not re-tagged for a per-model set whose bank header differs.
- `scripts/fast_cut_core_half.py` writes `evals/fast/<name with _ for ->.json` for any
  `--version` name; `fast-after-<eval>` gives `fast_after_<eval>.json`.
- `tests/test_r5_mc_options.py` builds `items_v<N>.json` from the option-list script's own
  table of existing banks.
- `viewer/ingest/wsb.py`, `SAFETY_VERSIONS`: the prefix of the retired safety subsets.

## Tests

`tests/test_descriptive_names.py`: a note naming a described subset is found, and near-misses
are not; described subsets sort after numbered ones in registration order, and a directory
that mixes subsets is filed under the newest; a bank's number from the table, the header, the
items, the two file names and the fallback; no registered bank's number changes.
