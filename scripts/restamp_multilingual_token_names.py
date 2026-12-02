"""Restamp the frozen text-blind, lucky-guessing and prompt-only entries of the four multilingual
families to the instrument whose language leg reads a language named by a top-k token (plan 0143).

    uv run --no-sync python scripts/restamp_multilingual_token_names.py [--check]

The change is in the language leg of TOKEN readouts only (``regex.language_leg``: a top-k token
that is the bare English name of the passage's language). None of the three floors can see it:

- the text-blind gate scores a reader's prose answer, and for these four families it reads the
  content units alone (``text_inversion.STRICTER_PASS_FIELD``: ``content_hit``; the language unit
  is ignored there), so no draw's verdict can change and each list stands;
- a lucky guesser sees the option lists only, the lists did not change, and the language is
  never guessed from a list (it is the raw-sample leg);
- the prompt-only reader writes prose (one free-text readout per item), and prose samples keep
  the naming contexts alone, so no row of the prompt-only floor can change.

The logit-lens floor at the last layer IS a token readout: it is measured again, never restamped.

The script, offline and deterministic, walks ``evals/baselines/anti_text_inversion.json``,
``evals/baselines/lucky_guessing.json``, ``evals/baselines/prompt_only_summary.json`` and every
adapted set's text-blind file, and for each entry of the four families

1. skips it when its instrument is already the family's current one, or when it is neither that
   nor the instrument right before this change (an entry that was stale already stays as it is:
   this script only moves the two stamps of plan 0143);
2. for a text-blind entry of the registered file, refuses unless ``ti.bank_fingerprint`` equals
   the stored ``bank_sha`` (the bank and the read plan are unchanged);
3. writes the new instrument, recording the earlier one under ``restamped_from`` and a
   ``restamp_note``; ids, status, passes and guess rates are copied as they are.

Re-running it is a no-op. ``--check`` writes nothing and exits 1 when a restamp is due. No model
call, no network."""

import argparse
import json
import sys
from pathlib import Path
from typing import Any

from wsbench import registry
from wsbench.baselines import lucky_guessing as lg
from wsbench.baselines import prompt_only as po
from wsbench.baselines import text_inversion as ti

FAMILIES = ("multilingual", "multilingual_st", "multilingual_typo", "multilingual_multihop")
# the two stamps plan 0143 moved: (before, now)
MOVED = (("langleg-v1", "langleg-token-names"), ("mcrx-2026-11-03e", "mcrx-2026-12-01a"))
NOTE_ATI = (
    "plan 0143: the language leg also reads a language named by a top-k token; the text-blind "
    "gate scores prose answers on the content units alone (content_hit), so no verdict changes "
    "and the list stands; restamped by scripts/restamp_multilingual_token_names.py, not re-gated"
)
NOTE_LUCKY = (
    "plan 0143: the language leg also reads a language named by a top-k token; the option lists "
    "did not change and a guesser sees only the lists, so the values stand; restamped by "
    "scripts/restamp_multilingual_token_names.py, not re-measured"
)
NOTE_PROMPT_ONLY = (
    "plan 0143: the language leg also reads a language named by a top-k token; the prompt-only "
    "reader writes prose, and prose samples keep the naming contexts alone, so no row changes "
    "and the value stands; restamped by scripts/restamp_multilingual_token_names.py, not "
    "measured again"
)


def before(instrument: str) -> str:
    """``instrument`` with the stamps of plan 0143 put back to what they were."""
    for old, new in MOVED:
        instrument = instrument.replace(new, old)
    return instrument


def _move(entry: dict[str, Any], current: str, note: str) -> dict[str, Any] | None:
    """``entry`` restamped to ``current``, or None when nothing is due."""
    if entry.get("instrument") == current or entry.get("instrument") != before(current):
        return None
    out = dict(entry)
    out["restamped_from"] = entry["instrument"]
    out["instrument"] = current
    out["restamp_note"] = note
    return out


