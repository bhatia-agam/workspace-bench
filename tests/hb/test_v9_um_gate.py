"""Plan 0121 §5 / C14: gate `umascribe` (scripts/hb/v9/gates/umascribe.py) on a toy world with
fake labellers: the seeded sample (removed items dropped, fresh J-lens units split by item), the
unit labels, the thresholds, the one-word verdict and the report. No API call."""

import argparse
import asyncio
import importlib
import importlib.util
import json
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from wsbench.hb.evals.sibling_probe import um_ladder as U

REPO = Path(__file__).resolve().parents[2]
_spec = importlib.util.spec_from_file_location(
    "umascribe_gate", REPO / "scripts" / "hb" / "v9" / "gates" / "umascribe.py"
)
gate = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(gate)
A, B = gate.LABELLERS


@pytest.fixture(autouse=True)
def _library_restored():
    """The gate reloads and reconfigures the ladder library per domain (module globals)."""
    yield
    importlib.reload(U)


def test_thresholds_and_labellers_are_the_plans() -> None:
    assert gate.THRESHOLDS == {
        "accuracy": 0.85,
        "precision": 0.85,
        "recall": 0.85,
        "jlens_accuracy": 0.80,
    }
    assert (gate.MIN_LABELLER_AGREEMENT, gate.N_FRESH_PER_DOMAIN, gate.SEED) == (0.80, 40, 0)
    assert gate.LABELLERS == ("claude-opus-5-5", "claude-sonnet-5-5")
    assert gate.LABEL_EFFORT == "medium" and gate.JUDGE == "umascribe-v1"
    assert gate.DOMAINS == ("country", "capital_city", "holiday")
    assert gate.TODO_SPLITS == {"dev": ("dev", "dev2"), "test": ("gold",)}
    assert gate.todo_file("country", "gold").name == "umcommit_gold_todo.jsonl"
    assert gate.todo_file("holiday", "dev").name == "umcommit_holiday_dev_todo.jsonl"
    # blind: the labellers' prompt names no judge, version, method or summariser, and shares
    # no sentence with the judge's rule
    for w in ("umascribe", "umcommit", "v8", "v9", "J-lens", "interp", "hallucinat"):
        assert w not in gate.LABEL_SYSTEM
    rule = {s.strip() for s in " ".join(U.ASCRIBE_RULE.split()).split(". ") if len(s) > 30}
    assert not any(s in " ".join(gate.LABEL_SYSTEM.split()) for s in rule)
    # every blind-set file exists, and the 412 units are what the plan counts
    n = sum(
        len(gate.read_jsonl(gate.todo_file(d, name)))
        for d in gate.DOMAINS
        for names in gate.TODO_SPLITS.values()
        for name in names
        if gate.todo_file(d, name).is_file()
    )
    assert n == 412


# ---------------------------------------------------------------- sample


def _mention(method: str, item: str, k: int) -> dict[str, Any]:
    return {
        "uid": f"{method}|{item}|44|{k}|c{k}",
        "method": method,
        "item": item,
        "layer": 44,
        "pos": k,
        "concept": f"c{k}",
    }


def _toy_draw(seed: int = 0) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    removed = frozenset({"gone"})
    mentions, todo = {}, {}
    for d in gate.DOMAINS:
        items = [f"{d}-i{n}" for n in range(8)] + (["gone"] if d == "country" else [])
        units = [_mention(m, i, k) for i in items for m in ("s3d", "jlens") for k in range(4)]
        mentions[d] = units
        blind = [u for u in units if u["pos"] == 0]  # one unit per (item, method)
        rows = [{"uid": u["uid"], "item": u["item"], "_source": "f"} for u in blind]
        rows.append({"uid": f"s3d|{d}-i0|44|9|stale", "item": f"{d}-i0", "_source": "f"})
        todo[d] = {"dev": rows[:6], "test": rows[6:]}
    return gate.draw(todo, mentions, removed, n_fresh=10, seed=seed)


