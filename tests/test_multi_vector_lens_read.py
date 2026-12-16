"""A looped subject whose lens reads several vectors per cell (Thinking Machines Inkling-2-Mini
and its all-slots O-lens) on the read path. Every default stays as it was: nothing here runs
for a model that is not an Inkling-2 loop checkpoint or a bundle whose prompts list no
`slots`."""

import dataclasses
import importlib
import sys
import types

from wsbench.produce import backend, read
from wsbench.produce import store as st
from wsbench.readplan import ReadSpec


def test_prepare_looped_installs_the_view_for_inkling_only(monkeypatch):
    import pytest

    transformers = pytest.importorskip("transformers")

    configs = {
        "qwen": {"model_type": "qwen3"},
        "inkling": {
            "model_type": "inkling2_loop",
            "text_config": {
                "num_hidden_layers": 24,
                "loop_config": {"core_start": 6, "core_end": 18, "num_passes": 3},
            },
        },
    }
    monkeypatch.setattr(
        transformers.PretrainedConfig,
        "get_config_dict",
        classmethod(lambda cls, name, revision=None: (configs[name], {})),
    )
    monkeypatch.setitem(sys.modules, "looped_inkling", None)  # importing it would fail
    backend.prepare_looped("qwen")
    backend.prepare_looped("missing")  # no config to read: nothing happens
    seen = []
    fake = types.ModuleType("looped_inkling")
    fake.install = lambda shape, passes: seen.append((shape, passes))
    monkeypatch.setitem(sys.modules, "looped_inkling", fake)
    backend.prepare_looped("inkling")
    assert seen == [((6, 12, 6), 3)]


def _bundle(prompts):
    meta = {
        "ban_ids": [],
        "prompts": prompts,
        "stop_ids": [11],
        "ban_min_new": 0,
        "prefix_ids": [],
        "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 64, "max_new_tokens": 256, "k": 1},
    }
    return types.SimpleNamespace(meta=meta, path="unused", layers=[15], k=1, name="lens")


def test_engine_slot_layers(monkeypatch):
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: "tok")
    one = hf.TransformersEngine(_bundle({"15": {"ids": [1, 2], "slot": 1, "norm": 1.0}}))
    assert one.slot_layers == []  # a one-vector lens asks for nothing
    slots = {
        "15": {
            "ids": [7] * 9,
            "slot": 6,
            "norm": 16000.0,
            "slots": [[-1, 3], [5, 4], [11, 5], [15, 6]],
        },
        "19": {
            "ids": [7] * 9,
            "slot": 7,
            "norm": 16000.0,
            "slots": [[-1, 3], [5, 4], [11, 5], [17, 6], [19, 7]],
        },
    }
    many = hf.TransformersEngine(_bundle(slots))
    assert many.slot_layers == [-1, 5, 11, 17]  # a site's own vector is the cell's stored one


def test_slot_store_and_specs(tmp_path):
    store = st.Store(tmp_path, "0123456789abcdef", "bf16")
    side = read.slot_store(store)
    assert side.folder("typo") == tmp_path / "slots" / "0123456789ab" / "bf16" / "typo"
    spec = ReadSpec("typo", "a", "plain", {"kind": "all"}, [15, 19], text="x")
    (moved,) = read.slot_specs([spec], [-1, 5, 11])
    assert moved.layers == [-1, 5, 11]
    assert dataclasses.replace(moved, layers=spec.layers) == spec  # nothing else changes


def test_attach_slots_does_nothing_for_a_one_vector_engine(tmp_path):
    cells = [st.Cell("a", 15, -1, "x", None)]
    engine = types.SimpleNamespace(slot_layers=[])
    read.attach_slots(cells, [], "typo", engine, st.Store(tmp_path, "0123456789abcdef"), None)
    assert not hasattr(cells[0], "slots")
    read.attach_slots(cells, [], "typo", object(), st.Store(tmp_path, "0123456789abcdef"), None)
    assert not hasattr(cells[0], "slots")


def test_untrained_plan_layer_is_an_empty_row_only_when_asked(monkeypatch):
    import pytest

    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: "tok")
    e = hf.TransformersEngine(_bundle({"15": {"ids": [1, 2], "slot": 1, "norm": 1.0}}))
    cells = [st.Cell("a", 47, -1, "x", None)]
    monkeypatch.delenv("WSB_HF_UNTRAINED_LAYERS", raising=False)
    with pytest.raises(ValueError, match="no prompt for layers"):
        e.decode(cells)
    monkeypatch.setenv("WSB_HF_UNTRAINED_LAYERS", "empty")
    assert e.decode(cells) == [[""]]  # no model is loaded for a pack with no trained layer
    assert e.tokens == [[]]
