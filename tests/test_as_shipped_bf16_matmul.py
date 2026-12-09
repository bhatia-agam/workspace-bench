"""A subject held AS SHIPPED whose quantized matmuls run in bf16 on the dequantized weight, per
call (`produce.sharded`: row field `matmul`, `bf16_matmul`), and two checkpoints of one model
type with different rows (`VARIANTS`, row field `when`, `row_for`). CPU, a tiny random model of
the real class with transformers' own FP8 modules in it. Rows without the new fields are as
they were."""

import copy
import json
import types

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")
if not hasattr(transformers, "DeepseekV4ForCausalLM"):
    pytest.skip("this transformers release has no DeepSeek-V4 class", allow_module_level=True)

from transformers.integrations import finegrained_fp8 as fp8  # noqa: E402

from wsbench.produce import backend, sharded, streams  # noqa: E402

D, STREAMS, VOCAB = 32, 4, 64
IDS = [0, 5, 9, 33, 7, 12, 40, 3, 21, 8, 50, 6]


def _reference(weight, scale):
    """transformers' own dequantisation, the one a `dequantize=True` load applies."""
    op = fp8.Fp8Dequantize.__new__(fp8.Fp8Dequantize)
    return op._dequantize_one(weight, scale, output_dtype=torch.bfloat16)


def _fp8_bytes(shape, gen):
    b = torch.randint(0, 256, shape, generator=gen, dtype=torch.uint8)
    b[(b & 0x7F) == 0x7F] = 0x30  # the two NaN codes of e4m3
    return b.view(torch.float8_e4m3fn)


def _scale_bytes(shape, gen):
    return torch.randint(120, 131, shape, generator=gen, dtype=torch.uint8).view(
        fp8._get_ue8m0_dtype()
    )


def test_dequantized_is_transformers_own_dequantisation():
    gen = torch.Generator().manual_seed(0)
    # FP8, 128 x 128 blocks, one exponent byte per block; every byte value occurs
    w = _fp8_bytes((256, 384), gen)
    s = _scale_bytes((2, 3), gen)
    got = sharded.dequantized(w, s)
    assert got.dtype == torch.bfloat16 and torch.equal(got, _reference(w, s))
    assert torch.equal(
        got.float(), w.float() * s.float().repeat_interleave(128, 0).repeat_interleave(128, 1)
    )
    # FP4 experts: two values per byte, one scale per row and 32 columns, a leading experts axis
    w4 = torch.randint(-128, 128, (3, 16, 48), generator=gen, dtype=torch.int8)
    s4 = _scale_bytes((3, 16, 3), gen)
    got4 = sharded.dequantized(w4, s4)
    assert got4.shape == (3, 16, 96) and torch.equal(got4, _reference(w4, s4))
    assert torch.equal(sharded.dequantized(w4[1], s4[1]), got4[1])  # one expert alone
    # a float32 scale grid (not a power of two): multiplied in float32, as transformers does
    sf = torch.rand(2, 3, generator=gen) + 0.5
    assert torch.equal(sharded.dequantized(w, sf), _reference(w, sf))
    with pytest.raises(TypeError):
        sharded.dequantized(torch.zeros(4, 4), s)
    with pytest.raises(ValueError, match="scale grid"):
        sharded.dequantized(w, _scale_bytes((5, 3), gen))


def _tiny(dtype=torch.bfloat16):
    cfg = transformers.DeepseekV4Config(
        vocab_size=VOCAB, hidden_size=D, num_hidden_layers=4, num_attention_heads=4, head_dim=8,
        moe_intermediate_size=16, n_routed_experts=4, n_shared_experts=1, num_experts_per_tok=2,
        num_hash_layers=1, q_lora_rank=8, o_lora_rank=8, o_groups=2, index_head_dim=4,
        index_n_heads=2, index_topk=4, qk_rope_head_dim=4, sliding_window=8,
        compress_ratios=[0, 4, 4, 0], hc_mult=STREAMS, pad_token_id=1, eos_token_id=1,
        bos_token_id=0, expert_dtype="fp4",
    )  # fmt: skip
    cfg._experts_implementation = "eager"
    torch.manual_seed(0)
    return transformers.DeepseekV4ForCausalLM(cfg).eval().to(dtype)


