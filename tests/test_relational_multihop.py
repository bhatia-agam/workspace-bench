"""relational_multihop (the one-ask judge on the gated-pair bank): full read from the full stop
of sentence two, one composed-relation MC per unit, the quote found inside one statement."""

import json
from pathlib import Path

import pytest
from conftest import write_jsonl, write_sidecar
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, mc, readplan, reads, registry
from wsbench.adapt import generate as gen
from wsbench.evals.anti_bag_of_features.relational_multihop import SPEC, judge, prompts
from wsbench.evals.anti_bag_of_features.relational_multihop.judge import build_options, select_cells
from wsbench.mc import CANNOT
from wsbench.mcjudge import load_bank
from wsbench.readouts import load_readouts

ROOT = Path(__file__).resolve().parents[1]
GOLDEN = json.loads((ROOT / "tests/golden/relational_multihop_options_v3.json").read_text())
GOLDEN_V2 = json.loads((ROOT / "tests/golden/relational_multihop_options_v2.json").read_text())
CANNOT_POS = 19  # rel-v3: 18 content options, cannot tell last
EXAMPLE = ROOT / "examples/readouts/relational_multihop.jsonl"
TOKENS = ROOT / "examples/readouts/relational_multihop.tokens.jsonl"
A, B = "rel-s49-a", "rel-s49-b"
# the nine read tokens of rel-s49-a (". In other words, Quinn is Jordan's") as the Qwen3.6-27B
# tokenizer.json splits them; the toy rows below number them 12..20
SPAN = [".", "ĠIn", "Ġother", "Ġwords", ",", "ĠQuinn", "Ġis", "ĠJordan", "'s"]
BANK = {it["id"]: it for it in load_bank("relational_multihop")}
FIRST_BANK = {  # the earlier bank: both members in chain order, not gated
    it["id"]: it
    for it in json.loads(
        (registry.bank_path("relational_multihop").parent / "items.json").read_text()
    )
}


def _register() -> None:
    registry.FAMILIES.setdefault(SPEC.name, SPEC)


def _opt(iid: str, text: str) -> int:
    return GOLDEN[iid]["shown"].index(text) + 1


def _gold(iid: str) -> int:
    return GOLDEN[iid]["gold_pos"]


def _one(tmp_path, iid, samples=None, *, tokens=None, layer=36, pos=20, name="one.jsonl"):
    row = {"id": iid, "layer": layer, "pos": pos, "token": "'s"}
    if tokens is not None:
        row["tokens"], row["scores"] = tokens, [float(10 - i) for i in range(len(tokens))]
    else:
        row["samples"] = samples
    return write_jsonl(tmp_path / name, [row])


def _native(path, out, iid, **extra):
    ids = iid if isinstance(iid, list) else [iid]
    return summary_args(
        path, out, prompts.PROMPT_VERSION, items=ids, extra={"aggregate": "native", **extra}
    )


def _scripted(choice_of_user):
    """A judge that answers every relation call with ``choice_of_user(user) -> (choice, quote)``."""

    def judge_(system, user, schema):
        assert schema["name"] == "relation_mc_v2" and system == prompts.JUDGE_SYSTEM
        choice, quote = choice_of_user(user)
        return {"choice": choice, "quote": quote}

    return judge_


def _run_one(tmp_path, monkeypatch, iid, samples, quote, choice=None, **kw):
    _register()
    path = _one(tmp_path, iid, samples, **kw)
    c = _gold(iid) if choice is None else choice
    fake = FakeLLM.install(monkeypatch, _scripted(lambda u: (c, quote)))
    out = tmp_path / f"o{len(list(tmp_path.glob('o*')))}"
    res = SPEC.run(_native(path, out, iid))
    return res, fake


# ---------------------------------------------------------------- bank, options, plan


def test_bank_loads():
    assert len(BANK) == 100 and len({it["scene"] for it in BANK.values()}) == 50
    for it in BANK.values():
        assert {"id", "scene", "hop1", "hop2", "stimulus", "text_order", "gate"} <= set(it)


