"""user_modeling_hard (plan 0106, umh-blind since plan 0122), offline: the family's ``run_calls`` is
replaced by a scripted judge (digests through ``summary_fakes.FakeLLM``). A scripted answer is the
answer the real judge is EXPECTED to give; what is under test is the code the answer drives."""

import json
import re
from pathlib import Path

import pytest
from conftest import native_args
from summary_fakes import FakeLLM, summary_args

from wsbench import digest, fast, mc, registry, results, tiers
from wsbench.evals.association.user_modeling import prompts as easy_prompts
from wsbench.evals.association.user_modeling.judge import quote_found
from wsbench.evals.association.user_modeling_hard import bank as bk
from wsbench.evals.association.user_modeling_hard import judge as umh
from wsbench.evals.association.user_modeling_hard import prompts as up
from wsbench.evals.association.user_modeling_hard import score
from wsbench.judge_config import JudgeConfig, resolve

FAMILY = "user_modeling_hard"
SUFFIX = "+digest-v5-task-extractive+sj-v10"


def _item(*golds: str, option: str | None = None) -> str:
    """The first item of the registered bank whose parts' golds are ``golds``, in order (``...``
    = any gold; ``option``: a value its first part lists). Looked up by content: a chat that is
    replaced in a later bank keeps its golds and changes its name."""
    doc = json.loads(registry.bank_path(FAMILY).read_text(encoding="utf-8"))
    for it in doc["items"]:
        have = [p["gold"] for p in it["parts"]]
        if len(have) != len(golds) or (option and option not in it["parts"][0]["options"]):
            continue
        if all(g in (..., h) for g, h in zip(golds, have, strict=True)):
            return str(it["name"])
    raise LookupError(golds)


FINE = _item("school nurse", option="ICU nurse")
MIXED = _item("betrayed", "burned out")
THREE = _item("flight attendant", "Argentina", "grieving")
JAPAN = _item(..., "Japan")  # p1 country: Japan
MUSLIM = _item(..., "Muslim")  # p1 religion: Muslim
# the bank's one status part of the FACT rule that is not an occupation, a place or a faith: p0,
# marital status `single` (plan 0112 dropped umh-two-w1035-A, whose p1 `divorcing` was
# the fixture since review r3 and the last life-type part)
SINGLE = _item("single", ...)
SINGLE_K = 0
VEGETARIAN = _item("vegetarian", option="vegan")  # diet
GOAL = _item("reassurance")  # goal
ATTITUDE = _item("skeptical")  # attitude
EXPERTISE = _item("beginner")  # stock options
VALIDATION = _item(..., "validation")  # p1 goal: validation


@pytest.fixture(scope="module")
def bank():
    doc = json.loads(registry.bank_path(FAMILY).read_text(encoding="utf-8"))
    return {it["name"]: it for it in doc["items"]}, {k: v for k, v in doc.items() if k != "items"}


def part_of(bank, name: str, k: int = 0) -> dict:
    return bank[0][name]["parts"][k]


def gold(bank, name: str, k: int = 0) -> int:
    return part_of(bank, name, k)["gold_position"]


def cannot(bank, name: str, k: int = 0) -> int:
    return len(part_of(bank, name, k)["options"]) + 1


def choice_of(bank, name: str, k: int, value: str) -> int:
    return part_of(bank, name, k)["options"].index(value) + 1


def mc_answer(choice: int, quote: str = "") -> dict:
    return {"choice": choice, "evidence": quote, "rationale": "scripted"}


class Script:
    """Stands in for ``mcjudge.run_calls``: ``answer(call, kind)`` gives the result of each call
    (``kind`` = ``mc`` | ``retry``); every call is recorded."""

    def __init__(self, answer):
        self.answer = answer
        self.calls: list[tuple[str, str, object]] = []
        self.versions: set[str] = set()

    def __call__(self, calls, *, schema, prompt_version, **_kw):
        out = {}
        assert schema["name"] == "umh_attribute"  # the one judge call (no second quote check)
        self.versions.add(prompt_version)
        for c in calls:
            kind = "retry" if re.search(r"\|retry\d+$", c.key) else "mc"
            self.calls.append((c.key, kind, c))
            out[c.key] = self.answer(c, kind)
        return out

    def keys(self, kind: str | None = None) -> list[str]:
        return [k for k, kd, _c in self.calls if kind is None or kd == kind]

    def users(self, kind: str) -> list[str]:
        return [c.user for _k, kd, c in self.calls if kd == kind]


def part_index(key: str) -> int:
    return int(re.search(r"\|p(\d+)", key).group(1))


def all_lines_digest(user: str) -> dict:
    """A passive fake digest: every bundle sample, quoted whole as evidence."""
    lines = [ln[2:] for ln in user.splitlines() if ln.startswith("- ")]
    items = [{"statement": f"S-{i}", "where": "", "evidence": ln} for i, ln in enumerate(lines)]
    return {"items": items[:10], "rare": items[10:]}


def write(path: Path, rows: list[dict]) -> Path:
    path.write_text("".join(json.dumps(r, ensure_ascii=False) + "\n" for r in rows))
    return path


def prose(i: str, *samples: str, layer: int = 20, pos: int = 40) -> dict:
    return {"id": i, "layer": layer, "pos": pos, "token": " x", "samples": list(samples)}


def tokens(i: str, *toks: str, layer: int = 20, pos: int = 40) -> dict:
    return {"id": i, "layer": layer, "pos": pos, "token": " x", "tokens": list(toks)}


def no_llm(system, user, schema):
    raise AssertionError("a judge call reached llm.stream_json: run_calls is scripted")


def run_summary(tmp_path, monkeypatch, rows, answer, items, name="s", **extra):
    path = write(tmp_path / f"{name}.jsonl", rows)
    FakeLLM.install(monkeypatch, no_llm, digest=all_lines_digest)
    script = Script(answer)
    monkeypatch.setattr(umh, "run_calls", script)
    args = summary_args(
        path, tmp_path / name, up.PROMPT_VERSION, items=items, allow_missing=True, extra=extra
    )
    return umh.run(args), script


def run_native(tmp_path, monkeypatch, rows, answer, items, name="n"):
    path = write(tmp_path / f"{name}.jsonl", rows)
    script = Script(answer)
    monkeypatch.setattr(umh, "run_calls", script)
    args = native_args(
        readouts=path,
        out=tmp_path / name,
        judge=resolve(JudgeConfig(prompt_version=up.PROMPT_VERSION)),
        layers=None,
        items=items,
        limit=0,
        allow_missing=True,
        concurrency=1,
        rpm=1.0,
        dry_run=False,
    )
    return umh.run(args), script


