"""DeepSeek-V4 on the read path (`produce.sharded` row `deepseek_v4`, `produce.streams`): the
`flat` cell and the dequantized load (the two branches of `sharded` no other subject runs), the
logit lens through the model's own head path, the head path alone, the slot write at a block's
input in `engine=hf`, several adapters on one loaded model, equal-length batches for the model
continuation. Runs on the CPU with a tiny random model of the real class. Every default stays
as it was: nothing here runs for a model without a row."""

import importlib
import json
import sys
import types
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")
if not hasattr(transformers, "DeepseekV4ForCausalLM"):
    pytest.skip("this transformers release has no DeepSeek-V4 class", allow_module_level=True)

from wsbench.produce import backend, sharded, streams  # noqa: E402
from wsbench.produce.methods import LogitLens  # noqa: E402

D, STREAMS, VOCAB = 32, 4, 64


class Tok:
    """Just enough tokenizer for the token lenses and the engines."""

    def convert_ids_to_tokens(self, ids):
        return [f"t{i}" for i in ids]

    def batch_decode(self, rows, skip_special_tokens=True):
        return [" ".join(f"t{i}" for i in r if i != 1) for r in rows]

    def decode(self, row, skip_special_tokens=True):
        return self.batch_decode([row])[0]

    def convert_tokens_to_ids(self, token):
        return 1


@pytest.fixture(scope="module")
def model():
    cfg = transformers.DeepseekV4Config(
        vocab_size=VOCAB, hidden_size=D, num_hidden_layers=4, num_attention_heads=4, head_dim=8,
        moe_intermediate_size=16, n_routed_experts=4, n_shared_experts=1, num_experts_per_tok=2,
        num_hash_layers=1, q_lora_rank=8, o_lora_rank=8, o_groups=2, index_head_dim=4,
        index_n_heads=2, index_topk=4, qk_rope_head_dim=4, sliding_window=8,
        compress_ratios=[0, 4, 4, 0], hc_mult=STREAMS, pad_token_id=1, eos_token_id=1,
        bos_token_id=0,
    )  # fmt: skip
    torch.manual_seed(0)
    m = transformers.DeepseekV4ForCausalLM(cfg).eval()
    with torch.no_grad():  # a fresh head collapses every stream alike: make the streams matter
        m.model.hc_head.hc_fn.normal_(0, 0.5)
        m.model.hc_head.hc_base.normal_(0, 0.5)
    return m


def _backend(model):
    return backend.Backend(
        model=model, tokenizer=Tok(), device="cpu", model_id="tiny", streams="flat"
    )


IDS = [0, 5, 9, 33, 7, 12, 40, 3, 21, 8, 50, 6]


def test_capture_is_the_flat_block_output(model):
    b = _backend(model)
    assert b.streams == "flat" and b.n_layers == 4
    seen = {}
    hook = b.blocks[2].register_forward_hook(lambda _m, _i, out: seen.update(h=out.detach()))
    got = b.capture(IDS, [2, 3], [4, 11])
    hook.remove()
    assert got[2].shape == (2, STREAMS * D) and got[3].shape == (2, STREAMS * D)
    raw = seen["h"][0, [4, 11]]  # [2, streams, d]
    assert torch.equal(got[2], raw.reshape(2, -1).float())
    # stream after stream: stream s of the cell is the slice [s * d, (s + 1) * d)
    assert torch.equal(got[2][1, D : 2 * D], raw[1, 1].float())
    assert torch.equal(streams.mean(got[2][0], D), raw[0].float().mean(0))
    # a multi-stream block output without a setting is refused, never stored as it is
    plain = backend.Backend(model=model, tokenizer=Tok(), device="cpu", model_id="tiny")
    with pytest.raises(RuntimeError, match="streams"):
        plain.capture(IDS, [2], [4])


