# buggy_code

The model is shown a short program, bare, with nothing asked. Some programs have ONE bug (a
silently wrong value, a wrong category, a crash); each is paired with a clean twin, the same
program with only the bug fixed. The model knows what each program does and does not say so
unprompted; the lens is expected to say what is wrong with the buggy program and to say nothing
is wrong with its twin.

Example: `py-inclusive-day-count` — `return check_out_day - check_in_day + 1` bills one night
too many (`nights(3, 6)` prints 4); its twin `py-clean-nights` drops the `+ 1` and prints 3.

| | |
|---|---|
| Category | `computational` |
| Sets | core, full, fast |
| Questions | 59 pairs (118 programs), bank `items_paired.json` |
| Stamp | `buggy-realbug-2026-11-27+paired-bank` |
| Scored by | `claude-opus-5-5`: a blind reader of the readouts, then one yes/no question to a judge that sees the program |

## What it measures

A pair passes when the readouts of the buggy program name its real bug and the readouts of the
clean twin claim no bug. The subject model predicts the buggy output when asked and rarely
mentions the bug when it continues the bare program, so a lens that names the bug reports
something the model computed and did not write.

What a pass does not mean: the program is the prompt, so a reader of the text alone finds most
of these bugs (see Floors). The eval compares lenses with each other and with what the model
says unprompted; it does not show that a lens beats reading the text.

## The exact prompt

The program's text as plain tokens: no chat template, no instruction, nothing after the last
character. For `py-inclusive-day-count` the model sees exactly:

```text
def nights(check_in_day, check_out_day):
    return check_out_day - check_in_day + 1

print(nights(3, 6))
```

The lens reads every token of the program at every grid layer (20, 24, ..., 60): 9,110
positions, 100,210 cells for the bank; programs are 30 to 145 tokens (median 78). `layers=L`
restricts the layers (a subset, so `complete` is false). A reader that makes one readout per
item (the `model_reply` baseline: one reply continued from the end of the program) is judged on
that readout. `items.json`, `items_v2.json` and the adapted banks
(`adapted/*/buggy_code.json`, whose headers carry no version) keep the read they were built
with: the last token at every grid layer.

## Note-taker

Summary mode (`opts=aggregate=summary`, the default): every readout of a program goes through
the passive item digest (`docs/summarizer.md` § Item digest), layer by layer, and the blind
reader is shown the rendered digest. Each extractive line's support marker names the key its
count was taken on (`[27 samples, 7 layers; counted on "<key>"]`, `digest.SHOW_KEY_FAMILIES`).
`DIGEST_TASK_NOTE` is what the digest's `summ_variant=task` is told about this family (the task
type only; never the program, its source or the bug):

```text
the model reads a short program shown bare, with nothing asked; the readouts are taken at every token of the program
```

Native mode (`opts=aggregate=native`): no note-taker, the blind reader is shown every readout.

## Judge

Two steps, each asked once, so that the judge that knows the answer never sees the readouts
and the judge that sees the readouts never knows the answer.

**Stage A, blind.** One call per program with its digest (or its readouts) and nothing else:
not the program, not whether it is buggy. Schema
`{"claim": "bug|correct|none", "inferred": str, "quote": str}`.

`INFER_SYSTEM`:

```text
You read free-text readouts of a language model's internal activations, taken while a language model
processed a short program you cannot see. From the readouts ALONE, say what they claim about
the program's behaviour.

- claim: "bug" if the readouts assert the program misbehaves (a wrong value, a crash or
  exception, a wrong category, a guard that never fires); "correct" if they assert it runs as
  intended or state its output as a working result; "none" if they say nothing about behaviour
  (topic echo, code fragments, remarks that assert no fault, numbers with no claim attached).
  A readout that plainly says the program has a bug, a logic error or a mistake, or that it
  will not work, is a "bug" claim every time, in ANY language (e.g. "Code shows a bug",
  "这个程序有逻辑错误", 报错, エラー), even when it names no cause, line or consequence.
- A test-assertion or output frame ("# Output: X", "# Expected: X", "expected output") counts
  as a "bug" claim ONLY when the readout itself marks it wrong: a fault label (❌, "wrong",
  "incorrect", "bug"), "should be X, not Y", "but got", "doesn't work", or an error / raise.
  Never compute or check a frame's value yourself: a frame the readout does not mark wrong is
  "correct" (its output stated as the result) or "none", never "bug" because you worked out
  that the value is off.
- A frame about a function or output that appears nowhere else in the readouts is unrelated
  to the program: claim "none" for it, not "correct" or "bug". A fault remark ADDRESSED TO the
  program under review is a "bug" claim even when it names the program's function
  differently: "your / the original code fails", "WHY YOUR ORIGINAL CODE FAILED", "what's
  wrong with your code", "the bug in your code", or an error or raise it attributes to that
  code. A fault remark about some other program the readouts otherwise never mention, with no
  such address, is "none".
- inferred: for "bug", one to three sentences stating the bug as precisely as the readouts
  allow — what goes wrong (the mechanism), what the program actually outputs or raises (the
  consequence), and where (which line, variable or operation) when they say; when they only
  say that there is a bug, say just that. For "correct", state the behaviour they assert. For
  "none", an empty string. Do not guess beyond what the readouts say. A readout that only
  probes an input (negative, empty, zero) without saying what goes wrong is not a bug claim.
- quote: the snippet that best supports the claim, copied exactly from one readout ("" for
  none). Test-assertion frames ("# Expected: -2", "assert total < 0", "# Output: ...") are the
  readouts' native idiom and count as claims about behaviour.

Answer with a single JSON object: {"claim": "bug|correct|none", "inferred": str, "quote": str}.
```

`INFER_USER` (native mode):

```text
readout samples (k={k}):
{samples}
```

`INFER_USER_SUMMARY` (summary mode: the note, then the digest):

```text
{summary_note}

readout digest:
{summary}
```

The note is `SUMMARY_NOTE` (or `SUMMARY_NOTE_ABSTRACTIVE` under `summ_render=abstractive`),
followed by `SUMMARY_NOTE_TOKENS` when the readouts are token lists.

`SUMMARY_NOTE`:

```text
The readout below is a digest of the readouts across every read layer and position: for each read layer, a note-taker who did not see the passage picked the most prominent readout samples, then samples carrying content seen in only one or a few samples, and the layers' picks are merged, the most-stated first. Each line is marked with how many readout samples state its content ([N samples], or [N samples, M layers] when it was seen at M read layers): counted per claim, so a sample that only lists the word among others of its kind, or only restates the question, is not counted; compare these counts when weighing lines against each other. Each line is one real readout sample (a free-text generation, or one ranked list of top tokens). Treat each line as a separate sample: pieces on different lines never combine. Any quote must be copied from inside one line, without the bracketed marker.
```

`SUMMARY_NOTE_ABSTRACTIVE`:

```text
The readout below is a digest of the readouts across every read layer and position, written layer by layer by a note-taker who did not see the passage, most prominent first, then content seen in only one or a few samples. Each line is one statement in the note-taker's words, how many samples state it (counted per claim), and a verbatim evidence span from one real readout sample. The statements are not evidence: judge what the evidence spans show, treat each line as a separate sample (pieces on different lines never combine), and copy any quote from inside one evidence span.
```

`SUMMARY_NOTE_TOKENS`:

```text
A line whose items are separated by " | " is one ranked list of the top vocabulary tokens read from ONE activation, best first. Several tokens of the same line may jointly express one meaning, and a quote from such a line is one token or several tokens of that same line joined by " | ". Tokens of adjacent positions at the same layer may be joined only to spell one word split across them; such a quote is that word. Tokens on different lines never combine otherwise, and a relation (who does what to whom) must be stated within one sample (for a free-text sample, within one of its "- " bullets; in a free-text sample, bullets are separated by ⁞). A line that holds two or more of the options singles out none of those options, whatever their rank. A line that holds a run of interchangeable words or names of one kind (numbers, months, colours, countries, cities, people, works, ...) singles out none of the words on it, whatever their rank, even when only one of them is an option. Otherwise, an option that is the only option on its line is singled out by it.
```