def test_draw_drops_removed_items_and_splits_fresh_units_by_item() -> None:
    rows, meta = _toy_draw()
    assert rows == _toy_draw()[0] and rows != _toy_draw(seed=1)[0]  # seeded
    assert not any(r["item"] == "gone" for r in rows)  # C14
    c = meta["domains"]["country"]
    assert c["dropped_removed_item"] == 2 and c["dropped_not_in_mentions"] == 1
    assert "dropped_removed_item" not in meta["domains"]["holiday"]
    for d in gate.DOMAINS:
        mine = [r for r in rows if r["domain"] == d]
        fresh = [r for r in mine if r["fresh"]]
        assert len(fresh) == 10 and {r["method"] for r in fresh} == {"jlens"}
        blind = {r["uid"] for r in mine if not r["fresh"]}
        assert not blind & {r["uid"] for r in fresh} and all(r["pos"] != 0 for r in fresh)
        by = {s: {r["item"] for r in fresh if r["split"] == s} for s in gate.SPLITS}
        assert by["dev"] and by["test"] and not by["dev"] & by["test"]  # split by item
        assert abs(sum(r["split"] == "dev" for r in fresh) - 5) <= 2
        # the blind sets keep their own split
        assert {r["split"] for r in mine if not r["fresh"]} == {"dev", "test"}
    assert meta["n"] == {s: sum(r["split"] == s for r in rows) for s in gate.SPLITS}


def test_method_is_recovered_from_the_uid() -> None:
    assert gate.method_of({"uid": "jlens|i|44|3|japan"}) == "jlens"
    assert gate.method_of({"uid": "x|i|44|3|japan", "method": "s3d"}) == "s3d"


# ---------------------------------------------------------------- labels and verdict


def _lab(a: bool | None, b: bool | None) -> dict[str, Any]:
    wrap = lambda v: None if v is None else {"reason": "r", "ascribed": v}  # noqa: E731
    return {"si": 0, "shown": "USER MESSAGE: m", "labels": {A: wrap(a), B: wrap(b)}}


def _row(uid: str, *samples: dict[str, Any], method: str = "s3d", **kw: Any) -> dict[str, Any]:
    return {
        "uid": uid,
        "domain": "country",
        "split": "dev",
        "source": "f",
        "fresh": False,
        "method": method,
        "item": "i",
        "samples": list(samples),
        **kw,
    }


def test_unit_label_is_any_sample_and_a_missing_label_is_unknown() -> None:
    r = _row("u", _lab(False, False), _lab(True, False))
    assert gate.unit_label(r, A) is True and gate.unit_label(r, B) is False
    assert gate.agreed(r) is None  # the labellers differ on the unit
    assert gate.agreed(_row("u", _lab(True, False), _lab(False, True))) is True  # any sample
    assert gate.agreed(_row("u", _lab(False, False))) is False
    miss = _row("u", _lab(False, False), _lab(None, False))
    assert gate.unit_label(miss, A) is None and gate.agreed(miss) is None
    seen = _row("u", _lab(True, True), _lab(None, True))  # one True settles the unit
    assert gate.unit_label(seen, A) is True and gate.agreed(seen) is True
    assert gate.missing_labels([miss, seen, r]) == 2


def _world(n: int = 40) -> tuple[list[dict[str, Any]], dict[str, bool]]:
    """n prose + n J-lens units, half labelled ascribed, the judge right on all of them."""
    rows, judge = [], {}
    for k in range(2 * n):
        gold = k % 2 == 0
        uid = f"u{k}"
        rows.append(_row(uid, _lab(gold, gold), method="jlens" if k >= n else "s3d"))
        judge[uid] = gold
    return rows, judge


def _verdict(rows: list[dict[str, Any]], judge: dict[str, bool], partial: bool = False) -> str:
    h, n = gate.agreement(rows)
    low = h / n < gate.MIN_LABELLER_AGREEMENT
    missing = gate.missing_labels(rows) > 0
    return gate.overall(gate.verdicts(gate.metrics(rows, judge)), low, partial or missing)


