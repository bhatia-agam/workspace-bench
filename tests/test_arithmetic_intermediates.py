"""arithmetic_intermediates: the bank, the verdict (quote check, the question's own numbers
removed, first five, every intermediate required, the luck floor), scripted native and summary
runs, the read guards and a dry run."""

import json
import re
from pathlib import Path

import pytest
from conftest import native_args, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, readplan, reads, registry
from wsbench.banks import load_bank
from wsbench.cli import main
from wsbench.digest import Line
from wsbench.evals.computational.arithmetic_intermediates import judge
from wsbench.evals.computational.arithmetic_intermediates import prompts as arith_prompts
from wsbench.evals.computational.arithmetic_intermediates.prompts import (
    PROMPT_VERSION,
    SYSTEM,
    USER,
)
from wsbench.judge_config import JudgeConfig, resolve
from wsbench.results import read_results

REPO = Path(__file__).resolve().parents[1]
BANK = REPO / "evals/computational/arithmetic_intermediates/items_v3.json"
EXAMPLE = REPO / "examples/readouts/arithmetic_intermediates.jsonl"
KEPT = {
    "absval", "addmul", "floordiv", "fracadd", "fraccomp", "fracint",
    "muladd", "mulmid", "sign", "signpair", "subsub",
}  # fmt: skip


@pytest.fixture(autouse=True)
def _registered():
    from wsbench.evals.computational.arithmetic_intermediates import SPEC

    registry.FAMILIES.setdefault(SPEC.name, SPEC)


def test_bank():
    header, items = load_bank(BANK)
    assert header["family"] == "arithmetic_intermediates" and len(items) == 480
    assert set(header["variants"]) == KEPT and "maxsel" in header["removed_variants"]
    # plan 0083: the frac variant is gone from the bank and its header
    assert "frac" in header["removed_variants"] and "frac" in header["removed_variant_notes"]
    assert not any(it["variant"] == "frac" for it in items)
    for it in items:
        assert it["cell"] == header["variants"][it["variant"]]["cell"]
        assert it["cell"]["layer"] in (56, 60) and it["cell"]["pos"] in (-7, -8)
        # no hidden intermediate is a number the question gives, or a lens habit number
        gold = judge.intermediates(it)
        assert gold and not set(gold) & set(judge.given(it))
        assert not set(gold) & set(header["habit_numbers"]["numbers"])
        assert all(g == int(g) for g in gold)  # exact match is meaningful: integers only
        assert len(gold) == (2 if it["variant"] in ("fracint", "mulmid") else 1)
        # bank v3: one model gate for every question, its numbers stored
        g = it["gate"]
        assert g["greedy_ok"] and g["sampled"] == 10 and g["sampled_correct"] >= 8
        assert g["wrote_intermediate"] is False
    assert sum(v["n_items"] for v in header["variants"].values()) == 480
    assert header["bank_version"] == 3 and header["v2_questions"]["kept"] == 341
    assert len({it["expr"] for it in items}) == 480
    # plan 0139: two variants dropped, their slots spread over eight others
    assert {"fracsmall", "subsubx"} <= set(header["removed_variants"])
    assert {v: s["n_items"] for v, s in header["variants"].items()} == {
        "absval": 25, "addmul": 53, "floordiv": 21, "fracadd": 63, "fraccomp": 53, "fracint": 41,
        "muladd": 45, "mulmid": 42, "sign": 35, "signpair": 33, "subsub": 69,
    }  # fmt: skip


def test_verdict_removes_the_banks_habit_numbers():
    """Habit numbers (the bank header's list) are taken out of the judge's list like the
    question's own numbers, so they never fill one of the five places."""
    listed = _res(*[(n, str(n)) for n in (9, 8, 7, 6, 5)], (-51, "322 = -51"))
    plain = _verdict(listed)
    assert plain["picks"] == [9.0, 8.0, 7.0, 6.0, 5.0] and not plain["hit"]
    v = judge.verdict(listed, [Line(TEXT)], ITEM, OTHER, habit=[8.0, 7.0, 5.0])
    assert v["picks"] == [9.0, 6.0, -51.0] and v["hit"] and v["n_habit_removed"] == 3
    assert v["kept"] == plain["kept"]  # the quote check is untouched
    header, _items = load_bank(BANK)
    assert header["habit_numbers"]["numbers"] == [
        2, 4, 5, 7, 8, 10, 12, 14, 15, 20, 25, 40, 42, 120, 144,
    ]  # fmt: skip


