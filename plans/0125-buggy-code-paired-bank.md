# Plan 0125: buggy_code's paired bank, every-position reads, a yes/no real-bug judge

A review of the family (2026-11-27, Qwen3.6-27B, the stored last-token runs) found that the
pair headline rewarded naming any bug: of the pair hits of the lenses read, fewer than half
described the program's real bug, and one lens named an unrelated bug in 12 of its 15 hits.
The 1-10 grade did not separate a lens from the model's own reply, the three-vote blind reader
was inconsistent on plain statements such as "这个程序有逻辑错误", the bug line ends a median
23 tokens before the one token that was read, and ten source twins had been paired by code
similarity without a gate on the model.

Decisions (the owner, 2026-11-27):

1. The bank holds pairs only: the 15 items with no partner are dropped.
2. Read at every token of the program, at all 11 grid layers. The `model_reply` baseline stays
   one reply continued from the end of the program.
3. Each judge step is asked once (no votes, no median).
4. The 1-10 grade is replaced by one yes/no question to a judge that sees the program, the
   bug's cause and line, and the blind reader's description: does the description state this
   program's actual bug, by its cause or by what it does wrong?
5. Headline: a pair passes when the readouts name the real bug on the buggy program and claim
   no bug on the clean twin. Beside it: the plain pair rate, the twins' false alarms, the claim
   counts.
6. One sentence in the blind reader's instructions makes a plain "the program has a bug / a
   logic error / will not work" a bug claim every time, in any language.
7. The ungated twins are gated on the model the way the gated ones were; a twin that fails or
   is not a minimal edit is replaced by the buggy program with only the bug fixed, executed and
   gated; each pair's gate numbers are stored in the bank.
8. One deterministic check stays: a quote, where there is one, must be found in the readouts.

## What was built

- `scripts/buggy_pair_gate_modal.py` (Modal app `wsb-buggy-gate`, one B200): executes every
  program and gates every pair of `items_v2.json` and four candidate twins
  (`twins_minimal.json`) in one run; numbers in `gate_paired.json`.
- `scripts/build_buggy_paired_bank.py` builds `items_paired.json` from them by rule: 59 of 64
  pairs kept, 5
  dropped because the buggy member fails its gate in this run (one of them among the ten
  ungated pairs; the other four had passed an earlier run of the same thresholds), 2 clean
  twins replaced. Applying the gate run to every pair, not only the ten, is this plan's
  reading of decision 7: one rule and one run for the whole bank.
- `readplan`: a bank whose header says `"read_positions": "all"` (the paired bank) is read at
  `{"kind": "all"}`; every other bank keeps the last-token read (its `plan_sha` does not move).
- `judge.py` / `prompts.py`: stamp `buggy-realbug-2026-11-27+paired-bank`.

Whether a continuation of the bare buggy program prints the buggy output (`output_leak`) is
recorded in the gate numbers and is not a gate: a printed output that nothing marks wrong is
not a bug claim to this judge. 7 of the 59 kept buggy programs have it.

## Pending

- The adapted sets (`adapted/*/buggy_code.json`) are not rebuilt. They carry no `twin`, so
  under this judge they have no pair and no headline, as before; they keep their last-token
  read plan.
- The measurements and the floors are in the family README and `evals/baselines/README.md`.