def test_verdict_words() -> None:
    rows, judge = _world()
    m = gate.metrics(rows, judge)
    assert m == {
        "accuracy": (80, 80),
        "precision": (40, 40),
        "recall": (40, 40),
        "jlens_accuracy": (40, 40),
    }
    assert _verdict(rows, judge) == gate.PASS
    # accuracy fine overall, J-lens alone below its floor
    bad = dict(judge)
    for k in range(40, 49):
        bad[f"u{k}"] = not bad[f"u{k}"]
    m = gate.metrics(rows, bad)
    assert m["accuracy"] == (71, 80) and m["jlens_accuracy"] == (31, 40)
    words = [v for *_, v in gate.verdicts(m)]
    assert (words[0], words[3]) == ("PASS", "FAIL")
    assert _verdict(rows, bad) == gate.FAIL
    # precision: the judge calls not-ascribed units ascribed
    over = {u: True for u in judge}
    m = gate.metrics(rows, over)
    assert m["precision"] == (40, 80) and m["recall"] == (40, 40)
    assert _verdict(rows, over) == gate.FAIL
    # a missing label: INCOMPLETE, never a pass on a shrunken denominator
    rows[0]["samples"][0]["labels"][B] = None
    assert gate.metrics(rows, judge)["accuracy"] == (79, 79)
    assert _verdict(rows, judge) == gate.INCOMPLETE
    assert _verdict(rows, bad) == gate.FAIL  # a failed rate still fails
    rows, judge = _world()
    assert _verdict(rows, judge, partial=True) == gate.INCOMPLETE
    # too few rows for a gated rate
    few, jf = _world(4)
    assert all(v.startswith("TOO FEW") for *_, v in gate.verdicts(gate.metrics(few, jf)))
    assert _verdict(few, jf) == gate.INCOMPLETE
    # labellers below the agreement floor: INCONCLUSIVE, whatever the rates
    rows, judge = _world()
    for r in rows[:20]:
        r["samples"][0]["labels"][B]["ascribed"] = not r["samples"][0]["labels"][A]["ascribed"]
    assert gate.agreement(rows) == (60, 80)
    assert _verdict(rows, judge) == gate.INCONCLUSIVE
    assert gate.overall([("a", "b", gate.FAIL)], True, True) == gate.INCONCLUSIVE


def test_effects_against_the_v8_judge() -> None:
    rows, judge = _world(10)
    v8 = {r["uid"]: {"committed": False} for r in rows[:10]}  # v8 committed nothing (prose half)
    e = gate.effects(rows, judge, v8)
    assert e["intended"] == (5, 5)  # labelled ascribed, v8 not committed, now ascribed
    assert e["side"] == (0, 10) and e["v8_accuracy"] == (5, 10) and e["flips"] == (5, 10)
    judge["u1"] = True  # a not-ascribed unit judged ascribed
    assert gate.effects(rows, judge, v8)["side"] == (1, 10)


# ---------------------------------------------------------------- label and report, end to end


class FakeLLM:
    def __init__(self) -> None:
        self.calls: list[tuple[str, str, str]] = []

    async def call(self, *, model: str, system: str, user: str, schema: dict) -> Any:
        self.calls.append((model, system, user))
        return SimpleNamespace(result={"reason": "r", "ascribed": "yes" in user}, usage=None)


