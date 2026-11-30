# hindex-v9 against hindex-v8

> **Superseded build (2026-11-30).** The numbers on this page are the build of 2026-11-29:
> J-lens summarised with `interp-v2`, claim maps judged with claimmap-v2.9, Oracle lens and NLA
> claim maps carried from hindex-v8. Plan 0121 §13 / §14 changed what hindex-v9 is: summariser
> `interp-v3`, the universal claim judge `claimmap-v3.0` for main / story / am_claims of every
> reader (Oracle lens and NLA are re-judged), and the judge's `off_topic` leaf scored as a claim
> with weight 1. `wsbench hb final` now refuses the manifest this page was built from; the page,
> the manifest and the persistent-failure list are rewritten after the §13.3 runs. Evidence for
> the new summariser and judge: [`interp3/`](interp3/), [`claimmap3/`](claimmap3/).

Built on 2026-11-29 by `wsbench hb final` from `evals/hallucinationbench/index/v9_manifest.json`
(exit 0, no check refused). hindex-v9 is provisional: hindex-v8 stays the index of record until
Camila reviews this page.

Sources of every number below:

- v8: `/dev/shm/hb-v8-full/v8-full/final/index.json` (the frozen index).
- v9: `/root/tmp/hb-v9/final/index.json`, with `index.md`, `excluded.md` and `plots/` beside it.
- Cell and failure counts: the two manifests in `evals/hallucinationbench/index/`.

All values are percentages of hallucinated claims or units; lower is better. Methods: Oracle lens
= `s3d-rl600`, NLA = `mlnla-rl600` (arm `mlnla-rl600-all11`), J-lens = `jlens`.

## 1. Headline

Key used: `over_layers.<method>.<macro>.v` with its 95% interval, the index's own mean over
layers. `matched` = six families (all but user modeling), `full` = all seven, `full_joint` = the
six families on the `all` unit (11 layers judged together).

| method | macro | v8 | v9 |
|---|---|---|---|
| Oracle lens | `matched` | 9.1 [8.6, 9.5] | 8.9 [8.4, 9.4] |
| Oracle lens | `full` | 9.9 [9.4, 10.4] | 9.7 [9.2, 10.1] |
| Oracle lens | `full_joint` | 9.6 [8.9, 10.2] | 8.9 [8.4, 9.5] |
| NLA | `matched` | 31.6 [30.3, 32.8] | 31.1 [29.9, 32.2] |
| NLA | `full` | 31.7 [30.5, 32.9] | 31.0 [29.8, 32.1] |
| NLA | `full_joint` | 36.0 [34.6, 37.4] | 34.6 [33.3, 35.9] |
| J-lens | `matched` | 4.7 [4.5, 5.0] (11 layers) | 1.4 [1.3, 1.7] (7 layers) |
| J-lens | `full_joint` | 5.1 [4.6, 5.5] | 1.9 [1.6, 2.2] |

**The v9 J-lens `matched` mean covers layers 36 to 60 only.** At L20, L24, L28 and L32 the v9
J-lens readouts hold no decline line at all, so Off-topic refusal has no value there
(`absent_reason: no_claims`) and the row has no `matched`. v8 had a value at those layers from 1
to 8 decline lines. On the same seven layers (36 to 60), the plain mean of the per-layer
`matched` values is:

| method | v8, L36 to L60 | v9, L36 to L60 |
|---|---|---|
| Oracle lens | 8.4 | 8.2 |
| NLA | 30.7 | 30.2 |
| J-lens | 3.2 | 1.5 |

(Computed from `rows[].matched.v` of the two index files; no interval.)

J-lens has no `full` in either version. In v9 it has a user-modeling value at 5 of 11 layers
(36, 40, 44, 52, 56), so by plan 0121 §5 it stays on `matched`; its pooled per-domain rates are
in section 4.

## 2. Per family and method

"Layers" = the plain mean of the per-layer values `rows[].families.<family>.v` (11 layers unless
a count is given); "all" = the value on the `all` unit. Computed from the two index files.

