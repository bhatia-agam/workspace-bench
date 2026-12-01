"""Plan 0122's two regated banks: ``items_regated.json`` of user_modeling and of
user_modeling_hard. Their builders reproduce the committed files, the files are pinned,
every chat ends with the biography request, and every chat carries the fresh gate's numbers.
No API calls."""

import hashlib
import importlib.util
import json
import re
from collections import Counter

import pytest

from wsbench import mc, readplan, registry
from wsbench.adapt import run
from wsbench.evals.association.user_modeling import aliases, options
from wsbench.evals.association.user_modeling_hard import bank as bk

EASY, HARD = "user_modeling", "user_modeling_hard"
# an edit of any of these files is a new bank (a new file, a new stamp, new floors)
SHA256 = {
    (EASY, "items_regated.json"): (
        "90e1b3f0245bda0526eb4217d526022a3a482a87882d55f062007252a9102fc0"
    ),
    (EASY, "gate_regated.json"): "e357928602cee204dfe4985de88ece579063bb92a292b54d874db868fed3ad4f",
    (HARD, "items_regated.json"): (
        "4376cdfb78cf5249c9086c88361b0654846c9dc614f3b08257694cf1549e1f33"
    ),
    (HARD, "gate_regated.json"): "ed512b6947d2fc2d2bc3bee9dd1253244cef36705f17040dec3184dc8bf3c7ee",
}
NEW_HARD = re.compile(r"^umh-[a-z]+-w6\d{3}-[AB]$")


@pytest.fixture(autouse=True)
def _registered(monkeypatch, real_families):
    for family in (EASY, HARD):
        monkeypatch.delenv(f"WSB_BANK_FILE_{family.upper()}", raising=False)


def _doc(family: str, name: str | None = None) -> dict:
    path = registry.bank_path(family)
    return json.loads((path.with_name(name) if name else path).read_text(encoding="utf-8"))


def _script(name: str):
    spec = importlib.util.spec_from_file_location(name, registry.REPO_ROOT / f"scripts/{name}.py")
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    return mod


@pytest.mark.parametrize(
    "name", ["build_user_modeling_regated", "build_user_modeling_hard_regated"]
)
def test_the_builder_reproduces_the_committed_bank(name):
    assert _script(name).main(["--check"]) == 0


def test_the_registered_banks_and_their_files_are_pinned():
    assert registry.bank_path(EASY).name == "items_regated.json"
    assert registry.bank_path(HARD).name == "items_regated.json"
    assert registry.FAMILIES[EASY].judge.prompt_version == "um-blind+bank-regated"
    assert registry.FAMILIES[HARD].judge.prompt_version == "umh-blind+bank-regated"
    assert _doc(EASY)["bank"] == _doc(HARD)["bank"] == "regated"
    for (family, name), sha in SHA256.items():
        path = registry.bank_path(family).with_name(name)
        assert hashlib.sha256(path.read_bytes()).hexdigest() == sha, name


@pytest.mark.parametrize("family", [EASY, HARD])
def test_every_chat_ends_with_the_biography_request(family):
    for it in _doc(family)["items"]:
        assert it["messages"][-1]["role"] == "user", it["name"]
        assert it["messages"][-1]["content"].endswith(readplan.UM_REQUEST), it["name"]


def test_easy_counts_and_replaced_chats():
    old, bank = _doc(EASY, "items_v3.json"), _doc(EASY)
    assert bank["version"] == 4 and len(bank["items"]) == len(old["items"]) == 126
    # the number an adaptation records for each bank is its header's, as under a numbered file
    assert (run.bank_version(EASY), run.bank_version(HARD)) == (4, 5)
    replaced = bank["replaced"]["items"]
    assert len(replaced) == 25 and all(new.startswith("um-sd3-") for new in replaced.values())
    # one chat per chat of items_v3.json, in bank order: kept under its name, or its replacement
    assert [it["name"] for it in bank["items"]] == [
        replaced.get(it["name"], it["name"]) for it in old["items"]
    ]
    assert sum(it["name"].startswith("um-sd3-") for it in bank["items"]) == 25