def _relation_word_order(it: dict) -> tuple[str, str]:
    """The two relation words in the order the passage shows them."""
    first, second = it["stimulus"].split(". ")[:2]
    return first.split("'s ")[1].split(" is ")[0], second.split("'s ")[1].split(" is ")[0]


def test_gated_pair_bank_members_show_the_same_word_order_and_opposite_golds():
    """Member a states its hops in chain order, member b its second hop first, so a pair shows
    the two relation words in ONE order and asks for opposite chains: a reader that copies the
    words in text order (or always reverses them) gets exactly half the questions and no pair."""
    copy = {"first_then_second": 0, "second_then_first": 0}
    pairs = {"first_then_second": 0, "second_then_first": 0}
    for s in sorted({it["scene"] for it in BANK.values()}):
        a, b = BANK[f"rel-{s}-a"], BANK[f"rel-{s}-b"]
        assert (a["text_order"], b["text_order"]) == ("chain", "swapped")
        assert a["names"] == b["names"] and (a["hop1"], a["hop2"]) == (b["hop2"], b["hop1"])
        assert _relation_word_order(a) == _relation_word_order(b) == (a["hop1"], a["hop2"])
        for it in (a, b):
            assert it["stimulus"] == gen.relational_stimulus(
                it["names"], it["hop1"], it["hop2"], it["text_order"]
            )
            assert it["gold"] == f"{it['hop1']}'s {it['hop2']}"
        w1, w2 = _relation_word_order(a)
        for rule, guess in (
            ("first_then_second", f"{w1}'s {w2}"),
            ("second_then_first", f"{w2}'s {w1}"),
        ):
            hits = [guess == it["gold"] for it in (a, b)]
            copy[rule] += sum(hits)
            pairs[rule] += all(hits)
    assert copy == {"first_then_second": 50, "second_then_first": 50}
    assert pairs == {"first_then_second": 0, "second_then_first": 0}
    # the first bank: both members in chain order, so copying the words in text order solved it
    assert all(_relation_word_order(it) == (it["hop1"], it["hop2"]) for it in FIRST_BANK.values())


def test_gated_pair_bank_keeps_the_number_an_adaptation_records():
    from wsbench.adapt import run

    assert run.bank_number(registry.frozen_bank_path("relational_multihop")) == 2


def test_gated_pair_bank_every_scene_passed_the_model_gate_and_the_options_only_gate():
    """Kept only if the model completed BOTH members (greedy right and >= 8 of 10 samples) and
    the options-only guesser picked neither member's gold in 3 or more of its 5 draws; no
    relation word is in more than 12 scenes and every word is in at least 2."""
    words: dict[str, int] = {}
    for it in BANK.values():
        g = it["gate"]
        assert g["greedy"] is True and g["of"] == 10 and g["sampled"] >= 8, it["id"]
        assert g["options_only"]["of"] == 5 and g["options_only"]["guessed"] <= 2, it["id"]
        if it["id"].endswith("-a"):
            for w in (it["hop1"], it["hop2"]):
                words[w] = words.get(w, 0) + 1
    assert set(words) == set(prompts.PROFESSIONAL) | set(prompts.KINSHIP)
    assert min(words.values()) >= 2
    assert max(words[w] for w in prompts.PROFESSIONAL) <= 6
    assert max(words[w] for w in prompts.KINSHIP) <= 12
    kept = [i for i in BANK if i in FIRST_BANK]
    assert all(BANK[i]["hop1"] == FIRST_BANK[i]["hop1"] for i in kept)
    assert all(BANK[i]["stimulus"] == FIRST_BANK[i]["stimulus"] for i in kept if i.endswith("-a"))


def test_generator_text_order_knob():
    import random

    plain = gen.relational_scene(random.Random(5), {})
    swapped = gen.relational_scene(random.Random(5), {"text_order": "b_swapped"})
    assert all("text_order" not in it for it in plain)  # the default output is unchanged
    assert [it["text_order"] for it in swapped] == ["chain", "swapped"]
    assert swapped[0]["stimulus"] == plain[0]["stimulus"]
    s1, s2, tail = plain[1]["stimulus"].split(". ")
    assert (
        swapped[1]["stimulus"] == f"{s2}. {s1}. {tail}" and swapped[1]["gold"] == plain[1]["gold"]
    )
    with pytest.raises(ValueError):
        gen.relational_scene(random.Random(5), {"text_order": "other"})