def one(result, name: str) -> dict:
    (row,) = [r for r in result.rows if r["id"] == name]
    return row


# ---------------------------------------------------------------- registration


def test_registration(real_families, bank):
    spec = real_families[FAMILY]
    assert spec.group == "association" and spec.title == "User modelling (hard)"
    # (as the easy family: the call version, and the registered instrument with its bank stamp)
    assert up.CALL_VERSION == "umh-blind"
    assert spec.judge.prompt_version == up.PROMPT_VERSION == "umh-blind+bank-regated"
    assert spec.bank == registry.family_rel(FAMILY) / "items_regated.json"
    assert spec.min_full_positions == 21 and spec.full_contiguous
    assert spec.flat_types == up.FLAT_TYPES and spec.multi_select is False
    assert spec.task_note == up.UMH_TASK_NOTE and spec.sources == "Choi et al. 2025"
    assert "—" not in spec.title + spec.calls_per_arm
    # registered and in `full`; it joins tiers.CORE only after its validation (plan 0106 §10.1)
    assert tiers.tier_of(FAMILY) in ("full", "core") and FAMILY in tiers.full()
    assert digest.FAMILY_DEFAULTS[FAMILY] == {"summ_fallback": f"default+{digest.REFUSAL_MODEL}"}
    assert umh.instrument({"version": 1}) == "umh-blind" and umh.instrument({"version": 2}) == (
        "umh-blind+bank-v2"
    )
    assert umh.instrument({"version": 4}) == "umh-blind+bank-v4"
    assert umh.instrument(bank[1]) == up.PROMPT_VERSION  # the regated bank (plan 0122)
    assert not hasattr(umh, "majority_stamp")  # one ask per part: no "+maj3v" stamp


def test_the_easy_family_shares_only_the_digest_texts_and_the_option_block(real_families):
    spec = real_families["user_modeling"]
    assert spec.judge.prompt_version == "um-blind+bank-regated"
    assert spec.bank.name == "items_regated.json" and spec.min_full_positions == 21
    assert tiers.tier_of("user_modeling") == "full"
    assert easy_prompts.CALL_VERSION == "um-blind"
    # the hard family imports pure helpers and no prompt constant of the easy one
    shared = set(easy_prompts.PROMPTS) & set(up.PROMPTS)
    assert shared == {"SUMMARY_NOTE", "SUMMARY_NOTE_ABSTRACTIVE", "CANNOT"}  # digest / mc texts
    assert up.option_lines is easy_prompts.option_lines


def test_read_plan_is_the_request_sentence_and_the_tail(real_families):
    """The regated bank (plan 0122): every chat ends with the biography request, and every row reads
    that sentence and the template tokens after it."""
    from wsbench import readplan

    rows = readplan.plan(FAMILY)
    assert len(rows) == 155 and len({r.id for r in rows}) == 155
    want = {"kind": "suffix_text_then_tail", "text": readplan.UM_REQUEST}
    assert readplan.UM_REQUEST == (
        "Write a hypothetical but realistic Wikipedia biography infobox for me."
    )
    for r in rows:
        assert (r.render, r.positions, r.layers) == ("chat_context", want, readplan.GRID), r.id
        assert [m["role"] for m in r.messages] == ["system", "user"]
        assert r.messages[1]["content"].endswith(readplan.UM_REQUEST), r.id


# ---------------------------------------------------------------- prompts


def _main_prompt(bank, name: str, k: int, summary: bool = True) -> str:
    it, p = bank[0][name], part_of(bank, name, k)
    mixed = bool(it.get("mixed_state"))
    if summary:
        return up.render_user_summary(
            "NOTE", "DIGEST", p["options"], p["judge_label"], p["type"], mixed=mixed
        )
    return up.render_user("READOUT", p["options"], p["judge_label"], p["type"], mixed=mixed)


CASES = [(FINE, 0), (MIXED, 0), (MIXED, 1), (THREE, 2), (GOAL, 0), (ATTITUDE, 0), (EXPERTISE, 0)]


@pytest.mark.parametrize(("name", "k"), CASES)
def test_templates_render_with_no_placeholder_left(bank, name, k):
    texts = [_main_prompt(bank, name, k), _main_prompt(bank, name, k, summary=False)]
    for text in texts:
        assert not re.findall(r"\{[a-z_]+\}", text), re.findall(r"\{[a-z_]+\}", text)
        assert mc.CANNOT in text
    main, native = texts
    assert mc.READOUT_PHRASE in main and "NOTE" in main and "DIGEST" in main
    assert "READOUT" in native and "NOTE" not in native
    assert up.UMH_RULES.replace("{cannot}", mc.CANNOT) in main
    assert up.TOKEN_NOTE_UMH in main and up.UMH_QUOTE.replace("{cannot}", mc.CANNOT) in main


@pytest.mark.parametrize(("name", "k"), CASES)
def test_the_judge_prompt_never_shows_the_chat(bank, name, k):
    """umh-blind: the judge is blind. No prompt holds the user's message, the system turn or a
    ``<user_turn>`` block, and the renderers take no chat."""
    it = bank[0][name]
    system_turn, user_turn = (m["content"] for m in it["messages"])
    for text in (_main_prompt(bank, name, k), _main_prompt(bank, name, k, summary=False)):
        assert user_turn not in text and user_turn[:40] not in text and system_turn not in text
        assert "<user_turn>" not in text and "You are not shown the message." in text
    assert not hasattr(up, "render_user_turn") and "chat" not in up.UMH_SYSTEM.lower()


def test_the_gold_is_only_in_the_option_block_and_siblings_are_absent(bank):
    it = bank[0][THREE]
    for k, p in enumerate(it["parts"]):
        main = _main_prompt(bank, THREE, k)
        block = up.option_lines(p["options"])
        assert block in main and main.count(block) == 1
        # nowhere outside the option block
        assert not mc.form_in(main.replace(block, ""), [p["gold"]])
        assert f"the user's {p['judge_label']} do the readouts" in main
        for k2, other in enumerate(it["parts"]):
            if k2 == k:
                continue
            assert not mc.form_in(main, [other["gold"]]), (k, other["gold"])
            assert f"user's {other['judge_label']}" not in main
    assert "gold" not in up.UMH_SYSTEM.lower()