def restamp_ati(frozen: dict[str, Any], *, check_bank: bool) -> tuple[dict[str, Any], list[str]]:
    """A text-blind file with the four families' entries restamped, and the families moved."""
    out, moved = dict(frozen), []
    for fam in FAMILIES:
        entry = frozen.get(fam)
        if not isinstance(entry, dict):
            continue
        new = _move(entry, ti.gate_instrument(fam), NOTE_ATI)
        if new is None:
            continue
        if check_bank and entry.get("bank_sha") != ti.bank_fingerprint(fam):
            raise SystemExit(
                f"{fam}: the bank or its read plan changed since the entry was gated; gate it "
                "again instead of restamping"
            )
        out[fam] = new
        moved.append(fam)
    return out, moved


def restamp_lucky(frozen: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The lucky-guessing file with the four families' variants restamped, and what moved."""
    out, moved = dict(frozen), []
    current = lg.instrument_versions()
    for fam in FAMILIES:
        variants = frozen.get(fam)
        if not isinstance(variants, dict):
            continue
        new_variants = dict(variants)
        for name, entry in variants.items():
            new = _move(entry, current[fam], NOTE_LUCKY) if isinstance(entry, dict) else None
            if new is not None:
                new_variants[name] = new
                moved.append(f"{fam}/{name}")
        out[fam] = new_variants
    return out, moved


def restamp_prompt_only(frozen: dict[str, Any]) -> tuple[dict[str, Any], list[str]]:
    """The prompt-only summary file with the four families' entries restamped, and the families
    moved. An entry's instrument is the family's stamp plus the digest's; only the family's part
    moves, and only from the stamp right before this change."""
    out, moved = dict(frozen), []
    versions = po.instrument_versions()
    for fam in FAMILIES:
        entry = frozen.get(fam)
        if not isinstance(entry, dict):
            continue
        base = versions[fam]
        old = str(entry.get("instrument"))
        if not old.startswith(before(base) + "+") or before(base) == base:
            continue
        new = dict(entry)
        new["restamped_from"] = old
        new["instrument"] = base + old[len(before(base)) :]
        new["restamp_note"] = NOTE_PROMPT_ONLY
        out[fam] = new
        moved.append(fam)
    return out, moved


def _write(path: Path, data: dict[str, Any]) -> None:
    path.write_text(json.dumps(data, indent=1, ensure_ascii=False) + "\n", encoding="utf-8")


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument(
        "--check", action="store_true", help="write nothing; exit 1 if a restamp is due"
    )
    a = ap.parse_args(argv)
    registry.load_all()
    due = 0
    for path in (ti.FROZEN, *ti.adapted_files()):
        data = json.loads(path.read_text(encoding="utf-8"))
        out, moved = restamp_ati(data, check_bank=path == ti.FROZEN)
        if moved:
            due += len(moved)
            print(f"{path.relative_to(registry.REPO_ROOT)}: {', '.join(moved)}")
            if not a.check:
                _write(path, out)
    data = json.loads(lg.FROZEN.read_text(encoding="utf-8"))
    out, moved = restamp_lucky(data)
    if moved:
        due += len(moved)
        print(f"{lg.FROZEN.relative_to(registry.REPO_ROOT)}: {', '.join(moved)}")
        if not a.check:
            _write(lg.FROZEN, out)
    data = json.loads(po.FROZEN_SUMMARY.read_text(encoding="utf-8"))
    out, moved = restamp_prompt_only(data)
    if moved:
        due += len(moved)
        print(f"{po.FROZEN_SUMMARY.relative_to(registry.REPO_ROOT)}: {', '.join(moved)}")
        if not a.check:
            _write(po.FROZEN_SUMMARY, out)
    print(f"{due} entries {'due' if a.check else 'restamped'}")
    return 1 if a.check and due else 0


if __name__ == "__main__":
    sys.exit(main())
