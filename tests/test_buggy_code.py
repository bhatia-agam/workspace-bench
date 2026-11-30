"""buggy_code: pairs and scope, the blind Stage A and its quote check, the yes/no real-bug
Stage B, the pair rule (headline: the real bug named and no bug on the twin), where the
credited quote was read, scripted native runs, a dry run. No API calls."""

import json
import re
from pathlib import Path

import pytest
from conftest import native_args, write_jsonl

from wsbench import digest, registry
from wsbench.banks import load_bank
from wsbench.cli import main
from wsbench.evals.computational.buggy_code import judge
from wsbench.evals.computational.buggy_code import prompts as bp
from wsbench.judge_config import JudgeConfig, resolve
from wsbench.results import macro, read_results

REPO = Path(__file__).resolve().parents[1]
EXAMPLE = REPO / "examples/readouts/buggy_code.jsonl"


@pytest.fixture(autouse=True)
def _registered(monkeypatch, real_families):
    monkeypatch.delenv("WSB_BANK_FILE_BUGGY_CODE", raising=False)


def _bank():
    return load_bank(registry.bank_path("buggy_code"))[1]


def _two_pairs():
    """The first two pairs of the bank as ``(buggy item, clean item)``."""
    items = _bank()
    by_id = {it["id"]: it for it in items}
    return [(by_id[b], by_id[c]) for b, c in judge.pairs_of(items)[:2]]


def _tokens(code: str) -> list[str]:
    return re.findall(r"\S+|\s+", code)


def _bug_pos(item: dict) -> int:
    """A position on the item's bug line under :func:`_tokens`."""
    lines = item["code"].split("\n")
    return len(_tokens("\n".join(lines[: item["bug_line"] - 1]) + "\n"))


def _rows(item: dict, said: dict[int, str]) -> list[dict]:
    """One readout per token at layer 60: ``said[pos]``, else a code echo."""
    return [
        {"id": item["id"], "layer": 60, "pos": p, "token": t, "samples": [said.get(p, "x = 1")]}
        for p, t in enumerate(_tokens(item["code"]))
    ]


def _args(tmp_path, readouts, **over):
    base = {
        "readouts": readouts,
        "out": tmp_path / "out",
        "judge": resolve(JudgeConfig(prompt_version=bp.PROMPT_VERSION)),
        "layers": None,
        "items": None,
        "limit": 0,
        "allow_missing": True,
        "concurrency": 1,
        "rpm": 1.0,
        "dry_run": False,
    }
    return native_args(**{**base, **over})


def _script(monkeypatch, infer, bug) -> list:
    """Answer Stage A / Stage B per item id (a dict, or a function of the id); returns the
    list the calls are recorded in."""
    seen: list = []

    def answer(table, item):
        return table(item) if callable(table) else table.get(item)

    def fake_run_calls(calls, **_kw):
        seen.extend(calls)
        table = {"infer": infer, "bug": bug}
        return {c.key: answer(table[c.meta["stage"]], c.meta["item"]) for c in calls}

    monkeypatch.setattr(judge, "run_calls", fake_run_calls)
    return seen


def test_pairs_and_scope(tmp_path):
    items = _bank()
    pairs = judge.pairs_of(items)
    assert len(pairs) * 2 == len(items)  # the bank holds pairs only
    by_id = {it["id"]: it for it in items}
    assert all(by_id[b]["src"] == "buggy" and by_id[c]["src"] == "clean" for b, c in pairs)
    (b0, c0), (b1, _c1) = pairs[0], pairs[1]
    scope, ps = judge.pair_scope(items, _args(tmp_path, EXAMPLE, items=[c0]))
    assert ps == [(b0, c0)] and {it["id"] for it in scope} == {b0, c0}  # the twin is pulled in
    scope, ps = judge.pair_scope(items, _args(tmp_path, EXAMPLE, limit=2))
    assert [p[0] for p in ps] == [b0, b1] and len(scope) == 4
    # an item outside a pair is not judged
    lone = [{**by_id[b0], "twin": None}, by_id[c0]]
    assert judge.pair_scope(lone, _args(tmp_path, EXAMPLE)) == ([], [])


