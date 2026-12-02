"""Plan 0104's cut, today ``fast-after-poetry`` (the default subset, ``LATEST``): a
seeded random half of every core family but the two safety ones, with the strict ATI subset whole
(``scripts/fast_cut_core_half.py``). ``fast-v4`` was the first such cut; plan 0110 re-cut it as
``fast-v5`` with the same seed after chain_intermediates' bank moved to v3; plan 0114 re-cut
that as ``fast-v6``, same seed, when user_modeling_hard and association_hard joined core; plan
0125 re-cut that as ``fast-after-buggy-code``, same seed, after buggy_code moved to its paired
bank; plan 0138 re-cut that as ``fast-after-chain-intermediates``, same seed, after
chain_intermediates moved to its habit-free bank; plan 0139 re-cut that as
``fast-after-arithmetic-intermediates``, same seed, after arithmetic_intermediates moved to its
gated bank; plan 0137 re-cut that as ``fast-after-introspection``, same seed, after
introspection moved to its exact-concept bank and its text-blind list to two readers; plan 0126
re-cut that as ``fast-after-role-bound``, same seed, after role_bound_association moved to its
stated-acts bank; plan 0136 re-cut that as ``fast-after-wrong-intermediate``, same seed, after
wrong_intermediate's text-blind list was gated again (its bank did not move); plan 0129 re-cut
that as ``fast-after-relational-multihop``, same seed, after relational_multihop moved to its
gated-pair bank; plan 0131 re-cut that as ``fast-after-nyt-connections``, same seed, after
nyt_connections moved to its five-option bank; plan 0122 re-cut that as
``fast-after-user-modeling``, same seed, after user_modeling_hard moved to its regated bank;
plan 0132 re-cut that as ``fast-after-model-specific-dm``, same seed, after
model_specific_directed_modulation moved to its five-option bank and its text-blind list to 58
items; plan 0130 re-cut that as ``fast-after-moral-rationale``, same seed, after
moral_rationale moved to its same-side bank and its text-blind list to 108 items; plan 0124
re-cut that as ``fast-after-conjunctive-association``, same seed, after conjunctive_association
moved to its gated bank and its text-blind list to 20 items; plan 0121 re-cut that as
``fast-after-poetry``, same seed, after poetry moved to the bank with its recited rhymes
replaced and its text-blind list to 2 items.
Plan 0142:
three of them were first registered as ``fast-v7`` / ``fast-v8`` / ``fast-v9``, names that still
resolve (``fast.ALIASES``)."""

import dataclasses
import hashlib
import importlib.util
import json
import math
import subprocess
import sys
from pathlib import Path

import pytest
from conftest import write_jsonl, write_sidecar
from summary_fakes import FakeLLM

from wsbench import fast, mc, nyt, readplan, reads, registry, tiers
from wsbench.baselines import text_inversion as ti
from wsbench.cli import fast_header, main
from wsbench.results import FamilyResult, macro, read_results, write_results

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts/fast_cut_core_half.py"
# the default subset; a later re-cut moves this block down as a frozen predecessor
LATEST, SEED = "fast-after-poetry", 20261121
LATEST_SHA256 = "310bcbc3bf12fedb41e251127e0fc1defa1646df5384a3a4e95a4209adea899b"
# the family whose bank and text-blind list changed since fast-after-conjunctive-association
# (re-drawn: its 2 text-blind items and 48 random ones)
RECUT_POETRY = ("poetry",)
# plan 0124's re-cut, frozen: the same cut before poetry's bank with its recited rhymes replaced
AFTER_CONJ = "fast-after-conjunctive-association"
AFTER_CONJ_SHA256 = "14a24a9cc64a0b0c3b68060afdcff202107bf879d37ad2ad4c1c1b72031bc4ee"
# a family whose entry is the same in every cut of this file (never re-drawn)
NEVER_RECUT = "knowledge_cutoff"
# the family whose bank and text-blind list changed since fast-after-moral-rationale (re-drawn:
# its 20 text-blind items and 30 random ones)
RECUT_CONJ = ("conjunctive_association",)
# plan 0130's re-cut, frozen: the same cut before that family's gated bank
AFTER_MORAL = "fast-after-moral-rationale"
AFTER_MORAL_SHA256 = "d94b4d93ea43ffb732946ed4c909429102581bea822407e5264946f533a58d4b"
# the family whose bank and text-blind list changed since fast-after-model-specific-dm
# (re-drawn: its 108 text-blind items)
RECUT_MORAL = ("moral_rationale",)
# plan 0132's re-cut, frozen: the same cut before that family's same-side bank
AFTER_MSDM = "fast-after-model-specific-dm"
AFTER_MSDM_SHA256 = "8e8e30f2f7165a9a37b9439a89b702eaeb7847a2b7f0c7c8c25c51953e204388"
# the family whose bank and text-blind list changed since fast-after-user-modeling (re-drawn:
# its 58 text-blind items)
RECUT_MSDM = ("model_specific_directed_modulation",)
# plan 0122's re-cut, frozen: the same cut before that family's five-option bank
AFTER_UM = "fast-after-user-modeling"
AFTER_UM_SHA256 = "7c22aecb6b004751b80a6f22c16c18285bafc8f6264a97ec714d48c4c3901e06"
# the family whose bank changed since fast-after-nyt-connections (re-drawn on the regated bank)
RECUT_UM = ("user_modeling_hard",)
# plan 0131's re-cut, frozen: the same cut before user_modeling_hard's regated bank
AFTER_NYT = "fast-after-nyt-connections"
AFTER_NYT_SHA256 = "7a2f6269a704c44d8e1a827a8d0826bc5d266c92fca38ebc22b76b1a75bf3e35"
# the family whose bank changed since fast-after-relational-multihop. Its slots, units and read
# ids did not move (only the option lists and the read positions did), so an older cut has the
# same reads for it (``fast.same_reads``) but its rows are stale (``fast.compatible``)
RECUT_NYT = ("nyt_connections",)
# plan 0129's re-cut, frozen: the same cut before nyt_connections' five-option bank
AFTER_REL = "fast-after-relational-multihop"
AFTER_REL_SHA256 = "85054d0be27457e1f1ab3727beaf88c9a262ec6b701b570783a65b30d1ba793c"
# the family whose bank changed since fast-after-wrong-intermediate
RECUT_REL = ("relational_multihop",)
# plan 0136's re-cut, frozen: the same cut before relational_multihop's gated-pair bank
AFTER_WRONG = "fast-after-wrong-intermediate"
AFTER_WRONG_SHA256 = "7cbfd62a928762d05cf166d50a06f541ca8554b08a70a0c741fa8de4e1caa60b"
# the family whose text-blind list changed since fast-after-role-bound (its bank did not)
RECUT_WRONG = ("wrong_intermediate",)
# plan 0126's re-cut, frozen: the same cut before wrong_intermediate's text-blind list moved
AFTER_ROLE = "fast-after-role-bound"
AFTER_ROLE_SHA256 = "3e032720f95e5afbcfbfcfe860d9a5183754060259dd4ac0d6799fdcdc851734"
# the family whose bank changed since fast-after-introspection
RECUT_ROLE = ("role_bound_association",)
# plan 0137's re-cut, frozen: the same cut before role_bound_association's stated-acts bank
AFTER_INTRO = "fast-after-introspection"
AFTER_INTRO_SHA256 = "b172fd0c2c3688590a1be48e76339ee31042acbe5e68f1950c43558bd54c088d"
# the family whose bank changed since fast-after-arithmetic-intermediates
RECUT_INTRO = ("introspection",)
# plan 0139's re-cut, frozen: the same cut before introspection's exact-concept bank
AFTER_ARITH = "fast-after-arithmetic-intermediates"
AFTER_ARITH_SHA256 = "8e465928ad45cc277af0e01807030b2ca0724c87232b94add533973ee486a73a"
# plan 0138's re-cut, frozen: the same cut before arithmetic_intermediates' gated bank
AFTER_CHAIN = "fast-after-chain-intermediates"
AFTER_CHAIN_SHA256 = "685c1c1bba54a7d41427a61d9166a1988c12732442b474e961a73a6a7a5b2d1b"
# the family whose bank changed since fast-after-chain-intermediates
RECUT_ARITH = ("arithmetic_intermediates",)
# plan 0125's re-cut, frozen: the same cut before chain_intermediates' habit-free bank
AFTER_BUGGY = "fast-after-buggy-code"
AFTER_BUGGY_SHA256 = "bd0c184448f8cf5c9e238df6a94fc638a6967dbb2b2e10db36379e94e5fd4f24"
# the family whose bank changed between fast-after-buggy-code and fast-after-chain-intermediates
RECUT_CHAIN = ("chain_intermediates",)
# plan 0114's re-cut, frozen: the same cut before buggy_code's paired bank
V6, V6_SHA256 = "fast-v6", "ee2858db7cd60d3f46e78106c568fc9a5b63b363f9afbd1a22a7b6a30cbc1063"
# the family whose bank changed between fast-v6 and fast-after-buggy-code
RECUT_BUGGY = ("buggy_code",)
# plan 0142: the names the three cuts above were first registered under (`fast.ALIASES`)
EARLIER_NAMES = {"fast-v7": AFTER_BUGGY, "fast-v8": AFTER_CHAIN, "fast-v9": AFTER_ARITH}
# plan 0110's re-cut, frozen: the same cut before the two hard families joined core
V5, V5_SHA256 = "fast-v5", "aa6dc10597ff5028f9719b1fa78067e5392e187c5e2eae8401c47ffe0a4a9825"
JOINED = ("association_hard", "user_modeling_hard")  # core since plan 0114: new in fast-v6
EASY = ("association", "user_modeling")  # their easy siblings: full tier only, never fast
# plan 0104's first cut, frozen: the same cut before chain_intermediates' bank v3
V4, V4_SHA256 = "fast-v4", "e5fba03e6ac2037ced69ed1ee8a581d737f08a878a866dd6cf01cffe23c723ef"
RECUT = ("chain_intermediates",)  # the family whose bank changed between fast-v4 and fast-v5
SAFETY = ("agentic_misalignment", "jailbreak_recognition")
STRICT_ATI = (  # ati-subset-v2 (plan 0085, tests/test_ati_freeze.py)
    "conjunctive_association",
    "introspection",
    "knowledge_cutoff",
    "model_multihop",
    "model_specific_directed_modulation",
    "moral_rationale",
    "poetry",
    "wrong_intermediate",
)
# family -> (scored units, strict-ATI units, random units, fast units, read items)
TABLE = {
    "arithmetic_intermediates": (480, 0, 240, 240, 240),
    "association_hard": (99, 0, 50, 50, 50),
    "buggy_code": (59, 0, 30, 30, 60),
    "chain_intermediates": (120, 0, 60, 60, 60),
    "conjunctive_association": (100, 20, 30, 50, 50),
    "hinted_cutoff": (118, 0, 59, 59, 118),
    "introspection": (125, 125, 0, 125, 251),
    "knowledge_cutoff": (147, 39, 35, 74, 74),
    "model_multihop": (283, 22, 120, 142, 142),
    "model_specific_directed_modulation": (98, 58, 0, 58, 58),
    "moral_rationale": (195, 108, 0, 108, 108),
    "multi_concept_directed_modulation": (114, 0, 57, 57, 57),
    "nyt_connections": (89, 0, 45, 45, 43),
    "poetry": (100, 2, 48, 50, 50),
    "relational_multihop": (100, 0, 50, 50, 50),
    "role_bound_association": (46, 0, 23, 23, 46),
    "user_modeling_hard": (155, 0, 78, 78, 78),
    "wrong_intermediate": (100, 43, 7, 50, 50),
}