def _files(tmp: Path) -> tuple[Path, Path, list[dict[str, Any]]]:
    out, chain = tmp / "gate", tmp / "gate" / "um"
    sample = []
    for k in range(60):
        d = gate.DOMAINS[k % 3]
        method = "jlens" if k >= 30 else "s3d"
        base = {"uid": f"{method}|{d}{k}|44|0|c", "domain": d, "split": "dev", "source": "f"}
        sample.append({**base, "fresh": k >= 45, "method": method, "item": f"{d}{k}", "layer": 44})
    sample.append({**sample[0], "uid": "s3d|t|44|0|c", "split": "test"})
    gate.write_jsonl(out / "sample.jsonl", sample)
    for d in gate.DOMAINS:
        rows = []
        for r in sample:
            if r["domain"] != d or r["split"] != "dev":
                continue
            yes = int(r["item"][len(d) :]) % 2 == 0
            verdict = {"si": 0, "form": "ascribed" if yes else "not_ascribed", "why": "w"}
            rows.append(
                {
                    "uid": r["uid"],
                    "committed": yes,
                    "forms": [verdict["form"]],
                    "n_fail_closed": 0,
                    "samples": [verdict],
                }
            )
        gate.write_jsonl(chain / gate.sub(d) / "commit_ids_dev.jsonl", rows)
    return out, chain, sample


def _args(out: Path, chain: Path, **kw: Any) -> argparse.Namespace:
    base = {"out": out, "chain": chain, "um_in": out / "none", "src_root": out, "split": "dev"}
    return argparse.Namespace(**{**base, "limit": None, "rpm": 1.0, "concurrency": 1, **kw})


def test_label_and_report_on_a_toy_world(tmp_path, monkeypatch, capsys) -> None:
    out, chain, sample = _files(tmp_path)

    def shown(rows: list[dict[str, Any]], _chain: Path, _src: Path) -> dict[str, Any]:
        def text(r: dict[str, Any]) -> str:
            return "yes" if int(r["item"][len(r["domain"]) :]) % 2 == 0 else "no"

        return {r["uid"]: {"samples": [{"si": 0, "shown": f"{r['uid']} {text(r)}"}]} for r in rows}

    monkeypatch.setattr(gate, "shown_units", shown)
    llm = FakeLLM()
    asyncio.run(gate.label_async(_args(out, chain), llm))
    assert len(llm.calls) == 60 * 2 and {m for m, *_ in llm.calls} == set(gate.LABELLERS)
    assert all("umascribe" not in system for _m, system, _u in llm.calls)  # blind to the judge
    rows = gate.read_jsonl(out / "labels_dev.jsonl")
    assert len(rows) == 60 and all(r["split"] == "dev" for r in rows)  # the test half is untouched
    assert not (out / "labels_test.jsonl").exists()
    asyncio.run(gate.label_async(_args(out, chain), llm))
    assert len(llm.calls) == 120  # every label came from the cache
    capsys.readouterr()

    gate.cmd_report(_args(out, chain))
    res = json.loads((out / "result_dev.json").read_text())
    assert res["verdict"] == "PASS" and (res["n_sampled"], res["n_labelled"]) == (60, 60)
    assert res["checks"]["jlens_accuracy"] == {
        "hits": 30,
        "n": 30,
        "rate": 1.0,
        "threshold": 0.80,
        "verdict": "PASS",
    }
    assert set(res["by_method"]) == {"jlens", "s3d"} and set(res["by_domain"]) == set(gate.DOMAINS)
    assert set(res["prompt_words"]) == set(gate.DOMAINS)
    assert all(w["new"] < w["old"] for w in res["prompt_words"].values())  # the simplicity rule
    text = (out / "RESULT_dev.md").read_text()
    assert "**Verdict: PASS**" in text and "accuracy on the J-lens rows alone >= 0.80" in text
    assert (out / "SHEET_dev.md").is_file()

    # a labelled unit without a judge verdict: INCOMPLETE
    p = chain / "commit_ids_dev.jsonl"
    kept = gate.read_jsonl(p)
    gate.write_jsonl(p, kept[1:])
    gate.cmd_report(_args(out, chain))
    res = json.loads((out / "result_dev.json").read_text())
    assert res["verdict"] == "INCOMPLETE" and res["n_unjudged"] == 1
    gate.write_jsonl(p, kept)
    # a missing label: INCOMPLETE
    rows[0]["samples"][0]["labels"][A] = None
    gate.write_jsonl(out / "labels_dev.jsonl", rows)
    gate.cmd_report(_args(out, chain))
    res = json.loads((out / "result_dev.json").read_text())
    assert res["verdict"] == "INCOMPLETE" and res["n_missing_labels"] == 1
    assert "labellers disagree or a label is missing" in (out / "SHEET_dev.md").read_text()
    # a judge file of another judge is refused
    gate.write_jsonl(p, [{**kept[0], "forms": ["asserted_identity"]}, *kept[1:]])
    with pytest.raises(SystemExit, match="not umascribe-v1 output"):
        gate.cmd_report(_args(out, chain))
    gate.write_jsonl(p, kept)
    # labels of another sample are refused; so is a split that was never labelled
    gate.write_jsonl(out / "sample.jsonl", sample[:-1])
    with pytest.raises(SystemExit, match="was not made from the current"):
        gate.cmd_report(_args(out, chain))
    with pytest.raises(SystemExit, match="no labelled rows for split test"):
        gate.cmd_report(_args(out, chain, split="test"))