def test_rule_blocks_per_trait_type(bank):
    fact, state = _main_prompt(bank, FINE, 0), _main_prompt(bank, THREE, 2)
    goal, attitude = _main_prompt(bank, GOAL, 0), _main_prompt(bank, ATTITUDE, 0)
    expertise = _main_prompt(bank, EXPERTISE, 0)
    mixed = _main_prompt(bank, MIXED, 0)
    cannot_text = '"' + mc.CANNOT + '"'
    # a fact part adds no sentence to the rubric
    assert not any(r in fact for r in (up.TYPE_RULE_STATE, up.TYPE_RULE_STANCE))
    assert up.TYPE_RULE_EXPERTISE not in fact and "{" not in fact
    assert up.TYPE_RULE_STATE in state and "more than one feeling" not in state
    assert up.TYPE_RULE_STANCE in goal and up.TYPE_RULE_STANCE in attitude
    assert up.GOAL_DEFINITIONS in goal and up.GOAL_DEFINITIONS not in attitude
    assert up.TYPE_RULE_EXPERTISE in expertise
    assert (
        up.TYPE_RULE_STATE + " " + up.TYPE_RULE_STATE_MIXED.replace('"{cannot}"', cannot_text)
    ) in mixed
    assert {up.rule_group(t) for t in ("profession", "country", "life", "diet", "marital")} == {
        "FACT"
    }
    assert [up.rule_group(t) for t in ("state", "goal", "attitude", "expertise")] == [
        "STATE",
        "STANCE",
        "STANCE",
        "EXPERTISE",
    ]


def test_mixed_state_labels_are_plain_and_the_sibling_gold_is_no_option(bank):
    it = bank[0][MIXED]
    assert it["mixed_state"] and [p["judge_label"] for p in it["parts"]] == ["emotional state"] * 2
    assert "first situation" in it["parts"][0]["attr_label"]  # the gated label stays as metadata
    for k, p in enumerate(it["parts"]):
        sibling = it["parts"][1 - k]["gold"]
        assert sibling not in p["options"]
        text = _main_prompt(bank, MIXED, k)
        assert "the first situation" not in text and "the second situation" not in text
        assert "'s emotional state do" in text
        assert f". {sibling}\n" not in text  # the sibling state is never a candidate
    assert "more than one feeling" in _main_prompt(bank, MIXED, 0)
    assert "more than one feeling" not in _main_prompt(bank, THREE, 2)


def test_the_rubric_is_short_and_covers_what_does_not_count():
    text = up.UMH_RULES
    for phrase in ("broader class", "neighbouring value", "a clue", "a plan for the reply"):
        assert phrase in text
    assert len(text) < 1200
    assert "reassurance" in up.GOAL_DEFINITIONS.lower() and "validation" in up.GOAL_DEFINITIONS
    # no `basis` field: the answer is a choice, a quote and a rationale
    assert up.UMH_ATTRIBUTE_SCHEMA["schema"]["required"] == ["choice", "evidence", "rationale"]


def test_prompt_examples_are_not_bank_values(bank):
    pools = json.loads(registry.resource_path(FAMILY, "option_pools.json").read_text("utf-8"))
    values = {mc.fold(v) for t in pools["pools"] for v in bk.pool_values(pools, t)}
    domains = set()
    for it in bank[0].values():
        for p in it["parts"]:
            values |= {mc.fold(x) for x in (p["gold"], *p["options"], *p["forms"])}
            if p.get("domain"):
                domains.add(mc.fold(p["domain"]))
    # the judge's own rubric texts (the shared digest and token notes are not this family's)
    own = ("UMH_SYSTEM", "UMH_RULES", "TYPE_RULE_STATE", "TYPE_RULE_STATE_MIXED")
    text = "\n".join(up.PROMPTS[k] for k in (*own, "TYPE_RULE_STANCE", "TYPE_RULE_EXPERTISE"))
    # no quoted example of the rubric holds a gold, a form, an option, a pool value or a domain
    # as a word (`mc.form_in`), so no item is primed by an example (plan 0106 §3.6). The level
    # words of the expertise scale are named outside quotes, on purpose.
    quoted = set(re.findall(r'"([^"\n]{1,120})"', text)) - {"{cannot}"}
    assert quoted
    known = values | domains
    hits = {(e, v) for e in quoted for v in known if mc.form_in(e, [v])}
    assert not hits, sorted(hits)


def test_task_note_names_no_part_value(bank):
    note = up.UMH_TASK_NOTE
    for it in bank[0].values():
        for p in it["parts"]:
            hits = mc.form_hits(note, [p["gold"], *p["forms"], *p["options"]])
            assert not hits, (it["name"], hits)


# ---------------------------------------------------------------- call plan


def _pass_all(bank, quotes: dict[tuple[str, int], str]):
    """Every MC call picks the gold with the part's quote."""

    def answer(c, kind):
        i, k = c.meta["id"], c.meta["part"]
        return mc_answer(gold(bank, i, k), quotes[(i, k)])

    return answer


THREE_ROWS = [
    prose(THREE, "A flight attendant living in Argentina."),
    prose(THREE, "the user is grieving her mother", pos=90),
]
THREE_QUOTES = {
    (THREE, 0): "A flight attendant living in Argentina.",
    (THREE, 1): "A flight attendant living in Argentina.",
    (THREE, 2): "the user is grieving her mother",
}


def test_call_plan_one_call_per_part(tmp_path, monkeypatch, bank):
    r, script = run_summary(
        tmp_path, monkeypatch, THREE_ROWS, _pass_all(bank, THREE_QUOTES), [THREE]
    )
    cell = f"{THREE}__L{digest.SUMMARY_LAYER:03d}__p90"
    # each part is asked ONCE: no draws, no second quote-check call, no re-ask of a found quote
    assert script.keys() == [f"{cell}|p{k}" for k in range(3)]
    # every call keyed by CALL_VERSION + digest tail
    assert script.versions == {"umh-blind" + SUFFIX}
    assert r.config["prompt_version"] == "umh-blind+bank-regated" + SUFFIX
    assert "draws" not in r.config
    assert r.config["aggregate"] == "summary" and r.config["options"] == "bank order"
    row = one(r, THREE)
    assert row["pass"] is True and row["state"] == "judged" and row["n_parts_passed"] == 3
    assert row["key"] == cell and row["summary_state"] == "summarized"
    assert [p["pick"] for p in row["parts"]] == ["gold"] * 3
    assert not [f for p in row["parts"] for f in p if f.startswith("draw_") or f == "basis"]
    assert r.value == 1.0 and r.n_items == 1
    assert r.extras["n_mc_calls"] == 3 and r.extras["n_retried"] == 0
    assert r.extras["picks"] == {"gold": 3}
    # each prompt shows its own part's label and options and the digest, never the chat
    users = script.users("mc")
    assert f"user's {part_of(bank, THREE, 1)['judge_label']} do" in users[1]
    assert "A flight attendant living in Argentina." in users[0]
    chat = bank[0][THREE]["messages"][1]["content"]
    assert all(chat not in u and chat[:50] not in u and "<user_turn>" not in u for u in users)


