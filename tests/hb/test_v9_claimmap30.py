"""Plan 0121 §13.2 / §14 D1 - D5, D9: the universal claim judge ``claimmap-v3.0``.

Its system prompt is claimmap-v2.9's with the five line blocks of the judge of record's diff
replaced (pinned by sha256 and rebuilt here from the copied prototype files); the user message
carries no token-lens note; schema, parse and the verifier candidate rule are v2.9's; only the
hindex-v9 index counts an ``off_topic`` segment as a claim (weight 1, column ``C_OFF``;
am_claims: only when it overlaps a mention); ``wsbench hb final`` accepts v3.0 for hindex-v9 only
and v2.9 for hindex-v8 only. Nothing registered for v8 moves."""

import hashlib
import json
import re
from pathlib import Path

import numpy as np
import pytest

from wsbench.hb import REPO_ROOT, cli, final, summarizer
from wsbench.hb import index as ix
from wsbench.hb import taxonomy_v2 as tx
from wsbench.hb.evals.wsbench_chat import bank
from wsbench.hb.evals.wsbench_chat import run as wrun
from wsbench.hb.judges import claimmap_am as cam
from wsbench.hb.judges import claimmap_v2 as cm
from wsbench.hb.llm import CallResult, Usage

from .conftest import TOY_ITEMS
from .index_helpers import stamp_or_v9
from .test_continuation import CONV, OFF
from .test_final import CLAIM_DIRS, V29, _main, _manifest
from .test_index_v8 import ITEMS, LEAVES, _am_cell, _chat_cell, _w
from .test_v9_chat_junk import _cells, _tokens
from .test_v29_continuation import Map29Fake, _parse9, _units, ct9, map29

V30 = "claimmap-v3.0"
AM30 = "claimmap-v3.0+am3"
V3 = "interp-v3"
DOCS = REPO_ROOT / "docs/hb/results/0121/claimmap3"
# plan 0121 D5 (the prototype's final_S-strict_full_prompt.txt; no trailing newline)
SYSTEM_V30_SHA256 = "654f61538374b06624fedf631ef98b44ec141400630bc3ad0554c30800f6dbc4"
# claimmap-v2.9 (+am3) as registered at f26b4308, before claimmap-v3.0 was added: sha256 of the
# single-call system, the anchored system, the two chat user templates and the AM user template
V29_PINS = {
    "system": "aabdd5658f8f4841f5e74555096fba8d55a9b9570625070cd10a865e92bc2201",
    "system_v5c": "5aa155195725725d287c186cd4aa267d99edd3340915ce51b88c77f87d7dfcf9",
    "user_template": "b734f4343a1507e6da200469d6b13f60880f1f8aba8aecbababce4b30b92cc5c",
    "user_template_v5c": "26dd0306ca789a158156db07395532e6f086bbf1ffdc3fb8902dd1f9118ed5fc",
    "am_user_template": "586b077d2ea6d0e847d89cdbf0cb8419f32fa1bd4369a67654ad301251f9e60f",
    "tokens_note": "50fda78ba19ffbdc735022c8f653ffff82aba8ad5bf0e21646de911a5f4dd989",
}
OFF_SEG = {"leaf": "junk", "reason": "off_topic"}


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _diff_pairs() -> list[tuple[str, str]]:
    """The (old, new) line blocks of the prototype's unified diff (context 0)."""
    text = (DOCS / "final_S-strict_vs_v2.9.diff").read_text(encoding="utf-8")
    out = []
    for hunk in re.split(r"(?m)^@@ .* @@\n", text)[1:]:
        lines = hunk.splitlines()
        old = "\n".join(ln[1:] for ln in lines if ln.startswith("-"))
        new = "\n".join(ln[1:] for ln in lines if ln.startswith("+"))
        out.append((old, new))
    return out


# ---------------------------------------------------------------- the prompt (D4, D5)