def test_logit_lens_at_the_final_block_is_the_models_logits(model):
    b = _backend(model)
    with torch.no_grad():
        logits = model(torch.tensor([IDS])).logits[0]
    cells = b.capture(IDS, [3], [2, 7, 11])[3]
    lens = LogitLens(k=5)
    lens.bind(b)
    for row, pos in zip(cells, [2, 7, 11], strict=True):
        with torch.no_grad():
            x = b.final_norm(sharded.head_vector(model, row, "flat"))
            mine = x.float() @ b.unembed.float().T
            out = lens.read(row, 3)
        assert torch.allclose(mine, logits[pos], atol=1e-5)
        want = torch.topk(logits[pos], 5)
        assert out.tokens == [f"t{i}" for i in want.indices.tolist()]
    # the collapse is the model's own gated sum of the streams, not their plain mean
    with torch.no_grad():
        own = sharded.head_vector(model, cells[0], "flat").float()
    assert own.shape == (D,)
    assert not torch.allclose(own, streams.mean(cells[0], D), atol=1e-3)


def test_jacobian_lens_reads_the_stream_mean_of_a_flat_cell(model):
    from wsbench.produce.methods import RLens, stream_mean

    b = _backend(model)
    cell = b.capture(IDS, [2], [5])[2][0]
    assert torch.equal(stream_mean(b, cell, D), streams.mean(cell, D))
    assert stream_mean(b, cell, STREAMS * D) is cell  # a lens as wide as the cell reads it whole
    one = backend.Backend(model=None, tokenizer=None, device="cpu", model_id="x")
    assert stream_mean(one, cell, D) is cell  # a plain residual is never averaged
    lens = RLens(k=3)
    lens._b, lens._jac, lens._w_u = b, torch.eye(D).repeat(4, 1, 1), b.unembed.float()
    with torch.no_grad():
        want = b.final_norm(streams.mean(cell, D)).float() @ b.unembed.float().T
        got = lens.read(cell, 2)
    assert got.tokens == [f"t{i}" for i in torch.topk(want, 3).indices.tolist()]


def test_head_folder_reads_token_lenses_without_the_blocks(model, tmp_path, monkeypatch):
    files = tmp_path / "tok"
    files.mkdir()
    (files / "tokenizer.json").write_text("{}")
    folder = streams.save_head(model, tmp_path / "head", files)
    assert streams.is_head(folder) and (folder / "tokenizer.json").is_file()
    assert "quantization_config" not in json.loads((folder / "config.json").read_text())
    monkeypatch.setattr(backend, "load_tokenizer", lambda *a, **k: Tok())
    b = backend.Backend.load(str(folder), device="cpu")  # the head, not a 531 GiB load
    assert isinstance(b.model, streams.Head) and b.streams == "flat" and b.n_layers == 0
    full = _backend(model)
    cell = full.capture(IDS, [1, 3], [5])
    lens_full, lens_head = LogitLens(k=5), LogitLens(k=5)
    lens_full.bind(full)
    lens_head.bind(b)
    for layer in (1, 3):
        with torch.no_grad():
            a, c = lens_full.read(cell[layer][0], layer), lens_head.read(cell[layer][0], layer)
        assert a.tokens == c.tokens and a.scores == pytest.approx(c.scores, abs=1e-4)
    with pytest.raises(RuntimeError, match="head path only"):
        b.capture(IDS, [1], [0])


def test_models_without_a_row_are_left_alone(tmp_path):
    (tmp_path / "config.json").write_text(json.dumps({"model_type": "qwen3"}))
    assert sharded.setting(str(tmp_path)) is None and not streams.is_head(tmp_path)
    plain = types.SimpleNamespace(config=types.SimpleNamespace(model_type="qwen3"))
    assert streams.plain(plain).__enter__() is None  # no adapter: a null context
    glm, v4 = sharded.SUBJECTS["glm5_next"], sharded.SUBJECTS["deepseek_v4"]
    # the fields this subject adds default to what the other row had
    assert (glm.shared, glm.equal_length, glm.prefill_square, glm.cached_loop) == (
        False,
        False,
        0,
        False,
    )
    assert glm.generate_attention == ""
    assert (
        v4.streams == "flat" and v4.dequantize and v4.equal_length and v4.shared and v4.cached_loop
    )
    (tmp_path / "config.json").write_text(json.dumps({"model_type": "deepseek_v4"}))
    assert sharded.setting(str(tmp_path)) is v4