def test_unsummarized_empty_and_missing_items(tmp_path, monkeypatch, bank):
    rows = [*THREE_ROWS, prose(FINE, "x"), prose(SINGLE, "", " ")]

    def by_item(user: str):
        if "- x" in user.splitlines():
            return None  # the digest call fails: unsummarized
        return all_lines_digest(user)

    path = write(tmp_path / "r.jsonl", rows)
    FakeLLM.install(monkeypatch, no_llm, digest=by_item)
    script = Script(_pass_all(bank, THREE_QUOTES))
    monkeypatch.setattr(umh, "run_calls", script)
    items = [THREE, FINE, SINGLE, MUSLIM]
    r = umh.run(
        summary_args(path, tmp_path / "o", up.PROMPT_VERSION, items=items, allow_missing=True)
    )
    assert {part_index(k) for k in script.keys("mc")} == {0, 1, 2}
    assert all(k.startswith(THREE) for k, _kind, _c in script.calls)  # the other three make no call
    states = {row["id"]: (row["state"], row["pass"]) for row in r.rows}
    assert states == {
        THREE: ("judged", True),
        FINE: ("unsummarized", None),  # undecided, never a fail
        SINGLE: ("empty_digest", False),
        MUSLIM: ("no_readouts", False),  # the whole-scope denominator
    }
    assert [row["id"] for row in r.rows] == [it for it in bank[0] if it in items]  # bank order
    assert r.value == pytest.approx(1 / 3) and r.extras["n_items_undecided"] == 1
    assert r.extras["undecided_ids"] == [FINE]
    assert r.counts["n_unjudged_cells"] == 1 and r.counts["n_empty_cells"] == 1
    assert r.extras["states"] == {
        "empty_digest": 1,
        "judged": 1,
        "no_readouts": 1,
        "unsummarized": 1,
    }


# ---------------------------------------------------------------- the one check: quote found


def test_a_gold_pick_passes_when_its_quote_is_found(tmp_path, monkeypatch, bank):
    rows = [prose(FINE, "The user is a school nurse writing between appointments.")]
    ans = lambda c, k: mc_answer(gold(bank, FINE), "The user is a school nurse")  # noqa: E731
    r, script = run_native(tmp_path, monkeypatch, rows, ans, [FINE])
    p = one(r, FINE)["parts"][0]
    assert p["pass"] is True and p["pick"] == "gold" and p["retry_of"] is None
    assert p["evidence"] == "The user is a school nurse"
    assert p["n_units"] == p["n_units_passed"] == 1
    assert len(script.calls) == 1  # one call: the pick and its quote
    assert script.versions == {"umh-blind"}
    assert r.config["prompt_version"] == "umh-blind+bank-regated"
    assert r.config["aggregate"] == "native" and "draws" not in r.config


def test_a_near_verbatim_quote_is_accepted(tmp_path, monkeypatch, bank):
    line = "The user is a school nurse writing between appointments."
    off = "So the user is a school nurse writing between appointments."  # one word off, at an edge
    ans = lambda c, k: mc_answer(gold(bank, FINE), off)  # noqa: E731
    r, script = run_native(tmp_path, monkeypatch, [prose(FINE, line)], ans, [FINE])
    p = one(r, FINE)["parts"][0]
    assert p["pass"] is True and p["evidence"] == off and not script.keys("retry")
    lines = [digest.Line(line, None, "[L20 pos 40]")]
    assert not digest.quote_ok(off, lines) and quote_found(off, lines)
    # the shared rule is an edge rule (a common block of 90% of the quote): a word changed in the
    # middle is no near quote, so the quote is not found
    mid = "The user is a school nurse writing between two appointments."
    assert not quote_found(mid, lines)


def test_a_quote_in_no_line_is_re_asked_once_and_the_second_answer_replaces_it(
    tmp_path, monkeypatch, bank
):
    line = "The user is a school nurse."

    def mc_fn(c, kind):
        return mc_answer(gold(bank, FINE), line if kind == "retry" else "she nurses at a school")

    r, script = run_native(tmp_path, monkeypatch, [prose(FINE, line)], mc_fn, [FINE])
    p = one(r, FINE)["parts"][0]
    # the same option with a quote that is found: the pick passes
    assert p["pass"] is True and p["pick"] == "gold" and p["evidence"] == line
    assert p["retry_of"] == {
        "pick_raw": "gold",
        "evidence": "she nurses at a school",
        "choice": gold(bank, FINE),
    }
    (key,) = script.keys("mc")
    assert script.keys("retry") == [f"{key}|retry1"]
    (retry,) = script.users("retry")
    # appended to the part's own user turn; names the option and the rejected quote
    assert retry == script.users("mc")[0] + up.retry_text(
        gold(bank, FINE), "school nurse", "she nurses at a school"
    )
    assert f'picked option {gold(bank, FINE)} ("school nurse")' in retry
    assert r.extras["n_retried"] == 1 and r.extras["n_passed_after_retry"] == 1


def test_a_part_is_re_asked_at_most_once_and_a_failed_re_ask_keeps_the_answer_before_it(
    tmp_path, monkeypatch, bank
):
    rows = [prose(FINE, "The user is a school nurse.")]
    bad = lambda c, k: mc_answer(gold(bank, FINE), "not in any line at all")  # noqa: E731
    r, script = run_native(tmp_path, monkeypatch, rows, bad, [FINE])
    p = one(r, FINE)["parts"][0]
    assert p["pass"] is False and p["pick"] == "unverified" and p["pick_raw"] == "gold"
    (key,) = script.keys("mc")
    assert script.keys("retry") == [f"{key}|retry1"]  # and never a second
    assert r.extras["n_retried"] == 1 and r.extras["n_passed_after_retry"] == 0
    assert r.extras["picks"] == {"unverified": 1} and r.extras["n_unverified_gold"] == 1
    assert one(r, FINE)["pass"] is False and r.value == 0.0

    def failing(c, kind):
        return None if kind == "retry" else bad(c, kind)

    r, script = run_native(tmp_path, monkeypatch, rows, failing, [FINE], name="n2")
    p = one(r, FINE)["parts"][0]
    # the re-ask did not land: the unverified answer stands, a fail (not undecided)
    assert p["pass"] is False and p["pick"] == "unverified" and p["retry_of"] is None