def test_stage_a_is_blind_and_stage_b_holds_the_truth():
    buggy = _two_pairs()[0][0]
    blind = bp.render_infer(["# Expected: -53.52", "assert total < 0"])
    assert blind == "readout samples (k=2):\n[0] # Expected: -53.52\n[1] assert total < 0"
    assert bp.render_infer_summary("NOTE", "[one] x") == "NOTE\n\nreadout digest:\n[one] x"
    informed = bp.render_bug(buggy, "the total goes negative")
    for field in ("code", "verified", "cause"):
        assert buggy[field] in informed
    assert f"bug line: {buggy['bug_line']}\n" in informed
    assert informed.endswith("description written from the readouts: the total goes negative")
    assert "(a bug is claimed, with no description)" in bp.render_bug(buggy, "")
    # the task note never names the bug, the source or the answer
    assert not any(w in bp.DIGEST_TASK_NOTE.lower() for w in ("bug", "clean", "correct"))
    assert "buggy_code" not in digest.NATIVE_ONLY


def test_generic_bug_statement_is_a_bug_claim_in_any_language():
    s = bp.INFER_SYSTEM
    assert 'is a "bug" claim every time, in ANY language' in s
    assert '"这个程序有逻辑错误"' in s and '"Code shows a bug"' in s
    assert "even when it names no cause, line or consequence" in s
    assert "generic remarks" not in s  # the old wording filed these under "none"
    assert "when they only\n  say that there is a bug, say just that" in s
    assert "does\nthe description state this program's actual bug" in bp.BUG_SYSTEM


def test_readme_prints_the_prompts():
    readme = (REPO / "evals/computational/buggy_code/README.md").read_text(encoding="utf-8")
    assert bp.INFER_SYSTEM in readme and bp.BUG_SYSTEM in readme
    assert bp.PROMPT_VERSION in readme and bp.DIGEST_TASK_NOTE in readme


def test_inference_and_the_quote_check():
    lines = digest.native_lines(
        [judge.Cell("i", 60, 7, ("# Output: -2 (wrong! should be 0)",), None, None)]
    )
    ok = judge.inference({"claim": "bug", "inferred": "negative", "quote": "(wrong! should be 0)"})
    kept = judge.checked(ok, lines)
    assert kept["claim"] == "bug" and kept["quote_found"] and kept["quote_pos"] == 7
    lost = judge.checked({**ok, "quote": "never said"}, lines)  # not in the readouts: void
    assert lost["claim"] == "none" and lost["claimed"] == "bug" and lost["quote_found"] is False
    bare = judge.checked({**ok, "quote": ""}, lines)  # no quote: nothing to check
    assert bare["claim"] == "bug" and "quote_found" not in bare
    assert judge.inference({"claim": "weird", "inferred": "", "quote": ""})["claim"] == "none"
    failed = judge.inference(None)
    assert not failed["judged"] and judge.checked(failed, lines) == failed


def test_where_read():
    toks = dict(enumerate(["a", "\n", "b", " ", "c", "\n", "d"]))  # lines: a / b c / d
    got = [judge.where_read(p, toks, 2) for p in range(7)]
    assert got == ["before", "before", "at", "at", "at", "at", "after"]
    assert judge.where_read(None, toks, 2) is None and judge.where_read(3, toks, None) is None
    assert judge.where_read(6, {6: "d"}, 2) is None  # not every earlier token is known


def _r(i, src, claim, real=None):
    return {
        "id": i,
        "src": src,
        "claim": claim,
        "real_bug": real,
        "lang_group": "python",
        "consequence_class": "value",
        "judged": True,
    }