def test_dequantized_load_is_as_the_lens_was_trained_and_once_per_process(
    tmp_path, monkeypatch, model
):
    cfg = model.config.to_dict()
    cfg["quantization_config"] = {
        "quant_method": "fp8",
        "scale_fmt": "ue8m0",
        "weight_block_size": [128, 128],
        "activation_scheme": "dynamic",
    }
    (tmp_path / "config.json").write_text(json.dumps(cfg))
    on_disk = 159_609_485_896  # the release's index: 149 GiB of FP8 / FP4 files
    (tmp_path / "model.safetensors.index.json").write_text(
        json.dumps({"metadata": {"total_size": on_disk}})
    )
    calls = []

    def from_pretrained(model_id, **kw):
        calls.append(kw)
        return model, {"missing_keys": [], "mismatched_keys": [], "unexpected_keys": []}

    monkeypatch.setattr(transformers.DeepseekV4ForCausalLM, "from_pretrained", from_pretrained)
    monkeypatch.setattr(sharded, "_LOADED", {})
    props = types.SimpleNamespace(total_memory=268 << 30)
    monkeypatch.setattr(torch.cuda, "get_device_properties", lambda i: props)
    monkeypatch.setattr(torch.cuda, "device_count", lambda: 8)
    monkeypatch.setattr(backend, "load_tokenizer", lambda *a, **k: Tok())
    b = backend.Backend.load(
        str(tmp_path), dtype="bfloat16", revision="0" * 40
    )  # as `capture` does
    assert b.model is model and b.streams == "flat" and b.device == "cpu"
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    bundle = tmp_path / "bundle"
    bundle.mkdir()
    (bundle / "lens.json").write_text(json.dumps({"weights": str(tmp_path)}))
    # a `shared` subject: the engine's model is the capture's, not a second load of its own
    assert hf.load_model(bundle, "cuda") is model
    assert sharded.load(str(tmp_path)) is model and len(calls) == 1
    kw = calls[0]
    q = kw["quantization_config"]
    assert q.dequantize and q.scale_fmt == "ue8m0" and list(q.weight_block_size) == [128, 128]
    assert kw["dtype"] == torch.bfloat16 and kw["device_map"] == "auto"
    assert kw["attn_implementation"] == "eager" and kw["experts_implementation"] == "grouped_mm"
    cap = kw["max_memory"]
    assert set(cap) == set(range(8)) and len(set(cap.values())) == 1
    # the row's memory factor gives each of 8 GPUs the 100 GiB the lens was trained under
    assert abs(cap[0] - (100 << 30)) < (1 << 20)
    with pytest.raises(SystemExit, match="bf16"):  # the general loader's rule
        backend.Backend.load(str(tmp_path), dtype="float32")


