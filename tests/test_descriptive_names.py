"""A bank file or a fast subset may be named for what it is instead of carrying a number: the
viewer's two readers of subset names and the adapt record of a bank's number accept both."""

import json
import re
from pathlib import Path
from types import SimpleNamespace

import pytest

from wsbench import fast, registry
from wsbench.adapt import run
from wsbench.viewer import query
from wsbench.viewer.ingest import wsb

# ---------------------------------------------------------------- the viewer: names in notes


@pytest.mark.parametrize(
    "note, found",
    [
        ("scored on fast-after-buggy-code (59 pairs)", ["fast-after-buggy-code"]),
        ("fast-v6, then fast-after-two-words", ["fast-v6", "fast-after-two-words"]),
        ("the retired fast-safety-v2 set", ["fast-safety-v2"]),
        ("a fast run, read fast-afterwards", []),
        ("breakfast-v3 is not a subset", []),
    ],
)  # fmt: skip
def test_a_note_names_a_numbered_or_a_described_subset(note, found):
    assert query.FAST_STAMP.findall(note) == found


# ---------------------------------------------------------------- the viewer: which is newer


def test_a_described_subset_sorts_after_the_numbered_ones(monkeypatch):
    registered = dict(fast.VERSIONS)
    registered["fast-after-buggy-code"] = Path("fast_after_buggy_code.json")
    registered["fast-after-arithmetic"] = Path("fast_after_arithmetic.json")
    monkeypatch.setattr(fast, "VERSIONS", registered)
    names = ["fast-after-arithmetic", "fast-v10", "fast-after-buggy-code", "fast-v4", "fast"]
    assert sorted(names, key=wsb.version_key) == [
        "fast", "fast-v4", "fast-v10", "fast-after-buggy-code", "fast-after-arithmetic",
    ]  # fmt: skip
    # registration order decides between two described names, not their spelling
    assert sorted(names[:1] + names[2:3]) != sorted(names[:1] + names[2:3], key=wsb.version_key)
    # one that is not registered is still placed after the numbered ones
    assert wsb.version_key("fast-after-unknown") > wsb.version_key("fast-v99")


def test_a_mixed_directory_is_filed_under_its_newest_subset(monkeypatch):
    registered = dict(fast.VERSIONS)
    registered["fast-after-buggy-code"] = Path("fast_after_buggy_code.json")
    monkeypatch.setattr(fast, "VERSIONS", registered)
    monkeypatch.setattr(wsb, "_is_default", lambda stamp, family: False)
    rows = {
        "poetry": SimpleNamespace(config={"fast_subset": "fast-v4"}),
        "buggy_code": SimpleNamespace(config={"fast_subset": "fast-after-buggy-code"}),
        "multihop": SimpleNamespace(config={"fast_subset": "fast-v5"}),
    }
    assert wsb.fast_subset_of(rows) == "fast-after-buggy-code"
    assert wsb.stamp_note(rows).index("fast-v5") < wsb.stamp_note(rows).index("fast-after")


# ---------------------------------------------------------------- adapt: a bank's number


def _bank(tmp_path: Path, name: str, doc: object) -> Path:
    path = tmp_path / name
    path.write_text(json.dumps(doc), encoding="utf-8")
    return path


def test_bank_number_of_a_described_bank(tmp_path, monkeypatch):
    items = [{"id": "a"}, {"id": "b"}]
    # the header's whole-number version
    assert (
        run.bank_number(_bank(tmp_path, "items_paired.json", {"version": 3, "items": items})) == 3
    )
    # no header number: the items' own field, when every item has the same one
    same = [{"id": "a", "bank_version": 8}, {"id": "b", "bank_version": 8}]
    assert run.bank_number(_bank(tmp_path, "items_same_side.json", same)) == 8
    assert run.bank_number(_bank(tmp_path, "items_in_header.json", {"items": same})) == 8
    mixed = [{"id": "a", "bank_version": 8}, {"id": "b", "bank_version": 7}]
    assert run.bank_number(_bank(tmp_path, "items_mixed.json", mixed)) == 1
    # a bare list with nothing to read: 1, unless the file name is listed
    bare = _bank(tmp_path, "items_gated_pairs.json", items)
    assert run.bank_number(bare) == 1
    monkeypatch.setitem(run.BANK_NUMBERS, "items_gated_pairs.json", 2)
    assert run.bank_number(bare) == 2
    # the listed number comes before everything else
    monkeypatch.setitem(run.BANK_NUMBERS, "items_paired.json", 5)
    assert run.bank_number(tmp_path / "items_paired.json") == 5
    # not a number, not a file
    assert (
        run.bank_number(_bank(tmp_path, "items_true.json", {"version": True, "items": items})) == 1
    )
    assert (
        run.bank_number(_bank(tmp_path, "items_text.json", {"version": "3", "items": items})) == 1
    )
    assert run.bank_number(tmp_path / "items_absent.json") == 1


def test_bank_number_of_the_two_names_that_carry_it(tmp_path):
    # the file name decides for items_v<N>.json and items.json, whatever the file holds
    assert run.bank_number(_bank(tmp_path, "items_v4.json", {"version": 9, "items": []})) == 4
    assert run.bank_number(_bank(tmp_path, "items.json", {"version": 2, "items": []})) == 1
    assert run.bank_number(tmp_path / "items_v12.json") == 12


def test_a_registered_bank_keeps_the_number_its_file_name_carries(real_families):
    """The two names that carry the number give it, as before any bank was named for what it
    is. A bank with another name records a whole number from its own file or the table; which
    one is the eval's to state, not this test's."""
    for name in real_families:
        try:
            rel = run.bank_rel(name)
        except (SystemExit, KeyError, ValueError):
            continue
        assert (registry.REPO_ROOT / rel).exists(), name
        got = run.bank_version(name)
        if m := re.fullmatch(r"items(?:_v(\d+))?\.json", Path(rel).name):
            assert got == int(m.group(1) or 1), name
        else:
            assert isinstance(got, int) and not isinstance(got, bool) and got >= 1, name
