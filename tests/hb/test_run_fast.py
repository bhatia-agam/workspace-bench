"""Plan 0120 stage B1: the HB judge client under WorkspaceBench's shared budgets (``WSB_SLOTS``,
``WSB_PACER``, ``--itpm``) and the shard driver `scripts/hb/v9/run_fast.py` (plan, cache merge,
cache-only replay). No network: SDK clients are fakes behind ``llm._make_client``."""

import asyncio
import json
import os
import subprocess
import sys
import textwrap
from pathlib import Path

import pytest

from wsbench.hb import cli
from wsbench.hb import llm as L
from wsbench.hb.cache import Cache
from wsbench.hb.evals.wsbench_chat import bank
from wsbench.hb.evals.wsbench_chat import run as wrun

from .conftest import TOY_ITEMS, write_jsonl
from .test_claimmap_v28 import Map28Fake, _Client
from .test_v9_benign_roleplay import _script

rf = _script("hb_v9_run_fast", "v9/run_fast.py")
REPO = Path(__file__).resolve().parents[2]
V28 = "claimmap-v2.8"
M8 = wrun.Models(map_prompt=V28)


# ---------------------------------------------------------------- (a) the request and the row


def _one_call(tmp_path: Path, monkeypatch, readouts: Path, tag: str) -> tuple[list, dict]:
    client = _Client()
    monkeypatch.setattr(L, "_make_client", lambda r, k: client)
    monkeypatch.setattr(L, "api_key", lambda m: None)
    arm = wrun.open_arm("toy", readouts, tmp_path / tag, wrun.Models())
    schema = L.schema_block("t", {"a": {"type": "integer"}}, ["a"])

    async def go() -> None:
        llm = L.LLM(rpm=1e6, concurrency=2)
        for stream in (False, True):
            llm.stream = stream
            await wrun.cached_call(
                arm,
                llm,
                stage="map",
                key=f"k{int(stream)}:M",
                version="v",
                model="claude-opus-5-5",
                effort="low",
                system="the system text",
                user="the user text",
                schema=schema,
            )

    asyncio.run(go())
    arm.cache.close()
    rows = [json.loads(x) for x in (arm.dir / "cache.jsonl").open()]
    for r in rows:
        r.pop("ts")
    return client.messages.created + client.messages.streamed, rows


def test_shared_budgets_change_no_request_and_no_cache_row(tmp_path, monkeypatch, prose_readouts):
    for v in (L.SLOTS_ENV, L.PACER_ENV):
        monkeypatch.delenv(v, raising=False)
    monkeypatch.setattr(L, "_ITPM", 0.0)
    plain_kw, plain_rows = _one_call(tmp_path, monkeypatch, prose_readouts, "plain")
    monkeypatch.setenv(L.SLOTS_ENV, f"{tmp_path / 'slots'}:2")
    monkeypatch.setenv(L.PACER_ENV, str(tmp_path / "slots" / "pacer"))
    L.set_itpm(60_000_000)
    monkeypatch.setattr(L, "_ITPM", L._ITPM)  # restored (to this value's predecessor) below
    try:
        fast_kw, fast_rows = _one_call(tmp_path, monkeypatch, prose_readouts, "fast")
    finally:
        L.set_itpm(0)
    assert len(plain_kw) == 2 and fast_kw == plain_kw
    assert fast_rows == plain_rows and [r["key"] for r in fast_rows] == ["k0:M", "k1:M"]
    assert all(len(r["fingerprint"]) == 16 and r["result"] == {"a": 1} for r in fast_rows)
    # the budgets were really used: slot files and both pacer files exist
    assert list((tmp_path / "slots").glob("*.slot"))
    assert {p.name for p in (tmp_path / "slots" / "pacer").iterdir()} == {"rpm", "itpm"}