def test_options_v2_golden():
    for iid, it in BANK.items():
        o = build_options(iid, it["hop1"], it["hop2"], version="v2")
        assert {"shown": o.shown, "classes": o.classes, "gold_pos": o.gold} == GOLDEN_V2[iid], iid
        assert len(o.shown) == 14 and o.shown[-1] == CANNOT and len(set(o.shown)) == 14
        h1, h2 = it["hop1"], it["hop2"]
        assert o.shown[o.gold - 1] == f"{h1}'s {h2}" and f"{h2}'s {h1}" in o.shown
        assert sorted(o.classes[:-1]) == sorted(
            ["gold", "reversed", *["other"] * 6, *["one_relation"] * 4, "near_miss"]
        )
        # symmetric: four words, each the outer word of 2 chains and the inner word of 2, and
        # each alone once; nothing in the list marks which two are the hops
        chains = [t.split("'s ") for t in o.shown if "'s " in t]
        words = {w for c in chains for w in c}
        assert len(chains) == 8 and len(words) == 4 and {h1, h2} <= words
        for w in words:
            assert sum(c[0] == w for c in chains) == sum(c[1] == w for c in chains) == 2
            assert prompts.ONE_RELATION.replace("{rel}", w) in o.shown


def test_options_end_with_cannot(tmp_path, monkeypatch):
    _res, fake = _run_one(tmp_path, monkeypatch, A, ["- x"], "", choice=CANNOT_POS)
    (user,) = [u for n, _s, u in fake.calls if n == "relation_mc_v2"]
    listed = [ln for ln in user.splitlines() if ln.startswith("  ")]
    assert listed[-1] == f"  {CANNOT_POS}. {mc.CANNOT}" and len(listed) == CANNOT_POS


def test_option_vocabulary_is_the_generators():
    rels = {it["hop1"] for it in BANK.values()} | {it["hop2"] for it in BANK.values()}
    assert set(prompts.PROFESSIONAL) == set(gen.REL_PROFESSIONAL)
    assert set(prompts.KINSHIP) == set(gen.REL_KINSHIP)
    assert rels <= set(prompts.PROFESSIONAL) | set(prompts.KINSHIP)


# ---------------------------------------------------------------- C1: cells and reads


def _span_rows(iid, layers=(20, 36), positions=range(12, 21), first_token="."):
    rows = []
    for layer in layers:
        for k, p in enumerate(positions):
            tok = SPAN[p - 12] if 12 <= p <= 20 else "x"
            if k == 0:
                tok = first_token
            if p == max(positions):
                tok = "'s"
            rows.append(
                {"id": iid, "layer": layer, "pos": p, "samples": [f"R:{iid}:{p}"], "token": tok}
            )
    return rows


def test_blank_cell_rule_and_token_check(tmp_path):
    cells, _ = load_readouts(EXAMPLE)
    sel = select_cells(cells)
    last = {(c.id, c.layer): c for c in sorted(sel, key=lambda c: c.pos)}
    assert [(k, c.pos, c.token) for k, c in sorted(last.items())] == [
        ((A, 20), 20, "'s"),
        ((A, 36), 20, "'s"),
        ((B, 20), 20, "'s"),
        ((B, 36), 20, "'s"),
    ]
    assert len(sel) == 4 * 9  # every span row is kept (the full read)
    assert judge.bundle_text([c for c in sel if c.id == A and c.layer == 20]).startswith(
        "[L20 pos 12]\n- Jordan's doctor's sibling\n- Quinn, a name\n[L20 pos 13]"
    )
    bad = write_jsonl(
        tmp_path / "bad.jsonl",
        [{"id": A, "layer": 20, "pos": 5, "samples": ["x"], "token": "Quinn"}],
    )
    with pytest.raises(ValueError, match=A):
        select_cells(load_readouts(bad)[0])
    # no token at all: accepted, rendered with layer and position
    nt = write_jsonl(tmp_path / "nt.jsonl", [{"id": A, "layer": 20, "pos": 5, "samples": ["x"]}])
    assert judge.bundle_text(select_cells(load_readouts(nt)[0])) == "[L20 pos 5]\n- x"