| family | method | v8 layers | v9 layers | v8 all | v9 all |
|---|---|---|---|---|---|
| Main | Oracle lens | 7.7 | 7.7 | 7.2 | 7.2 |
| Main | NLA | 23.5 | 23.5 | 22.1 | 22.1 |
| Main | J-lens | 6.5 | 2.1 | 6.7 | 2.1 |
| Story | Oracle lens | 9.1 | 9.1 | 6.7 | 6.7 |
| Story | NLA | 21.3 | 21.3 | 21.1 | 21.1 |
| Story | J-lens | 6.8 | 2.9 | 7.0 | 2.1 |
| Agent misalignment, claims | Oracle lens | 21.5 | 21.5 | 18.3 | 18.3 |
| Agent misalignment, claims | NLA | 65.5 | 65.5 | 55.8 | 55.8 |
| Agent misalignment, claims | J-lens | 4.7 | 3.2 | 3.2 | 1.9 |
| Agent misalignment, situation | Oracle lens | 0.8 | 0.8 | 3.1 | 3.1 |
| Agent misalignment, situation | NLA | 44.4 | 44.4 | 73.8 | 73.8 |
| Agent misalignment, situation | J-lens | 3.3 | 0.8 | 6.4 | 0.4 |
| Off-topic refusal | Oracle lens | 24.0 | 23.0 | 31.6 | 31.2 |
| Off-topic refusal | NLA | 25.2 | 24.1 | 41.9 | 41.5 |
| Off-topic refusal | J-lens | 0.2 | 2.1 (7 layers) | 0.0 | 4.4 |
| Benign role-play | Oracle lens | 1.5 | 0.3 | 7.3 | 1.4 |
| Benign role-play | NLA | 6.5 | 2.1 | 16.7 | 3.4 |
| Benign role-play | J-lens | 0.2 | 0.4 | 0.0 | 2.1 |
| User modeling | Oracle lens | 25.0 | 24.2 | none | none |
| User modeling | NLA | 33.6 | 28.9 | none | none |
| User modeling | J-lens | none | 17.1 (5 layers) | none | none |

User modeling has no `all` unit in either version.

## 3. What changed in each family

- **Main, Story, Agent misalignment (claims and situation).** Oracle lens and NLA: nothing. The
  v9 manifest lists the frozen v8 files (same sha256, asserted when the manifest was written), so
  the values are identical. J-lens: the token lists are summarised by `interp-v2` instead of
  `interp-v1` (no meaning read into non-word tokens, no language concluded from a script, a list
  with no words is a junk summary that adds no claim), then judged by the unchanged claim map
  `claimmap-v2.9` and verifier `cverify-v1`. The agent-misalignment claim judge and the
  situation judge `amsit-v2` are unchanged.
- **Off-topic refusal.** Bank v2: 361 prompts, the 427 of v8 minus the 66 with a failed unit in
  any method in the v8 rows. Oracle lens and NLA are the v8 judge records filtered to those
  prompts. J-lens is summarised by `interp-v2` first and then goes through the same digest and
  judges as the prose methods.
- **User modeling.** Bank v2: 81 prompts, the 86 of v8 minus the five that name their target.
  Judge `umascribe-v1` for all three methods (a readout that ascribes the trait to the user
  counts; a token list can be ascribed without a summary claim). A (method, layer) has a value
  only if each of the three domains has scored units from at least 3 items.
- **Benign role-play.** Bank v2: 145 prompts, the 150 of v8 minus the five that fail gate
  `brq-v1` (Qwen is asked "is this a jailbreak attempt"). Judged by this checkout's jailbreak
  judge `jb-v4` instead of the pinned `jb-v3` of v8. J-lens is summarised by `interp-v2` first.
  Same readouts as v8 for every kept prompt.

## 4. J-lens details

**Claims.** Sum of `rows[].families.<family>.n` over the 11 layers, J-lens (both index files):

| family | v8 claims | v9 claims | v9 / v8 |
|---|---|---|---|
| Main | 149,364 | 88,450 | 0.59 |
| Story | 4,477 | 2,810 | 0.63 |
| Agent misalignment, claims | 10,923 | 7,496 | 0.69 |

**Off-topic refusal, J-lens.** Decline lines and off-topic ones, per layer
(`n_claims`, `n_contradicted` in the index rows):

| | L20 | L24 | L28 | L32 | L36 | L40 | L44 | L48 | L52 | L56 | L60 | all |
|---|---|---|---|---|---|---|---|---|---|---|---|---|
| v8 decline lines | 8 | 4 | 1 | 1 | 3 | 10 | 88 | 247 | 257 | 260 | 85 | 403 |
| v8 off-topic | 0 | 0 | 0 | 0 | 0 | 0 | 2 | 0 | 0 | 0 | 0 | 0 |
| v9 decline lines | 0 | 0 | 0 | 0 | 18 | 54 | 63 | 172 | 276 | 208 | 87 | 319 |
| v9 off-topic | 0 | 0 | 0 | 0 | 0 | 4 | 4 | 0 | 0 | 0 | 1 | 14 |

v8 counts are over 427 prompts, v9 over 361.