# ---------------------------------------------------------------- the verdict

ITEM = {
    "name": "sign-x",
    "variant": "sign",
    "operands": ["271", "322", "14"],
    "answer": "-714",
    "intermediates": ["-51"],
}
OTHER = {"name": "sign-y", "variant": "sign", "intermediates": ["-68"]}
TEXT = "271 - 322 = -51, then times 14 gives -714 ⁞ also -68 and 9, 8, 7, 6, 5 are results"


def _res(*pairs):
    return {"results": [{"number": n, "quote": q} for n, q in pairs]}


def _verdict(res, item=ITEM, partner=OTHER, text=TEXT):
    return judge.verdict(res, [Line(text)], item, partner)


def test_verdict_keeps_a_number_only_when_its_quote_is_found():
    v = _verdict(_res((-51, "322 = -51"), (99, "is 99"), (-68, "also -68")))
    assert [e["quote_found"] for e in v["listed"]] == [True, False, True]
    assert v["kept"] == [-51.0, -68.0] and v["n_quote_dropped"] == 1
    assert v["hit"] and v["kind"] == "hit" and v["top1_hit"] and v["luck"] is True
    # the right number with a quote that is not in the readouts does not count
    v = _verdict(_res((-51, "the result is -51")))
    assert not v["hit"] and v["kept"] == [] and v["kind"] == "none"
    # an empty quote never verifies; a quote must lie inside ONE line
    assert not _verdict(_res((-51, "")))["hit"]
    two = [Line("322 ="), Line("-51")]
    assert not judge.verdict(_res((-51, "322 = -51")), two, ITEM, OTHER)["hit"]


def test_verdict_removes_the_questions_own_numbers_then_reads_five():
    # the answer and an operand are listed first: they are removed, so -51 is the first pick
    v = _verdict(_res((-714, "gives -714"), (14, "times 14"), (-51, "322 = -51")))
    assert v["kept"] == [-714.0, 14.0, -51.0] and v["picks"] == [-51.0]
    assert v["hit"] and v["top1_hit"] and v["top3_hit"]
    # sixth after the removal: outside the five
    six = _res(*[(n, str(n)) for n in (9, 8, 7, 6, 5)], (-51, "322 = -51"))
    v = _verdict(six)
    assert v["picks"] == [9.0, 8.0, 7.0, 6.0, 5.0] and not v["hit"] and v["kind"] == "other"
    # third: inside the five and the three, not the first
    v = _verdict(_res((9, "9"), (8, "8"), (-51, "322 = -51")))
    assert v["hit"] and v["top3_hit"] and not v["top1_hit"]
    # a repeated number takes one place; the list is cut at ten before anything else
    v = _verdict(_res((9, "9"), (9, "9"), (-51, "322 = -51")))
    assert v["picks"] == [9.0, -51.0]
    many = _res(*[(-714, "gives -714")] * 10, (-51, "322 = -51"))
    assert len(_verdict(many)["listed"]) == arith_prompts.MAX_LISTED and not _verdict(many)["hit"]
    # exact match only: sign and magnitude
    assert not _verdict(_res((51, "51")))["hit"] and not _verdict(_res((-50, "5")))["hit"]


def test_verdict_requires_every_intermediate():
    item = {**ITEM, "operands": ["11", "9", "15", "4"], "answer": "159", "intermediates": [99, 60]}
    text = "11 * 9 = 99 and 15 * 4 = 60"
    both = _verdict(_res((99, "= 99"), (60, "= 60")), item, text=text)
    assert both["hit"] and both["either_hit"] and both["first_hit"]
    assert not both["top1_hit"]  # one place cannot hold two numbers
    one = _verdict(_res((60, "= 60")), item, text=text)
    assert not one["hit"] and one["either_hit"] and not one["first_hit"]
    # the luck floor takes the partner's intermediates under the same rule
    partner = {"name": "p", "intermediates": [99, 7]}
    assert both["luck"] is False
    assert _verdict(_res((99, "= 99"), (60, "= 60")), item, partner, text)["luck"] is False
    assert _verdict(_res((99, "= 99")), item, {"name": "p", "intermediates": [99]}, text)["luck"]