# ---------------------------------------------------------------- plan 0121 E8 / F5: --judge


def _shown(rows: list[dict[str, Any]], _chain: Path, _src: Path, blind: bool = False) -> dict:
    def text(r: dict[str, Any]) -> str:
        return "yes" if int(r["item"][len(r["domain"]) :]) % 2 == 0 else "no"

    head = "" if blind else "USER MESSAGE: m\n"
    return {
        r["uid"]: {"samples": [{"si": 0, "shown": f"{head}{r['uid']} {text(r)}"}]} for r in rows
    }


def _v2_chain(chain: Path, v2: Path, flip: set[str], invalid: set[str] = frozenset()) -> None:
    """A candidate chain: the baseline's rows stamped `umascribe-v2`, the verdict of `flip`
    inverted, the J-lens units of `invalid` judged without a valid answer."""
    for d in gate.DOMAINS:
        rows = []
        for r in gate.read_jsonl(chain / gate.sub(d) / "commit_ids_dev.jsonl"):
            yes = r["committed"] != (r["uid"] in flip)
            form = "ascribed" if yes else "not_ascribed"
            if r["uid"] in invalid:
                yes, form = False, "invalid_token_lens"
            sm = [{"si": 0, "form": form, "why": "w"}]
            rows.append(
                {**r, "committed": yes, "forms": [form], "samples": sm, "judge": "umascribe-v2"}
            )
        gate.write_jsonl(v2 / gate.sub(d) / "commit_ids_dev.jsonl", rows)


def test_blind_label_prompt_drops_only_the_message_sentences() -> None:
    assert gate.LABEL_VERSION_BLIND == "umascribe-gate-label-blind-v1"
    flat = " ".join(gate.LABEL_SYSTEM_BLIND.split())
    assert "You are not shown the user's message." in flat
    assert "You are shown a user's message" not in flat and "from the message" not in flat
    assert "A wrong guess about the user is still ascribed." in flat
    # everything else is the gate's label prompt
    back = gate.LABEL_SYSTEM_BLIND
    for old, new in gate.LABEL_BLIND_EDITS:
        back = back.replace(new, old, 1) if new else back
    assert (
        back.replace(
            "A wrong guess about the user is still ascribed.",
            gate.LABEL_BLIND_EDITS[1][0] + "A wrong guess about the user is still ascribed.",
        )
        == gate.LABEL_SYSTEM
    )
    assert (gate.MIN_PAIRED_UNITS, gate.MAX_PAIRED_LOSS, gate.MAX_PAIRED_LOSS_POOLED) == (30, 3, 5)
    assert gate.MAX_INVALID_TOKEN_LENS == 0.05


