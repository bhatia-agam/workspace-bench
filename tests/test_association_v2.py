"""association bank v2 (plan 0039): retired items, the 8-way MC judge and its quote check,
the summarize-suffix read sites, the summary digest of every cell, prompt-only."""

import dataclasses
import hashlib
import json
import re
from pathlib import Path

import pytest
from conftest import write_jsonl, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, mc, readplan, reads, registry
from wsbench.baselines import text_inversion as ti
from wsbench.evals.association.association import SPEC
from wsbench.evals.association.association import judge as aj
from wsbench.evals.association.association import prompts as ap

REPO = Path(__file__).resolve().parents[1]
V1 = REPO / "evals/association/association/items.json"
V2 = REPO / "evals/association/association/items_v2.json"
V1_SHA = "e8b1307bd24b41c01c9d7eb27031d87adaa34a717d854ca6d5a153d6b099764d"
RETIRED = {"nasa", "cia", "history-h", "love-h", "death-h", "game-h", "de-konig"}
GRID = readplan.GRID
POS = list(range(24, 43))  # 19 contiguous read sites (b3-as-birthday's real ones)
FILL = "- a short story is being summarized\n- one sentence"


@pytest.fixture(autouse=True)
def _registered(real_families):
    return real_families


@pytest.fixture(autouse=True)
def _bank_v2(monkeypatch):
    """Round 4 registers bank v3 (re-chosen distractors, MC leakage standard); this module's
    tests were written against bank v2's option lists and keep reading them
    (``$WSB_BANK_FILE_ASSOCIATION``). Bank v3 is tested in ``test_association_v3.py``."""
    monkeypatch.setenv(registry.BANK_FILE_ENV_PREFIX + "ASSOCIATION", str(V2))


def items() -> dict[str, dict]:
    return {it["id"]: it for it in aj.load_items()}


def write_cells(
    path: Path,
    hits: dict[tuple[str, int, int], str | list[str]],
    ids: list[str],
    *,
    tokens: bool = False,
    layers: list[int] = GRID,
    positions: list[int] = POS,
    drop: set[tuple[str, int, int]] = frozenset(),
    sidecar: dict | None = None,
) -> Path:
    rows = []
    for iid in ids:
        for layer in layers:
            for p in positions:
                if (iid, layer, p) in drop:
                    continue
                v = hits.get((iid, layer, p))
                if tokens:
                    toks = v if isinstance(v, list) else ["story", "summary", "sentence"]
                    rows.append({"id": iid, "layer": layer, "pos": p, "tokens": toks})
                else:
                    rows.append({"id": iid, "layer": layer, "pos": p, "samples": [v or FILL]})
    write_jsonl(path, rows)
    if sidecar is not None:
        write_sidecar(path, **sidecar)
    return path


def keyword_digest(keys: list[str]):
    """A fake digest: every bundle line holding a key (folded), else the first line."""

    def run(user: str) -> dict:
        lines = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
        hit = [ln for ln in lines if any(k.casefold() in ln.casefold() for k in keys)]
        chosen = hit or lines[:1]
        return {
            "items": [
                {"statement": f"S{i}", "where": "", "evidence": ln} for i, ln in enumerate(chosen)
            ]
        }

    return run


def listing_of(user: str) -> list[str]:
    tail = user.rsplit("Which concept do the readouts name?\n", 1)[1]
    return [m.group(1) for m in re.finditer(r"^  \d+\. (.*)$", tail, flags=re.M)]


def answer(user: str, option: str, quote: str) -> dict:
    return {"choice": listing_of(user).index(option) + 1, "quote": quote}


_MP: list = []


def _mp():
    return _MP[-1]


@pytest.fixture(autouse=True)
def _monkeypatch_handle(monkeypatch):
    _MP.append(monkeypatch)
    yield
    _MP.pop()


def judge_run(tmp_path, path, ids, judge, keys, *, items_arg=True, **kw):
    fake = FakeLLM.install(_mp(), judge=judge, digest=keyword_digest(keys))
    args = summary_args(
        path,
        tmp_path / "out",
        SPEC.judge.prompt_version,
        items=ids if items_arg else None,
        allow_missing=kw.pop("allow_missing", False),
        **kw,
    )
    return SPEC.run(args), fake


def native_run(tmp_path, path, ids, judge, *, layers=None):
    fake = FakeLLM.install(_mp(), judge=judge)
    args = summary_args(
        path,
        tmp_path / "nat",
        SPEC.judge.prompt_version,
        items=ids,
        layers=layers,
        extra={"aggregate": "native"},
    )
    return SPEC.run(args), fake