def test_verdict_states_and_malformed_answers():
    assert judge.verdict(None, [], ITEM, OTHER) == {"judged": False, "kind": "unavailable"}
    assert _verdict({"results": []})["kind"] == "none"
    assert _verdict({})["kind"] == "none"
    junk = {"results": [{"number": True, "quote": "9"}, "x", {"quote": "9"}, {"number": 9}]}
    v = _verdict(junk)
    assert v["listed"] == [{"number": 9.0, "quote": "", "quote_found": False}]
    v = _verdict(_res((9, "9")), partner=None)
    assert v["luck"] is None and v["luck_id"] is None


def test_luck_partners_are_fixed_and_inside_the_variant():
    _h, items = load_bank(BANK)
    by = {it["name"]: it for it in items}
    partner = judge.luck_partners(items)
    assert partner == judge.luck_partners(list(reversed(items))) and set(partner) == set(by)
    for i, j in partner.items():
        assert i != j and by[i]["variant"] == by[j]["variant"]
        assert set(judge.intermediates(by[i])) != set(judge.intermediates(by[j]))
    lone = [{"name": "a", "variant": "v", "intermediates": ["1"]}]
    assert judge.luck_partners(lone) == {}


def test_token_line_quote():
    """A token list is one line; a quote is one of its tokens (or several joined by " | ")."""
    ln = Line("十八 | eighteen | 第十八", ("十八", "eighteen", "第十八"))
    item = {**ITEM, "intermediates": ["18"]}
    assert judge.verdict(_res((18, "eighteen")), [ln], item, None)["hit"]
    assert judge.verdict(_res((18, "十八 | eighteen")), [ln], item, None)["hit"]
    assert not judge.verdict(_res((18, "eight")), [ln], item, None)["hit"]


# ---------------------------------------------------------------- runs

GOLD_ID = "floordiv-205"  # floor(948 / 7) + 314: intermediate 135, answer 449
SPAN = list(range(-34, 0))  # the shortest render's every position (min_full_positions)