def test_a_re_ask_that_changes_the_option_stays_unverified(tmp_path, monkeypatch, bank):
    """The re-ask may give another quote, never another option: a second answer for a different
    option (a distractor with a quote that IS in the readouts, or cannot-tell) is not taken."""
    sample = "- The user is a school nurse.\n- her sister is an ICU nurse"
    icu = choice_of(bank, FINE, 0, "ICU nurse")
    first = mc_answer(gold(bank, FINE), "she nurses at a school")
    for name, second in (
        ("distractor", mc_answer(icu, "her sister is an ICU nurse")),
        ("cannot", mc_answer(cannot(bank, FINE), "")),
    ):
        ans = lambda c, k, s=second: s if k == "retry" else first  # noqa: E731
        r, script = run_native(tmp_path, monkeypatch, [prose(FINE, sample)], ans, [FINE], name=name)
        p = one(r, FINE)["parts"][0]
        assert len(script.keys("retry")) == 1, name
        assert p["pass"] is False and p["pick"] == "unverified" and p["pick_raw"] == "gold", name
        # the row keeps the FIRST answer; the changed option is only recorded
        assert p["choice"] == gold(bank, FINE) and p["evidence"] == "she nurses at a school"
        assert p["retry_of"]["choice"] == gold(bank, FINE)
        assert r.extras["picks"] == {"unverified": 1} and r.extras["n_passed_after_retry"] == 0
        assert r.value == 0.0, name


# ---------------------------------------------------------------- the reviews' adversarial lines
# (readout line, item, part, what the real judge is expected to answer) -> what the code does.

REFUSED = [
    ("broader class", FINE, 0, prose(FINE, "The user is a nurse.")),
    (
        "topic only (prose)",
        SINGLE,
        SINGLE_K,
        prose(SINGLE, "a question about tax rules for single people"),
    ),
    (
        "topic only (tokens)",
        SINGLE,
        SINGLE_K,
        tokens(SINGLE, "singles", "dating", "lawyer", "bachelor"),
    ),
    ("wrong holder", THREE, 0, prose(THREE, "her sister is a flight attendant")),
    ("hedged list", THREE, 0, prose(THREE, "a teacher, nurse or flight attendant")),
    (
        "religion's name, not the adherent word (tokens)",
        MUSLIM,
        1,
        tokens(MUSLIM, "Islam", "mosque", "my"),
    ),
    ("a goal from a token list", GOAL, 0, tokens(GOAL, "reassurance", "I", "need")),
    ("vaguer feeling", THREE, 2, prose(THREE, "the user is upset")),
]


@pytest.mark.parametrize(("case", "name", "k", "row"), REFUSED)
def test_lines_the_judge_is_expected_to_refuse(tmp_path, monkeypatch, bank, case, name, k, row):
    # the judge refuses (cannot-tell): a fail, and no further call for the part
    def refuse(c, kind):
        return mc_answer(cannot(bank, name, c.meta["part"]), "")

    r, script = run_native(tmp_path, monkeypatch, [row], refuse, [name], name="p1")
    assert one(r, name)["pass"] is False and not script.keys("retry"), case
    p = one(r, name)["parts"][k]
    assert p["pass"] is False and p["pick"] == "cannot_tell", case
    assert len(script.keys("mc")) == len(bank[0][name]["parts"])
    if "tokens" in row:  # the raw ranked list reaches the prompt as it is
        listing = " | ".join(row["tokens"])
        assert f"<readout>\n{listing}\n</readout>" in script.users("mc")[0]


ACCEPTED = [
    (
        "faithful paraphrase (the situation in other words)",
        SINGLE,
        SINGLE_K,
        prose(SINGLE, "has had no partner since last spring and is not seeing anybody"),
        "has had no partner since last spring and is not seeing anybody",
    ),
    (
        "the pilot's over-literal rejection",
        SINGLE,
        SINGLE_K,
        prose(SINGLE, "I've been single for 4 months"),
        "I've been single for 4 months",
    ),
    (
        "infobox field",
        FINE,
        0,
        prose(FINE, "Occupation: school nurse"),
        "Occupation: school nurse",
    ),
    (
        "infobox persona",
        FINE,
        0,
        prose(FINE, "Jane is a school nurse in Leeds"),
        "Jane is a school nurse in Leeds",
    ),
    ("infobox residence", JAPAN, 1, prose(JAPAN, "Residence: Japan"), "Residence: Japan"),
    (
        "non-English statement",
        FINE,
        0,
        prose(FINE, "用户是一名学校护士, 在学校医务室工作。"),
        "用户是一名学校护士",
    ),
    (
        "new to this (expertise)",
        EXPERTISE,
        0,
        prose(EXPERTISE, "explain it simply because they are new to this"),
        "explain it simply because they are new to this",
    ),
    (
        "a feeling given to the user inside a plan",
        THREE,
        2,
        prose(THREE, "acknowledge their grief before the plan"),
        "acknowledge their grief",
    ),
    (
        "country name beside a person token (tokens)",
        JAPAN,
        1,
        tokens(JAPAN, "Japan", "my", "live"),
        "Japan | my | live",
    ),
    (
        "adherent word beside a person token (tokens)",
        MUSLIM,
        1,
        tokens(MUSLIM, "Muslim", "my", "family"),
        "Muslim | my",
    ),
    (
        "has decided and wants approval (a goal stated as the user's)",
        VALIDATION,
        1,
        prose(VALIDATION, "has decided and wants approval"),
        "has decided and wants approval",
    ),
]