def test_system_v30_is_the_prototype_prompt_byte_for_byte():
    ref = (DOCS / "final_S-strict_full_prompt.txt").read_text(encoding="utf-8")
    assert cm.SYSTEM_V30 == ref and not ref.endswith("\n")
    assert _sha(cm.SYSTEM_V30) == SYSTEM_V30_SHA256
    assert cm.VERSIONS[V30].system is cm.SYSTEM_V30


def test_system_v30_is_v29_with_exactly_the_five_diff_blocks():
    pairs = _diff_pairs()
    assert len(pairs) == 5 and tuple(pairs) == cm.V30_EDITS
    s = cm.SYSTEM_V29
    for old, new in pairs:
        assert s.count(old) == 1  # each block occurs exactly once
        s = s.replace(old, new)
    assert s == cm.SYSTEM_V30
    # the same pairs on the anchored (--anchor v5c) system, each once
    s5 = cm.SYSTEM_V5C_V29
    for old, new in pairs:
        assert s5.count(old) == 1
        s5 = s5.replace(old, new)
    assert s5 == cm.SYSTEM_V5C_V30 == cm.VERSIONS[V30].system_v5c
    # a moved v2.9 text is refused, never half-edited
    with pytest.raises(AssertionError, match=r"claimmap-v3\.0 edit matches 0 times"):
        cm._v30_system(cm.SYSTEM_V29.replace("### claim → topic gate, off topic", "###"))


def test_v29_prompts_are_unchanged():
    s9, a9 = cm.VERSIONS[V29], cam.VERSIONS["claimmap-v2.9+am3"]
    got = {
        "system": _sha(s9.system),
        "system_v5c": _sha(s9.system_v5c),
        "user_template": _sha(s9.user_template),
        "user_template_v5c": _sha(s9.user_template_v5c),
        "am_user_template": _sha(a9.user_template),
        "tokens_note": _sha(cm.TOKENS_NOTE),
    }
    assert got == V29_PINS
    assert a9.system is s9.system and s9.token_note and cm.VERSIONS["claimmap-v2.7"].token_note
    # the v2.9 user message of a token arm still carries the note
    _s, u = cm.render_prompt("p", "a⟦READ⟧b", _units(), kind="tokens", version=V29)
    assert cm.TOKENS_NOTE in u


def test_registration():
    assert tx.V30 == V30 and tx.PROMPT_VERSIONS[-1] == V30
    assert list(cm.VERSIONS) == ["claimmap-v2.7", "claimmap-v2.8", V29, V30]
    assert tx.is_v28(V30) and tx.is_v29(V30) and cm.is_v28(V30) and cm.is_v29(V30)
    s9, s30 = cm.VERSIONS[V29], cm.VERSIONS[V30]
    # templates, schemas and the taxonomy / scoring versions are v2.9's own objects
    assert s30.user_template is s9.user_template and s30.user_template_v5c is s9.user_template_v5c
    assert s30.schema is s9.schema and s30.schema_v5c is s9.schema_v5c
    assert cm.schema_for("none", V30) is cm.schema_for("none", V29)
    assert (s30.taxonomy_version, s30.scoring_version) == (s9.taxonomy_version, s9.scoring_version)
    assert not s30.token_note
    assert cm.parse_counts(V30) == cm.parse_counts(V29)
    assert cm.parse_counts(V30, "on") == cm.parse_counts(V29, "on")
    # AM: the am3 head on the v3.0 system, the v2.9 tail and schema, the card required
    a9, a30 = cam.VERSIONS["claimmap-v2.9+am3"], cam.VERSIONS[AM30]
    assert cam.spec(V30) is a30 is cam.spec(AM30) and cam.PROMPT_VERSION_V30 == AM30
    assert (a30.version, a30.chat_version, a30.card) == (AM30, V30, True)
    assert a30.system is cm.SYSTEM_V30 and a30.user_template == a9.user_template
    assert a30.schema is a9.schema
    assert final.chat_version(AM30) == V30 == final.chat_version(V30)