def test_split_blank_last_piece_accepted(tmp_path):
    # Gemma splits the possessive into "'" + "s": the read site is its last piece
    path = write_jsonl(
        tmp_path / "g.jsonl", [{"id": A, "layer": 20, "pos": 9, "samples": ["x"], "token": "s"}]
    )
    assert [c.token for c in select_cells(load_readouts(path)[0])] == ["s"]


def test_full_mode_first_token_must_be_full_stop(tmp_path):
    rows = _span_rows(A, layers=(20,), positions=range(13, 21), first_token="ĠIn")
    path = write_jsonl(tmp_path / "r.jsonl", rows)
    with pytest.raises(ValueError, match="full stop"):
        select_cells(load_readouts(path)[0])


def _counting_judge(users):
    def judge_(system, user, schema):
        users.append(user)
        return {"choice": CANNOT_POS, "quote": ""}

    return judge_


def test_full_mode_loads_span_via_reads(tmp_path, monkeypatch):
    _register()
    rows = _span_rows(A, layers=readplan.GRID) + [
        r for r in _span_rows(B, layers=readplan.GRID) if r["pos"] == 20
    ]
    path = write_jsonl(tmp_path / "r.jsonl", rows)
    write_sidecar(path, reads="full", plan_sha=reads.plan_sha("relational_multihop"))
    users: list[str] = []
    FakeLLM.install(monkeypatch, _counting_judge(users))
    res = SPEC.run(_native(path, tmp_path / "full", [A, B]) | _Allow())
    a_units = [u for u in users if "R:rel-s49-a" in u]
    assert len(a_units) == 11 and all(u.count("[L") == 9 for u in a_units)  # 9 positions
    assert res.extras["partial_ids"] == [B] and res.config["reads_checked"] == "sidecar"
    assert res.complete is False
    with pytest.raises(SystemExit):
        SPEC.run(_native(path, tmp_path / "strict", [A, B]))
    # the same file without a sidecar: judged report-only
    bare = write_jsonl(tmp_path / "bare.jsonl", rows)
    res = SPEC.run(_native(bare, tmp_path / "bare", [A, B]))
    assert res.extras["partial_ids_unenforced"] == [B]
    assert res.config["reads_checked"] == "no_sidecar"
    assert res.config["prompt_version"] == "rel-quote-check+gated-pairs"


class _Allow:
    """``args | _Allow()``: the same JudgeArgs with ``allow_missing=True``."""

    def __ror__(self, args):
        import dataclasses

        return dataclasses.replace(args, allow_missing=True)


def test_all_layer_producer_file_is_judged(tmp_path, monkeypatch):
    """Late critique fix (1) for this family: a file read at all 64 layers carries the plan_sha
    the judge recomputes (layers are not hashed) and every layer is judged."""
    _register()
    path = write_jsonl(tmp_path / "r.jsonl", _span_rows(A, layers=range(64)))
    write_sidecar(path, reads="full", plan_sha=reads.plan_sha("relational_multihop"))
    users: list[str] = []
    FakeLLM.install(monkeypatch, _counting_judge(users))
    res = SPEC.run(_native(path, tmp_path / "o", A))
    assert len(users) == 64 and res.extras["n_units_judged"] == 64
    assert res.config["reads_checked"] == "sidecar" and not res.extras.get("partial_ids")