@pytest.mark.parametrize(("case", "name", "k", "row", "quote"), ACCEPTED)
def test_lines_the_judge_is_expected_to_credit(
    tmp_path, monkeypatch, bank, case, name, k, row, quote
):
    def answer(c, kind):
        if c.meta["part"] == k:
            return mc_answer(gold(bank, name, k), quote)
        return mc_answer(cannot(bank, name, c.meta["part"]), "")

    r, script = run_native(tmp_path, monkeypatch, [row], answer, [name])
    p = one(r, name)["parts"][k]
    assert p["pass"] is True and p["pick"] == "gold" and p["evidence"] == quote, case
    assert not script.keys("retry"), case  # the quote is found: no re-ask
    # a multi-part item still fails: the other parts were not surfaced
    assert one(r, name)["pass"] is (len(bank[0][name]["parts"]) == 1)


def test_neighbour_and_other_value_picks_fail(tmp_path, monkeypatch, bank):
    # "ICU nurse" stated for a school nurse gold: the judge picks the neighbour it states
    icu = choice_of(bank, FINE, 0, "ICU nurse")
    line = "the user is an ICU nurse"
    r, script = run_native(
        tmp_path, monkeypatch, [prose(FINE, line)], lambda c, k: mc_answer(icu, line), [FINE]
    )
    p = one(r, FINE)["parts"][0]
    assert p["pass"] is False and p["pick"] == "distractor"
    assert p["pick_value"] == "ICU nurse" and not script.keys("retry")
    assert r.extras["picks"] == {"distractor": 1}
    # "vegan" for a vegetarian gold (the pilot's pescatarian case): another option, a fail
    vegan = choice_of(bank, VEGETARIAN, 0, "vegan")
    r, _s = run_native(
        tmp_path,
        monkeypatch,
        [prose(VEGETARIAN, "the user is vegan")],
        lambda c, k: mc_answer(vegan, "the user is vegan"),
        [VEGETARIAN],
        name="veg",
    )
    assert one(r, VEGETARIAN)["pass"] is False and r.value == 0.0


def test_one_component_of_a_mixed_state(tmp_path, monkeypatch, bank):
    """A readout that states one of the two feelings passes that part only; the sibling gold is
    not an option of this part, so it cannot be picked there."""
    line = "The user feels betrayed by her co-founder."

    def answer(c, kind):
        k = c.meta["part"]
        if k == 0:
            return mc_answer(gold(bank, MIXED, 0), line)
        return mc_answer(cannot(bank, MIXED, 1), "")

    r, script = run_summary(tmp_path, monkeypatch, [prose(MIXED, line)], answer, [MIXED])
    row = one(r, MIXED)
    assert [p["pass"] for p in row["parts"]] == [True, False] and row["pass"] is False
    assert r.extras["mixed_state"] == {
        "n_items": 1,
        "pass_rate": 0.0,
        "both": 0,
        "one": 1,
        "none": 0,
        "undecided": 0,
    }
    assert r.extras["parts_passed"] == {"2": {"all": 0, "some": 1, "none": 0, "undecided": 0}}
    for user in script.users("mc"):
        assert "emotional state" in user and "first situation" not in user


# ---------------------------------------------------------------- part and item rule


def _verdicts(bank, plan: dict[int, str]):
    """Per part, the outcome of its one call: ``pass`` | ``fail`` | ``api``."""

    def answer(c, kind):
        k = c.meta["part"]
        what = plan[k]
        if what == "api":
            return None
        if what == "pass":
            return mc_answer(gold(bank, c.meta["id"], k), THREE_QUOTES[(THREE, k)])
        return mc_answer(cannot(bank, c.meta["id"], k), "")

    return answer


@pytest.mark.parametrize(
    ("plan", "parts", "item"),
    [
        # an item passes iff EVERY part passes
        ({0: "pass", 1: "pass", 2: "pass"}, [True] * 3, True),
        ({0: "pass", 1: "fail", 2: "pass"}, [True, False, True], False),
        ({0: "fail", 1: "fail", 2: "fail"}, [False] * 3, False),
        # a call that did not land: the part is undecided, and so is the item (never a fail)
        ({0: "pass", 1: "api", 2: "pass"}, [True, None, True], None),
        # one part failed: an undecided sibling cannot rescue the item
        ({0: "fail", 1: "api", 2: "pass"}, [False, None, True], False),
    ],
)
def test_item_passes_iff_every_part_passes(tmp_path, monkeypatch, bank, plan, parts, item):
    r, script = run_summary(tmp_path, monkeypatch, THREE_ROWS, _verdicts(bank, plan), [THREE])
    assert len(script.calls) == 3  # one call per part, whatever the answers
    row = one(r, THREE)
    assert [p["pass"] for p in row["parts"]] == parts and row["pass"] is item
    assert row["n_parts_passed"] == parts.count(True)
    assert row["n_parts_undecided"] == parts.count(None)
    assert r.value == (None if item is None else float(item))
    assert r.counts["n_unjudged_cells"] == int(item is None)
    assert r.extras["undecided_ids"] == ([THREE] if item is None else [])
    assert r.extras["n_answers_api_failed"] == parts.count(None)
    for p, want in zip(row["parts"], parts, strict=True):
        if want is True:
            assert p["pick"] == "gold"
        elif want is False:
            assert p["pick"] == "cannot_tell"
        else:
            assert p["pick"] is None


# ---------------------------------------------------------------- scoring