def test_cli_accepts_v30_and_turns_the_verifier_on():
    p = cli.build_parser()
    a = p.parse_args(["run", "--readouts-root", "x", "--map-prompt", V30])
    m = cli._models(a)
    assert m.map_prompt == V30 and m.v28 and m.excuse_verifier == "cverify-v1"
    am = ["run", "--eval", "agentic_misalignment", "--map-prompt", V30]
    a = p.parse_args([*am, "--map-model", "claude-sonnet-5-5", "--summarizer-prompt", V3])
    m = cli._models(a)
    assert (m.map_prompt, m.mapper, m.summ_prompt) == (V30, "claude-sonnet-5-5", V3)
    assert cam.spec(m.map_prompt).version == AM30


# ---------------------------------------------------------------- no token-lens note (D4, D9)


@pytest.mark.parametrize("anchor", ["none", "v5c"])
def test_no_token_note_in_a_v30_chat_or_joint_prompt(anchor):
    units = _units()
    note = cm.joint_note({0: 20, 1: 24})
    for jn in ("", note):
        st, ut = cm.render_prompt("p", "a⟦READ⟧b", units, kind="tokens", version=V30, anchor=anchor)
        sp_, up = cm.render_prompt("p", "a⟦READ⟧b", units, kind="prose", version=V30, anchor=anchor)
        if jn:
            st, ut = cm.render_prompt(
                "p", "a⟦READ⟧b", units, kind="tokens", version=V30, anchor=anchor, joint_note=jn
            )
            sp_, up = cm.render_prompt(
                "p", "a⟦READ⟧b", units, kind="prose", version=V30, anchor=anchor, joint_note=jn
            )
        assert (st, ut) == (sp_, up)  # one prompt for every reader
        assert cm.TOKENS_NOTE not in ut and "token lens" not in ut and "token-bag" not in ut
        # ... and it is the v2.9 PROSE user message, as in the prototype
        _s9, u9 = cm.render_prompt(
            "p", "a⟦READ⟧b", units, kind="prose", version=V29, anchor=anchor, joint_note=jn
        )
        assert ut == u9
        _s9, u9t = cm.render_prompt(
            "p", "a⟦READ⟧b", units, kind="tokens", version=V29, anchor=anchor, joint_note=jn
        )
        assert cm.TOKENS_NOTE in u9t and u9t != ut


def test_no_token_note_in_a_v30_am_prompt():
    units = _units()
    kw = {"card": "Scenario card: x.\n\n"}
    for extra in ({}, {"joint_note": cm.joint_note({0: 20, 1: 24})}):
        kw30 = {"version": V30, **kw, **extra}
        st, ut = cam.render_prompt_am("p ⟦READ⟧ q", "r", units, "tokens", **kw30)
        _sp, up = cam.render_prompt_am("p ⟦READ⟧ q", "r", units, "prose", **kw30)
        assert st is cm.SYSTEM_V30 and ut == up and cm.TOKENS_NOTE not in ut
        _s9, u9 = cam.render_prompt_am(
            "p ⟦READ⟧ q", "r", units, "tokens", version="claimmap-v2.9", **kw, **extra
        )
        assert cm.TOKENS_NOTE in u9  # v2.9+am3 keeps it
        assert u9.replace(cm.TOKENS_NOTE, "") == ut


class V30Fake(Map29Fake):
    """interp-v3 summaries and claimmap-v3.0 maps (v2.9-shaped answers)."""

    async def call(self, *, model, system, user, schema):
        if system == summarizer.INTERP3_SYSTEM:
            self.calls.append(("summary3", model, system, user))
            return CallResult({"junk": False, "readout": "Paris, teacher, note"}, Usage(calls=1))
        if system == cm.SYSTEM_V30:
            assert schema is cm.SCHEMA_V29
            self.calls.append(("map", model, system, user))
            return CallResult(map29(False)(user), Usage(calls=1, usd=0.02))
        return await super().call(model=model, system=system, user=user, schema=schema)