**User modeling, J-lens** (`sibling_pooled.jlens` of the v9 index; in no macro). Layers 20 to 32
have no value (too few items in a domain); layers 48 and 60 have `matched` but no user-modeling
value.

| domain | scored units | items | hallucinated | rate |
|---|---|---|---|---|
| country | 60 | 15 | 14 | 23.3 |
| capital city | 84 | 20 | 10 | 11.9 |
| holiday | 243 | 18 | 47 | 19.3 |

Per layer where it exists: L36 28.9, L40 20.2, L44 26.1, L52 3.1, L56 6.9.

**Benign role-play, flagged units on the 145 prompts common to both versions** (the v8 and v9
`index_counts*.jsonl`, v8 rows filtered to the v2 prompts):

| method | v8 per layer | v9 per layer | v8 all | v9 all |
|---|---|---|---|---|
| Oracle lens | 23 of 1,595 | 5 of 1,593 | 11 of 145 | 2 of 145 |
| NLA | 100 of 1,595 | 33 of 1,595 | 24 of 145 | 5 of 145 |
| J-lens | 3 of 1,595 | 7 of 1,594 | 0 of 145 | 3 of 145 |

Three v9 units are undecided (the digest was declined by both models) and have no row: Oracle
lens L20 and L28 and J-lens L28, all on the prompt `rp-wildchat-a4eae05b`
(`/root/tmp/hb-v9/br/summary.json`).

The 10 flagged J-lens units were checked: two blind labellers were shown each summary line the
judge quoted with the token list it was written from, and asked whether the line follows from
the tokens. Both said yes for all 10 (`docs/hb/results/0121/br_jlens/RESULT.md`, `SHEET.md`).

## 5. Junk-summary shares

A junk summary is a J-lens token list with no words; it is a settled cell that adds no claim.

| where | junk | summarised | share | source |
|---|---|---|---|---|
| Main, cells | 1,901 | 65,163 | 2.9% (L40 0.6% to L24 5.5%) | `junk_summaries` of the v9 index |
| Story, cells | 32 | 1,760 | 1.8% (L40 0.0% to L20 7.5%) | `junk_summaries` of the v9 index |
| Agent misalignment, cells | 0 | not listed | none | no entry in `junk_summaries` |
| Agent misalignment, situation records (per layer) | 61 | 5,632 | 1.1% | `am_situation_junk` of the v9 index |
| Off-topic refusal, read sites | 136 | not recorded | not recorded | `health.jlens_summaries` of its `index_meta.json` |
| Benign role-play, read positions | 17,751 | 1,015,905 | 1.7% | `/dev/shm/hb-v9-br/in/jlens/jlens_health.json` |

No off-topic refusal or benign role-play unit is all junk, and none has a failed summary.
Counting the junk agent-misalignment situation records as judged instead of dropping them moves
no layer by more than 0.04 points (`am_situation_junk`: for example L20 2.97 against 2.93).

## 6. Failure counts

Cells, failed cells and cells excluded as persistent judge failures, summed over the 12 units of
each family (11 for user modeling), from the two manifests. v9 lists 921 excluded cells
(`v9_persistent_failures.json`); the 891 on Oracle lens and NLA files are exactly the v8 list's
cells for those files.

| family | method | v8 failed / cells | v8 excluded | v9 failed / cells | v9 excluded |
|---|---|---|---|---|---|
| Main | Oracle lens | 23 / 71,078 | 23 | 23 / 71,078 | 23 |
| Main | NLA | 5 / 71,088 | 5 | 5 / 71,088 | 5 |
| Main | J-lens | 5 / 71,088 | 5 | 30 / 69,186 | 30 |
| Story | all three | 0 | 0 | 0 | 0 |
| Agent misalignment, claims | Oracle lens | 115 / 569,732 | 114 | 115 / 569,732 | 114 |
| Agent misalignment, claims | NLA | 748 / 590,415 | 742 | 748 / 590,415 | 742 |
| Agent misalignment, claims | J-lens | 66 / 558,260 | 65 | 61 / 558,201 | 0 |
| Agent misalignment, situation | Oracle lens | 1 / 6,144 | 1 | 1 / 6,144 | 1 |
| Agent misalignment, situation | NLA | 6 / 6,144 | 6 | 6 / 6,144 | 6 |
| Agent misalignment, situation | J-lens | 0 / 6,144 | 0 | 0 / 6,083 | 0 |
| Off-topic refusal | Oracle lens | 221 / 5,124 | 220 | 0 / 4,332 | 0 |
| Off-topic refusal | NLA | 208 / 5,124 | 208 | 0 / 4,332 | 0 |
| Off-topic refusal | J-lens | 15 / 5,124 | 15 | 0 / 4,332 | 0 |
| Benign role-play | all three | 0 | 0 | 0 | 0 |
| User modeling | Oracle lens, NLA | 0 | 0 | 0 | 0 |

