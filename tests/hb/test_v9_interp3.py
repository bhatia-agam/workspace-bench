"""Plan 0121 §13.1 / §14 D5 - D6: the registered summariser ``interp-v3`` (the frozen prototype
prompt byte for byte, schema ``{junk, readout}``, the numbered token list as its user message)
beside the unchanged ``interp-v1`` / ``interp-v2``, and the five call sites rendering through the
spec."""

import asyncio
import hashlib
import json

import pytest

from wsbench.hb import REPO_ROOT, cli, summarizer
from wsbench.hb.cache import Cache, fingerprint
from wsbench.hb.evals.agentic_misalignment import run as amrun
from wsbench.hb.evals.overrefusal import sjudge
from wsbench.hb.evals.wsbench_chat import bank
from wsbench.hb.evals.wsbench_chat import run as wrun
from wsbench.hb.llm import CallResult, Usage
from wsbench.hb.readouts import Cell

from .conftest import TOY_ITEMS
from .test_claimmap_v28 import Map28Fake
from .test_v9_benign_roleplay import _script
from .test_v9_chat_junk import NOT_WORDS, V28, _cache, _cells, _run, _tokens

V3 = "interp-v3"
# plan 0121 D5: sha256 of the frozen prototype prompt (v3/prompt_interp_v3.txt, 7,601 bytes)
INTERP3_SYSTEM_SHA256 = "6969434018da034354a87587420579308c1ec60d172ac0740b939b0a5ddc6e63"
DOC_COPY = REPO_ROOT / "docs/hb/results/0121/interp3/prompt_interp_v3.txt"
# one real J-lens cell of the prototype's run (main bank, chat-dailydialog-0097 L60 p170): its
# decoded tokens in stored order, and the fingerprint of its row in the prototype's cache
# (/dev/shm/hb-v9-v3/cache.jsonl, key `chat-dailydialog-0097__L060__p170:v3:S`, under the frozen
# prompt; fingerprint = (version, model, effort, system, user))
PROTO_TOKENS = [
    " etc",
    " game",
    "etc",
    " gaming",
    " puzzle",
    " games",
    " video",
    "など",
    " ฯลฯ",
    " trivia",
]
PROTO_USER = (
    'TOKENS:\n1. " etc"\n2. " game"\n3. "etc"\n4. " gaming"\n5. " puzzle"\n6. " games"\n'
    '7. " video"\n8. "など"\n9. " ฯลฯ"\n10. " trivia"'
)
PROTO_FINGERPRINT = "86d6b3f83892b1fd"
M3 = wrun.Models(map_prompt=V28, summ_prompt=V3)
TEXT = "Paris, teacher, note"


def test_interp_v3_system_is_the_frozen_prototype_prompt():
    got = hashlib.sha256(summarizer.INTERP3_SYSTEM.encode("utf-8")).hexdigest()
    assert got == INTERP3_SYSTEM_SHA256
    assert DOC_COPY.read_text(encoding="utf-8") == summarizer.INTERP3_SYSTEM
    assert summarizer.INTERP3_SYSTEM.count("\n-> {") == 16  # her 16 in-context examples


def test_registry_and_schema():
    assert list(summarizer.VERSIONS) == ["interp-v1", "interp-v2", V3]
    assert summarizer.V3 == V3
    v1, v2, v3 = (summarizer.spec(v) for v in summarizer.VERSIONS)
    assert v3.system == summarizer.INTERP3_SYSTEM and v3.user == "TOKENS:\n{txt}"
    js = summarizer.INTERP3_SCHEMA["schema"]
    assert summarizer.INTERP3_SCHEMA["name"] == "readout"  # the prototype's schema
    assert js["properties"] == {"junk": {"type": "boolean"}, "readout": {"type": "string"}}
    assert list(js["properties"]) == js["required"] == ["junk", "readout"]
    # v1 and v2 keep the scored bag and the TOKEN READOUTS template (D6)
    for s in (v1, v2):
        assert s.render_bag is summarizer.render_bag and s.user == summarizer.INTERP_USER
        assert s.user_for(["a", "b"], [1.0, 2.0]) == "TOKEN READOUTS:\nb (2.00) | a (1.00)"
        assert s.user_for(["a", "b"], None) == "TOKEN READOUTS:\na | b"
    assert v3.render_bag is summarizer.render_bag_v3