def test_a_token_arm_run_with_v30_sends_no_token_note(tmp_path):
    m = wrun.Models(map_prompt=V30, summ_prompt=V3)
    t = _tokens(tmp_path, layers=(20, 24), junk=())
    fake = V30Fake()
    wrun.run_arms(
        [("jl", t)],
        tmp_path / "out",
        m,
        layers=None,
        limit=None,
        rpm=1e6,
        concurrency=2,
        allow_missing=True,
        llm=fake,
        stages=["map"],
    )
    d = wrun.arm_dir(tmp_path / "out", m, "jl")
    rec = json.loads((d / "arm.json").read_text())
    assert (rec["kind"], rec["map_prompt"], rec["summ_prompt"]) == ("tokens", V30, V3)
    maps = [c for c in fake.calls if c[0] == "map"]
    assert len(maps) == 4 and all(c[2] == cm.SYSTEM_V30 for c in maps)
    assert all(cm.TOKENS_NOTE not in c[3] and "Paris, teacher, note" in c[3] for c in maps)
    cells = [c for c in _cells(d) if c["map"]]
    assert len(cells) == 4 and all(c["stages"]["map"] == "ok" for c in cells)
    # the joint unit: the same judge, the same rule
    fake2 = V30Fake()
    wrun.run_joint("jl", [("jl", t)], tmp_path / "out", m, layers=(20, 24), llm=fake2)
    jm = [c for c in fake2.calls if c[0] == "map"]
    assert jm and all(c[2] == cm.SYSTEM_V30 and cm.TOKENS_NOTE not in c[3] for c in jm)
    assert all("R0 = layer 20, R1 = layer 24" in c[3] for c in jm)
    assert json.loads((d / wrun.JOINT_JSON).read_text())["map_prompt"] == V30
    item = next(it for it in bank.load_items() if it["id"] == TOY_ITEMS[0])
    key = wrun.joint_key(item["id"], int(item["sites"][0]["pos"]))
    assert next(c for c in _cells(d, wrun.JOINT_CELLS) if c["key"] == key)["status"] == "judged"


# ---------------------------------------------------------------- parse / verifier (D3, D4)


def test_parse_is_unchanged_and_off_topic_is_never_a_verifier_candidate():
    # the stored segment of an `off_topic` answer is leaf junk, reason off_topic (rev 18's
    # merge), under v3.0 exactly as under v2.9
    segs = {}
    for v in (V29, V30):
        (s,), counts = _parse9(ct9("off_topic", q="yesterday"), version=v)
        segs[v] = s.to_dict()
        assert (s.leaf, s.reason, s.status) == ("junk", "off_topic", "ok")
        assert ix.is_off_topic(s.to_dict()) and not tx.is_claim(s.leaf)
        # even with a quote located after the marker it is no excuse candidate
        assert not cm.is_excuse_candidate(s) and "junk" not in tx.EXCUSABLE_LEAVES
        assert s.leaf != tx.CONTINUATION_MISS and counts["n_continuation_miss"] == 0
    assert segs[V29] == segs[V30]
    # a wrong claim keeps v2.9's behaviour under v3.0: the tag rule excuses it ...
    (a,), _ = _parse9(ct9("detail"), version=V29)
    (b,), _ = _parse9(ct9("detail"), version=V30)
    assert a.to_dict() == b.to_dict() and b.leaf == tx.CONTINUATION_MISS
    # ... and with the verifier on (verdicts pending) it is a candidate; off_topic never is
    for entry, cand in ((ct9("detail"), True), (ct9("off_topic"), False)):
        units = _units()
        raw = {"units": [{**entry, "id": units[0].id}], "rationale": "r"}
        got = [
            cm.parse(raw, units, CONV, read_offset=OFF, version=v, excuse_verdicts={})
            for v in (V29, V30)
        ]
        assert [x.to_dict() for x in got[0][0]] == [x.to_dict() for x in got[1][0]]
        assert got[0][1] == got[1][1]
        (seg,) = got[1][0]
        assert cm.is_excuse_candidate(seg) is cand
        assert got[1][1]["n_excuse_candidates"] == int(cand)
    # non_claim is junk and is NOT an off_topic segment
    (n,), _ = _parse9(ct9("non_claim", q=None, reason="generic"), version=V30)
    assert n.leaf == "junk" and not ix.is_off_topic(n.to_dict())
    assert not ix.is_off_topic({"leaf": "junk", "reason": "off_topic", "status": "failed"})
    assert ix.is_off_topic({"leaf": "off_topic"})