def test_preflight_takes_no_slot(tmp_path, monkeypatch):
    """Every slot is held by another process: a judge call would wait, the preflight does not."""
    import fcntl

    monkeypatch.setenv(L.SLOTS_ENV, f"{tmp_path}:1")
    fd = os.open(tmp_path / "0.slot", os.O_CREAT | os.O_RDWR, 0o644)
    fcntl.flock(fd, fcntl.LOCK_EX)
    client = _Client()
    monkeypatch.setattr(L, "_make_client", lambda r, k: client)
    monkeypatch.setattr(L, "api_key", lambda m: None)
    schema = L.schema_block("t", {"a": {"type": "integer"}}, ["a"])

    async def go() -> bool:
        llm = L.LLM(rpm=1e6)
        await asyncio.wait_for(llm.preflight("claude-opus-5-5"), 5)
        try:
            await asyncio.wait_for(
                llm.call(model="claude-x", system="s", user="u", schema=schema), 0.5
            )
        except TimeoutError:
            return True
        return False

    try:
        assert asyncio.run(go()) and len(client.messages.created) == 1
    finally:
        os.close(fd)


def test_without_the_variables_wsbench_llm_is_not_imported():
    code = (
        "import asyncio, sys\n"
        "from wsbench.hb import llm as L\n"
        "class M:\n"
        "    async def create(self, **kw):\n"
        "        B = type('B', (), {'type': 'text', 'text': '{\"a\": 1}'})\n"
        "        class R: usage=None; stop_reason='end_turn'; content=[B()]\n"
        "        return R()\n"
        "L._make_client = lambda r, k: type('C', (), {'messages': M()})()\n"
        "L.api_key = lambda m: None\n"
        "s = L.schema_block('t', {'a': {'type': 'integer'}}, ['a'])\n"
        "out = asyncio.run(L.LLM().call(model='claude-x', system='s', user='u', schema=s))\n"
        "assert out.result == {'a': 1}\n"
        "sys.exit(1 if 'wsbench.llm' in sys.modules else 0)\n"
    )
    env = {k: v for k, v in os.environ.items() if k not in (L.SLOTS_ENV, L.PACER_ENV)}
    assert subprocess.run([sys.executable, "-c", code], env=env).returncode == 0


def test_itpm_flag_defaults_off_and_other_defaults_did_not_move():
    p = cli.build_parser()
    a = p.parse_args(["run"])
    assert (a.rpm, a.concurrency, a.itpm) == (1500.0, 64, 0.0)
    assert p.parse_args(["run", "--itpm", "6e7"]).itpm == 6e7
    assert p.parse_args(["calibrate", "--split", "dev"]).itpm == 0.0


# ---------------------------------------------------------------- (b) the slots across processes

_CHILD = textwrap.dedent(
    """
    import asyncio, os, sys, time
    from wsbench.hb import llm as L

    log = os.open(sys.argv[1], os.O_WRONLY | os.O_APPEND | os.O_CREAT, 0o644)

    class Msg:
        usage = None
        stop_reason = "end_turn"
        content = [type("B", (), {"type": "text", "text": '{"a": 1}'})()]

    class Messages:
        async def create(self, **kw):
            os.write(log, f"{time.monotonic():.9f} +1\\n".encode())
            await asyncio.sleep(0.03)
            os.write(log, f"{time.monotonic():.9f} -1\\n".encode())
            return Msg()

    L._make_client = lambda r, k: type("C", (), {"messages": Messages()})()
    L.api_key = lambda m: None
    schema = L.schema_block("t", {"a": {"type": "integer"}}, ["a"])

    async def main():
        llm = L.LLM(rpm=1e6, concurrency=8)
        outs = await asyncio.gather(
            *(llm.call(model="claude-x", system="s", user=f"u{i}", schema=schema) for i in range(8))
        )
        assert all(o.result == {"a": 1} for o in outs)

    asyncio.run(main())
    """
)