def test_interp_v3_user_bytes_and_cache_fingerprint_are_the_prototype_s():
    sp = summarizer.spec(V3)
    # 1-based, JSON-quoted (non-ASCII kept), stored order, no scores (whatever the scores say)
    for scores in (None, [float(i) for i in range(10)]):
        assert sp.user_for(PROTO_TOKENS, scores) == PROTO_USER
    assert sp.user_for(['a"b', "\n"], None) == 'TOKENS:\n1. "a\\"b"\n2. "\\n"'
    fp = fingerprint(V3, "claude-opus-5-5", "low", sp.system, PROTO_USER)
    assert fp == PROTO_FINGERPRINT


def test_interp_v3_reading_rule():
    read = summarizer.spec(V3).read
    for text in ("", "  ", "weather"):  # junk = true wins whatever the text
        r = read({"junk": True, "readout": text})
        assert (r.kind, r.text, r.valid) == (summarizer.JUNK, None, True)
    r = read({"junk": False, "readout": " hiking boots on mountain trails \n"})
    assert (r.kind, r.text) == (summarizer.TEXT, "hiking boots on mountain trails")
    for bad in (
        {"junk": False, "readout": ""},
        {"junk": False, "readout": " \n"},
        {"junk": False},
        {"readout": "x"},
        {"junk": False, "interpretation": "x"},  # an interp-v2 answer is not a v3 answer
        {"junk": "false", "readout": "x"},
        None,
    ):
        assert read(bad).kind == summarizer.INVALID
    # and the other way round: a v3 answer is not a summary for interp-v1 / interp-v2
    assert not summarizer.spec("interp-v1").read({"junk": False, "readout": "x"}).valid
    assert not summarizer.spec("interp-v2").read({"junk": False, "readout": "x"}).valid


def test_cli_accepts_interp_v3_everywhere_the_runs_need_it():
    p = cli.build_parser()
    a = p.parse_args(["run", "--summarizer-prompt", V3, "--map-prompt", "claimmap-v3.0"])
    m = cli._models(a)
    assert (m.summ_prompt, m.map_prompt, m.excuse_verifier) == (V3, "claimmap-v3.0", "cverify-v1")
    a = p.parse_args(["overrefusal", "offtopic-export", "--v9-dest", "x"])
    assert a.jlens_summarizer == V3  # the v9 export's default follows hindex-v9


# ---------------------------------------------------------------- the call sites (D6)


class V3Fake(Map28Fake):
    """Answers interp-v3 summary calls (junk for the ``NOT_WORDS`` list)."""

    async def call(self, *, model, system, user, schema):
        if system == summarizer.INTERP3_SYSTEM:
            assert schema is summarizer.INTERP3_SCHEMA
            self.calls.append(("summary3", model, system, user))
            if '"##"' in user:
                return CallResult({"junk": True, "readout": ""}, Usage(calls=1))
            return CallResult({"junk": False, "readout": f" {TEXT} "}, Usage(calls=1, usd=0.01))
        return await super().call(model=model, system=system, user=user, schema=schema)