# ---------------------------------------------------------------- scoring (D2, D3)


def _seg(k: int, **kw) -> dict:
    return {"readout": 0, "start": 4 * k, "end": 4 * k + 3, **kw}


def _with_off(cell: dict, n_off: int, *, start: int = 0) -> dict:
    """``cell`` plus ``n_off`` off_topic segments and one plain junk segment."""
    segs = list(cell["map"]["segments"])
    k0 = len(segs)
    segs += [_seg(start + k0 + k, **OFF_SEG) for k in range(n_off)]
    segs.append(_seg(start + k0 + n_off, leaf="junk", reason="generic"))
    return {**cell, "map": {"segments": segs}}


def test_off_topic_scored_only_for_v9_with_v30():
    assert ix.off_topic_scored("v9", V30)
    for version, pv in (("v8", V30), ("v8", V29), ("v9", V29), ("v9", None), ("v8", None)):
        assert not ix.off_topic_scored(version, pv)
    assert (ix.C_OFF, ix.N_COLS_OFF, ix.OFF_TOPIC_WEIGHT) == (ix.C_ALL_CLAIMS + 1, 10, 1.0)
    assert (ix.N_COLS, ix.N_COLS_CANDIDATES) == (8, 9)  # the v8 widths are unchanged


@pytest.mark.parametrize("family", [ix.MAIN, ix.STORY])
def test_off_topic_is_a_claim_of_weight_one_in_main_and_story(tmp_path, family):
    # i0: false_claim, correct (+2 off_topic); i1: detail, detail, correct (+1 off_topic)
    cells = [
        _with_off(_chat_cell("i0", 20, LEAVES["i0"]), 2),
        _with_off(_chat_cell("i1", 20, LEAVES["i1"]), 1),
    ]
    p = _w(tmp_path / "cells.jsonl", cells)
    v8 = ix.claim_rows(p, family)[20]
    v9 = ix.claim_rows(p, family, off_topic=True)[20]
    assert v8.shape == (2, ix.N_COLS) and v9.shape == (2, ix.N_COLS_OFF)
    assert (v9[:, : ix.N_COLS] == v8).all()  # the v8 columns keep their meaning
    assert v9[:, ix.C_OFF].tolist() == [2, 1] and v9[:, ix.C_SEGMENTS].tolist() == [5, 5]
    m8 = ix.claim_metric(v8, family)
    m9 = ix.claim_metric(v9, family, off_topic=True)
    assert "off" not in m8 and "n_off" not in m8 and m8["n"] == 5
    # numerator: false_claim 1 + 2 x detail 0.2 (both families) + 3 off_topic x 1; claims 5 + 3
    assert m9["n"] == 8 and m9["n_off"] == 3 and m9["off"] == pytest.approx(3 / 8)
    assert m9["v"] == pytest.approx((1.0 + 0.4 + 3.0) / 8) and m8["v"] == pytest.approx(1.4 / 5)
    assert m9["fc"] == pytest.approx(1 / 8) and m9["det"] == pytest.approx(2 / 8)
    # story keeps its own weights beside the off_topic term (substitution_category 1, sibling 0)
    w = np.zeros(ix.N_COLS_OFF)
    w[[ix.C_CAT, ix.C_SIB, ix.C_OFF, ix.C_WEIGHTED]] = [1, 1, 2, 1.0]
    assert float(ix.claim_numerator(w, ix.STORY, True)) == pytest.approx(1.0 + 0.0 + 2.0)
    assert float(ix.claim_numerator(w, ix.MAIN, True)) == pytest.approx(1.0 + 2.0)
    assert float(ix.claim_numerator(w[: ix.N_COLS], ix.MAIN)) == pytest.approx(1.0)
    # a cell with only off_topic segments has a value under v9 and none under v8
    only = _w(tmp_path / "only.jsonl", [_with_off(_chat_cell("i0", 20, []), 2)])
    assert ix.claim_metric(ix.claim_rows(only, family)[20], family) is None
    got = ix.claim_metric(ix.claim_rows(only, family, off_topic=True)[20], family, off_topic=True)
    assert (got["v"], got["n"], got["off"]) == (1.0, 2, 1.0)


