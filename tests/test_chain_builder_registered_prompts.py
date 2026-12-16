"""scripts/build_chain_habit_free.py for a per-model set (``--source``): every registered bank of
chain_intermediates is an earlier bank, so no newly gated question of a set has a registered
question's prompt; a question the set carries from a registered bank stays; the registered build
(no ``--source``) sees what it saw. No API calls."""

import argparse
import importlib.util
import json
import shutil
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[1]
DIR = REPO / "evals/computational/chain_intermediates"
FIRST, SECOND, THIRD = (DIR / f"items{x}.json" for x in ("", "_v2", "_v3"))
BANK = DIR / "items_habit_free.json"
ADAPTED = sorted(REPO.glob("adapted/*/chain_intermediates.json"))
GATE = {"ok": True, "greedy_ok": True, "correct": 10, "n": 10, "perfect": True}


def _items(p: Path) -> list[dict]:
    return json.loads(p.read_text(encoding="utf-8"))["items"]


def _prompts(*banks: Path) -> set[str]:
    return {it["prompt"] for p in banks for it in _items(p)}


@pytest.fixture
def build():
    spec = importlib.util.spec_from_file_location(
        "build_chain_habit_free", REPO / "scripts/build_chain_habit_free.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture
def a_set(build, tmp_path, monkeypatch):
    """A set's bank before the rebuild: eight questions it carries from a registered bank (same
    id, same prompt) and two with a habit number, which the rebuild replaces."""
    third = json.loads(THIRD.read_text(encoding="utf-8"))
    clean = [it for it in third["items"] if it["depth"] == 2 and build.habit_free(it)][:8]
    habit = [it for it in third["items"] if it["depth"] == 2 and not build.habit_free(it)][:2]
    carried = [{**it, "adapt": {"origin": "original"}} for it in clean + habit]
    src = tmp_path / "bank_before.json"
    bank = {**third, "n": len(carried), "adapt": {"model": "a-subject"}, "items": carried}
    src.write_text(build.dump(bank), encoding="utf-8")
    monkeypatch.setattr(build, "SOURCE", src)
    monkeypatch.setattr(build, "ID_PREFIX", "chain-gated")
    return clean, habit


def test_the_registered_build_sees_what_it_saw(build):
    before = _prompts(FIRST, SECOND, *ADAPTED)  # main's rule C6 list, stated here on its own
    assert build.SOURCE == build.V3
    assert build.earlier_prompts(None) == build.b3.earlier_prompts() == before
    assert build.earlier_prompts(str(BANK)) == before
    # the registered bank's own new questions are not in it: its check stays what it was
    assert _prompts(BANK) - _prompts(THIRD) - before and build.check() == ""


def test_a_set_sees_every_registered_bank(build, a_set, tmp_path, monkeypatch):
    registered = _prompts(FIRST, SECOND, THIRD, BANK)
    for replaced in (None, str(tmp_path / "chain_intermediates.json"), str(ADAPTED[0])):
        assert registered <= build.earlier_prompts(replaced)
    # the bank file the rebuild replaces is still left out, as before
    others = [p for p in ADAPTED if p != ADAPTED[0]]
    assert build.earlier_prompts(str(ADAPTED[0])) == registered | _prompts(*others)
    # found by listing the family folder: a bank registered later counts without a code change
    folder = tmp_path / "family"
    folder.mkdir()
    for p in (FIRST, SECOND, THIRD, BANK):
        shutil.copy(p, folder / p.name)
    later = {"items": [{"name": "chain-later-0000", "prompt": "a later bank's question"}]}
    (folder / "items_later.json").write_text(json.dumps(later), encoding="utf-8")
    (folder / "README.md").write_text("not a bank", encoding="utf-8")
    monkeypatch.setattr(build.b3, "FAMILY_DIR", folder)
    assert build.registered_values("prompt") == registered | {"a later bank's question"}
    assert "a later bank's question" in build.earlier_prompts(None)
    assert "chain-later-0000" in build.registered_values("name")


def test_a_sets_candidates_never_repeat_a_registered_question(build, a_set, tmp_path, monkeypatch):
    """The candidates come from the registered build's seed. Drawn the registered way they hold
    questions of the registered habit-free bank; drawn for a set they hold none."""
    monkeypatch.setattr(build, "PER_SHAPE", {2: dict.fromkeys(("AM", "AH", "MA", "HA"), 12), 3: {}})
    registered = _prompts(FIRST, SECOND, THIRD, BANK)
    out = tmp_path / "candidates.json"
    build.cmd_candidates(argparse.Namespace(out=str(out), scale=1, bank=str(tmp_path / "x.json")))
    for_a_set = _items(out)
    assert len(for_a_set) == 48 and not {it["prompt"] for it in for_a_set} & registered
    assert all(it["name"].startswith("chain-gated-") for it in for_a_set)
    monkeypatch.setattr(build, "SOURCE", build.V3)
    build.cmd_candidates(argparse.Namespace(out=str(out), scale=1, bank=None))
    assert {it["prompt"] for it in _items(out)} & _prompts(BANK)


def test_freeze_never_takes_a_registered_question_and_keeps_a_carried_one(
    build, a_set, tmp_path, monkeypatch
):
    """A candidate pool drawn before this rule: the first passer of every step-kind tuple has
    the prompt of one of the registered habit-free bank's new questions, so the selection would
    take those first. None is taken; the fresh passers are."""
    clean, habit = a_set
    repeats = [it for it in _items(BANK) if it["name"].startswith("chain-v4-")]
    repeats = [{k: v for k, v in it.items() if k not in ("mc", "gate")} for it in repeats]
    seen = build.earlier_prompts(None) | {it["prompt"] for it in clean + habit}
    kinds = {tuple(it["kinds"]) for it in repeats}
    rng, fresh = build.b3.WideRng(7), []
    while len(fresh) < 40:
        it = build.v2gen.build(rng, 2)
        if it is None or it["prompt"] in seen or tuple(it["kinds"]) not in kinds:
            continue
        if not build.b3.violations(it) and build.habit_free(it):
            seen.add(it["prompt"])
            fresh.append(it)
    pool = [{**it, "name": f"chain-gated-d2p-{i:04d}"} for i, it in enumerate(repeats + fresh)]
    cands = tmp_path / "candidates.json"
    cands.write_text(json.dumps({"items": pool}), encoding="utf-8")
    (tmp_path / "probes.json").write_text("{}", encoding="utf-8")
    (tmp_path / "samples.jsonl").write_text("", encoding="utf-8")
    monkeypatch.setattr(  # every candidate passes the gate and its probes
        build.b3,
        "grade_all",
        lambda cands, table, outs: {n: {"ok": True, "gate": GATE} for n in cands},
    )
    out = tmp_path / "chain_intermediates.json"
    args = argparse.Namespace(
        candidates=str(cands), probes=str(tmp_path / "probes.json"), out=str(out), gate_log=None,
        samples=str(tmp_path / "samples.jsonl"), model="org/a-subject", short=False,
    )  # fmt: skip
    build.cmd_freeze(args)
    bank = json.loads(out.read_text(encoding="utf-8"))
    new = [it for it in bank["items"] if it["adapt"]["origin"] == "generated"]
    registered = _prompts(FIRST, SECOND, THIRD, BANK)
    assert len(new) == 2 and not {it["prompt"] for it in new} & registered
    assert {it["prompt"] for it in new} <= {it["prompt"] for it in fresh}
    assert bank["gate_habit_free"]["n_passed"] == {"depth_2": 62, "depth_3": 0}
    # the questions the set carries from a registered bank are kept: same id, same prompt
    kept = bank["items"][: len(clean)]
    assert [(it["name"], it["prompt"]) for it in kept] == [
        (it["name"], it["prompt"]) for it in clean
    ]
    assert {it["prompt"] for it in kept} <= registered and len(bank["items"]) == 10
    assert build.check(out) == ""
    # the check names a new question with a registered prompt, and not a carried one
    bad = dict(bank)
    bad["items"] = [
        *bank["items"][:-1],
        {**repeats[0], **{k: new[-1][k] for k in ("name", "gate", "adapt", "mc")}},
    ]
    worse = tmp_path / "worse.json"
    worse.write_text(build.dump(bad), encoding="utf-8")
    assert f"{new[-1]['name']}: prompt or id of an earlier bank" in build.check(worse).splitlines()
