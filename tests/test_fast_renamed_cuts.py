"""Plan 0142: three fast subset re-cuts were renamed for the change they follow. Each renamed
file holds the units and read ids of the numbered file it replaces (pinned from upstream's
content), names the renamed banks by the hash of the bank file in the tree, and the name it had
before still resolves to it."""

import hashlib
import json

import pytest

from wsbench import fast

# new key -> (the key it had, sha256 over every family's entry without ``bank_sha`` in the
# numbered file at upstream fc3be999, the families whose bank was renamed by the time of the cut)
RENAMED = {
    "fast-after-buggy-code": (
        "fast-v7",
        "cf19696359f5cc63b6dc8041bc6c0808f82ea82f29bd7ef3e995057e82955398",
        ("buggy_code",),
    ),
    "fast-after-chain-intermediates": (
        "fast-v8",
        "60fa03f907fb243f845a85845fe151e7a2bafa6ab6491170f217f62945a2ce68",
        ("buggy_code", "chain_intermediates"),
    ),
    "fast-after-arithmetic-intermediates": (
        "fast-v9",
        "1ec3c576a88bbdcd1e402b24ba6e7b0f3d574bd2e3589c794a069f9cf6e08f9b",
        ("buggy_code", "chain_intermediates", "arithmetic_intermediates"),
    ),
}


def _units_digest(families: dict) -> str:
    body = {f: {k: v for k, v in e.items() if k != "bank_sha"} for f, e in families.items()}
    text = json.dumps(body, sort_keys=True, ensure_ascii=False)
    return hashlib.sha256(text.encode()).hexdigest()


@pytest.mark.parametrize("key", sorted(RENAMED))
def test_a_renamed_cut_holds_the_units_of_the_file_it_replaces(key, real_families):
    _old, digest, renamed_banks = RENAMED[key]
    doc = json.loads(fast.VERSIONS[key].read_text(encoding="utf-8"))
    assert doc["version"] == key
    assert _units_digest(doc["families"]) == digest
    for fam in renamed_banks:
        assert doc["families"][fam]["bank_sha"] == fast.bank_sha(fam), (key, fam)


@pytest.mark.parametrize("key", sorted(RENAMED))
def test_the_name_a_cut_had_before_still_resolves(key, monkeypatch, real_families):
    old = RENAMED[key][0]
    assert fast.ALIASES[old] == key and old not in fast.VERSIONS and fast.name(old) == key
    assert fast.subset(old) == fast.subset(key)
    fam = next(iter(fast.subset(key)))
    assert fast.compatible(old, fam, against=key) and fast.same_reads(old, fam, against=key)
    monkeypatch.setattr(fast, "VERSION", fast.DEFAULT)
    assert fast.use(old) == key == fast.VERSION


def test_an_unknown_name_is_not_an_alias():
    assert fast.name("fast-v99") == "fast-v99" and fast.name(None) is None
    assert not fast.compatible("fast-v99", "buggy_code")