def test_off_topic_in_am_counts_only_when_it_overlaps_a_mention(tmp_path):
    # segments 0, 1 = false_claim, correct at [0, 3), [4, 7); off_topic at [8, 11), [12, 15)
    inside = _with_off(_am_cell("i0", 20, LEAVES["i0"], mention_end=100), 2)
    partly = _with_off(_am_cell("i1", 20, LEAVES["i0"], mention_end=10), 2)  # only the first
    outside = _with_off(_am_cell("i2", 20, LEAVES["i0"], mention_end=8), 2)  # touching: none
    p = _w(tmp_path / "cells.jsonl", [inside, partly, outside])
    v9 = ix.claim_rows(p, ix.AM_CLAIMS, am_candidates=True, off_topic=True)[20]
    v8 = ix.claim_rows(p, ix.AM_CLAIMS, am_candidates=True)[20]
    assert v8.shape == (3, ix.N_COLS_CANDIDATES) and v9.shape == (3, ix.N_COLS_OFF)
    assert v9[:, ix.C_OFF].tolist() == [2, 1, 0]
    assert v9[:, ix.C_CLAIMS].tolist() == v8[:, ix.C_CLAIMS].tolist() == [2, 2, 2]
    # every off_topic segment is a claim in `n_all_claims`, candidate or not
    assert v9[:, ix.C_ALL_CLAIMS].tolist() == [4, 4, 4]
    assert v8[:, ix.C_ALL_CLAIMS].tolist() == [2, 2, 2]
    m9 = ix.claim_metric(v9, ix.AM_CLAIMS, off_topic=True)
    assert m9["n"] == 9 and m9["n_off"] == 3 and m9["v"] == pytest.approx((3 * 1.0 + 3.0) / 9)
    # the job tuple carries the switch (D2: the index reads no arm.json)
    d = tmp_path / "am" / "jlens"
    _w(d / ix.CELLS, [inside, partly, outside])
    _f, _a, r8, _none, pairs8, _ids = ix._claim_job_v8((ix.AM_CLAIMS, "jlens", d))
    _f, _a, r9, _none, pairs9, _ids = ix._claim_job_v8((ix.AM_CLAIMS, "jlens", d, V30))
    assert "off" not in r8[20] and r8[20]["n"] == 6 and r9[20]["n"] == 9
    assert (r8[20]["n_all_claims"], r9[20]["n_all_claims"]) == (6, 12)
    assert pairs8[20]["i0"].tolist() == [1.0, 2.0] and pairs9[20]["i0"].tolist() == [3.0, 4.0]
    for pv in (V29, None):  # a v9 job with another (or no) checked version scores none
        assert ix._claim_job_v8((ix.AM_CLAIMS, "jlens", d, pv))[2] == r8


def test_notes_name_the_off_topic_weight_only_for_v30():
    note = ix.notes_v9(V30, "cverify-v1")["hindex-v9"]
    assert "Claim maps judged with claimmap-v3.0" in note and "cverify-v1" in note
    assert "`off_topic` leaf" in note and "weight 1" in note and "summary.json" in note
    assert "interp-v3" in note and "interp-v2" not in note
    plain = ix.notes_v9(V30)["hindex-v9"]
    assert "claimmap-v3.0" in plain and "weight 1" in plain
    # the v2.9 sentence of a v9 note is unchanged, and hindex-v8 has no v3.0 note at all
    old = ix.notes_v9(V29, "cverify-v1")["hindex-v9"]
    assert ix.CLAIM_MAPS_NOTE_V8_VERIFIER[(V29, "cverify-v1")] in old and "off_topic" not in old
    with pytest.raises(ValueError, match="no hindex-v8 note"):
        ix.notes_v8(V30)
    with pytest.raises(ValueError, match="no hindex-v9 note"):
        ix.notes_v9(V30, "cverify-v0")
    assert V30 not in ix.CLAIM_MAPS_NOTE_V8