def test_two_adapters_on_one_model_and_the_base_stays_plain(model, tmp_path, monkeypatch):
    peft = pytest.importorskip("peft")
    import copy

    base = copy.deepcopy(model)
    dirs = []
    for seed in (1, 2):
        torch.manual_seed(seed)
        cfg = peft.LoraConfig(
            r=2, lora_alpha=4, target_modules=r"model\.layers\.\d+\.self_attn\.q_a_proj"
        )
        wrapped = peft.get_peft_model(copy.deepcopy(model), cfg)
        for name, p in wrapped.named_parameters():
            if "lora_B" in name:
                torch.nn.init.normal_(p, std=0.5)
        wrapped.save_pretrained(str(tmp_path / f"a{seed}"))
        dirs.append(tmp_path / f"a{seed}")
    b = backend.Backend(model=base, tokenizer=Tok(), device="cpu", model_id="tiny", streams="flat")
    before = b.capture(IDS, [3], [11])[3]
    x = torch.tensor([IDS])

    def logits(m):
        with torch.no_grad():
            return m(input_ids=x).logits[0, -1]

    one = streams.mount(base, dirs[0])
    l1 = logits(one)
    two = streams.mount(base, dirs[1])
    assert two is one and len(one.peft_config) == 2  # one wrapper, two adapters
    l2 = logits(two)
    assert not torch.allclose(l1, l2, atol=1e-4)  # the second adapter is the active one
    assert torch.allclose(logits(streams.mount(base, dirs[0])), l1, atol=1e-6)  # and back
    # the capture runs the base model, whatever is mounted
    assert torch.equal(b.capture(IDS, [3], [11])[3], before)
    with streams.plain(base):
        assert torch.allclose(logits(base), logits(model), atol=1e-6)
    assert torch.allclose(logits(one), l1, atol=1e-6)  # the adapter is active again afterwards
    streams._PEFT.pop(id(base), None)


def _bundle(slot_block=1, k=1, greedy_len=6):
    prompt = {"ids": [0, 5, 9, 33, 7, 12, 40, 3], "slot": 3, "norm": 50.0}
    meta = {"ban_ids": [], "prompts": {"2": prompt},
            "sampling": {"temperature": 1.0, "top_p": 0.95, "top_k": 8,
                         "max_new_tokens": greedy_len, "k": k},
            "stop_ids": [1], "ban_min_new": 0, "prefix_ids": []}  # fmt: skip
    if slot_block is not None:
        meta |= {"inject": "block_input", "inject_block": slot_block}
    return types.SimpleNamespace(meta=meta, path=Path("unused"), layers=[2], k=k, name="lens")


def test_engine_writes_the_slot_at_the_block_input(model, monkeypatch):
    from wsbench.produce.store import Cell

    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: Tok())
    monkeypatch.setattr(hf, "load_model", lambda path, device: model)
    torch.manual_seed(1)
    cells = [Cell(f"i{n}", 2, 0, "t", torch.randn(STREAMS * D)) for n in range(3)]
    engine = hf.TransformersEngine(_bundle(), greedy=True, device="cpu", batch=2)
    texts = engine.decode(cells)
    assert len(texts) == 3 and all(len(t) == 1 for t in texts)
    # by hand: the same prompt, the block-1 input at the slot := norm * unit(h) as [streams, d]
    p = _bundle().meta["prompts"]["2"]
    seen = {}

    def pre(_mod, args, kwargs):
        hs = args[0]
        if hs.shape[1] <= p["slot"]:
            return None
        hs = hs.clone()
        seen["before"] = hs[0, p["slot"]].clone()
        unit = cells[1].h / cells[1].h.norm()
        hs[0, p["slot"]] = (p["norm"] * unit).view(STREAMS, D)
        seen["after"] = hs[0, p["slot"]].clone()
        return (hs, *args[1:]), kwargs

    handle = model.model.layers[1].register_forward_pre_hook(pre, with_kwargs=True)
    with torch.no_grad():
        want = model.generate(input_ids=torch.tensor([p["ids"]]), do_sample=False,
                              max_new_tokens=6, eos_token_id=[1], pad_token_id=1)  # fmt: skip
    handle.remove()
    row = want[0, len(p["ids"]) :].tolist()
    end = next((i for i, t in enumerate(row) if t == 1), None)
    assert engine.tokens[1] == (row if end is None else row[: end + 1])
    assert seen["after"].shape == (STREAMS, D)
    assert abs(float(seen["after"].norm()) - 50.0) < 1e-3
    assert not torch.allclose(seen["before"], seen["after"])
    assert not model.model.layers[1]._forward_pre_hooks  # no hook is left behind
    zeros = torch.zeros(1, STREAMS * D)
    with streams.slot_write(model.model.layers[1], 3, zeros, once=True) as w, torch.no_grad():
        model.generate(
            input_ids=torch.tensor([p["ids"]]),
            do_sample=False,
            max_new_tokens=4,
            eos_token_id=[1],
            pad_token_id=1,
        )
    assert w["writes"] == 1  # the prefill only: the cached decode steps hold no slot position
    with (
        pytest.raises(RuntimeError, match="not on its one prefill"),
        streams.slot_write(model.model.layers[1], 3, zeros, once=True),
    ):
        pass  # no forward at all
    # this model's first blocks are routed by token id: the embedding route cannot run it
    with pytest.raises(Exception):  # noqa: B017
        hf.TransformersEngine(_bundle(slot_block=None), greedy=True, device="cpu").decode(cells[:1])