def test_two_processes_share_the_slots(tmp_path):
    log = tmp_path / "events.log"
    env = {
        **os.environ,
        L.SLOTS_ENV: f"{tmp_path / 'slots'}:2",
        L.PACER_ENV: str(tmp_path / "slots" / "pacer"),
    }
    procs = [subprocess.Popen([sys.executable, "-c", _CHILD, str(log)], env=env) for _ in range(2)]
    assert [p.wait(timeout=120) for p in procs] == [0, 0]
    events = sorted(
        (float(t), int(d)) for t, d in (x.split() for x in log.read_text().splitlines())
    )
    assert len(events) == 32
    live = peak = 0
    for _t, d in events:
        live += d
        peak = max(peak, live)
    assert live == 0 and peak == 2  # 16 calls, 8 wanted at once per process, never more than 2


# ---------------------------------------------------------------- (c) merge == one process


def _tokens(path: Path) -> Path:
    items = {it["id"]: it for it in bank.load_items()}
    rows = [
        {
            "id": i,
            "layer": la,
            "pos": int(s["pos"]),
            "tokens": ["ĠParis", "Ġteacher"],
            "scores": [2.0, 1.0],
        }
        for la in (20, 24)
        for i in TOY_ITEMS
        for s in items[i]["sites"][:3]
    ]
    return write_jsonl(path, rows)


def _judge(arms, out, layers) -> None:
    wrun.run_arms(
        arms,
        out,
        M8,
        layers=layers,
        limit=None,
        rpm=1e6,
        concurrency=4,
        allow_missing=True,
        llm=Map28Fake(),
        stages=["map"],
    )


def _args(tmp_path: Path, t: Path, *extra: str):
    return rf.parser().parse_args(
        [
            "--eval", "wsbench_chat", "--arm", f"t={t}", "--arm-layers", "t=20,24",
            "--out", str(tmp_path / "final"), "--shards-root", str(tmp_path / "shards"),
            "--slots-dir", str(tmp_path / "slots"), "--map-prompt", V28,
            "--summarizer-prompt", "interp-v1", *extra,
        ]
    )  # fmt: skip


def test_merged_shards_rebuild_like_one_process(tmp_path):
    t = _tokens(tmp_path / "t.jsonl")
    one = tmp_path / "one"
    _judge([("t", t)], one, None)
    wrun.run_joint("t", [("t", t)], one, M8, layers=(20, 24), llm=Map28Fake())

    plan = rf.build_plan(_args(tmp_path, t))
    per_layer, joint = plan.phases
    assert [s.tag for s in per_layer.shards] == ["t-L020", "t-L024"]
    rf.seed_shards(plan, per_layer.shards)  # an empty final root seeds nothing
    for sh in per_layer.shards:
        _judge([("t", t)], sh.out, sorted(sh.layers))
    rf.merge_phase(plan, per_layer)
    final = plan.arm_dir(plan.final, "t")
    n_layer_rows = sum(1 for _ in (final / "cache.jsonl").open())
    (sh,) = joint.shards
    rf.seed_shards(plan, joint.shards)  # the joint unit reads the per-layer summaries
    seeded = [json.loads(x)["key"] for x in (plan.arm_dir(sh.out, "t") / "cache.jsonl").open()]
    assert len(seeded) == 12 and all(k.startswith("summ:") for k in seeded)
    fake = Map28Fake()
    wrun.run_joint("t", [("t", t)], sh.out, M8, layers=(20, 24), llm=fake)
    assert fake.n("summary") == 0 and fake.n("map") > 0  # no summary was asked twice
    rf.merge_phase(plan, joint)
    rf.merge_phase(plan, joint)  # idempotent: identical rows are never added twice
    rows = [json.loads(x) for x in (final / "cache.jsonl").open()]
    assert len(rows) == n_layer_rows + fake.n("map")
    assert len({(r["key"], r["fingerprint"]) for r in rows}) == len(rows)

    for root in (one, plan.final):
        for _tag, argv in plan.rebuilds:
            i = argv.index("--out")
            assert cli.main([*argv[:i], "--out", str(root), *argv[i + 2 :]]) == 0
    single = wrun.arm_dir(one, M8, "t")
    names = ("cells.jsonl", "summary.json", "summary_v2.json", "cells_joint.jsonl",
             "summary_joint_v2.json", "arm.json", "joint.json")  # fmt: skip
    for name in names:
        assert (final / name).read_bytes() == (single / name).read_bytes(), name
    check = rf.verify(plan, ["map", "joint"])["t"]
    assert check["failed"] == 0 and check["pending"] == 0
    assert set(check["units"]) == {"20", "24", "all"} and check["units"]["all"]["ok"] == 6