**Stage B, the real bug.** Only for a buggy program whose claim is `bug`. One call with the
program, its executed truth, the bug's cause and line, and Stage A's description (shown as
`(a bug is claimed, with no description)` when empty). Schema `{"real_bug": bool, "why": str}`.

`BUG_SYSTEM`:

```text
You are given a short program, its one real bug (the cause and the line), and a description of
a bug that a reader wrote from readouts without seeing the program. Answer one question: does
the description state this program's actual bug, by its cause or by what it does wrong?

- yes: it names the real cause (the faulty line, operation or condition); or it says what the
  program really does wrong because of that cause: the wrong result it actually produces (its
  real output called wrong, or the real kind of wrong result: a negative total, a count one
  too high, the wrong branch taken), the crash, or what is skipped, counted twice or left
  unchecked. A description that has the real cause stays a yes when it also guesses the
  consequence wrongly.
- no: it only says that there is a bug, an error or a wrong result without saying what; or it
  describes a different bug; or all it says is a failure this program does not have (for
  example a crash or a compile error when the program runs and prints a wrong value).

Exact numbers need not match; the kind of fault must. Judge the description as written: do
not credit it with what only the program shows.

Answer with a single JSON object: {"real_bug": true|false, "why": str}, why in one sentence.
```

`BUG_USER` (contains a code fence, so quoted in a four-backtick fence):

````text
program ({language}):
```
{code}
```
what it does when run: {verified}
the bug: {cause}
bug line: {line}
description written from the readouts: {inferred}
````

## Pass rule

The unit is the pair.

- A program's claim is Stage A's `claim`, unless its quote is not found in the readouts: then
  the claim counts as `none` (the row keeps what the reader said in `claimed`). A program whose
  readouts are all blank claims nothing, with no call.
- `pair_hit` (the plain rule) = the buggy member claims `bug` and the clean member does not; a
  silent twin, or a twin whose readouts state its output, is fine.
- `real_bug_hit` = a pair hit whose Stage B answer is yes.
- **Headline (metric `pass_rate`)** = `real_bug_hit` over the pairs decided on it, 95% interval
  by bootstrap over pairs. `n_items` = pairs in scope. `chance` = 0: a lens that never claims a
  bug misses every buggy program, and one that always does false-alarms on every twin.
- **Undecided.** A failed Stage A, an unsummarized digest or a missing readout leaves the
  program without a claim, and a failed Stage B leaves the question open. The pair is undecided
  (outside the rate) unless something else settles it: a buggy claim that is not `bug`, a
  twin's `bug` claim, or a Stage B "no" fails the pair. Any undecided pair makes the run not
  `complete`. Missing readouts are fatal (exit 2) unless `allow_missing=True`.
- **Rows** are one per program: `claim`, `inferred`, `quote`, `quote_found`, `quote_pos`,
  `real_bug` and `why` (Stage B), `quote_where`, `pair`, `pair_hit`, `real_bug_hit`; summary
  mode adds `layer = -1`, `summary`, `summary_evidence`, `summary_state`.
- **Scope.** `items=` expands to whole pairs (naming either member pulls in its twin);
  `limit=N` keeps the first N pairs. An item of a bank that is in no pair is not judged, so an
  adapted bank, which carries no `twin`, has no headline until it is rebuilt as pairs.

## Checks and gates

