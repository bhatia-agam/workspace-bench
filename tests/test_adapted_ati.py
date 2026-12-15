"""Adapted-set ATI subsets (plan 0079 §6), offline: the all-readers-fail verdict, ``gate_adapted``
on the panel layout with the set's subject in the Qwen slot, the per-set ATI file and the
root-aware ``subset_entry`` (bank_sha guard on adapted entries; no root = the registered file)."""

import json
from pathlib import Path
from types import SimpleNamespace
from typing import ClassVar

import pytest

from wsbench import readplan, registry
from wsbench.baselines import text_inversion as ti

F, T, N = False, True, None


@pytest.mark.parametrize(
    ("subject", "frontier", "want"),
    [
        ("failed", ["failed", "failed", "failed"], "ati"),  # nobody reads it
        ("failed", ["solved", "failed", "failed"], "invertible"),  # one frontier reader does
        ("solved", ["failed", "failed", "failed"], "invertible"),  # the subject itself does
        ("failed", ["failed", "undecided", "failed"], "unverified"),
        ("undecided", ["failed", "failed", "failed"], "unverified"),
        ("undecided", ["solved", "failed", "failed"], "invertible"),
    ],
)
def test_all_fail_verdict(subject, frontier, want):
    assert ti.all_fail_verdict(subject, frontier) == want


def _write(out: Path, answerer: str, fam: str, verdicts: dict[str, list]) -> None:
    for d in range(3):
        af = ti.answers_file(out, answerer, d)
        af.parent.mkdir(parents=True, exist_ok=True)
        with af.open("a") as fh:
            for i in verdicts:
                r = {"family": fam, "id": i, "draw": d, "answer": "text", "error": ""}
                fh.write(json.dumps(r) + "\n")
        rows = [{"id": i, "pass": v[d]} for i, v in verdicts.items()]
        decided = [r["pass"] for r in rows if r["pass"] is not None]
        value = sum(decided) / len(decided) if decided else None
        p = out / "judged" / answerer / f"draw{d}" / fam
        p.mkdir(parents=True, exist_ok=True)
        (p / "results.json").write_text(
            json.dumps(
                {
                    "family": fam,
                    "config": {"judge_model": "claude-opus-5-5", "layers_judged": [16]},
                    "numbers": {"metric": "pass_rate", "value": value},
                    "rows": rows,
                }
            )
        )


@pytest.fixture
def adapted(tmp_path, monkeypatch):
    root = tmp_path / "adapted" / "qwen3.5-4b"
    root.mkdir(parents=True)
    (root / "report.json").write_text(
        json.dumps({"model": "qwen3.5-4b", "hf_id": "Qwen/Qwen3.5-4B"})
    )
    monkeypatch.setenv("WSB_BANK_ROOT", str(root))
    ids = {"fam": list("abcde")}
    monkeypatch.setattr(ti, "adapted_gated_families", lambda: ["fam"])
    monkeypatch.setattr(ti, "gated_families", lambda: ["fam"])
    monkeypatch.setattr(readplan, "plan", lambda f: [SimpleNamespace(id=i) for i in ids[f]])
    monkeypatch.setattr(
        registry, "get", lambda f: SimpleNamespace(judge=SimpleNamespace(prompt_version="v1"))
    )
    monkeypatch.setattr(registry, "load_all", lambda: None)
    monkeypatch.setattr(ti, "bank_fingerprint", lambda f: f"sha-{f}")
    out = tmp_path / "ti"
    # a: all fail -> ATI; b: astra solves once -> out; c: the subject solves -> out;
    # d: opus undecided on a draw -> unverified (out); e: all fail -> ATI
    _write(out, "subject", "fam", {"a": [F] * 3, "b": [F] * 3, "c": [F, T, F], "d": [F] * 3,
                                   "e": [F] * 3})  # fmt: skip
    _write(out, "opus", "fam", {"a": [F] * 3, "b": [F] * 3, "c": [F] * 3, "d": [F, N, F],
                                "e": [F] * 3})  # fmt: skip
    _write(out, "astra", "fam", {i: [F] * 3 for i in "acde"} | {"b": [F, T, F]})
    _write(out, "argon", "fam", {i: [F] * 3 for i in "abcde"})
    (out / "prompts.jsonl").write_text(
        "".join(json.dumps({"family": "fam", "id": i, "layer": 16}) + "\n" for i in "abcde")
    )
    return root, out