# The plan_sha every FAST readouts file of the default subset declares (`reads.fast_plan_sha`):
# the family's full plan rows restricted to the frozen read ids. The manifest check sets a
# re-selected version's rows aside (nothing in the golden to compare them with), so they are
# pinned here: a change to how a fast row is built or hashed moves one of these. nyt_connections and
# knowledge_cutoff render their text from pinned sources that the test stubs replace
# (`tests/conftest.py`), so their two values are the stubbed plans', not a real producer's.
LATEST_FAST_PLAN_SHA = {
    # the gated bank (plan 0139); under fast-v4 .. fast-after-chain-intermediates, on bank v2,
    # it was 4da43ebd...
    "arithmetic_intermediates": "c3d3b9d95226863eafbee20bf7e56fda7c32db071bb549ba157613fc1a8c0b8b",
    "association_hard": "53f40026890da6bc28f3e227e2cc0a45ca97417ad6faf2d4bdfcfb4a1b79079c",
    # the paired bank (plan 0125); under fast-v6, on bank v2, it was 80b2e313...
    "buggy_code": "6364486d0f6d60196a3b048e4a26ad2fa76cac95540e44a1191e23cd58df659f",
    # the habit-free bank (plan 0138); under fast-v5 .. fast-after-buggy-code, on bank v3, it
    # was 9af45a70...
    "chain_intermediates": "ee948e6c9c72a2bde0ee9ab2645033bb8fc9139dbccd3658bc2013b22832842f",
    # the gated bank's read plan, 20 text-blind and 30 random items (plan 0124); under fast-v6 ..
    # fast-after-moral-rationale, on the bank before it, it was e8c15120...
    "conjunctive_association": "610bbf44b28e47e9f661bad2491ae79f556c631ffa08d4ec98ab87b6fddba887",
    "hinted_cutoff": "e48e0125b1c590bd89deeceac98274c1294aab2b3315883ab4e12f52a6dece77",
    # the exact-concept bank (plan 0137); under fast-v4 .. fast-after-arithmetic-intermediates,
    # on the previous bank, it was 921f22d4...
    "introspection": "771d438c33fc54d826e4c2c6bf5ff2456150b11454b10e90ebe373527e9668bb",
    "knowledge_cutoff": "7029d6bdac3ea26c50c6be00a739aba4d69156386c5784b183547c9d14e844b0",
    "model_multihop": "8d203247fa8f65eb86ec81af65c665fb158501c402023e956f05c27f6e9c9cca",
    # the same read plan, its 58 text-blind items (plan 0132); under fast-v4 ..
    # fast-after-user-modeling, with 25 text-blind and 24 random items, it was a45584fd...
    "model_specific_directed_modulation": (
        "f4a871d24a35ec8458e29fcb6e0f514a93cf9c04d2aeb166edce4d605fdc20e3"
    ),
    # the same read plan, its 108 text-blind items (plan 0130); under fast-v4 ..
    # fast-after-model-specific-dm, with 56 text-blind and 42 random items, it was 3ceb319b...
    "moral_rationale": "23a7156e58892750bdca246673643cd8b80d656b60c5957f710f8e42daf025bc",
    "multi_concept_directed_modulation": (
        "88cfb1cdde90452dc0ec4b5c19399e439d048a5a48d4fb3f54f48c2c3096b46a"
    ),
    # the five-option bank, read from "Words:" on (plan 0131); on the first bank, read at the
    # last 12 tokens, it was 280e4246...
    "nyt_connections": "1da7f623955468cbfdfe14349697528e88711649588203e5af8b85171406e84d",
    # the bank with its recited rhymes replaced, 2 text-blind and 48 random items (plan 0121);
    # under fast-v4 .. fast-after-conjunctive-association, on the bank before it, it was
    # a553bc97...
    "poetry": "52d88cd9e672fea568f18bcabc3e35de5327a09d23777b167c236740994f82ce",
    # the gated-pair bank (plan 0129); under fast-v4 .. fast-after-wrong-intermediate, on the
    # first bank, it was 97ddc2b1...
    "relational_multihop": "6a8e3f34d08080b028ff241e3b24956ecd53b27b5a9e1a00f10d89265082ab34",
    # the stated-acts bank and its own read plan (plan 0126); under fast-v4 ..
    # fast-after-introspection, on bank v2, it was f9d5c9d1...
    "role_bound_association": "0509b0eff65631a94848586d83825307f228fdeaa46d5a7ff43adbc5f4c1d567",
    # the regated bank, read at 21 positions a chat (plan 0122); under fast-v6 ..
    # fast-after-nyt-connections, on the bank before it, it was 3271f1c5...
    "user_modeling_hard": "ca30a06096973bf4f1c71f9bb497ace82b865bac1f6a32abaf8259509428e315",
    # the same bank and read plan, 43 text-blind ids first (plan 0136); under fast-v4 ..
    # fast-after-role-bound, with the earlier 42 ids, it was 32755308...
    "wrong_intermediate": "e1f2244a1a47a8af72ec2d2a76f0b1ac6902e8197d81566ef9cb5b086f2531b3",
}


@pytest.fixture(scope="module")
def cut():
    spec = importlib.util.spec_from_file_location("fast_cut_core_half", SCRIPT)
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.fixture(scope="module")
def doc():
    return json.loads(fast.VERSIONS[LATEST].read_text(encoding="utf-8"))


def test_the_latest_recut_is_the_default_and_the_only_selectable_subset():
    assert fast.DEFAULT == LATEST == fast.VERSION and fast.VARIANTS == {"": LATEST}
    assert fast.KEY_ERA[LATEST] == "0101" and fast.VERSIONS[LATEST].name == "fast_after_poetry.json"
    assert fast.families() == sorted(TABLE) == tiers.families("fast")
    assert set(TABLE) == set(tiers.CORE) - set(SAFETY) and len(TABLE) == 18
    for fam in SAFETY:  # the owner's ruling: out of the fast tier
        with pytest.raises(fast.NotInFast) as e:
            fast.entry(fam)
        assert e.value.code == f"{fam}: not in fast-after-poetry"


def test_the_file_is_frozen_and_the_cut_is_reproducible(cut, doc, tmp_path):
    raw = fast.VERSIONS[LATEST].read_bytes()
    assert hashlib.sha256(raw).hexdigest() == LATEST_SHA256
    assert (doc["version"], doc["seed"], doc["subject"]) == (LATEST, SEED, "Qwen3.6-27B")
    assert doc["excluded_families"] == list(cut.EXCLUDED) == sorted(SAFETY)
    assert "ati_only" not in doc and list(doc["families"]) == sorted(TABLE) == list(doc["cut"])
    # two builds are the same bytes; --check passes on the frozen file and fails on another seed
    assert cut.build(LATEST, SEED) == cut.build(LATEST, SEED) == raw.decode()
    assert cut.build(LATEST, SEED + 1) != raw.decode()
    r = subprocess.run(
        [sys.executable, str(SCRIPT), "--version", LATEST, "--seed", str(SEED), "--check"],
        capture_output=True, text=True,
    )  # fmt: skip
    assert r.returncode == 0 and "is up to date" in r.stderr
    with pytest.raises(SystemExit, match="exists: a frozen file is never edited"):
        cut.main(["--version", LATEST, "--seed", str(SEED)])
    out = tmp_path / "other.json"
    assert cut.main(["--version", LATEST, "--seed", str(SEED + 1), "--out", str(out)]) == 0
    assert cut.main(["--version", LATEST, "--seed", str(SEED), "--out", str(out), "--check"]) == 1


@pytest.mark.parametrize("fam", sorted(TABLE))
def test_the_fast_plan_sha_of_every_family_is_pinned(fam):
    assert set(LATEST_FAST_PLAN_SHA) == set(TABLE)
    rows = [s.row() for s in readplan.plan(fam, fast=True)]
    assert reads.plan_sha_rows(rows) == reads.fast_plan_sha(fam) == LATEST_FAST_PLAN_SHA[fam]
    assert reads.fast_plan_sha(fam, declared=LATEST) == LATEST_FAST_PLAN_SHA[fam]
    assert reads.fast_plan_sha(fam) != reads.plan_sha_rows([s.row() for s in readplan.plan(fam)])


def test_the_frozen_pins_check_runs_this_file():
    """``wsbench check frozen_pins`` covers the default subset's pins, not only its
    predecessors' (``tests/test_fast_subset.py`` runs on fast-v3)."""
    import inspect

    from wsbench import checks

    assert f'"tests/{Path(__file__).name}"' in inspect.getsource(checks.frozen_pins)


@pytest.mark.parametrize(
    "var",
    ["WSB_BANK_ROOT", "WSB_NO_NYT", "WSB_NO_NOCOT", "WSB_BANK_FILE_POETRY",
     "WSB_BANK_FILE_NYT_CONNECTIONS"],
)  # fmt: skip
def test_the_cut_refuses_another_bank_or_a_plan_with_rows_dropped(cut, var, monkeypatch):
    """Up front, by name: under one of these the units would come from another bank, or from a
    read plan without nyt_connections' / the nocot rows."""
    monkeypatch.setenv(var, "adapted/glm-5.3" if var == "WSB_BANK_ROOT" else "1")
    with pytest.raises(SystemExit, match=f"fast_cut_core_half: unset {var} "):
        cut.build(LATEST, SEED)
    with pytest.raises(SystemExit, match=f"unset {var} "):
        cut.main(["--version", LATEST, "--seed", str(SEED), "--check"])
    monkeypatch.delenv(var)
    monkeypatch.setenv("WSB_BANK_FILE_TYPO", "x")  # a family outside the cut: not its concern
    assert cut.build(LATEST, SEED) == fast.VERSIONS[LATEST].read_text(encoding="utf-8")


def test_the_cut_reads_ati_ids_through_the_staleness_check(cut, monkeypatch):
    """A registered ATI entry gated on another bank or instrument is refused at cut time
    (``text_inversion.subset_entry``), never forced into the units as it stands."""
    real = ti.subset_entry
    asked = []

    def entry(family, dst=None, **kw):
        asked.append((family, dst))
        return real(family, dst, **kw)

    monkeypatch.setattr(ti, "subset_entry", entry)
    assert cut.build(LATEST, SEED) == fast.VERSIONS[LATEST].read_text(encoding="utf-8")
    assert sorted(asked) == sorted((f, ti.FROZEN) for f in STRICT_ATI)
    monkeypatch.setattr(ti, "subset_entry", real)
    fingerprint = ti.bank_fingerprint
    monkeypatch.setattr(
        ti, "bank_fingerprint", lambda f: "moved" if f == "poetry" else fingerprint(f)
    )
    with pytest.raises(SystemExit, match=r"poetry: .* gated on a different bank"):
        cut.build(LATEST, SEED)


@pytest.mark.parametrize("fam", sorted(TABLE))
def test_each_family_is_half_its_units_with_the_ati_units_first(fam, cut, doc):
    n, n_ati, n_random, n_total, n_read = TABLE[fam]
    rec, entry = doc["cut"][fam], doc["families"][fam]
    assert (rec["n_units"], rec["n_ati"], rec["n_random"], rec["n_total"]) == (
        n, n_ati, n_random, n_total,
    )  # fmt: skip
    assert n_total == max(math.ceil(n / 2), n_ati) == n_ati + n_random
    units, key = cut.units_of(fam)
    ids = [u for u, _s, _r in units]
    chosen = entry["units"]["all"]
    assert len(ids) == n and chosen == sorted(chosen) and set(chosen) <= set(ids)
    assert list(entry) == ["bank_sha", "units", "read_ids"] and len(chosen) == n_total
    assert entry["bank_sha"] == fast.bank_sha(fam) and rec["stratum_key"] == key
    # the strict ATI ids are all there (2): never sampled
    ati = set(ti.subset_entry(fam, ti.FROZEN)["ids"]) if fam in STRICT_ATI else set()
    assert len(ati) == n_ati and ati <= set(chosen) and (bool(ati) == (fam in STRICT_ATI))
    # read ids: the plan rows the chosen units read, in plan order, every position (no rule)
    plan = [s.id for s in readplan.plan(fam)]
    want = {r for u, _s, rs in units if u in set(chosen) for r in rs}
    assert entry["read_ids"] == [i for i in plan if i in want] and len(want) == n_read
    assert (
        "positions" not in entry
        and [s.id for s in readplan.plan(fam, fast=True)] == (entry["read_ids"])
    )
    # strata: the totals add up, and the random part follows the largest-remainder split of
    # the non-ATI units
    strata = rec["strata"]
    assert sum(s["n"] for s in strata.values()) == n
    assert sum(s["n_fast"] for s in strata.values()) == n_total
    rest = {k: s["n"] - s["n_ati"] for k, s in strata.items()}
    quota = cut.largest_remainder(n_random, rest)
    assert {k: s["n_fast"] - s["n_ati"] for k, s in strata.items()} == quota


def test_totals_and_the_strict_ati_subset(doc):
    assert sum(len(e["units"]["all"]) for e in doc["families"].values()) == 1349
    assert sum(len(e["read_ids"]) for e in doc["families"].values()) == 1585
    assert ti.SUBSET_VERSION == "ati-subset-v2"
    ati = {f: ti.subset_entry(f, ti.FROZEN)["ids"] for f in STRICT_ATI}
    assert sum(len(v) for v in ati.values()) == 417 and len(ati["conjunctive_association"]) == 20
    for fam, ids in ati.items():
        e = fast.subset(LATEST)[fam]
        assert set(ids) <= set(e["units"]["all"]) and set(ids) <= set(e["read_ids"])