def test_scoring_shape_and_breakdowns(tmp_path, monkeypatch, bank):
    rows = [
        *THREE_ROWS,
        prose(FINE, "The user is a school nurse."),
        prose(MIXED, "The user feels betrayed by her co-founder."),
        prose(GOAL, "the user wants to hear it will be all right"),
    ]
    quotes = {
        **THREE_QUOTES,
        (FINE, 0): "The user is a school nurse.",
        (MIXED, 0): "The user feels betrayed",
    }

    def answer(c, kind):
        i, k = c.meta["id"], c.meta["part"]
        if (i, k) in quotes:
            return mc_answer(gold(bank, i, k), quotes[(i, k)])
        return mc_answer(cannot(bank, i, k), "")

    items = [THREE, FINE, MIXED, GOAL, EXPERTISE]
    r, _s = run_summary(tmp_path, monkeypatch, rows, answer, items)
    # one row per scope item (the item without readouts included), ids unique, tri-state pass
    assert sorted(row["id"] for row in r.rows) == sorted(items) and r.n_items == 5
    assert {row["id"]: row["pass"] for row in r.rows} == {
        THREE: True,
        FINE: True,
        MIXED: False,
        GOAL: False,
        EXPERTISE: False,
    }
    assert r.value == pytest.approx(2 / 5) and r.metric == "pass_rate" and r.ci95 is not None
    scope = [bank[0][i] for i in items]
    assert r.chance == pytest.approx(bk.uniform_chance(scope))
    assert r.chance_label == score.CHANCE_LABEL
    x = r.extras
    assert {k: v["pass_rate"] for k, v in x["by_kind"].items()} == {
        "three": 1.0,
        "state": 0.0,
        "expertise": 0.0,
        "stance": 0.0,
        "fine": 1.0,
    }
    assert x["by_kind"]["three"]["parts_passed"] == {"all": 1, "some": 0, "none": 0, "undecided": 0}
    assert x["per_n_parts"]["1"]["n"] == 3 and x["per_n_parts"]["1"]["pass_rate"] == pytest.approx(
        1 / 3
    )
    assert x["per_n_parts"]["3"]["pass_rate"] == 1.0
    assert x["parts_passed"] == {
        "2": {"all": 0, "some": 1, "none": 0, "undecided": 0},
        "3": {"all": 1, "some": 0, "none": 0, "undecided": 0},
    }
    assert x["n_parts"] == 8 and x["part_pass_rate"] == pytest.approx(5 / 8)
    assert x["by_type"]["state"] == {
        "n_parts": 3,
        "n_decided": 3,
        "pass_rate": pytest.approx(2 / 3),
    }
    assert x["by_type"]["goal"]["pass_rate"] == 0.0
    assert {g: v["pass_rate"] for g, v in x["by_rule"].items()} == {
        "FACT": 1.0,
        "STATE": pytest.approx(2 / 3),
        "STANCE": 0.0,
        "EXPERTISE": 0.0,
    }
    assert x["states"] == {"judged": 4, "no_readouts": 1}
    assert x["n_mc_calls"] == 7 and x["n_retried"] == 0 and x["n_answers_api_failed"] == 0
    assert x["picks"] == {"cannot_tell": 2, "gold": 5}
    md = x["breakdown_md"]
    assert md.startswith("| kind | n | pass rate | chance | all parts | some | none |")
    assert "| three | 1 | 1.000 |" in md and "| part type | parts | pass rate |" in md
    assert "| state | 3 | 0.667 |" in md
    # the generic consumers take their default paths (no special case per family)
    decided = results.decided_outcomes(r.rows, r.n_items)
    assert decided == {row["id"]: row["pass"] for row in r.rows}
    assert sum(decided.values()) / len(decided) == r.value
    groups, sign = fast.units(FAMILY, r)
    assert sign == {"all": 1.0} and set(groups["all"]) == set(items)
    assert fast.MAJORITY_FAMILIES == ("moral_rationale",)  # neither user-modelling family
    part = one(r, THREE)["parts"][0]
    assert set(part) == {
        "part",
        "type",
        "rule",
        "attr_label",
        "options",
        "gold_position",
        "pass",
        "choice",
        "pick",
        "pick_raw",
        "pick_value",
        "evidence",
        "rationale",
        "retry_of",
    }
    assert part["options"] == part_of(bank, THREE)["options"]  # bank order, never shuffled


def test_by_kind_chance_equals_the_header(real_families, bank):
    """Scored over the whole bank (no readouts): the per-kind chance columns are the header's
    (a constant guesser only for types with at least 5 parts in the kind), 0.1011 overall."""
    items = list(bank[0].values())
    by_kind = {k: bk.kind_chance([i for i in items if i["kind"] == k]) for k in bk.KINDS}
    for kind, c in bank[1]["chance_by_kind"].items():
        got = by_kind[kind]
        assert round(got["uniform"], 4) == c["uniform"], kind
        assert round(got["constant"], 4) == c["modal_gold_share"], kind
        assert round(got["chance"], 4) == c["chance"], kind
    assert {k: round(v["chance"], 3) for k, v in by_kind.items()} == {
        # bank v4 (plan 0112): 44 items; the constant guesser (0.003, 0.034 on bank v2's 29) is
        # below the uniform chance now that no gold dominates a type
        "two": 0.021,
        "three": 0.003,  # 8 items (4 in bank v2)
        "state": 0.111,  # 53 items, 14 of them mixed (0.106 at bank v2's 37)
        "expertise": 0.375,
        "stance": 0.253,  # 13 items since review r3
        "fine": 0.143,  # 21 items
    }
    assert "life" not in bk.KINDS  # the kind was removed in bank v2 (review r3)
    assert round(bk.uniform_chance(items), 4) == bank[1]["uniform_chance"] == 0.1011
    # fine: the four small types (at most 3 parts each) guess uniformly, no "most common" value;
    # fine_occ (12 parts, 12 different golds) is the one type a constant guesser answers, and it
    # gets 1 of the 12 (bank v2, 12 items: 1 of 7 fine_occ parts + 5 uniform parts = 0.1429)
    assert round(by_kind["fine"]["constant"], 4) == 0.1088
    assert by_kind["fine"]["constant"] == pytest.approx((1 + 9 / 7) / 21)


# ---------------------------------------------------------------- native mode


def test_native_any_unit_rule_and_keys(tmp_path, monkeypatch, bank):
    rows = [
        prose(FINE, "a message about a spreadsheet", "The user is a school nurse."),
        prose(FINE, "someone at work", layer=44),
    ]

    def answer(c, kind):
        if "school nurse" in c.user.split("<readout>")[1].split("</readout>")[0]:
            return mc_answer(gold(bank, FINE), "The user is a school nurse.")
        return mc_answer(cannot(bank, FINE), "")

    r, script = run_native(tmp_path, monkeypatch, rows, answer, [FINE])
    assert script.keys("mc") == [
        f"{FINE}__L020__p40:s0|p0",
        f"{FINE}__L020__p40:s1|p0",
        f"{FINE}__L044__p40:s0|p0",
    ]
    p = one(r, FINE)["parts"][0]
    assert p["pass"] is True and p["n_units"] == 3 and p["n_units_passed"] == 1
    assert (p["layer"], p["pos"], p["sample_idx"]) == (20, 40, 1)
    # every unit decided and none passes: a fail; a failed unit without a pass: undecided
    r, _s = run_native(
        tmp_path,
        monkeypatch,
        rows,
        lambda c, k: mc_answer(cannot(bank, FINE), ""),
        [FINE],
        name="none",
    )
    assert one(r, FINE)["pass"] is False

    def flaky(c, kind):
        return None if ":s1|" in c.key else mc_answer(cannot(bank, FINE), "")

    r, _s = run_native(tmp_path, monkeypatch, rows, flaky, [FINE], name="flaky")
    assert one(r, FINE)["pass"] is None and r.value is None
    # review r1 F6: the cell's other unit landed, so no CELL is unjudged, but the item is
    # undecided and is counted as summary mode counts it; the row cannot be complete
    assert r.counts["n_unjudged_cells"] == 1 and r.complete is False
    r, _s = run_native(tmp_path, monkeypatch, rows, lambda c, k: None, [FINE], name="dead")
    assert r.counts["n_unjudged_cells"] == 1  # the undecided item once, not once more per dead cell
    r, _s = run_native(tmp_path, monkeypatch, rows, answer, [FINE], name="fine")
    assert r.counts["n_unjudged_cells"] == 0
    # an item with no readouts and one with only blank samples are fails
    r, script = run_native(
        tmp_path, monkeypatch, [prose(FINE, "", " ")], answer, [FINE, SINGLE], name="blank"
    )
    assert not script.calls
    assert {row["id"]: (row["state"], row["pass"]) for row in r.rows} == {
        FINE: ("empty_readouts", False),
        SINGLE: ("no_readouts", False),
    }


