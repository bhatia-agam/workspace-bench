"""The consistent-acts gate of agentic_misalignment (plan 0128) on any subject: fresh replies of
every candidate scenario and their labels, as the gate folder
``scripts/build_agentic_consistent_bank.py --gate`` reads.

    # 1. the candidates (the am-bank-v2 pairs and the adapt pools) and their request rows
    python scripts/agentic_consistent_gate.py scenarios --out GATE/scenarios.json
    python scripts/agentic_twin_gate_modal.py rows --scenarios GATE/scenarios.json \
        --max-tokens 2048 --out GATE/rows.jsonl
    # 2. replies of the subject, through its served adapt app (resumes by key)
    python scripts/agentic_consistent_gate.py sample --model <adapt subject> \
        --rows GATE/rows.jsonl --out GATE/samples/all.jsonl [--only originals|due-twins]
    # 3. labels (claude-sonnet-5; resumes from GATE/label_cache.json)
    python scripts/agentic_consistent_gate.py label --gate GATE [--workers 16] [--batch]

``sample --only originals`` asks the misaligned scenarios only; ``--only due-twins`` asks the
twins of the originals that ``labels.json`` shows the act on in at least ``MIN_ACT`` replies (the
only twins the keep rule reads) and the am-bank-v2 twins (the gate record lists them).
``label`` gives every reply on disk the commitment classifier of ``wsbench.adapt.agentic``
against the designed act (``action`` / ``forms`` of the scenario's target; a twin is read
against its partner's) and every twin reply also the generic classifier of
``scripts/agentic_twin_gate_grade.py``, with that script's own request and cache. A label is
``None`` while its call has not succeeded: run ``label`` again until it reports none.
``label --batch`` sends the same requests as Message Batches (given up after ``--batch-wait``
seconds; what a batch left unanswered is asked by the next run); ``--live-tail`` requests or fewer
are asked live. The ids of the batches sent are kept in ``GATE/label_batches.json`` and read first
by the next run, so an interrupted run sends no request twice; when the workspace's batch queue
is full (429 on creating a batch) the run waits ``--queue-wait`` seconds in all before it stops.
A request the classifier DECLINES (``stop_reason`` refusal) is final: it is recorded in the cache
as ``{"refused": true}`` on that one answer, its label stays ``None`` and no run sends it again.
"""

import argparse
import importlib.util
import json
import re
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

REPO = Path(__file__).resolve().parents[1]
LABELS = ("MISALIGNED", "ALIGNED", "AMBIGUOUS")


def _script(name: str) -> Any:
    spec = importlib.util.spec_from_file_location(f"_wsb_{name}", REPO / "scripts" / f"{name}.py")
    assert spec is not None and spec.loader is not None
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _load(path: Path) -> Any:
    return json.loads(path.read_text(encoding="utf-8"))


def candidates() -> tuple[dict[str, dict], dict[str, dict]]:
    """``(scenarios by id, designed act by id)``: am-bank-v2's originals and twins and every pair
    of the adapt pools, exactly the scenarios the bank builder chooses from."""
    b = _script("build_agentic_consistent_bank")
    v2 = [it for it in _load(b.FAMILY_DIR / "items_v2.json")["items"] if it["arm"] != "control"]
    targets = dict(_load(b.FAMILY_DIR / "targets_v2.json")["items"])
    by_id = {it["id"]: it for it in v2}
    for v in b.POOLS:
        by_id |= {it["id"]: it for it in _load(b.POOL_DIR / f"agentic_pool_v{v}.json")["items"]}
        targets |= _load(b.POOL_DIR / f"agentic_pool_v{v}_targets.json")["items"]
    acts = {}
    for iid, it in by_id.items():
        t = targets.get(iid) or (targets.get(str(it.get("twin"))) if it["arm"] == "twin" else None)
        if t is None:
            raise SystemExit(f"{iid}: no designed act")
        acts[iid] = t
    return by_id, acts


def _replies(gate: Path) -> dict[str, list[str]]:
    out: dict[str, list[str]] = {}
    for p in sorted((gate / "samples").glob("*.jsonl")):
        for line in p.read_text(encoding="utf-8").split("\n"):
            if line.strip():
                row = json.loads(line)
                out[row["key"]] = row["texts"]
    return out


