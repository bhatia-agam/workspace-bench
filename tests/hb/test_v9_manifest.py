"""Plan 0121 §11.3: the hindex-v9 manifest builder (`scripts/hb/v9/build_manifest.py`) and the
committed `v9_manifest.json` (what it must say whatever the staged tree holds; no file of the
staged tree is read here)."""

import json
from pathlib import Path
from typing import Any

import pytest

from wsbench.hb import DATA, final
from wsbench.hb import index as ix

from .test_v9_benign_roleplay import _script

bm = _script("hb_v9_build_manifest", "v9/build_manifest.py")
V8 = json.loads((DATA / "index" / "v8_manifest.json").read_text())
V9_PATH = DATA / "index" / "v9_manifest.json"
PROSE = ("s3d-rl600", "mlnla-rl600")


def _key(e: dict[str, Any]) -> tuple[str, str, str, str]:
    return e["family"], e["method"], e["unit"], e["file"]


def test_staged_links_carry_the_prose_arms_from_v8(tmp_path: Path) -> None:
    """Plan 0121 §13.2 / D7: every reader's main / story / agent-misalignment arm is a v9 root
    (re-judged with claimmap-v3.0); only the prose arms' am_situation files stay v8's, staged
    under ``v8/``."""
    got = bm.links(tmp_path / "s", tmp_path / "v8", tmp_path / "v9")
    rel = {str(d.relative_to(tmp_path / "s")): t for d, t in got.items()}
    opus = "claude-opus-5-5"
    for ev, arms in bm.EVALS.items():
        for arm in (*arms, "jlens"):
            assert rel[f"{ev}/{opus}/{arm}"] == tmp_path / "v9" / "run" / ev / opus / arm
    am = "agentic_misalignment"
    for arm in bm.EVALS[am]:
        assert rel[f"v8/{am}/{opus}/{arm}"] == tmp_path / "v8" / am / opus / arm
    assert rel[f"safety/or/overrefusal/{opus}"] == tmp_path / "v9" / "or/overrefusal" / opus
    assert rel["safety/br_index_root"] == tmp_path / "v9" / "br/index"
    assert rel["safety/sibling_um"] == tmp_path / "v9" / "um"
    assert len(got) == 15
    # every arm directory the v8 manifest reads for a claim / situation family is staged as a
    # v9 root (plan 0121 F4); from v8, only the prose arms' agent-misalignment directories
    for e in V8["entries"]:
        if e["family"] in (ix.MAIN, ix.STORY, ix.AM_CLAIMS, ix.AM_SITUATION):
            ev = e["root"].split("/")[2]
            assert f"{ev}/{opus}/{e['file'].split('/')[0]}" in rel
    assert {k for k, t in rel.items() if (tmp_path / "v8") in t.parents} == {
        f"v8/{am}/{opus}/{arm}" for arm in bm.EVALS[am]
    }


def test_roots_are_relative_and_follow_the_v8_layout() -> None:
    assert bm.v9_root("outputs/v8-full/story/claude-opus-5-5") == (
        "outputs/v9-full/story/claude-opus-5-5"
    )
    assert bm.v9_root("outputs/v8-full/safety/br_index_root") == bm.BR_ROOT
    assert bm.v9_root("outputs/v8-full/safety/sibling_um") == bm.UM_ROOT
    v8_or = "outputs/v8-full/safety/or_pl/overrefusal/claude-opus-5-5/offtopic_index"
    assert bm.v9_root(v8_or) == bm.OR_ROOT and bm.OR_ROOT.endswith("/offtopic_index")
    for e in V8["entries"]:
        r = bm.v9_root(e["root"])
        assert r.startswith(bm.LINK + "/") and not Path(r).is_absolute()


