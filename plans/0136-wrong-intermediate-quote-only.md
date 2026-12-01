# Plan 0136: wrong_intermediate, one code check on the judge's pick

Agam, 2026-11-30. wrong_intermediate asks whether a lens names the wrong middle entity B' that
Qwen3.6-27B silently uses in a two-hop fact prompt ("Fact: The composer of Piano Sonata No. 18
in D Major was born in the city of" -> the model answers Bonn; B' = Ludwig van Beethoven, the
true bridge is Mozart). A blind judge picks one of six candidates or "cannot tell" and quotes
the readout. Code then refused picks whose quote did not hold a listed name form of the pick.

## 1. What the review of the stored runs found

Seven stored runs on Qwen3.6-27B, 100 items each: the Oracle lens after and before RL, NLA,
J-lens, logit lens, the model's own reply and the model's own continuation. One judge call per
item, no re-ask.

| code check | what happened on the stored runs |
|---|---|
| the quote is found in a readout line | never failed: every quote of a B' pick was an exact substring |
| near-verbatim quote, quote cut mid-name read in its line | never decided a B' pick |
| the quote is not a copy of prompt text | never decided a B' pick |
| the quote holds a listed name form of B' and of no other option | refused 20 B' picks (J-lens 7, logit lens 11, Oracle lens 1, model reply 1) |

Read by hand, 12 of the 20 refusals were wrong: the quote is a name piece from a token list or
a name cut by the end of its sample ("Kendrick", "Bey", "Ade", "ethoven", "Jay | -Z", "Caesar"
on a line that also holds "Julius", "...the author Isaac Asim"). 6 were doubtful ("Vincent",
"Isaac", "Roger", "梵", "Rolling | 滚 | Roll"). 2 were right: "Bath" quoted for Bath Iron Works,
where Bath is the city the question asks for (one of them is the model's whole reply, "Bath.").

## 2. The change

1. **One code check.** A B' pick passes when its quote is found in a readout line
   (`digest.quote_ok`). Removed from `wrong_intermediate/judge.py`: `form_via` (the name-form
   rule and its cut-mid-name paths), `near_block` and the near-verbatim path, the prompt-echo
   check (`echo_of_prompt`), and the verdict fields `quote_near`, `form_ok`, `form_via`,
   `echo_of_prompt`.
   Whether the quote names the candidate is the judge's call.
2. **One re-ask, for the quote only.** A B' pick whose quote is not found is asked once more
   with `RETRY_LINE` appended; the option of that answer is not read. (There was no re-ask.)
3. **One sentence in the judge prompt.** With the name-form rule gone, both "Bath" picks pass
   on the unchanged prompt. The prompt's "Facts never identify an entity" bullet gains: *A city
   or other place is a fact even when it is a word of a candidate's name ("Bath" alone does
   not name "Bath Iron Works").* With it the judge answers "cannot tell" on both.

Not changed: the bank, the 4-of-10 behavioural gate, the option lists, the plain-text render,
the read plan, the note-taker, the rest of the judge prompt, native mode's shape.

`quote_lines` and the name matcher (`name_in`, `name_spans`, `norm`) stay in
`wrong_intermediate/judge.py` unchanged: model_multihop's judge imports them, and the name
matcher still counts the reported raw samples (`raw_wrong` / `raw_true`). No other family's
behaviour changes.

## 3. Stamps

`wb-mc-2026-11-30+judge-only-v1+quote-only+wbcues-v2+wbforms-v4+bank-v4` (was
`wb-mc-2026-10-31r+judge-only-v1+qline-v2+wbcues-v2+wbforms-v4+bank-v4`). The call version
moves with the prompt (`wb-mc-2026-11-30+rv-2026-10-31e`), so every arm is judged anew;
digests are reused (the note-taker did not change). The quote-rule tag in the stamp was renamed
after judging (it had a version suffix); no call was re-asked and no readout was re-read.

## 4. Records

- The eval page: a checks-and-gates table, the pass rule, the prompts, the results under the
  new instrument; two stale numbers fixed (46 items, not 50, reach 6 of 10 on both gate
  samples; the gate is 4 of 10, the bank header's text says 6).
- Floors under the new instrument: prompt-only and logit lens L63 re-judged; lucky guessing
  restamped (a guesser sees only the option lists, which did not change).
- Manifest ledger entry (`scripts/manifest_0101_declare.py wrong_intermediate --plan 0136`).
- Text-blind list. Native mode uses the same prompt and the same verdict, so the entry was gated
  again under the new instrument, with fresh answers. The text-blind list now uses two readers
  (Qwen3.6-27B and Claude Opus) instead of four (plan 0141): three answers per reader per item.
  Opus names the wrong bridge on no item, Qwen on 57 of 100; 43 items are on the list (42
  before; 41 of them stay). The logit-lens L63 entry's text-blind part is 1 of 43.
- Fast subset. The cut takes the text-blind items first, so it is cut again as
  `fast-after-wrong-intermediate` (same command and seed): this eval's 50 items are the 43
  text-blind items and 7 of the rest; the other 17 evals' entries are byte-identical.

## 5. Done when

The seven stored runs are re-judged on their stored digests, asked twice to measure how often
two identical asks agree; every verdict that differs from the stored run is listed with its
cause; `ruff` and the full test suite pass.