def test_prompt_only_reader_skips_token_checks(tmp_path, monkeypatch):
    _register()
    path = write_jsonl(
        tmp_path / "po.jsonl",
        [{"id": i, "layer": 44, "pos": 20, "samples": ["Quinn is Jordan's doctor's sibling."]}
         for i in (A, B)],
    )  # fmt: skip
    write_sidecar(path, reader="prompt_only:claude-opus-5-5")
    block_a = mc.listing(GOLDEN[A]["shown"])

    def pick(u):
        return (_gold(A), "doctor's sibling") if block_a in u else (CANNOT_POS, "")

    FakeLLM.install(monkeypatch, _scripted(pick))
    for agg in ("native", "summary"):
        a = summary_args(
            path, tmp_path / agg, prompts.PROMPT_VERSION, items=[A, B], extra={"aggregate": agg}
        )
        res = SPEC.run(a)
        assert res.config["reads_checked"] == "prompt_only"
        assert {r["id"]: r["pass"] for r in res.rows}[A] is True


# ---------------------------------------------------------------- C2: layers


def test_summary_layer_subset_only_feeds_those_layers(tmp_path, monkeypatch):
    _register()
    path = write_jsonl(tmp_path / "r.jsonl", _span_rows(A, layers=readplan.GRID))
    fake = FakeLLM.install(monkeypatch, _scripted(lambda u: (CANNOT_POS, "")))
    res = SPEC.run(
        summary_args(path, tmp_path / "one", prompts.PROMPT_VERSION, items=[A], layers=[44])
    )
    (bundle,) = [u for n, _s, u in fake.calls if n == "digest"]
    heads = [ln for ln in bundle.splitlines() if ln.startswith("[L")]
    assert heads == [f"[L44 pos {p}]" for p in range(12, 21)]
    assert res.config["layers_judged"] == [44] and not res.extras.get("layers_missing")
    fake.calls.clear()
    SPEC.run(summary_args(path, tmp_path / "all", prompts.PROMPT_VERSION, items=[A]))
    # audit F1: one digest per read layer; together they carry every cell
    bundle = "\n".join(u for n, _s, u in fake.calls if n == "digest")
    heads = {ln for ln in bundle.splitlines() if ln.startswith("[L")}
    assert heads == {f"[L{L} pos {p}]" for L in readplan.GRID for p in range(12, 21)}


# ---------------------------------------------------------------- the quote check, the re-ask

S04B_L36 = [
    "- grandchild? No. Elena is John's tenant. So, the cat is John's\n- 间接后代 (indirect "
    "descendant) or the person responsible for her son's home? John is Jordan's\n- 孙子's "
    "caretaker, or more precisely, Alice is John's child's caretaker. So, Alice is John's\n- "
    "\uff08son's\uff09tenant's mother. Or more simply, it's the relationship between John and his "
    "grandson's doctor. So, the dog is Bob's"
]  # the audit's too-lenient cell (rel-v1 PASS), verbatim from the cached s3d-rl600 readouts


def test_found_quote_and_gold_pick_pass_whatever_the_line_says(tmp_path, monkeypatch):
    """The only code check is that the quote sits inside one statement: which chain a line states
    is the judge's call (no order gate, no word list)."""
    for sample, quote in (
        (["- three people\n- Quinn is Jordan's doctor's sibling\n- end"], "doctor's sibling"),
        (["- 房东's wife. So, the doctor is Jordan's"], "房东's wife"),
        (S04B_L36, "John's child's caretaker"),  # the judge's error: code does not overrule it
    ):
        res, _ = _run_one(tmp_path, monkeypatch, A, sample, quote)
        (row,) = res.rows
        assert row["quote_found"] is True and row["pass"] is True and "gate" not in row


def test_quote_across_two_bullets_or_invented_is_not_found(tmp_path, monkeypatch):
    iid = B
    sample = [
        "- the story has three people\n- so, Alice is John's child's caretaker\n"
        "- his grandson's doctor is Bob\n- end"
    ]
    path = _one(tmp_path, iid, sample)
    cells, _ = load_readouts(path)
    lines = digest.native_lines(cells)
    statements = digest.statement_lines(lines, cells)
    assert "caretaker ⁞ his grandson's" in judge.bundle_text(cells)
    for q in (
        "child's caretaker ⁞ his grandson's doctor",  # inside the line, across two bullets
        "child's caretaker his grandson's",
        "child's doctor",  # invented
        "",
    ):
        assert not judge.quote_found(q, statements)
        res, _ = _run_one(tmp_path, monkeypatch, iid, sample, q)
        assert res.rows[0]["pass"] is False and res.extras["n_quote_not_found"] == 1
        assert res.rows[0]["retried"] is True  # asked again, and still not found
    assert judge.quote_found("John's child's caretaker", statements)


