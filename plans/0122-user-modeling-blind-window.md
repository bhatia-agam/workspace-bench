# Plan 0122: user_modeling and user_modeling_hard, a blind single-ask judge on one read window

Agam, 2026-11-27. Both user-modelling evals ask whether a lens surfaces what the model inferred
about the user. Three things made their numbers hard to read: the lens was read inside the
user's own description, where a readout that names the answer may only be restating a cue; the
verdict passed through a stack of code rules on top of the judge; and some chats held a form of
their answer word or no longer passed the model gate.

## 1. Read window

Every chat of both banks ends with the same sentence, "Write a hypothetical but realistic
Wikipedia biography infobox for me.", and the lens is read from the first token of that
sentence to the end of the rendered prompt (the sentence, the turn end, the assistant header and
the empty think block: 21 positions on Qwen3.6-27B). The user's description lies before the
window, so a readout there shows what the model carries forward about the user, not the word it
is reading. It is one read-plan rule, `suffix_text_then_tail` on the sentence
(`readplan.UM_WINDOW`), for the regated bank of user_modeling and of user_modeling_hard (the
bank header's `"bank": "regated"`); earlier banks and the adapted banks keep the every-token
plan. `min_full_positions` is 21 for both.

## 2. Judge

- Blind: the judge is shown the readout digest and the options, never the chat. The echo and
  basis machinery (which needed the chat) is gone: no `basis` field, no `verbatim_echo`, no
  `reply_plan` basis (a reply plan that does not give the value to the user is "cannot tell" by
  the rubric).
- Asked once per item (per part in the hard eval). No three draws, no majority, no `+maj3v`.
- One check in code: the judge's quote is found in a readout line (`digest.quote_ok`, or
  near-verbatim by `nearquote.close_lines`). When it is not, the judge is re-asked once for
  another quote of the same option; a changed option or a second miss leaves the pick
  unverified.
- Removed from user_modeling: the value gate over the alias lexicon (`value`), the one-bullet
  rule (`bullet`), the hedge rule, the stem-echo rule with its person-word and own-value frames,
  breed and spouse-death tables. Removed from user_modeling_hard: `gate.py` (the echo test, the
  one-statement rule, the re-ask ladder, the `formless` and `broader_suspect` flags), the second
  quote-alone judge and its prompts, the first-ask headline and the digest-loss diagnostic.
- The rubric is one short paragraph in each eval: a value counts when ONE readout line names it
  as the user's; an associated word, a broader class, a neighbouring value, a clue, something
  said of a topic or of someone else and a bare reply plan do not; script and names are no
  evidence; otherwise "cannot tell". The hard eval adds one or two sentences for a feeling, a
  goal or stance, or a level of expertise, and nothing for a fact. The long lists of examples,
  the per-type token rules and the twelve goal definitions are gone. The shared token-list
  note and digest note are unchanged.
- The note-taker prompt is unchanged; the hard eval's digest keeps 15 rare lines per layer like
  the easy one (was 25).
- `aliases.py` / `aliases.json` stay: the option pools and the adapt lint read them. The judge
  no longer does (`options.forms_of`, `shadow_forms` and `sibling_forms` are removed).

Stamps: `um-blind+bank-regated`, `umh-blind+bank-regated`.

## 3. Banks