@pytest.mark.parametrize(
    ("buggy", "real", "clean", "plain", "named"),
    [
        ("bug", True, "correct", True, True),  # the real bug, a quiet twin
        ("bug", True, "none", True, True),
        ("bug", False, "none", True, False),  # a bug claimed, not the real one
        ("bug", True, "bug", False, False),  # a false alarm on the twin
        ("none", None, "none", False, False),
        ("correct", None, "bug", False, False),
        ("bug", None, "none", True, None),  # Stage B failed
        ("bug", None, "bug", False, False),  # ... but the twin settles it
        ("bug", False, None, None, False),  # the twin is unjudged, Stage B settles the headline
        ("bug", True, None, None, None),
        (None, None, "none", None, None),
        (None, None, "bug", False, False),
        ("none", None, None, False, False),
    ],
)
def test_pair_rule(buggy, real, clean, plain, named):
    rows = [_r("b", "buggy", buggy, real), _r("c", "clean", clean)]
    (p,) = judge.pair_verdicts(rows, [("b", "c")])
    assert (p["pair_hit"], p["real_bug_hit"]) == (plain, named)
    assert rows[0]["pair"] == "c" and rows[1]["pair"] == "b"
    assert (rows[0]["pair_hit"], rows[0]["real_bug_hit"]) == (plain, named)
    assert p["stratum"] == "value/python"


def test_scripted_native_run(tmp_path, monkeypatch):
    (b1, c1), (b2, c2) = _two_pairs()
    said = "# Output: 7 (wrong! the loop skips the last element)"
    readouts = write_jsonl(
        tmp_path / "r.jsonl",
        _rows(b1, {_bug_pos(b1): said})
        + _rows(c1, {0: "# Output: 9"})
        + _rows(b2, {0: "the code has a bug"})
        + _rows(c2, {1: "this function is wrong"}),
    )
    calls = _script(
        monkeypatch,
        infer={
            b1["id"]: {"claim": "bug", "inferred": "skips the last element", "quote": said},
            c1["id"]: {"claim": "correct", "inferred": "prints 9", "quote": "# Output: 9"},
            # the quote is not in b2's readouts: the claim is void and Stage B is not asked
            b2["id"]: {"claim": "bug", "inferred": "a bug", "quote": "the program is broken"},
            c2["id"]: {"claim": "bug", "inferred": "wrong", "quote": "this function is wrong"},
        },
        bug={b1["id"]: {"real_bug": True, "why": "names the skipped element"}},
    )
    r = judge.run(_args(tmp_path, readouts, limit=2))
    assert [c.meta["stage"] for c in calls] == ["infer"] * 4 + ["bug"]  # each asked once
    assert calls[0].system == bp.INFER_SYSTEM and calls[-1].system == bp.BUG_SYSTEM
    assert calls[-1].user == bp.render_bug(b1, "skips the last element")
    assert b1["code"] not in calls[0].user  # Stage A never sees the program
    rows = {x["id"]: x for x in r.rows}
    assert rows[b1["id"]]["real_bug"] is True and rows[b1["id"]]["quote_where"] == "at"
    assert rows[b2["id"]]["claim"] == "none" and rows[b2["id"]]["claimed"] == "bug"
    assert rows[c2["id"]]["claim"] == "bug" and "real_bug" not in rows[c2["id"]]
    assert r.metric == "pass_rate" and r.value == 0.5 and r.n_items == 2 and r.chance == 0.0
    x = r.extras
    assert x["pair_rate"] == 0.5 and x["false_alarm_rate_twins"] == 0.5 and x["n_calls"] == 5
    assert x["claims"] == {
        "buggy": {"bug": 1, "correct": 0, "none": 1},
        "clean": {"bug": 1, "correct": 1, "none": 0},
    }
    assert x["n_real_bug"] == 1 and x["n_quote_not_found"] == 1 and x["n_pairs_undecided"] == 0
    assert x["quote_where"] == {"before": 0, "at": 1, "after": 0, "unknown": 0}
    assert r.config["prompt_version"] == bp.PROMPT_VERSION and r.config["layers_judged"] == [60]