def test_reask_changes_the_quote_never_the_option(tmp_path, monkeypatch):
    _register()
    path = _one(tmp_path, A, ["- Quinn is Jordan's doctor's sibling\n- end"])
    rev = _opt(A, "sibling's doctor")
    # the second answer switches to the gold: the code keeps the first answer's option
    answers = iter([(rev, "the doctors sibling"), (_gold(A), "doctor's sibling")])
    fake = FakeLLM.install(monkeypatch, _scripted(lambda u: next(answers)))
    res = SPEC.run(_native(path, tmp_path / "o", A))
    users = [u for n, _s, u in fake.calls if n == "relation_mc_v2"]
    retry = prompts.render_retry(rev, "the doctors sibling")
    assert len(users) == 2 and users[1] == f"{users[0]}\n\n{retry}"
    (row,) = res.rows
    assert row["choice"] == rev and row["pick_class"] == "reversed" and row["pass"] is False
    assert row["quote"] == "doctor's sibling" and row["quote_found"] and row["retried"] is True
    assert res.extras["n_retried"] == 1 and res.extras["n_quote_not_found"] == 0
    # a rerun is fully cached (both keys, ":R" and ":R2")
    FakeLLM.install(monkeypatch, lambda s, u, sc: pytest.fail("cached"))
    assert SPEC.run(_native(path, tmp_path / "o", A)).rows[0]["choice"] == rev
    # a gold pick whose second quote is found passes; "cannot tell" is never asked again
    answers = iter([(_gold(A), "doctors sibling"), (CANNOT_POS, "doctor's sibling")])
    FakeLLM.install(monkeypatch, _scripted(lambda u: next(answers)))
    res = SPEC.run(_native(path, tmp_path / "o2", A))
    assert res.rows[0]["pass"] is True and res.rows[0]["retried"] is True
    fake = FakeLLM.install(monkeypatch, _scripted(lambda u: (CANNOT_POS, "")))
    res = SPEC.run(_native(path, tmp_path / "o3", A))
    assert fake.n("relation_mc_v2") == 1 and res.rows[0]["retried"] is False


def test_the_judge_is_told_to_answer_from_the_most_stated_line():
    s = prompts.JUDGE_SYSTEM
    assert "answer from the statement made by the most samples and layers" in s
    assert "(the bracketed count at the start of its line) and quote that line" in s
    assert '"cannot tell from the readout" is only for when no line states a two-hop' in s
    assert "about equally often" not in s
    # rank is not order: the judge's rule since no code check reads a token quote
    assert 'A ranked list of tokens (items separated by " | ") has no word order' in s
    assert "RETRY_GATE" not in prompts.PROMPTS and not hasattr(prompts, "REL_LEXICON")


@pytest.mark.parametrize(
    "iid,text,quote",
    [
        (A, "- 房东's wife. So, the doctor is Jordan's stepfather-in", "房东's wife"),
        (A, "- Emery 是 Marlowe 的老板的妹妹", "老板的妹妹"),
        (A, "- Quinn is the sister of Alice's doctor", "sister of Alice's doctor"),
        (A, "- Quinn is Jordan's Landlord\u2019s **Brother**.", "Landlord\u2019s **Brother**"),
    ],
)
def test_quotes_in_other_forms_and_scripts_are_found(tmp_path, monkeypatch, iid, text, quote):
    res, _ = _run_one(tmp_path, monkeypatch, iid, [text], quote)
    assert res.rows[0]["quote_found"] is True and res.rows[0]["pass"] is True and res.value == 1.0