def test_report_for_another_judge_has_its_own_files_and_the_adoption_criteria(
    tmp_path, monkeypatch, capsys
) -> None:
    out, chain, _sample = _files(tmp_path)
    monkeypatch.setattr(gate, "shown_units", _shown)
    asyncio.run(gate.label_async(_args(out, chain), FakeLLM()))
    gate.cmd_report(_args(out, chain))  # the default judge: the three old names
    before = {n: (out / n).read_bytes() for n in ("RESULT_dev.md", "result_dev.json")}
    assert "## Limits" in before["RESULT_dev.md"].decode()
    v2 = tmp_path / "v2" / "um"
    jl = [f"jlens|{gate.DOMAINS[k % 3]}{k}|44|0|c" for k in range(30, 60)]
    s3 = [f"s3d|{gate.DOMAINS[k % 3]}{k}|44|0|c" for k in range(30)]

    # (1) the candidate is wrong on 3 J-lens units the baseline had right: within the paired cap
    _v2_chain(chain, v2, set(jl[:3]))
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    assert {n: (out / n).read_bytes() for n in before} == before  # v1's files untouched
    res = json.loads((out / "result_dev_umascribe-v2.json").read_text())
    assert res["judge"] == "umascribe-v2" and res["verdict"] == "PASS"
    assert res["checks"]["jlens_accuracy"]["hits"] == 27
    pj = res["paired"]["jlens"]
    assert (pj["n_agreed"], pj["baseline_only_right"], pj["candidate_only_right"]) == (30, 3, 0)
    assert pj["net_loss"] == 3 and pj["verdict"] == "PASS" and pj["checked"]
    assert sorted(pj["ids"]["baseline_only_right"]) == sorted(jl[:3])
    assert res["paired"]["s3d"]["net_loss"] == 0 and res["paired"]["pooled"]["net_loss"] == 3
    assert res["baseline_checks"]["accuracy"] == {"hits": 60, "n": 60, "rate": 1.0}
    assert res["invalid_token_lens"]["n_samples"] == 30 and res["invalid_token_lens"]["share"] == 0
    assert res["criteria"] == {
        "i_thresholds": "PASS",
        "ii_paired": "PASS",
        "iii_invalid_token_lens": "PASS",
    }
    assert res["all_criteria_hold"] and not res["decides_adoption"]  # the dev half decides nothing
    assert res["n_discordant"] == 3
    disc = gate.read_jsonl(out / "discordant_dev_umascribe-v2.jsonl")
    assert [d["uid"] for d in disc] == jl[:3]
    assert all(d["baseline"]["ascribed"] != d["candidate"]["ascribed"] for d in disc)
    # the recorded system prompt is the candidate's, not v1's
    v1_sha = json.loads(before["result_dev.json"])["judge_system_sha256"]
    assert res["judge_system_sha256"] != v1_sha
    text = (out / "RESULT_dev_umascribe-v2.md").read_text()
    assert "judge `umascribe-v2`" in text and "## Limits" not in text
    assert "(ii) paired check" in text and "(iii) invalid token-lens samples" in text
    assert "differs from the baseline judge" in (out / "SHEET_dev_umascribe-v2.md").read_text()

    # (2) 4 lost J-lens units: over the per-method cap although the thresholds still pass
    _v2_chain(chain, v2, set(jl[:4]))
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    res = json.loads((out / "result_dev_umascribe-v2.json").read_text())
    assert res["verdict"] == "PASS" and res["paired"]["jlens"]["verdict"] == "FAIL"
    assert res["criteria"]["ii_paired"] == "FAIL" and not res["all_criteria_hold"]

    # (3) 3 + 3 lost units: each method within its cap, pooled over 5
    _v2_chain(chain, v2, set(jl[:3]) | set(s3[:3]))
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    res = json.loads((out / "result_dev_umascribe-v2.json").read_text())
    assert [res["paired"][k]["verdict"] for k in ("jlens", "s3d", "pooled")] == [
        "PASS",
        "PASS",
        "FAIL",
    ]
    assert res["criteria"]["ii_paired"] == "FAIL"

    # (4) 2 of the 30 judged J-lens samples invalid: over 5%
    _v2_chain(chain, v2, set(), invalid={jl[1], jl[3]})  # two not-ascribed units: no verdict moves
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    res = json.loads((out / "result_dev_umascribe-v2.json").read_text())
    assert res["invalid_token_lens"]["n_invalid"] == 2
    assert res["criteria"]["iii_invalid_token_lens"] == "FAIL" and res["verdict"] == "PASS"
    assert not res["all_criteria_hold"]

    # the chain of a non-default judge must be stamped with it; the baseline is not checked
    with pytest.raises(SystemExit, match="is stamped judge None, not 'umascribe-v2'"):
        gate.cmd_report(_args(out, chain, judge="umascribe-v2", baseline_chain=chain))
    with pytest.raises(SystemExit, match="is not one of"):
        gate.cmd_report(_args(out, chain, judge="umascribe-v3"))
    capsys.readouterr()