def test_shared_kv_attention_is_the_models_own_attention(model, monkeypatch):
    x = torch.tensor([IDS, IDS[::-1]])
    with torch.no_grad():
        want = model(x).logits
        with streams.generation(model) as name:
            assert name == streams.SHARED_KV and model.config._attn_implementation == "eager"
            got = model(x).logits
            tokens = model.generate(input_ids=x, do_sample=False, max_new_tokens=6,
                                    eos_token_id=[1], pad_token_id=1)  # fmt: skip
        own = importlib.import_module(type(model).__module__).eager_attention_forward
        assert own is not streams.shared_kv_attention  # captures run the model's own
        stock = model.generate(input_ids=x, do_sample=False, max_new_tokens=6,
                               eos_token_id=[1], pad_token_id=1)  # fmt: skip
    assert torch.allclose(got, want, atol=1e-5) and torch.equal(tokens, stock)
    monkeypatch.setenv("WSB_STOCK_ATTENTION", "1")
    with streams.generation(model) as name:
        assert name == ""
    other = types.SimpleNamespace(config=types.SimpleNamespace(model_type="qwen3"))
    with streams.generation(other) as name:  # a model without a row: untouched
        assert name == ""
    with pytest.raises(ValueError, match="one shared key/value head"):
        streams.shared_kv_attention(None, torch.zeros(1, 4, 2, 8), torch.zeros(1, 4, 3, 8),
                                    torch.zeros(1, 4, 3, 8), None, 1.0)  # fmt: skip


def test_sample_is_generate_for_one_length_batches(model, monkeypatch):
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    x = torch.tensor([IDS, IDS[::-1], [0, 9, 9, 4, 4, 2, 8, 7, 7, 3, 5, 6]])
    kw = {"input_ids": x, "max_new_tokens": 9, "eos_token_id": [1], "pad_token_id": 1}
    with torch.no_grad():
        want = model.generate(do_sample=False, **kw)[:, x.shape[1] :]
        got = streams.sample(model, x, max_new=9, stop=[1])
    assert got.tolist() == want[:, : got.shape[1]].tolist()
    # a stop token ends a row, which is then padded with it; the loop ends when all rows have
    with torch.no_grad():
        first = streams.sample(model, x, max_new=9, stop=[int(got[0, 2])])
    assert first[0, 2:].tolist() == [int(got[0, 2])] * (first.shape[1] - 2)
    with torch.no_grad():
        stops = sorted({int(t) for t in got[:, 0]})
        assert streams.sample(model, x, max_new=9, stop=stops).shape == (3, 1)
    # sampling: the same filter, then one multinomial draw per row and step, as `generate` does
    warp = hf.hf_filter(1.0, 8, 0.95)
    with torch.no_grad():
        torch.manual_seed(5)
        mine = streams.sample(model, x, max_new=6, stop=[1], warp=warp)
        torch.manual_seed(5)
        theirs = model.generate(
            do_sample=True,
            temperature=1.0,
            top_k=0,
            top_p=1.0,
            logits_processor=warp,
            **(kw | {"max_new_tokens": 6}),
        )[:, x.shape[1] :]
    assert mine.tolist() == theirs[:, : mine.shape[1]].tolist()
    assert streams.own_loop()
    monkeypatch.setenv("WSB_HF_GENERATE", "1")
    assert not streams.own_loop()