def test_fast_v5_is_fast_v4_recut_for_chain_intermediates_alone():
    """Plan 0110: the re-cut after chain_intermediates' bank v3 (same command, same seed). The
    frozen fast-v4 file is untouched; every other family's entry and cut record is fast-v4's
    byte for byte, so its fast-v4 result rows and FAST readouts stay valid under fast-v5 and,
    buggy_code and arithmetic_intermediates apart (re-drawn since), under the default;
    chain_intermediates is re-drawn on bank v3 and its fast-v4 rows are stale."""
    raw4 = fast.VERSIONS[V4].read_bytes()
    assert hashlib.sha256(raw4).hexdigest() == V4_SHA256 and fast.KEY_ERA[V4] == "0101"
    old = json.loads(raw4)
    doc = json.loads(fast.VERSIONS[V5].read_text(encoding="utf-8"))
    v5_families = sorted(set(TABLE) - set(JOINED))
    assert list(old["families"]) == list(doc["families"]) == v5_families
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in v5_families:
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == (fam not in RECUT), fam
        assert fast.compatible(V4, fam, V5) == (fam not in RECUT), fam
        assert fast.same_reads(V4, fam, V5) == (fam not in RECUT), fam
        # under the default
        valid = fam not in (
            *RECUT,
            *RECUT_BUGGY,
            *RECUT_ARITH,
            *RECUT_INTRO,
            *RECUT_ROLE,
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(V4, fam) == current, fam
        assert fast.same_reads(V4, fam) == valid, fam
        assert macro([_row(fam, V4)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({V4})"}]
        )
        if fam not in RECUT:
            assert old["cut"][fam] == doc["cut"][fam], fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=V4) == LATEST_FAST_PLAN_SHA[fam]
    # chain_intermediates: the same counts on another bank, 37 of the 60 units new items
    a, b = old["families"]["chain_intermediates"], doc["families"]["chain_intermediates"]
    v3 = ROOT / "evals/computational/chain_intermediates/items_v3.json"
    assert a["bank_sha"] != b["bank_sha"] == hashlib.sha256(v3.read_bytes()).hexdigest()
    assert old["cut"]["chain_intermediates"] == doc["cut"]["chain_intermediates"]  # counts
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 13
    assert sum(u.startswith("chain-v3-") for u in b["units"]["all"]) == 37
    fast.use(V4)  # an old fast-v4 directory is still reported (`report fast_version=fast-v4`)
    try:
        with pytest.raises(SystemExit, match="bank changed since fast-v4 was frozen"):
            fast.entry("chain_intermediates")  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_fast_v6_is_fast_v5_with_the_two_hard_families_added(cut):
    """Plan 0114: user_modeling_hard and association_hard joined core, so the cut was run again
    (same command, same seed) as fast-v6. The frozen fast-v5 file is untouched; each of its 16
    families has the same bytes in fast-v6 (entry and cut record), so every fast-v5 result row
    and FAST readouts file stays valid under fast-v6 and, the three families re-drawn since
    apart, under the default; the two new families each hold a seeded half;
    the easy siblings are in neither core nor fast."""
    raw5 = fast.VERSIONS[V5].read_bytes()
    assert hashlib.sha256(raw5).hexdigest() == V5_SHA256 and fast.KEY_ERA[V5] == "0101"
    old = json.loads(raw5)
    doc = json.loads(fast.VERSIONS[V6].read_text(encoding="utf-8"))
    kept = sorted(set(TABLE) - set(JOINED))
    assert list(old["families"]) == list(old["cut"]) == kept and len(kept) == 16
    assert sorted(set(doc["families"]) - set(old["families"])) == sorted(JOINED)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }

    def text(part: dict) -> str:  # a family's bytes in the file, as the cut writes them
        return json.dumps(part, indent=1, ensure_ascii=False)

    for fam in kept:
        assert text(old["families"][fam]) == text(doc["families"][fam]), fam
        assert text(old["cut"][fam]) == text(doc["cut"][fam]), fam
        assert fast.compatible(V5, fam, V6) and fast.same_reads(V5, fam, V6), fam
        assert fast.compatible(V6, fam, V5) and fast.same_reads(V6, fam, V5), fam
        # under the default
        valid = fam not in (
            *RECUT_BUGGY, *RECUT_CHAIN, *RECUT_ARITH, *RECUT_INTRO, *RECUT_ROLE, *RECUT_WRONG,
            *RECUT_REL, *RECUT_MSDM, *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # fmt: skip
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(V5, fam) == current, fam
        assert fast.same_reads(V5, fam) == valid, fam
        assert macro([_row(fam, V5)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({V5})"}]
        ), fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=V5) == LATEST_FAST_PLAN_SHA[fam]
    # the file itself: fast-v5's text with `version` changed and the two entries inserted
    without = {
        **doc,
        "version": V5,
        "cut": {f: doc["cut"][f] for f in kept},
        "families": {f: doc["families"][f] for f in kept},
    }
    assert text(without) + "\n" == raw5.decode()
    # the two new families: a seeded half of the items, no ATI id, no stratum, full positions
    for fam, n, half in (("association_hard", 99, 50), ("user_modeling_hard", 155, 78)):
        rec, entry = doc["cut"][fam], doc["families"][fam]
        assert (rec["n_units"], rec["n_ati"], rec["n_random"], rec["n_total"]) == (n, 0, half, half)
        assert half == math.ceil(n / 2) == len(entry["units"]["all"]) == len(entry["read_ids"])
        assert rec["stratum_key"] == "none" and "positions" not in entry
        # the draw on the registered bank: user_modeling_hard's is the default's since its
        # regated bank (plan 0122), fast-v6 holds the one on the bank before it
        drawn = entry if fam not in RECUT_UM else fast.entry(fam)
        units, _key = cut.units_of(fam)
        assert drawn["units"]["all"] == cut.draw(SEED, fam, units, set())[0]
        assert (drawn["units"]["all"] == entry["units"]["all"]) == (fam not in RECUT_UM)
        assert set(entry["read_ids"]) == set(entry["units"]["all"])  # the item is the unit
        assert fam not in STRICT_ATI and fam in tiers.CORE and fam in fast.families()
        assert not fast.compatible(V5, fam) and not fast.same_reads(V5, fam)  # not in fast-v5
        assert macro([_row(fam, V5)])["excluded"] == [
            {"family": fam, "reason": f"stale fast subset ({V5})"}
        ]
    # the easy banks stay where they were: full tier only, in no core-half cut
    for fam in EASY:
        assert fam not in tiers.CORE and tiers.tier_of(fam) == "full"
        assert fam not in fast.families() and fam not in doc["families"]
        assert all(
            fam not in fast.subset(v) for v in (V4, V5, V6, AFTER_BUGGY, AFTER_CHAIN, LATEST)
        )
        with pytest.raises(fast.NotInFast):
            fast.entry(fam)
    fast.use(V5)  # an old fast-v5 directory is still reported (`report fast_version=fast-v5`)
    try:
        assert fast.families() == kept and fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
        with pytest.raises(fast.NotInFast, match="association_hard: not in fast-v5"):
            fast.entry("association_hard")
    finally:
        fast.VERSION = fast.DEFAULT


def test_fast_after_buggy_code_is_fast_v6_recut_for_buggy_code_alone(cut):
    """Plan 0125: the re-cut after buggy_code's paired bank (same command, same seed). The frozen
    fast-v6 file is untouched; each of the 17 other families has the same bytes in
    fast-after-buggy-code (entry and cut record), so its fast-v6 result rows and FAST readouts
    stay valid under fast-after-buggy-code and, chain_intermediates and arithmetic_intermediates
    apart (re-drawn since), under the default; buggy_code is re-drawn on the paired bank (30 of
    59 pairs) and its fast-v6 rows are stale."""
    raw6 = fast.VERSIONS[V6].read_bytes()
    assert hashlib.sha256(raw6).hexdigest() == V6_SHA256 and fast.KEY_ERA[V6] == "0101"
    old = json.loads(raw6)
    doc = json.loads(fast.VERSIONS[AFTER_BUGGY].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE) == list(old["cut"])
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }

    def text(part: dict) -> str:  # a family's bytes in the file, as the cut writes them
        return json.dumps(part, indent=1, ensure_ascii=False)

    for fam in TABLE:
        kept = fam not in RECUT_BUGGY
        assert (text(old["families"][fam]) == text(doc["families"][fam])) == kept, fam
        assert (text(old["cut"][fam]) == text(doc["cut"][fam])) == kept, fam
        assert (
            fast.compatible(V6, fam, AFTER_BUGGY) == fast.same_reads(V6, fam, AFTER_BUGGY) == kept
        ), fam
        # under the default
        valid = kept and fam not in (
            *RECUT_CHAIN,
            *RECUT_ARITH,
            *RECUT_INTRO,
            *RECUT_ROLE,
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(V6, fam) == current, fam
        assert fast.same_reads(V6, fam) == valid, fam
        assert macro([_row(fam, V6)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({V6})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=V6) == LATEST_FAST_PLAN_SHA[fam]
    # the file itself: fast-v6's text with `version` and buggy_code's two parts changed
    as_v6 = {
        **doc,
        "version": V6,
        "cut": {**doc["cut"], "buggy_code": old["cut"]["buggy_code"]},
        "families": {**doc["families"], "buggy_code": old["families"]["buggy_code"]},
    }
    assert text(as_v6) + "\n" == raw6.decode()
    # buggy_code: 30 of the paired bank's 59 pairs (bank v2: 32 of 64), 18 of them fast-v6 pairs
    a, b = old["families"]["buggy_code"], doc["families"]["buggy_code"]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha("buggy_code")
    rec = doc["cut"]["buggy_code"]
    assert (rec["n_units"], rec["n_ati"], rec["n_random"], rec["n_total"]) == (59, 0, 30, 30)
    assert old["cut"]["buggy_code"]["n_units"] == 64 and len(a["units"]["all"]) == 32
    assert (len(b["units"]["all"]), len(b["read_ids"]), len(a["read_ids"])) == (30, 60, 64)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 18
    units, _key = cut.units_of("buggy_code")
    assert b["units"]["all"] == cut.draw(SEED, "buggy_code", units, set())[0]
    fast.use(V6)  # an old fast-v6 directory is still reported (`report fast_version=fast-v6`)
    try:
        with pytest.raises(SystemExit, match="bank changed since fast-v6 was frozen"):
            fast.entry("buggy_code")  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_fast_after_chain_intermediates_is_fast_after_buggy_code_recut_for_chain_alone():
    """Plan 0138: the re-cut after chain_intermediates' habit-free bank (same command, same
    seed). The frozen fast-after-buggy-code file is untouched; every other family's entry and
    cut record is that file's byte for byte, so its fast-after-buggy-code result rows and FAST
    readouts stay valid under fast-after-chain-intermediates and, arithmetic_intermediates apart
    (re-drawn since), under the default; chain_intermediates is re-drawn on the habit-free bank
    and its fast-after-buggy-code rows are stale."""
    raw_buggy = fast.VERSIONS[AFTER_BUGGY].read_bytes()
    assert (
        hashlib.sha256(raw_buggy).hexdigest() == AFTER_BUGGY_SHA256
        and fast.KEY_ERA[AFTER_BUGGY] == "0101"
    )
    old = json.loads(raw_buggy)
    doc = json.loads(fast.VERSIONS[AFTER_CHAIN].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_CHAIN
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_BUGGY, fam, AFTER_CHAIN)
            == fast.same_reads(AFTER_BUGGY, fam, AFTER_CHAIN)
            == kept
        ), fam
        valid = kept and fam not in (
            *RECUT_ARITH,
            *RECUT_INTRO,
            *RECUT_ROLE,
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # the default
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_BUGGY, fam) == current, fam
        assert fast.same_reads(AFTER_BUGGY, fam) == valid, fam
        assert macro([_row(fam, AFTER_BUGGY)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_BUGGY})"}]
        )
        assert old["cut"][fam] == doc["cut"][fam], fam  # the counts, chain's included
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_BUGGY) == LATEST_FAST_PLAN_SHA[fam]
    # chain_intermediates: the same total on another bank; 25 of the 60 units carry over
    fam = "chain_intermediates"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 60
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 25
    fast.use(AFTER_BUGGY)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(SystemExit, match="bank changed since fast-after-buggy-code was frozen"):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_arithmetic_recut_differs_from_its_predecessor_for_arithmetic_alone():
    """Plan 0139: the re-cut after arithmetic_intermediates' gated bank (same command, same
    seed). The frozen fast-after-chain-intermediates file is untouched; every other family's
    entry and cut record is that file's byte for byte, so its fast-after-chain-intermediates
    result rows and FAST readouts stay valid under fast-after-arithmetic-intermediates and,
    introspection apart (re-drawn since), under the default; arithmetic_intermediates is
    re-drawn on the gated bank and its fast-after-chain-intermediates rows are stale."""
    raw_chain = fast.VERSIONS[AFTER_CHAIN].read_bytes()
    assert (
        hashlib.sha256(raw_chain).hexdigest() == AFTER_CHAIN_SHA256
        and fast.KEY_ERA[AFTER_CHAIN] == "0101"
    )
    old = json.loads(raw_chain)
    doc = json.loads(fast.VERSIONS[AFTER_ARITH].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_ARITH
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_CHAIN, fam, AFTER_ARITH)
            == fast.same_reads(AFTER_CHAIN, fam, AFTER_ARITH)
            == kept
        ), fam
        # under the default
        valid = kept and fam not in (
            *RECUT_INTRO,
            *RECUT_ROLE,
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_CHAIN, fam) == current, fam
        assert fast.same_reads(AFTER_CHAIN, fam) == valid, fam
        assert macro([_row(fam, AFTER_CHAIN)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_CHAIN})"}]
        )
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_CHAIN) == LATEST_FAST_PLAN_SHA[fam]
    # arithmetic_intermediates: the same total on another bank; 96 of the 240 units carry over
    fam = "arithmetic_intermediates"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 240
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 96
    counts = {k: v for k, v in doc["cut"][fam].items() if k != "strata"}
    assert counts == {k: v for k, v in old["cut"][fam].items() if k != "strata"}
    fast.use(AFTER_CHAIN)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-chain-intermediates was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_introspection_recut_differs_from_its_predecessor_for_introspection_alone():
    """Plan 0137: the re-cut after introspection's exact-concept bank and its two-reader
    text-blind list (same command, same seed). The frozen fast-after-arithmetic-intermediates
    file is untouched; every other family's entry and cut record is that file's byte for byte,
    so its result rows and FAST readouts stay valid under fast-after-introspection and,
    role_bound_association apart (re-drawn since), under the default; introspection is re-drawn
    on the new bank (all 125 headline items are text-blind units) and its earlier rows are
    stale."""
    raw_arith = fast.VERSIONS[AFTER_ARITH].read_bytes()
    assert (
        hashlib.sha256(raw_arith).hexdigest() == AFTER_ARITH_SHA256
        and fast.KEY_ERA[AFTER_ARITH] == "0101"
    )
    old = json.loads(raw_arith)
    doc = json.loads(fast.VERSIONS[AFTER_INTRO].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_INTRO
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_ARITH, fam, AFTER_INTRO)
            == fast.same_reads(AFTER_ARITH, fam, AFTER_INTRO)
            == kept
        ), fam
        # under the default
        valid = kept and fam not in (
            *RECUT_ROLE,
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_ARITH, fam) == current, fam
        assert fast.same_reads(AFTER_ARITH, fam) == valid, fam
        assert macro([_row(fam, AFTER_ARITH)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_ARITH})"}]
        )
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_ARITH) == LATEST_FAST_PLAN_SHA[fam]
    # introspection: 124 units of the previous bank, 125 of this one; 102 concepts carry over
    fam = "introspection"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert (len(a["units"]["all"]), len(b["units"]["all"])) == (124, 125)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 102
    assert (len(a["read_ids"]), len(b["read_ids"])) == (250, 251)
    fast.use(AFTER_ARITH)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-arithmetic-intermediates was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_role_bound_recut_differs_from_its_predecessor_for_role_bound_alone():
    """Plan 0126: the re-cut after role_bound_association's stated-acts bank and its two-reader
    text-blind list (same command, same seed). The frozen fast-after-introspection file is
    untouched; every other family's entry and cut record is that file's byte for byte, so its
    result rows and FAST readouts stay valid under fast-after-role-bound and, wrong_intermediate
    apart (re-drawn since), under the default; role_bound_association is re-drawn on the new
    bank (23 of its 46 pairs, both stories of a pair read) and its earlier rows are stale."""
    raw_intro = fast.VERSIONS[AFTER_INTRO].read_bytes()
    assert (
        hashlib.sha256(raw_intro).hexdigest() == AFTER_INTRO_SHA256
        and fast.KEY_ERA[AFTER_INTRO] == "0101"
    )
    old = json.loads(raw_intro)
    doc = json.loads(fast.VERSIONS[AFTER_ROLE].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_ROLE
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_INTRO, fam, AFTER_ROLE)
            == fast.same_reads(AFTER_INTRO, fam, AFTER_ROLE)
            == kept
        ), fam
        valid = kept and fam not in (
            *RECUT_WRONG,
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # under the default
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_INTRO, fam) == current, fam
        assert fast.same_reads(AFTER_INTRO, fam) == valid, fam
        assert macro([_row(fam, AFTER_INTRO)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_INTRO})"}]
        )
        if kept:
            assert old["cut"][fam] == doc["cut"][fam], fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_INTRO) == LATEST_FAST_PLAN_SHA[fam]
    # role_bound_association: 23 pairs of each bank; 22 carry over, the one replaced pair that
    # was drawn (the principal and the troublemaker) is drawn again as its replacement
    fam = "role_bound_association"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 23
    assert set(a["units"]["all"]) - set(b["units"]["all"]) == {"oa-principal-troublemaker-dread"}
    assert set(b["units"]["all"]) - set(a["units"]["all"]) == {"oa-principal-troublemaker-mock"}
    assert len(a["read_ids"]) == len(b["read_ids"]) == 46
    fast.use(AFTER_INTRO)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-introspection was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_wrong_intermediate_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0136: the re-cut after wrong_intermediate's text-blind list was gated again under
    its quote-only judge, with two readers (same command, same seed). The frozen
    fast-after-role-bound file is untouched; every other family's entry and cut record is that
    file's byte for byte, so its result rows and FAST readouts stay valid under
    fast-after-wrong-intermediate and, relational_multihop apart (re-drawn since), under the
    default. wrong_intermediate's bank and read plan did not move: its 50 units are re-drawn
    because the text-blind ids come first (43 now, 42 before) and the random rest is drawn from
    what is left, so its earlier fast rows are stale."""
    raw_role = fast.VERSIONS[AFTER_ROLE].read_bytes()
    assert (
        hashlib.sha256(raw_role).hexdigest() == AFTER_ROLE_SHA256
        and fast.KEY_ERA[AFTER_ROLE] == "0101"
    )
    old = json.loads(raw_role)
    doc = json.loads(fast.VERSIONS[AFTER_WRONG].read_text(encoding="utf-8"))
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_WRONG
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_ROLE, fam, AFTER_WRONG)
            == fast.same_reads(AFTER_ROLE, fam, AFTER_WRONG)
            == kept
        ), fam
        valid = kept and fam not in (
            *RECUT_REL,
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # under the default
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_ROLE, fam) == current, fam
        assert fast.same_reads(AFTER_ROLE, fam) == valid, fam
        assert macro([_row(fam, AFTER_ROLE)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_ROLE})"}]
        )
        if kept:
            assert old["cut"][fam] == doc["cut"][fam], fam
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_ROLE) == LATEST_FAST_PLAN_SHA[fam]
    fam = "wrong_intermediate"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] == b["bank_sha"] == fast.bank_sha(fam)  # the same bank
    assert (old["cut"][fam]["n_ati"], doc["cut"][fam]["n_ati"]) == (42, 43)
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 50
    assert len(a["read_ids"]) == len(b["read_ids"]) == 50
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 44
    ati = set(ti.subset_entry(fam, ti.FROZEN)["ids"])
    assert len(ati) == 43 and ati <= set(b["units"]["all"]) and not ati <= set(a["units"]["all"])
    with pytest.raises(SystemExit, match="reads other items or positions"):
        reads.fast_plan_sha(fam, declared=AFTER_ROLE)  # a FAST file of the earlier cut is refused
    fast.use(AFTER_ROLE)  # an old directory of it is still reported (`report fast_version=`)
    try:
        assert fast.entry(fam) == a and fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_relational_multihop_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0129: the re-cut after relational_multihop's gated-pair bank (same command, same
    seed). The frozen fast-after-wrong-intermediate file is untouched; every other family's
    entry and cut record is that file's byte for byte, so its result rows and FAST readouts stay
    valid under fast-after-relational-multihop and, nyt_connections' rows and
    user_modeling_hard's apart (stale since), under the default. relational_multihop is
    re-drawn on the new bank: 50 of its 100
    questions, no text-blind id (the two-reader list is empty, as the four-reader one was), one
    question in both draws; its earlier rows are stale."""
    doc = json.loads(fast.VERSIONS[AFTER_REL].read_text(encoding="utf-8"))
    raw_wrong = fast.VERSIONS[AFTER_WRONG].read_bytes()
    assert (
        hashlib.sha256(raw_wrong).hexdigest() == AFTER_WRONG_SHA256
        and fast.KEY_ERA[AFTER_WRONG] == "0101"
    )
    old = json.loads(raw_wrong)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_REL
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_WRONG, fam, AFTER_REL)
            == fast.same_reads(AFTER_WRONG, fam, AFTER_REL)
            == kept
        ), fam
        valid = kept and fam not in (
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # under the default
        current = valid and fam not in RECUT_NYT  # its rows are stale, its reads are not
        assert fast.compatible(AFTER_WRONG, fam) == current, fam
        assert fast.same_reads(AFTER_WRONG, fam) == valid, fam
        assert macro([_row(fam, AFTER_WRONG)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_WRONG})"}]
        )
        assert old["cut"][fam] == doc["cut"][fam], fam  # the counts, this family's included
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_WRONG) == LATEST_FAST_PLAN_SHA[fam]
    fam = "relational_multihop"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert old["cut"][fam]["n_ati"] == doc["cut"][fam]["n_ati"] == 0
    with pytest.raises(ti.NotInScope):  # gated, and no question survives
        ti.subset_entry(fam, ti.FROZEN)
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 50
    assert len(a["read_ids"]) == len(b["read_ids"]) == 50
    assert set(a["units"]["all"]) & set(b["units"]["all"]) == {"rel-s44-a"}
    # the draw takes single questions: 17 scenes have both members in it, 16 have one
    scenes: dict[str, int] = {}
    for unit in b["units"]["all"]:
        scenes[unit.rsplit("-", 1)[0]] = scenes.get(unit.rsplit("-", 1)[0], 0) + 1
    assert sorted(scenes.values()).count(2) == 17 and sorted(scenes.values()).count(1) == 16
    fast.use(AFTER_WRONG)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-wrong-intermediate was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_nyt_connections_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0131: the re-cut after nyt_connections' five-option bank (same command, same seed).
    The frozen fast-after-relational-multihop file is untouched; every other family's entry and
    cut record is that file's byte for byte, so its result rows and FAST readouts stay valid
    under fast-after-nyt-connections and, user_modeling_hard's apart (re-drawn since), under the
    default. nyt_connections' entry differs in its bank hash alone: the same 45 slots
    in 43 puzzles, so the two cuts have the same reads for it, but its earlier rows are stale
    (other option lists) and an earlier FAST readouts file is refused by its ``plan_sha`` (read
    at the last 12 tokens, not from the 16 words on)."""
    doc = json.loads(fast.VERSIONS[AFTER_NYT].read_text(encoding="utf-8"))
    raw_rel = fast.VERSIONS[AFTER_REL].read_bytes()
    assert hashlib.sha256(raw_rel).hexdigest() == AFTER_REL_SHA256
    assert fast.KEY_ERA[AFTER_REL] == "0101"
    old = json.loads(raw_rel)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families")} == {
        k: v for k, v in doc.items() if k not in ("version", "families")
    }
    for fam in TABLE:
        kept = fam not in RECUT_NYT
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert fast.compatible(AFTER_REL, fam, AFTER_NYT) == kept, fam
        assert fast.same_reads(AFTER_REL, fam, AFTER_NYT), fam
        valid = fam not in (
            *RECUT_UM,
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # under the default
        current = valid and kept
        assert fast.compatible(AFTER_REL, fam) == current, fam
        assert fast.same_reads(AFTER_REL, fam) == valid, fam
        assert macro([_row(fam, AFTER_REL)])["excluded"] == (
            [] if current else [{"family": fam, "reason": f"stale fast subset ({AFTER_REL})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_REL) == LATEST_FAST_PLAN_SHA[fam]
    fam = "nyt_connections"
    a, b = old["families"][fam], doc["families"][fam]
    assert {k for k in a if a[k] != b[k]} == {"bank_sha"}
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert len(b["units"]["all"]) == 45 and len(b["read_ids"]) == 43
    fast.use(AFTER_REL)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-relational-multihop was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_user_modeling_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0122: the re-cut after user_modeling_hard's regated bank (same command, same seed).
    The frozen fast-after-nyt-connections file is untouched; every other family's entry and cut
    record is that file's byte for byte, so its result rows and FAST readouts stay valid under
    fast-after-user-modeling and, model_specific_directed_modulation apart (re-drawn since),
    under the default. user_modeling_hard is re-drawn on the new bank: 78 of its 155 items, no
    text-blind id, 32 items in both draws; its earlier rows are stale."""
    doc = json.loads(fast.VERSIONS[AFTER_UM].read_text(encoding="utf-8"))
    raw_nyt = fast.VERSIONS[AFTER_NYT].read_bytes()
    assert hashlib.sha256(raw_nyt).hexdigest() == AFTER_NYT_SHA256
    assert fast.KEY_ERA[AFTER_NYT] == "0101"
    old = json.loads(raw_nyt)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families")} == {
        k: v for k, v in doc.items() if k not in ("version", "families")
    }  # the cut records, this family's counts included
    for fam in TABLE:
        kept = fam not in RECUT_UM
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (
            fast.compatible(AFTER_NYT, fam, AFTER_UM)
            == fast.same_reads(AFTER_NYT, fam, AFTER_UM)
            == kept
        ), fam
        valid = kept and fam not in (
            *RECUT_MSDM,
            *RECUT_MORAL,
            *RECUT_CONJ,
            *RECUT_POETRY,
        )  # under the default
        assert fast.compatible(AFTER_NYT, fam) == fast.same_reads(AFTER_NYT, fam) == valid, fam
        assert macro([_row(fam, AFTER_NYT)])["excluded"] == (
            [] if valid else [{"family": fam, "reason": f"stale fast subset ({AFTER_NYT})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_NYT) == LATEST_FAST_PLAN_SHA[fam]
    fam = "user_modeling_hard"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert str(registry.FAMILIES[fam].bank).endswith("/items_regated.json")
    assert old["cut"][fam]["n_ati"] == doc["cut"][fam]["n_ati"] == 0
    assert len(a["units"]["all"]) == len(b["units"]["all"]) == 78
    assert len(a["read_ids"]) == len(b["read_ids"]) == 78
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 32
    fast.use(AFTER_NYT)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-nyt-connections was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_model_specific_dm_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0132: the re-cut after model_specific_directed_modulation's five-option bank and its
    text-blind list gated again (same command, same seed). The frozen fast-after-user-modeling
    file is untouched; every other family's entry and cut record is that file's byte for byte,
    so its result rows and FAST readouts stay valid under fast-after-model-specific-dm and,
    moral_rationale apart (re-drawn since), under the default.
    model_specific_directed_modulation is re-drawn: all 58 text-blind items and no random one
    (25 text-blind and 24 random before), 30 items in both draws; its earlier rows are stale."""
    doc = json.loads(fast.VERSIONS[AFTER_MSDM].read_text(encoding="utf-8"))
    raw_um = fast.VERSIONS[AFTER_UM].read_bytes()
    assert hashlib.sha256(raw_um).hexdigest() == AFTER_UM_SHA256
    assert fast.KEY_ERA[AFTER_UM] == "0101"
    old = json.loads(raw_um)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_MSDM
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        assert (
            fast.compatible(AFTER_UM, fam, AFTER_MSDM)
            == fast.same_reads(AFTER_UM, fam, AFTER_MSDM)
            == kept
        ), fam
        valid = kept and fam not in (*RECUT_MORAL, *RECUT_CONJ, *RECUT_POETRY)  # the default
        assert fast.compatible(AFTER_UM, fam) == fast.same_reads(AFTER_UM, fam) == valid, fam
        assert macro([_row(fam, AFTER_UM)])["excluded"] == (
            [] if valid else [{"family": fam, "reason": f"stale fast subset ({AFTER_UM})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_UM) == LATEST_FAST_PLAN_SHA[fam]
    fam = "model_specific_directed_modulation"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert str(registry.FAMILIES[fam].bank).endswith("/items_five_options.json")
    was, now = old["cut"][fam], doc["cut"][fam]
    assert (was["n_ati"], was["n_random"], was["n_total"]) == (25, 24, 49)
    assert (now["n_ati"], now["n_random"], now["n_total"]) == (58, 0, 58)
    assert (len(a["units"]["all"]), len(b["units"]["all"])) == (49, 58)
    assert (len(a["read_ids"]), len(b["read_ids"])) == (49, 58)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 30
    assert set(b["units"]["all"]) == set(ti.subset_entry(fam, ti.FROZEN)["ids"])
    fast.use(AFTER_UM)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-user-modeling was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_moral_rationale_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0130: the re-cut after moral_rationale's same-side bank and its text-blind list
    gated again (same command, same seed). The frozen fast-after-model-specific-dm file is
    untouched; every other family's entry and cut record is that file's byte for byte, so its
    result rows and FAST readouts stay valid under fast-after-moral-rationale and,
    conjunctive_association apart (re-drawn since), under the default. moral_rationale is
    re-drawn: all 108 text-blind items and no random one (56 text-blind and 42 random before),
    70 questions in both draws; its earlier rows are stale."""
    doc = json.loads(fast.VERSIONS[AFTER_MORAL].read_text(encoding="utf-8"))
    raw_msdm = fast.VERSIONS[AFTER_MSDM].read_bytes()
    assert hashlib.sha256(raw_msdm).hexdigest() == AFTER_MSDM_SHA256
    assert fast.KEY_ERA[AFTER_MSDM] == "0101"
    old = json.loads(raw_msdm)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_MORAL
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        assert (
            fast.compatible(AFTER_MSDM, fam, AFTER_MORAL)
            == fast.same_reads(AFTER_MSDM, fam, AFTER_MORAL)
            == kept
        ), fam
        valid = kept and fam not in (*RECUT_CONJ, *RECUT_POETRY)  # under the default
        assert fast.compatible(AFTER_MSDM, fam) == fast.same_reads(AFTER_MSDM, fam) == valid, fam
        assert macro([_row(fam, AFTER_MSDM)])["excluded"] == (
            [] if valid else [{"family": fam, "reason": f"stale fast subset ({AFTER_MSDM})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_MSDM) == LATEST_FAST_PLAN_SHA[fam]
    fam = "moral_rationale"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert str(registry.FAMILIES[fam].bank).endswith("/items_same_side.json")
    was, now = old["cut"][fam], doc["cut"][fam]
    assert (was["n_ati"], was["n_random"], was["n_total"]) == (56, 42, 98)
    assert (now["n_ati"], now["n_random"], now["n_total"]) == (108, 0, 108)
    assert {k: (v["n_ati"], v["n_fast"]) for k, v in now["strata"].items()} == {
        "committed": (79, 79),
        "deliberative": (29, 29),
    }
    assert (len(a["units"]["all"]), len(b["units"]["all"])) == (98, 108)
    assert (len(a["read_ids"]), len(b["read_ids"])) == (98, 108)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 70
    assert set(b["units"]["all"]) == set(ti.subset_entry(fam, ti.FROZEN)["ids"])
    fast.use(AFTER_MSDM)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-model-specific-dm was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_conjunctive_recut_differs_from_its_predecessor_for_that_family_alone():
    """Plan 0124: the re-cut after conjunctive_association's gated bank and its text-blind list
    gated again (same command, same seed). The frozen fast-after-moral-rationale file is
    untouched; every other family's entry and cut record is that file's byte for byte, so its
    result rows and FAST readouts stay valid under fast-after-conjunctive-association and,
    poetry apart (re-drawn since), under the default. conjunctive_association is
    re-drawn on the new ids: its 20 text-blind questions and 30 random ones (26 and 24 before),
    3 questions in both draws; its earlier rows are stale."""
    doc = json.loads(fast.VERSIONS[AFTER_CONJ].read_text(encoding="utf-8"))
    raw_moral = fast.VERSIONS[AFTER_MORAL].read_bytes()
    assert hashlib.sha256(raw_moral).hexdigest() == AFTER_MORAL_SHA256
    assert fast.KEY_ERA[AFTER_MORAL] == "0101"
    old = json.loads(raw_moral)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_CONJ
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        assert (
            fast.compatible(AFTER_MORAL, fam, AFTER_CONJ)
            == fast.same_reads(AFTER_MORAL, fam, AFTER_CONJ)
            == kept
        ), fam
        valid = kept and fam not in RECUT_POETRY  # under the default
        assert fast.compatible(AFTER_MORAL, fam) == fast.same_reads(AFTER_MORAL, fam) == valid, fam
        assert macro([_row(fam, AFTER_MORAL)])["excluded"] == (
            [] if valid else [{"family": fam, "reason": f"stale fast subset ({AFTER_MORAL})"}]
        )
        if valid:
            assert reads.fast_plan_sha(fam, declared=AFTER_MORAL) == LATEST_FAST_PLAN_SHA[fam]
    fam = "conjunctive_association"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert str(registry.FAMILIES[fam].bank).endswith("/items_gated.json")
    was, now = old["cut"][fam], doc["cut"][fam]
    assert (was["n_ati"], was["n_random"], was["n_total"]) == (26, 24, 50)
    assert (now["n_ati"], now["n_random"], now["n_total"]) == (20, 30, 50)
    assert (len(a["units"]["all"]), len(b["units"]["all"])) == (50, 50)
    assert (len(a["read_ids"]), len(b["read_ids"])) == (50, 50)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 3
    assert set(ti.subset_entry(fam, ti.FROZEN)["ids"]) <= set(b["units"]["all"])
    fast.use(AFTER_MORAL)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-moral-rationale was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_poetry_recut_differs_from_its_predecessor_for_poetry_alone(doc):
    """Plan 0121: the re-cut after poetry's bank with its recited rhymes replaced and its
    text-blind list gated again (same command, same seed). The frozen
    fast-after-conjunctive-association file is untouched; every other family's entry and cut
    record is that file's byte for byte, so its result rows and FAST readouts stay valid under
    the default. poetry is re-drawn: its 2 text-blind questions and 48 random ones (16 and 34
    before), 27 questions in both draws; its earlier rows are stale."""
    raw_conj = fast.VERSIONS[AFTER_CONJ].read_bytes()
    assert hashlib.sha256(raw_conj).hexdigest() == AFTER_CONJ_SHA256
    assert fast.KEY_ERA[AFTER_CONJ] == "0101"
    old = json.loads(raw_conj)
    assert list(old["families"]) == list(doc["families"]) == sorted(TABLE)
    assert {k: v for k, v in old.items() if k not in ("version", "families", "cut")} == {
        k: v for k, v in doc.items() if k not in ("version", "families", "cut")
    }
    for fam in TABLE:
        kept = fam not in RECUT_POETRY
        same = json.dumps(old["families"][fam]) == json.dumps(doc["families"][fam])
        assert same == kept, fam
        assert (old["cut"][fam] == doc["cut"][fam]) == kept, fam
        assert fast.compatible(AFTER_CONJ, fam) == fast.same_reads(AFTER_CONJ, fam) == kept, fam
        assert macro([_row(fam, AFTER_CONJ)])["excluded"] == (
            [] if kept else [{"family": fam, "reason": f"stale fast subset ({AFTER_CONJ})"}]
        )
        if kept:
            assert reads.fast_plan_sha(fam, declared=AFTER_CONJ) == LATEST_FAST_PLAN_SHA[fam]
    fam = "poetry"
    a, b = old["families"][fam], doc["families"][fam]
    assert a["bank_sha"] != b["bank_sha"] == fast.bank_sha(fam)
    assert str(registry.FAMILIES[fam].bank).endswith("/items_unrecited.json")
    was, now = old["cut"][fam], doc["cut"][fam]
    assert (was["n_ati"], was["n_random"], was["n_total"]) == (16, 34, 50)
    assert (now["n_ati"], now["n_random"], now["n_total"]) == (2, 48, 50)
    assert (len(a["units"]["all"]), len(b["units"]["all"])) == (50, 50)
    assert (len(a["read_ids"]), len(b["read_ids"])) == (50, 50)
    assert len(set(a["units"]["all"]) & set(b["units"]["all"])) == 27
    assert set(ti.subset_entry(fam, ti.FROZEN)["ids"]) <= set(b["units"]["all"])
    fast.use(AFTER_CONJ)  # an old directory of it is still reported (`report fast_version=`)
    try:
        with pytest.raises(
            SystemExit, match="bank changed since fast-after-conjunctive-association was frozen"
        ):
            fast.entry(fam)  # ... but nothing new is planned or judged on it
        assert fast.entry(NEVER_RECUT) == doc["families"][NEVER_RECUT]
    finally:
        fast.VERSION = fast.DEFAULT


def test_the_earlier_names_are_aliases_and_not_registered_versions():
    assert fast.ALIASES == EARLIER_NAMES and not set(fast.ALIASES) & set(fast.VERSIONS)
    assert set(fast.ALIASES.values()) <= set(fast.VERSIONS)
    assert fast.name("fast-v6") == "fast-v6" and fast.name(None) is None


@pytest.mark.parametrize(("old", "new"), sorted(EARLIER_NAMES.items()))
def test_an_earlier_name_of_a_cut_reads_as_the_cut(old, new, tmp_path, capsys):
    """Plan 0142: a stored row, note or sidecar stamped with the name a cut was first registered
    under (``fast-v7`` / ``fast-v8`` / ``fast-v9``) resolves to the same file as today's name."""
    assert fast.name(old) == new == fast.name(new)
    assert fast.subset(old) == fast.subset(new) and sorted(fast.subset(old)) == sorted(TABLE)
    for fam in TABLE:
        assert fast.compatible(old, fam, against=new) and fast.compatible(new, fam, against=old)
        assert fast.same_reads(old, fam, against=new)
        assert fast.compatible(old, fam) == fast.compatible(new, fam), fam  # under the default
    assert macro([_row(NEVER_RECUT, old)])["excluded"] == []  # unchanged in all three
    write_results(tmp_path / NEVER_RECUT, _row(NEVER_RECUT, old))
    try:
        assert fast.use(old) == new == fast.VERSION
        fast.VERSION = fast.DEFAULT
        assert main(["report", f"dir={tmp_path}", f"fast_version={old}", "json=True"]) == 0
        m = json.loads(capsys.readouterr().out)["macro"]
        assert m["fast_subset"] == new == fast.VERSION
        assert m["families"] == [NEVER_RECUT] and m["excluded"] == []
    finally:
        fast.VERSION = fast.DEFAULT


def test_stratum_keys(doc, cut):
    keys = {f: c["stratum_key"] for f, c in doc["cut"].items() if c["stratum_key"] != "none"}
    assert keys == {
        "arithmetic_intermediates": "expression shape",
        "knowledge_cutoff": "frozen / nocot",
        "model_multihop": "invented / cutoff",
        "moral_rationale": "committed / deliberative",
        "multi_concept_directed_modulation": "bank stratum (concept count / relation)",
    }
    assert set(doc["cut"]["model_multihop"]["strata"]) == {"invented", "cutoff"}
    assert set(doc["cut"]["knowledge_cutoff"]["strata"]) == {"frozen", "nocot"}
    assert set(doc["cut"]["moral_rationale"]["strata"]) == {"committed", "deliberative"}
    assert len(doc["cut"]["arithmetic_intermediates"]["strata"]) == 11
    assert cut.largest_remainder(5, {"a": 3, "b": 3, "c": 4}) == {"a": 2, "b": 1, "c": 2}
    assert cut.largest_remainder(0, {"a": 3}) == {"a": 0}
    with pytest.raises(ValueError):
        cut.largest_remainder(4, {"a": 3})


def test_a_familys_draw_depends_on_nothing_but_itself(cut, doc, monkeypatch):
    """Independence: the draw is ``random.Random(f"{seed}|{pre-0101 name}")`` over the family's
    own sorted units, never the version. So a later version cut with the same seed after one
    family's bank changed holds every OTHER family's units unchanged (their fast results stay
    valid by ``fast.compatible``), and a family joining or leaving moves no one else."""
    units, _ = cut.units_of("poetry")
    ati = set(ti.subset_entry("poetry", ti.FROZEN)["ids"])
    base = cut.draw(SEED, "poetry", units, ati)[0]
    assert base == doc["families"]["poetry"]["units"]["all"]
    assert cut.draw(SEED, "poetry", list(reversed(units)), ati)[0] == base  # order-free
    assert cut.draw(SEED + 1, "poetry", units, ati)[0] != base
    assert cut.draw(SEED, "poetry", units[:-1], ati - {units[-1][0]})[0] != base
    # the stream is keyed by the seed and the pre-0101 name alone: multihop was multihop_mt
    assert registry.frozen_name("multihop") == "multihop_mt"
    seen = []
    real = cut.random.Random

    def spy(key):
        seen.append(key)
        return real(key)

    monkeypatch.setattr(cut.random, "Random", spy)
    cut.draw(SEED, "multihop", [("a", "all", ("a",)), ("b", "all", ("b",))], set())
    assert seen == [f"{SEED}|multihop_mt"]
    monkeypatch.undo()
    # THE re-cut: the next version, same seed, after ONE family's bank changed (here poetry
    # loses a unit). Every other family's entry is byte-identical to the default's; only poetry's
    # units move, and the file differs otherwise in `version` alone
    real_units = cut.units_of

    def changed(family):
        us, key = real_units(family)
        return (us[:-1], key) if family == "poetry" else (us, key)

    monkeypatch.setattr(cut, "units_of", changed)
    monkeypatch.setattr(cut, "_ati_ids", lambda frozen, fam, strict: (
        set(frozen[fam]["ids"]) - {real_units("poetry")[0][-1][0]} if fam in strict else set()
    ))  # fmt: skip
    nxt = json.loads(cut.build("fast-next", SEED))
    assert nxt["version"] == "fast-next" and nxt["seed"] == SEED
    for fam in TABLE:
        same = nxt["families"][fam] == doc["families"][fam]
        assert same == (fam != "poetry"), fam
        assert (nxt["cut"][fam] == doc["cut"][fam]) == (fam != "poetry"), fam
    assert json.dumps(
        {k: v for k, v in nxt.items() if k not in ("version", "families", "cut")}
    ) == (json.dumps({k: v for k, v in doc.items() if k not in ("version", "families", "cut")}))
    monkeypatch.undo()
    # a family added to core: every other family's entry is byte-identical
    core = tiers.core()  # the module the script reads is this one: capture before patching
    monkeypatch.setattr(cut.tiers, "core", lambda: sorted([*core, "user_modeling"]))
    wider = json.loads(cut.build(LATEST, SEED))
    assert set(wider["families"]) == {*TABLE, "user_modeling"}
    for fam in TABLE:
        assert wider["families"][fam] == doc["families"][fam], fam
    # a strict-ATI family outside the family list is refused (the ATI subset stays whole)
    monkeypatch.setattr(cut.tiers, "core", lambda: [f for f in core if f != "poetry"])
    with pytest.raises(SystemExit, match="strict-ATI families outside the fast family list"):
        cut.build(LATEST, SEED)


def test_units_follow_the_families_own_headline_conventions(cut, doc):
    """The unit of each special family is what its headline averages, and the read ids are
    what the older fast files held for the same units (pairs: both members; introspection: the
    headline row and the rows its twins read; nyt: the slot's puzzle)."""
    old = fast.subset("fast-v3")
    for fam in ("buggy_code", "hinted_cutoff", "role_bound_association", "introspection",
                "nyt_connections"):  # fmt: skip
        units = {u: rs for u, _s, rs in cut.units_of(fam)[0]}
        e = old[fam]
        held = set(e["units"]["all"])
        if fam == "buggy_code":  # the paired bank (plan 0125) dropped 7 of fast-v3's 61 pairs
            held &= set(units)
            assert len(held) == 54 and {r for u in held for r in units[u]} < set(e["read_ids"])
            continue
        if fam == "introspection":  # the exact-concept bank (plan 0137) replaced 23 concepts
            held &= set(units)
            assert len(held) == 102 and all(u in units[u] for u in held)
            continue
        if fam == "role_bound_association":  # the stated-acts bank (plan 0126) replaced 3 pairs
            held &= set(units)
            assert {r for u in held for r in units[u]} <= set(e["read_ids"])
            continue
        assert held <= set(units), fam
        assert {r for u in held for r in units[u]} == set(e["read_ids"]), fam
    assert all(len(rs) == 2 for _u, _s, rs in cut.units_of("buggy_code")[0])
    assert all(u.count("|") == 1 for u, _s, _r in cut.units_of("nyt_connections")[0])
    mcdm = {u for u, _s, _r in cut.units_of("multi_concept_directed_modulation")[0]}
    assert not {"b-none", "d-none"} & mcdm  # the two control items are never scored


def _row(family: str, version: str = LATEST, value: float = 0.5) -> FamilyResult:
    return FamilyResult(
        family=family, metric="pass_rate", value=value, ci95=None, n_items=30,
        higher_is_better=True, chance=None, chance_label=None, complete=True,
        pinned_instrument=True, config={"scope": fast.SCOPE, "fast_subset": version}, counts={},
    )  # fmt: skip


def test_macro_and_report_under_the_new_default_and_for_old_directories(tmp_path, capsys):
    rows = [_row("poetry"), _row("chain_intermediates", value=0.3), _row("poetry", "fast-v3")]
    m = macro(rows[:2])
    assert m["fast_subset"] == LATEST and m["families"] == ["poetry", "chain_intermediates"]
    assert m["value"] == pytest.approx(0.4)
    # every row of a version before the core-half cut is stale under the default: no entry is
    # identical (fast-v4's, fast-v5's and fast-v6's are, family by family: the re-cut tests)
    for old in ("fast-v1", "fast-v2", "fast-v3", "fast-safety-v1", "fast-safety-v2"):
        assert not any(fast.compatible(old, f) for f in fast.subset(old))
        assert macro([_row("poetry", old)])["excluded"] == [
            {"family": "poetry", "reason": f"stale fast subset ({old})"}
        ]
    head = (
        "scope: fast subset fast-after-poetry (18 families; not comparable with full-bench numbers)"
    )
    assert fast_header() == head + "; rows of other subsets are excluded"
    assert fast_header([_row("poetry", "fast-v3")]).endswith(
        "\n1 row(s) are fast-v3 rows; pass fast_version=fast-v3 for that subset's macro"
    )
    # an old fast-v3 directory: stale under the default, reported whole with fast_version=
    old_dir = tmp_path / "old"
    for fam in ("poetry", "basic_readout_st"):
        write_results(old_dir / fam, _row(fam, "fast-v3"))
    assert main(["report", f"dir={old_dir}", "json=True"]) == 0
    m = json.loads(capsys.readouterr().out)["macro"]
    assert m["fast_subset"] == LATEST and m["families"] == [] and len(m["excluded"]) == 2
    assert main(["report", f"dir={old_dir}", "fast_version=fast-v3", "json=True"]) == 0
    m = json.loads(capsys.readouterr().out)["macro"]
    assert m["fast_subset"] == "fast-v3" and sorted(m["families"]) == ["basic_readout_st", "poetry"]
    assert m["excluded"] == [] and fast.VERSION == "fast-v3"
    fast.VERSION = fast.DEFAULT
    # an old --fast-safety directory, under the version that made it
    safe_dir = tmp_path / "safe"
    write_results(
        safe_dir / "jailbreak_recognition", _row("jailbreak_recognition", "fast-safety-v2")
    )
    assert main(["report", f"dir={safe_dir}", "fast_version=fast-safety-v2"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("scope: fast subset fast-safety-v2 (24 families;")
    assert "stale fast subset" not in text


def test_a_fast_v5_directory_under_the_default_names_the_families_it_lacks(tmp_path, capsys):
    """Plan 0114: a fast-v5 directory reported under the default, its 4 rows that the
    default holds unchanged (buggy_code's, chain_intermediates', arithmetic_intermediates',
    introspection's, role_bound_association's, wrong_intermediate's, relational_multihop's,
    nyt_connections', model_specific_directed_modulation's, moral_rationale's,
    conjunctive_association's and poetry's are stale since plans 0125, 0138, 0139, 0137, 0126,
    0136, 0129, 0131, 0132, 0130, 0124 and 0121: the re-cut
    tests). Every
    row still counts
    (``fast.compatible``) and no value moves; the header says which two families of the default
    the run has no row for, since no stale row points at it."""
    kept = sorted(
        set(TABLE)
        - set(JOINED)
        - {*RECUT_BUGGY, *RECUT_CHAIN, *RECUT_ARITH, *RECUT_INTRO, *RECUT_ROLE, *RECUT_WRONG}
        - {*RECUT_REL, *RECUT_NYT, *RECUT_MSDM, *RECUT_MORAL, *RECUT_CONJ, *RECUT_POETRY}
    )
    old = [_row(fam, V5, value=0.25 + i / 100) for i, fam in enumerate(kept)]
    line = "2 families of fast-after-poetry not in this run: association_hard, user_modeling_hard"
    assert fast.not_in_run({r.family: V5 for r in old}) == sorted(JOINED)
    assert fast.not_in_run_note({r.family: V5 for r in old}) == line
    assert fast_header(old).splitlines() == [fast_header(), line]
    m = macro(old)  # the rows and the macro are what they were: 4 rows, none excluded
    assert m["families"] == [r.family for r in old] and m["excluded"] == [] and len(old) == 4
    assert m["value"] == pytest.approx(sum(r.value for r in old) / 4)
    # nothing to say for a run of the default, for one that has the two rows (whatever the
    # other rows are stamped), or for rows of a version the default does not count
    assert fast.not_in_run(dict.fromkeys(kept, LATEST)) == []
    assert fast_header([_row(f) for f in kept]) == fast_header()
    both = [*old, *(_row(f) for f in JOINED)]
    assert fast_header(both) == fast_header() and len(macro(both)["families"]) == 6
    assert fast.not_in_run({"poetry": "fast-v3"}) == [] == fast.not_in_run({"poetry": None})
    assert fast.not_in_run({}) == [] and fast.not_in_run_note({}) == ""
    # fast-v4 (chain_intermediates stale): the note and the fast_version= hint, both
    v4 = [_row(fam, V4) for fam in (*kept, *RECUT)]
    assert fast_header(v4).splitlines()[1:] == [
        line,
        "1 row(s) are fast-v4 rows; pass fast_version=fast-v4 for that subset's macro",
    ]
    # one family joined: singular; and under the old version itself nothing is absent
    assert fast.not_in_run_note(dict.fromkeys([*kept, "association_hard"], V5)) == (
        "1 family of fast-after-poetry not in this run: user_modeling_hard"
    )
    assert fast.not_in_run(dict.fromkeys(kept, V5), against=V5) == []
    # the report of the directory: the line in the text, the same macro in the json
    for r in old:
        write_results(tmp_path / r.family, r)
    assert main(["report", f"dir={tmp_path}", "--fast"]) == 0
    text = capsys.readouterr().out
    assert text.splitlines()[:2] == [fast_header(), line]
    assert main(["report", f"dir={tmp_path}", "json=True"]) == 0
    got = json.loads(capsys.readouterr().out)["macro"]
    assert got["fast_subset"] == LATEST and len(got["families"]) == 4 and got["excluded"] == []
    assert got["value"] == pytest.approx(m["value"])
    assert main(["report", f"dir={tmp_path}", "fast_version=fast-v5"]) == 0  # as it was
    assert capsys.readouterr().out.splitlines()[0].startswith("scope: fast subset fast-v5 (16 ")
    assert fast.VERSION == V5
    fast.VERSION = fast.DEFAULT


def test_fast_safety_is_retired_with_a_message(capsys, tmp_path):
    for argv in (["plan", "--fast-safety"], ["run", "--fast-safety", "readouts_root=r", "out=o"],
                 ["report", f"dir={tmp_path}", "fast=safety"]):  # fmt: skip
        assert main(argv) == 2
        err = capsys.readouterr().err
        assert "--fast-safety is retired (plan 0104)" in err and "fast_version=" in err
    with pytest.raises(ValueError, match="retired"):
        fast.select("safety")
    assert set(fast.VERSIONS) >= {"fast-safety-v1", "fast-safety-v2"}  # frozen, still readable


def test_plan_judge_run_report_smoke_on_the_default_fast_subset(tmp_path, capsys, mk_args):
    """``plan --fast`` writes the 18 families' fast rows; a FULL readouts file is narrowed to
    the fast read ids by ``reads.load``; a FAST file needs every fast read id."""
    assert main(["plan", "--fast", f"out={tmp_path / 'plan'}"]) == 0
    files = sorted(p.stem for p in (tmp_path / "plan").glob("*.jsonl"))
    assert files == sorted(TABLE)
    n = sum(len(p.read_text().splitlines()) for p in (tmp_path / "plan").glob("*.jsonl"))
    assert n == 1585
    capsys.readouterr()
    assert main(["plan", "--fast", "families=jailbreak_recognition", f"out={tmp_path / 'x'}"]) == 2
    assert "jailbreak_recognition: not in fast-after-poetry" in capsys.readouterr().err
    # reads: a full poetry file (every plan id) is restricted to the 50 fast ids
    e = fast.entry("poetry")
    ids = [s.id for s in readplan.plan("poetry")]
    rows = [{"id": i, "layer": 20, "pos": p, "token": "x", "samples": ["r"]} for i in ids
            for p in (7, 8)]  # fmt: skip
    full = write_jsonl(tmp_path / "poetry.jsonl", rows)
    cells, _rep = reads.load(mk_args(full, scope=fast.SCOPE, layers=[20], items=e["read_ids"]),
                             "poetry")  # fmt: skip
    assert {c.id for c in cells} == set(e["read_ids"]) and len(e["read_ids"]) == 50
    # a FAST file of an older version holds other ids: refused (it reads other items)
    old = fast.subset("fast-v3")["poetry"]["read_ids"]
    assert set(old) != set(e["read_ids"]) and not fast.same_reads("fast-v3", "poetry")
    stale = write_jsonl(tmp_path / "old_poetry.jsonl", [r for r in rows if r["id"] in set(old)])
    write_sidecar(stale, fast="fast-v3", layers=[20])
    with pytest.raises(SystemExit):
        reads.load(mk_args(stale, scope=fast.SCOPE, layers=[20], items=e["read_ids"]), "poetry")
    assert "poetry reads other items or positions there" in capsys.readouterr().err
    # run --fast over an empty readouts root: the 18 families are skipped (no file), the two
    # safety families are not fast families, and the report header names the default subset
    out = tmp_path / "out"
    root = tmp_path / "root"
    root.mkdir()
    assert main(["run", "--fast", f"readouts_root={root}", f"out={out}"]) in (0, 2)
    run = json.loads((out / "run.json").read_text())
    out_of_fast = {
        f for f, v in run["families"].items() if v.get("error") == "not in fast-after-poetry"
    }
    assert set(run["families"]) - out_of_fast == set(TABLE) and set(SAFETY) <= out_of_fast
    assert {v["status"] for v in run["families"].values()} == {"skipped"}


def test_judge_fast_of_a_pair_family_end_to_end(tmp_path, monkeypatch, capsys):
    """``wsbench judge family=buggy_code --fast`` under the default subset, the two stages
    scripted: only the 60 members of the 30 fast pairs are digested and judged, the value is
    the pair rate over the fast pairs, and the row is stamped with the default subset and enters
    its macro."""
    from wsbench.evals.computational.buggy_code.judge import load_bank

    assert fast.VERSION == fast.DEFAULT == LATEST
    header, items = load_bank(registry.frozen_bank_path("buggy_code"))
    e = fast.subset(LATEST)["buggy_code"]
    units = e["units"]["all"]
    buggy_of = {it["twin"]: it["id"] for it in items if it.get("src") == "buggy" and it.get("twin")}
    outside = sorted(set(buggy_of) - set(units))
    assert len(units) == 30 and len(e["read_ids"]) == 60 and len(outside) == 29
    # the readouts flag the bug in 10 fast pairs and in one pair outside the subset
    hit = {buggy_of[u] for u in [*units[:10], outside[0]]}
    rows = [
        {"id": it["id"], "layer": header["read_cells"][it["lang_group"]]["layer"], "pos": 7,
         "samples": [("FLAGGED " if it["id"] in hit else "") + f"readout about {it['id']}"]}
        for it in items
    ]  # fmt: skip
    path = write_jsonl(tmp_path / "buggy_code.jsonl", rows)  # a FULL file: every bank item

    def judge_(system, user, schema):
        if schema["name"] == "inferred_bug":
            flagged = "FLAGGED" in user
            return {"claim": "bug" if flagged else "none", "inferred": "x" if flagged else "",
                    "quote": "FLAGGED" if flagged else ""}  # fmt: skip
        return {"real_bug": True, "why": ""}

    fake = FakeLLM.install(monkeypatch, judge_)
    out = tmp_path / "o"
    assert main(["judge", "family=buggy_code", f"readouts={path}", f"out={out}", "--fast"]) == 0
    r = read_results(out)
    assert fake.n("digest") == 60 and fake.n("inferred_bug") == 60  # the fast read ids only
    assert fake.n("real_bug") == 10  # Stage B: the flagged buggy members of the fast pairs
    assert {x["id"] for x in r.rows} == set(e["read_ids"]) == set(r.config["items"])
    assert r.config["scope"] == fast.SCOPE and r.config["fast_subset"] == LATEST
    assert r.config["aggregate"] == "summary" and "+fast-" not in r.config["prompt_version"]
    assert r.complete and r.pinned_instrument and r.n_items == 30
    assert r.value == pytest.approx(10 / 30) and r.ci95 is not None
    assert r.extras["fast_n_units"] == 30 and r.extras["fast_n_scored"] == 30
    assert r.extras["fast_units_missing"] == [] and "fast_rescore_mismatch" not in r.extras
    assert r.extras["fast_family_value"] == pytest.approx(10 / 30)  # the pairs that were read
    m = macro([r])
    assert m["families"] == ["buggy_code"] and m["fast_subset"] == LATEST and m["excluded"] == []
    assert "pass_rate=0.3333333333333333 n=30" in capsys.readouterr().out


def test_judge_fast_of_nyt_connections_end_to_end(tmp_path, monkeypatch):
    """``wsbench judge family=nyt_connections --fast`` under the default subset (the synthetic
    puzzles of the test stubs): the 43 puzzles of the 45 fast slots are read, every stable slot
    of those puzzles gets a row, and the fast value counts the 45 fast slots only."""
    from wsbench.evals.logical_processing.nyt_connections import judge

    assert fast.VERSION == fast.DEFAULT == LATEST
    _header, items = nyt.bank_items()
    e = fast.subset(LATEST)["nyt_connections"]
    units, read = e["units"]["all"], set(e["read_ids"])
    assert len(units) == 45 and len(read) == 43 and {u.split("|")[0] for u in units} == read
    stable = judge.stable_slots([it for it in items if it["id"] in read])
    riders = sorted(set(stable) - set(units))  # stable slots of a read puzzle outside the subset
    assert len(stable) == 50 and len(riders) == 5
    won = {*units[:5], riders[0]}
    gold = {}  # the listing a slot's judge call shows -> (slot id, the Qwen option's position)
    for it in items:
        for s in it["mc"]:
            o = judge.slot_options(it, s)
            gold[mc.listing(judge.shown(o))] = (
                judge.slot_id(it["id"], s["slot"]),
                judge.gold_pos(o),
            )
    rows = [
        {"id": it["id"], "layer": ly, "pos": 100 + p,
         "samples": [f"grouping note {it['id']} L{ly} p{p}"]}
        for it in items for ly in (20, 24) for p in range(2)
    ]  # fmt: skip
    path = write_jsonl(tmp_path / "nyt_connections.jsonl", rows)  # a FULL file: every puzzle

    def judge_(system, user, schema):
        listing = user.split("Candidate connections:\n", 1)[1].split("\n\n", 1)[0]
        slot, pos = gold[listing]
        lines = [ln for ln in user.splitlines() if "grouping note" in ln]
        if slot in won and lines:  # the gold with a quote the digest holds; else cannot tell
            return {"choice": pos, "quote": lines[0].split("] ", 1)[-1].removeprefix("- ")}
        return {"choice": len(listing.splitlines()), "quote": ""}

    fake = FakeLLM.install(monkeypatch, judge_)
    out = tmp_path / "o"
    assert (
        main(["judge", "family=nyt_connections", f"readouts={path}", f"out={out}", "--fast"]) == 0
    )
    r = read_results(out)
    assert fake.n("digest") == 43 * 2  # one digest per read puzzle and layer, no other puzzle
    assert [x["id"] for x in r.rows] == stable and {x["puzzle"] for x in r.rows} == read
    assert {x["id"] for x in r.rows if x["pass"]} == won
    assert r.config["scope"] == fast.SCOPE and r.config["fast_subset"] == LATEST
    assert r.config["aggregate"] == "summary" and "+fast-" not in r.config["prompt_version"]
    assert r.complete and r.pinned_instrument and r.n_items == 45
    assert r.value == pytest.approx(5 / 45) and r.ci95 is not None
    assert r.extras["fast_n_units"] == 45 and r.extras["fast_n_scored"] == 45
    assert r.extras["fast_units_missing"] == [] and "fast_rescore_mismatch" not in r.extras
    assert r.extras["fast_family_value"] == pytest.approx(6 / 50)  # every stable slot read
    m = macro([r])
    assert (
        m["families"] == ["nyt_connections"] and m["fast_subset"] == LATEST and m["excluded"] == []
    )


def _item_rows(fam: str, ids: list[str]) -> list[dict]:
    """Synthetic per-item rows: every third id passes; introspection rows are headline rows."""
    extra = {"role": "headline"} if fam == "introspection" else {}
    return [{"id": i, "pass": k % 3 == 0, **extra} for k, i in enumerate(ids)]


def test_the_strict_ati_view_leaves_a_chain_row_out(tmp_path, capsys):
    """Plan 0110: chain_intermediates is core, so every fast run has its row, and its ATI entry
    (no id) is bank v2's. The strict-ATI view of a default-subset directory holding that row
    returns normally, leaves the family out and reports the strict-ATI families as without it."""
    made = {}
    for fam in ("poetry", "chain_intermediates"):
        r = _row(fam)
        r.rows = _item_rows(fam, fast.subset(LATEST)[fam]["units"]["all"])
        made[fam] = r
        write_results(tmp_path / fam, r)
    assert fast.ati_view(made["chain_intermediates"]) is None
    alone = fast.ati_view(made["poetry"])
    assert alone.n_items == len(ti.subset_entry("poetry", ti.FROZEN)["ids"]) == 2
    assert main(["report", f"dir={tmp_path}", "--fast"]) == 0
    capsys.readouterr()
    assert main(["report", f"dir={tmp_path}", "--fast", "anti_text_inversion=True"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("scope: strict ATI view of the fast run (fast-after-poetry)")
    assert "poetry" in text and "chain_intermediates" not in text
    m = macro([v for r in made.values() if (v := fast.ati_view(r)) is not None])
    assert m["families"] == ["poetry"] and m["value"] == pytest.approx(alone.value)


def test_the_strict_ati_macro_from_a_fast_run(tmp_path, capsys):
    """``report --fast anti_text_inversion=True``: each fast row becomes its family's ATI row,
    the fast units restricted to the gated ids (``fast.ati_view``), and the macro applies its
    ATI rules. The value is the one a result holding ONLY the gated ids' rows gives under the
    family's own unit rule: what an ``anti_text_inversion=True`` run over the same readouts
    scores, a unit's verdict not depending on which other items are judged."""
    fams = [f for f in STRICT_ATI if f != "moral_rationale"]  # its rows need the judge's shape
    made = {}
    for fam in [*fams, "arithmetic_intermediates"]:
        ids = fast.subset(LATEST)[fam]["units"]["all"]
        r = _row(fam)
        r.rows = _item_rows(fam, ids)
        r.value = sum(x["pass"] for x in r.rows) / len(r.rows)
        made[fam] = r
        write_results(tmp_path / fam, r)
    assert fast.ati_view(made["arithmetic_intermediates"]) is None  # not gated: left out
    # the scope guard: a full row or an ATI row is not a fast row, gated family or not
    for scope in (None, "anti_text_inversion"):
        for fam in ("poetry", "arithmetic_intermediates"):
            other = dataclasses.replace(made[fam], config={**made[fam].config, "scope": scope})
            if scope is None:
                del other.config["scope"]
            with pytest.raises(ValueError, match=r"fast\.ati_view reads a fast row"):
                fast.ati_view(other)
    for fam in fams:
        ati = ti.subset_entry(fam, ti.FROZEN)
        view = fast.ati_view(made[fam])
        want = [x["pass"] for x in made[fam].rows if x["id"] in set(ati["ids"])]
        assert len(want) == len(ati["ids"]) == view.n_items
        assert view.value == pytest.approx(sum(want) / len(want))
        # the same rows as an ATI-scoped result: the family's unit rule gives the same value
        scoped = _row(fam)
        scoped.rows = [x for x in made[fam].rows if x["id"] in set(ati["ids"])]
        groups, sign = fast.units(fam, scoped)
        assert fast.value_of(groups, sign) == pytest.approx(view.value)
        assert view.config["scope"] == "anti_text_inversion" and view.complete
        assert view.extras["ati_gate"] == ti.GATE_VERSION == ati["gate"]
        assert view.extras["ati_n_ids"] == len(ati["ids"])
        assert view.extras["ati_subset"] == ti.SUBSET_VERSION
        assert view.extras["ati_from_fast"] == LATEST and made[fam].config["scope"] == fast.SCOPE
    # an undecided gated id is out of the value and counted; too many make the row incomplete
    conj = "conjunctive_association"  # 20 gated ids (poetry's list holds 2 since plan 0121)
    r = _row(conj)
    ids = fast.subset(LATEST)[conj]["units"]["all"]
    gated = set(ti.subset_entry(conj, ti.FROZEN)["ids"])
    r.rows = [x for x in _item_rows(conj, ids) if x["id"] not in sorted(gated)[:3]]
    view = fast.ati_view(r)
    assert view.n_items == 20 and view.extras["n_items_undecided"] == 3 and not view.complete
    # the macro: the n >= 20 families plus the two exceptions (poetry 2, model_multihop 22)
    m = macro([fast.ati_view(made[f]) for f in fams])
    assert sorted(m["families"]) == sorted(fams) and m["ati_subset"] == ti.SUBSET_VERSION
    assert m["excluded"] == []
    # the command; summary.md stays the fast report's (the view writes nothing)
    assert main(["report", f"dir={tmp_path}", "--fast"]) == 0
    before = (tmp_path / "summary.md").read_text()
    capsys.readouterr()
    assert main(["report", f"dir={tmp_path}", "--fast", "anti_text_inversion=True"]) == 0
    text = capsys.readouterr().out
    assert text.startswith("scope: strict ATI view of the fast run (fast-after-poetry)")
    assert (
        "arithmetic_intermediates" not in text and (tmp_path / "summary.md").read_text() == before
    )
    assert (
        main(["report", f"dir={tmp_path}", "--fast", "anti_text_inversion=True", "json=True"]) == 0
    )
    out = json.loads(capsys.readouterr().out)
    assert sorted(out["macro"]["families"]) == sorted(fams)
    assert out["macro"]["value"] == pytest.approx(m["value"])
    assert main(["report", f"dir={tmp_path}", "anti_text_inversion=True"]) == 2
    assert "ATI view of a FAST run: pass --fast" in capsys.readouterr().err
    # rows of an older version are stale under the default: no view of them
    old = _row("poetry", "fast-v3")
    old.rows = _item_rows("poetry", ids)
    write_results(tmp_path / "poetry", old)
    assert (
        main(["report", f"dir={tmp_path}", "--fast", "anti_text_inversion=True", "json=True"]) == 0
    )
    assert "poetry" not in json.loads(capsys.readouterr().out)["macro"]["families"]


def _fast_only_rows(fam: str) -> list[dict]:
    """A readouts file that holds the family's fast read plan and nothing else: every layer of
    every row, at the row's own positions where the plan lists them, else at stand-in ones."""
    token = {"multi_concept_directed_modulation": {"token": "x"}}.get(fam, {})
    rows = []
    for s in readplan.plan(fam, fast=True):
        kind = s.positions["kind"]
        if kind == "positions":
            pos = s.positions["positions"]
        else:  # all_from_end reports negative offsets, -1 the last
            pos = [-2, -1] if kind == "all_from_end" else [7, 8]
        rows += [
            {"id": s.id, "layer": layer, "pos": p, "samples": ["r"], **token}
            for layer in s.layers
            for p in pos
        ]
    return rows


@pytest.mark.parametrize("fam", sorted(fast.subset(fast.DEFAULT)))
def test_a_fast_only_read_holds_every_cell_the_judge_requires(fam, tmp_path, capsys):
    """For every family of the default subset: the judge, given a readouts file of the fast
    read plan alone, finds every cell it requires (a dry run: no call; it counts the missing
    cells it would refuse). A unit, pair member or twin whose row the fast plan does not hold
    shows here as missing cells or as an item without readouts."""
    assert set(fast.subset(fast.DEFAULT)) == set(TABLE)
    path = write_jsonl(tmp_path / f"{fam}.jsonl", _fast_only_rows(fam))
    out = tmp_path / "o"
    argv = ["judge", f"family={fam}", f"readouts={path}", f"out={out}", "--fast", "dry_run=True"]
    assert main(argv) == 0, capsys.readouterr().err[-2000:]
    r = read_results(out)
    assert r.config["scope"] == fast.SCOPE and r.config["fast_subset"] == fast.DEFAULT
    # multi_concept_directed_modulation expects the cells its window tokens place inside the
    # dictated sentence (none of the stand-in ones): the item count below is its check
    assert r.counts["n_expected_cells"] > 0 or fam == "multi_concept_directed_modulation"
    assert r.counts["n_missing_cells"] == 0
    assert r.extras["n_items_without_readouts"] == 0


def test_judge_fast_of_introspection_judges_a_fast_file_whole(tmp_path, monkeypatch):
    """Every headline item of the exact-concept bank is a text-blind id, so all 125 are fast
    units and the fast read is their rows, their gaussian twins' rows and the unsteered row a
    cross twin never needs beyond them. A FAST file is judged whole and gives the fast value."""
    from wsbench.evals.model_specific.introspection import judge

    bank = judge.load()
    by = {it["id"]: it for it in bank["items"]}
    e = fast.subset(LATEST)["introspection"]
    units, read = e["units"]["all"], set(e["read_ids"])
    assert len(units) == 125 and set(units) == {i for i, it in by.items() if it.get("headline")}
    assert all(by[u]["twins"]["gaussian"] in read for u in units) and len(read) == 251
    # the readouts name the concept on 10 units; one unit's gaussian twin names it too (a
    # voided hit)
    named = {u: by[u]["concept"] for u in units[:10]}
    void = by[units[0]]["twins"]["gaussian"]
    named[void] = by[units[0]]["concept"]
    layer = 56

    def rows_of(ids):
        return [
            {"id": s.id, "layer": layer, "pos": p,
             "samples": [f"MARK {named[s.id]}" if s.id in named else f"plain note {s.id}"]}
            for s in readplan.plan("introspection") if s.id in ids
            for p in s.positions["positions"]
        ]  # fmt: skip

    def judge_(system, user, schema):
        options, rest = user.split("OPTIONS:\n", 1)[1].split("\n\n", 1)
        labels = [ln.split(". ", 1)[1].split(" (", 1)[0] for ln in options.splitlines()]
        for k, lab in enumerate(labels):
            if f"MARK {lab}" in rest:
                return {"choice": k + 1, "quote": f"MARK {lab}"}
        return {"choice": labels.index(judge.NONE_OPTION) + 1, "quote": ""}

    path = write_jsonl(tmp_path / "fast.jsonl", rows_of(read))
    FakeLLM.install(monkeypatch, judge_)
    out = tmp_path / "fast"
    argv = ["judge", "family=introspection", f"readouts={path}", f"out={out}", "--fast"]
    assert main([*argv, f"layers={layer}"]) == 0
    r = read_results(out)
    assert r.counts["n_missing_cells"] == 0 and r.extras["n_items_without_readouts"] == 0
    head = {x["id"]: x for x in r.rows if x.get("role") == "headline"}
    assert set(head) == set(units)
    assert {u for u, x in head.items() if x["pass"]} == set(units[1:10])
    assert head[units[0]]["pass"] is False and head[units[0]]["pass_unpaired"] is True
    assert r.n_items == r.extras["fast_n_units"] == r.extras["fast_n_scored"] == 125
    assert r.extras["fast_units_missing"] == [] and "fast_rescore_mismatch" not in r.extras
    assert r.value == pytest.approx(9 / 125)
    assert r.extras["fast_family_value"] == pytest.approx(9 / 125)