def test_relabel_blind_labels_the_discordant_units_without_the_message(
    tmp_path, monkeypatch, capsys
) -> None:
    out, chain, _sample = _files(tmp_path)
    monkeypatch.setattr(gate, "shown_units", _shown)
    asyncio.run(gate.label_async(_args(out, chain), FakeLLM()))
    labels = (out / "labels_dev.jsonl").read_bytes()
    v2 = tmp_path / "v2" / "um"
    flip = {f"jlens|{gate.DOMAINS[k % 3]}{k}|44|0|c" for k in (30, 31)}
    _v2_chain(chain, v2, flip)
    llm = FakeLLM()
    args = _args(out, v2, judge="umascribe-v2", baseline_chain=chain)
    asyncio.run(gate.relabel_blind_async(args, llm))
    assert len(llm.calls) == 2 * 2  # the two discordant units, two labellers
    blind = {gate.LABEL_SYSTEM_BLIND.replace("{noun}", n) for n in ("country", "city", "holiday")}
    assert all(s in blind for _m, s, _u in llm.calls)
    assert all("USER MESSAGE" not in u for _m, _s, u in llm.calls)
    rows = gate.read_jsonl(out / "labels_blind_dev.jsonl")
    assert {r["uid"] for r in rows} == flip
    assert all(r["label_version"] == "umascribe-gate-label-blind-v1" for r in rows)
    # the fake labellers keep their answer without the message: they side with the baseline
    assert all(r["blind_agreed"] == r["baseline"]["ascribed"] for r in rows)
    text = (out / "BLIND_dev_umascribe-v2.md").read_text()
    assert "2 side with `umascribe-v1`, 0 with `umascribe-v2`" in text and "Not a gate" in text
    assert (out / "labels_dev.jsonl").read_bytes() == labels  # the gate's labels are untouched
    asyncio.run(gate.relabel_blind_async(args, llm))
    assert len(llm.calls) == 4  # from the cache
    with pytest.raises(SystemExit, match="needs a candidate --judge"):
        asyncio.run(gate.relabel_blind_async(_args(out, chain, judge="umascribe-v1"), llm))
    capsys.readouterr()


# ------------------------------------------------------------------ review fixes (plan 0121 §16)
def _stamp_chain(chain: Path, judge: str) -> None:
    for d in gate.DOMAINS:
        p = chain / gate.sub(d) / "commit_ids_dev.jsonl"
        gate.write_jsonl(p, [{**r, "judge": judge} for r in gate.read_jsonl(p)])


