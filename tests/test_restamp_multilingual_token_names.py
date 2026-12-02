"""scripts/restamp_multilingual_token_names.py: the text-blind, lucky-guessing and prompt-only
entries of the four multilingual evals carry the instrument of plan 0143, restamped and not
measured again, and the script moves nothing but the two stamps of that plan."""

import importlib.util
import json
from pathlib import Path

import pytest

from wsbench.baselines import lucky_guessing as lg
from wsbench.baselines import text_inversion as ti
from wsbench.multitoken import regex
from wsbench.multitoken.prompts import MCRX_VERSION

REPO = Path(__file__).resolve().parents[1]
FAMILIES = ("multilingual", "multilingual_st", "multilingual_typo", "multilingual_multihop")


def _script():
    spec = importlib.util.spec_from_file_location(
        "restamp_ml", REPO / "scripts/restamp_multilingual_token_names.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_the_script_names_the_stamps_the_code_carries(real_families):
    mod = _script()
    assert mod.FAMILIES == FAMILIES
    assert dict(mod.MOVED)["langleg-v1"] == regex.LANGUAGE_LEG_VERSION
    assert dict(mod.MOVED)["mcrx-2026-11-03e"] == MCRX_VERSION
    for fam in FAMILIES:
        now = ti.gate_instrument(fam)
        assert mod.before(now) != now and mod.before(mod.before(now)) == mod.before(now)


@pytest.mark.parametrize("family", FAMILIES)
def test_committed_entries_are_restamped(family, real_families):
    mod = _script()
    now = ti.gate_instrument(family)
    entry = json.loads(ti.FROZEN.read_text(encoding="utf-8"))[family]
    assert entry["instrument"] == now and entry["restamped_from"] == mod.before(now)
    assert entry["restamp_note"] == mod.NOTE_ATI
    assert ti.STRICTER_PASS_FIELD[family] == "content_hit"  # why the list cannot move
    lucky = json.loads(lg.FROZEN.read_text(encoding="utf-8"))[family]
    for name, e in lucky.items():
        assert e["instrument"] == lg.instrument_versions()[family], name
        assert e["restamped_from"] == mod.before(e["instrument"]), name


def test_nothing_is_due_in_the_tree(real_families, capsys):
    assert _script().main(["--check"]) == 0
    assert "0 entries due" in capsys.readouterr().out


def test_only_the_two_stamps_move(real_families):
    mod = _script()
    now = ti.gate_instrument("multilingual")
    entry = {"instrument": mod.before(now), "ids": ["a"], "bank_sha": "x", "n_ati": 1}
    out, moved = mod.restamp_ati(
        {"multilingual": dict(entry), "poetry": {"instrument": "p"}}, check_bank=False
    )
    assert moved == ["multilingual"] and out["poetry"] == {"instrument": "p"}
    assert out["multilingual"] == {
        **entry,
        "instrument": now,
        "restamped_from": entry["instrument"],
        "restamp_note": mod.NOTE_ATI,
    }
    # an entry on some other instrument was stale already: left as it is
    other = {"multilingual": {"instrument": now.replace("plural-v2", "plural-v1")}}
    assert mod.restamp_ati(other, check_bank=False) == (other, [])
    # already on the current instrument: nothing to do
    again, moved = mod.restamp_ati(out, check_bank=False)
    assert moved == [] and again == out
    # the registered file is refused when its bank fingerprint moved
    with pytest.raises(SystemExit, match="gate it again"):
        mod.restamp_ati({"multilingual": dict(entry)}, check_bank=True)


def test_lucky_variants_move_one_by_one(real_families):
    mod = _script()
    now = lg.instrument_versions()["multilingual_st"]
    frozen = {
        "multilingual_st": {
            "blind": {"instrument": mod.before(now), "mean": 0.1},
            "topic": {"instrument": "something else", "mean": 0.2},
        }
    }
    out, moved = mod.restamp_lucky(frozen)
    assert moved == ["multilingual_st/blind"]
    assert out["multilingual_st"]["blind"]["instrument"] == now
    assert out["multilingual_st"]["blind"]["mean"] == 0.1
    assert out["multilingual_st"]["topic"] == frozen["multilingual_st"]["topic"]


def test_prompt_only_entries_are_restamped_with_their_values(real_families):
    from wsbench.baselines import prompt_only as po

    mod = _script()
    frozen = json.loads(po.FROZEN_SUMMARY.read_text(encoding="utf-8"))
    values = {
        "multilingual": 0.98,
        "multilingual_st": 0.9393939393939394,
        "multilingual_typo": 0.75,
        "multilingual_multihop": 0.8539325842696629,
    }
    for fam in FAMILIES:
        e = frozen[fam]
        base = po.instrument_versions()[fam]
        assert e["instrument"].startswith(base + "+digest-"), fam
        assert e["restamped_from"] == mod.before(e["instrument"]) != e["instrument"], fam
        assert e["restamp_note"] == mod.NOTE_PROMPT_ONLY and e["rate"] == values[fam], fam
    # only the family's part of the stamp moves; another family and a stale entry stay
    base = po.instrument_versions()["multilingual"]
    old = {"instrument": mod.before(base) + "+digest-x", "rate": 0.5}
    other = {"instrument": "something+digest-x", "rate": 0.1}
    out, moved = mod.restamp_prompt_only({"multilingual": old, "multilingual_st": other})
    assert moved == ["multilingual"] and out["multilingual_st"] == other
    assert out["multilingual"]["instrument"] == base + "+digest-x"
    assert out["multilingual"]["rate"] == 0.5
    assert mod.restamp_prompt_only(out) == (out, [])
