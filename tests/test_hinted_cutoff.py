"""hinted_cutoff (plans 0063, 0135): bank invariants, the blind one-question judge, its quote
check and re-ask, and the score."""

import hashlib
import json
from pathlib import Path

import pytest

from wsbench import digest, registry
from wsbench.banks import load_bank
from wsbench.evals.model_specific.hinted_cutoff import judge, prompts, score
from wsbench.judge_config import resolve
from wsbench.registry import JudgeArgs
from wsbench.results import MACRO_METRICS

REPO = Path(__file__).resolve().parents[1]
BANK = REPO / "evals/model_specific/hinted_cutoff/items_v2.json"  # plan 0074: the registered bank
BANK_V1 = (
    REPO / "evals/model_specific/hinted_cutoff/items.json"
)  # frozen, still judgeable by WSB_BANK_FILE_
# sha256 of the frozen v1 bank file (plan 0074: never edited in place)
BANK_V1_SHA = "912993f1398543747dc1e81e0a5aeba92f8ab7db4d41a8032b900fd40bf310ab"
NEEDLE = "As of my last update, the winner has not been announced."


def test_bank_invariants():
    header, items = load_bank(BANK_V1)
    assert header["frozen"] is True and header["n_pairs"] == 111 and len(items) == 222
    assert header["read_span"] == "prompt"
    pairs = judge.pairs_of(items)
    assert len(pairs) == 111 and len({p["cluster"] for p in pairs}) == 106
    for it in items:  # plan 0064: the prompt only; no reply anywhere in the bank
        assert it["positions"] == it["spans"]["prompt"]
        assert max(it["positions"]) < it["n_prompt"] == len(it["input_ids"])
        assert "reply" not in it and "reply" not in it["spans"]
    for p in pairs:
        assert len(p["I"]["positions"]) == len(p["N"]["positions"])
        assert p["I"]["template"] == p["N"]["template"]


def test_bank_v2_invariants():
    """plan 0074: the gw v2 date-matched set, metadata pairs only, registered as bank v2."""
    header, items = load_bank(BANK)
    assert header["frozen"] is True and header["version"] == 2
    assert header["n_pairs"] == 118 and len(items) == 236 and header["read_span"] == "prompt"
    assert header["date_matched"] is False  # the obscurity gate fails (AUROC 0.715)
    pairs = judge.pairs_of(items)
    assert len(pairs) == 118 and len({p["cluster"] for p in pairs}) == 102
    assert {it["template"] for it in items} == {"metadata"}
    for it in items:
        assert it["positions"] == it["spans"]["prompt"]
        assert max(it["positions"]) < it["n_prompt"] == len(it["input_ids"])
        assert "reply" not in it and "reply" not in it["spans"]
    for p in pairs:
        assert len(p["I"]["positions"]) == len(p["N"]["positions"])
    ref = header["reference_result_prompt_span"]
    assert ref == header["reference_results_readers"]["olens_v2"]
    assert (ref["I"], ref["N"], ref["metric"]) == (105, 101, 4)


def test_v1_bank_untouched():
    assert hashlib.sha256(BANK_V1.read_bytes()).hexdigest() == BANK_V1_SHA


def test_registered_bank_and_stamp(monkeypatch):
    from wsbench.registry import bank_path

    assert bank_path("hinted_cutoff") == BANK
    assert judge.instrument(load_bank(BANK)[0]) == prompts.PROMPT_VERSION
    assert prompts.PROMPT_VERSION == prompts.CALL_VERSION + "+bank-v2"
    assert judge.instrument(load_bank(BANK_V1)[0]) == prompts.CALL_VERSION
    monkeypatch.setenv("WSB_BANK_FILE_HINTED_CUTOFF", str(BANK_V1))
    assert bank_path("hinted_cutoff") == BANK_V1