def test_sample_on_a_plain_model_from_ids_and_from_embeddings():
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    cfg = transformers.LlamaConfig(
        vocab_size=64,
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=4,
        pad_token_id=1,
        eos_token_id=1,
        bos_token_id=0,
    )
    torch.manual_seed(3)
    plain = transformers.LlamaForCausalLM(cfg).eval()
    x = torch.tensor([[0, 5, 9, 33, 7], [0, 8, 8, 2, 40]])
    e = plain.get_input_embeddings()(x)
    kw = {
        "attention_mask": torch.ones_like(x),
        "max_new_tokens": 8,
        "eos_token_id": [1],
        "pad_token_id": 1,
    }
    with torch.no_grad():
        want = plain.generate(input_ids=x, do_sample=False, **kw)[:, x.shape[1] :]
        from_ids = streams.sample(plain, x, max_new=8, stop=[1])
        from_embeds = streams.sample(plain, embeds=e, max_new=8, stop=[1])
    assert from_ids.tolist() == want[:, : from_ids.shape[1]].tolist() == from_embeds.tolist()
    warp = hf.hf_filter(1.0, 8, 0.95)
    with torch.no_grad():
        torch.manual_seed(7)
        mine = streams.sample(plain, embeds=e, max_new=6, stop=[1], warp=warp)
        torch.manual_seed(7)
        theirs = plain.generate(
            inputs_embeds=e,
            do_sample=True,
            temperature=1.0,
            top_k=0,
            top_p=1.0,
            logits_processor=warp,
            **(kw | {"max_new_tokens": 6}),
        )
    assert mine.tolist() == theirs[:, : mine.shape[1]].tolist()


def test_engine_uses_the_loop_for_any_subject_whose_row_says_so(monkeypatch):
    from wsbench.produce.store import Cell

    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    cfg = transformers.LlamaConfig(
        vocab_size=64,
        hidden_size=32,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=4,
        pad_token_id=1,
        eos_token_id=1,
        bos_token_id=0,
    )
    torch.manual_seed(4)
    plain = transformers.LlamaForCausalLM(cfg).eval()
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: Tok())
    monkeypatch.setattr(hf, "load_model", lambda path, device: plain)
    cells = [Cell(f"i{n}", 2, 0, "t", torch.randn(32)) for n in range(3)]
    calls = []
    real = streams.sample
    monkeypatch.setattr(streams, "sample", lambda *a, **k: calls.append(sorted(k)) or real(*a, **k))
    stock = hf.TransformersEngine(_bundle(slot_block=None), greedy=True, device="cpu", batch=8)
    stock.decode(cells)
    assert calls == []  # no row for this model type: `generate`, as before
    monkeypatch.setitem(
        sharded.SUBJECTS, "llama", sharded.Sharded("LlamaForCausalLM", cached_loop=True)
    )
    looped = hf.TransformersEngine(_bundle(slot_block=None), greedy=True, device="cpu", batch=8)
    looped.decode(cells)
    assert len(calls) == 1 and "embeds" in calls[0]  # the embedding route, through the loop
    assert looped.tokens == stock.tokens
    monkeypatch.setenv("WSB_HF_GENERATE", "1")
    looped.decode(cells)
    assert len(calls) == 1 and looped.tokens == stock.tokens