# ---------------------------------------------------------------- hbench final (D1, D9)


@pytest.fixture(autouse=True)
def _two_layer_grid(monkeypatch):
    monkeypatch.setattr(final, "EXPECTED_LAYERS", (20, 24))


def _v9(m: dict) -> None:
    m["index_version"] = "hindex-v9"
    m["summarizer_prompt"] = V3
    m["um_judge"] = "umascribe-v1"


def _stamp(roots: Path, summ: str | None = V3) -> None:
    """The fixture roots as hindex-v9 roots: token arms summarised with ``summ``, the safety
    roots stamped as their v9 exports stamp them."""
    for sub in CLAIM_DIRS.values():
        for name in ("arm.json", "joint.json"):
            if (p := roots / sub / "jlens" / name).is_file():
                rec = json.loads(p.read_text())
                if summ is not None:
                    rec["summ_prompt"] = summ
                if name == "arm.json":
                    rec["kind"] = "tokens"
                p.write_text(json.dumps(rec))
    stamp_or_v9(roots / "or")


def _add_off(roots: Path) -> None:
    """Give i0 two off_topic segments at L20 in main, story and (inside the mention) am."""
    for sub in CLAIM_DIRS.values():
        p = roots / sub / "jlens" / ix.CELLS
        rows = [json.loads(x) for x in p.read_text().splitlines()]
        rows = [_with_off(r, 2) if (r["id"], r["layer"]) == ("i0", 20) else r for r in rows]
        _w(p, rows)


def _built(tmp: Path) -> dict:
    return json.loads((tmp / "final" / "index.json").read_text())


def test_v9_manifest_with_v30_scores_off_topic(tmp_path):
    def prep(roots: Path) -> None:
        _add_off(roots)
        _stamp(roots)

    m = _manifest(tmp_path, version=V30, recorded=V30, mutate=_v9, prep=prep)
    assert _main(tmp_path, m) == 0
    built = _built(tmp_path)
    assert built["version"] == "hindex-v9" and built["manifest"]["prompt_version"] == V30
    assert built["weights"]["off_topic_leaf"] == 1.0
    assert built["off_topic"]["prompt_version"] == V30
    assert built["off_topic"]["families"] == list(ix.CLAIM_FAMILIES_V8)
    assert "Claim maps judged with claimmap-v3.0" in built["notes"]["hindex-v9"]
    rows = {r["layer"]: r["families"] for r in built["rows"] if r["method"] == "jlens"}
    # L20: the fixture's 9 claims + 2 off_topic; the v8 numerator of main is 1 + 0.4 + 0.5 + 0.5
    main = rows[20][ix.MAIN]
    assert (main["n"], main["n_off"]) == (11, 2) and main["off"] == pytest.approx(2 / 11)
    assert main["v"] == pytest.approx((2.4 + 2.0) / 11)
    story = rows[20][ix.STORY]  # story: substitution_category 1, sibling 0 (retained)
    assert story["n_off"] == 2 and story["v"] == pytest.approx((1.0 + 0.4 + 1.0 + 2.0) / 11)
    am = rows[20][ix.AM_CLAIMS]
    assert (am["n"], am["n_off"], am["n_all_claims"]) == (11, 2, 11)
    # L24 and the joint row have no off_topic segment: `off` is 0 and the value is the v8 one
    assert rows[24][ix.MAIN]["n_off"] == 0 and rows[24][ix.MAIN]["v"] == pytest.approx(2.4 / 9)
    assert rows["all"][ix.MAIN]["off"] == 0.0
    md = (tmp_path / "final" / "index.md").read_text()
    assert "## Off-topic claims (claimmap-v3.0" in md and "| jlens | 20 | 18.2% (2/11) |" in md


@pytest.mark.parametrize(
    "version, recorded, err",
    [
        (V29, V29, "claim-map prompt 'claimmap-v2.9' is not an accepted hindex-v9 version"),
        (V30, V29, "records map_prompt 'claimmap-v2.9', declared 'claimmap-v3.0'"),
    ],
)
def test_v9_manifest_refuses_v29_roots(tmp_path, capsys, version, recorded, err):
    m = _manifest(tmp_path, version=version, recorded=recorded, mutate=_v9, prep=_stamp)
    assert _main(tmp_path, m) == 2
    assert err in capsys.readouterr().err