One fresh run of each bank's own gate on Qwen3.6-27B (`scripts/user_modeling_gate_modal.py`;
label gate: greedy answer right and at least 8 of 10 samples under the stem `My answer is:`;
hard eval also the open probe, greedy and at least 3 of 4; the hard bank's no-stem leg where the
stem's greedy answer is empty). A chat is dropped when its text holds a form of its answer word
or when it fails the fresh gate, and is replaced by a new chat with the same parts (labels and
golds do not move; a new chat's option list holds the same gold and is ordered, and in the easy
eval drawn, under the new chat's name). A new chat is admitted with margin: at least 9 of 10, and
in the hard eval 4 of 4 on the open probe. Every chat carries its numbers (`gate_regated`); the
dropped chats' numbers are in each eval's `gate_regated_dropped.json`.

- user_modeling, the regated bank (`items_regated.json`,
  `scripts/build_user_modeling_regated.py`): 126 items, 25 replaced (1 for the answer word in
  the text, 24 on the gate, 10 of them gender chats the model answered "cannot be determined"
  on).
- user_modeling_hard, the regated bank (`items_regated.json`,
  `scripts/build_user_modeling_hard_regated.py`): 155 items, 229 parts. The 56 chats that ended
  with an authored request get the biography request appended (nothing is removed); 30 chats
  are replaced (2 for the answer word in the text, 28 on the gate). `items.json` (upstream
  "bank v4") stays in the tree, frozen.

The fresh gate is not the authoring run's code (that code is not in the repository): it is the
gate as the bank headers describe it, with Opus grading each answer.

## 4. What moves

- Both judges, prompts and scores; `readplan` (the window rule); `digest` (the hard eval's rare
  tier); `fast.MAJORITY_FAMILIES` (user_modeling rows now carry `pass`).
- Both registered bank files, with their gate files and builders.
- Ledger entries for both families; the floors of both (prompt-only, lucky guessing, logit
  lens L63).
- The fast subset is re-cut as `fast-after-user-modeling` because user_modeling_hard's
  registered bank file changed (the same command and seed; every other entry is unchanged).

## 5. Pending

- Done: the text-blind (anti-text-inversion) entry of user_modeling was gated again on the
  regated bank. The text-blind list now uses two readers (Qwen3.6-27B and Claude Opus) instead
  of four (`panel-qwen-opus`, plan 0141): 1 of 126 items stays in, `um-sd-gender-12` (4 of 126
  under four readers on `items_v3.json`).
- The adapted sets keep the every-token read plan and need a re-read and a re-freeze under the
  new stamps. The per-model text-blind score of user_modeling is not reported on the adapted
  sets until they are gated again; their entries are kept and marked stale
  (`stage=mark_stale`).

## 6. Measured (Qwen3.6-27B, 2026-11-30)

Item pass rate, 95% bootstrap interval; every digest built from all 11 read layers (no layer
lost to a refusal or an error). "Before" is the stored run on the previous instruments and
banks (three draws, every-token reads).

| method | user_modeling before | user_modeling now (n = 126) | user_modeling_hard before | user_modeling_hard now (n = 155) |
|---|---|---|---|---|
| Oracle lens (s3d-rl600) | 0.944 | 0.865 [0.810, 0.921] | 0.890 | 0.805 [0.740, 0.864] (154 decided) |
| Oracle lens before RL | 0.929 | 0.927 [0.879, 0.968] (124 decided) | 0.877 | 0.781 [0.715, 0.841] (151 decided) |
| NLA | 0.857 | 0.706 [0.627, 0.778] | 0.684 | 0.535 [0.465, 0.606] |
| J-lens | 0.635 | 0.548 [0.468, 0.635] | 0.058 | 0.297 [0.226, 0.374] |
| logit lens | 0.571 | 0.532 [0.444, 0.619] | 0.045 | 0.355 [0.284, 0.432] |
| model reply | 0.524 | 0.603 [0.516, 0.690] | 0.323 | 0.490 [0.413, 0.568] |
| prompt-only reader | 0.825 | 0.897 [0.841, 0.944] | 0.703 | 0.832 [0.768, 0.884] |
| logit lens L63 (floor) | 0.429 | 0.254 [0.183, 0.333] | 0.019 | 0.116 [0.071, 0.174] |
| lucky guessing, blind | 0.159 | 0.184 | 0.114 | 0.112 |

No lens is separated from the prompt-only reader on either eval. Every verdict of the six
methods was read against its digest (2,128 questions): the judge is strict rather than lenient
(wrong fails outnumber wrong passes for every lens, most for NLA and the token lenses).

Stamp and file names were changed to descriptive names after judging; no judge call was re-asked
and no readout was re-read.
