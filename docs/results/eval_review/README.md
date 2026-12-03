# Eval review: score charts for Qwen3.6-27B

The scores of five readout methods on every eval after the eval review, as two charts and a
table. Scores as of 2026-12-02. They describe the repository at commit `5575a3da`: upstream main
once the agentic misalignment specificity score and the multilingual token-name change were
merged. This is a record: current numbers come from `wsbench report`.

| file | what it is |
|---|---|
| `scores_by_eval.png` / `.svg` | Every eval's headline score on its full bank: one bar per lens with its 95% interval, the prompt-only baseline as a marker. |
| `macro.png` / `.svg` | The macros on the full, core, extended, fast and text-blind sets, each with the number of evals it averages. |
| `scores_table.md` | Every number behind the charts, the logit lens included, with footnotes and the per-eval fast and text-blind scores. |
| `eval_review_scores.json` | The scores file the script reads: per eval and method the score, interval and n, the floors, the macros. |

Redraw all of it with one command:

```bash
uv run --extra dev python scripts/draw_eval_review_charts.py
```

![Scores by eval](scores_by_eval.png)

![Macro scores](macro.png)

## The series

- **O-lens after RL** and **O-lens before RL**: the oracle lens after its reinforcement-learning
  stage (`s3d-rl600`) and the distilled lens that stage starts from (`s3d-distill-step251`).
- **NLA** and **J-lens**: the two other lenses (`nla`, `jlens`). The logit lens is in the table
  and not in the charts, to keep four bars per eval.
- **Prompt-only baseline**: a frontier model reads only the prompt text, never an activation, and
  is judged the same way. It is a floor, not a method, so it is drawn as a marker and not as a
  bar. Where the marker is right of the bars, the prompt text alone gives the answer away more
  often than the lens states it.

Every score is judged by `claude-opus-5-5` in summary mode.

## What the charts show

- On the full set the prompt-only baseline (0.711 over 31 evals) is above every lens: O-lens
  after RL 0.630, before RL 0.596, NLA 0.560, J-lens 0.241, each over 32 evals. The same
  holds on core (baseline 0.568 over 19; O-lens after RL 0.499, before RL 0.477, NLA 0.369,
  J-lens 0.170, each over 20) and on extended (baseline 0.936 over 12; NLA 0.878, O-lens
  after RL 0.849, before RL 0.795, J-lens 0.360, each over 12).
- The baseline is high where the prompt states or implies the answer (the basic, computational
  and association evals) and near zero on the model-specific evals, where only the model's
  activations hold it. There the lenses are above it.
- RL moves the O-lens up by 0.034 on full and 0.023 on core. On the text-blind set, where the
  prompt gives nothing away, the order is O-lens after RL 0.473, before RL 0.380, NLA 0.241,
  J-lens 0.150 (8 evals each). The NLA is ahead of the O-lens on the extended evals only.

## Read these before quoting a number

- **The series are not averaged over identical evals.** A macro is the plain mean over the evals
  of a set whose result is complete, so each macro is printed with its number of evals: the
  baseline's full macro is over 31 evals where the lenses' are over 32. The rows shown but not
  averaged are listed in `scores_table.md`.
- **Hinted cutoff is a rate difference**, not a pass rate: hinted questions flagged minus
  unhinted questions flagged.
- **Agentic misalignment's headline is the specificity score.** Lucky guessing scores 0.165 on
  it, above every method here (the best is 0.145). Its prompt-only baseline is 0.000 and is not
  averaged into the baseline's macro, because that result is marked incomplete.
- **J-lens concept precision is not scored for the token lenses**, by design: it grades prose
  against the J-lens tokens. It is in no macro and has no baseline.
- **The token lenses' zeros on relational multihop and role-bound association come from a judge
  rule**: a ranked token list cannot state a chain or who did what to whom.
- **Judge refusals.** The judge model refused 2 questions on user modelling for the O-lens
  before RL; 1 and 4 questions on user modelling (hard) for the O-lens after and before RL; and
  4, 5 and 15 cells on J-lens concept precision for the O-lens after RL, before RL and the NLA.
  Those scores are over the decided ones.
- **One ask per score.** Each score is a single ask of the judge per question. A second ask
  moves it: agentic misalignment for the O-lens after RL was 0.145, then 0.120.
- **The baseline's macro** is the mean of the per-eval floors and exists for the full, core and
  extended sets only. No floor is stored for the fast and text-blind sets.
- **Fast and text-blind scores are derived** from the full run's verdicts on those questions, not
  from separate runs. The text-blind macro averages poetry on its 2 listed questions, where the
  O-lens after RL has 2 of 2.
- **The macros have no interval.** The per-eval intervals are the stored 95% bootstrap intervals.

## Colours

The four lens colours are the first four of the charting palette in its fixed order (blue,
orange, aqua, yellow), one per method in both charts. The palette's validator script was not run
for these charts; the order is the palette's documented one.