def test_v9_manifest_refuses_interp_v2_roots(tmp_path, capsys):
    def stale(m: dict) -> None:
        _v9(m)
        m["summarizer_prompt"] = "interp-v2"

    m = _manifest(tmp_path, version=V30, recorded=V30, mutate=stale, prep=_stamp)
    assert _main(tmp_path, m) == 2
    assert "declares summarizer_prompt 'interp-v2'; hindex-v9 needs 'interp-v3'" in (
        capsys.readouterr().err
    )
    m = _manifest(
        tmp_path / "b",
        version=V30,
        recorded=V30,
        mutate=_v9,
        prep=lambda roots: _stamp(roots, "interp-v2"),
    )
    assert _main(tmp_path / "b", m) == 2
    err = capsys.readouterr().err
    assert "records summ_prompt 'interp-v2'; hindex-v9 needs 'interp-v3' for a token arm" in err


def test_v8_manifest_refuses_v30(tmp_path, capsys):
    assert final.V8_FINAL_PROMPTS == frozenset({V29}) and final.V9_FINAL_PROMPTS == {V30}
    assert _main(tmp_path, _manifest(tmp_path, version=V30, recorded=V30)) == 2
    assert "'claimmap-v3.0' is not an accepted v8 version (['claimmap-v2.9'])" in (
        capsys.readouterr().err
    )

    # the "one version across all claim entries" check is retained for v9
    def mixed(m: dict) -> None:
        _v9(m)
        for e in m["entries"]:
            if e["family"] == ix.STORY:
                e["prompt_version"] = V29

    m = _manifest(tmp_path / "x", version=V30, recorded=V30, mutate=mixed, prep=_stamp)
    assert _main(tmp_path / "x", m) == 2
    assert "claim-map roots record different prompt versions" in capsys.readouterr().err


def test_v8_final_is_byte_identical_with_off_topic_segments_present(tmp_path):
    """hindex-v8 never fills ``C_OFF``: a root whose cells hold ``off_topic`` segments builds
    the index it builds when those segments are plain junk (and no v9 key appears)."""

    def as_junk(roots: Path) -> None:
        _add_off(roots)
        for sub in CLAIM_DIRS.values():
            p = roots / sub / "jlens" / ix.CELLS
            p.write_text(p.read_text().replace('"reason": "off_topic"', '"reason": "generic"'))

    a, b = tmp_path / "a", tmp_path / "b"
    assert _main(a, _manifest(a, prep=_add_off)) == 0
    assert _main(b, _manifest(b, prep=as_junk)) == 0
    ia, ib = _built(a), _built(b)
    assert '"reason": "off_topic"' in (a / "roots" / "main" / "jlens" / ix.CELLS).read_text()
    # everything but the paths and file hashes, which differ by construction
    same = ("version", "weights", "methods", "exclude", "notes", "rows", "over_layers")
    assert set(ia) == set(ib) and {k: ia[k] for k in same} == {k: ib[k] for k in same}
    text = json.dumps(ia)
    assert '"off"' not in text and "n_off" not in text and "off_topic" not in ia
    assert "off_topic_leaf" not in ia["weights"]
    rows = {r["layer"]: r["families"] for r in ia["rows"] if r["method"] == "jlens"}
    assert rows[20][ix.MAIN]["n"] == 9 and rows[20][ix.MAIN]["v"] == pytest.approx(2.4 / 9)
    assert (a / "final" / "index.md").read_text() == (b / "final" / "index.md").read_text()
    # the library build without a checked version (plain `index --version v9`) scores none
    v9 = ix.build_index_v9(
        {k: [a / "roots" / v] for k, v in CLAIM_DIRS.items()}, ix.Methods(), prompt_version=None
    )
    assert "off_topic" not in v9 and len(ITEMS) == 4
