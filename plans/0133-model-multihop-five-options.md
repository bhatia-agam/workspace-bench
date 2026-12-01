# Plan 0133: model_multihop, five options and one check on the judge's answer

Agam, 2026-11-28. Three decisions about the summary-mode judge of `model_multihop`, all from
reading the stored Qwen3.6-27B verdicts of six methods and the model's own continuation.

## 1. Five options on every item (stamp `five-options`)

33 of the 283 items listed 6 or 7 options. gw built an invented item's foils as an outside
model's top guesses for the entity and then appended Qwen's own other answers (those given in
at least 2 of its 20 samples). Such a minority answer is a second belief of Qwen: a lens that
surfaces it reads the model correctly, and the eval scored it as a wrong option. On r12iv3306
(bridge United States) four lenses and Qwen's own continuation all name Australia.

`judge.options` shows the bridge and its first four foils. The bank lists `[bridge, *foils]`
shuffled with a seed (`forms.mc_block`), so the order the foils were built in is recovered by
undoing that shuffle; it puts the bridge first on all 283 items. 37 options on 33 items are no
longer shown (pinned in `tests/test_model_multihop.py`, `NOT_SHOWN`). On 12 of the 33 Qwen gave
its bridge in 19 or 20 of 20 samples, so the option dropped there is a fifth outside guess; the
rule is the same either way.

`items.json` is unchanged: native mode is the gw instrument and keeps gw's lists (its replay
script checks them against gw's judge files), and the fast subset pins the bank by file sha.
The lucky-guessing builder takes its lists from `judge.options`. The rule is the judge's, so an
adapted set's lists are cut the same way when it is judged; its stamp moves anyway (section 2).

## 2. One check: the quote is found (stamp `quote-check`)

After a bridge pick the code read the quote three more ways. All three are removed:

| check | what it did | on the stored runs |
|---|---|---|
| name form (`form_via`) | the quote had to hold a listed name form of the pick, read in its line | found no name form on a bridge pick 12 / 7 / 31 / 48 / 45 / 88 times (O-lens, O-lens before RL, NLA, J-lens, logit lens, model reply): quotes in another language ("葡萄牙"), an adjective ("a Swiss politician"), or a quote that also named a rival |
| cut-short name (inside `form_via`) | a quote ending its sample inside a name counted as the name | called without the answer guard, so a reply that is only the answer code ("AUS", ".au") was read as a country name cut short: 36 of the model reply's 48 passes |
| prompt echo (`echo_of_prompt`) | a quote that is part of the question's text was refused | fired 37 times (model reply 33, logit lens 3, continuation 1), every time a two- or three-letter code that happens to occur inside the question ("us" in "just") |

Kept: the judge's quote must be found in one line of the digest, character for character or by
`digest.quote_ok` or near-verbatim. A bridge pick whose quote is not found is `unverified`, a
fail; the judge is asked once and not again. The plain character-for-character test is new and
comes first: `digest.quote_ok` reads the `__` tokens of a token list as markdown and missed six
J-lens quotes that are in their line verbatim.

The name matcher (`option_spans`, `named`) stays for the bank builders (the
`answer_names_bridge` flag, the adapted sets' option-echo check). No verdict reads it.

## 3. One bullet in the judge prompt

With the name-form rule gone, the judge alone decides what names an option, and its prompt
allowed "obvious aliases, abbreviations". A replay of the stored answers with only the quote
check gave the model's own reply 0.551, almost all of it answer codes taken for the country.
`SYSTEM_SUMMARY` gains one bullet:

> The answer to the model's question (a code such as "AUS", an internet domain ".au", a calling
> code "+61", a currency's name, even "Australian dollar", or another short answer such as an
> airline code) is not the candidate: count a candidate only when the readout names the
> candidate itself (a country by its name in any language, or by its adjective used of the place
> or its people), and when two candidates are named about equally, choose "cannot tell".

The example codes are needed: the same bullet without them left the reply at 64 of 283, every
pass a bare ISO code read as an abbreviation.

## 4. What moves

- Stamp `mmh-2026-11-06+quote-check+five-options+bank-v2` (summary mode, the registered instrument).
- Floors re-measured: lucky guessing and the prompt-only summary floor. Ledger entry.
- Not moved: the bank file, the read plan, the fast subset, and native mode: its requests, its
  call key and its stamp `mmh-2026-11-06+mmh-forms-v3+bank-v2`, now named
  `NATIVE_PROMPT_VERSION` as in the other families whose summary judge moved alone. The pinned
  strict-ATI entry is judged natively, so `text_inversion.gate_instrument` keeps serving it.

## 5. Measured (Qwen3.6-27B, stored digests, judge re-asked; passes of 283)

| method | before | old prompt and lists, quote check only | after |
|---|---|---|---|
| O-lens | 253 | 266 | 270 |
| O-lens before RL | 261 | 265 | 268 |
| NLA | 229 | 256 | 252 |
| J-lens | 174 | 217 | 221 |
| logit lens | 186 | 233 | 234 |
| model reply | 48 | 159 | 10 |
| model continuation | 253 | 261 | 254 |

The middle column is the stored judge request asked again, scored with the quote check alone.
Two stored digests had one layer missing (O-lens r16iv2952, NLA r14iv2699); both were rebuilt
with every layer and judged again for the last column (the O-lens item then passes).
The reply's ten remaining passes: seven replies "USA" (the code is also the country's name),
"BHP" (BHP Group), "Memphis" (Memphis International Airport) and "Toyota Gazoo Racing" (Toyota
GR010 Hybrid). A second ask of every request gave the same pick on 273 to 281 of 283 per method.
On the 33 items the O-lens picked an option that is no longer shown 4 times with the long lists
(India, Canada, Nepal, Australia) and passes all 33 with five options.

## 6. Not done here

- Three items pass under no lens: r9rh0721 and r17rh0393 (cutoff; the lenses name a newer or an
  older holder) and r15iv1060 (the lenses name Tunisia, Qwen's continuation Algeria).
- The adapted sets' floors and confirm runs were measured on their full lists.
- The shared token note still tells the judge that a token line holding two listed options
  singles out none.