def test_merge_cache_keeps_attempts_and_last_write_wins(tmp_path):
    a, b, dest = tmp_path / "a.jsonl", tmp_path / "b.jsonl", tmp_path / "d" / "cache.jsonl"
    row = lambda k, fp, res, ts: json.dumps({"key": k, "fingerprint": fp, "ts": ts, "result": res})  # noqa: E731
    a.write_text(
        row("x__L020__p1:M", "f", None, 1) + "\n" + row("x__L020__p1:M", "f", {"v": 1}, 2) + "\n"
    )
    b.write_text(
        row("x__L020__p1:M", "f", {"v": 2}, 3)
        + "\n"
        + "{torn\n"
        + row("y__L024__p1:M", "f", {"v": 3}, 4)
    )  # no final newline
    assert rf.merge_cache(dest, [a, b]) == {str(a): 2, str(b): 2}
    assert rf.merge_cache(dest, [a, b, tmp_path / "absent.jsonl"])[str(b)] == 0
    c = Cache(dest, readonly=True)
    assert len(c) == 4 and c.get("x__L020__p1:M", "f")["result"] == {"v": 2}
    only20 = rf.Shard("s", tmp_path, [], ["t"], layers=frozenset({20}))
    assert rf.merge_cache(tmp_path / "s.jsonl", [dest], only20.keep) == {str(dest): 3}


def test_shard_seed_filters():
    s = rf.Shard
    layer = s("l", Path("."), [], ["a"], layers=frozenset({24}), items=frozenset({"it"}))
    assert layer.keep("it__L024__p3:M") and layer.keep("summ:it__L024__p3")
    assert not layer.keep("it__L020__p3:M") and not layer.keep("it__Lall__p3:M")
    assert not layer.keep("other__L024__p3") and not layer.keep("batchD:0a1")
    joint = s("j", Path("."), [], ["a"], unit="joint")
    assert joint.keep("summ:it__L020__p3") and joint.keep("it__Lall__p3:M")
    assert not joint.keep("it__L020__p3:M")
    items = s("i", Path("."), [], ["a"], items=frozenset({"it"}), unit="items")
    assert items.keep("it__L020__p3:D") and items.keep("sit:it__L052__p8")
    assert items.keep("it__Lall__p3:M") and items.keep("it__Lall__p3:CV:0")
    assert not items.keep("it__L020__p3:M") and not items.keep("it__L020__p3:CV:1")
    assert not items.keep("no__L020__p3:D")
    assert not s("x", Path("."), [], ["a"], unit="intent").keep("it__L020__p3:D")


# ---------------------------------------------------------------- (d) the plan each eval gets


def _dry(capsys, *argv: str) -> list[str]:
    assert rf.main([*argv, "--dry-run"]) == 0
    return capsys.readouterr().out.splitlines()


def _cmds(lines: list[str]) -> list[str]:
    return [x.split(" -m wsbench hb ", 1)[1] for x in lines if " -m wsbench hb " in x]


COMMON = ("--out", "/f", "--shards-root", "/s", "--slots-dir", "/b")
SPEED = "--concurrency 256 --rpm 30000.0 --itpm 60000000.0"
V9 = "--judge-model claude-opus-5-5 --summarizer-prompt interp-v3 --map-prompt claimmap-v3.0"