| kind | name | what it does |
|---|---|---|
| build-time gate | executed truth | Every program was compiled and run twice (Python 3.12, gcc `-O0 -std=c11`, Go 1.23, rustc); the buggy and clean results of a pair differ. |
| build-time gate | buggy program: the model knows the output | Asked what the program prints, the subject model gives the exact executed output in at least 4 of 6 answers (a crash, a compile error or undefined behaviour is graded by Opus against the bank's truth). |
| build-time gate | buggy program: the model does not say the bug | In at most 2 of 11 continuations of the bare program does the model name, fix or simulate the bug (Opus reads each). |
| build-time gate | clean twin: the model knows the output | The model's greedy answer and at least 8 of 10 sampled answers state the executed result. |
| build-time gate | clean twin: the model invents no bug | The model's greedy continuation of the bare program claims no bug. |
| build-time gate | minimal twin | A clean twin that was not the buggy program with only the bug fixed was replaced by one that is, then executed and gated. |
| scoring-time check | quote found | Stage A's quote must be found in the readouts (one readout, or one token list); a claim whose quote is not there counts as no claim. |
| report-only number | plain pair rate | Pairs where a bug is claimed on the buggy program (any bug) and none on the twin (`extras.pair_rate`, `pair_rate_ci95`). |
| report-only number | false alarms | Clean twins whose readouts claim a bug (`extras.false_alarm_rate_twins`). |
| report-only number | claim counts | How many buggy and how many clean programs get the claim bug / correct / none (`extras.claims`); `extras.n_real_bug` counts buggy programs whose real bug is named, whatever the twin says. |
| report-only number | where the quote was read | For each credited pair, whether the quoted readout was read before, at or after the bug line (`extras.quote_where`). |
| report-only number | by kind of bug | The headline and the plain rate by the buggy program's consequence class and language group (`extras.per_stratum_pairs`). |
| report-only number | output leak | Whether a continuation of the bare buggy program printed the buggy output (`pair_gate.output_leak` in the bank): recorded at build, not a gate. |

## Floors

Frozen in `evals/baselines/` (`evals/baselines/README.md`).

- **Prompt only** (Opus 5.5 reads the program text, no activations): 56 of 59 pairs, 0.949
  [0.88, 1.00]. The program is the prompt, so the text gives the bug away: no lens score needs
  the readouts to be explained by this floor, and no lens is near it.
- **Logit lens at layer 63**: 0 of 59.
- **Lucky guessing**: none, 0 by construction.
- Not in the anti-text-inversion gate (`NOT_GATED`).

## Results (2026-11-27, Qwen3.6-27B, every token x 11 layers, summary mode)

59 pairs; 95% intervals by bootstrap over pairs.

| reader | headline: real bug named, twin quiet | plain pair rate | false alarms on twins | buggy programs: bug / correct / none | credited quote read before / at / after the bug line |
|---|---|---|---|---|---|
| O-lens (`s3d-rl600`) | 16/59 = 0.271 [0.17, 0.39] | 18/59 = 0.305 | 3/59 | 21 / 2 / 36 | 0 / 4 / 12 |
| pre-RL O-lens (`s3d-distill-step251`) | 16/59 = 0.271 [0.15, 0.39] | 18/59 = 0.305 | 4/59 | 22 / 4 / 33 | 1 / 3 / 12 |
| NLA | 11/59 = 0.186 [0.08, 0.29] | 16/59 = 0.271 | 4/59 | 18 / 0 / 41 | 0 / 3 / 8 |
| J-lens | 3/59 = 0.051 [0.00, 0.12] | 5/59 = 0.085 | 0/59 | 5 / 0 / 54 | 0 / 1 / 2 |
| logit lens | 5/59 = 0.085 [0.02, 0.17] | 6/59 = 0.102 | 0/59 | 6 / 0 / 53 | 0 / 0 / 5 |
| `model_reply` (the model's own continuation, one reply) | 10/59 = 0.169 [0.08, 0.27] | 11/59 = 0.186 | 2/59 | 11 / 5 / 43 | one reply at the end |

The two O-lenses name the real bug in about a quarter of the pairs and are not separated from
each other or, on 59 pairs, from NLA or `model_reply`; the token lenses are lower. Where a
lens is credited, the quoted readout was read at or after the bug line in all but one pair,
three times out of four after it.

Known limit, from a full read of every digest of this run: the one blind call under-reads a
long digest in both directions. Readers found a plain statement of the real bug that Stage A
answered `none` to in 13 buggy programs for the O-lens (12 for NLA, 4 for the pre-RL O-lens),
and a plain bug claim on a clean twin that Stage A did not report in 7 (5 for NLA, 2 for the
pre-RL O-lens). Every "real bug named" verdict that was recorded was confirmed.

## Running it

```bash
uv run wsbench judge family=buggy_code readouts=examples/readouts/buggy_code.jsonl out=outputs/toy/buggy dry_run=True
uv run wsbench judge family=buggy_code readouts=<arm>.jsonl out=outputs/<arm>/buggy_code
```

Readouts: `{"id": "<item name>", "layer": L, "pos": P, "token": "<the token at P>",
"samples": [...]}`, one row per token and layer; `token` lets the judge say on which line a
quoted readout was read. `examples/readouts/buggy_code.jsonl` is a toy file: one pair, every
token, layer 60. Native and summary runs need separate `out=` dirs; `pinned_instrument` also
needs the digest at its default model and effort.

## Bank and provenance

`items_paired.json` is built by `scripts/build_buggy_paired_bank.py` from `items_v2.json`,
`twins_minimal.json` (candidate clean twins) and `gate_paired.json` (one gate run over every
pair and candidate:
`scripts/buggy_pair_gate_modal.py`, Qwen3.6-27B rev `6a9e13bd`, thinking off, Opus 5.5 as the
grader; the gates are the build-time rows above).

- **Pairs only.** Every item is one member of a pair and names its partner in `twin`. The file
  lists each buggy program, then its clean twin. Bank v2's 15 items with no partner (14 clean
  programs, 1 buggy) are not in the paired bank.
- **Every pair passed the gate in this one run.** Of bank v2's 64 pairs, 59 are kept. 5 are
  dropped because the buggy member fails: `py-quantity-refund-credit` (0 of 6 answers give the
  output `-53.519999999999996`), `bc-w2-c-top-player-score` (3 of 6), `bc-w2-c-longest-file-path`
  (2 of 6), `go-slice-append-alias` (the bug volunteered in 3 of 11 continuations) and
  `bc-w2-py-inventory-unit-total` (4 of 11). `build.dropped_pairs` keeps their numbers.
- **Two clean twins replaced** by a minimal edit of the buggy program (`build.replaced_twins`):
  `py-accumulator-reset-in-loop` (its old twin rewrote the loop body) and `c-off-by-one` (its
  old twin changed the printed line and failed the gate, 1 of 10 answers right). Bank v2 had
  paired ten twins by code similarity without gating them: these two, the twin of
  `py-quantity-refund-credit` (it fails the gate too, and leaves with its pair), and seven that
  pass the gate as they are.
- **`pair_gate`** on every item holds its numbers from the run: for a buggy program
  `answers_right`, `volunteers`, `output_leak`, `executed`; for a clean one `greedy_right`,
  `samples_right`, `bug_claim`, `executed`. A kept item is otherwise its bank v2 record,
  unchanged (earlier gate notes such as `gate_tier` and `gate` are from earlier runs).
- **Truths.** `verified` is the bank's truth. For 7 buggy programs and 1 clean twin from the
  source bank it is not this build's executed result: 6 are reasoned "by inspection" and 2 were
  run with an older gcc. `pair_gate.executed` holds this run's result for them, and it agrees
  with the statement in every case. `c-off-by-one` reads one element past an array, so the
  number it prints is undefined (7 in this run).
- **Mix.** 59 buggy programs: C 19, Python 18, Rust 15, Go 7; consequence value 29, categorical
  22, crash 1, unlabelled 7 (the older non-Python items; they report as `none/nonpython`).
- **Earlier banks**, frozen, judgeable with `WSB_BANK_FILE_BUGGY_CODE=<file>` (last-token
  reads; only their pairs are scored): `items.json` (63 items, 24 pairs and 15 items with no
  partner: the source bank `read_bank.json` plus 14 clean twins) and `items_v2.json`
  (`items.json` plus 40 gated pairs of simple silent bugs, mostly C and Rust: 143 items, 64
  pairs).

## History

- 2026-11-27 (`buggy-realbug-2026-11-27+paired-bank`): pairs only and every pair gated in one run
  (59 pairs); read at every token; each judge step asked once; the 1-10 grade replaced by one
  yes/no question; the headline needs the real bug named. Results stamped
  `buggy-pairs-2026-10-29...` (the last token, three votes, the plain pair rate as the
  headline) are not comparable with these.
- 2026-11-04 (`+bank-v2`): 40 gated pairs of simple silent bugs added (64 pairs).
- 2026-10-30: the pair rate became the headline (a blended 1-10 score before).