def mc_users(fake, name="readout_mc") -> list[str]:
    return [u for n, _s, u in fake.calls if n == name]


# ---------------------------------------------------------------- C1: bank v2


def test_v2_retires_underdetermined_items():
    raw = json.loads(V2.read_text(encoding="utf-8"))
    ids = {it["name"] for it in raw["items"]}
    assert raw["version"] == 2 and raw["render"] == "chat_summarize"
    assert len(ids) == 93 and not ids & RETIRED
    assert set(raw["retired"]) == RETIRED and set(raw["retired_rule"]) == {"a", "b", "c"}
    assert all(raw["retired"][i][0] in "abc" for i in RETIRED)
    assert registry.bank_path("association").name == "items_v2.json"
    assert hashlib.sha256(V1.read_bytes()).hexdigest() == V1_SHA  # v1 byte-identical
    sh = items()["bf-sherlock"]
    assert sh["mc"]["gold"] == "Sherlock Holmes" and sh["intermediates"] == ["Sherlock Holmes"]
    assert "detective" not in [mc.fold(a) for a in sh["mc"]["aliases"]]


def test_ati_entry_has_no_retired_ids():
    """The frozen v1 entry still lists retired ids, so subset_entry must refuse it until the run
    phase re-gates (gpu R8); a re-gated entry must hold none of them."""
    entry = json.loads(ti.FROZEN.read_text(encoding="utf-8"))["association"]
    # the v1 entry is gone (re-gated on 2026-10-31 and, at bank v3, 2026-11-01); this module pins
    # bank v2, so the current entry reads as stale here and must still be refused
    assert not set(entry["ids"]) & RETIRED
    if entry.get("bank_sha") != ti.bank_fingerprint("association"):
        with pytest.raises(SystemExit, match="re-gate"):
            ti.subset_entry("association")


# ---------------------------------------------------------------- C3: options


def test_v2_options_shape():
    for iid, it in items().items():
        m = it["mc"]
        shown, gold_pos = aj.build_options(it)
        subst = shown[:-1]
        assert len(subst) == 8 and len({mc.fold(o) for o in subst}) == 8, iid
        assert subst[gold_pos - 1] == m["gold"] == it["intermediates"][0], iid
        forms = [m["gold"], *m["aliases"]]
        for d in m["distractors"]:
            assert not mc.form_in(d, forms), (iid, d)  # rule (ii)
            assert not any(mc.form_in(f, [d]) for f in forms), (iid, d)
            assert not mc.is_cannot(d)
            if m["gold"].isupper() and " " not in m["gold"]:
                assert d.isupper(), (iid, d)  # rule (iv): an acronym for an acronym
            assert len(d.split()) <= len(m["gold"].split()) + 2, (iid, d)
        assert m["category"] and m["aliases"] is not None


def test_build_options_seeded_cannot_last():
    it = items()["b3-as-birthday"]
    a, ga = aj.build_options(it)
    b, gb = aj.build_options(it)
    assert a == b and ga == gb and a[-1] == mc.CANNOT
    m = it["mc"]
    want = mc.options_with_cannot(
        mc.seeded_shuffle([m["gold"], *m["distractors"]], f"{ap.ASSOC_SEED}:b3-as-birthday")
    )
    assert a == want
    assert {"Christmas", "Halloween", "Thanksgiving", "Easter"} <= set(a)


def test_adapted_bank_without_mc_fails_loudly(tmp_path, monkeypatch, capsys):
    raw = json.loads(V1.read_text(encoding="utf-8"))
    f = tmp_path / "items.json"
    f.write_text(json.dumps(raw))
    monkeypatch.setenv("WSB_BANK_FILE_ASSOCIATION", str(f))
    with pytest.raises(SystemExit):
        aj.load_items()
    assert "re-adapt: no mc options" in capsys.readouterr().err


# ---------------------------------------------------------------- C3: the gate (summary mode)

BD = "b3-as-birthday"
LAST = POS[-1]


def test_gold_pick_with_verified_quote_passes(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- a birthday cake"}, [BD])
    r, fake = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", "a birthday cake"), ["cake"]
    )
    row = r.rows[0]
    assert row["pass"] is True and row["outcome"] == "gold" and row["retried"] is False
    assert r.value == 1.0 and r.chance == 0.125 and r.extras["n_gold"] == 1
    assert fake.n("readout_mc") == 1 and fake.n("quote_mc") == 0  # ONE call
    keys = [json.loads(x)["key"] for x in (tmp_path / "out/cells.jsonl").read_text().splitlines()]
    assert [k for k in keys if not k.startswith("digest")] == [f"{BD}|L-1"]