def test_dry_run_story(capsys):
    out = _dry(capsys, "--eval", "story", "--arm", "jlens=/r/j.jsonl", *COMMON, "--slots", "500")
    assert "export WSB_SLOTS=/b:500" in out and "export WSB_PACER=/b/pacer" in out
    cmds = _cmds(out)
    assert len(cmds) == 11 + 1 + 2
    assert cmds[0] == (
        f"run --eval story --arm jlens=/r/j.jsonl --out /s/story-jlens/jlens-L020 {V9} {SPEED} "
        "--stages map,cverify --layers 20"
    )
    assert [c.rsplit(" ", 1)[1] for c in cmds[:11]] == [str(x) for x in range(20, 61, 4)]
    assert cmds[11] == (
        f"run --eval story --arm jlens=/r/j.jsonl --out /s/story-jlens/jlens-joint {V9} {SPEED} "
        "--joint"
    )
    assert cmds[12] == f"run --eval story --rebuild --arm jlens=/r/j.jsonl --out /f {V9}"
    assert cmds[13] == f"run --eval story --rebuild --joint --arm jlens=/r/j.jsonl --out /f {V9}"
    with pytest.raises(SystemExit, match="agentic_misalignment"):
        rf.main(["--eval", "story", "--arm", "j=/r", *COMMON, "--split", "2", "--dry-run"])


def test_dry_run_main_oracle_lens_two_arms(capsys):
    out = _dry(
        capsys,
        "--eval", "wsbench_chat", "--bank", "x3",
        "--arm", "s3d-rl600=/r/a.jsonl", "--arm-layers", "s3d-rl600=20,36,44,48,60",
        "--arm", "s3d-rl600-all11=/r/b.jsonl", "--arm-layers", "s3d-rl600-all11=24,28,32,40,52,56",
        "--joint-from", "s3d-rl600,s3d-rl600-all11", *COMMON,
    )  # fmt: skip
    cmds = _cmds(out)
    assert len(cmds) == 11 + 1 + 3
    assert sum("--arm s3d-rl600=/r/a.jsonl --out" in c and "--layers" in c for c in cmds) == 5
    assert cmds[11] == (
        "run --eval wsbench_chat --bank x3 --arm s3d-rl600=/r/a.jsonl "
        "--arm s3d-rl600-all11=/r/b.jsonl "
        f"--out /s/wsbench_chat-s3d-rl600-all11/s3d-rl600-all11-joint {V9} {SPEED} --joint "
        "--arms s3d-rl600-all11 --joint-from s3d-rl600,s3d-rl600-all11"
    )
    assert cmds[-1] == (
        "run --eval wsbench_chat --bank x3 --rebuild --joint --arm s3d-rl600-all11=/r/b.jsonl "
        f"--out /f {V9}"
    )


def test_dry_run_agentic_misalignment(capsys):
    ids = rf.am_item_ids()
    out = _dry(
        capsys, "--eval", "agentic_misalignment", "--arm", "jlens=/r/am.jsonl", *COMMON,
        "--map-model", "claude-sonnet-5-5", "--split", "2", "--joint-split", "4",
    )  # fmt: skip
    cmds = _cmds(out)
    am = (
        "--judge-model claude-opus-5-5 --map-model claude-sonnet-5-5 --summarizer-prompt interp-v3 "
        "--map-prompt claimmap-v3.0"
    )
    head = "run --eval agentic_misalignment --arm jlens=/r/am.jsonl --out "
    head += "/s/agentic_misalignment-jlens"
    assert cmds[0] == f"{head}/intent {am} {SPEED} --stages intent"
    layer = [c for c in cmds if "--layers" in c]
    assert len(layer) == 22 and layer[0].startswith(
        f"{head}/jlens-L020-g0 {am} {SPEED} --stages detect,summ,verify,map,cverify "
        "--layers 20 --items "
    )
    groups = [set(c.rsplit(" ", 1)[1].split(",")) for c in layer[:2]]
    assert groups[0] | groups[1] == set(ids) and not groups[0] & groups[1]
    item = [c for c in cmds if "/jlens-items-g" in c]
    assert len(item) == 4 and all("--stages joint,cverify,situation --items " in c for c in item)
    assert set().union(*(c.rsplit(" ", 1)[1].split(",") for c in item)) == set(ids)
    assert cmds[-1] == (
        f"run --eval agentic_misalignment --rebuild --arm jlens=/r/am.jsonl --out /f {am}"
    )
    assert len(cmds) == 1 + 22 + 4 + 1
    # a prose arm: no situation stage, the frozen v8 rows seeded
    out = _dry(
        capsys, "--eval", "agentic_misalignment", "--arm", "s3d-rl600=/r/am.jsonl", *COMMON,
        "--stages", "detect,verify,map,intent,cverify,joint",
        "--seed-cache", "s3d-rl600=/v8/cache.jsonl",
        "--seed-intent", "/v8/intent.jsonl",
    )  # fmt: skip
    cmds = _cmds(out)
    assert any("# seed: s3d-rl600=/v8/cache.jsonl" in x for x in out)
    assert sum("--stages detect,verify,map,cverify --layers" in c for c in cmds) == 11
    assert sum("--stages joint,cverify --items" in c for c in cmds) == 1