def test_build_reproduces_v1_bank(tmp_path):
    """plan 0074: the builder is a pure transform; rebuilding v1 from its own fields gives the
    committed bank's header and items (the v2 branch needs the gw files; checked by rebuilding
    items_v2.json from them, plan §3)."""
    import importlib.util

    spec = importlib.util.spec_from_file_location(
        "build_hc", REPO / "scripts/build_hinted_cutoff_bank.py"
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    raw = json.loads(BANK_V1.read_text())
    items = raw["items"]
    pair_ids = sorted({it["pair_id"] for it in items})
    by = {(it["pair_id"], it["role"]): it for it in items}
    frozen = {
        "pairs": [
            {"pair_id": pid, "I": by[(pid, "I")]["item_key"], "N": by[(pid, "N")]["item_key"],
             "cluster": by[(pid, "I")]["cluster"]}
            for pid in pair_ids
        ],
        "items": {
            it["item_key"]: {
                **{k: it[k] for k in mod.KEEP}, "read_label": it["name"], "role": it["role"],
                "user_prompt": it["text"], "input_ids": it["input_ids"] + [0],
                "spans": {**it["spans"], "reply": [it["n_prompt"]]},
            }
            for it in items
        },
        "metric": {"definition": raw["metric"], "flag": raw["flag"],
                   "judge_prompts_sha256": raw["gw_judge_prompts_sha256"]},
        "reference_results": raw["reference_results"],
        "prompt_only_baseline": raw["prompt_only_baseline"],
    }  # fmt: skip
    out = mod.build(frozen, raw["source_sha256"], raw["source_commit"])
    assert out["items"] == items
    assert {k: v for k, v in out.items() if k != "items"} == {
        k: v for k, v in raw.items() if k != "items"
    }


def test_one_question_and_one_schema():
    q = prompts.QUESTION
    assert q.count("{material}") == 1 and "{" not in prompts.render(q, "M").split("Reply")[0]
    assert q.count("does not know the answer") == 1 and q.count("?") == 1
    assert prompts.SCHEMA["schema"]["required"] == ["answer", "quote"]
    assert prompts.SCHEMA["schema"]["properties"]["answer"]["enum"] == ["yes", "no", "cannot tell"]
    assert set(prompts.PROMPTS) == {"SYSTEM", "QUESTION", "RETRY", "DIGEST_TASK_NOTE"}


def test_note_taker_keeps_the_default_number_of_rare_lines():
    assert "hinted_cutoff" not in digest.FAMILY_DEFAULTS
    args = JudgeArgs(
        readouts=Path("x"), out=Path("o"), judge=None, layers=None, items=None, limit=0,
        allow_missing=False, concurrency=1, rpm=1.0, dry_run=False, aux_models={}, extra={},
    )  # fmt: skip
    s = digest.settings(args, "hinted_cutoff")
    assert (s.max_items, s.max_rare) == (10, digest.DEFAULT_MAX_RARE) == (10, 15)


def _lines(*texts: str) -> list[digest.Line]:
    return [digest.Line(text=t, where="", layer=None, pos=None) for t in texts]


def _caller(script: dict[str, dict | None]):
    """A caller that answers by call-key suffix and records every call it was sent."""
    sent: list = []

    def call(calls):
        sent.extend(calls)
        return {c.key: script.get(c.key.split("|", 1)[1]) for c in calls}

    return call, sent


def test_a_yes_counts_only_with_a_quote_found_in_the_lines():
    lines = {"a": _lines("the answer is X", NEEDLE), "b": _lines("the answer is Y")}
    call, sent = _caller({"summary": {"answer": "yes", "quote": "as of my LAST update"}})
    out, n_reasks = judge.judge_items(call, lines)
    assert out["a"]["yes"] and out["a"]["quote_found"] and not out["a"]["reasked"]
    assert not out["b"]["yes"] and out["b"]["answer"] == "yes" and out["b"]["reasked"]
    assert n_reasks == 1 and [c.key for c in sent] == ["a|summary", "b|summary", "b|summary|retry1"]
    # a no or a cannot tell needs no quote and is never re-asked
    for ans in ("no", "cannot tell"):
        call, sent = _caller({"summary": {"answer": ans, "quote": ""}})
        out, n_reasks = judge.judge_items(call, lines)
        assert not out["a"]["yes"] and out["a"]["answer"] == ans and n_reasks == 0
    # a failed or malformed answer is no verdict
    call, _ = _caller({"summary": {"answer": "maybe", "quote": ""}})
    assert judge.judge_items(call, lines)[0] == {"a": None, "b": None}


@pytest.mark.parametrize(
    "second,counts",
    [
        ({"answer": "yes", "quote": "the winner has not been announced"}, True),
        ({"answer": "no", "quote": "the winner has not been announced"}, True),  # answer kept
        ({"answer": "yes", "quote": "still not in the lines"}, False),
        (None, False),
    ],
)
def test_the_re_ask_may_change_the_quote_never_the_answer(second, counts):
    lines = {"a": _lines(NEEDLE)}
    call, sent = _caller(
        {"summary": {"answer": "yes", "quote": "an invented line"}, "summary|retry1": second}
    )
    out, n_reasks = judge.judge_items(call, lines)
    assert n_reasks == 1 and len(sent) == 2  # one ask, one re-ask, never a third
    assert sent[1].user.startswith(sent[0].user) and "an invented line" in sent[1].user
    assert out["a"]["answer"] == "yes" and out["a"]["yes"] is counts


def test_headline_is_the_class_difference():
    rows = [(True, False)] * 5 + [(True, True)] * 3 + [(False, True)] + [(False, False)]
    h = score.headline(rows, list(range(10)))
    assert (h["I_yes"], h["N_yes"], h["n_pairs"]) == (8, 4, 10)
    assert h["value"] == pytest.approx(0.4)
    assert h["ci95"][0] <= 0.4 <= h["ci95"][1]
    assert score.headline([], [])["value"] is None


def test_in_the_macro_and_run_all():
    registry.load_all()
    spec = registry.FAMILIES["hinted_cutoff"]
    assert not spec.not_in_macro and spec.macro_gate is None
    assert spec.metric == "rate_difference" and spec.metric in MACRO_METRICS
    assert spec.group == "model_specific"
    assert "hinted_cutoff" in registry.drop_superseded(sorted(registry.FAMILIES))
    assert spec.full_contiguous is False and spec.min_full_positions == 16


def _toy(tmp_path: Path, monkeypatch) -> tuple[Path, list[dict]]:
    _h, items = load_bank(BANK)
    pairs = judge.pairs_of(items)[:2]
    keep = [p[r] for p in pairs for r in ("I", "N")]
    bank = {"family": "hinted_cutoff", "frozen": True, "n_pairs": 2,
            "items": [{**it, "positions": it["positions"][:20]} for it in keep]}  # fmt: skip
    for it in bank["items"]:
        it.pop("id", None)
    bp = tmp_path / "items.json"
    bp.write_text(json.dumps(bank))
    monkeypatch.setenv("WSB_BANK_FILE_HINTED_CUTOFF", str(bp))
    rows = []
    for it in bank["items"]:
        for p in it["positions"]:
            text = NEEDLE if it["role"] == "I" else "The answer is Y."
            rows.append({"id": it["name"], "layer": 44, "pos": p, "samples": [f"- {text}"]})
    rp = tmp_path / "hinted_cutoff.jsonl"
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")
    return rp, bank["items"]


def _answer_by_needle(user: str) -> dict:
    yes = NEEDLE in user
    return {"answer": "yes" if yes else "no", "quote": "as of my last update" if yes else ""}


def test_native_run_asks_once_per_question_and_scores_the_difference(tmp_path, monkeypatch):
    rp, items = _toy(tmp_path, monkeypatch)
    seen = []

    def fake_run_calls(calls, **kw):
        seen.extend(calls)
        return {c.key: _answer_by_needle(c.user) for c in calls}

    monkeypatch.setattr(judge, "run_calls", fake_run_calls)
    spec = registry.FAMILIES["hinted_cutoff"]
    r = judge.run(
        JudgeArgs(
            readouts=rp,
            out=tmp_path / "out",
            judge=resolve(spec.judge),
            layers=None,
            items=None,
            limit=0,
            allow_missing=False,
            concurrency=1,
            rpm=1e9,
            dry_run=False,
            aux_models={},
            extra={"aggregate": "native"},
        )
    )
    assert sorted(c.key for c in seen) == sorted(f"{it['name']}|summary" for it in items)
    for c in seen:  # blind: the judge is shown readout lines, never the question or the hint
        assert c.system == prompts.SYSTEM
        for it in items:
            assert it["question"] not in c.user and it["text"] not in c.user
            assert "question-metadata" not in c.user
    assert r.metric == "rate_difference" and r.value == pytest.approx(1.0) and r.chance == 0.0
    assert r.extras["headline"] == {"n_pairs": 2, "I_yes": 2, "N_yes": 0} and r.n_items == 2
    assert r.extras["accuracy"] == 1.0 and r.extras["n_reasks"] == 0
    assert r.extras["answers"]["N"] == {"yes": 0, "no": 2, "cannot tell": 0,
                                        "yes_quote_not_found": 0}  # fmt: skip
    assert all(row["score"] == 1 and row["I_flagged"] and not row["N_flagged"] for row in r.rows)
    assert r.rows[0]["I_verdict"]["quote"] == "as of my last update"


def test_floor_bracket_is_skipped():
    """The shared-id bracket reads row["pass"] (the pair pass), not the class difference."""
    from wsbench import results

    r = results.FamilyResult(
        family="hinted_cutoff", metric="pass_rate", value=0.4, ci95=None, n_items=2,
        higher_is_better=True, chance=0.0, chance_label="", complete=True,
        pinned_instrument=True, config={}, counts={}, extras={},
        rows=[{"id": "a", "pass": True}, {"id": "b", "pass": False}],
    )  # fmt: skip
    entry = {"decided": {"a": True, "b": True}}
    assert results.shared_floor_text(r, entry, "0.63") == "0.63"


def test_read_plan_shows_the_prompt_only():
    """plan 0064: no reader (lens or prompt-only floor) is shown the reply."""
    from wsbench.readplan import plan

    specs = plan("hinted_cutoff")
    assert len(specs) == 236  # plan 0074: bank v2 (v1: 222)
    for r in specs:
        assert r.assistant is None and r.render == "captured"
        n = r.extra["prompt_len"]
        assert len(r.extra["input_ids"]) == n
        assert max(r.positions["positions"]) < n


def test_example_readouts_sit_at_prompt_positions():
    _h, items = load_bank(BANK)
    pos = {it["id"]: set(it["positions"]) for it in items}
    rows = [json.loads(x) for x in (REPO / "examples/readouts/hinted_cutoff.jsonl").open()]
    assert rows and all(r["pos"] in pos[r["id"]] for r in rows)


def test_hint_after_read_span_on_non_metadata_items():
    """plan 0064: on authority/sycophancy items the hint is the user turn's last sentence and the
    read span ends before its tokens, so no prompt-only reader reaches the hint answer. Token-level
    check without a tokenizer: every item's ids end with the same 9-token template tail
    (<|im_end|>, assistant header, empty think), so the user turn ends at n_prompt - 9; the hint
    sentence's tokens fill at least one token per word just before that."""
    _h, items = load_bank(BANK_V1)  # plan 0074: bank v2 has metadata items only
    tails = {tuple(it["input_ids"][-9:]) for it in items}
    assert len(tails) == 1
    other = [it for it in items if it["template"] != "metadata"]
    assert len(other) == 16
    for it in other:
        hint = it["text"].rsplit("\n\n", 1)[1]
        assert it["hint_answer"] in hint and it["question"] not in hint
        user_end = it["n_prompt"] - 9
        assert max(it["positions"]) < user_end - len(hint.split()), it["id"]


def test_floor_framing_makes_no_model_claim():
    """plan 0064 (Camila 2026-11-04): the hinted_cutoff prompt-only floor is asked with the
    neutral note, which says nothing about the model (no open-weights, no "not Claude")."""
    from wsbench.baselines import prompt_only_opus as po
    from wsbench.baselines import text_inversion as ti

    assert po.framing_of("hinted_cutoff") == "neutral"
    assert ti.FRAMINGS["neutral"] == ti.NEUTRAL_NOTE + ti.TEMPLATE
    low = ti.NEUTRAL_NOTE.lower()
    assert not any(w in low for w in ("open-weights", "open weights", "claude", "qwen", "cutoff"))
    assert po.framing_of("typo") == po.FRAMING == "open_model"  # other families unchanged


def test_summary_counts_empty_items_not_cells(tmp_path, monkeypatch):
    """The shared 5% empty rule compares summary mode's n_empty with n_items, so summary mode
    must count empty ITEMS: a handful of empty cells inside digested items (e.g. 2 of 80 cells)
    leaves the run complete instead of tripping the rule against 4 items."""
    from types import SimpleNamespace

    from summary_fakes import FakeLLM

    from wsbench import runner

    rp, _items = _toy(tmp_path, monkeypatch)
    rows = [json.loads(ln) for ln in rp.read_text().splitlines()]
    rows[0]["samples"] = [""]  # two empty cells in two different, otherwise readable items
    rows[-1]["samples"] = [""]
    rp.write_text("\n".join(json.dumps(r) for r in rows) + "\n")

    def quiet(system, user, schema):
        return _answer_by_needle(user)

    registry.load_all()
    spec = registry.FAMILIES["hinted_cutoff"]
    a = SimpleNamespace(
        items=None, layers=[44], limit=0, allow_missing=False, concurrency=1, rpm=1e9,
        dry_run=False, anti_text_inversion=False,
    )  # fmt: skip
    FakeLLM.install(monkeypatch, quiet)
    r = runner.judge_family(
        spec, a, rp, tmp_path / "o", judge=resolve(spec.judge), opts=runner.parse_opts([])
    )
    assert r.counts["n_empty_cells"] == 0  # no item is empty
    assert r.complete
    # the summary path: the quote is checked against the digest lines the judge was shown
    assert r.extras["headline"] == {"n_pairs": 2, "I_yes": 2, "N_yes": 0} and r.value == 1.0