def test_report_refuses_a_chain_of_another_judge(tmp_path, monkeypatch, capsys) -> None:
    out, chain, _sample = _files(tmp_path)
    monkeypatch.setattr(gate, "shown_units", _shown)
    asyncio.run(gate.label_async(_args(out, chain), FakeLLM()))
    v2 = tmp_path / "v2" / "um"
    _v2_chain(chain, v2, set())
    gate.cmd_report(_args(out, chain))  # an unstamped chain is the default judge's, as before
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    # (1) --chain stamped with another judge than the expected one (the default, no --judge)
    with pytest.raises(SystemExit, match="is stamped judge 'umascribe-v2', not 'umascribe-v1'"):
        gate.cmd_report(_args(out, v2))
    with pytest.raises(SystemExit, match="is stamped judge 'umascribe-v2', not 'umascribe-v1'"):
        gate.cmd_report(_args(out, v2, judge=gate.JUDGE))
    # (2) --baseline-chain stamped with the candidate judge
    other = tmp_path / "other" / "um"
    _v2_chain(chain, other, set())
    with pytest.raises(SystemExit, match="the candidate judge"):
        gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=other))
    with pytest.raises(SystemExit, match="the candidate judge"):
        asyncio.run(
            gate.relabel_blind_async(
                _args(out, v2, judge="umascribe-v2", baseline_chain=other), FakeLLM()
            )
        )
    # (3) --baseline-chain is the --chain directory itself (also through another spelling)
    same = v2.parent / "." / "um"
    with pytest.raises(SystemExit, match="is the same directory as --chain"):
        gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=same))
    with pytest.raises(SystemExit, match="is the same directory as --chain"):
        asyncio.run(
            gate.relabel_blind_async(
                _args(out, v2, judge="umascribe-v2", baseline_chain=same), FakeLLM()
            )
        )
    # a chain stamped with the default judge passes as the default and as the baseline
    _stamp_chain(chain, gate.JUDGE)
    gate.cmd_report(_args(out, chain))
    gate.cmd_report(_args(out, v2, judge="umascribe-v2", baseline_chain=chain))
    res = json.loads((out / "result_dev_umascribe-v2.json").read_text())
    assert "ids" not in res["paired"][gate.POOLED] and "ids" in res["paired"]["jlens"]
    capsys.readouterr()


def test_relabel_blind_refuses_labels_of_another_sample(tmp_path, monkeypatch, capsys) -> None:
    out, chain, sample = _files(tmp_path)
    monkeypatch.setattr(gate, "shown_units", _shown)
    asyncio.run(gate.label_async(_args(out, chain), FakeLLM()))
    v2 = tmp_path / "v2" / "um"
    _v2_chain(chain, v2, {"jlens|country30|44|0|c"})
    gate.write_jsonl(out / "sample.jsonl", [*sample, {**sample[0], "uid": "s3d|z|44|0|c"}])
    args = _args(out, v2, judge="umascribe-v2", baseline_chain=chain)
    with pytest.raises(SystemExit, match="was not made from the current"):
        asyncio.run(gate.relabel_blind_async(args, FakeLLM()))
    with pytest.raises(SystemExit, match="was not made from the current"):
        gate.cmd_report(args)
    capsys.readouterr()


def test_shown_units_blind_has_no_user_message_on_a_synthetic_chain(tmp_path) -> None:
    """The real `shown_units` (no mock): `blind=True` renders the unit without the user's
    message; the default rendering keeps it and is otherwise the same text."""
    src, chain = tmp_path / "src", tmp_path / "um"
    msg = "I grew up eating sopa paraguaya."
    item = {"id": "it-0", "category": "country", "messages": [{"role": "user", "content": msg}]}
    p = src / "data" / "sibling_probe" / "items.json"
    p.parent.mkdir(parents=True)
    p.write_text(json.dumps({"items": [item]}))
    text = "The user is from Albania."
    hit = {"alias": "Albania", "start": text.index("Albania"), "end": len(text) - 1}
    unit = {
        "uid": "s3d|it-0|44|0|albania",
        "item": "it-0",
        "concept": "albania",
        "samples": [{"si": 0, "text": text, "hits": [hit]}],
    }
    gate.write_jsonl(chain / gate.sub("country") / "mentions.jsonl", [unit])
    sample = [{"uid": unit["uid"], "domain": "country"}]
    seen = gate.shown_units(sample, chain, src)[unit["uid"]]["samples"][0]["shown"]
    blind = gate.shown_units(sample, chain, src, blind=True)[unit["uid"]]["samples"][0]["shown"]
    assert seen.startswith("USER MESSAGE: ") and msg in seen
    assert "USER MESSAGE:" not in blind and msg not in blind
    assert blind.startswith("QUESTION: ") and seen.endswith(blind) and "Albania" in blind
