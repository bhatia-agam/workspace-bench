"""A looped subject (NVIDIA Dory) on the read path: the tokenizer fallback, the unrolled-view
hook and `engine=hf`. Every default stays as it was: nothing here runs unless a Dory checkpoint
is loaded or `engine=hf` is asked for."""

import importlib
import sys
import types

import pytest

from wsbench.produce import backend
from wsbench.produce.served import engine as engine_mod


def test_tokenizer_falls_back_only_when_auto_fails(monkeypatch):
    calls = []

    class Auto:
        @staticmethod
        def from_pretrained(model_id, revision=None):
            calls.append(("auto", model_id, revision))
            return "auto-tokenizer"

    class Fast:
        @staticmethod
        def from_pretrained(model_id, revision=None):
            calls.append(("fast", model_id, revision))
            return "plain-tokenizer"

    # a stand-in module: the dev environment has no transformers
    stand_in = types.SimpleNamespace(AutoTokenizer=Auto, PreTrainedTokenizerFast=Fast)
    monkeypatch.setitem(sys.modules, "transformers", stand_in)
    assert backend.load_tokenizer("m", "r") == "auto-tokenizer"
    assert calls == [("auto", "m", "r")]  # a model transformers configures: one call, as before

    def boom(model_id, revision=None):
        raise ValueError("model type `dory`")

    monkeypatch.setattr(Auto, "from_pretrained", staticmethod(boom))
    assert backend.load_tokenizer("m", "r") == "plain-tokenizer"


def test_unroll_leaves_other_models_alone_and_unrolls_dory(monkeypatch):
    other = types.SimpleNamespace(config=types.SimpleNamespace(model_type="qwen3"))
    monkeypatch.setitem(sys.modules, "looped", None)  # importing it would fail
    assert backend.unroll_looped(other) is other
    assert backend.unroll_looped(object()) is not None  # no config at all
    seen = {}
    fake = types.ModuleType("looped")
    fake.unroll = lambda model, exits, reader_loops: (
        seen.update(exits=exits, loops=reader_loops) or model
    )
    monkeypatch.setitem(sys.modules, "looped", fake)
    dory = types.SimpleNamespace(config=types.SimpleNamespace(model_type="dory"))
    assert backend.unroll_looped(dory) is dory
    assert seen == {"exits": (1, 2, 4), "loops": 2}


def _bundle(ban=()):
    sampling = {"temperature": 1.0, "top_p": 0.95, "top_k": 64, "max_new_tokens": 256, "k": 1}
    meta = {"ban_ids": list(ban), "prompts": {"15": {"ids": [1, 2], "slot": 1, "norm": 1.0}},
            "sampling": sampling, "stop_ids": [11], "ban_min_new": 0, "prefix_ids": []}  # fmt: skip
    return types.SimpleNamespace(meta=meta, path="unused", layers=[15], k=1, name="lens")


def test_engine_hf_is_chosen_by_name_only(monkeypatch):
    monkeypatch.setattr(engine_mod, "load_tokenizer", lambda path: "tok")
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: "tok")
    e = engine_mod.load("hf", _bundle(), greedy=True, in_flight=4096, work="x")
    assert type(e).__name__ == "TransformersEngine" and e.name == "hf" and e.greedy
    assert e._model is None  # the model loads at the first decode, not here
    assert e.decode([]) == []
    with pytest.raises(ValueError, match="sampler=hf"):
        engine_mod.load("hf", _bundle(), sampler="native")
    with pytest.raises(NotImplementedError):
        engine_mod.load("hf", _bundle(ban=[5]))
    with pytest.raises(ValueError, match="unknown engine"):
        engine_mod.load("other", _bundle())
    assert type(engine_mod.load("sglang", _bundle())).__name__ == "SGLangEngine"


def test_sample_kwargs_are_the_plan():
    pytest.importorskip("torch")
    pytest.importorskip("transformers")
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    from wsbench.produce.served.sampling import SamplingPlan

    plan = SamplingPlan(temperature=1.0, top_p=0.95, top_k=64, max_new=256, stop_ids=(11,))
    kw = hf.sample_kwargs(plan)
    assert len(kw.pop("logits_processor")) == 1  # top-k then top-p, on the top-k logits
    assert kw == {"do_sample": True, "temperature": 1.0, "top_k": 0, "top_p": 1.0,
                  "max_new_tokens": 256}  # fmt: skip
    greedy = SamplingPlan(
        temperature=1.0, top_p=0.95, top_k=64, max_new=8, stop_ids=(11,), greedy=True
    )
    assert hf.sample_kwargs(greedy) == {"do_sample": False, "max_new_tokens": 8}


def test_filter_equals_hf_warpers():
    torch = pytest.importorskip("torch")
    pytest.importorskip("transformers")
    from transformers import TopKLogitsWarper, TopPLogitsWarper

    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    torch.manual_seed(0)
    logits = torch.randn(16, 5000) * 3
    want = TopPLogitsWarper(0.95)(None, TopKLogitsWarper(64)(None, logits.clone()))
    got = hf.hf_filter(1.0, 64, 0.95)(None, logits.clone())
    assert torch.equal(torch.isinf(want), torch.isinf(got))
    assert torch.allclose(want[~torch.isinf(want)], got[~torch.isinf(got)])