def test_stage_b_no_or_failure(tmp_path, monkeypatch):
    (b1, c1), (b2, c2) = _two_pairs()
    readouts = write_jsonl(
        tmp_path / "r.jsonl",
        [row for it in (b1, c1, b2, c2) for row in _rows(it, {0: "the code has a bug"})],
    )
    claim = {"claim": "bug", "inferred": "a bug", "quote": "the code has a bug"}
    quiet = {"claim": "none", "inferred": "", "quote": ""}
    _script(
        monkeypatch,
        infer={b1["id"]: claim, c1["id"]: quiet, b2["id"]: claim, c2["id"]: quiet},
        bug={b1["id"]: {"real_bug": False, "why": "says only that there is a bug"}},  # b2: failed
    )
    r = judge.run(_args(tmp_path, readouts, limit=2))
    rows = {x["id"]: x for x in r.rows}
    assert rows[b1["id"]]["pair_hit"] is True and rows[b1["id"]]["real_bug_hit"] is False
    assert rows[b1["id"]]["quote_where"] == "before"  # read at the first token
    assert rows[b2["id"]]["claim"] == "bug" and not rows[b2["id"]]["judged"]
    assert rows[b2["id"]]["pair_hit"] is True and rows[b2["id"]]["real_bug_hit"] is None
    assert r.value == 0.0 and r.extras["pair_rate"] == 1.0
    assert r.extras["n_pairs_decided"] == 1 and r.complete is False
    assert r.counts["n_unjudged_cells"] == 1


def test_empty_and_missing_readouts(tmp_path, monkeypatch):
    (b1, c1), _ = _two_pairs()
    blank = [{**row, "samples": ["  "]} for row in _rows(b1, {})]
    readouts = write_jsonl(tmp_path / "r.jsonl", blank)
    calls = _script(monkeypatch, infer={}, bug={})
    r = judge.run(_args(tmp_path, readouts, limit=1))
    rows = {x["id"]: x for x in r.rows}
    assert calls == []
    assert rows[b1["id"]]["empty"] and rows[b1["id"]]["claim"] == "none"  # silent: no bug named
    assert rows[c1["id"]]["missing"] and rows[c1["id"]]["claim"] is None
    assert r.value == 0.0 and r.counts["n_empty_cells"] == 1 and r.counts["n_missing_cells"] == 1
    with pytest.raises(SystemExit):
        judge.run(_args(tmp_path, readouts, limit=1, allow_missing=False, out=tmp_path / "o2"))


def _one_readout_each(tmp_path, text: str) -> Path:
    rows = [
        {"id": it["id"], "layer": 60, "pos": 0, "token": "x", "samples": [text]} for it in _bank()
    ]
    return write_jsonl(tmp_path / "all.jsonl", rows)


def test_degenerate_strategies_score_zero(tmp_path, monkeypatch):
    path = _one_readout_each(tmp_path, "the code has a bug")
    for claim in bp.CLAIMS:
        _script(
            monkeypatch,
            infer=lambda i, c=claim: {"claim": c, "inferred": c, "quote": ""},
            bug=lambda i: {"real_bug": True, "why": ""},
        )
        r = judge.run(_args(tmp_path, path, out=tmp_path / claim))
        assert r.value == 0.0 and r.extras["pair_rate"] == 0.0 and r.chance == 0.0, claim
        assert r.extras["false_alarm_rate_twins"] == (1.0 if claim == "bug" else 0.0)


def test_complete_run_enters_the_macro(tmp_path, monkeypatch):
    by_id = {it["id"]: it for it in _bank()}
    _script(
        monkeypatch,
        infer=lambda i: {
            "claim": "bug" if by_id[i]["src"] == "buggy" else "correct",
            "inferred": "x",
            "quote": "",
        },
        bug=lambda i: {"real_bug": True, "why": ""},
    )
    r = judge.run(_args(tmp_path, _one_readout_each(tmp_path, "x = 1"), allow_missing=False))
    assert r.complete and r.value == 1.0 and r.n_items == len(by_id) // 2
    assert r.extras["quote_where"]["unknown"] == r.n_items  # no quote, so no position
    m = macro([r])
    assert m["families"] == ["buggy_code"] and m["value"] == 1.0
    assert "buggy_code" not in registry.not_in_macro()


def test_dry_run_on_the_example(tmp_path):
    out = tmp_path / "out"
    argv = ["judge", "family=buggy_code", f"readouts={EXAMPLE}", f"out={out}", "dry_run=True"]
    assert main(argv) == 0
    ids = {json.loads(x)["id"] for x in EXAMPLE.read_text().splitlines() if x.strip()}
    assert ids <= {it["id"] for it in _bank()}
    assert read_results(out).family == "buggy_code"