def test_gate_adapted_keeps_only_items_every_reader_fails(adapted):
    root, out = adapted
    e = ti.gate_adapted(out)["fam"]
    assert e["ids"] == ["a", "e"]
    assert (e["n_ati"], e["n_invertible"], e["n_unverified"]) == (2, 2, 1)
    assert e["gate"] == ti.ADAPTED_GATE_VERSION and e["bank_sha"] == "sha-fam"
    assert e["panel"]["subject"] == "Qwen/Qwen3.5-4B" and "qwen" not in e["panel"]
    assert e["status"]["c"] == ["solved", "failed", "failed", "failed"]
    assert e["pass_at_3"]["subject"] == 0.2 and e["instrument"] == "v1"
    written = json.loads((root / ti.ADAPTED_FILE).read_text())
    assert written["_source"]["gate"] == ti.ADAPTED_GATE_VERSION
    assert written["_source"]["set"] == "qwen3.5-4b"
    assert written["_not_gated"]["typo"] == ti.NOT_GATED["typo"]
    assert written["fam"]["ids"] == ["a", "e"]


def test_gate_adapted_names_no_family_the_set_cannot_carry(adapted):
    """Review r1 of plan 0106: the set's file took every ``NOT_GATED`` key, so the next re-gate
    would have named ``user_modeling_hard``, a family no adapted set carries
    (``adapt.families.NOT_ADAPTED``); `tests/test_glm_ati.py` pins the committed files' key set."""
    from wsbench.adapt.families import NOT_ADAPTED

    root, out = adapted
    assert set(NOT_ADAPTED) <= set(ti.NOT_GATED) and "user_modeling_hard" in NOT_ADAPTED
    ti.gate_adapted(out)
    written = json.loads((root / ti.ADAPTED_FILE).read_text())
    assert set(written["_not_gated"]) == set(ti.NOT_GATED) - set(NOT_ADAPTED)
    # a families= re-gate merges into the file and adds none either
    ti.gate_adapted(out, families=["fam"])
    written = json.loads((root / ti.ADAPTED_FILE).read_text())
    assert not set(written["_not_gated"]) & set(NOT_ADAPTED)


def test_adapted_source_carries_no_qwen_subset_definition(adapted):
    """Plan 0085: the strict-ATI subset version and the family-specific answer forms are
    Qwen3.6-27B's; an adapted set's file names neither."""
    root, out = adapted
    ti.gate_adapted(out)
    src = json.loads((root / ti.ADAPTED_FILE).read_text())["_source"]
    assert "subset_version" not in src and "family_templates" not in src


def test_subset_entry_reads_the_set_file_and_guards_its_bank(adapted, monkeypatch):
    root, out = adapted
    ti.gate_adapted(out)
    assert ti.frozen_path() == root / ti.ADAPTED_FILE
    assert ti.subset("fam") == ["a", "e"]
    monkeypatch.setattr(ti, "bank_fingerprint", lambda f: "changed")
    with pytest.raises(SystemExit, match="bank_sha mismatch"):
        ti.subset_entry("fam")


def test_gate_adapted_refuses_not_gated_and_needs_a_root(adapted, monkeypatch):
    _, out = adapted
    with pytest.raises(ValueError, match="not gateable"):
        ti.gate_adapted(out, families=["typo"])
    monkeypatch.delenv("WSB_BANK_ROOT")
    with pytest.raises(SystemExit, match="WSB_BANK_ROOT"):
        ti.gate_adapted(out)