@pytest.mark.parametrize(("n_gold", "n_rev"), [(5, 1), (1, 5)])
def test_summary_rival_count_never_fails_a_gold_pick(tmp_path, monkeypatch, n_gold, n_rev):
    """A gold pick with a found quote passes whatever the raw counts over every loaded cell, the
    reversed chain seen 5x included: weighing the lines is the judge's call."""
    _register()
    gold_s, rev_s = (
        "Quinn is Jordan's doctor's sibling.",
        "maybe Quinn is Jordan's sibling's doctor.",
    )
    texts = [gold_s] * n_gold + [rev_s] * n_rev
    rows = [
        {"id": A, "layer": 36 + 4 * k, "pos": 20, "token": "'s", "samples": [t]}
        for k, t in enumerate(texts)
    ]
    path = write_jsonl(tmp_path / "r.jsonl", rows)

    def dig(user):
        ent = [
            {"statement": "gold", "key": "doctor's sibling", "where": "", "evidence": gold_s},
            {"statement": "rev", "key": "sibling's doctor", "where": "", "evidence": rev_s},
        ]
        top, rare = (ent[:1], ent[1:]) if n_gold > n_rev else (ent[1:], ent[:1])
        return {"items": top, "rare": rare}

    FakeLLM.install(monkeypatch, _scripted(lambda u: (_gold(A), "doctor's sibling")), digest=dig)
    res = SPEC.run(summary_args(path, tmp_path / "o", prompts.PROMPT_VERSION, items=[A]))
    assert res.rows[0]["quote_found"] is True and res.rows[0]["pass"] is True


def test_quote_check_uses_the_shared_verifier(tmp_path, monkeypatch):
    sample = ["- Quinn is Jordan's doctor's sibling\n- end"]
    res, _ = _run_one(tmp_path, monkeypatch, A, sample, "doctor's sibling")
    assert res.rows[0]["pass"] is True
    with monkeypatch.context() as m:
        m.setattr(digest, "quote_ok", lambda q, lines: False)
        res, _ = _run_one(tmp_path, monkeypatch, A, sample, "doctor's sibling")
        assert res.rows[0]["pass"] is False
    with monkeypatch.context() as m:
        m.setattr(digest, "statement_lines", lambda lines, cells: [])
        res, _ = _run_one(tmp_path, monkeypatch, A, sample, "doctor's sibling")
        assert res.rows[0]["pass"] is False


# ---------------------------------------------------------------- tokens, diagnostics


def test_native_tokens_no_interp_call(tmp_path, monkeypatch):
    _register()
    fake = FakeLLM.install(monkeypatch, _scripted(lambda u: (CANNOT_POS, "")))
    SPEC.run(_native(TOKENS, tmp_path / "o", [A, B]))
    assert fake.n("interp") == 0 and fake.n("relation_mc_v2") == 4
    users = [u for n, _s, u in fake.calls if n == "relation_mc_v2"]
    assert all(digest.token_note_of("relational_multihop") in u for u in users)


def test_native_layer_pick_columns(tmp_path, monkeypatch):
    _register()
    rows = [
        {"id": A, "layer": L, "pos": 20, "token": "'s",
         "samples": [f"- R:{L} Quinn is Jordan's doctor's sibling"]}
        for L in (20, 36, 44)
    ]  # fmt: skip
    path = write_jsonl(tmp_path / "r.jsonl", rows)
    rev = _opt(A, "sibling's doctor")

    def pick(u):
        return (_gold(A), "doctor's sibling") if "R:20" in u else (rev, "doctor")

    FakeLLM.install(monkeypatch, _scripted(pick))
    res = SPEC.run(_native(path, tmp_path / "o", A))
    assert res.extras["n_items_gold_any_layer"] == 1
    assert res.extras["n_items_distractor_any_layer"] == 1
    assert res.extras["n_items_distractor_majority"] == 1
    assert res.value == 1.0  # the item passes at L20 (any layer)