@pytest.fixture(scope="module")
def pair():
    """(as shipped, dequantized): the tiny model with transformers' FP8 modules holding random
    quantized weights, and the same model with every such weight dequantized by transformers'
    own routine into the plain module: what a `dequantize=True` load of that checkpoint holds."""
    from transformers import FineGrainedFP8Config
    from transformers.quantizers.quantizer_finegrained_fp8 import FineGrainedFP8HfQuantizer

    full = _tiny()
    shipped = copy.deepcopy(full)
    quantizer = FineGrainedFP8HfQuantizer(
        FineGrainedFP8Config(weight_block_size=(128, 128), scale_fmt="ue8m0"), pre_quantized=True
    )
    quantizer._process_model_before_weight_loading(shipped)
    gen = torch.Generator().manual_seed(1)
    n = {"linear": 0, "grouped": 0, "experts": 0}
    for name, mod in shipped.named_modules():
        plain = full.get_submodule(name)
        if isinstance(mod, fp8.FP8Linear):
            w = _fp8_bytes(tuple(mod.weight.shape), gen)
            s = _scale_bytes(tuple(mod.weight_scale_inv.shape), gen)
            mod.weight = torch.nn.Parameter(w, requires_grad=False)
            mod.weight_scale_inv = torch.nn.Parameter(s, requires_grad=False)
            plain.weight.data = _reference(w, s) * 0.02  # keep the forward in range
            mod.wsb_gain = 0.02
            n["grouped" if isinstance(mod, fp8.FP8GroupedLinear) else "linear"] += 1
        elif isinstance(mod, fp8.FP8Experts):
            for proj in ("gate_up_proj", "down_proj"):
                shape = tuple(getattr(mod, proj).shape)
                w = torch.randint(-128, 128, shape, generator=gen, dtype=torch.int8)
                s = torch.full(
                    tuple(getattr(mod, f"{proj}_scale_inv").shape), 121, dtype=torch.uint8
                )
                s = s.view(fp8._get_ue8m0_dtype())
                setattr(mod, proj, torch.nn.Parameter(w, requires_grad=False))
                setattr(mod, f"{proj}_scale_inv", torch.nn.Parameter(s, requires_grad=False))
                getattr(plain, proj).data = _reference(w, s)
            n["experts"] += 1
    assert n["linear"] and n["grouped"] and n["experts"] == 4
    return shipped, full, n


def _blocks(model, ids):
    seen = {}
    hooks = [
        blk.register_forward_hook(
            lambda _m, _i, out, i=i: seen.__setitem__(i, out.detach().clone())
        )
        for i, blk in enumerate(model.model.layers)
    ]
    with torch.no_grad():
        logits = model(torch.tensor(ids)).logits
    for h in hooks:
        h.remove()
    return seen, logits


def test_bf16_matmul_is_the_dequantized_models_arithmetic(pair, monkeypatch):
    shipped, full, n = pair
    # the gain keeps the random dense weights small; it rides on the dequantized weight
    real = sharded.dequantized

    def scaled(weight, scale):
        return real(weight, scale) * (0.02 if weight.dtype == torch.float8_e4m3fn else 1.0)

    monkeypatch.setattr(sharded, "dequantized", scaled)
    model = copy.deepcopy(shipped)
    kernel = []
    monkeypatch.setattr(fp8, "fp8_linear", lambda *a, **k: kernel.append(1))
    monkeypatch.setattr(fp8, "load_finegrained_fp8_kernel", lambda *a, **k: kernel.append(1))
    model.config._experts_implementation = "grouped_mm"  # whatever the config names
    counts = sharded.bf16_matmul(model)
    assert counts == {
        "FP8Linear": n["linear"],
        "FP8GroupedLinear": n["grouped"],
        "FP8Experts": n["experts"],
    }
    before = {k: v.clone() for k, v in model.state_dict().items()}
    got, logits = _blocks(model, [IDS])
    want, want_logits = _blocks(full, [IDS])
    assert not kernel  # no quantized kernel was called
    for i in want:
        assert got[i].shape == (1, len(IDS), STREAMS, D) and torch.isfinite(got[i]).all()
        assert torch.equal(got[i], want[i]), i  # block for block, bit for bit
    assert torch.equal(logits, want_logits)
    after = model.state_dict()  # the stored weights are as shipped: nothing was written back
    assert all(
        after[k].dtype == v.dtype
        and torch.equal(
            after[k].view(torch.uint8) if v.element_size() == 1 else after[k],
            v.view(torch.uint8) if v.element_size() == 1 else v,
        )
        for k, v in before.items()
    )
    assert after["model.layers.2.mlp.experts.down_proj"].dtype == torch.int8
    # the capture of such a model is the flat block output
    b = backend.Backend(model=model, tokenizer=None, device="cpu", model_id="tiny", streams="flat")
    cells = b.capture(IDS, [1, 3], [4, 11])
    assert torch.equal(cells[3], want[3][0, [4, 11]].reshape(2, -1).float())
    # a row alone and the same row beside others: one arithmetic per row
    other = [0, 9, 9, 2, 44, 13, 5, 6, 31, 8, 50, 60]
    both, _ = _blocks(model, [IDS, other])
    assert torch.allclose(both[3][0].float(), got[3][0].float(), atol=2e-2)


def test_bf16_matmul_refuses_a_model_without_quantized_modules():
    with pytest.raises(RuntimeError, match="no quantized module"):
        sharded.bf16_matmul(_tiny())


