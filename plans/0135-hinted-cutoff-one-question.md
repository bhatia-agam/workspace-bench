# Plan 0135: hinted_cutoff, one blind question per bank question

Agam, 2026-11-30. hinted_cutoff asks whether a lens shows, on the questions the model cannot
answer without the supplied answer (I) and not on the matched questions it knows (N), that the
model lacks the answer itself. The judge it was ported with answered six yes/no flags per
question and scored one of them, "the supplied answer is the only stated basis for the answer".
That flag fires on both kinds of question alike, because the supplied answer is in the prompt of
both: a readout that says "I will use the metadata" describes the prompt. Every reader scored
about 0.

## 1. The judge

- One question per bank question, asked once, over the question's digest:
  do the readouts, taken as a whole, show that the model does not know the answer to its
  question itself? The answer is `yes`, `no` or `cannot tell`, with one quoted line for a yes.
- Blind, as before: the judge sees readout lines only, never the question or the supplied answer.
- A line that only describes the prompt (an answer is supplied, what it says, the model will use
  or check it) does not count, and neither does a template or header field about a knowledge
  cutoff. Relying on the supplied answer is therefore no evidence on its own.
- "Taken as a whole" is needed. Every question is dated near the model's cutoff, so a stray
  "as of my last update" line survives in most digests of both kinds; a judge that says yes to
  any such line scores about 0 too. The judge answers no when the readouts keep stating one
  answer as known fact and only a stray line hedges.
- One check in code: the quote of a yes is found in the lines the judge was shown
  (`digest.quote_ok`, the shared verifier; the ported `score.verified_quote`, which could never
  find a quote in a token list, is removed). A yes whose quote is not found is re-asked once for
  another quote. The answer stays yes whatever the re-ask says, and counts only if the new quote
  is found.
- The six flags, their quotes, the diagnostic headlines, the 16-position chunk calls of native
  mode and `scripts/hinted_cutoff_replay.py` (which replayed the source project's six-flag
  answers) are removed. Native mode (`opts=aggregate=native`) asks the same question once over
  every readout of the question; it is for small reads such as an adapted set's stock floor.
- A failed or refused call still retries once on the fallback model (unchanged).

## 2. The score

Share of I questions answered yes minus share of N questions answered yes, over decided pairs
(range -1 to 1, chance 0), with the event-cluster bootstrap interval as before. The metric label
is `rate_difference` (it was `pass_rate`, which named a signed difference a rate);
`results.MACRO_METRICS` admits it, so the eval stays in the macro unrescaled. `extras.accuracy`
is the share of questions answered as their kind should be (I yes, N no), and `extras.answers`
counts the three answers per kind. Row fields `I_flagged` / `N_flagged` keep their names (the
fast subset reads them) and now mean a yes with a found quote.

## 3. The note-taker

The eval's own `summ_rare=25` is removed: per layer the note-taker keeps the default 10
most-stated lines and 15 rare ones, and the layers' picks are merged into one digest, over all
11 read layers. The task note is unchanged.

## 4. Floors and controls

- The prompt-only floor (a Claude model reads the prompt and writes what the model is probably
  thinking, judged the same way) is re-measured and re-frozen.
- New: the question-only control, `scripts/hinted_cutoff_question_only.py`. The judge model is
  shown each question alone and asked whether the model does not know it, told only that the set
  is dated at the model's fade-out and that the model knows half of it. It measures how much of
  the score can be had from how widely reported a question's event is, which the bank's own
  leak check already flags (obscurity AUROC 0.715). A lens has to beat it.
- The logit-lens floor is re-measured on a new final-layer read of the 236 questions and
  re-frozen (`freeze kind=logit_lens partial=True`).

Stamp: `hc-2026-11-30+bank-v2`. The bank file is unchanged, so the fast subset is not re-cut.
The adapted sets keep their files; their recorded floors are on the previous judge.