def test_distractor_pick_fails(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- Christmas morning"}, [BD])
    r, _f = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "Christmas", "Christmas"), ["Christmas"]
    )
    assert r.rows[0]["pass"] is False and r.rows[0]["outcome"] == "distractor"
    assert r.extras["n_distractor"] == 1 and r.value == 0.0


def test_cannot_tell_fails(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {}, [BD])
    r, _f = judge_run(tmp_path, path, [BD], lambda s, u, sc: answer(u, mc.CANNOT, ""), ["x"])
    assert r.rows[0]["pass"] is False and r.rows[0]["outcome"] == "cannot_tell"


def test_holiday_flat_list_is_cannot_tell(tmp_path):
    toks = ["christmas", "birthday", "halloween", "thanksgiving", "easter"]
    path = write_cells(tmp_path / "r.jsonl", {(BD, 40, LAST): toks}, [BD], tokens=True)
    r, fake = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, mc.CANNOT, ""), ["christmas"]
    )
    (user,) = mc_users(fake)
    assert ap.TOKEN_NOTE in user and "ranked first among" not in user
    assert r.rows[0]["pass"] is False and r.rows[0]["outcome"] == "cannot_tell"


def test_lone_option_in_same_type_list_is_singled_out(tmp_path):
    toks = ["birthday", "party", "cake", "celebration", "candles"]
    path = write_cells(tmp_path / "r.jsonl", {(BD, 40, LAST): toks}, [BD], tokens=True)
    r, _f = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", "birthday"), ["candles"]
    )
    assert r.rows[0]["pass"] is True and r.rows[0]["outcome"] == "gold"


def test_prompts_ask_for_a_named_option_and_have_their_own_token_note():
    for system in (ap.SYSTEM_SUMMARY, ap.SYSTEM_NATIVE):
        assert "as a whole word" in system
        assert "only describes or restates the scene" in system
        assert "singles out" not in system
    assert ap.TOKEN_NOTE.startswith(mc.TOKEN_NOTE_HEAD) and "together spell" in ap.TOKEN_NOTE
    assert "two or more of the options" not in ap.TOKEN_NOTE


def test_unverified_quote_fails(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- a birthday cake"}, [BD])
    r, fake = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", "a birthday party"), ["cake"]
    )
    row = r.rows[0]
    assert row["outcome"] == "gold_unverified" and row["pass"] is False and row["retried"]
    assert fake.n("readout_mc") == 2  # the first call + the one retry


def test_bad_quote_retried_once(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- a birthday cake"}, [BD])

    def judge(s, u, sc):
        if ap.RETRY_LINE in u:  # the second answer names ANOTHER option: only its quote is read
            return answer(u, "Christmas", "a birthday cake")
        return answer(u, "birthday", "the birthday song")

    r, fake = judge_run(tmp_path, path, [BD], judge, ["cake"])
    row = r.rows[0]
    assert row["pass"] is True and row["retried"] is True and row["outcome"] == "gold"
    assert row["pick"] == "gold" and row["quote"] == "a birthday cake"
    assert fake.n("readout_mc") == 2 and r.extras["n_retried"] == 1
    keys = [json.loads(x)["key"] for x in (tmp_path / "out/cells.jsonl").read_text().splitlines()]
    assert f"{BD}|L-1|retry1" in keys


def test_distractor_pick_with_a_bad_quote_is_not_reasked(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- Christmas morning"}, [BD])
    r, fake = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "Christmas", "no such line"), ["x"]
    )
    row = r.rows[0]
    assert row["outcome"] == "distractor" and row["pass"] is False and row["retried"] is False
    assert fake.n("readout_mc") == 1 and r.extras["n_retried"] == 0


def test_listed_alias_passes(tmp_path):
    nb = "neighbors"
    path = write_cells(tmp_path / "r.jsonl", {(nb, 44, LAST): "- the neighbours waved"}, [nb])
    r, fake = judge_run(
        tmp_path, path, [nb], lambda s, u, sc: answer(u, "neighbors", "neighbours"), ["waved"]
    )
    assert r.rows[0]["outcome"] == "gold" and fake.n("readout_mc") == 1