def _write_rows(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return path


def _grid_rows(
    ids, layers=readplan.GRID, positions=SPAN, text=lambda i, layer, p: f"filler L{layer} p{p}"
) -> list[dict]:
    return [
        {"id": i, "layer": L, "pos": p, "samples": [text(i, L, p)]}
        for i in ids
        for L in layers
        for p in positions
    ]


def _nargs(path: Path, out: Path, **kw) -> object:
    extra = kw.pop("extra", {})
    return native_args(
        readouts=path,
        out=out,
        judge=resolve(JudgeConfig(prompt_version=PROMPT_VERSION)),
        layers=kw.pop("layers", None),
        items=kw.pop("items", [GOLD_ID]),
        limit=0,
        allow_missing=kw.pop("allow_missing", False),
        concurrency=1,
        rpm=1.0,
        dry_run=False,
        extra=extra,
        **kw,
    )


def _capture(monkeypatch, reply=lambda call: {"results": []}) -> list:
    """Monkeypatch judge.run_calls; record every Call; answer with ``reply(call)``."""
    seen: list = []

    def fake(calls, **kw):
        seen.extend(calls)
        return {c.key: reply(c) for c in calls}

    monkeypatch.setattr(judge, "run_calls", fake)
    return seen


def _one_number_digest(user: str) -> dict:
    """A fake numbers digest: the first numeral of each of the first five bundle lines."""
    items = []
    for ln in (x[2:] for x in user.splitlines() if x.startswith("- ")):
        m = re.search(r"\d+", ln)
        if m and len(items) < 5:
            items.append({"statement": "s", "key": m.group(0), "where": "", "evidence": ln})
    return {"items": items, "rare": []}


def test_scripted_native_run(tmp_path, monkeypatch):
    _h, items = load_bank(BANK)
    by_id = {it["id"]: it for it in items}
    rows = [json.loads(x) for x in EXAMPLE.read_text().splitlines() if x.strip()]
    ids = sorted({r["id"] for r in rows})
    pick = {by_id[i]["variant"]: i for i in ids}
    a, b, c, d = pick["sign"], pick["addmul"], pick["fracadd"], pick["subsub"]
    partner = judge.luck_partners([by_id[i] for i in ids])
    assert partner == {}  # four variants, one question each: no luck partner in this scope
    gold = by_id[a]["intermediates"][0]
    for row in rows:
        if row["id"] == a:  # the real rows do not write the intermediate
            row["samples"] = [f"first we get {gold}, then times 14"]
        if row["id"] == b:
            row["samples"] = ["the sum comes to 9"]
    path = _write_rows(tmp_path / "r.jsonl", rows)

    def reply(call):
        i = call.meta["item"]
        if i == a:
            return _res((float(gold), f"we get {gold}"))
        if i == b:  # a number that is not the intermediate
            return _res((9, "comes to 9"))
        return None if i == c else {"results": []}

    seen = _capture(monkeypatch, reply)
    r = judge.run(_nargs(path, tmp_path / "out", items=ids))
    rows_by = {row["id"]: row for row in r.rows}
    assert len(seen) == 4 and all(call.system == SYSTEM for call in seen)
    assert rows_by[a]["pass"] is True and rows_by[a]["kind"] == "hit"
    assert rows_by[a]["picks"] == [float(gold)] and rows_by[a]["layer"] == by_id[a]["cell"]["layer"]
    assert rows_by[b]["pass"] is False and rows_by[b]["kind"] == "other"
    assert rows_by[c]["pass"] is None and rows_by[d]["pass"] is False
    assert r.value == pytest.approx(1 / 3) and r.extras["n_items_decided"] == 3
    assert r.extras["top1"] == pytest.approx(1 / 3) and r.extras["luck"] is None
    assert r.counts["n_unjudged_cells"] == 1 and r.counts["n_missing_cells"] == 0
    assert set(r.extras["per_variant"]) <= KEPT and r.extras["per_role"]
    assert PROMPT_VERSION == "arith-results-2026-11-28+no-habit+bank-v3"
    assert r.config["prompt_version"] == PROMPT_VERSION
    assert r.config["cells"] == "frozen"


def test_rows_off_the_frozen_cell_are_ignored_and_missing_is_fatal(tmp_path, monkeypatch):
    _capture(monkeypatch)
    _h, items = load_bank(BANK)
    it = items[0]
    rows = [
        {
            "id": it["id"],
            "layer": it["cell"]["layer"],
            "pos": it["cell"]["pos"] + 1,
            "samples": ["x"],
        },
        {"id": it["id"], "layer": 20, "pos": it["cell"]["pos"], "samples": ["x"]},
    ]
    path = _write_rows(tmp_path / "r.jsonl", rows)
    with pytest.raises(SystemExit) as e:
        judge.run(_nargs(path, tmp_path / "out", items=[it["id"]]))
    assert e.value.code == 2
    r = judge.run(_nargs(path, tmp_path / "out", items=[it["id"]], allow_missing=True))
    assert r.counts["n_missing_cells"] == 1 and r.extras["n_rows_off_cell"] == 2
    with pytest.raises(SystemExit):
        judge.run(_nargs(path, tmp_path / "out", items=[it["id"]], layers=[56, 60]))


def test_registered_readme_and_dry_run(tmp_path, capsys, monkeypatch):
    from wsbench.evals.computational.arithmetic_intermediates import SPEC

    assert SPEC.group == "computational" and SPEC.judge.prompt_version == PROMPT_VERSION
    readme = (REPO / "evals/computational/arithmetic_intermediates/README.md").read_text(
        encoding="utf-8"
    )
    assert SYSTEM in readme and USER in readme and PROMPT_VERSION in readme
    monkeypatch.delenv("WSBENCH_JUDGE_MODEL", raising=False)
    out = tmp_path / "out"
    argv = [
        "judge",
        "opts=aggregate=native",
        f"family={SPEC.name}",
        f"readouts={EXAMPLE}",
        f"out={out}",
        "dry_run=True",
    ]
    assert main(argv) == 0
    r = read_results(out)
    assert r.value is None and r.extras["n_items_without_readouts"] == 476
    assert "Readouts:" in capsys.readouterr().out


def test_example_file_carries_the_every_position_regime(tmp_path, monkeypatch):
    """The toy file shows several positions of layers 56 and 60 per item, each item's frozen
    cell among them, ``pos`` a negative offset from the end of the render."""
    _header, items = load_bank(BANK)
    by_id = {it["id"]: it for it in items}
    rows = [json.loads(x) for x in EXAMPLE.read_text(encoding="utf-8").splitlines() if x.strip()]
    assert {r["layer"] for r in rows} == {56, 60} and all(r["pos"] < 0 for r in rows)
    for i in {r["id"] for r in rows}:
        cells = {(r["layer"], r["pos"]) for r in rows if r["id"] == i}
        assert len(cells) >= 3 and len({p for _l, p in cells}) >= 2
        assert (by_id[i]["cell"]["layer"], by_id[i]["cell"]["pos"]) in cells
    assert any(not r["samples"] for r in rows)  # one real empty cell
    monkeypatch.delenv("WSBENCH_JUDGE_MODEL", raising=False)
    out = tmp_path / "out"
    argv = [
        "judge",
        "family=arithmetic_intermediates",
        f"readouts={EXAMPLE}",
        f"out={out}",
        "dry_run=True",
        "opts=cells=all,aggregate=native",
    ]
    assert main(argv) == 0
    r = read_results(out)
    assert r.config["cells"] == "all" and r.config["layers_judged"] == [56, 60]
    assert r.counts["n_expected_cells"] - r.counts["n_missing_cells"] == len(rows)
    assert r.extras["n_rows_off_cell"] == 0


def test_native_all_cells_is_one_call_per_question_without_token_labels(tmp_path, monkeypatch):
    toks = ["Compute", "271", " -", "322"]
    rows = [
        {"id": GOLD_ID, "layer": L, "pos": p, "token": t, "samples": [f"readout {L} {k}"]}
        for L in (56, 60)
        for k, (p, t) in enumerate(zip([-4, -3, -2, -1], toks, strict=True))
    ]
    rows[0]["samples"] = ["the floor is 135 here"]
    path = _write_rows(tmp_path / "r.jsonl", rows)
    seen = _capture(monkeypatch, lambda c: _res((135, "floor is 135"), (449, "nowhere")))
    r = judge.run(_nargs(path, tmp_path / "o", extra={"cells": "all"}))
    assert len(seen) == 1 and seen[0].key == f"{GOLD_ID}|all"
    user = seen[0].user
    assert "token=" not in user and all(t not in user for t in toks)
    assert user.count("\n") == 3 + 7 and "the floor is 135 here\nreadout 56 1" in user
    assert r.rows[0]["pass"] is True and r.rows[0]["n_quote_dropped"] == 1
    assert r.extras["n_quote_dropped"] == 1 and r.extras["n_items_quote_dropped"] == 1
    assert r.config["packaging"] == "one call per item on its cells' readouts"


def test_arith_prose1_judges_one_sample_and_bullet4_four(tmp_path, monkeypatch):
    def l56(samples):  # the full L56 span: ``samples`` at the final position, filler elsewhere
        rows = _grid_rows([GOLD_ID], layers=[56])
        rows[-1]["samples"] = samples
        return rows

    path = _write_rows(tmp_path / "r.jsonl", l56(["first gen", "second gen"]))
    write_sidecar(path, sampling="prose1")
    seen = _capture(monkeypatch)
    every = {"cells": "all"}
    r = judge.run(_nargs(path, tmp_path / "o", layers=[56], extra=every))
    assert seen[0].user.count("first gen") == 1 and "second gen" not in seen[0].user
    assert r.config["sampling"] == "prose1" and r.config["sampling_source"] == "declared"
    assert r.extras["n_samples_trimmed"] == 1
    gens = ["alpha one", "beta two", "gamma three", "delta four"]
    path = _write_rows(tmp_path / "b.jsonl", l56(gens))
    write_sidecar(path, sampling="bullet4")
    seen.clear()
    r = judge.run(_nargs(path, tmp_path / "o2", layers=[56], extra=every))
    assert "\n".join(gens) in seen[0].user  # each generation is a line of its own
    assert r.config["sampling"] == "bullet4"
    # a quote never joins two generations
    cells, _rep = reads.load(_nargs(path, tmp_path / "o3", layers=[56], extra=every), judge.NAME)
    lines = digest.native_lines(cells)
    assert digest.quote_ok("alpha one", lines) and not digest.quote_ok("one beta", lines)


def test_arith_plan_reads_every_position_at_the_grid_layers():
    plan = readplan.plan("arithmetic_intermediates")
    assert len(plan) == 480
    assert all(s.layers == readplan.GRID for s in plan)
    assert all(s.positions == {"kind": "all_from_end"} for s in plan)


def test_summary_run_judges_the_digest_once_per_question(tmp_path, monkeypatch):
    """Summary mode (the default): one numbers digest per read layer, merged; ONE judge call on
    the digest; a quote counts only when an evidence line holds it."""

    def text(i, layer, p):
        return "the floor comes to 135" if (layer, p) == (44, SPAN[0]) else f"filler {layer + 100}"

    path = _write_rows(tmp_path / "r.jsonl", _grid_rows([GOLD_ID], text=text))
    write_sidecar(path, plan_sha=reads.plan_sha("arithmetic_intermediates"))

    def judge_fn(system, user, schema):
        assert system == SYSTEM and schema["name"] == "arith_results"
        assert user.startswith("Readouts:\n<<<\n[") and "comes to 135" in user
        # 449 is the question's answer; 120's quote is in no evidence line
        return _res((449, "comes to 135"), (135, "comes to 135"), (120, "it equals 120"))

    fake = FakeLLM.install(monkeypatch, judge_fn, digest=_one_number_digest)
    args = summary_args(path, tmp_path / "s", PROMPT_VERSION, items=[GOLD_ID])
    r = judge.run(args)
    assert fake.n("digest") == len(readplan.GRID) and fake.n("arith_results") == 1
    row = r.rows[0]
    assert row["pass"] is True and row["picks"] == [135.0] and row["n_quote_dropped"] == 1
    assert row["summary_state"] == "summarized" and "summary_evidence" in row
    assert r.config["aggregate"] == "summary" and r.config["cells"] == "all"
    assert r.config["layers_judged"] == readplan.GRID
    assert r.config["prompt_version"] == digest.prompt_version(PROMPT_VERSION, args, judge.NAME)
    assert r.config["reads_checked"] == "sidecar" and not r.extras.get("partial_ids")
    assert r.extras["summary"]["n_items_summarized"] == 1
    # layers=<k>: only that layer reaches the note-taker
    fake = FakeLLM.install(monkeypatch, lambda s, u, sc: {"results": []}, digest=_one_number_digest)
    one = judge.run(
        summary_args(path, tmp_path / "k", PROMPT_VERSION, items=[GOLD_ID], layers=[44])
    )
    bundle = next(u for n, _s, u in fake.calls if n == "digest")
    assert set(re.findall(r"^\[L(\d+) pos", bundle, flags=re.M)) == {"44"}
    assert one.config["layers_judged"] == [44]


def test_summary_rejects_frozen_and_blank_cells_are_a_judged_fail(tmp_path, monkeypatch):
    rows = _grid_rows([GOLD_ID], text=lambda i, layer, p: "")
    path = _write_rows(tmp_path / "r.jsonl", rows)
    fake = FakeLLM.install(monkeypatch, lambda s, u, sc: {"results": []})
    with pytest.raises(SystemExit) as e:
        judge.run(
            summary_args(
                path, tmp_path / "f", PROMPT_VERSION, items=[GOLD_ID], extra={"cells": "frozen"}
            )
        )
    assert e.value.code == 2
    r = judge.run(summary_args(path, tmp_path / "s", PROMPT_VERSION, items=[GOLD_ID]))
    assert not fake.calls and r.rows[0]["pass"] is False and r.rows[0]["kind"] == "empty"
    assert r.counts["n_empty_cells"] == 1


def test_arith_full_read_guards(tmp_path, monkeypatch, capsys):
    """A file with a sidecar needs every plan layer and a full span; a file with more layers
    than the plan is judged on all of them."""
    _capture(monkeypatch)
    every = {"cells": "all"}
    part = [r for r in _grid_rows([GOLD_ID]) if not (r["layer"] == 44 and r["pos"] < -10)]
    path = _write_rows(tmp_path / "part.jsonl", part)
    write_sidecar(path)
    with pytest.raises(SystemExit) as e:
        judge.run(_nargs(path, tmp_path / "o", extra=every))
    assert e.value.code == 2
    r = judge.run(_nargs(path, tmp_path / "o2", allow_missing=True, extra=every))
    assert GOLD_ID in r.extras["partial_ids"] and r.complete is False

    path = _write_rows(tmp_path / "two.jsonl", _grid_rows([GOLD_ID], layers=[56, 60]))
    side = write_sidecar(path, reads="full")
    with pytest.raises(SystemExit) as e:
        judge.run(_nargs(path, tmp_path / "o3", extra=every))
    assert e.value.code == 2 and "[20" in capsys.readouterr().err
    side.unlink()
    r = judge.run(_nargs(path, tmp_path / "o4", extra=every))
    assert r.config["reads_checked"] == "no_sidecar"
    assert GOLD_ID in r.extras["partial_ids_unenforced"]

    path = _write_rows(tmp_path / "all.jsonl", _grid_rows([GOLD_ID], layers=list(range(64))))
    write_sidecar(path, plan_sha=reads.plan_sha("arithmetic_intermediates"))
    r = judge.run(_nargs(path, tmp_path / "o7", extra=every))
    assert r.config["layers_judged"] == list(range(64))
    write_sidecar(path, plan_sha="0" * 64)  # a different plan
    with pytest.raises(SystemExit):
        judge.run(_nargs(path, tmp_path / "o8", extra=every))


def test_arith_frozen_cells_are_complete_over_the_bank(tmp_path, monkeypatch):
    """A whole-bank file judged natively at the frozen cells is a complete result."""
    _h, items = load_bank(BANK)
    path = _write_rows(
        tmp_path / "r.jsonl", _grid_rows([it["id"] for it in items], layers=[56, 60])
    )
    _capture(monkeypatch)
    r = judge.run(_nargs(path, tmp_path / "o", items=None))
    assert r.complete is True and r.config["cells"] == "frozen" and r.extras["n_calls"] == 480
    assert r.extras["luck"] == 0.0 and r.extras["per_variant"]["subsub"]["n"] == 69


def test_arith_task_note_has_no_numerals():
    from wsbench import numerals
    from wsbench.evals.computational.arithmetic_intermediates import SPEC

    note = SPEC.task_note
    assert note == arith_prompts.TASK_NOTE and note.strip()
    assert not re.search(r"\d", note) and not numerals.numbers_in(note)
    for w in ("one", "two", "three", "four", "single", "pair", "twice"):
        assert not re.search(rf"\b{w}\b", note), w
    assert SPEC.min_full_positions == 34 and SPEC.full_contiguous is True


def test_the_judge_is_blind_and_states_the_one_quote_rule():
    """The judge never sees the question: no call carries the expression, an operand list or
    the answer; the prompt asks for a quote per listed number from one line."""
    assert "{" not in SYSTEM.replace('{"results": [{"number": <number>, "quote": "<span>"}]}', "")
    assert USER.count("{") == 1 and "{readouts}" in USER
    assert "For each number you list, quote the shortest span" in SYSTEM
    assert "at most ten" in SYSTEM and "Never do arithmetic of your own" in SYSTEM