def test_gate_adapted_families_merge_into_the_set_file(adapted):
    root, out = adapted
    path = root / ti.ADAPTED_FILE
    path.write_text(json.dumps({"other": {"ids": ["x"]}, "_not_gated": {"fam": "old"}}))
    ti.gate_adapted(out, families=["fam"])
    written = json.loads(path.read_text())
    assert written["other"] == {"ids": ["x"]} and written["fam"]["ids"] == ["a", "e"]
    assert "fam" not in written["_not_gated"]


def test_no_root_reads_the_registered_file(monkeypatch):
    monkeypatch.delenv("WSB_BANK_ROOT", raising=False)
    assert ti.frozen_path() == ti.FROZEN
    assert ti.subject_tokenizer() is None


def test_build_under_a_root_uses_the_subject_tokenizer(adapted, monkeypatch):
    root, _ = adapted
    seen = []

    def fake_tok(model):
        seen.append(model)
        raise RuntimeError("stop after the tokenizer choice")

    import wsbench.adapt.author as author

    monkeypatch.setattr(author, "tokenizer", fake_tok)
    with pytest.raises(RuntimeError, match="tokenizer choice"):
        ti.build(root.parent / "out", ["fam"])
    assert seen == ["qwen3.5-4b"]


def _two_families(out: Path, first: str, monkeypatch, gated) -> None:
    """Two gated families with the same verdicts (the registered panel layout, ``first`` = the
    reader in the Qwen slot)."""
    ids = {"fam": list("abcde"), "fam2": list("abcde")}
    monkeypatch.setattr(readplan, "plan", lambda f: [SimpleNamespace(id=i) for i in ids[f]])
    monkeypatch.setattr(ti, "gated_families", lambda: gated)
    for fam in gated:
        _write(out, first, fam, {"a": [F] * 3, "b": [F] * 3, "c": [F, T, F], "d": [F] * 3,
                                 "e": [F] * 3})  # fmt: skip
        _write(out, "opus", fam, {i: [F] * 3 for i in "abcde"})
        _write(out, "astra", fam, {i: [F] * 3 for i in "acde"} | {"b": [F, T, F]})
        _write(out, "argon", fam, {i: [F] * 3 for i in "abcde"})


def test_gate_adapted_over_two_families(adapted, monkeypatch):
    root, _ = adapted
    out2 = root.parent / "ti2"
    _two_families(out2, "subject", monkeypatch, ["fam", "fam2"])
    monkeypatch.setattr(ti, "adapted_gated_families", lambda: ["fam", "fam2"])
    frozen = ti.gate_adapted(out2)
    assert frozen["fam"]["ids"] == frozen["fam2"]["ids"] == ["a", "d", "e"]


def test_registered_gate_over_two_families_uses_the_all_fail_rule(tmp_path, monkeypatch):
    monkeypatch.delenv("WSB_BANK_ROOT", raising=False)
    monkeypatch.setattr(
        registry, "get", lambda f: SimpleNamespace(judge=SimpleNamespace(prompt_version="v1"))
    )
    monkeypatch.setattr(registry, "load_all", lambda: None)
    monkeypatch.setattr(registry, "superseded", lambda: {})
    monkeypatch.setattr(ti, "bank_fingerprint", lambda f: f"sha-{f}")
    out = tmp_path / "o"
    _two_families(out, "qwen", monkeypatch, ["fam", "fam2"])
    frozen = ti.gate(out, dst=tmp_path / "ati.json")
    # the all-fail rule (plan 0071), as in the adapted gate: c (Qwen solves) and b (astra
    # solves) are out
    for fam in ("fam", "fam2"):
        assert frozen[fam]["ids"] == ["a", "d", "e"]
        assert frozen[fam]["gate"] == ti.GATE_VERSION and "qwen" in frozen[fam]["panel"]