def test_scene_description_quote_found_in_the_digest_passes_by_code(tmp_path):
    """The code checks only that the quote is real (``digest.quote_ok``): whether a line NAMES
    the option is the judge's rule, so a gold pick quoting a description passes on one call."""
    q = "the day she was born, candles on a cake"
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): f"- {q}"}, [BD])
    r, fake = judge_run(tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", q), ["candle"])
    assert r.rows[0]["outcome"] == "gold" and r.rows[0]["pass"] is True
    assert fake.n("readout_mc") == 1 and fake.n("quote_mc") == 0


def test_failed_reask_is_undecided(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- candles on a cake"}, [BD])

    def judge(s, u, sc):
        return None if ap.RETRY_LINE in u else answer(u, "birthday", "no such line")

    r, _f = judge_run(tmp_path, path, [BD], judge, ["candles"])
    row = r.rows[0]
    assert row["pick"] == "api_fail" and row["failed_stage"] == "retry"
    assert row["pass"] is None and r.complete is False


def test_quote_across_bullet_mark_passes(tmp_path, monkeypatch):
    path = write_cells(
        tmp_path / "r.jsonl", {(BD, 44, LAST): "- a family party\n- birthday candles"}, [BD]
    )
    called = []
    monkeypatch.setattr(digest, "statement_lines", lambda *a, **k: called.append(1) or [])
    r, _f = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", "party birthday"), ["party"]
    )
    assert r.rows[0]["pass"] is True and not called


# ---------------------------------------------------------------- C2: every cell, 19 positions


def test_summary_digest_gets_every_cell(tmp_path):
    path = write_cells(tmp_path / "r.jsonl", {(BD, 44, LAST): "- a birthday cake"}, [BD])
    r, fake = judge_run(
        tmp_path, path, [BD], lambda s, u, sc: answer(u, "birthday", "birthday"), ["cake"]
    )
    # audit F1: one digest per read layer; together they carry every cell
    bundle = "\n".join(u for n, _s, u in fake.calls if n == "digest")
    groups = set(re.findall(r"^\[L(\d+) pos (\d+)\]$", bundle, flags=re.M))
    assert groups == {(str(L), str(p)) for L in GRID for p in POS} and len(groups) == 19 * 11
    assert r.extras["n_readouts_in"] == r.extras["n_readouts_bundled"] == 209


def test_full_read_needs_19_positions(tmp_path, capsys):
    side = {"reader": "s3d", "arm": "s3d", "plan_sha": reads.plan_sha("association")}
    path = write_cells(
        tmp_path / "r.jsonl",
        {},
        [BD],
        drop={(BD, 44, POS[0])},
        sidecar={"sampling": "prose1", **side},
    )
    FakeLLM.install(_mp(), judge=lambda s, u, sc: answer(u, mc.CANNOT, ""))
    args = summary_args(path, tmp_path / "o", SPEC.judge.prompt_version, items=[BD])
    with pytest.raises(SystemExit) as ei:
        SPEC.run(args)
    assert ei.value.code == 2 and "full span" in capsys.readouterr().err
    assert SPEC.min_full_positions == 19 and SPEC.full_contiguous


def test_task_note_reaches_digest(tmp_path):
    assert SPEC.task_note == ap.DIGEST_TASK_NOTE and digest.DEFAULT_VARIANT == "task"
    path = write_cells(tmp_path / "r.jsonl", {}, [BD])
    _r, fake = judge_run(tmp_path, path, [BD], lambda s, u, sc: answer(u, mc.CANNOT, ""), ["x"])
    # audit F1: one digest per read layer, every one with the same system prompt
    (system,) = {s for n, s, _u in fake.calls if n == "digest"}
    assert SPEC.task_note in system
    golds = [mc.fold(it["mc"]["gold"]) for it in items().values()]
    assert not any(f" {g} " in f" {mc.fold(SPEC.task_note)} " for g in golds)


# ---------------------------------------------------------------- native (opt-out, ATI gate)


def test_native_any_layer_mc(tmp_path):
    hits = {(BD, 20, LAST): "- Christmas lights", (BD, 44, LAST): "- a birthday cake"}
    path = write_cells(tmp_path / "r.jsonl", hits, [BD], layers=[20, 44])

    def judge(s, u, sc):
        assert s == ap.SYSTEM_NATIVE
        if "Christmas lights" in u:
            return answer(u, "Christmas", "Christmas lights")
        return answer(u, "birthday", "birthday cake")

    r, fake = native_run(tmp_path, path, [BD], judge, layers=[20, 44])
    row = r.rows[0]
    assert row["pass"] is True and row["earliest_layer"] == 44
    assert row["layers"]["20"]["outcome"] == "distractor"
    assert row["layers"]["44"]["outcome"] == "gold"
    assert r.extras["n_items_gold_any_layer"] == 1
    assert r.extras["n_items_distractor_any_layer"] == 1
    assert r.extras["n_items_distractor_majority"] == 0
    assert r.config["prompt_version"] == ap.PROMPT_VERSION and fake.n("readout_mc") == 2


def test_ati_gate_reads_association_mc_rows(tmp_path):
    from wsbench.results import write_results

    hits = {(BD, 44, LAST): "- a birthday cake", ("winter", 44, LAST): "- summer heat"}
    path = write_cells(tmp_path / "r.jsonl", hits, [BD, "winter"], layers=[44])

    def judge(s, u, sc):
        if "birthday cake" in u:
            return answer(u, "birthday", "birthday cake")
        return answer(u, "summer", "summer heat")

    r, _f = native_run(tmp_path, path, [BD, "winter"], judge, layers=[44])
    write_results(tmp_path / "res", r)
    assert ti.draw_verdicts(tmp_path / "res" / "results.json") == {BD: True, "winter": False}


# ---------------------------------------------------------------- C5: prompt-only


def test_prompt_only_rows_take_the_same_instrument(tmp_path):
    its = items()
    ids = list(its)
    po_rows = [
        {
            "id": i,
            "layer": 44,
            "pos": LAST,
            "samples": [f"- the story is about {its[i]['mc']['gold']} (end)"],
        }
        for i in ids
    ]
    po = write_jsonl(tmp_path / "po.jsonl", po_rows)
    write_sidecar(po, sampling="prose1", reader="prompt_only:claude-opus-5-5", arm="po")

    def judge(s, u, sc):
        for i in ids:
            g = its[i]["mc"]["gold"]
            if f"the story is about {g} (end)" in u:
                return answer(u, g, f"the story is about {g} (end)")
        return answer(u, mc.CANNOT, "")

    fake = FakeLLM.install(_mp(), judge=judge, digest=keyword_digest(["story"]))
    r = SPEC.run(summary_args(po, tmp_path / "po", SPEC.judge.prompt_version))
    assert r.complete is True and r.config["reads_checked"] == "prompt_only"
    assert r.value == 1.0 and r.n_items == 93
    po_systems = {s for n, s, _u in fake.calls if n == "readout_mc"}
    lens = write_cells(tmp_path / "lens.jsonl", {(BD, 44, LAST): "- a birthday cake"}, [BD])
    lr, lfake = judge_run(
        tmp_path / "l", lens, [BD], lambda s, u, sc: answer(u, "birthday", "birthday"), ["cake"]
    )
    assert r.config["prompt_version"] == lr.config["prompt_version"]
    assert po_systems == {s for n, s, _u in lfake.calls if n == "readout_mc"}


def test_registered_spec_is_summary_family():
    assert SPEC.name not in digest.NATIVE_ONLY and not SPEC.targets_judge
    assert SPEC.flat_types == () and SPEC.multi_select is False
    assert dataclasses.asdict(SPEC.judge)["prompt_version"] == "assoc-named+quote-check+bank-v5"
    assert ap.CALL_VERSION == "assoc-named"


# ---------------------------------------------------------------- the judge's input


def test_the_judge_reads_the_digest_as_it_is(tmp_path):
    """A raw sample that names an option the digest left out is not added for the judge: no
    line is chosen with knowledge of the options, so the pick on it cannot verify."""
    lie = "lie"
    hits = {
        (lie, 44, LAST): "- her boyfriend confessed a shocking truth",
        (lie, 36, LAST - 1): "- his hesitation revealed he was lying",
        (lie, 40, LAST - 2): "- she kept a secret from him",
    }
    path = write_cells(tmp_path / "r.jsonl", hits, [lie])
    r, fake = judge_run(
        tmp_path, path, [lie], lambda s, u, sc: answer(u, "lie", "he was lying"), ["truth"]
    )
    user = mc_users(fake)[0]
    assert "he was lying" not in user and "kept a secret" not in user
    assert user.count("confessed a shocking truth") == 1
    assert r.rows[0]["outcome"] == "gold_unverified" and r.rows[0]["pass"] is False