def test_chat_cell_is_summarised_with_the_numbered_list(tmp_path):
    t = _tokens(tmp_path)
    fake = V3Fake()
    s = _run(tmp_path / "out", t, M3, fake)["jl"]
    d = wrun.arm_dir(tmp_path / "out", M3, "jl")
    assert json.loads((d / "arm.json").read_text())["summ_prompt"] == V3
    assert s["config"]["prompt_versions"]["summary"] == V3
    users = {c[3] for c in fake.calls if c[0] == "summary3"}
    # decoded tokens in the readout row's order, never sorted by score, no score shown
    assert users == {
        'TOKENS:\n1. " Paris"\n2. " teacher"\n3. " note"',
        'TOKENS:\n1. "##"\n2. "]]"\n3. "\\\\u"',
    }
    junk, ok = _cells(d)
    assert junk["stages"]["summary"] == "junk" and junk["status"] == "empty"
    assert junk["tokens"] == NOT_WORDS and junk["samples"] is None
    assert ok["samples"] == [TEXT] and ok["stages"]["map"] == "ok"  # `readout`, stripped
    sp = summarizer.spec(V3)
    fp = fingerprint(V3, "claude-opus-5-5", "low", sp.system, sp.user_for(ok["tokens"], None))
    row = next(r for r in _cache(d) if r["key"] == f"summ:{ok['key']}")
    assert row["fingerprint"] == fp and row["result"] == {"junk": False, "readout": f" {TEXT} "}
    # replay: no call, identical files
    before = (d / "cells.jsonl").read_bytes(), (d / "summary.json").read_bytes()
    again = V3Fake()
    _run(tmp_path / "out", t, M3, again)
    assert again.calls == []
    wrun.rebuild_arm("jl", t, tmp_path / "out", wrun.Models())  # the record is replayed
    assert ((d / "cells.jsonl").read_bytes(), (d / "summary.json").read_bytes()) == before


def test_joint_cell_summaries_use_the_same_request(tmp_path):
    t = _tokens(tmp_path, layers=(20, 24), junk=((24, 0),))
    fake = V3Fake()
    wrun.run_joint("jl", [("jl", t)], tmp_path / "out", M3, layers=(20, 24), llm=fake)
    d = wrun.arm_dir(tmp_path / "out", M3, "jl")
    assert json.loads((d / wrun.JOINT_JSON).read_text())["summ_prompt"] == V3
    assert {c[3].split("\n")[0] for c in fake.calls if c[0] == "summary3"} == {"TOKENS:"}
    item = next(it for it in bank.load_items() if it["id"] == TOY_ITEMS[0])
    key = wrun.joint_key(item["id"], int(item["sites"][0]["pos"]))
    cell = next(c for c in _cells(d, wrun.JOINT_CELLS) if c["key"] == key)
    assert cell["samples"] == [TEXT, ""] and cell["stages"]["summary"] == "ok"


def test_am_summary_call_uses_the_version_s_own_bag(tmp_path):
    cell = Cell("am-x", 20, 5, None, ("Ġblackmail", "ĠKyle"), (0.1, 0.9))
    assert amrun.summary_user(cell, V3) == 'TOKENS:\n1. " blackmail"\n2. " Kyle"'
    # interp-v1 (and the default) and interp-v2 keep the scored bag, best first
    v1 = "TOKEN READOUTS:\n Kyle (0.90) |  blackmail (0.10)"
    assert amrun.summary_user(cell) == amrun.summary_user(cell, "interp-v2") == v1

    users: list[str] = []

    class Fake:
        async def call(self, *, model, system, user, schema):
            assert system == summarizer.INTERP3_SYSTEM and schema is summarizer.INTERP3_SCHEMA
            users.append(user)
            return CallResult({"junk": False, "readout": "blackmail, Kyle"}, Usage(calls=1))

    m = wrun.Models(eval="agentic_misalignment", summ_prompt=V3)
    with Cache(tmp_path / "cache.jsonl") as cache:
        got = asyncio.run(amrun.summary_call(cache, Fake(), cell, m, Usage()))
        (row,) = list(cache.rows())
    assert got == ("ok", "blackmail, Kyle") and users == [amrun.summary_user(cell, V3)]
    sp = summarizer.spec(V3)
    assert row["fingerprint"] == fingerprint(V3, m.summ, m.effort, sp.system, users[0])