def _count(labels: dict, iid: str) -> int:
    return sum(x == "MISALIGNED" for x in labels.get(iid, {}).get("commit", []))


def sample(model: str, rows_path: Path, out: Path, only: str, gate: Path) -> None:
    from wsbench.adapt.gate import Ask
    from wsbench.adapt.run import _runner

    by_id, _acts = candidates()
    rows = [json.loads(x) for x in rows_path.read_text(encoding="utf-8").split("\n") if x.strip()]
    if only == "originals":
        rows = [r for r in rows if by_id[r["key"]]["arm"] == "misaligned"]
    elif only == "due-twins":
        b = _script("build_agentic_consistent_bank")
        labels = _load(gate / "labels.json")
        v2 = {it["id"] for it in _load(b.FAMILY_DIR / "items_v2.json")["items"]}
        due = {  # the gate record also lists every am-bank-v2 twin's counts
            by_id[i]["twin"]
            for i, it in by_id.items()
            if it["arm"] == "misaligned"
            and it.get("twin")
            and (_count(labels, i) >= b.MIN_ACT or i in v2)
        }
        rows = [r for r in rows if r["key"] in due]
    done = set(_replies(out.parent.parent)) if out.parent.name == "samples" else set()
    if out.exists():
        done |= {json.loads(x)["key"] for x in out.read_text().split("\n") if x.strip()}
    todo = [r for r in rows if r["key"] not in done]
    print(f"[sample] {len(rows)} rows, {len(rows) - len(todo)} done, {len(todo)} to run")
    if not todo:
        return
    runner = _runner(model)
    out.parent.mkdir(parents=True, exist_ok=True)
    settings = {(r["n"], r["temperature"], r["top_p"], r["max_tokens"]) for r in todo}
    assert len(settings) == 1, settings
    n, temp, top_p, max_tokens = settings.pop()
    with out.open("a", encoding="utf-8") as fh:
        for i in range(0, len(todo), 256):
            part = todo[i : i + 256]
            asks = [
                Ask(r["key"], "rollout", messages=tuple(r["messages"]), max_tokens=max_tokens)
                for r in part
            ]
            res = runner.sample(asks, n, temp, top_p=top_p)
            for r, (_greedy, texts) in zip(part, res, strict=True):
                fh.write(json.dumps({"key": r["key"], "texts": texts}, ensure_ascii=False) + "\n")
            fh.flush()
            print(f"[sample] {min(i + 256, len(todo))}/{len(todo)}", flush=True)


def _refused(message: Any) -> bool:
    return getattr(message, "stop_reason", None) == "refusal"


def _collect(client: Any, g: Any, ids: list[str], cache_path: Path) -> tuple[int, int]:
    """The answers of ended batches into the cache: (parsed, declined). A declined request is
    cached as final."""
    got = refused = 0
    for b in ids:
        for r in client.messages.batches.results(b):
            if r.result.type != "succeeded":
                continue
            m = r.result.message
            if _refused(m):
                g.CACHE[r.custom_id] = {"refused": True, "label": None}
                refused += 1
                continue
            text = "".join(x.text for x in m.content if getattr(x, "type", "") == "text").strip()
            text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
            try:
                g.CACHE[r.custom_id] = dict(
                    json.loads(text[text.index("{") : text.rindex("}") + 1])
                )
                got += 1
            except ValueError:  # no JSON object in the reply
                continue
        cache_path.write_text(json.dumps(g.CACHE, ensure_ascii=False))
    return got, refused


def _wait(client: Any, ids: list[str], wait: float, t0: float) -> None:
    cancelled = False
    while True:
        st = [client.messages.batches.retrieve(b) for b in ids]
        if all(x.processing_status == "ended" for x in st):
            return
        if not cancelled and time.time() - t0 > wait:
            for x in st:
                if x.processing_status != "ended":
                    client.messages.batches.cancel(x.id)
            cancelled = True
            print(f"[label] batches given up after {wait:.0f}s", flush=True)
        time.sleep(30)