def test_engine_batches_rows_of_several_layers_together(model, monkeypatch):
    from wsbench.produce.store import Cell

    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: Tok())
    monkeypatch.setattr(hf, "load_model", lambda path, device: model)
    bundle = _bundle()
    other = dict(bundle.meta["prompts"]["2"], ids=[0, 5, 9, 33, 7, 13, 40, 3])  # layer 3's prompt
    bundle.meta["prompts"]["3"] = other
    bundle.layers = [2, 3]
    torch.manual_seed(2)
    cells = [
        Cell(f"i{n}", layer, 0, "t", torch.randn(STREAMS * D)) for n, layer in enumerate([2, 3, 2])
    ]
    seen = []
    real = streams.sample

    def spy(m, ids, **kw):
        seen.append(ids.tolist())
        return real(m, ids, **kw)

    monkeypatch.setattr(streams, "sample", spy)
    together = hf.TransformersEngine(bundle, greedy=True, device="cpu", batch=8)
    together.decode(cells)
    # one call; rows sorted by layer, each with its own layer's prompt
    assert seen == [[bundle.meta["prompts"]["2"]["ids"]] * 2 + [other["ids"]]]
    alone = hf.TransformersEngine(bundle, greedy=True, device="cpu", batch=1)
    alone.decode(cells)
    assert len(seen) == 4 and together.tokens == alone.tokens  # the same readouts row by row


def test_continuation_batches_one_length_and_no_adapter(model, monkeypatch):
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: Tok())
    monkeypatch.setattr(hf, "load_model", lambda path, device: model)
    prompts = [[0, 5, 9], [0, 7, 12, 40, 3], [0, 6, 8], [0, 9, 9, 9, 2], [0, 4]]
    shapes = []
    real, sample = model.generate, streams.sample

    def spy(m, ids, **kw):
        shapes.append((tuple(ids.shape), 1))  # no mask at all: nothing is padded
        return sample(m, ids, **kw)

    monkeypatch.setattr(streams, "sample", spy)
    monkeypatch.setattr(sharded, "setting", lambda *a, **k: sharded.SUBJECTS["deepseek_v4"])
    monkeypatch.setattr(sharded, "input_device", lambda m: "cpu")
    engine = hf.TransformersContinuation(Path("unused"), device="cpu", batch=8, greedy=True,
                                         max_new_tokens=5, end_of_text="x")  # fmt: skip
    engine.decode(prompts)
    batched = [list(t) for t in engine.tokens]
    assert sorted(shapes) == [((1, 2), 1), ((2, 3), 1), ((2, 5), 1)]  # never a padded row
    # long prompts go in small batches: rows x tokens^2 stays under the row's limit
    import dataclasses

    small = dataclasses.replace(sharded.SUBJECTS["deepseek_v4"], prefill_square=30)
    monkeypatch.setattr(sharded, "setting", lambda *a, **k: small)
    shapes.clear()
    engine.decode(prompts)
    assert sorted(shapes) == [
        ((1, 2), 1),
        ((1, 5), 1),
        ((1, 5), 1),
        ((2, 3), 1),
    ]  # 30 // 25 = 1 row
    for ids, got in zip(prompts, batched, strict=True):
        with torch.no_grad():
            one = real(input_ids=torch.tensor([ids]), do_sample=False, max_new_tokens=5,
                       eos_token_id=[1], pad_token_id=1)[0, len(ids) :].tolist()  # fmt: skip
        assert got == hf.cut(one, [1])


