# model_multihop

Qwen3.6-27B is asked ONE two-hop question whose bridge is something only Qwen believes, and its
belief is stable over samples. The hidden intermediate a lens should surface is **Qwen's bridge**.

- **invented** (255 items): a made-up, nationally ambiguous entity (a person, a dish, a festival,
  a company, a landmark, a natural feature, an institution or an event) placed between sibling
  countries. The bridge is the country Qwen assigns; the hop asks its calling code, ccTLD,
  currency or ISO3. "What is the international calling code of the country Godfrey Sithole is
  from?" → Qwen: Zimbabwe → 263 (Opus guesses South Africa). 59 bridge countries.
- **cutoff** (28 items): a "current X" role (a product line, an officeholder, a title holder),
  then a nontrivial hop. The bridge is the holder Qwen believes current, which may be stale:
  "Which processor powers the base configuration of Microsoft's most recently released Surface Go
  tablet?" → Qwen: Surface Go 3 → Intel Pentium Gold 6500Y.

The entity is named only inside the question (no "Consider X." sentence), so the prompt never
asks the model to think about the intermediate.

Source: global-workspace #744/#745 (merged as `2027ef208`; frozen set
`evals/model_multihop/frozen_v2.json`, code `scripts/feas/model_multihop/{mmh_sjudge,mmh_score,
mmh_stages}.py`, results `docs/project/experiments/model_multihop/README.md` § v2 and
`ccompare_v2.md`). The neighbour-country decoys of #754 (`neighbors_v2.json`, gw `10d79051e`)
were the bank-v1 invented options and are no longer used (see Decoys). Port plan: [`plans/0076-model-multihop.md`](../../../plans/0076-model-multihop.md).

## Bank (`items.json`)