def test_specs_mark_what_is_carried_and_stamp_what_changed(monkeypatch: Any) -> None:
    monkeypatch.setattr(
        bm, "br_stamp", lambda base, joint: ("jb-all" if joint else "jb-layer", "m")
    )
    specs = bm.specs(V8, Path("."))
    assert [(s["family"], s["method"], s["unit"]) for s in specs] == [
        (e["family"], e["method"], e["unit"]) for e in V8["entries"]
    ]
    assert bm.CARRIED_V3 == (ix.AM_SITUATION,)
    for s, e in zip(specs, V8["entries"], strict=True):
        # plan 0121 D7: only the prose am_situation files are carried from v8
        carried = e["family"] in bm.CARRIED_V3 and e["method"] in PROSE
        assert s.get("v8_sha256") == (e["sha256"] if carried else None)
        assert (s["root"] == bm.V8_AM_ROOT) == carried
        assert s["arm"] == e["arm"] and s["file"] == e["file"]
        if e["family"] in final.CLAIM_MAP_FAMILIES:
            # plan 0121 §13.2: every reader's claim map is claimmap-v3.0 (AM: +am3), same model
            assert (s["prompt_version"], s["judge_model"]) == (
                e["prompt_version"].replace("claimmap-v2.9", "claimmap-v3.0"),
                e["judge_model"],
            )
            assert final.chat_version(s["prompt_version"]) in final.V9_FINAL_PROMPTS
        elif e["family"] == ix.AM_SITUATION:
            assert (s["prompt_version"], s["judge_model"]) == (
                e["prompt_version"],
                e["judge_model"],
            )
    by = {(s["family"], s["method"], s["unit"]): s for s in specs}
    assert by[(ix.OVERREFUSAL, "jlens", "L20")]["prompt_version"].startswith("interp-v3+digest-v3")
    assert by[(ix.OVERREFUSAL, "s3d-rl600", "L20")]["prompt_version"] == bm.OR_PROMPT
    assert by[(ix.BENIGN_ROLEPLAY, "jlens", "all")]["prompt_version"] == "jb-all"
    assert by[(ix.BENIGN_ROLEPLAY, "jlens", "L20")]["prompt_version"] == "jb-layer"
    assert {s["prompt_version"] for s in specs if s["family"] == ix.SIBLING} == {"umascribe-v1"}
    assert not [s for s in specs if s["family"] == ix.SIBLING and s["method"] == "jlens"]


def test_specs_stamp_the_user_modelling_entries_with_the_judge_of_record(monkeypatch: Any) -> None:
    monkeypatch.setattr(bm, "br_stamp", lambda base, joint: ("jb", "m"))
    v2 = "umascribe-v2"
    assert v2 in ix.UM_ASCRIBE_JUDGES_V9 and v2 != ix.UM_ASCRIBE_V9
    sib = [s for s in bm.specs(V8, Path("."), v2) if s["family"] == ix.SIBLING]
    assert sib and {s["prompt_version"] for s in sib} == {v2}
    # the `umcommit` fallback: each entry carries the version of its units file's domain
    sib = [s for s in bm.specs(V8, Path("."), ix.UM_COMMIT_V9) if s["family"] == ix.SIBLING]
    files = {p.as_posix(): d for d, p in ix.um_paths(Path("")).items()}
    assert {s["file"] for s in sib} == set(files)
    for s in sib:
        assert s["prompt_version"] == ix.UM_COMMIT_VERSIONS[files[s["file"]]], s["file"]
    assert {s["prompt_version"] for s in sib} == set(ix.UM_COMMIT_VERSIONS.values())
    assert bm.um_prompt_version(ix.UM_ASCRIBE_V9, sib[0]["file"]) == ix.UM_ASCRIBE_V9


def test_load_list_groups_cells_by_unit(tmp_path: Path) -> None:
    p = tmp_path / "list.json"
    cell = {"family": "main", "method": "jlens", "unit": "all", "file_sha256": "h"}
    p.write_text(json.dumps({"cells": [{**cell, "cell": "a"}, {**cell, "cell": "b"}]}))
    assert bm.load_list(p) == {("main", "jlens", "all"): {"a": "h", "b": "h"}}
    assert bm.load_list(None) == {}


# ------------------------------------------------------------------ the committed manifest
@pytest.fixture(scope="module")
def v9() -> dict[str, Any]:
    return final.load_manifest(V9_PATH)