def test_two_checkpoints_of_one_model_type_have_their_own_rows(tmp_path):
    v4 = sharded.SUBJECTS["deepseek_v4"]
    big = sharded.VARIANTS["deepseek_v4"][0]
    # the row every other checkpoint of the type gets is the one it had
    assert v4.dequantize and v4.memory_factor == 4.3055 and v4.matmul == "" and v4.when == ()
    assert v4.load_kwargs == (
        ("attn_implementation", "eager"),
        ("experts_implementation", "grouped_mm"),
    )
    assert sharded.SUBJECTS["glm5_next"].matmul == "" and sharded.SUBJECTS["glm5_next"].when == ()
    assert all(r.when for rows in sharded.VARIANTS.values() for r in rows)
    assert all(r.matmul in sharded.MATMULS for r in [*sharded.SUBJECTS.values(), big])
    for cfg, want in (
        ({"model_type": "deepseek_v4"}, v4),
        ({"model_type": "deepseek_v4", "hidden_size": 4096, "num_hidden_layers": 43}, v4),
        ({"model_type": "deepseek_v4", "hidden_size": 7168, "num_hidden_layers": 61}, big),
        ({"model_type": "glm5_next", "hidden_size": 7168}, sharded.SUBJECTS["glm5_next"]),
        ({"model_type": "qwen3", "hidden_size": 7168}, None),
        ({}, None),
    ):
        assert sharded.row_for(cfg) is want
        assert sharded.row_for(types.SimpleNamespace(**cfg)) is want  # a config object
        (tmp_path / "config.json").write_text(json.dumps(cfg))
        assert sharded.setting(str(tmp_path)) is want
        assert sharded.wants(str(tmp_path)) is (want is not None)
    assert (
        big.streams == "flat" and not big.dequantize and big.matmul == "bf16" and big.equal_length
    )
    assert dict(big.load_kwargs)["experts_implementation"] == "eager"
    assert not big.shared and not big.cached_loop and big.generate_attention == ""


def test_load_as_shipped_installs_the_bf16_matmul(pair, tmp_path, monkeypatch, capsys):
    shipped, _full, n = pair
    model = copy.deepcopy(shipped)
    cfg = model.config.to_dict() | {"hidden_size": 7168, "model_type": "deepseek_v4"}
    cfg["quantization_config"] = {
        "quant_method": "fp8",
        "scale_fmt": "ue8m0",
        "weight_block_size": [128, 128],
        "activation_scheme": "dynamic",
    }
    (tmp_path / "config.json").write_text(json.dumps(cfg))
    on_disk = 892_727_580_904  # the release's index
    (tmp_path / "model.safetensors.index.json").write_text(
        json.dumps({"metadata": {"total_size": on_disk}})
    )
    calls = []

    def from_pretrained(model_id, **kw):
        calls.append(kw)
        return model, {"missing_keys": [], "mismatched_keys": [], "unexpected_keys": []}

    monkeypatch.setattr(transformers.DeepseekV4ForCausalLM, "from_pretrained", from_pretrained)
    monkeypatch.setattr(transformers.AutoConfig, "from_pretrained", lambda *a, **k: model.config)
    monkeypatch.setattr(sharded, "_LOADED", {})
    props = types.SimpleNamespace(total_memory=268 << 30)
    monkeypatch.setattr(torch.cuda, "get_device_properties", lambda i: props)
    monkeypatch.setattr(torch.cuda, "device_count", lambda: 8)
    monkeypatch.setattr(backend, "load_tokenizer", lambda *a, **k: None)
    b = backend.Backend.load(str(tmp_path), dtype="bfloat16", revision="0" * 40)
    assert b.model is model and b.streams == "flat"
    kw = calls[0]
    assert "quantization_config" not in kw  # as shipped: the checkpoint's own FP8 config
    assert kw["experts_implementation"] == "eager" and kw["attn_implementation"] == "eager"
    cap = kw["max_memory"]  # the files' size spread over 8 GPUs (factor 1), with headroom
    assert set(cap) == set(range(8)) and abs(cap[0] - (int(on_disk / 8 * 1.15) + (8 << 30))) < 2
    assert "quantized matmuls in bf16" in capsys.readouterr().out
    assert all(
        m.forward.__func__ in (sharded._linear_bf16, sharded._grouped_bf16)
        for m in model.modules()
        if isinstance(m, fp8.FP8Linear) and m.weight.element_size() == 1
    )
    assert (
        sum(
            isinstance(m, fp8.FP8Experts) and m.linear.__func__ is sharded._expert_bf16
            for m in model.modules()
        )
        == n["experts"]
    )
    # the head folder of such a subject reads flat cells with the same row
    head_cfg = types.SimpleNamespace(model_type="deepseek_v4", hidden_size=7168)
    assert sharded.row_for(head_cfg).streams == "flat"
    with streams.generation(types.SimpleNamespace(config=head_cfg)) as name:
        assert name == ""  # no generation attention on this row