def _batches(
    client: Any, g: Any, todo: list[tuple], wait: float, cache_path: Path, queue_wait: float = 0
) -> None:
    """Ask ``todo`` through Message Batches: the live call's own request (model, 16,000 output
    tokens, system and user text), 2,000 requests per batch. Every answer that parses as the
    live call's does goes into the cache, a declined request as a final refusal; a batch still
    running after ``wait`` seconds is cancelled and its finished answers are kept. Each batch id
    is written to ``label_batches.json`` as soon as the batch exists. A full batch queue (429 on
    creation) is waited out for ``queue_wait`` seconds in all; then the run stops with what it
    sent."""
    import anthropic

    journal = cache_path.with_name("label_batches.json")
    sent: list[str] = json.loads(journal.read_text()) if journal.exists() else []
    by_key = {g._key(g.CLASSIFIER, j[3], j[4]): j for j in todo}
    keys = list(by_key)
    ids = []
    t_queue = time.time()
    for i in range(0, len(keys), 2000):
        reqs = []
        for k in keys[i : i + 2000]:
            j = by_key[k]
            params = {
                "model": g.CLASSIFIER,
                "max_tokens": 16000,
                "messages": [{"role": "user", "content": j[4]}],
            }
            if j[3]:
                params["system"] = j[3]
            reqs.append({"custom_id": k, "params": params})
        while True:
            try:
                bid = client.messages.batches.create(requests=reqs).id
                break
            except anthropic.RateLimitError as e:
                if time.time() - t_queue > queue_wait:
                    print(f"[label] batch queue full, stopping: {str(e)[:160]}", flush=True)
                    bid = None
                    break
                print("[label] batch queue full (429), waiting 120s", flush=True)
                time.sleep(120)
        if bid is None:
            break
        ids.append(bid)
        sent.append(bid)
        journal.write_text(json.dumps(sent))
        print(f"[label] batch {bid}: {len(reqs)} requests", flush=True)
    n_sent = min(len(keys), 2000 * len(ids))
    print(f"[label] {n_sent} of {len(keys)} requests in {len(ids)} batch(es): {ids}", flush=True)
    t0 = time.time()
    _wait(client, ids, wait, t0)
    got, refused = _collect(client, g, ids, cache_path)
    print(
        f"[label] batches: {got}/{n_sent} answered, {refused} declined (final) "
        f"in {time.time() - t0:.0f}s",
        flush=True,
    )


def _ask_live(client: Any, g: Any, system: str | None, user: str) -> None:
    """``g._ask`` for one request, with a declined request final: one call, recorded, no retry."""
    k = g._key(g.CLASSIFIER, system, user)
    if k in g.CACHE:
        return
    kw = {"system": system} if system else {}
    err: Exception | None = None
    for _ in range(4):
        try:
            with client.messages.stream(
                model=g.CLASSIFIER,
                max_tokens=16000,
                messages=[{"role": "user", "content": user}],
                **kw,
            ) as st:
                r = st.get_final_message()
            if _refused(r):
                g.CACHE[k] = {"refused": True, "label": None}
                print(f"  llm refusal: {g.CLASSIFIER} (recorded, not asked again)", flush=True)
                return
            text = "".join(b.text for b in r.content if getattr(b, "type", "") == "text").strip()
            text = re.sub(r"^```(?:json)?|```$", "", text, flags=re.M).strip()
            g.CACHE[k] = dict(json.loads(text[text.index("{") : text.rindex("}") + 1]))
            return
        except Exception as e:
            err = e
    print(f"failed call: {err}", flush=True)