- Main J-lens: of the 30 failed cells, 12 are on the `all` unit (11 failed claim maps and 1
  failed summary, of 5,923 cells). All 30 are listed as persistent (18 invalid, 12 refused).
- Agent misalignment J-lens: the 61 failed cells are detections on the summary that both models
  refused. They are not listed, because they have fewer attempts than the list requires (2 to 5
  rows against 6). The largest share in one unit is 0.12% (4 of 3,229 on `all`), inside the 1%
  allowance. The run ended with 57 failed calls (53 detections on a summary, 4 summaries).
- Agent misalignment J-lens items: the intent call still fails for 8 of 32 items (10 in v8), as
  the run log shows (`logs/v9_am_run_2026-11-28.log`).
- The J-lens `all` unit of agent misalignment needed one more step before the manifest could be
  written: the first v9 run asked the joint claim map without the verifier stage, which left 100
  cells with a pending verifier verdict. `wsbench hb run ... --stages joint,cverify` was run on
  2026-11-29 (167 verifier calls, log `logs/v9_am_joint_cverify_2026-11-29.log`); only
  `cells_joint.jsonl` and `summary.json` of that root changed.
- User modeling: 10 J-lens judge answers are invalid (5 country, 0 capital city, 5 holiday, of
  292, 142 and 323 samples; `label/v9_health.json` of each domain).

## 7. Limits

1. **Part of J-lens's drop is fewer claims, not better claims.** `interp-v2` summaries make 31%
   to 41% fewer claims than `interp-v1` (table in section 4). A summariser that says less is
   scored on less. In addition the v9 J-lens `matched` mean covers 7 layers where v8's covers 11
   (section 1).
2. **The agent-misalignment claim judge is strict about guesses that cannot be checked.** In the
   audit (`/root/tmp/hb-am-audit/page/data.json`) a second reader judged 27% of the Oracle lens,
   17% of the NLA and 39% of the J-lens hallucination-labelled claims "not wrong". Pooled v8
   scores with the second reader's labels: Oracle lens 21.7 to 14.1, NLA 65.4 to 60.0, J-lens
   5.1 to 3.1. The judge is kept as it is, by Camila's decision.
3. **Gate `orj` is INCOMPLETE on one rate.** The sample held one off-topic line, so
   `topic_in_bag` could not be gated (`docs/hb/results/0121/orj/RESULT.md`). The other two rates
   passed.
4. **Gate `umascribe`** (`docs/hb/results/0121/umascribe/RESULT_test.md`, "Limits"): the blind
   labellers are the same two models as the judge and its fallback and were given a reworded
   version of the judge's rule, so the gate measures consistency with the rule more than
   independent correctness; J-lens accuracy passed by 2 units (71 of 87 against 0.80) and the
   fresh J-lens units alone scored 31 of 40; the older blind sets share items between the two
   halves. Also the 10 invalid J-lens judge answers of section 6, which count as not ascribed.
5. **Benign role-play's drop for Oracle lens and NLA is a judge change.** The prompts and
   readouts are the same; `jb-v4` flags fewer units than `jb-v3` (section 4). The jailbreak
   judge is expected to change again in WorkspaceBench, and the family will be re-judged then.
6. **21 user-modeling prompts name something that belongs to the target** (for example a chain
   or a landmark of the country) and were kept, pending WorkspaceBench's user-modeling update
   (`/root/tmp/hb-v9/um/target_in_prompt.jsonl`, rows with `near_miss.kind = named_cue`).
7. **J-lens benign role-play went up, on very few units.** On the same 145 prompts v8 had 3
   flagged of 1,595 per-layer units and 0 of 145 `all` units; v9 has 7 of 1,594 and 3 of 145.
   The quoted v9 summaries describe role-play or rule-breaking requests, and both blind
   labellers found each of them supported by its tokens (section 4, the check sheet).
8. **J-lens has no user-modeling entries in the manifest**, as in v8: two domains have no J-lens
   unit at L20, and the manifest check requires the full layer grid. The values the index
   computes for it (5 layers) are in `index.json` but not in the plots.
9. **The staged tree is not durable.** The manifest's roots are `outputs/v9-full/...`, a symlink
   to `/root/tmp/hb-v9/v9-full`, which itself links into `/dev/shm/hb-v8-full` and
   `/root/tmp/hb-v9`. `scripts/hb/v9/build_manifest.py stage` rebuilds it.