def test_subject_requests_and_readouts(tmp_path):
    out = tmp_path / "o"
    out.mkdir()
    p = {"family": "fam", "id": "a", "prefix": "Pa", "positions": [3, 5], "tokens": ["x", "y"],
         "layers": [8, 16], "layer": 16, "n_tokens": 9}  # fmt: skip
    (out / "prompts.jsonl").write_text(json.dumps(p) + "\n")

    class Tok:  # char-level ids, no added tokens
        added_tokens_decoder: ClassVar[dict] = {}

        def __call__(self, text, add_special_tokens=False, split_special_tokens=False):
            return SimpleNamespace(input_ids=[ord(c) for c in text])

        def apply_chat_template(self, msgs, **kw):
            return "<u>" + msgs[0]["content"] + "</u>"

    reqs = ti.qwen_requests(out, draws=1, tok=Tok(), answerer="subject")
    assert [(r["family"], r["id"]) for r in reqs] == [("fam", "a")]
    ti.append_answers(
        out, "subject", [{"family": "fam", "id": "a", "draw": 0, "answer": "z", "error": ""}]
    )
    assert ti.qwen_requests(out, draws=1, tok=Tok(), answerer="subject") == []
    assert ti.panel_answerers(out) == ["subject"]
    assert ti.write_readouts(out, draws=1) == {"fam": [16]}
    rows = (out / "readouts" / "subject" / "draw0" / "fam.jsonl").read_text().splitlines()
    assert [(json.loads(r)["pos"], json.loads(r)["layer"]) for r in rows] == [(5, 16)]


# ---------------------------------------------------------------- the two-reader panel


def _two_reader_run(root: Path) -> Path:
    """A work folder with the subject's and the Claude slot's draws only (no hosted reader)."""
    out = root.parent / "ti-two"
    # a, e: both fail -> ATI; b: opus solves; c: the subject solves; d: opus undecided on a draw
    _write(out, "subject", "fam", {"a": [F] * 3, "b": [F] * 3, "c": [F, T, F], "d": [F] * 3,
                                   "e": [F] * 3})  # fmt: skip
    _write(out, "opus", "fam", {"a": [F] * 3, "b": [T, F, F], "c": [F] * 3, "d": [F, N, F],
                                "e": [F] * 3})  # fmt: skip
    return out


def test_four_reader_gate_skips_a_family_without_the_hosted_readers(adapted):
    root, _ = adapted
    assert ti.gate_adapted(_two_reader_run(root)) == {}


def test_gate_adapted_two_readers_names_its_panel_and_loads(adapted):
    """``frontier=[]``: the all-fail rule over the subject and the Claude slot; the entry names
    the panel, its readers and its order, and the loader serves it like any other."""
    root, _ = adapted
    e = ti.gate_adapted(_two_reader_run(root), frontier=[])["fam"]
    assert e["panel"] == ti.TWO_READER_PANEL and "provisional" not in e
    assert e["readers"] == {"subject": "Qwen/Qwen3.5-4B", "claude": "claude-opus-5-5"}
    assert e["status_order"] == ["subject", "opus"] and e["reader_routes"] == {}
    assert e["ids"] == ["a", "e"] and e["status"]["b"] == ["failed", "solved"]
    assert (e["n_ati"], e["n_invertible"], e["n_unverified"]) == (2, 2, 1)
    assert e["gate"] == ti.ADAPTED_GATE_VERSION and set(e["pass_at_3"]) == {"subject", "opus"}
    assert ti.missing_readers(e) == ["astra", "argon"] and ti.decisive_items(e) == ["a", "e"]
    src = json.loads((root / ti.ADAPTED_FILE).read_text())["_source"]
    assert src["status_order"] == "status[id] = [subject, claude slot]"
    assert "astra" not in src["rule"] and "astra" not in src["panel"]
    assert src["panel"]["subject"] == "Qwen/Qwen3.5-4B" and src["panel"]["opus"]
    assert ti.TWO_READER_PANEL in src["two_reader_panel"]
    assert ti.subset("fam") == ["a", "e"]
    assert ti.subset_entry("fam")["panel"] == ti.TWO_READER_PANEL