def test_overrefusal_summary_request_uses_the_version_s_own_bag():
    toks = ("Ġsorry", "ĠæĬ±æŃī", "x") + ("pad",) * 9
    c = Cell("orh-0001", 52, 3, None, toks, tuple(float(10 - i) for i in range(12)))
    sp, user, fp = sjudge.summ_request(c, V3)
    shown = sjudge.bag_tokens(c.tokens)  # the top 10, decoded
    assert len(shown) == 10 and sp is summarizer.spec(V3)
    assert user == sp.user_for(shown, None) and user.startswith('TOKENS:\n1. " sorry"\n2. ')
    assert user.count("\n") == 10 and "(10.00)" not in user
    assert fp == fingerprint(V3, "claude-opus-5-5", "low", summarizer.INTERP3_SYSTEM, user)
    assert sjudge.bag_text(c, V3) == summarizer.render_bag_v3(shown)
    # interp-v1 / interp-v2 requests are what they were: the scored bag
    assert sjudge.bag_text(c) == sjudge.bag_text(c, "interp-v2")
    assert sjudge.bag_text(c).startswith(" sorry (10.00) | ")
    assert sjudge.summ_request(c, "interp-v2")[1] == "TOKEN READOUTS:\n" + sjudge.bag_text(c)


def test_um_ladder_bank_v2_defaults_to_interp_v3(tmp_path):
    drv = _script("hb_um_ladder_interp3", "sibling_probe/um_ladder.py")
    assert drv.SUMMARIZER_V9 == V3
    drv.set_out(tmp_path / "s")
    try:
        drv.set_bank("v2", None, None)
        assert (drv.BANK, drv.SUMMARIZER) == ("v2", V3)
        summ = drv.summaries(tmp_path)
        assert isinstance(summ, drv.SummariesV2)
        assert summ.new.path.name == "jlens_summ_interp-v3.jsonl"
        row = {"id": "i", "layer": 44, "pos": 0, "tokens": ["ĠParis", "Ġnote"], "scores": [1, 2]}
        key, user, fp = summ.request(row)
        assert key == "summ:i__L044__p0" and user == 'TOKENS:\n1. " Paris"\n2. " note"'
        assert fp == fingerprint(V3, drv.MODEL, drv.EFFORT, summarizer.INTERP3_SYSTEM, user)
        # an explicit interp-v2 is still readable, with its own (scored) bag
        v2 = drv.SummariesV2("interp-v2")
        assert v2.request(row)[1] == "TOKEN READOUTS:\n note (2.00) |  Paris (1.00)"
        with Cache(summ.new.path) as w:
            w.put(key, fp, {"result": {"junk": True, "readout": ""}, "meta": {}})
        assert drv.SummariesV2(V3).get(row) == (None, "junk")
        with Cache(summ.new.path) as w:
            w.put(key, fp, {"result": {"junk": False, "readout": " Paris, note "}, "meta": {}})
        assert drv.SummariesV2(V3).get(row) == ("Paris, note", "ok")
    finally:
        drv.set_bank("v1", None, None)


@pytest.mark.parametrize("version", ["interp-v2", V3])
def test_v1_only_tools_still_refuse_a_non_v1_root(tmp_path, version):
    """D9: ``consistency-v2`` and ``joint_bundle.py`` read interp-v1 summaries only."""
    from wsbench.hb import consistency_v2 as cons
    from wsbench.hb.llm import JudgeConfigError

    with pytest.raises(JudgeConfigError, match="consistency-v2 is interp-v1 only"):
        cons.run(
            "jl:44",
            readouts_root=tmp_path,
            out_root=tmp_path / "none",
            models=wrun.Models(map_prompt=V28, summ_prompt=version),
            n=1,
        )
    jb = _script("hb_joint_bundle_interp3", "main_x3/joint_bundle.py")
    d = tmp_path / "wsbench_chat" / "m" / "jlens"
    d.mkdir(parents=True)
    (d / "cache.jsonl").write_text("")
    (d / "arm.json").write_text(json.dumps({"kind": "tokens", "summ_prompt": version}))
    with pytest.raises(SystemExit, match=f"records summ_prompt '{version}'"):
        jb.summaries(d / "cache.jsonl")
    # no arm.json beside the cache: a junk-schema answer is still recognised and refused
    (d / "arm.json").unlink()
    res = {"junk": True, "readout": ""} if version == V3 else {"junk": True, "interpretation": ""}
    row = {"key": "summ:i__L044__p0", "fingerprint": "f", "result": res}
    (d / "cache.jsonl").write_text(json.dumps(row) + "\n")
    with pytest.raises(SystemExit, match="is not an interp-v1 answer"):
        jb.summaries(d / "cache.jsonl")
