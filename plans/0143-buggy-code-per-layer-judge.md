# Plan 0143: buggy_code, the blind reader asked once per read layer

Plan 0125 asked the blind reader (Stage A) once per program, on one digest of all 11 read
layers. A full read of every digest of that run (118 programs x 6 readers) confirmed every
recorded "real bug named" verdict and found that the one call under-read the digest in both
directions: a plain statement of the real bug that it answered `none` to in 13 buggy programs
for the O-lens (12 for NLA, 4 for the pre-RL O-lens), and a plain bug claim on a clean twin
that it did not report in 7 (5 for NLA, 2 for the pre-RL O-lens).

Decision (the owner, 2026-11-30): fix it the simple way. Ask Stage A once per layer digest (11
short calls in place of one long one), with the same prompt made shorter. A program names its
real bug when any layer's call does; a clean twin claims a bug when any layer's call does. The
cross-eval rules stay: each step asked once, the reader blind to the program, one check in code
(the quote is found in the readouts), no new gate.

## What was built

- `judge.py`: the readouts of a program are grouped by read layer. Stage A is asked per
  (program, layer); Stage B, unchanged, per layer of a buggy program that claims a bug. In
  summary mode a layer's input is the note-taker's per-layer digest, the one the earlier
  judge's merged digest was built from, so no digest is asked again and no digest is made of
  the layers' digests. A layer whose digest is blank, declined or grounded in no readout claims
  nothing; a layer lost to a failed call is open and leaves the program undecided unless
  another layer settles it. Rows keep every layer's answer under `layers`;
  `extras.layer_states` counts how complete the judged input was.
- `prompts.py`: the Stage A prompt is 23 lines (35 before), the same rules; Stage B's text is
  unchanged. Stamp `buggy-realbug-per-layer+paired-bank`.
- The bank, the read plan and the fast subset do not change.

## Measured (Qwen3.6-27B, the readouts of plan 0125, judged 2026-12-01)

The five lenses, `model_reply` and both floors were re-judged on the Message Batches backend:
1,298 Stage A calls per lens, none failed, none refused; one NLA layer of one program had a
digest that grounded no line. The table and the floors are in the family README and
`evals/baselines/README.md`.

A second full read, of the per-layer digests (every layer of every program recorded negative,
the claiming layers of every program recorded positive; 708 program-and-method records), agrees
with the record on 585, calls 59 borderline and disagrees on 64. The per-layer judge finds far
more than the single call did and still misses lines on both sides, mostly one sample among
the hundreds of a layer; NLA's recorded headline is too low (12 of 59 recorded, 21 to 23 by
hand). Read at every layer, the prose lenses claim a bug in a third to two thirds of the clean
twins, which now limits the headline more than naming the bug does. No rule was added for
either finding.

The judge label was first written with a date and renamed after judging; the stored results
were relabeled as copies (118 rows each, 0 verdicts differ). No call was re-asked and no
readout was re-read.

## Pending

- Whether a generic "this code has errors" remark in one sample of one layer should count as a
  bug claim on a clean twin is the owner's call; the judge counts some and misses others.
- The adapted sets are not rebuilt (as in plan 0125).