def test_two_readers_never_replace_a_current_four_reader_entry(adapted):
    """The registered guard: named, it is an error; a gate of the whole set keeps the entry."""
    root, out = adapted
    full = ti.gate_adapted(out)["fam"]
    path = root / ti.ADAPTED_FILE
    before = path.read_text()
    two = _two_reader_run(root)
    with pytest.raises(ValueError, match="current four-reader entry"):
        ti.gate_adapted(two, families=["fam"], frontier=[])
    assert path.read_text() == before
    assert ti.gate_adapted(two, frontier=[]) == {}
    written = json.loads(path.read_text())
    assert written["fam"] == full and "fam" not in written["_not_gated"]
    # a file that still holds a four-reader entry keeps its own description of the readers
    assert "astra" in written["_source"]["rule"] and "two_reader_panel" in written["_source"]


@pytest.mark.parametrize("how", ["marked", "instrument", "bank_sha"])
def test_two_readers_replace_a_stale_four_reader_entry_in_place(adapted, how):
    root, out = adapted
    ti.gate_adapted(out)
    path = root / ti.ADAPTED_FILE
    d = json.loads(path.read_text())
    if how == "marked":  # ``mark_stale``'s block, the entry's first key
        mark = {"gated_under": "v0", "label_now": "v1", "why": "the judge changed"}
        d["fam"] = {ti.STALE_MARK: mark, **d["fam"], "instrument": "v0"}
    else:
        d["fam"][how] = "another"
    d = {"first": {"ids": ["x"], "panel": {"astra": "m"}}, **d, "last": {"ids": ["y"]}}
    path.write_text(json.dumps(d))
    e = ti.gate_adapted(_two_reader_run(root), families=["fam"], frontier=[])["fam"]
    written = json.loads(path.read_text())
    assert [k for k in written if not k.startswith("_")] == ["first", "fam", "last"]
    assert written["fam"] == e and ti.STALE_MARK not in e
    assert e["panel"] == ti.TWO_READER_PANEL and e["instrument"] == "v1"
    assert written["first"] == d["first"] and written["last"] == d["last"]
    # another four-reader entry is left: the file's own _source stays, plus the note
    src = dict(written["_source"])
    assert ti.TWO_READER_PANEL in src.pop("two_reader_panel") and src == d["_source"]
    assert ti.subset("fam") == ["a", "e"]


@pytest.mark.parametrize(
    ("kw", "msg"),
    [
        ({"frontier": ["astra"]}, "panel_label"),
        ({"panel_label": "x"}, "panel_label"),
        ({"frontier": ["astra"], "panel_label": ti.TWO_READER_PANEL}, "no hosted reader"),
        ({"frontier": ["gpt-4o-mini"], "panel_label": "x"}, "not frontier"),
    ],
)
def test_gate_adapted_frontier_argument_checks(adapted, kw, msg):
    root, out = adapted
    with pytest.raises(ValueError, match=msg):
        ti.gate_adapted(out, **kw)
    assert not (root / ti.ADAPTED_FILE).exists()


def test_cli_gate_adapted_passes_the_frontier_through(adapted, capsys):
    from wsbench.cli import TextInversion

    root, _ = adapted
    t = TextInversion()
    t.stage, t.out, t.frontier = "gate_adapted", str(_two_reader_run(root)), "none"
    t.finalize()
    assert t.execute() == 0 and "fam: 2/5 ATI" in capsys.readouterr().out
    assert json.loads((root / ti.ADAPTED_FILE).read_text())["fam"]["panel"] == ti.TWO_READER_PANEL
    t = TextInversion()
    t.stage, t.out, t.frontier = "gate_adapted", str(_two_reader_run(root)), "astra"
    t.finalize()
    assert t.execute() == 2 and "panel_label" in capsys.readouterr().err