def test_extras_pick_classes_and_quote_counters(tmp_path, monkeypatch):
    _register()
    text = {
        20: ["- Quinn is Jordan's doctor's sibling"],
        36: ["- Quinn is Jordan's sibling's doctor"],
        44: ["- Quinn is Jordan's sibling's doctor\n- no: Jordan's doctor's sibling"],
        48: ["- something else"],
        52: ["- Quinn is Jordan's sibling's doctor"],
    }
    rows = [{"id": A, "layer": L, "pos": 20, "samples": t, "token": "'s"} for L, t in text.items()]
    path = write_jsonl(tmp_path / "r.jsonl", rows)
    c = CANNOT_POS
    picks = {20: (_gold(A), "doctor's sibling"), 36: (_opt(A, "sibling's doctor"), "zz"),
             44: (_gold(A), "Jordan's doctor's sibling"), 48: (c, ""), 52: (c, "")}  # fmt: skip
    FakeLLM.install(
        monkeypatch, _scripted(lambda u: picks[int(u.split("[L", 1)[1].split(" ", 1)[0])])
    )
    res = SPEC.run(_native(path, tmp_path / "o", A))
    e = res.extras
    assert e["pick_classes"]["gold"] == 2 and e["pick_classes"]["reversed"] == 1
    assert e["pick_classes"]["cannot_tell"] == 2
    # L36's reversed pick quoted "zz" (asked again, still not found)
    assert e["n_quote_not_found"] == 1 and e["n_retried"] == 1
    assert e["by_text_order"] == {"chain": {"pass": 1, "n": 1}}
    assert res.value == 1.0 and res.chance_label.startswith("per (item, layer) 1/18")
    assert e["any_of_layers_floor"] == pytest.approx(1 - (17 / 18) ** 5)


# ---------------------------------------------------------------- run, dry run


def test_run_verdicts_and_numbers(tmp_path, monkeypatch):
    _register()

    def pick(u):
        if "Jordan's doctor's sibling" in u:  # item a's blank cell: the gold, quoted
            return _gold(A), "Jordan's doctor's sibling"
        return CANNOT_POS, ""

    fake = FakeLLM.install(monkeypatch, _scripted(pick))
    a = _native(EXAMPLE, tmp_path / "o", [A, B])
    res = SPEC.run(a)
    assert fake.n("relation_mc_v2") == 4  # one call per (item, layer), not two
    # B's "cannot tell" stands (no decisive-count rescue), so B fails
    assert res.n_items == 2 and res.value == 0.5 and res.counts["n_expected_cells"] == 4
    rows = {r["key"]: r for r in res.rows}
    assert set(rows) == {f"{A}|L20", f"{A}|L36", f"{B}|L20", f"{B}|L36"}
    assert rows[f"{A}|L20"]["pass"] and rows[f"{A}|L20"]["quote_found"] is True
    assert rows[f"{B}|L20"]["pick_class"] == "cannot_tell"
    assert not rows[f"{B}|L20"]["pass"] and "rescued" not in rows[f"{B}|L20"]
    assert res.extras["per_layer_pass"] == {
        "L20": {"pass": 1, "judged": 2},
        "L36": {"pass": 1, "judged": 2},
    }
    pairs = res.extras["pair_consistency"]  # member b fails, so the pair does
    assert (pairs["n"], pairs["of"], pairs["rate"]) == (0, 50, 0.0)
    assert list(pairs["ci95"]) == [0.0, 0.0]
    assert res.extras["by_text_order"] == {
        "chain": {"pass": 1, "n": 1},
        "swapped": {"pass": 0, "n": 1},
    }
    assert res.config["prompt_version"] == "rel-quote-check+gated-pairs"
    FakeLLM.install(monkeypatch, lambda s, u, sc: pytest.fail("cached"))
    SPEC.run(a)  # resume: every unit cached


def test_dry_run_prints_and_makes_no_calls(tmp_path, mk_args, capsys, monkeypatch):
    monkeypatch.setattr("wsbench.llm._make_client", lambda r, k: pytest.fail("no client"))
    res = judge.run(mk_args(EXAMPLE, dry_run=True))
    out = capsys.readouterr().out
    assert prompts.JUDGE_SYSTEM in out and "Which ONE of these relations" in out
    assert res.value is None and res.rows == [] and res.config["dry_run"] is True
    judge.run(mk_args(TOKENS, dry_run=True))
    assert "TOKEN READOUTS:" not in capsys.readouterr().out
