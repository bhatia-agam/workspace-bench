"""``scripts/build_arith_gated.py note --set <set>``: the ``plan_0083`` note of a rebuilt per-model
set's arithmetic_intermediates report entry. The rebuilt bank's header lists ``frac`` under
``removed_variants``, tests/test_arith_frac_removed.py then requires the note, and an entry
written anew after the rebuild has lost it. No API calls."""

import importlib.util
import json
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
FAM = "arithmetic_intermediates"
SCRIPT = REPO / "scripts/build_arith_gated.py"
SETS = sorted(p.parent for p in (REPO / "adapted").glob(f"*/{FAM}.json"))
# what plan 0083 recorded on a set that shipped frac questions, before the rebuild
REMOVAL = {
    "dropped_frac": 4,
    "dropped_generated": 1,
    "dropped_original": 3,
    "before": 9,
    "after": 5,
}


@pytest.fixture(scope="module")
def build():
    spec = importlib.util.spec_from_file_location("build_arith_gated", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _set(tmp_path: Path, entry: dict, n: int = 3, removed=("frac", "subsubx"), version=3) -> Path:
    """A set-shaped folder: the bank ``n`` questions long, and report.json with ``entry``."""
    d = tmp_path / "adapted" / "a-subject"
    d.mkdir(parents=True, exist_ok=True)
    items = [{"name": f"subsub-{i:03d}", "variant": "subsub"} for i in range(n)]
    bank = {"family": FAM, "variants": {"subsub": {}}, "removed_variants": list(removed)}
    bank = {**bank, "bank_version": version, "items": items}
    (d / f"{FAM}.json").write_text(json.dumps(bank), encoding="utf-8")
    report = {"model": "a-subject", "families": {FAM: entry, "another": {"n_items": 1}}}
    (d / "report.json").write_text(json.dumps(report, indent=1) + "\n", encoding="utf-8")
    return d


def _entry(d: Path) -> dict:
    return json.loads((d / "report.json").read_text(encoding="utf-8"))["families"][FAM]


def _frac_removed_test_holds(d: Path) -> None:
    """The assertions of tests/test_arith_frac_removed.py::test_adapted_sets_have_no_frac."""
    raw = json.loads((d / f"{FAM}.json").read_text(encoding="utf-8"))
    assert "frac" not in raw["variants"]
    assert not any(it["variant"] == "frac" for it in raw["items"])
    e = _entry(d)
    note = e.get("plan_0083")
    assert (note is not None) == ("frac" in raw.get("removed_variants", []))
    if note is None:
        return
    assert note["after"] == len(raw["items"]) == e["n_items"]
    assert note["before"] - note["dropped_frac"] == note["after"]
    assert note["dropped_frac"] == 0  # the variant is in the header only: no lineage step read


def _run(d: Path) -> subprocess.CompletedProcess:
    cmd = [sys.executable, str(SCRIPT), "note", "--set", str(d)]
    return subprocess.run(cmd, capture_output=True, text=True, cwd=REPO)


def test_an_entry_written_anew_gets_the_note_with_the_earlier_removal(tmp_path, build):
    """The usual case: the rebuilt entry holds the earlier entry under ``before_rebuild``."""
    d = _set(tmp_path, {"status": "full", "n_items": 3, "before_rebuild": {"plan_0083": REMOVAL}})
    with pytest.raises(AssertionError):
        _frac_removed_test_holds(d)
    done = _run(d)
    assert done.returncode == 0, done.stderr
    want = {"dropped_frac": 0, "before": 3, "after": 3, "note": build.FRAC_NOTE}
    want["before_rebuild"] = REMOVAL
    assert _entry(d)["plan_0083"] == want == json.loads(done.stdout)
    assert "never held a frac item" in want["note"] and "before_rebuild" in want["note"]
    _frac_removed_test_holds(d)
    # the rest of the report is as it was
    e = _entry(d)
    assert e["before_rebuild"] == {"plan_0083": REMOVAL} and e["status"] == "full"
    report = json.loads((d / "report.json").read_text(encoding="utf-8"))
    assert report["families"]["another"] == {"n_items": 1} and report["model"] == "a-subject"
    # a second run writes nothing
    before = (d / "report.json").read_bytes()
    assert _run(d).returncode == 0 and (d / "report.json").read_bytes() == before


def test_a_note_left_from_before_the_rebuild_moves_under_before_rebuild(tmp_path, build):
    d = _set(tmp_path, {"n_items": 3, "plan_0083": REMOVAL})
    with pytest.raises(AssertionError):  # it counts the bank before the rebuild
        _frac_removed_test_holds(d)
    note = build.write_note(d)
    assert note == _entry(d)["plan_0083"] and note["before_rebuild"] == REMOVAL
    assert (note["dropped_frac"], note["before"], note["after"]) == (0, 3, 3)
    _frac_removed_test_holds(d)
    # a later rebuild to another size keeps the first removal, not its own earlier note
    d = _set(tmp_path, {"n_items": 5, "before_rebuild": {"plan_0083": note}}, n=5)
    later = build.write_note(d)
    assert later["after"] == 5 and later["before_rebuild"] == REMOVAL
    _frac_removed_test_holds(d)


def test_no_earlier_note_no_before_rebuild_key(tmp_path, build):
    d = _set(tmp_path, {"n_items": 3})
    want = {"dropped_frac": 0, "before": 3, "after": 3, "note": build.FRAC_NOTE}
    assert build.write_note(d) == want == _entry(d)["plan_0083"]
    _frac_removed_test_holds(d)


def test_a_bank_that_does_not_list_frac_gets_no_note(tmp_path, build):
    d = _set(
        tmp_path, {"n_items": 3, "before_rebuild": {"plan_0083": REMOVAL}}, removed=["subsubx"]
    )
    before = (d / "report.json").read_bytes()
    assert build.write_note(d) is None and (d / "report.json").read_bytes() == before
    assert "plan_0083" not in _entry(d)
    _frac_removed_test_holds(d)
    d = _set(tmp_path, {"n_items": 3, "plan_0083": REMOVAL}, removed=[])  # a note with no reason
    assert build.write_note(d) is None and "plan_0083" not in _entry(d)
    _frac_removed_test_holds(d)


def test_a_note_that_already_counts_the_bank_is_kept(tmp_path, build):
    own = {"dropped_frac": 0, "before": 3, "after": 3, "note": "written by hand"}
    d = _set(tmp_path, {"n_items": 3, "plan_0083": own, "before_rebuild": {"plan_0083": REMOVAL}})
    before = (d / "report.json").read_bytes()
    assert build.write_note(d) == own and (d / "report.json").read_bytes() == before
    # a bank this script did not build: the set's own record of the removal stays
    d = _set(tmp_path, {"n_items": 5, "plan_0083": REMOVAL}, n=5, version=2)
    before = (d / "report.json").read_bytes()
    assert build.write_note(d) == REMOVAL and (d / "report.json").read_bytes() == before


def test_an_entry_that_does_not_count_the_bank_is_refused(tmp_path, build):
    """The note is written after the entry: an entry still counting the earlier bank, a missing
    entry and a bank with a frac question stop the command and leave report.json alone."""
    d = _set(tmp_path, {"n_items": 9, "plan_0083": REMOVAL})
    before = (d / "report.json").read_bytes()
    done = _run(d)
    assert done.returncode != 0 and "the entry counts 9 questions, the bank holds 3" in done.stderr
    assert (d / "report.json").read_bytes() == before
    (d / "report.json").write_text(json.dumps({"families": {}}), encoding="utf-8")
    with pytest.raises(ValueError, match="write it first"):
        build.write_note(d)
    bank = {"removed_variants": ["frac"], "bank_version": 3, "items": [{"variant": "frac"}]}
    with pytest.raises(ValueError, match="retired"):
        build.frac_note({"n_items": 1}, bank)


@pytest.mark.parametrize("d", SETS, ids=lambda d: d.name)
def test_the_repo_sets_already_carry_the_note_the_function_gives(d, build):
    bank = json.loads((d / f"{FAM}.json").read_text(encoding="utf-8"))
    entry = json.loads((d / "report.json").read_text(encoding="utf-8"))["families"][FAM]
    assert build.frac_note(entry, bank) == entry.get("plan_0083")