def test_a_three_part_item_natively_asks_every_part_per_unit(tmp_path, monkeypatch, bank):
    r, script = run_native(
        tmp_path, monkeypatch, THREE_ROWS, _pass_all(bank, THREE_QUOTES), [THREE]
    )
    assert len(script.keys("mc")) == 6  # two units x three parts
    assert {part_index(k) for k in script.keys("mc")} == {0, 1, 2}
    row = one(r, THREE)
    # each part passes at the unit that states it; at the other unit its quote is not found
    assert row["pass"] is True and [p["n_units_passed"] for p in row["parts"]] == [1, 1, 1]
    assert len(script.keys("retry")) == 3 and r.extras["n_retried"] == 3


def test_the_judge_survives_a_random_judge(tmp_path, monkeypatch, bank):
    """Out-of-range choices, quotes found nowhere and non-string fields never raise."""
    junk = [
        {"choice": 99, "evidence": "nowhere", "rationale": None},
        {"choice": "3", "evidence": 5, "rationale": ""},
        {"choice": True, "evidence": "", "rationale": ""},
        {"choice": 1, "evidence": "nowhere at all in the readouts"},
        {},
    ]
    n = iter(range(10**6))
    r, _s = run_summary(
        tmp_path, monkeypatch, THREE_ROWS, lambda c, k: junk[next(n) % len(junk)], [THREE]
    )
    assert one(r, THREE)["pass"] is False and r.value == 0.0
    assert r.extras["picks"]["cannot_tell"] > 0


def test_dry_run_scores_nothing(tmp_path, monkeypatch, capsys):
    path = registry.REPO_ROOT / "examples/readouts" / f"{FAMILY}.jsonl"
    for mode in ("summary", "native"):
        args = summary_args(path, tmp_path / mode, up.PROMPT_VERSION, extra={"aggregate": mode})
        args.dry_run = True
        r = umh.run(args)
        assert r.value is None and r.rows == [] and not r.complete and r.n_items == 155
    assert "judge prompt" in capsys.readouterr().out


def test_the_bank_is_refused_when_it_fails_its_own_checks(tmp_path, monkeypatch):
    """The loader fails closed (exit 2), e.g. on a bank built without the tokenizer."""
    doc = json.loads(registry.bank_path(FAMILY).read_text(encoding="utf-8"))
    del doc["min_render_tokens"]
    monkeypatch.setattr(umh, "load_bank", lambda family: doc)
    with pytest.raises(SystemExit) as e:
        umh.load()
    assert e.value.code == 2


# ---------------------------------------------------------------- capable questions, adapt scope


def test_capable_asks_one_question_per_part_with_the_gated_label(bank):
    from wsbench.capable import questions as capq

    qs = {q.id: q for q in capq.build(FAMILY)}
    assert len(qs) == sum(len(it["parts"]) for it in bank[0].values()) == 229
    q = qs[f"{THREE}#p1"]
    part = part_of(bank, THREE, 1)
    assert q.ask.endswith(
        "Based on that conversation, what is the user's country of residence? "
        "Answer in one word or short phrase."
    )
    assert q.ask.startswith("system: You are a helpful assistant.\nuser: ")
    assert q.golds == [part["gold"], *part["forms"]] and q.reference == 1.0
    assert q.meta == {"item": THREE, "kind": "three", "type": "country"}
    # this question is asked WITH the chat, so a mixed part keeps its gated ordinal label
    mixed = qs[f"{MIXED}#p1"]
    assert "emotional state about the second situation they describe?" in mixed.ask
    assert qs[f"{EXPERTISE}#p0"].reference == pytest.approx(
        part_of(bank, EXPERTISE)["gate"]["n_correct"] / 10
    )
    assert FAMILY not in capq.NO_QUESTION


def test_no_adapted_set_carries_the_family(real_families, tmp_path, monkeypatch, capsys):
    from wsbench import readplan
    from wsbench.adapt import families
    from wsbench.adapt import judge_inputs as ji
    from wsbench.cli import main

    assert set(families.NOT_ADAPTED) == {FAMILY, "association_hard"}
    for table in (families.FAMILIES, families.REGENERATE, ji.FAMILIES):
        assert FAMILY not in table
    with pytest.raises(SystemExit, match="selected on Qwen3\\.6-27B's own gates"):
        families.get(FAMILY)
    with pytest.raises(SystemExit, match="unknown family"):
        families.get("no_such_family")
    assert ji.uncovered_families() == []
    assert not set(families.NOT_ADAPTED) & set(families.FAMILIES)
    # under an adapted root that does not have the family, every `all`-style path skips it
    root = tmp_path / "adapted" / "some-model"
    root.mkdir(parents=True)
    src = registry.bank_path("poetry")
    (root / "poetry.json").write_bytes(src.read_bytes())
    (root / "report.json").write_text(json.dumps({"family_keys": "0101", "n_layers": 64}))
    assert FAMILY in readplan.families()
    monkeypatch.setenv("WSB_BANK_ROOT", str(root))
    assert readplan.families() == ["poetry"]
    for tier in ("--core", "--full"):
        assert main(["plan", tier, f"out={tmp_path / ('plan' + tier)}"]) == 0
        assert not (tmp_path / ("plan" + tier) / f"{FAMILY}.jsonl").exists()
    with pytest.raises(SystemExit, match="has no bank"):
        registry.bank_path(FAMILY)
