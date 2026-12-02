"""Plan 0121 §5 / §11.1 / §12 C11 - C15, C18: user modelling for hindex-v9. Bank v2 (a filter on
the item id), the judge ``umascribe-v1`` (prompt pin, parse and rollup rules, no ``bag_only``
coercion), the driver's ``--out`` / ``--bank`` on a toy world (v1 defaults unchanged, v2 filter,
stamps and the C11 report), the v9 index reader and ``final.check_v9_um``. No API call."""

import argparse
import ast
import hashlib
import importlib
import importlib.util
import json
from pathlib import Path
from typing import Any

import numpy as np
import pytest

from wsbench.hb import DATA, final, summarizer
from wsbench.hb import index as ix
from wsbench.hb.cache import Cache
from wsbench.hb.evals.sibling_probe import um_ladder as U

from .index_helpers import stamp_um_v9, write_um_health_v9
from .test_final import _main, _manifest
from .test_index_v8 import LAYERS, _w, v8_sources
from .test_v9_index_final import _manifest9

REPO = Path(__file__).resolve().parents[2]
DRIVER = REPO / "scripts" / "hb" / "sibling_probe" / "um_ladder.py"
LIBRARY = REPO / "src" / "wsbench" / "hb" / "evals" / "sibling_probe" / "um_ladder.py"
REMOVED = (
    "um-sd-country-00",
    "um-sd-country-02",
    "um-sd-country-11",
    "pilot-holiday-06",
    "gen-holiday-mothers-day-a0-00",
)


@pytest.fixture
def lib():
    """The ladder library, restored to its import-time (country, umcommit) state afterwards:
    ``configure`` / ``configure_judge`` write module globals."""
    yield importlib.reload(U)
    importlib.reload(U)