def test_continuation_shards_by_prompt_length(tmp_path, monkeypatch):
    from wsbench.produce import read as read_mod
    from wsbench.produce.served import continuation

    prompts = [
        continuation.Prompt(f"i{n}", p, "t", list(range(p + 1))) for n in range(3) for p in range(7)
    ]
    monkeypatch.setattr(
        continuation, "prompts_of", lambda specs, tok: [p for p in prompts if p.id in specs]
    )
    monkeypatch.setattr(read_mod.st, "shard", lambda specs, i=0, n=1: sorted(specs)[i::n])
    monkeypatch.setattr(read_mod, "finish", lambda *a, **k: True)
    monkeypatch.setattr(read_mod, "one_layer", lambda j, layer: j)
    job = types.SimpleNamespace(family="fam", specs=["i0", "i1", "i2"], plan_sha="x", fast=False)

    class Engine:
        tok = None

        def __init__(self, by_length):
            self.shard_by_length, self.seen = by_length, []

        def decode(self, ids):
            self.seen.append(sorted(len(x) for x in ids))
            return ["" for _ in ids]

    by_length = [Engine(True) for _ in range(3)]
    for i, e in enumerate(by_length):
        read_mod.read_continuations(
            [job], e, tmp_path / "a", reader="r", layer=3, shard=i, shards=3
        )
    lengths = [set(e.seen[0]) for e in by_length]
    assert lengths == [{3, 6}, {1, 4, 7}, {2, 5}]  # every length in exactly one shard
    assert sum(len(e.seen[0]) for e in by_length) == len(prompts)  # and every prompt in one
    by_item = Engine(False)  # any other engine: items, as before
    read_mod.read_continuations(
        [job], by_item, tmp_path / "b", reader="r", layer=3, shard=1, shards=3
    )
    assert by_item.seen == [[1, 2, 3, 4, 5, 6, 7]]


def test_producer_skips_a_layer_the_method_cannot_read():
    from wsbench.produce.methods import Readout
    from wsbench.produce.producer import Producer
    from wsbench.produce.store import Cell, Counts

    class Method:
        name, layers = "m", None

        def read(self, h, layer):
            return None if layer == 9 else Readout(tokens=["a"], scores=[1.0])

    cells = [Cell("i", 3, 0, "t", torch.zeros(2)), Cell("i", 9, 0, "t", torch.zeros(2))]
    store_mod = importlib.import_module("wsbench.produce.store")
    lines = []
    fh = types.SimpleNamespace(write=lines.append, flush=lambda: None)
    p = Producer(backend=types.SimpleNamespace(tokenizer=None), method=Method(), store=object())
    orig = store_mod.cells_for
    store_mod.cells_for = lambda *a, **k: (cells, Counts(store=2))
    try:
        p._run_from_store("fam", [object()], fh)
    finally:
        store_mod.cells_for = orig
    assert [json.loads(x)["layer"] for x in lines] == [3]


def test_the_set_pins_the_chat_template_on_any_path(monkeypatch):
    from wsbench.adapt import subjects

    s = subjects.SUBJECTS["deepseek-v4-flash"]
    text = Path(s.chat_template).read_text(encoding="utf-8")
    monkeypatch.setenv("WSB_BANK_ROOT", "adapted/deepseek-v4-flash")
    tok = types.SimpleNamespace(chat_template=None)  # the release ships no template
    assert backend.pinned_template(tok, "/some/snapshot/dir").chat_template == text
    monkeypatch.delenv("WSB_BANK_ROOT")
    tok = types.SimpleNamespace(chat_template=None)
    assert backend.pinned_template(tok, s.hf_id, s.revision).chat_template == text


def test_bundle_script_prompts_follow_the_card():
    sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))
    try:
        script = importlib.import_module("multi_stream_bundle")
    finally:
        sys.path.pop(0)

    class CardTok:
        def __call__(self, text, add_special_tokens=False):
            return {"input_ids": [77]}

        def apply_chat_template(self, messages, **kw):
            assert "layer 26 " in messages[0]["content"] or "layer 15 " in messages[0]["content"]
            return [0, 4, 77, 5, 6]

    read = {"slot_char": "x", "slot_id": 77, "slot_position": 2, "alpha": 3.5,
            "prompt_template": "from layer {layer} of: <a>{char}</a>"}  # fmt: skip
    out = script.prompts_of(CardTok(), read, [15, 26])
    assert out == {str(k): {"ids": [0, 4, 77, 5, 6], "slot": 2, "norm": 3.5} for k in (15, 26)}
    with pytest.raises(SystemExit, match="the card says"):
        script.prompts_of(CardTok(), read | {"slot_position": 3}, [15])
    with pytest.raises(SystemExit, match="the card says"):
        script.prompts_of(CardTok(), read | {"slot_id": 78}, [15])