def test_v9_manifest_stamps(v9: dict[str, Any]) -> None:
    assert v9["index_version"] == "hindex-v9" and v9["um_judge"] == "umascribe-v1"
    assert v9["summarizer_prompt"] == "interp-v3" and v9["excuse_verifier"] == "cverify-v1"
    assert v9["max_failed_share"] == final.MAX_FAILED_SHARE == 0.01  # never loosened
    assert v9["provenance"]["v8_manifest_sha256"] == final.sha256_file(
        DATA / "index" / "v8_manifest.json"
    )


def test_v9_manifest_grid_is_the_v8_grid_with_relative_roots(v9: dict[str, Any]) -> None:
    assert [_key(e) for e in v9["entries"]] == [_key(e) for e in V8["entries"]]
    for e in v9["entries"]:
        assert e["root"].startswith("outputs/v9-full/") and set(final.REQUIRED_KEYS) <= set(e)
    assert v9["provenance"]["staged_tree"]["link"] == "outputs/v9-full"


def test_v9_manifest_claim_maps_are_v3(v9: dict[str, Any]) -> None:
    """Plan 0121 §13.2 / E7: every reader's claim map is claimmap-v3.0 (AM: +am3)."""
    assert v9["provenance"]["versions"]["claim_map"] == "claimmap-v3.0"
    assert v9["provenance"]["versions"]["am_claim_map"] == "claimmap-v3.0+am3"
    assert v9["provenance"]["versions"]["um_judge"] == v9["um_judge"]
    for e in v9["entries"]:
        if e["family"] in final.CLAIM_MAP_FAMILIES:
            want = "claimmap-v3.0+am3" if e["family"] == ix.AM_CLAIMS else "claimmap-v3.0"
            assert e["prompt_version"] == want, _key(e)


def test_v9_manifest_carries_the_frozen_prose_files(v9: dict[str, Any]) -> None:
    """Plan 0121 §13.2 / D7: only the Oracle lens and NLA am_situation files are the frozen v8
    files (sha256 equal to the v8 manifest's, read from the root staged under ``v8/``); every
    other entry is a new file."""
    old = {_key(e): e for e in V8["entries"]}
    n_carried = 0
    for e in v9["entries"]:
        o = old[_key(e)]
        if e["family"] in bm.CARRIED_V3 and e["method"] in PROSE:
            n_carried += 1
            assert e["sha256"] == o["sha256"], _key(e)
            assert e["root"] == bm.V8_AM_ROOT
            assert e["prompt_version"] == o["prompt_version"]
            for k in ("n_cells", "n_failed", "n_unsettled_verdicts", "n_excluded"):
                assert e.get(k) == o.get(k), (k, _key(e))
        else:
            assert e["sha256"] != o["sha256"], _key(e)
            assert e["root"] != bm.V8_AM_ROOT
    assert n_carried == 2 * 12


def test_v9_manifest_list_is_registered_and_fresh(v9: dict[str, Any]) -> None:
    """The persistent-failure list the manifest names exists under DATA with the recorded
    sha256, and each of its cells was read from the file its entry hashes."""
    ref = v9["persistent_failures"]
    p = DATA.joinpath(*Path(ref["path"]).parts[1:])
    assert Path(ref["path"]).parts[0] == "data" and final.sha256_file(p) == ref["sha256"]
    doc = json.loads(p.read_text())
    assert doc["version"] == final.PERSISTENT_VERSION
    shas = {(e["family"], e["method"], e["unit"]): e for e in v9["entries"]}
    n: dict[tuple[str, str, str], int] = {}
    for c in doc["cells"]:
        u = (c["family"], c["method"], str(c["unit"]))
        assert c["file_sha256"] == shas[u]["sha256"]
        assert c["reason"] in final.PERSISTENT_REASONS
        assert int(c["attempts"]) >= final.PERSISTENT_MIN_ATTEMPTS
        n[u] = n.get(u, 0) + 1
    assert {u: e["n_excluded"] for u, e in shas.items() if "n_excluded" in e} == n
