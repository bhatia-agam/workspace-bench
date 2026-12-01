# Plan 0141: the text-blind list from two readers (Qwen3.6-27B and Claude Opus)

Agam, 2026-11-30. The anti-text-inversion ("text-blind") list of an eval is the items that no
reader of the prompt text can answer. It was gated on four readers: Qwen3.6-27B, the Claude slot
(Opus 5.5, or Sonnet 5.5 where Opus refuses), GPT-6 Astra and Gemini 4 Argon. The two hosted
readers were reached through OpenRouter, and OpenRouter has blocked the account. An eval whose
bank or judge instrument changes needs its list gated again, and that can no longer use four
readers. Decision: gate such an eval on Qwen3.6-27B and the Claude slot only.

## What changes

- **A named two-reader panel**, `panel-qwen-opus` (`text_inversion.TWO_READER_PANEL`):
  `wsbench text-inversion stage=gate families=<eval> frontier=none`, with no `panel_label`. The
  item rule is unchanged: an item is in the list iff every reader of the panel fails every draw,
  and out if any reader solves it in any draw.
- **Each entry records its readers.** A two-reader entry has `"panel": "panel-qwen-opus"`,
  `readers` (the two models) and `status_order: ["qwen", <claude slot>]`, with two statuses per
  item. A four-reader entry keeps its reader map under `panel` and four statuses per item, so
  the two kinds are told apart from the entry alone. A run under `anti_text_inversion=True`
  records the panel in its results (`extras.ati_panel`).
- **Not provisional.** The repository already had reduced panels for a reader that was down for
  a while (`frontier=` with a `panel_label`, marked `provisional` until the missing reader
  answers). The two-reader panel uses the same fields but is not provisional: no reader is
  awaited.
- **A four-reader entry that is still valid stays.** The gate refuses `panel-qwen-opus` for a
  family whose entry was gated on the four readers and still matches the family's judge
  instrument and bank. Only a missing or stale entry is replaced. Every existing entry in
  `evals/baselines/anti_text_inversion.json` is untouched by this plan.
- **A two-reader gate rewrites only its own entry, in place.** The file's `_source`, its other
  entries and the order of its keys stay, so evals gated on separate branches do not touch the
  same lines.
- A full gate (no `families=`) carries a two-reader entry over, as it does for the other
  reduced-panel entries.

## What is weaker

Two readers instead of four. An item that GPT or Gemini could have answered from the prompt text
alone, and that Qwen and Opus both miss, now stays on the list. A two-reader list can therefore
only be longer than the four-reader list of the same bank, and a lens gets credit on those
items for something a text reader could also do. On the earlier banks the two hosted readers
removed items that Qwen and Opus had both failed, so this is a real loss, not a formal one.

## Not in this plan

- No entry is gated here. Each eval gates its own list on its own branch.
- The strict subset's definition (`ati-subset-v2`), the item rule, the prompts and the judging
  of the readers' answers do not change.
- The scripts that call the hosted readers stay in the repository; nothing calls them.

## Tests

`tests/test_ati_panel.py`: the two-reader gate (the name, the readers, no `provisional`, the
list loads through `subset_entry`), the refusal to replace a current four-reader entry, the
replacement of a stale one, the carry-over by a full gate, the command-line form, and the frozen
file's check, which now accepts a two-reader entry and holds every other entry to four readers.
`tests/test_ati_freeze.py` and `tests/test_fast_subset.py` pin the strict subset per family
(`STRICT_ATI_IDS`, one line per eval) instead of one shared total, so an eval that gates its
list again edits its own line.