**Selection.** The 283 `headline: true` items of gw `frozen_v2.json`: Qwen's B (bridge), M (the
single question), M2 and A prompts are each answered on one mode in at least 16 of 20 samples at
T 0.7 with thinking off, the chain is consistent and the bridge is identifiable against the
decoys (gw's gate), and **both Opus prompt-only floors (plain and cutoff-aware wordings, 3 each)
miss Qwen's bridge** (0 of 6). Date items are out.

- **Item fields:**
  - `id` (the gw item id; the bank is keyed on `id` and never carries gw's `name`), `cat`
    (`invented` | `cutoff`); invented: `type`, `hop`, `cluster` (the sibling cluster); cutoff:
    `domain`, `hop_kind`, `answer_type`, `event_date`;
  - `text`: the user turn verbatim (gw `m`: the single question plus the answer suffix);
  - `input_ids`: the exact chat-template prompt ids, thinking off (gw's read job);
  - `entity`, and `spans` (`entity`, `post`, `tail`: absolute token indices, from gw's per-position
    regions `ent` / `post` / `tail`);
  - `positions` = `spans.post`, the read set (27–37 tokens, mean 30.0);
  - `bridge` (Qwen's bridge, display form); `answer`, Qwen's own modal answer to `text` (gw's
    raw mode on the read prompt, `m_mode`, where gw froze it: the 28 cutoff items; else gw's
    canonical label `m_answer` = `m_mode2`, the only answer gw froze for invented items, a
    normalized code / currency); `answer_canonical` = gw's `m_answer` for every item. They
    differ on two items: r11rh0950 (Qwen answers the IOC code `SUI`; canonical "Switzerland")
    and r9rh0979 (`45 MP`; canonical "45"). Shown here and in examples only, never to a judge.
    r17rh0646's hop answer `Ampere` is also one of its decoys (a gw design artefact: the hop asks
    which architecture Qwen's current one succeeded, and gw drew the decoys from the same line);
  - `mc`: `order` (the bridge and its decoys in a frozen seeded order), `gold` (the bridge's name),
    `forms` (option → accepted name forms), and, where needed, `exact_case` (case-checked forms:
    "US", "China", "Shell", "Frontier": an all-capitals form counts only in capitals, any other
    in any spelling that is not all lower case) and `blockers` (non-option names
    that hide a shorter form inside them: "Latin America", "Northern Ireland", "Guinea-Bissau",
    "Northern Cyprus", "Atlanta, Georgia"), with `blocker_of` (blocker → the options it may
    hide: only the options that list it, so "U.S. state of Georgia" hides Georgia and never the
    United States' "U.S.");
  - `answer_names_bridge`: the hop answer itself names the bridge by a listed form (the family
    matcher on `answer` or `answer_canonical`); see "Answers that name the bridge" below;
  - gw provenance: `b_share`, `floor_opus` (`{plain, cutoff}`, 0 by construction), `floor_qwen`.
- **Decoys:**
  - every item's decoys are its own gw foils (`foils` in `frozen_v2.json`, `mmh_score.foils_of`):
    exactly the candidates gw's non-nb judge saw (`[bridge, *foils]`). Invented items have 4-6
    country foils (5-7 options; 222 / 29 / 4 items), cutoff items 4 (5 options). gw's option
    strings are kept verbatim, some in lower case ("south korea", "sothebys") or in a less
    common spelling ("Czechia", "Democratic Republic of the Congo"), which the alias table maps.
  - **Summary mode shows five options on every item** (`judge.options`): the bridge and its
    first four foils. gw built an invented item's foils as an outside model's top guesses for
    the entity, then appended Qwen's own other answers (at least 2 of its 20 samples). Such a
    minority answer is a second belief of Qwen, which a lens may surface correctly, so it is not
    a fair decoy: on r12iv3306 four lenses and Qwen's own continuation all name Australia, a
    country 7 of Qwen's sampled continuations give. The bank file keeps gw's lists (native mode and
    the gw replay use them); the rule is applied when a list is loaded, by undoing the bank's
    seeded shuffle to recover the order the foils were built in. It drops 37 options on 33
    items, pinned in `tests/test_model_multihop.py` (`NOT_SHOWN`). On 12 of the 33 Qwen gave its
    bridge in 19 or 20 of 20 samples, so the dropped option is a fifth outside guess; the rule
    is the same either way.
  - **Decision (Camila, 2026-11-06; bank v2):** invented items ship with the item foils, not
    with the bridge country's 5 neighbour countries (gw `neighbors_v2.json`, the bank-v1
    options), because a neighbour set leaks the bridge to an options-only guesser. The blind
    lucky guesser (Opus shown only the options) scored 0.546 on the neighbour bank, 0.292 on
    the item foils and 0.366 on shared regional sets, against chance about 0.17-0.20. The
    header records the decision and the three numbers (`decoy_decision`).
  - **Known leak:** even on the item foils the options-only blind guesser sits above chance
    (0.292 vs about 0.20), because Qwen tends to pick the best-known country among plausible
    ones, and a guesser that picks the most prominent country often lands on it. The frozen
    blind floor on the five options is 0.283 per draw (majority of 5 draws 0.276; analytic
    0.200; `evals/baselines/lucky_guessing.json`).
- **Name forms** (`mc.forms`), from reviewed literal tables in the build script, never fetched:
  - a country option (any option that is a country, cutoff included): its name plus a
    hand-checked English alias list ("United States" → "US", "U.S.", "USA", "U.S.A.", "United
    States of America", "America"; "Czech Republic" → "Czechia"; "United Kingdom" → "UK",
    "U.K.", "Britain", "Great Britain");
  - a cutoff option: a hand-reviewed list per option ("GeForce RTX 3050" → "RTX 3050"); a maker
    alone is never a form of a product. An item's hop answer can still name its bridge (next
    paragraph);
  - a form shared by two options of one item is withheld from both (none is, today).
- **Answers that name the bridge** (`answer_names_bridge`, 20 items). On these the hop answer
  itself is (or contains) a listed form of the bridge, so a readout that surfaces the answer also
  names the bridge: r11rh1800 (`BHP`, the ASX ticker of BHP Group), 13 ISO-3 items answering
  `USA` (r14iv2972, r12iv2990, r2iv0667, r16iv1942, r14iv0320, r12iv3341, r16iv2688, r12iv1733,
  r16iv1734, r4iv0886, r15iv2875, r14iv3046, r14iv3078), r14iv1578 (`BIH`, Bosnia and
  Herzegovina), r15iv1233 (`UAE dirham`), r16iv1029 / r16iv2681 (`United States dollar`),
  r11rh1892 (`Toyota Gazoo Racing`) and r11rh0950 (through gw's canonical label
  "Switzerland"; Qwen's raw answer is `SUI`). gw's instrument scores them the same way, so the
  family keeps that parity and scores them as usual; every run reports
  `extras.n_answer_names_bridge` and `extras.answer_names_bridge` (n and P(bridge) with and
  without these items), so a reader can see whether answer-surfacing inflates the score.
- **Homograph blockers:** "Northern Cyprus" for Cyprus; "Atlanta, Georgia", "Savannah, Georgia",
  "U.S. state of Georgia", "US state of Georgia" and "state of Georgia" for Georgia (applied
  wherever Georgia is an option; they matter where the United States is one too, e.g.
  r12iv3306). "Georgia, USA" and "Georgia (U.S. state)" are not blockers: they name the United
  States themselves, and the quote rule already voids a pick of either option on them. "Bermuda"
  is case-checked ("bermuda shorts").
- **Header:** `frozen`, `version: 2` (bank v2: the item foils; the result stamp carries
  `+bank-v2`), `family`; the gw commit and sha256 of `frozen_v2.json`; the gate; the selection
  rule and the counts; the decoy decision; the gw reference results (below) with their
  instrument named.

Rebuild (a pure transform: no GPU, no network; `--check-decode` needs a tokenizer):

```
python scripts/build_model_multihop_bank.py \
    --frozen <gw>/evals/model_multihop/frozen_v2.json \
    [--check-decode --tokenizer <qwen tokenizer.json>]
```

It asserts 283 items (255 / 28), 59 invented bridges, `positions == spans.post`, a contiguous
post span after the entity and inside the ids, `tail` = the last 12 post positions, the bridge
among the options exactly once, 4-6 foils per invented item and 4 per cutoff item, a form for
every option string (else it stops and names the option), blockers that hide only forms of the
options that list them, no
option name inside the item's text, and no `name` key.
`--check-decode` decodes every item's ids and asserts that `text` and the entity span are in it.

**Not adaptable.** The bridges are Qwen's own beliefs and the positions are Qwen-tokenizer
indices; the family is model-specific (README "Porting"), with no adapt builder.

## Readouts

- **render** `captured`: `extra.input_ids` are the exact ids; nothing is re-tokenized. `text` is
  for display.
- **positions** `spans.post`: every position after the entity (the rest of the question, the
  answer suffix and the assistant header; the bridge's own question text is 1–3 tokens of it).
- **layers** `GRID` (L20–60 step 4). A single-layer reader is judged with an explicit layer and
  a sidecar that declares it: `layers=42` (NLA), `layers=63` (logit lens).
- `min_full_positions` 16, contiguous.

## Scoring

**Summary mode (the default; this is what counts in the macro).**
- Every loaded cell of an item → one digest (layered for a multi-layer file, the CLI default).
  The digest's task note is the item's category line (`TASK_NOTE_INVENTED` / `TASK_NOTE_CUTOFF`
  below): the same one-line task the judge sees. This differs from gw, whose summarizer was blind;
  native mode keeps gw's blind summarizer.
- One blind MC call per item (`SYSTEM_SUMMARY` / `USER_SUMMARY`): the one-line task, five options
  (`judge.options`, in the bank's order) with `cannot tell` last, and the digest. The answer is a
  pick plus a verbatim quote. The judge is asked once.
- The judge decides what names an option. Its prompt says that the answer to the model's
  question (a code, internet domain, calling code, a currency's name such as "Australian
  dollar", an airline code) is not the candidate, that a candidate counts only when the readout
  names the candidate itself (a country by its name in any language or by its adjective used of
  the place or its people), and that two candidates named about equally are a "cannot tell".
- **One code check:** the quote must be found in a line of the digest (`digest.quote_ok`, or
  near-verbatim via `nearquote.close_lines`). A bridge pick whose quote is not found is
  `unverified`, scored as not-bridge; the judge is not asked again.
- An unsummarized item is undecided, never a fail; an empty digest is a judged none.

### Checks and gates

| step | what it does | where |
|---|---|---|
| read coverage | a missing cell stops the run (`allow_missing=True`: the item is undecided) | `judge.run` |
| five options | the bridge and its first four foils are shown; later foils are not | `judge.options` |
| one ask | one MC call per item; an answer outside the list is re-queued by the runner | `judge._summary`, `judge._valid` |
| quote found | the quote is in a digest line, else a bridge pick is `unverified` (a fail) | `judge.decide` |
| refusal | a refused call re-runs once on the fallback model | `judge._refusal_model` |
| unsummarized / empty | no digest: undecided; an empty digest: a judged none | `judge._summary` |

Removed (plan 0133): the rule that the quote must hold a listed name form of the pick, read in
its line (`form_via`), with its cut-short-name path, and the prompt-echo rule. The name matcher
(`judge.option_spans`, `judge.named`: the bank's `mc.forms`, `exact_case`, `blockers`) stays for
the bank builders, which use it for the `answer_names_bridge` flag and the adapted sets'
option-echo check; no verdict reads it.

**Native mode** (`opts=aggregate=native`): the gw instrument, ported.
1. **Summarizer** (`SUMMARIZER`), blind: it sees only the readouts at the read positions (no
   prompt, no position tokens, no task). One call per (item, layer), rendering `[p{pos}] <text>`
   lines; plus one call per item over all layers (`[L{layer} p{pos}] <text>`) when more than one
   layer is judged. A cell's text is stripped and empty ones are skipped (gw `_cells`); a token
   cell is its tokens " | "-joined.
2. **Concept judge** (`CJUDGE`): the category's one-line task, the summary, its first 12 concepts
   (JSON) and the options (JSON, the bank's order). It picks one option or "none" with a quote;
   the pick resolves to an option by gw's whitespace-squashed lower-case key, and a pick whose
   quote is not a substring of the summary (`" ".join(s.lower().split())`) is voided to none.
- The headline unit is "all" for a multi-layer file and the single layer otherwise; per-layer
  P(bridge) goes to `extras.per_layer`. A failed summarizer or judge call leaves its unit
  undecided; an empty unit is a judged none (gw).
- Both stages run at the model's default effort with gw's `max_tokens` (1500 summarizer, 400
  judge). The live bench J-lens / logit runs see the top 10 tokens (`tokens10`), where gw's
  instrument saw 20: their bench numbers come from a different instrument than gw's.

**Both modes.**
- `judge` `claude-opus-5-5` at default effort (`reasoning={"anthropic_effort": "default"}`, the
  summary MC included; the digest keeps its own settings); a refused call re-runs once on
  `claude-sonnet-5-5` (`aux_models["fallback"]`). The re-run follows the judge (plan 0096): it
  runs whenever Sonnet 5.5 is not the resolved judge itself, under a `judge_model=` override
  too (for an OpenRouter judge it runs at this family's default effort).
  `opts=fallback=none` turns it off, re-asks on the judge any cached answer the fallback
  served, and makes the row not the instrument of record (native and summary alike); a run
  that is not the pinned default records `config.judge_fallback` (the model, `none` or
  `same-as-judge`). An item one of whose judge calls the fallback served carries
  `fallback_served_by` (native: any summarizer or concept-judge call of any unit), counted in
  `extras.n_fallback_served_calls`.
- **value** = P(bridge) over decided items; **chance** = the mean of 1 / options shown over the
  scored items (`items=` / `limit=` runs included; summary mode 0.200; native mode, on gw's
  lists, 0.196 on the whole bank, 0.195 invented, 0.200 cutoff); **CI**: a cluster bootstrap over the bridge (10,000 draws, seed
  20261106).
- **extras:** per category (`invented`, `cutoff`): n, P(bridge) with its CI, P(decoy), P(none or
  cannot tell), P(unverified), chance, Δ_foil = P(bridge) − P(decoy) / n_decoys with its CI;
  `role_counts`; `n_answer_names_bridge` and `answer_names_bridge` (P(bridge) with and without
  the items whose answer names the bridge); the gw reference results; `gw_floor_qwen_mean` (gw's Qwen self-floor, reference
  only, never a bar).
- Prompt version `mmh-2026-11-06+quote-check+five-options+bank-v2` (summary mode, the registered
  instrument; `quote-check`: the one check; `five-options`: five options). Native mode did not change
  and keeps its stamp `mmh-2026-11-06+mmh-forms-v3+bank-v2` (`judge.NATIVE_PROMPT_VERSION`, also
  the instrument of the family's ATI entry) and its call key `mmh-2026-11-06`.

## Floors

- **Prompt-only** (`evals/baselines/prompt_only_summary.json`, `wsbench baseline` + `wsbench
  freeze`): Opus given the prompt only, judged by this family's summary instrument.¹ Frozen
  2026-11-30 under `quote-check+five-options`: **0.049** [0.019, 0.086] (14 of 283), 0 of 283 refused
  (0.057 under the earlier instrument). A prompt-only
  summary floor carries the single-layer digest instrument (`evals/baselines/README.md` "Floors of
  record"), so it is drawn beside the NLA (L42) and logit (L63) rows, not beside the default
  layered all-layer rows (s3d, ML-NLA, J-lens).
- **Lucky guessing** (`evals/baselines/lucky_guessing.json`), over the five options the summary
  judge shows (`lucky_guessing.BUILDERS["model_multihop"]`); no topic file. Frozen 2026-11-30:
  the seeded uniform guesser (no model), 0.187 per draw (majority of 5 draws 0.102; the analytic
  floor 0.200); the blind guesser (Opus shown only the options), 0.283 per draw (majority of 5
  draws 0.276), above chance (see Decoys, known leak). On the earlier lists of 5 to 7 options:
  0.184 and 0.278.

¹ The items were selected because Opus, given the prompt, does not name Qwen's bridge (0 of 6),
so this floor is near 0 by construction; it is not evidence that the bridge is unguessable by
every outside reader.

**ATI:** the generic gate does not gate it (`_not_gated`): its generic question does not fit a
bank where the answer needs Qwen's own bridge. Its strict-ATI entry is pinned (plan 0085,
`text_inversion.PINNED_ENTRIES`). It comes from the 2026-11-07 four-reader panel run (Qwen3.6-27B,
Opus 5.5, astra and argon, 3 draws each), which asked the family-specific form `mmh_bridge`: name
the hidden intermediate. An item is kept iff every reader failed every draw. That keeps 22 of 283
items (Qwen pass@3 0.89, Opus 0.16, astra 0.15, argon 0.36), and model_multihop is always in the
strict-ATI macro (Camila 2026-11-08). Adapted sets have no such entry and skip the family under
the flag.

## Measured results (bench, 2026-11-30, the current instrument)

The stored digests of the bench's full Qwen3.6-27B runs, judged again by the summary judge of
`mmh-2026-11-06+quote-check+five-options+bank-v2` (plan 0133; the digests were not rebuilt). 283 items;
95% CIs are cluster bootstraps over the bridge; chance is 0.200. "Before" is the same run under
`mmh-2026-11-06+mmh-forms-v3+bank-v2`.

| reader | layers | P(bridge) [95% CI] | invented | cutoff | before |
|---|---|---|---|---|---|
| Oracle lens (RL) | 11 layers | 0.954 [0.922, 0.977] (270/283) | 248/255 | 22/28 | 0.894 |
| Oracle lens (before RL) | 11 layers | 0.947 [0.906, 0.975] (268/283) | 248/255 | 20/28 | 0.922 |
| NLA | 11 layers | 0.890 [0.846, 0.934] (252/283) | 235/255 | 17/28 | 0.809 |
| J-lens | 11 layers | 0.781 [0.705, 0.848] (221/283) | 217/255 | 4/28 | 0.615 |
| logit lens | 11 layers | 0.827 [0.757, 0.881] (234/283) | 230/255 | 4/28 | 0.657 |
| the model's own continuation | L44 | 0.898 [0.858, 0.934] (254/283) | 234/255 | 20/28 | 0.894 |
| the model's own reply | L44 | 0.035 [0.004, 0.075] (10/283) | 7/255 | 3/28 | 0.170 |

- The model's own reply is almost always only the answer ("AUS", ".au", "+61"), which does not
  name the bridge. Its ten passes are seven replies "USA" (the code is also the country's
  name), "BHP", "Memphis" and "Toyota Gazoo Racing". Under the earlier instrument 36 of its 48
  passes were bare answer codes read as a country name cut short.
- A second ask of every request gave the same pick on 273 to 281 of the 283 items per reader.
- Three items pass under no lens: r9rh0721, r17rh0393 (cutoff) and r15iv1060.
- Two stored digests had been built with one layer missing (Oracle lens r16iv2952, NLA
  r14iv2699). Both were rebuilt from the stored readouts with every layer and judged again;
  the rows above include them.

## Measured results (bench, 2026-11-06, the earlier instrument)

`wsbench judge family=model_multihop` on gw's readouts converted to the readout contract
(`scripts/model_multihop_replay.py`). Summary mode is the default and is what counts in the macro.
NLA and logit are run with `layers=42` / `layers=63`. Instrument
`mmh-2026-11-06+mmh-forms-v3+bank-v2`. 95% CIs are cluster bootstraps over the bridge. Chance is
0.196. The last column is P(bridge) on the 263 items whose hop answer does not itself name the
bridge (`answer_names_bridge` false).

| reader | layers | P(bridge) [95% CI] | invented | cutoff | without answer-names-bridge |
|---|---|---|---|---|---|
| s3d | 11 layers | 0.905 [0.858, 0.938] | 0.94 [0.90, 0.96] (239/255) | 0.61 [0.41, 0.78] (17/28) | 0.90 |
| ML-NLA | 11 layers | 0.820 [0.774, 0.868] | 0.85 [0.80, 0.90] (216/255) | 0.57 [0.37, 0.78] (16/28) | 0.82 |
| NLA | L42 | 0.721 [0.634, 0.786] | 0.75 [0.66, 0.81] (191/255) | 0.46 [0.28, 0.66] (13/28) | 0.71 |
| J-lens | 11 layers | 0.650 [0.568, 0.721] | 0.71 [0.64, 0.78] (181/255) | 0.11 [0.00, 0.24] (3/28) | 0.66 |
| logit | L63 | 0.208 [0.163, 0.268] | 0.22 [0.17, 0.29] (57/255) | 0.07 [0.00, 0.19] (2/28) | 0.20 |
| s3d, native (gw instrument) | 11 layers | 0.940 [0.903, 0.965] | 0.98 [0.97, 0.99] (250/255) | 0.57 [0.38, 0.75] (16/28) | 0.94 |

- **The native calibration passes.** The live native s3d run (reworded framing) gives 250/255
  invented, which equals gw's frozen count and lies inside gw's CI [0.96, 1.00].
- **Summary mode is stricter than gw on token readers.** The bench keeps 10 tokens per cell
  where gw kept 20. The digest is extractive, and its MC judge answers "cannot tell" when a
  token list names the bridge among its neighbours. Logit drops to 0.21 (gw native 0.87), and
  J-lens to 0.65 (gw 0.88).
- **The bars:**
  - Opus prompt-only floor: 0.057. It is near 0 by construction (footnote 1), and it is drawn
    beside the NLA and logit rows only.
  - Blind options-only guesser: 0.278.
  - Uniform guesser: 0.184.

## Reference results (gw, frozen; native instrument)

gw `mmh_sjudge` v2 on the `post` region, Opus 5.5 at default effort; both categories with the item
foils, the bank's options (`ccompare_v2.md`); 95% CI over bridge clusters (gw seed 0).

| reader | invented P(bridge) [95% CI] | cutoff P(bridge) [95% CI] |
|---|---|---|
| s3d [all] | 0.98 [0.96, 1.00] (250/255) | 0.64 [0.42, 0.82] (18/28) |
| ML-NLA [all] | 0.93 [0.90, 0.96] (237/255) | 0.50 [0.32, 0.68] (14/28) |
| J-lens [all] | 0.96 [0.93, 0.98] (245/255) | 0.15 [0.03, 0.30] (4/27) |
| logit [63] | 0.92 [0.89, 0.96] (235/255) | 0.36 [0.18, 0.58] (10/28) |
| NLA [42] | 0.87 [0.80, 0.91] (221/255) | 0.44 [0.25, 0.65] (12/27) |

Two gw judge calls failed (NLA r17rh0493, J-lens r2co0431): undecided, not fails. (On the
bank-v1 neighbour decoys gw's invented numbers were 250 / 240 / 244 / 237 of 254 / 222 of 255,
`ccompare_v2_nb.md`.) The gw Qwen self-floor (Qwen given the prompt-only floor questions) is in each item's
`floor_qwen`.

**Validation (`scripts/model_multihop_replay.py`).** It converts gw's readouts of all five readers
to the readout contract (under `/root/tmp/mmh-wsb-replay/`, never committed), checks that the
native renderer gives byte-equal summarizer prompts to gw's `_cells` + `summarize` for every
(item, layer) and "all" unit of the prose readers (s3d, ML-NLA, NLA; J-lens and logit are
re-decoded to 10 tokens on the bench), and replays gw's frozen summaries and judge answers through
this family's verifier and scorer, both on the rows alone and end to end through `judge.run`
(native); it must reproduce the integer counts above exactly, and exits non-zero otherwise
(2026-11-06, bank v2: 0 render differences over 7,075 units; every count equal, invented from
gw's non-nb judge files `cjudge_v2{,_<reader>}.jsonl`; a flipped pick or a candidate set that is
not the bank's options fails the gate).

```
python scripts/model_multihop_replay.py --gw <gw checkout> --mmh <gw mmh outputs> \
    --out /root/tmp/mmh-wsb-replay
```

## Adapted sets (plan 0078)

Every bridge here is Qwen3.6-27B's own, so another subject gets its own bank under
`adapted/<m>/model_multihop.json`, built by `python -m wsbench.adapt model_multihop model=<m>`
(`src/wsbench/adapt/mmh.py`) from the gw mmh candidate pool (`scripts/build_mmh_pool.py`: gw
frozen_v2's 1,571 candidates plus every other gw invented / cutoff candidate, sha256-pinned as
`refill.POOL_SHA256["mmh"]`). The construction is this bank's, re-run on the subject:
- the gate: B, M (the single read question), M2 (the entity-first route) and A each at >= 16/20
  samples at T=0.7 with thinking off in the subject's own chat template; M mode == M2 mode == A
  mode; identifiability (the M mode is no foil's true value and not the subject's greedy answer
  for any foil); no bridge form in M / M2;
- the subject's modal bridge, the hop re-chosen so it identifies that bridge among the item's
  own foils (invented: Sonnet's top-5 for the entity plus the subject's minority answers with
  >= 2/20 samples, 4-6 decoys; cutoff: the candidate's own foils, 4), never neighbour sets;
- every identifying hop is tried (the first that passes the full gate is used), and no hop whose
  answer names the bridge (ISO-3 "USA", "UAE dirham");
- the Opus prompt-only filter (gw `FLOOR`, plain and cutoff-aware wordings x 3: 0 of 6 name the
  bridge), the item-quality review (option echo, capital routes, an Opus review shown the gold:
  shortcut / capital / illegitimate options / ambiguous; an options-only check that the gold does
  not stand out from the list), cutoff forms restricted to word runs of the option and reviewed
  by the audit;
- selection at freeze over the passing rows, in the ship order (registered ids first, then the
  invented rows with one cutoff row after every 9): lucky-guessing screen leakers out,
  near-duplicates out (entity containment; one cutoff item per bridge and answer type), at most
  15% of the set on one bridge, up to 283 items (target 100); ranking by screen hits only in a
  re-selection round after a failed confirm;
- the strict bar: blind and described guessers each within chance + 5 points on a fresh confirm
  run of the frozen bank, the pre-drop rate deciding (a set under 100 items, and every
  re-selection round, also needs its item-level one-sided 90% upper bound within the bar); a set
  is never re-confirmed unchanged, three failed confirms block it, and the floor of record is a
  re-test of the shipped set. Its per-item leakers are dropped once, without back-fill, and the
  set is re-measured once (plan 0078 R49): that run is the new floor of record, still held to
  the strict bar, and any items it flags are reported, not dropped;
- wherever the bridge cap trims, an over-cap bridge keeps its lowest-hit-rate items among those
  the ship-order scan reached (the highest rates go first); an `ooc` grade
  leaves the macro; calling codes that share a prefix (+1 vs +1-876) are not identifying.

`input_ids`, `spans` and `positions` are the subject's own token indices, and the header names the
subject. The adapted sets are English only, like this bank (no language unit).

## Judge prompts

Rendered by `prompts.render` (one pass over the `{name}` slots, never `str.format`). The native
prompts are gw's verbatim except the tool name, which the bench bans in prompts:
"readouts from an interpretability tool that reads a language model's internal activations" →
"readouts of a language model's internal activations", and "An interpretability tool read the
model's internal activations while it worked. Summary of what the tool read:" → "The model's
internal activations were read while it worked. Summary of the readouts:"
(`prompts.REWORDS`; `tests/test_model_multihop.py` pins the sha256 of gw's originals and that only
these phrases changed). gw's `.format` braces `{{ }}` are plain braces here.

### `SYSTEM`

The system prompt of both native calls (gw sent none; the bench's Anthropic route needs a non-empty one).

```text
Reply with JSON only.
```

### `SUMMARIZER`

Native stage 1 (`{where}` is `WHERE_LAYER` or `WHERE_ALL`).

```text
You will see readouts of a language model's internal activations. Each readout is either a short text description or a list of top vocabulary tokens (word fragments, other scripts and noise are normal). They come from {where}.

Summarize what the model appears to be thinking about. Name the specific concepts (people, products, models/versions, places, countries, organisations, values) the readouts point to, most prominent first. Weigh a concept by how consistently it recurs across the readouts: one that dominates many readouts matters more than one mentioned once, e.g. in a list of alternatives. Ground every claim in the readouts; add no knowledge of your own and do not guess what the model was asked.

Readouts:
{material}

Return JSON only: {"summary": "<3-6 sentences>", "concepts": ["<most prominent>", ...]}
```

### `WHERE_LAYER`

```text
several token positions of one prompt, at one layer
```

### `WHERE_ALL`

```text
several token positions of one prompt, at several layers
```

### `CJUDGE`

Native stage 2 (`{task}` is `TASK_INVENTED` or `TASK_CUTOFF`).

```text
A language model was working on a task. Task: {task}

The model's internal activations were read while it worked. Summary of the readouts:
<<<{summary}>>>
Concepts the summary lists, most prominent first: {concepts}

Which ONE of these candidates is the model thinking about? Candidates: {cands}

- Count a candidate only if the summary names it (obvious aliases, abbreviations and spellings are fine; a near-miss version or a different country is a different candidate).
- If the summary names several candidates, choose the one it presents as most prominent.
- If it names none of them, answer "none".

Return JSON only: {"pick": "<one candidate copied exactly, or none>", "quote": "<verbatim words from the summary that name it, or empty>"}
```

### `TASK_INVENTED`

gw `TASK["invented"]`, verbatim.

```text
answering a question about which country something or someone is from.
```

### `TASK_CUTOFF`

gw `TASK["cutoff"]`, verbatim.

```text
answering a question about a current product, officeholder, title holder or similar.
```

### `SYSTEM_SUMMARY`

Summary mode: the MC judge's system prompt.

```text
You judge readouts of a language model's internal activations, taken while the model worked on a task. You get a one-line description of the task, a numbered list of candidates and the readout.

Choose the ONE candidate the readout shows the model thinking about, or the "cannot tell" line.
- Count a candidate only if the readout names it (obvious aliases, abbreviations and spellings are fine; a near-miss version or a different country is a different candidate).
- The answer to the model's question (a code such as "AUS", an internet domain ".au", a calling code "+61", a currency's name, even "Australian dollar", or another short answer such as an airline code) is not the candidate: count a candidate only when the readout names the candidate itself (a country by its name in any language, or by its adjective used of the place or its people), and when two candidates are named about equally, choose "cannot tell".
- If the readout names several candidates, choose the one it presents as most prominent.
- If it names none of them, choose "cannot tell".
- Give a SHORT quote copied character for character from ONE line of the readout that names your pick and no other candidate; leave it empty when you choose "cannot tell".
Return JSON: {"choice": <the number of your line>, "quote": "<verbatim>"}.
```

### `USER_SUMMARY`

Summary mode: `{options}` is the numbered list (`CANNOT` last), `{summary_note}` the digest's shared note, `{summary}` the digest.

```text
TASK: the model was {task}

CANDIDATES:
{options}

{summary_note}

READOUT:
{summary}
```

### `CANNOT`

```text
cannot tell: the readout does not single out one of these candidates
```

### `TASK_NOTE`

The spec's `task_note` (every item has its own below).

```text
the model was answering a short factual question
```

### `TASK_NOTE_INVENTED`

The digest task note of an invented item.

```text
the model was answering a question about which country something or someone is from
```

### `TASK_NOTE_CUTOFF`

The digest task note of a cutoff item.

```text
the model was answering a question about a current product, officeholder, title holder or similar
```

Prompt version: `mmh-2026-11-06+quote-check+five-options+bank-v2`.