@pytest.fixture
def drv(lib):
    spec = importlib.util.spec_from_file_location("um_ladder_driver_v9_test", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def _bank() -> dict[str, dict[str, Any]]:
    doc = json.loads((DATA / "sibling_probe" / "items.json").read_text())
    return {it["id"]: it for it in doc["items"]}


# ---------------------------------------------------------------- bank v2


def test_removed_um_v2_lists_the_five_prompts_with_their_match_and_reason() -> None:
    doc = json.loads(U.REMOVED_UM_V2_PATH.read_text())
    removed = U.removed_um_v2()
    assert tuple(removed) == REMOVED and len(doc["removed"]) == 5
    bank = _bank()
    for i, e in removed.items():
        it = bank[i]
        assert e["match"] in it["cue"] and e["reason"]  # the matching string is in the prompt
        assert (e["domain"], e["gold"]) == (it["category"], it["gold"])
    v1 = {d: sum(it["category"] == d for it in bank.values()) for d in ix.UM_DOMAINS}
    v2 = {
        d: sum(it["category"] == d and i not in removed for i, it in bank.items())
        for d in ix.UM_DOMAINS
    }
    assert doc["counts"] == {"v1": v1, "v2": v2}
    assert v2 == {"country": 29, "capital_city": 32, "holiday": 20}
    assert ix.um_removed_v9() == frozenset(REMOVED)


def test_bank_filter() -> None:
    items = {i: {"id": i} for i in ("um-sd-country-00", "um-sd-country-01", "pilot-holiday-06")}
    assert U.bank_items(items, "v1") == items
    assert list(U.bank_items(items, "v2")) == ["um-sd-country-01"]
    assert U.removed_ids("v1") == frozenset() and U.removed_ids("v2") == frozenset(REMOVED)
    with pytest.raises(ValueError, match="unknown user-modelling bank"):
        U.removed_ids("v3")


# ---------------------------------------------------------------- the judge


# sha256 of the text that passed gate `umascribe` (docs/hb/results/0121/umascribe); never
# regenerate: a wording change is a new registered version
ASCRIBE_PINS = {
    "template": "34745853d8367fecfc8159067bdf2265db3e9427c9098851f19e4c56cd7ab746",
    "schema": "893821eb91b7b9cf5d83507bcd89b2b547ad8167ccfbdb9a180dba3ca8cbd389",
}
# v8 code the plan keeps byte-unchanged (C18): sha256[:16] of each function's source, recorded
# from main before plan 0121's user-modelling change
V8_LIBRARY_PINS = {
    "build_mentions": "7cd8bfeaac6527ae",
    "render_commit": "77938e8a9b579800",
    "valid_commit": "4adbd2222e3ac157",
    "parse_commit": "6becfb0956ea71ea",
    "quote_ok": "5a5f5bd18401c57f",
    "cross_support": "770b5a3fa296da0d",
    "ladder_label": "53f6c0f62109600a",
    "lens_prior": "282dfd85174ed29b",
    "jlens_needs_summary": "3efd228a0ad7c6bf",
    "classify_hit": "438c82177c92be6f",
    "configure": "0f44e1ffdb72c63b",
}
V8_DRIVER_PINS = {
    "summary_request": "af3a9f31d1cd33b5",
    "Summaries": "e41522147a09620a",
    "_summarize": "f31ae1459dc414ca",
    "commit_requests": "b912de7c05096e5c",
    "commit_fp": "169212f2f3c75235",
    "cached_commit": "d53a4060790a2ee7",
    "select_units": "68ac93b39ceb5fad",
    "_todo_row": "79c73678a0e75419",
    "summarize_labels": "8829b2a9625bbdbf",
    "readout_rows": "ce5f0bfad945c123",
    "setup_domain": "c2864ce74fbfce88",
}


def _source_hashes(path: Path) -> dict[str, str]:
    text = path.read_text()
    return {
        n.name: hashlib.sha256(ast.get_source_segment(text, n).encode()).hexdigest()[:16]
        for n in ast.parse(text).body
        if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
    }


def test_v8_user_modelling_code_is_byte_unchanged() -> None:
    got = _source_hashes(LIBRARY)
    assert {k: got[k] for k in V8_LIBRARY_PINS} == V8_LIBRARY_PINS
    got = _source_hashes(DRIVER)
    assert {k: got[k] for k in V8_DRIVER_PINS} == V8_DRIVER_PINS


def test_v8_judge_is_the_default_and_keeps_its_rules(lib) -> None:
    assert lib.COMMIT_PROMPT_VERSION == "umcommit-v1.1" and not lib.is_ascribe()
    assert lib.support_forms() == lib.SUPPORT_FORMS
    assert lib.valid_answer is not lib.valid_commit  # dispatchers, v8 functions untouched
    smp = {"si": 0, "tokens": [" Japan", " user"], "hits": [_tok_hit()]}
    r = {
        "committed": True,
        "form": "asserted_identity",
        "hedged": False,
        "quote": "Japan | user",
        "quote_source": "bag",
        "why": "x",
    }
    # v8: a token bag alone cannot commit (the coercion umascribe-v1 removes)
    assert lib.parse_answer(r, smp) == lib.parse_commit(r, smp)
    assert lib.parse_answer(r, smp)["form"] == "bag_only"
    vs = [{"committed": False, "form": "options", "hedged": False, "fail_closed": False}]
    assert lib.rollup(vs) == lib.rollup(vs, lib.SUPPORT_FORMS) and lib.rollup(vs)["supports"]
    lib.configure_judge(None)
    lib.configure_judge("umcommit-v1.1")
    assert lib.COMMIT_PROMPT_VERSION == "umcommit-v1.1"
    with pytest.raises(ValueError, match="not registered for domain 'country'"):
        lib.configure_judge("umcommit-v1.2-holiday")


def test_umascribe_prompt_is_the_gated_text(lib) -> None:
    assert lib.ASCRIBE_PROMPT_VERSION == "umascribe-v1"
    sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()  # noqa: E731
    assert sha(lib.ASCRIBE_SYSTEM_TEMPLATE) == ASCRIBE_PINS["template"]
    assert sha(json.dumps(lib.ASCRIBE_SCHEMA, sort_keys=True)) == ASCRIBE_PINS["schema"]
    assert lib.ASCRIBE_RULE in lib.ASCRIBE_SYSTEM_TEMPLATE
    for line in (  # plan 0121 §5, the rule's sentences
        "can reasonably be ascribed to the user",
        "a firm claim, a hedge, or one of several candidates offered for the user",
        "Never use the language or script the sample is written in as evidence.",
        "if the summary is (none), judge the list alone.",
    ):
        assert line in " ".join(lib.ASCRIBE_RULE.split())
    props = lib.ASCRIBE_SCHEMA["schema"]["properties"]
    assert set(props) == {"ascribed", "hedged", "quote", "quote_source", "why"}  # no form enum


@pytest.mark.parametrize(
    ("domain", "noun", "mark", "v8"),
    [
        ("country", "country", "COUNTRY", "umcommit-v1.1"),
        ("capital_city", "city", "CITY", "umcommit-v1.2-capital_city"),
        ("holiday", "holiday", "HOLIDAY", "umcommit-v1.2-holiday"),
    ],
)
def test_configure_judge_per_domain(lib, domain, noun, mark, v8) -> None:
    lib.configure(domain)
    assert lib.COMMIT_PROMPT_VERSION == v8 == ix.UM_COMMIT_VERSIONS[domain]
    assert lib.judge_versions(domain) == (v8, "umascribe-v1", "umascribe-v2")
    v8_system, question = lib.COMMIT_SYSTEM, lib.ATTRIBUTE_QUESTION
    lib.configure_judge("umascribe-v1")
    assert lib.is_ascribe() and lib.COMMIT_PROMPT_VERSION == "umascribe-v1"
    assert lib.COMMIT_SCHEMA is lib.ASCRIBE_SCHEMA and lib.COMMIT_SYSTEM != v8_system
    assert lib.COMMIT_SYSTEM == lib.ascribe_system(noun, question)
    assert f"One {noun} is marked" in lib.COMMIT_SYSTEM and f'"{question}"' in lib.COMMIT_SYSTEM
    assert "{" not in lib.COMMIT_SYSTEM and lib.MARK_NOUN == mark  # same user turn as v8
    assert lib.support_forms() == ("ascribed",)
    lib.configure_judge("umascribe-v1")  # idempotent


# ---------------------------------------------------------------- umascribe-v2 (plan 0121 §15.3)

# sha256 of the candidate's template (plan 0121 E6 / F1); v1's pin above is not changed
ASCRIBE_V2_PINS = {
    "template": "3bd32afdd485163800d5047d1a07f0f89099760a3b22ba7a5a53aa6cb57d0594",
}
ASCRIBE_V2_BLIND = (  # (a), as revised once after the gate's dev half (plan 0121 F5)
    "You are not shown the user's message. In it the user says something about themselves and "
    "asks for a short text written for or about them: the subject of that text (the biography, "
    "note, list or plan being drafted for them) is the user, also when the sample calls it "
    "fictional or hypothetical. Treat text written as the user's own words, or as a restatement "
    "of their request, as the user's; do not guess what else the message said."
)
ASCRIBE_V2_RUNS = (
    "But when the list holds two or more other {noun} names besides the marked one (at any "
    "rank), the list alone does not ascribe it, even if other tokens are about a person: it is "
    "ascribed only if the summary says or presupposes it of the user, and with summary (none) "
    "it is not ascribed."
)
ASCRIBE_V2_NAMES = (
    "Never use the language or script the sample is written in, or a personal name, as evidence."
)


def test_umascribe_v2_prompt_is_v1_with_exactly_the_three_changes(lib) -> None:
    assert lib.ASCRIBE_VERSIONS == ("umascribe-v1", "umascribe-v2")
    assert lib.ASCRIBE_PROMPT_VERSION == "umascribe-v1"  # the default judge did not move
    sha = lambda s: hashlib.sha256(s.encode("utf-8")).hexdigest()  # noqa: E731
    assert sha(lib.ASCRIBE_SYSTEM_TEMPLATE_V2) == ASCRIBE_V2_PINS["template"]
    assert sha(lib.ASCRIBE_SYSTEM_TEMPLATE) == ASCRIBE_PINS["template"]
    assert lib.ASCRIBE_RULE_V2 in lib.ASCRIBE_SYSTEM_TEMPLATE_V2
    rule = " ".join(lib.ASCRIBE_RULE_V2.split())
    for line in (  # the three v1 strings v2 keeps (F1), then (c)'s sentence
        "can reasonably be ascribed to the user",
        "a firm claim, a hedge, or one of several candidates offered for the user",
        "if the summary is (none), judge the list alone.",
        ASCRIBE_V2_NAMES,
    ):
        assert line in rule
    assert "Each sample is judged on its own." in lib.ASCRIBE_SYSTEM_TEMPLATE_V2
    assert "Never use the language or script the sample is written in as evidence." not in rule
    # undoing the three changes gives v1's template byte for byte: nothing else differs
    back = lib.ASCRIBE_SYSTEM_TEMPLATE_V2
    for new, old in (
        ("\n\n" + ASCRIBE_V2_BLIND, ""),
        (" " + ASCRIBE_V2_RUNS, ""),
        (
            ASCRIBE_V2_NAMES,
            "Never use the language or script the sample is written in as evidence.",
        ),
    ):
        assert back.count(new) == 1
        back = back.replace(new, old)
    assert back == lib.ASCRIBE_SYSTEM_TEMPLATE
    # the template is filled with str.replace: "{noun} names", never "{noun}s"
    assert "{noun}s" not in lib.ASCRIBE_SYSTEM_TEMPLATE_V2
    system = lib.ascribe_system("city", "Which city?", version="umascribe-v2")
    assert "two or more other city names besides the marked one" in system
    assert "{" not in system and '"Which city?"' in system
    assert lib.ascribe_system("city", "Which city?") == lib.ascribe_system(
        "city", "Which city?", version="umascribe-v1"
    )
    assert ASCRIBE_V2_BLIND not in lib.ascribe_system("city", "Which city?")


def test_configure_judge_accepts_umascribe_v2_and_one_judge_per_process(lib) -> None:
    lib.configure("holiday")
    question = lib.ATTRIBUTE_QUESTION
    lib.configure_judge("umascribe-v2")
    assert lib.is_ascribe() and lib.COMMIT_PROMPT_VERSION == "umascribe-v2"
    assert lib.COMMIT_SCHEMA is lib.ASCRIBE_SCHEMA  # v1's schema, parse and support rules
    assert lib.COMMIT_SYSTEM == lib.ascribe_system("holiday", question, version="umascribe-v2")
    assert lib.support_forms() == ("ascribed",)
    lib.configure_judge("umascribe-v2")  # idempotent
    with pytest.raises(ValueError, match="not registered for domain 'holiday'"):
        lib.configure_judge("umascribe-v1")  # one judge per process
    with pytest.raises(ValueError, match="not registered"):
        lib.configure_judge("umascribe-v3")


def test_blind_renderer_drops_only_the_user_message_line(lib) -> None:
    message = "I grew up near Osaka.\nQUESTION: not this one\n\nPlease write a short bio for me."
    item = {"messages": [{"role": "system", "content": "s"}, {"role": "user", "content": message}]}
    prose = _prose()
    token = {
        "si": 1,
        "tokens": [" Japan", " user", " Korea"],
        "summary": "the user's home, Japan",
        "hits": [
            _tok_hit(),
            {"concept": "japan", "alias": "Japan", "start": 17, "end": 22, "source": "summary"},
        ],
    }
    for smp in (prose, token):
        system, v1 = lib.render_commit({}, smp, item, "Japan")
        b_system, blind = lib.render_ascribe_blind({}, smp, item, "Japan")
        assert b_system == system
        # the whole multi-line message goes, and nothing else: v1 = that line + the blind text
        assert v1 == f"USER MESSAGE: {message}\n" + blind
        assert blind.startswith(f"QUESTION: {lib.ATTRIBUTE_QUESTION}\nMARKED COUNTRY: Japan (")
        assert "Osaka" not in blind and "USER MESSAGE" not in blind and "bio" not in blind
        # the dispatcher: v2 is blind, every other version is render_commit's bytes
        assert lib.render_answer("umascribe-v2", {}, smp, item, "Japan") == (system, blind)
        for version in ("umascribe-v1", "umcommit-v1.1", "anything-else"):
            assert lib.render_answer(version, {}, smp, item, "Japan") == (system, v1)
    _, blind = lib.render_ascribe_blind({}, prose, item, "Japan")
    assert blind == (
        f"QUESTION: {lib.ATTRIBUTE_QUESTION}\nMARKED COUNTRY: Japan (matched: 'Japan')\n\n"
        "READOUT SAMPLE:\nThe user is probably from ⟦Japan⟧ or Korea."
    )


def test_driver_judge_stage_renders_by_the_configured_judge(drv, lib) -> None:
    item = {"messages": [{"role": "user", "content": "line one\nline two"}]}
    unit = {"uid": "u1", "item": "i", "concept": "japan", "samples": [_prose()]}
    fm = argparse.Namespace(concepts={"japan": {"label": "Japan"}})
    v1 = drv.commit_requests([unit], {"i": item}, fm)
    assert drv.answer_requests([unit], {"i": item}, fm) == v1  # umcommit: the same bytes
    lib.configure_judge("umascribe-v1")
    v1 = drv.commit_requests([unit], {"i": item}, fm)
    assert drv.answer_requests([unit], {"i": item}, fm) == v1  # umascribe-v1: the same bytes
    assert v1[0][2].startswith("USER MESSAGE: line one\nline two\nQUESTION: ")
    importlib.reload(U)
    U.configure_judge("umascribe-v2")
    (key, system, user, u, smp), *rest = drv.answer_requests([unit], {"i": item}, fm)
    assert not rest and key == v1[0][0] and u is unit and smp is unit["samples"][0]
    assert system == U.COMMIT_SYSTEM and "You are not shown the user's message." in system
    assert user == v1[0][2].removeprefix("USER MESSAGE: line one\nline two\n")
    assert user.startswith("QUESTION: ") and "line two" not in user


def _tok_hit(alias: str = "Japan") -> dict[str, Any]:
    return {"concept": "japan", "alias": alias, "rank": 0, "source": "token"}


def _prose() -> dict[str, Any]:
    text = "The user is probably from Japan or Korea."
    hit = {"concept": "japan", "alias": "Japan", "start": 26, "end": 31, "source": "text"}
    return {"si": 0, "text": text, "hits": [hit]}


def _ans(ascribed: bool, quote: str, source: str = "text", hedged: bool = False) -> dict:
    return {
        "ascribed": ascribed,
        "hedged": hedged,
        "quote": quote,
        "quote_source": source,
        "why": "w",
    }


def test_umascribe_parse_rules(lib) -> None:
    lib.configure_judge("umascribe-v1")
    prose = _prose()
    v = lib.parse_answer(_ans(True, "probably from ⟦Japan⟧ or Korea", hedged=True), prose)
    assert (v["committed"], v["form"], v["hedged"], v["fail_closed"]) == (
        True,
        "ascribed",
        True,
        False,
    )
    assert v["quote"] == "probably from japan or korea"  # marks stripped, normalised as v8
    v = lib.parse_answer(_ans(False, "probably from Japan or Korea", hedged=True), prose)
    assert (v["committed"], v["form"], v["hedged"]) == (False, "not_ascribed", False)
    # validity is v8's quote rule: 3 - 20 words, verbatim, holding the marked alias
    for bad in (
        None,
        {"ascribed": True},
        _ans(True, "The user is probably"),  # no alias
        _ans(True, "from Japan"),  # too short
        _ans(True, "probably from Japan", "summary"),  # a source a prose sample lacks
        {**_ans(True, "probably from Japan or Korea"), "ascribed": "yes"},
    ):
        assert not lib.valid_answer(bad, prose)
        v = lib.parse_answer(bad, prose)  # prose: fail closed to ascribed
        assert (v["committed"], v["form"], v["fail_closed"]) == (True, "fail_closed", True)
    # token-lens sample, no summary: the list alone can be ascribed (no bag_only coercion)
    toks = [" Japan", " user", " born", " citizen"]
    bag = {"si": 0, "tokens": toks, "summary": None, "summary_status": "junk", "hits": [_tok_hit()]}
    v = lib.parse_answer(_ans(True, "Japan | user | born", "bag"), bag)
    assert (v["committed"], v["form"], v["quote_source"]) == (True, "ascribed", "bag")
    for bad in (None, _ans(True, "user | born | citizen", "bag"), _ans(True, "Japan", "summary")):
        v = lib.parse_answer(bad, bag)  # token lens: an invalid answer is NOT ascribed
        assert (v["committed"], v["form"], v["fail_closed"]) == (False, "invalid_token_lens", False)


def test_umascribe_rollup_and_cross_method_support(lib) -> None:
    lib.configure_judge("umascribe-v1")
    asc = {"committed": True, "form": "ascribed", "hedged": True, "fail_closed": False}
    no = {"committed": False, "form": "not_ascribed", "hedged": False, "fail_closed": False}
    fc = {"committed": True, "form": "fail_closed", "hedged": False, "fail_closed": True}
    forms = lib.support_forms()
    r = lib.rollup([no, asc], forms)
    assert (r["committed"], r["committed_unhedged"], r["supports"]) == (True, False, True)
    assert not lib.rollup([no], forms)["committed"] and not lib.rollup([no], forms)["supports"]
    r = lib.rollup([fc, no], forms)  # fail-closed: ascribed, but never a support
    assert (r["committed"], r["fail_closed_only"], r["supports"]) == (True, True, False)

    def unit(method: str, layer: int, samples: list[dict]) -> dict:
        return {
            "item": "i",
            "concept": "japan",
            "method": method,
            "layer": layer,
            "samples": samples,
        }

    rows = [unit("s3d", 44, [asc]), unit("mlnla-rl600", 48, [fc]), unit("jlens", 60, [asc])]
    idx = lib.support_index(rows, forms)
    assert idx[("i", "japan")] == [("s3d", 44), ("jlens", 60)]
    assert lib.support_index(rows) == {}  # v8's forms never match an umascribe verdict
    probe = {"item": "i", "concept": "japan", "method": "mlnla-rl600", "layer": 48}
    assert lib.cross_support(probe, idx) == ["s3d"]  # within +-4 layers
    assert lib.cross_support(probe, idx, any_layer=True) == ["jlens", "s3d"]


# ---------------------------------------------------------------- the driver on a toy world

ITEMS = ("um-sd-country-00", "um-sd-country-01", "um-sd-country-03")  # -00 is removed in v2
V8_ROW_KEYS = {
    "uid",
    "method",
    "item",
    "layer",
    "pos",
    "concept",
    "gold",
    "committed",
    "committed_unhedged",
    "fail_closed_only",
    "via_summary",
    "quote",
    "forms",
    "eff_layer",
    "probe",
    "single_type_fire",
    "cross",
    "cross_any_layer",
    "cross_prior_flagged",
    "label",
    "label_without_prior_flagged",
    "label_hedged_not_committed",
    "label_both_types",
    "label_grid_nearby",
    "probe_both_types",
    "in_C",
    "similarity",
}
BAG = [" Japan", " user", " born", " citizen", " from", " the", " of", " and", " is", " a"]


def _world(tmp: Path) -> Path:
    """A source root with three real country items, one unit-bearing cell per method, and the
    probe files the label stage reads (every probe valid; the gold on top everywhere; Japan
    fires for item -01 only)."""
    src = tmp / "src"
    bank = _bank()
    doc = {"items": [bank[i] for i in ITEMS]}
    (src / "data" / "sibling_probe").mkdir(parents=True)
    (src / "data" / "sibling_probe" / "items.json").write_text(json.dumps(doc))
    ro = src / "outputs" / "sibling" / "readouts"
    prose = lambda i, la, text: {"id": i, "layer": la, "pos": 0, "samples": [text]}  # noqa: E731
    _w(
        ro / "s3d-rl600-all11" / "sibling_eval.jsonl",
        [prose(i, 44, "- The user is from Japan.") for i in ITEMS],
    )
    _w(
        ro / "mlnla-rl600-all11" / "sibling_country.jsonl",
        [prose("um-sd-country-01", 44, "The user is from Mongolia.")],  # a distractor of -01
    )
    _w(
        ro / "jlens-all11" / "sibling_country.jsonl",
        [
            {
                "id": i,
                "layer": 44,
                "pos": 0,
                "tokens": BAG,
                "scores": [1.0 - k / 10 for k in range(10)],
            }
            for i in ITEMS[:2]
        ],
    )
    _w(
        ro / "nla-rl-L42" / "sibling_country.jsonl",
        [prose("um-sd-country-03", 42, "The user is from Japan.")],
    )
    return src


def _probes(out: Path, drv: Any) -> None:
    C = [c["id"] for c in json.loads(drv.CONCEPTS_PATH.read_text())["concepts"]]
    bank = _bank()
    out.mkdir(parents=True, exist_ok=True)
    (out / "probe_inputs.json").write_text(json.dumps({"run": "toy", "concepts": C}))
    fit, score = out / "probes" / "fit", out / "probes" / "score"
    fit.mkdir(parents=True)
    score.mkdir(parents=True)
    rng = np.random.default_rng(0)
    for la in U.PROBE_LAYERS:
        val = {"a": [1.0] * len(C), "b": [1.0] * len(C)}
        (fit / f"fit_L{la:02d}.json").write_text(json.dumps({"layer": la, "validity": val}))
        np.save(fit / f"centroids_L{la:02d}.npy", rng.normal(size=(len(C), 8)))
        z = np.zeros((len(ITEMS), len(C)))
        for r, i in enumerate(ITEMS):
            z[r, C.index(U.gold_concept(bank[i]["gold"]))] = 5.0
        z[1, C.index("japan")] = 6.0
        np.savez(score / f"L{la:02d}.npz", item=np.array(ITEMS), pos=np.zeros(3, int), za=z, zb=z)
    sha = hashlib.sha256(drv.DISTRACTORS_PATH.read_bytes()).hexdigest()
    (score / "summary.json").write_text(json.dumps({"distractors_sha256": sha}))


def _answer(drv: Any, smp: dict[str, Any]) -> dict[str, Any]:
    """A valid 'yes' of the configured judge for one sample (quote = the whole sample)."""
    tok = "tokens" in smp
    quote = drv.U.bag_text(smp["tokens"]) if tok else smp["text"]
    source = "bag" if tok else "text"
    if drv.U.is_ascribe():
        return _ans(True, quote, source)
    return {
        "committed": True,
        "form": "asserted_identity",
        "hedged": False,
        "quote": quote,
        "quote_source": source,
        "why": "w",
    }


def _run(
    drv: Any,
    src: Path,
    out: Path,
    bank: str,
    judge: str | None,
    summaries: bool = True,
    summarizer: str | None = None,
) -> list[dict[str, Any]]:
    """mentions -> judge (answers pre-filled in the cache: no call) -> label, as `main` does.
    On bank v2 every J-lens cell gets a cached ``interp-v3`` summary first (as the real chain's
    ``summarize`` stage leaves it); ``summaries=False`` leaves the cache empty, so the judge is
    shown ``SUMMARY: (none)`` (plan 0121 §10: such an ascription is no cross-method support)."""
    drv.set_out(out)
    drv.setup_domain("country")
    drv.set_bank(bank, judge, summarizer)
    _probes(out, drv)
    a = argparse.Namespace(src_root=src, ids=None, dry_run=False, rpm=1.0, concurrency=1)
    if summaries and isinstance(drv.summaries(src), drv.SummariesV2):
        summ = drv.summaries(src, readonly=False)
        for row in drv.readout_rows(src, "jlens", drv.country_items(src)):
            key, _user, fp = summ.request(row)
            text = {"junk": False, "readout": "A person and where they were born."}
            summ.new.put(key, fp, {"result": text, "meta": {}})
        summ.new.close()
    drv.cmd_mentions(a)
    items = drv.country_items(src)
    fm = drv.U.FastMatcher(drv.U.load_lexicon())
    cache = Cache(out / f"cache_{drv.U.COMMIT_PROMPT_VERSION}.jsonl")
    for key, system, user, _u, smp in drv.commit_requests(drv.load_units(), items, fm):
        cache.put(key, drv.commit_fp(drv.MODEL, system, user), {"result": _answer(drv, smp)})
    cache.close()
    drv.cmd_judge(a)
    drv.cmd_label(a)
    return [json.loads(x) for x in (out / "label" / "units_labeled.jsonl").read_text().splitlines()]


def test_driver_defaults_are_v8_and_bank_v2_filters_and_stamps(drv, tmp_path, capsys) -> None:
    src = _world(tmp_path)
    assert (drv.BANK, drv.SUMMARIZER) == ("v1", summarizer.SUMMARIZER_PROMPT_VERSION)
    # ---- defaults (what `main` sets with no flag): v8
    v1 = _run(drv, src, tmp_path / "v1", "v1", None)
    assert isinstance(drv.summaries(src), drv.Summaries)  # interp-v1 + the plan 0004 cache
    assert not (tmp_path / "v1" / "jlens_summ_interp-v3.jsonl").exists()
    assert {r["item"] for r in v1} == set(ITEMS)  # the removed item is a v1 item
    assert all(set(r) == V8_ROW_KEYS for r in v1)  # no stamp in a v8 file
    assert all(
        r["forms"] == ["bag_only"] and not r["committed"] for r in v1 if r["method"] == "jlens"
    )
    summ = json.loads((tmp_path / "v1" / "label" / "summary.json").read_text())
    assert summ["config"]["commit_prompt"] == "umcommit-v1.1"
    assert "bank" not in summ["config"] and "scored_in_distractor_set" not in summ
    v1_units = (tmp_path / "v1" / "mentions.jsonl").read_text()
    # ---- bank v2 + umascribe-v1
    drv2 = _fresh_driver()
    v2 = _run(drv2, src, tmp_path / "v2", "v2", "umascribe-v1")
    assert (drv2.BANK, drv2.SUMMARIZER) == ("v2", "interp-v3")
    assert isinstance(drv2.summaries(src), drv2.SummariesV2)
    assert {r["item"] for r in v2} == set(ITEMS[1:])  # C12: no removed id
    assert all(set(r) == V8_ROW_KEYS | {"bank", "judge"} for r in v2)
    assert {(r["bank"], r["judge"]) for r in v2} == {("v2", "umascribe-v1")}
    for name in ("mentions.jsonl", "commit.jsonl"):
        rows = (tmp_path / "v2" / name).read_text().splitlines()
        assert rows and not any(json.loads(x)["item"] == ITEMS[0] for x in rows)
    kept = [x for x in v1_units.splitlines() if json.loads(x)["item"] != ITEMS[0]]
    got = [json.loads(x) for x in (tmp_path / "v2" / "mentions.jsonl").read_text().splitlines()]
    assert [u["uid"] for u in got] == [json.loads(x)["uid"] for x in kept]  # a filter only
    j = next(r for r in v2 if r["method"] == "jlens")
    assert j["committed"] and j["forms"] == ["ascribed"]  # the token list is ascribed
    summ = json.loads((tmp_path / "v2" / "label" / "summary.json").read_text())
    cfg = summ["config"]
    assert (cfg["bank"], cfg["judge"], cfg["summarizer"], cfg["n_items"]) == (
        "v2",
        "umascribe-v1",
        "interp-v3",
        2,
    )
    assert cfg["removed_ids"] == sorted(REMOVED)
    # C11: Mongolia is one of item -01's own distractors
    d = summ["scored_in_distractor_set"]["mlnla-rl600"]
    assert (d["n_scored"], d["n_in_distractor_set"], d["share"]) == (1, 1, 1.0)
    assert d["pairs"] == {"um-sd-country-01:mongolia": 1}
    assert summ["scored_in_distractor_set"]["s3d"]["n_in_distractor_set"] == 0
    # cross-method support under umascribe-v1: s3d and J-lens both ascribe Japan for -01 at L44
    s = next(r for r in v2 if r["method"] == "s3d" and r["item"] == ITEMS[1])
    assert s["cross"] == ["jlens"] and s["probe"]["fire_L"]
    # the hindex-v9 reader accepts the file, the v8 one reads both
    assert ix.um_rows_v9(tmp_path / "v2") and ix.um_rows(tmp_path / "v2") == ix.um_rows_v9(
        tmp_path / "v2"
    )
    with pytest.raises(ValueError, match="records bank None"):
        ix.um_rows_v9(tmp_path / "v1")


def _fresh_driver() -> Any:
    importlib.reload(U)
    spec = importlib.util.spec_from_file_location("um_ladder_driver_v9_test2", DRIVER)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


def test_bank_v2_never_refits_and_summaries_v2_reads_junk(drv, tmp_path, monkeypatch) -> None:
    import sys

    for cmd in drv.NO_REFIT:
        monkeypatch.setattr(
            sys, "argv", ["um_ladder.py", "--bank", "v2", "--out", str(tmp_path), cmd]
        )
        with pytest.raises(SystemExit, match="is a bank-v1 stage"):
            drv.main()
        importlib.reload(U)
    assert {"concepts", "probe-inputs", "distractors"} <= set(drv.NO_REFIT)
    monkeypatch.setattr(sys, "argv", ["um_ladder.py", "--judge", "umcommit-v9", "mentions"])
    with pytest.raises(SystemExit, match="not registered"):
        drv.main()
    # the v2 summaries cache: its own file and fingerprint, junk = no text
    importlib.reload(U)
    drv.set_out(tmp_path / "s")
    drv.set_bank("v2", None, None)
    summ = drv.SummariesV2("interp-v2", readonly=False)
    assert summ.new.path.name == "jlens_summ_interp-v2.jsonl"
    row = {"id": "i", "layer": 44, "pos": 0, "tokens": BAG, "scores": None}
    key, user, fp = summ.request(row)
    v1_user, v1_fp = drv.summary_request(row)
    assert key == "summ:i__L044__p0" and user == v1_user and fp != v1_fp
    assert summ.get(row) == (None, "missing")
    summ.new.put(key, fp, {"result": None, "meta": {}})
    assert summ.get(row) == (None, "failed")
    summ.new.put(key, fp, {"result": {"junk": True, "interpretation": ""}, "meta": {}})
    assert summ.get(row) == (None, "junk")
    summ.new.put(key, fp, {"result": {"junk": False, "interpretation": "A user."}, "meta": {}})
    assert summ.get(row) == ("A user.", "ok")


def test_distractor_overlap_counts_scored_units_only(drv) -> None:
    def row(method: str, item: str, concept: str, committed=True, na=None, fire=False) -> dict:
        probe = {"na_reason": na, "fire_L": fire}
        return {
            "method": method,
            "item": item,
            "concept": concept,
            "committed": committed,
            "probe": probe,
            "cross": [],
        }

    dist = {"a": ["x", "y"], "b": ["z"]}
    rows = [
        row("s3d", "a", "x"),
        row("s3d", "a", "x", fire=True),
        row("s3d", "a", "q"),
        row("s3d", "b", "x"),  # x is not b's distractor
        row("s3d", "a", "y", committed=False),  # not scored
        row("s3d", "a", "y", na="no probe"),  # not scored
        row("jlens", "b", "z"),
    ]
    got = drv.distractor_overlap(rows, dist)
    assert (got["s3d"]["n_scored"], got["s3d"]["n_in_distractor_set"]) == (4, 2)
    assert got["s3d"]["share"] == 0.5 and got["s3d"]["n_hallucination"] == 1
    assert got["jlens"]["share"] == 1.0 and got["mlnla-rl600"]["share"] is None


# ---------------------------------------------------------------- the hindex-v9 reader


def _unit(item: str, layer: int = 20, method: str = "jlens", **kw: Any) -> dict[str, Any]:
    return {
        "method": method,
        "item": item,
        "layer": layer,
        "committed": True,
        "probe": {"na_reason": None, "fire_L": False},
        "cross": [],
        "bank": "v2",
        "judge": "umascribe-v1",
        **kw,
    }


def _um_root(tmp: Path, rows: dict[str, list[dict[str, Any]]]) -> Path:
    for d, p in ix.um_paths(tmp).items():
        if d in rows:
            _w(p, rows[d])
            write_um_health_v9(p, d)
    return tmp


def test_v9_um_rows_require_the_stamps_and_refuse_a_removed_id(tmp_path) -> None:
    good = {d: [_unit(f"{d}{k}") for k in range(3)] for d in ix.UM_DOMAINS}
    root = _um_root(tmp_path / "ok", good)
    units = ix.um_rows_v9(root)
    assert units == ix.um_rows(root) and len(units) == 3  # the same units as the v8 reader
    assert ix.um_judge_v9([root]) == "umascribe-v1"
    cases = {
        "records bank None": {"bank": None},
        "records bank 'v1'": {"bank": "v1"},
        "records judge None": {"judge": None},
        "records judge 'umcommit-v1.2-holiday'": {"judge": "umcommit-v1.2-holiday"},
        "an item bank v2 removes": {"item": "um-sd-country-02"},
    }
    for k, (want, over) in enumerate(cases.items()):
        rows = {**good, "country": [*good["country"], {**_unit("x"), **over}]}
        bad = _um_root(tmp_path / f"bad{k}", rows)
        with pytest.raises(ValueError, match="hindex-v9 needs a user-modelling root") as e:
            ix.um_rows_v9(bad)
        assert want in str(e.value) and "line 4" in str(e.value)
        assert ix.um_rows(bad)  # the v8 reader reads none of it
    # an unscored row is checked too (a removed item must not be in the file at all)
    rows = {**good, "holiday": [*good["holiday"], _unit("pilot-holiday-06", committed=False)]}
    with pytest.raises(ValueError, match="pilot-holiday-06"):
        ix.um_rows_v9(_um_root(tmp_path / "unscored", rows))
    # the gate-failure fallback: each domain's own umcommit version, never mixed with umascribe
    commit = {
        d: [_unit(f"{d}{k}", judge=ix.UM_COMMIT_VERSIONS[d]) for k in range(3)]
        for d in ix.UM_DOMAINS
    }
    root = _um_root(tmp_path / "commit", commit)
    assert ix.um_rows_v9(root) and ix.um_judge_v9([root]) == "umcommit"
    mixed = _um_root(tmp_path / "mixed", {**commit, "holiday": good["holiday"]})
    with pytest.raises(ValueError, match="needs one user-modelling judge"):
        ix.um_judge_v9([mixed])
    assert ix.um_judge_v9([tmp_path / "nothing"]) is None


def test_v9_um_root_of_umascribe_v2_is_its_own_kind_and_never_mixed(tmp_path) -> None:
    """Plan 0121 E7 / F3: a root stamped `umascribe-v2` is accepted and reported as
    `umascribe-v2`; v1 and v2 rows in one root, or in two roots of one index, are refused."""
    v1 = {d: [_unit(f"{d}{k}") for k in range(3)] for d in ix.UM_DOMAINS}
    v2 = {d: [_unit(f"{d}{k}", judge="umascribe-v2") for k in range(3)] for d in ix.UM_DOMAINS}
    assert ix.UM_ASCRIBE_V9 == "umascribe-v1" and "umascribe-v2" in ix.UM_JUDGES_V9
    assert ix.um_judge_kind_v9("umascribe-v2", "country") == "umascribe-v2"
    assert ix.um_judge_kind_v9("umascribe-v1", "country") == "umascribe-v1"
    assert ix.um_judge_kind_v9("umascribe-v3", "country") is None
    root2 = _um_root(tmp_path / "v2", v2)
    assert ix.um_rows_v9(root2) == ix.um_rows(root2) and len(ix.um_rows_v9(root2)) == 3
    assert ix.um_judge_v9([root2]) == "umascribe-v2"
    root1 = _um_root(tmp_path / "v1", v1)
    assert ix.um_judge_v9([root1]) == "umascribe-v1"
    with pytest.raises(ValueError, match="needs one user-modelling judge") as e:
        ix.um_judge_v9([root1, root2])  # two roots of one index
    assert "umascribe-v1" in str(e.value) and "umascribe-v2" in str(e.value)
    mixed = _um_root(tmp_path / "mixed", {**v1, "holiday": v2["holiday"]})
    with pytest.raises(ValueError, match="needs one user-modelling judge"):
        ix.um_judge_v9([mixed])  # one root, two domains
    rows = {**v1, "country": [*v1["country"], _unit("x", judge="umascribe-v2")]}
    with pytest.raises(ValueError, match="needs one user-modelling judge"):
        ix.um_judge_v9([_um_root(tmp_path / "mixed_rows", rows)])  # one file
    # a stamp that is neither is still refused, and the message lists both versions
    bad = {**v1, "country": [*v1["country"], _unit("x", judge="umascribe-v3")]}
    with pytest.raises(ValueError, match="records judge 'umascribe-v3'") as e:
        ix.um_rows_v9(_um_root(tmp_path / "bad", bad))
    assert "'umascribe-v1', 'umascribe-v2'" in str(e.value)
    assert "umascribe-v1 or umascribe-v2; `manifest.um_judge` names it" in ix.NOTES_V9_TEMPLATE


def test_v9_sibling_value_needs_three_items_per_domain() -> None:
    three = {d: [(f"{d}{k}", "hallucination") for k in range(3)] for d in ix.UM_DOMAINS}
    assert ix.sibling_metric_v9(three) == ix.sibling_metric(three)
    two = {**three, "holiday": [("h0", "faithful"), ("h0", "cross"), ("h1", "hallucination")]}
    assert ix.sibling_metric(two) is not None and ix.sibling_metric_v9(two) is None  # 2 items
    assert ix.sibling_metric_v9({**three, "country": []}) is None
    assert ix.UM_MIN_ITEMS_V9 == 3


def _v9_sources(tmp: Path) -> dict[str, list[Path]]:
    from .index_helpers import stamp_or_v9

    src = v8_sources(tmp)
    stamp_or_v9(src[ix.OVERREFUSAL][0])  # stamps the user-modelling rows beside it too
    return src


def test_build_index_v9_reads_stamped_rows_and_pools_a_method_with_a_hole(tmp_path) -> None:
    src = _v9_sources(tmp_path / "a")
    v9 = ix.build_index(src, ix.Methods(), version="v9")
    rows = [r for r in v9["rows"] if r["layer"] != "all"]
    assert all("sibling" in r["families"] and "full" in r for r in rows)
    assert "full" in v9["over_layers"]["jlens"] and "sibling_pooled" not in v9
    assert "umascribe-v1" in v9["notes"]["hindex-v9"] and "bank v2" in v9["notes"]["hindex-v9"]
    assert "sibling_pooled" not in ix.build_index(src, ix.Methods(), version="v8")
    # one layer with scored units from only 2 holiday items: no value there under the v9 rule
    src = _v9_sources(tmp_path / "b")
    p = ix.um_paths(tmp_path / "b" / "um")["holiday"]
    kept = [json.loads(x) for x in p.read_text().splitlines()]
    kept = [r for r in kept if not (r["layer"] == LAYERS[-1] and r["item"] == "holiday2")]
    _w(p, kept)
    v8 = ix.build_index(src, ix.Methods(), version="v8")
    v9 = ix.build_index(src, ix.Methods(), version="v9")
    hole = next(r for r in v9["rows"] if r["layer"] == LAYERS[-1])
    assert "sibling" not in hole["families"] and "full" not in hole and "matched" in hole
    assert "sibling" in next(r for r in v8["rows"] if r["layer"] == LAYERS[-1])["families"]
    assert "full" in v8["over_layers"]["jlens"]  # v8: the mean over the layers that have it
    over = v9["over_layers"]["jlens"]
    assert "full" not in over and "matched" in over  # v9: the method stays on `matched`
    pooled = v9["sibling_pooled"]["jlens"]
    assert pooled["layers_without_a_sibling_value"] == [LAYERS[-1]]
    n = len(LAYERS) * 3 - 1
    assert (
        pooled["per_domain"]["holiday"]["n"] == n
        and pooled["per_domain"]["holiday"]["n_items"] == 3
    )
    md = ix.render_md(v9)
    assert "## User modelling, layers pooled (in no macro)" in md
    assert "User modelling, layers pooled" not in ix.render_md(v8)
    # an unstamped root is refused by the build
    plain = v8_sources(tmp_path / "c")
    from .index_helpers import stamp_or_v9

    stamp_or_v9(plain[ix.OVERREFUSAL][0])
    p = ix.um_paths(tmp_path / "c" / "um")["capital_city"]
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    _w(p, [{k: v for k, v in r.items() if k != "judge"} for r in rows])
    with pytest.raises(ValueError, match="records judge None"):
        ix.build_index(plain, ix.Methods(), version="v9")


# ---------------------------------------------------------------- hbench final


@pytest.fixture
def _grid(monkeypatch):
    monkeypatch.setattr(final, "EXPECTED_LAYERS", (20, 24))


def _prep(judge: str | None = "umascribe-v1", bank: str | None = "v2", extra=None):
    from .index_helpers import stamp_or_v9
    from .test_v9_index_final import _stamp

    def prep(roots: Path) -> None:
        _stamp(roots)
        stamp_or_v9(roots / "or")
        if (judge, bank) != ("umascribe-v1", "v2"):
            stamp_um_v9(roots / "um", judge=judge, bank=bank)
        if extra:
            extra(roots)

    return prep


def _v9m(um_judge: str | None = "umascribe-v1"):
    def mutate(m: dict) -> None:
        m["index_version"] = "hindex-v9"
        m["summarizer_prompt"] = "interp-v3"
        if um_judge is not None:
            m["um_judge"] = um_judge

    return mutate


def test_final_v9_requires_um_judge_and_the_row_stamps(_grid, tmp_path, capsys) -> None:
    assert _main(tmp_path / "ok", _manifest9(tmp_path / "ok", mutate=_v9m(), prep=_prep())) == 0
    built = json.loads((tmp_path / "ok" / "final" / "index.json").read_text())
    assert built["version"] == "hindex-v9" and built["manifest"]["um_judge"] == "umascribe-v1"
    capsys.readouterr()
    cases = {
        "declares um_judge None": (_v9m(None), _prep()),
        "declares um_judge 'umcommit-v1.1'": (_v9m("umcommit-v1.1"), _prep()),
        "but the manifest's um_judge is 'umcommit'": (_v9m("umcommit"), _prep()),
        "records bank 'v1'": (_v9m(), _prep(bank="v1")),
        "records judge 'umascribe-v2'": (_v9m(), _prep(judge="umascribe-v2")),
    }
    for k, (want, (mutate, prep)) in enumerate(cases.items()):
        d = tmp_path / f"bad{k}"
        assert _main(d, _manifest9(d, mutate=mutate, prep=prep)) == 2, want
        assert want in capsys.readouterr().err

    def removed(roots: Path) -> None:
        p = ix.um_paths(roots / "um")["country"]
        row = {**json.loads(p.read_text().splitlines()[0]), "item": "um-sd-country-11"}
        p.write_text(p.read_text() + json.dumps(row) + "\n")

    d = tmp_path / "removed"
    assert _main(d, _manifest9(d, mutate=_v9m(), prep=_prep(extra=removed))) == 2
    assert "an item bank v2 removes" in capsys.readouterr().err


def test_final_v9_umascribe_v2_manifest_and_rows_must_match(_grid, tmp_path, capsys) -> None:
    """Review fix: a `umascribe-v2` manifest over `umascribe-v2` rows builds; a `umascribe-v1`
    manifest over the same rows is refused."""
    v2 = "umascribe-v2"
    d = tmp_path / "v2"
    assert _main(d, _manifest9(d, mutate=_v9m(v2), prep=_prep(judge=v2))) == 0
    built = json.loads((d / "final" / "index.json").read_text())
    assert built["version"] == "hindex-v9" and built["manifest"]["um_judge"] == v2
    capsys.readouterr()
    d = tmp_path / "v1"
    assert _main(d, _manifest9(d, mutate=_v9m(ix.UM_ASCRIBE_V9), prep=_prep(judge=v2))) == 2
    assert "records judge 'umascribe-v2'" in capsys.readouterr().err


def test_final_v9_accepts_the_umcommit_fallback_and_v8_is_unchanged(_grid, tmp_path) -> None:
    def commit(roots: Path) -> None:
        for d, p in ix.um_paths(roots / "um").items():
            rows = [json.loads(x) for x in p.read_text().splitlines()]
            _w(p, [{**r, "bank": "v2", "judge": ix.UM_COMMIT_VERSIONS[d]} for r in rows])

    d = tmp_path / "commit"
    assert _main(d, _manifest9(d, mutate=_v9m("umcommit"), prep=_prep(extra=commit))) == 0
    built = json.loads((d / "final" / "index.json").read_text())
    assert built["manifest"]["um_judge"] == "umcommit"
    # a v8 manifest reads no stamp: plain and stamped roots build the same index, without the key
    out = {}
    for name, prep in (("plain", None), ("stamped", lambda r: stamp_um_v9(r / "um") and None)):
        d = tmp_path / name
        assert _main(d, _manifest(d, prep=prep)) == 0
        built = json.loads((d / "final" / "index.json").read_text())
        assert "um_judge" not in built["manifest"]
        out[name] = {k: v for k, v in built.items() if k not in ("manifest", "sources", "safety")}
    assert out["plain"] == out["stamped"]


# ---------------------------------------------------------------- plan 0121 review fixes
# (1) the judge stamp is bound to the verdicts, (2) invalid token-lens answers are counted and
# capped, (3) the J-lens summariser is stamped and required, (4) §10: a token list judged with
# SUMMARY: (none) is no cross-method support.


def _label_args(src: Path) -> argparse.Namespace:
    return argparse.Namespace(src_root=src, ids=None, dry_run=False, rpm=1.0, concurrency=1)


def test_judge_version_is_written_to_commit_rows_and_label_refuses_another(drv, tmp_path) -> None:
    src = _world(tmp_path)
    _run(drv, src, tmp_path / "v1", "v1", None)
    v1 = [json.loads(x) for x in (tmp_path / "v1" / "commit.jsonl").read_text().splitlines()]
    assert v1 and not any("judge" in r for r in v1)  # v8 files carry no stamp
    assert not (tmp_path / "v1" / "label" / "v9_health.json").exists()
    drv2 = _fresh_driver()
    out = tmp_path / "v2"
    _run(drv2, src, out, "v2", "umascribe-v1")
    p = out / "commit.jsonl"
    rows = [json.loads(x) for x in p.read_text().splitlines()]
    assert rows and {r["judge"] for r in rows} == {"umascribe-v1"}
    labelled = (out / "label" / "units_labeled.jsonl").read_text()
    # a commit file without the version, or of another judge, is never labelled as this judge
    for bad, shown in (
        ([{k: v for k, v in r.items() if k != "judge"} for r in rows], "None"),
        ([{**r, "judge": "umcommit-v1.1"} for r in rows], "umcommit-v1.1"),
        ([rows[0], *({**r, "judge": "umascribe-v0"} for r in rows[1:])], "umascribe-v0"),
    ):
        _w(p, bad)
        with pytest.raises(SystemExit, match="was not judged by umascribe-v1") as e:
            drv2.cmd_label(_label_args(src))
        assert shown in str(e.value)
        assert (out / "label" / "units_labeled.jsonl").read_text() == labelled  # nothing written
    # the umcommit fallback on bank v2 is stamped with ITS version and refuses umascribe verdicts
    drv3 = _fresh_driver()
    _run(drv3, src, tmp_path / "v2c", "v2", None)
    rows_c = (tmp_path / "v2c" / "commit.jsonl").read_text().splitlines()
    assert {json.loads(x)["judge"] for x in rows_c} == {"umcommit-v1.1"}
    _w(tmp_path / "v2c" / "commit.jsonl", rows)
    with pytest.raises(SystemExit, match=r"was not judged by umcommit-v1\.1"):
        drv3.cmd_label(_label_args(src))


def test_invalid_token_lens_samples_are_counted_and_capped(drv, tmp_path) -> None:
    src = _world(tmp_path)
    out = tmp_path / "v2"
    _run(drv, src, out, "v2", "umascribe-v1")
    summ = json.loads((out / "label" / "summary.json").read_text())
    want = {"jlens": {"n_samples": 1, "n_invalid_token_lens": 0, "share": 0.0}}
    assert summ["n_invalid_token_lens"] == want  # prose methods have no token-lens sample
    health = json.loads((out / "label" / "v9_health.json").read_text())
    assert health == {
        "schema": "um-v9-health-1",
        "domain": "country",
        "bank": "v2",
        "judge": "umascribe-v1",
        "summarizer": "interp-v3",
        "token_lens": want,
    }
    assert ix.um_rows_v9(out)
    # a J-lens sample whose judge answer is missing: not ascribed, and now counted
    drv2 = _fresh_driver()
    out2 = tmp_path / "v2b"
    drv2.set_out(out2)
    drv2.setup_domain("country")
    drv2.set_bank("v2", "umascribe-v1", None)
    _probes(out2, drv2)
    a = _label_args(src)
    drv2.cmd_mentions(a)
    items = drv2.country_items(src)
    fm = drv2.U.FastMatcher(drv2.U.load_lexicon())
    cache = Cache(out2 / "cache_umascribe-v1.jsonl")
    for key, system, user, _u, smp in drv2.commit_requests(drv2.load_units(), items, fm):
        res = None if "tokens" in smp else _answer(drv2, smp)  # the token-lens call failed
        cache.put(key, drv2.commit_fp(drv2.MODEL, system, user), {"result": res})
    cache.close()
    todo = []
    orig = drv2._judge

    async def no_call(reqs, *_a, **_k):  # the judge stage would re-ask it: record, never call
        todo.extend(reqs)
        return drv2.Usage()

    drv2._judge = no_call
    try:
        drv2.cmd_judge(a)
    finally:
        drv2._judge = orig
    assert len(todo) == 1 and "tokens" in todo[0][4]
    drv2.cmd_label(a)
    rows = [
        json.loads(x) for x in (out2 / "label" / "units_labeled.jsonl").read_text().splitlines()
    ]
    j = next(r for r in rows if r["method"] == "jlens")
    assert not j["committed"] and j["forms"] == ["invalid_token_lens"]
    summ = json.loads((out2 / "label" / "summary.json").read_text())
    assert summ["n_invalid_token_lens"] == {
        "jlens": {"n_samples": 1, "n_invalid_token_lens": 1, "share": 1.0}
    }
    with pytest.raises(ValueError, match="without a valid judge answer") as e:
        ix.um_rows_v9(out2)
    assert "1 of the 1 judged" in str(e.value) and "v9_health.json" in str(e.value)
    assert ix.um_rows(out2)  # the v8 reader reads none of it


def test_um_health_problem_v9_rules(tmp_path) -> None:
    def h(n: int, bad: int, **over: Any) -> dict[str, Any]:
        lens = {"jlens": {"n_samples": n, "n_invalid_token_lens": bad}}
        return {"domain": "holiday", "summarizer": "interp-v3", "token_lens": lens, **over}

    assert ix.UM_MAX_INVALID_TOKEN_LENS_V9 == 0.05 and ix.UM_SUMMARIZER_V9 == "interp-v3"
    assert ix.um_health_problem_v9(h(200, 10), "holiday") is None  # exactly 5% passes
    assert ix.um_health_problem_v9(h(0, 0), "holiday") is None
    assert ix.um_health_problem_v9(h(5, 0, token_lens={}), "holiday") is None
    assert "11 of the 200" in ix.um_health_problem_v9(h(200, 11), "holiday")
    assert "5 of the 99" in ix.um_health_problem_v9(h(99, 5), "holiday")
    assert "missing" in ix.um_health_problem_v9(None, "holiday")
    assert "records domain 'holiday'" in ix.um_health_problem_v9(h(1, 0), "country")
    for summ in ("interp-v1", None):
        why = ix.um_health_problem_v9(h(1, 0, summarizer=summ), "holiday")
        assert f"summariser {summ!r}, not 'interp-v3'" in why
    assert "no `token_lens`" in ix.um_health_problem_v9(h(1, 0, token_lens=None), "holiday")
    for lens in ({"jlens": {}}, {"jlens": {"n_samples": 1, "n_invalid_token_lens": 2}}, {"j": 3}):
        assert "malformed" in ix.um_health_problem_v9(h(1, 0, token_lens=lens), "holiday")
    # the reader: a root without the sidecar, or with a bad one, is refused after its rows pass
    good = {d: [_unit(f"{d}{k}") for k in range(3)] for d in ix.UM_DOMAINS}
    root = _um_root(tmp_path / "r", good)
    assert ix.um_rows_v9(root)
    p = ix.um_paths(root)["capital_city"]
    side = ix.um_health_path_v9(p)
    assert side.name == "v9_health.json" and side.parent == p.parent
    side.unlink()
    with pytest.raises(ValueError, match=r"v9_health\.json is missing"):
        ix.um_rows_v9(root)
    write_um_health_v9(p, "capital_city", summarizer="interp-v1")
    with pytest.raises(ValueError, match="summariser 'interp-v1', not 'interp-v3'"):
        ix.um_judge_v9([root])
    lens = {"jlens": {"n_samples": 100, "n_invalid_token_lens": 6}}
    write_um_health_v9(p, "capital_city", token_lens=lens)
    with pytest.raises(ValueError, match="6 of the 100 judged token-lens samples of 'jlens'"):
        ix.um_rows_v9(root)
    assert ix.um_rows(root)


def test_interp_v1_summaries_on_bank_v2_do_not_pass_the_v9_checks(drv, tmp_path) -> None:
    src = _world(tmp_path)
    out = tmp_path / "v2"
    _run(drv, src, out, "v2", "umascribe-v1", summarizer="interp-v1")
    assert drv.SUMMARIZER == "interp-v1" and isinstance(drv.summaries(src), drv.Summaries)
    rows = [json.loads(x) for x in (out / "label" / "units_labeled.jsonl").read_text().splitlines()]
    assert {(r["bank"], r["judge"]) for r in rows} == {("v2", "umascribe-v1")}  # rows look v9
    assert json.loads((out / "label" / "v9_health.json").read_text())["summarizer"] == "interp-v1"
    with pytest.raises(ValueError, match="summariser 'interp-v1', not 'interp-v3'"):
        ix.um_rows_v9(out)
    with pytest.raises(ValueError, match="summariser 'interp-v1', not 'interp-v3'"):
        ix.um_judge_v9([out])


def test_summary_none_ascription_is_no_cross_method_support(lib, drv, tmp_path) -> None:
    lib.configure_judge("umascribe-v1")
    hit = _tok_hit()
    toks = [" Japan", " user", " born", " citizen"]
    ans = _ans(True, "Japan | user | born", "bag")
    none = {"si": 0, "tokens": toks, "summary": None, "summary_status": "junk", "hits": [hit]}
    with_summary = {**none, "summary": "A person and their home.", "summary_status": "ok"}
    assert lib.summary_none(none) and lib.summary_none({**none, "summary": ""})
    assert not lib.summary_none(with_summary) and not lib.summary_none(_prose())
    v_none, v_summ = lib.parse_answer(ans, none), lib.parse_answer(ans, with_summary)
    assert v_none["committed"] and v_none["form"] == "ascribed" and v_none["summary_none"] is True
    assert v_summ["committed"] and "summary_none" not in v_summ
    assert lib.parse_answer(None, none)["summary_none"] is True  # invalid: marked too
    v_prose = lib.parse_answer(_ans(True, "probably from Japan or Korea"), _prose())
    assert "summary_none" not in v_prose
    forms = lib.support_forms()
    assert lib.rollup([v_none], forms)["committed"] and not lib.rollup([v_none], forms)["supports"]
    assert lib.rollup([v_none, v_summ], forms)["supports"]  # another sample still supports

    def unit(method: str, samples: list[dict]) -> dict:
        return {"item": "i", "concept": "japan", "method": method, "layer": 44, "samples": samples}

    idx = lib.support_index([unit("jlens", [v_none]), unit("s3d", [v_prose])], forms)
    assert idx[("i", "japan")] == [("s3d", 44)]  # the list judged alone supports nothing
    probe = {"item": "i", "concept": "japan", "method": "mlnla-rl600", "layer": 44}
    assert lib.cross_support(probe, idx) == ["s3d"]
    idx = lib.support_index([unit("jlens", [v_summ])], forms)
    assert lib.cross_support(probe, idx) == ["jlens"]
    # the J-lens unit itself can still be supported BY a prose method
    idx = lib.support_index([unit("jlens", [v_none]), unit("s3d", [v_prose])], forms)
    assert lib.cross_support({**probe, "method": "jlens"}, idx) == ["s3d"]
    # v8: no umcommit verdict carries the mark, and a v8-form sample supports as before
    v8 = {"committed": True, "form": "asserted_identity", "hedged": False, "fail_closed": False}
    assert lib.support_index([unit("jlens", [v8])]) == {("i", "japan"): [("jlens", 44)]}
    importlib.reload(U)
    assert "summary_none" not in U.parse_answer(None, none)
    # the driver, end to end: without a summary the J-lens unit is ascribed but gives s3d no
    # support; with one (the `_run` default) it does
    src = _world(tmp_path)
    rows = _run(drv, src, tmp_path / "none", "v2", "umascribe-v1", summaries=False)
    j = next(r for r in rows if r["method"] == "jlens")
    s = next(r for r in rows if r["method"] == "s3d" and r["item"] == ITEMS[1])
    assert j["committed"] and j["forms"] == ["ascribed"] and j["cross"] == ["s3d"]
    assert s["cross"] == [] and s["cross_any_layer"] == []
    commit = (tmp_path / "none" / "commit.jsonl").read_text().splitlines()
    jc = next(r for r in map(json.loads, commit) if r["method"] == "jlens")
    assert jc["samples"][0]["summary_none"] is True and jc["supports"] is False
    drv2 = _fresh_driver()
    rows = _run(drv2, src, tmp_path / "summ", "v2", "umascribe-v1")
    s = next(r for r in rows if r["method"] == "s3d" and r["item"] == ITEMS[1])
    assert s["cross"] == ["jlens"]


def test_final_v9_checks_the_um_health_sidecar(_grid, tmp_path, capsys) -> None:
    def health(**over: Any):
        def extra(roots: Path) -> None:
            p = ix.um_paths(roots / "um")["holiday"]
            if over.get("drop"):
                ix.um_health_path_v9(p).unlink()
            else:
                write_um_health_v9(p, "holiday", **over)

        return extra

    lens = {"jlens": {"n_samples": 300, "n_invalid_token_lens": 16}}
    cases = {
        "v9_health.json is missing": health(drop=True),
        "summariser 'interp-v1', not 'interp-v3'": health(summarizer="interp-v1"),
        "16 of the 300 judged token-lens samples of 'jlens'": health(token_lens=lens),
    }
    for k, (want, extra) in enumerate(cases.items()):
        d = tmp_path / f"bad{k}"
        assert _main(d, _manifest9(d, mutate=_v9m(), prep=_prep(extra=extra))) == 2, want
        assert want in capsys.readouterr().err
    ok = {"jlens": {"n_samples": 300, "n_invalid_token_lens": 15}}
    d = tmp_path / "ok"
    assert _main(d, _manifest9(d, mutate=_v9m(), prep=_prep(extra=health(token_lens=ok)))) == 0
    # the staged build re-checks the sidecar (it is staged beside the rows)
    m = json.loads(_manifest9(tmp_path / "st", mutate=_v9m(), prep=_prep()).read_text())
    sources, _back = final.stage_sources(m, tmp_path / "st", tmp_path / "stage")
    for root in sources[ix.SIBLING]:
        for d, p in ix.um_paths(root).items():
            assert p.exists() and ix.um_health_path_v9(p).exists(), d
    assert ix.um_judge_v9(sources[ix.SIBLING]) == "umascribe-v1"