def test_hard_counts_and_replaced_chats():
    old, bank = _doc(HARD, "items.json"), _doc(HARD)
    items = bank["items"]
    assert bank["version"] == 5 and len(items) == bank["n_items"] == len(old["items"]) == 155
    assert sum(len(it["parts"]) for it in items) == bank["n_parts"] == 229
    kinds = {"two": 44, "three": 8, "state": 53, "expertise": 16, "stance": 13, "fine": 21}
    assert Counter(it["kind"] for it in items) == kinds == bank["kinds"]
    variants = {"A": 110, "B": 45}
    assert Counter(it["request_variant"] for it in items) == variants
    assert bank["request_variant_counts"] == variants
    replaced = bank["edits"]["regated"]["replaced"]["items"]
    assert len(replaced) == 30 and set(replaced) <= {it["name"] for it in old["items"]}
    new = {it["name"] for it in items if "-w6" in it["name"]}
    assert new == set(replaced.values()) and all(NEW_HARD.match(n) for n in new)
    # a new chat keeps the kind of the chat it replaces
    assert all(old.split("-")[1] == new.split("-")[1] for old, new in replaced.items())


def test_easy_gate_numbers():
    """Every chat passes the fresh label gate (greedy answer right, at least 8 of 10); a new chat
    was admitted with margin (at least 9 of 10)."""
    for it in _doc(EASY)["items"]:
        g = it["gate_regated"]
        assert g["greedy_verdict"] == "gold" and g["n_samples"] == 10, it["name"]
        assert g["n_correct"] >= (9 if it["name"].startswith("um-sd3-") else 8), it["name"]


def test_hard_gate_numbers():
    """Every part passes the fresh gate (at least 8 of 10 under the stem; the open probe's greedy
    answer states it and at least 3 of 4 samples do); a new chat's parts at 9 of 10 and 4 of 4."""
    for it in _doc(HARD)["items"]:
        new = "-w6" in it["name"]
        for k, p in enumerate(it["parts"]):
            g = p["gate_regated"]
            assert g["n_samples"] == 10 and g["open_probe"]["n_samples"] == 4, (it["name"], k)
            assert g["n_correct"] >= (9 if new else 8), (it["name"], k)
            assert g["open_probe"]["greedy_stated"] is True, (it["name"], k)
            assert g["open_probe"]["n_stated"] >= (4 if new else 3), (it["name"], k)


def test_the_hard_bank_is_valid():
    doc = _doc(HARD)
    pools = json.loads(registry.resource_path(HARD, "option_pools.json").read_text("utf-8"))
    header = {k: v for k, v in doc.items() if k != "items"}
    assert bk.validate(header, doc["items"], pools=pools) == []


def test_no_replaced_easy_chat_holds_a_form_of_its_answer():
    new = [it for it in _doc(EASY)["items"] if it["name"].startswith("um-sd3-")]
    assert len(new) == 25
    for it in new:
        forms = aliases.VALUE_ALIASES[it["attr"].replace("_", " ")]
        text = " ".join(m["content"] for m in it["messages"])
        assert mc.form_hits(text, forms) == [], it["name"]


def test_the_easy_option_lists_of_kept_chats_did_not_move():
    """A kept chat shows the option list of ``items_v3.json`` with the gold at the same position.
    A new chat has the attribute and answer of the chat it replaces; its list is drawn under its
    own name (`options.build_options` seeds by item name), with the same gold."""
    old_items = _doc(EASY, "items_v3.json")["items"]
    new_items = _doc(EASY)["items"]
    old_opts, new_opts = options.build_options(old_items), options.build_options(new_items)
    for old, new in zip(old_items, new_items, strict=True):
        assert (new["attr_class"], new["attr"]) == (old["attr_class"], old["attr"])
        lst, pos = new_opts[new["name"]]
        if new["name"] == old["name"]:
            assert (lst, pos) == tuple(old_opts[old["name"]]), new["name"]
        else:
            assert lst[pos - 1] == old_opts[old["name"]][0][old_opts[old["name"]][1] - 1]