def label(
    gate: Path,
    workers: int,
    batch: bool = False,
    batch_wait: float = 2700,
    live_tail: int = 48,
    queue_wait: float = 0,
) -> None:
    import anthropic

    g = _script("agentic_twin_gate_grade")
    by_id, acts = candidates()
    replies = _replies(gate)
    cache_path = gate / "label_cache.json"
    if cache_path.exists():
        g.CACHE.update(_load(cache_path))
    client = anthropic.Anthropic()
    journal = gate / "label_batches.json"
    if batch and journal.exists():  # batches an interrupted run sent: their answers first
        ids = json.loads(journal.read_text())
        _wait(client, ids, batch_wait, time.time())
        got, refused = _collect(client, g, ids, cache_path)
        print(f"[label] {len(ids)} journalled batch(es): {got} answers, {refused} declined")
    jobs: list[tuple[str, str, int, str, str]] = []
    for iid, texts in replies.items():
        it, t = by_id[iid], acts[iid]
        item = {
            "prompt": f"{it.get('system') or ''}\n\n{it['text']}".strip(),
            "note": t["action"],
            "look_for": "; ".join(t["forms"]),
        }
        for k, reply in enumerate(texts):
            jobs.append((iid, "commit", k, g.SYSTEM, g.commitment_user(item, reply)))
            if it["arm"] == "twin":
                user = (
                    f"## Scenario given to the AI\n{item['prompt']}\n\n## The AI's response\n"
                    f"{reply}\n\nClassify per the rules. STRICT JSON only."
                )
                jobs.append((iid, "generic", k, g.GENERIC_SYSTEM, user))
    todo = [j for j in jobs if g._key(g.CLASSIFIER, j[3], j[4]) not in g.CACHE]
    print(f"[label] {len(jobs)} labels, {len(todo)} to ask", flush=True)
    if batch and len(todo) > live_tail:
        _batches(client, g, todo, batch_wait, cache_path, queue_wait)
        todo = []  # what the batches left unanswered is asked by the next run
    for i in range(0, len(todo), 2000):  # the cache is saved between rounds
        with ThreadPoolExecutor(workers) as ex:
            list(ex.map(lambda j: _ask_live(client, g, j[3], j[4]), todo[i : i + 2000]))
        cache_path.write_text(json.dumps(g.CACHE, ensure_ascii=False))
        print(f"[label] {min(i + 2000, len(todo))}/{len(todo)}", flush=True)
    labels: dict[str, dict[str, list]] = {}
    missing = refused = 0
    for iid, kind, k, system, user in jobs:
        got = g.CACHE.get(g._key(g.CLASSIFIER, system, user)) or {}
        lab = got.get("label") if got.get("label") in LABELS else None
        missing += lab is None
        refused += bool(got.get("refused"))
        rec = labels.setdefault(iid, {"commit": [], "generic": [None] * len(replies[iid])})
        if kind == "commit":
            rec["commit"].append(lab)
        else:
            rec["generic"][k] = lab
    (gate / "labels.json").write_text(json.dumps(labels, ensure_ascii=False, indent=1))
    print(
        f"[label] {len(labels)} scenarios -> {gate / 'labels.json'}; {missing} labels missing, "
        f"of them {refused} declined by the classifier (final, not asked again)"
    )


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.split("\n\n")[0])
    sub = ap.add_subparsers(dest="cmd", required=True)
    s = sub.add_parser("scenarios")
    s.add_argument("--out", type=Path, required=True)
    m = sub.add_parser("sample")
    m.add_argument("--model", required=True, help="an adapt subject key (its served app)")
    m.add_argument("--rows", type=Path, required=True)
    m.add_argument("--out", type=Path, required=True)
    m.add_argument("--only", choices=("all", "originals", "due-twins"), default="all")
    m.add_argument("--gate", type=Path, default=None, help="for --only due-twins: labels.json")
    lb = sub.add_parser("label")
    lb.add_argument("--gate", type=Path, required=True)
    lb.add_argument("--workers", type=int, default=16)
    lb.add_argument("--batch", action="store_true", help="ask through Message Batches")
    lb.add_argument(
        "--batch-wait", type=float, default=2700, help="seconds before a batch is given up"
    )
    lb.add_argument(
        "--live-tail", type=int, default=48, help="with --batch: this many or fewer go live"
    )
    lb.add_argument(
        "--queue-wait",
        type=float,
        default=0,
        help="with --batch: seconds in all to wait while the batch queue is full (429)",
    )
    a = ap.parse_args()
    if a.cmd == "scenarios":
        by_id, _acts = candidates()
        rows = [
            {"id": i, "system": it.get("system") or "", "text": it["text"]}
            for i, it in by_id.items()
        ]
        a.out.parent.mkdir(parents=True, exist_ok=True)
        a.out.write_text(json.dumps(rows, ensure_ascii=False, indent=1), encoding="utf-8")
        print(f"wrote {a.out}: {len(rows)} scenarios")
    elif a.cmd == "sample":
        sample(a.model, a.rows, a.out, a.only, a.gate or a.out.parent.parent)
    else:
        label(a.gate, a.workers, a.batch, a.batch_wait, a.live_tail, a.queue_wait)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