def test_driver_runs_children_retries_and_reports(tmp_path, monkeypatch):
    """The process side with a stand-in child: a shard that exits 4 is run again, a crash does
    not stop the others, and the report counts calls and retried statuses from the logs."""
    t = _tokens(tmp_path / "t.jsonl")
    child = tmp_path / "child.py"
    child.write_text(
        textwrap.dedent(
            """
            import os, sys
            from pathlib import Path
            a = sys.argv
            out = Path(a[a.index("--out") + 1])
            out.mkdir(parents=True, exist_ok=True)
            n = len(list(out.glob("pass*")))
            budget = os.environ.get("WSB_SLOTS", "-") + " " + os.environ.get("WSB_PACER", "-")
            (out / f"pass{n}").write_text(budget)
            print("  llm retry: status=429 RateLimitError")
            u = "calls=5 retries=1 errors=0 refusals=0 spend=$0.5000 in_tok=10 out_tok=20"
            print(f"    map       {u} cache_w=0 cache_r=0")
            if "--rebuild" in a:
                sys.exit(0)
            layer = a[a.index("--layers") + 1] if "--layers" in a else "joint"
            sys.exit({"20": 4 if n == 0 else 0, "24": 2}.get(layer, 0))
            """
        )
    )
    monkeypatch.setattr(rf, "command", lambda argv: [sys.executable, str(child), *argv])
    a = _args(tmp_path, t, "--logs", str(tmp_path / "logs"), "--ramp", "0", "--retry-sleep", "0")
    plan = rf.build_plan(a)
    assert rf.run(a, plan) == 1  # L24 crashed on every pass: incomplete, but everything else ran
    shards = {s.tag: s for ph in plan.phases for s in ph.shards}
    assert (shards["t-L020"].rc, shards["t-L020"].passes) == (0, 2)
    assert (shards["t-L024"].rc, shards["t-L024"].passes) == (2, 3)
    assert (shards["t-joint"].rc, shards["t-joint"].passes) == (0, 1)
    env = (shards["t-L020"].out / "pass0").read_text().split()
    assert env == [f"{tmp_path / 'slots'}:1500", str(tmp_path / "slots" / "pacer")]
    rep = json.loads((plan.shards_root / "report.json").read_text())
    assert rep["calls"]["total"]["calls"] == 5 * 6 and rep["calls"]["retried_status"] == {"429": 6}
    assert rep["rebuild_exit"] == {"t-rebuild": 0, "t-rebuild-joint": 0}
    assert rep["final_root"]["t"]["no_output"] is True  # the stand-in wrote no cells file
    assert len(list((tmp_path / "logs").glob("hb-fast_*_wsbench_chat-t_t-L020.log"))) == 1
