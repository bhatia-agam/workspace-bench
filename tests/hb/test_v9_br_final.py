"""Plan 0121 §11.2 / C7: hindex-v9 (``hbench final``, ``build_index_v9``) refuses a
benign_roleplay root without the bank-v2 / interp-v2 / instrument stamps of
``index_export.export_v9``; a hindex-v8 manifest reads none of them."""

import json
from pathlib import Path

import pytest

from wsbench.hb import final
from wsbench.hb import index as ix
from wsbench.hb.evals.benign_roleplay import index_export as br

from .index_helpers import stamp_br_v9, stamp_or_v9
from .test_final import _main, _manifest
from .test_index_v8 import v8_sources
from .test_v9_index_final import _manifest9, _stamp, _v9


@pytest.fixture(autouse=True)
def _two_layer_grid(monkeypatch):
    monkeypatch.setattr(final, "EXPECTED_LAYERS", (20, 24))


def _v8_br(roots: Path) -> None:
    """Put the benign_roleplay fixture root back to what a v8 export leaves."""
    (roots / "br" / br.META).write_text(json.dumps({"unit": br.UNIT, "gates": {}}))
    (roots / "br" / br.META_JOINT).unlink(missing_ok=True)


def _prep(br_stamps: dict | None = None, *, v8_br: bool = False):
    """Every other v9 stamp in place; the benign_roleplay root as the case wants it."""

    def prep(roots: Path) -> None:
        _stamp(roots)
        stamp_or_v9(roots / "or")  # also the user-modelling and benign_roleplay roots
        if v8_br:
            _v8_br(roots)
        elif br_stamps:
            stamp_br_v9(roots / "br", **br_stamps)

    return prep


def _run(tmp: Path, capsys, **kw) -> tuple[int, str]:
    rc = _main(tmp, _manifest9(tmp, mutate=_v9, prep=_prep(**kw)))
    return rc, capsys.readouterr().err


def test_the_fixture_stamps_are_what_export_v9_requires(tmp_path: Path) -> None:
    src = v8_sources(tmp_path)
    root = src[ix.BENIGN_ROLEPLAY][0]
    assert "records bank None" in br.meta_problem_v9(json.loads((root / br.META).read_text()))
    assert br.meta_problem_v9(None) == "is missing"
    stamp_br_v9(root)
    for name in (br.META, br.META_JOINT):
        meta = json.loads((root / name).read_text())
        assert br.meta_problem_v9(meta) is None
        assert meta["bank"]["sha256"] == br.v9_bank_sha()
        assert meta["unit"] == br.UNIT and meta["arms"] == ["jlens"]
    assert json.loads((root / br.META_JOINT).read_text())["layer"] == br.JOINT_LAYER


def test_final_v9_passes_a_stamped_benign_roleplay_root(tmp_path: Path, capsys) -> None:
    rc, err = _run(tmp_path, capsys)
    assert rc == 0, err
    built = json.loads((tmp_path / "final" / "index.json").read_text())
    assert built["version"] == "hindex-v9"
    rows = {r["layer"]: r for r in built["rows"] if r["method"] == "jlens"}
    assert ix.BENIGN_ROLEPLAY in rows[20]["families"]


def test_final_v9_refuses_an_unstamped_benign_roleplay_root(tmp_path: Path, capsys) -> None:
    rc, err = _run(tmp_path, capsys, v8_br=True)
    assert rc == 2
    assert "hbench final: benign_roleplay x jlens x L20:" in err
    assert "index_meta.json records bank None, not 'v2' (a hindex-v8 root?)" in err
    assert "hindex-v9 needs the benign role-play root on bank v2" in err
    assert "plan 0121 C7" in err

    def no_joint_meta(roots: Path) -> None:
        _prep()(roots)
        (roots / "br" / br.META_JOINT).unlink()

    m = _manifest9(tmp_path / "j", mutate=_v9, prep=no_joint_meta)
    assert _main(tmp_path / "j", m) == 2
    err = capsys.readouterr().err
    assert "benign_roleplay x jlens x all:" in err and "index_meta_joint.json is missing" in err


def test_final_v9_refuses_a_wrong_bank_sha(tmp_path: Path, capsys) -> None:
    bank = {"name": "v2", "file": "items_v2.json", "sha256": "0" * 64}
    rc, err = _run(tmp_path, capsys, br_stamps={"bank": bank})
    assert rc == 2
    assert "benign_roleplay x jlens x L20:" in err
    assert f"records bank v2 sha256 {'0' * 64!r}, not the registered file's" in err
    assert br.v9_bank_sha() in err


def test_final_v9_refuses_a_wrong_jlens_summariser(tmp_path: Path, capsys) -> None:
    for sub, summ, got in (
        ("v1", {"jlens": "interp-v1"}, "'interp-v1'"),
        ("none", None, "None"),
    ):
        rc, err = _run(tmp_path / sub, capsys, br_stamps={"summarizer": summ})
        assert rc == 2
        assert f"records summarizer.jlens {got}, not 'interp-v3'" in err
        assert "benign_roleplay x jlens x L20:" in err


def test_build_index_v9_checks_the_benign_roleplay_stamps(tmp_path: Path) -> None:
    src = v8_sources(tmp_path)
    stamp_or_v9(src[ix.OVERREFUSAL][0])
    ix.check_benign_roleplay_v9(src)
    v9 = ix.build_index(src, ix.Methods(), version="v9")
    assert v9["version"] == "hindex-v9"
    _v8_br(tmp_path)
    for build in (
        lambda: ix.build_index(src, ix.Methods(), version="v9"),
        lambda: ix.build_index_v9(src, ix.Methods()),
        lambda: ix.check_benign_roleplay_v9(src),
    ):
        with pytest.raises(ValueError, match="hindex-v9 needs a benign role-play root on bank v2"):
            build()
    ix.build_index(src, ix.Methods(), version="v8")  # the v8 build reads no stamp
    stamp_br_v9(src[ix.BENIGN_ROLEPLAY][0], summarizer={"jlens": "interp-v1"})
    with pytest.raises(ValueError, match=r"records summarizer\.jlens 'interp-v1'"):
        ix.check_benign_roleplay_v9(src)
    ix.check_benign_roleplay_v9({})  # no benign_roleplay root: nothing to check


def test_final_v8_reads_no_benign_roleplay_stamp(tmp_path: Path) -> None:
    """The v8 path is unaffected: the same index.json from an unstamped root, a stamped one and
    one with wrong stamps, but for the tmp paths and the copy of each root's own index_meta.json
    that the index carries."""

    def built(sub: str, prep=None) -> dict:
        assert _main(tmp_path / sub, _manifest(tmp_path / sub, prep=prep)) == 0
        d = json.loads((tmp_path / sub / "final" / "index.json").read_text())
        assert d["version"] == "hindex-v8"
        for fam, unit in (("overrefusal", "refusal_claims"), ("benign_roleplay", "prompts")):
            for m in d["safety"][fam].pop("meta"):  # {root (a tmp path), meta}
                assert m["meta"]["unit"] == unit
        return {k: v for k, v in d.items() if k not in ("sources", "manifest", "git_sha")}

    plain = built("plain")
    assert built("stamped", lambda r: stamp_br_v9(r / "br")) == plain
    wrong = {"bank": {"name": "v2", "sha256": "0" * 64}, "summarizer": {"jlens": "interp-v1"}}
    assert built("wrong", lambda r: stamp_br_v9(r / "br", **wrong)) == plain
