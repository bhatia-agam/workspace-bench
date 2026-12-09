"""A lens whose READER is another model than the subject, behind a bridge (`served.bridge`,
`engine=hf`), the side capture of layers outside the read plan in the plan's own forward pass
(`store.side_layers`), the head path of a subject with one plain residual stream, and the bundle
script of such a lens. CPU, tiny random models. Every default stays as it was: a bundle without
a "bridge" block, a capture without `WSB_SIDE_CAPTURE` and a model type without a row run the
code they ran before."""

import importlib
import json
import sys
import types
from pathlib import Path

import pytest

torch = pytest.importorskip("torch")
transformers = pytest.importorskip("transformers")

from wsbench.produce import backend, sharded, store, streams  # noqa: E402
from wsbench.produce.methods import LogitLens  # noqa: E402
from wsbench.produce.served import bridge  # noqa: E402
from wsbench.readplan import ReadSpec  # noqa: E402

D_SUBJECT, D_READER, VOCAB = 48, 32, 64


class Tok:
    """Just enough tokenizer for the engine and the store."""

    def convert_ids_to_tokens(self, ids):
        return [f"t{i}" for i in ids]

    def batch_decode(self, rows, skip_special_tokens=True):
        return [" ".join(f"t{i}" for i in r if i != 1) for r in rows]

    def decode(self, row, skip_special_tokens=True):
        return self.batch_decode([row])[0]


@pytest.fixture(scope="module")
def reader():
    cfg = transformers.LlamaConfig(
        vocab_size=VOCAB,
        hidden_size=D_READER,
        intermediate_size=64,
        num_hidden_layers=2,
        num_attention_heads=4,
        num_key_value_heads=4,
        pad_token_id=1,
        eos_token_id=1,
        bos_token_id=0,
    )
    torch.manual_seed(5)
    return transformers.LlamaForCausalLM(cfg).eval()


def _maps(n=None, seed=0):
    g = torch.Generator().manual_seed(seed)
    shape = (D_READER, D_SUBJECT) if n is None else (n, D_READER, D_SUBJECT)
    return torch.randn(shape, generator=g) * 0.3, torch.randn(shape[:-1], generator=g) * 0.1


# ---------------------------------------------------------------- the bridge file


def test_one_map_for_every_layer(tmp_path):
    w, b = _maps()
    sha = bridge.write(tmp_path / bridge.FILE, w, b)
    assert sha == bridge.sha256(tmp_path / bridge.FILE)
    br = bridge.Bridge(tmp_path, {"file": bridge.FILE, "in": "unit", "sha256": sha})
    assert (br.d_in, br.d_out, br.layers) == (D_SUBJECT, D_READER, None)
    h = torch.randn(3, D_SUBJECT).to(torch.bfloat16)
    want = (16000.0 * h.float() / h.float().norm(dim=-1, keepdim=True)) @ w.T + b
    assert torch.allclose(br.vectors(h, 20, 16000.0), want, rtol=1e-5, atol=1e-3)
    assert torch.equal(br.vectors(h, 57, 16000.0), br.vectors(h, 20, 16000.0))  # any layer
    assert br.loads == 1 and br.vectors(h, 20, 16000.0).dtype == torch.float32
    # `scaled`: one frozen scale times the vector, its length kept
    sc = bridge.Bridge(tmp_path, {"file": bridge.FILE, "in": "scaled"})
    assert torch.allclose(
        sc.vectors(h, 20, 185.5), (185.5 * h.float()) @ w.T + b, rtol=1e-5, atol=1e-3
    )
    with pytest.raises(ValueError, match="sha256"):
        bridge.Bridge(tmp_path, {"file": bridge.FILE, "sha256": "0" * 64})
    with pytest.raises(ValueError, match="48 -> 32"):  # a store captured for another lens
        br.vectors(torch.randn(2, D_SUBJECT * 4), 20, 1.0)


def test_one_map_per_layer_is_read_a_layer_at_a_time_with_the_unit_output_step(tmp_path):
    layers = [19, 23, 27]
    w, b = _maps(3, seed=1)
    bridge.write(tmp_path / bridge.FILE, w, b, layers)
    br = bridge.Bridge(
        tmp_path, {"file": bridge.FILE, "in": "unit", "out": "unit", "out_scale": 16000.0}
    )
    assert br.layers == layers and br.loads == 0  # nothing read at load
    h = torch.randn(4, D_SUBJECT)
    got = br.vectors(h, 23, 1.0)
    unit = h / h.norm(dim=-1, keepdim=True)
    y = unit @ w[1].T + b[1]  # the bias makes this differ from scale * unit(W h)
    assert torch.allclose(got, 16000.0 * y / y.norm(dim=-1, keepdim=True), rtol=1e-5, atol=1e-3)
    assert torch.allclose(got.norm(dim=-1), torch.full((4,), 16000.0), rtol=1e-5)
    assert br.loads == 1 and set(br._maps) == {23}  # only that layer's map
    br.vectors(h, 23, 1.0)
    br.vectors(h, 19, 1.0)
    assert br.loads == 2  # once per layer used, never per batch
    with pytest.raises(ValueError, match="no map for layer 60"):
        br.vectors(h, 60, 1.0)
    for bad in ({"file": "x", "in": "whiten"}, {"file": "x", "out": "unit"}, {"in": "unit"}):
        with pytest.raises(ValueError):
            bridge.check_spec(bad)
    with pytest.raises(ValueError):
        bridge.write(tmp_path / "bad.safetensors", w, b[:, :5], layers)


def test_slot_check_is_the_cards():
    meta = {"prompts": {"20": {"ids": [0, 29, 7, 993, 4], "slot": 2, "norm": 1.0}},
            "slot_check": {"id": 7, "left": 29, "right": 993}}  # fmt: skip
    bridge.slot_check(meta)
    bridge.slot_check({"prompts": meta["prompts"]})  # no record: nothing is checked
    for wrong in ({"id": 8}, {"left": 28}, {"right": 4}):
        with pytest.raises(ValueError, match="layer 20"):
            bridge.slot_check(meta | {"slot_check": meta["slot_check"] | wrong})
    twice = {
        "prompts": {"20": {"ids": [7, 29, 7, 993], "slot": 2, "norm": 1.0}},
        "slot_check": {"id": 7},
    }
    with pytest.raises(ValueError, match="once"):
        bridge.slot_check(twice)


# ---------------------------------------------------------------- the engine


def _bundle(folder, k=1, layers=(20, 23), out="", max_new=6):
    prompts = {str(la): {"ids": [0, 5, 9, 33, 7, 12, 40 + i, 3], "slot": 3, "norm": 16000.0}
               for i, la in enumerate(layers)}  # fmt: skip
    meta = {
        "ban_ids": [],
        "prompts": prompts,
        "stop_ids": [1],
        "ban_min_new": 0,
        "prefix_ids": [],
        "sampling": {
            "temperature": 1.0,
            "top_p": 0.95,
            "top_k": 8,
            "max_new_tokens": max_new,
            "k": k,
        },
        "bridge": {"file": bridge.FILE, "in": "unit", "out": out, "out_scale": 50.0},
        "slot_check": {"id": 33, "left": 9, "right": 7},
    }
    return types.SimpleNamespace(
        meta=meta, path=Path(folder), layers=list(layers), k=k, name="lens"
    )


def _engine(monkeypatch, reader, bundle, **kw):
    hf = importlib.import_module("wsbench.produce.served.hf_engine")
    monkeypatch.setattr(hf, "load_tokenizer", lambda path: Tok())
    monkeypatch.setattr(hf, "load_model", lambda path, device: reader)
    return hf.TransformersEngine(bundle, greedy=True, device="cpu", **kw)


def _by_hand(reader, prompt, vectors, max_new=6):
    e = (
        reader.get_input_embeddings()(torch.tensor([prompt["ids"]]))
        .repeat(len(vectors), 1, 1)
        .clone()
    )
    e[:, prompt["slot"]] = vectors.to(e.dtype)
    with torch.no_grad():
        out = reader.generate(
            inputs_embeds=e,
            attention_mask=torch.ones(e.shape[:2], dtype=torch.long),
            do_sample=False,
            max_new_tokens=max_new,
            eos_token_id=[1],
            pad_token_id=1,
        )
    rows = []
    for row in out.tolist():
        end = next((i for i, t in enumerate(row) if t == 1), None)
        rows.append(row if end is None else row[: end + 1])
    return rows


def test_engine_reads_a_subject_cell_with_another_model(reader, tmp_path, monkeypatch):
    from wsbench.produce.store import Cell

    w, b = _maps()
    bridge.write(tmp_path / bridge.FILE, w, b)
    torch.manual_seed(2)
    cells = [
        Cell(f"i{n}", 20 if n < 3 else 23, 0, "t", torch.randn(D_SUBJECT).to(torch.bfloat16))
        for n in range(5)
    ]
    bundle = _bundle(tmp_path)
    engine = _engine(monkeypatch, reader, bundle, batch=8)
    # the plan is located with the SUBJECT's tokenizer: the engine offers none of its own
    assert engine.tok is None and isinstance(engine.out_tok, Tok)
    texts = engine.decode(cells)
    assert len(texts) == 5 and all(len(t) == 1 for t in texts)
    for layer, idx in ((20, [0, 1, 2]), (23, [3, 4])):
        h = torch.stack([cells[i].h for i in idx]).float()
        v = (16000.0 * h / h.norm(dim=-1, keepdim=True)) @ w.T + b
        want = _by_hand(reader, bundle.meta["prompts"][str(layer)], v)
        assert [engine.tokens[i] for i in idx] == want
    # the cached-step loop, by setting, gives the same rows (this reader has no `sharded` row)
    calls = []
    real = streams.sample
    monkeypatch.setattr(streams, "sample", lambda *a, **k: calls.append(1) or real(*a, **k))
    first = [list(r) for r in engine.tokens]
    engine.decode(cells)
    assert calls == []
    monkeypatch.setenv("WSB_HF_CACHED_LOOP", "1")
    engine.decode(cells)
    assert len(calls) == 2 and engine.tokens == first
    monkeypatch.delenv("WSB_HF_CACHED_LOOP")
    # so does the loop that drops ended rows
    monkeypatch.setenv("WSB_HF_COMPACT", "2")
    engine.decode(cells)
    assert engine.tokens == first


def test_engine_per_layer_maps_unit_output_and_several_samples(reader, tmp_path, monkeypatch):
    from wsbench.produce.store import Cell

    w, b = _maps(2, seed=3)
    bridge.write(tmp_path / bridge.FILE, w, b, [20, 23])
    cells = [Cell(f"i{n}", (20, 23)[n % 2], 0, "t", torch.randn(D_SUBJECT)) for n in range(4)]
    bundle = _bundle(tmp_path, k=4, out="unit")
    for p in bundle.meta["prompts"].values():
        p["norm"] = 1.0  # unit in, alpha 1
    engine = _engine(monkeypatch, reader, bundle, batch=16)
    texts = engine.decode(cells)
    assert len(texts) == 4 and all(len(t) == 4 for t in texts) and len(engine.tokens) == 16
    for n, layer in ((0, 20), (1, 23)):
        h = cells[n].h.float()[None]
        y = (h / h.norm()) @ w[n].T + b[n]
        v = 50.0 * y / y.norm(dim=-1, keepdim=True)
        want = _by_hand(reader, bundle.meta["prompts"][str(layer)], v)[0]
        assert engine.tokens[n * 4 : n * 4 + 4] == [want] * 4  # greedy: the 4 samples agree
    assert engine.bridge.loads == 2


def test_engine_refuses_a_bridge_of_another_width_and_a_wrong_slot(reader, tmp_path, monkeypatch):
    from wsbench.produce.store import Cell

    g = torch.Generator().manual_seed(0)
    bridge.write(
        tmp_path / bridge.FILE,
        torch.randn(D_READER + 8, D_SUBJECT, generator=g),
        torch.zeros(D_READER + 8),
    )
    engine = _engine(monkeypatch, reader, _bundle(tmp_path))
    with pytest.raises(ValueError, match="embeddings are 32 wide"):
        engine.decode([Cell("a", 20, 0, "t", torch.randn(D_SUBJECT))])
    bad = _bundle(tmp_path)
    bad.meta["slot_check"] = {"id": 34}
    with pytest.raises(ValueError, match="slot token"):
        _engine(monkeypatch, reader, bad)


def test_a_bundle_without_a_bridge_is_read_as_before(reader, tmp_path, monkeypatch):
    from wsbench.produce.store import Cell

    bundle = _bundle(tmp_path)
    del bundle.meta["bridge"], bundle.meta["slot_check"]
    for p in bundle.meta["prompts"].values():
        p["norm"] = 50.0
    engine = _engine(monkeypatch, reader, bundle)
    assert engine.bridge is None and engine.tok is engine.out_tok  # one model, one tokenizer
    cells = [Cell("a", 20, 0, "t", torch.randn(D_READER))]
    engine.decode(cells)
    v = 50.0 * cells[0].h / cells[0].h.norm()
    assert engine.tokens == _by_hand(reader, bundle.meta["prompts"]["20"], v[None])


# ---------------------------------------------------------------- side capture


class FakeBackend:
    """`capture` returns one recognisable row per (layer, position)."""

    def __init__(self):
        self.calls = []

    def capture(self, ids, layers, positions):
        self.calls.append(list(layers))
        return {
            la: torch.tensor([[float(la), float(p), float(len(ids))] for p in positions])
            for la in layers
        }

    def steered(self, *a, **k):  # no plan row here carries a steer
        raise AssertionError


def _specs(layers=(19, 23)):
    return [
        ReadSpec(
            "mine",
            name,
            "captured",
            {"kind": "positions", "positions": pos},
            list(layers),
            extra={"input_ids": list(range(n))},
        )
        for name, pos, n in (("a", [1, 3], 6), ("b", [0], 4))
    ]


REV = "0123456789abcdef"


def test_side_layers_are_captured_in_the_plans_forward(tmp_path, monkeypatch):
    monkeypatch.setenv(store.SIDE_ENV, "side:20,24;final:60")
    assert store.side_layers() == {"side": [20, 24], "final": [60]}
    where, be, tok = store.Store(tmp_path, REV, "bf16"), FakeBackend(), Tok()
    cells, counts = store.cells_for(where, "mine", _specs(), tok, backend=be)
    assert counts.captured == 6 and counts.forwards == 2
    assert be.calls == [[19, 23, 20, 24, 60]] * 2  # ONE forward per item for plan and sides
    assert sorted({c.layer for c in cells}) == [19, 23]  # the residual store: plan layers only
    # the side store is a store of its own, read with its layers as the plan's
    monkeypatch.delenv(store.SIDE_ENV)
    side = store.side_store(where, "side")
    assert side.root == tmp_path / "side"
    got, c2 = store.cells_for(side, "mine", _specs((20, 24)), tok)  # no backend: all stored
    assert c2.store == 6 and c2.captured == 0
    assert [(c.id, c.layer, c.pos) for c in got] == [
        ("a", 20, 1),
        ("a", 20, 3),
        ("a", 24, 1),
        ("a", 24, 3),
        ("b", 20, 0),
        ("b", 24, 0),
    ]
    assert got[3].h.tolist() == [24.0, 3.0, 6.0]  # the same item and position, the side layer
    final, _ = store.cells_for(store.side_store(where, "final"), "mine", _specs((60,)), tok)
    assert [c.layer for c in final] == [60, 60, 60]
    # the plan's store never serves a side layer list, and nothing is captured twice
    with pytest.raises(store.StoreError):
        store.cells_for(where, "mine", _specs((20, 24)), tok)
    _again, c3 = store.cells_for(where, "mine", _specs(), tok, backend=be)
    assert c3.store == 6 and len(be.calls) == 2


def test_capture_without_the_setting_is_as_before(tmp_path, monkeypatch):
    monkeypatch.delenv(store.SIDE_ENV, raising=False)
    assert store.side_layers() == {}
    be = FakeBackend()
    located = [store.locate(s, Tok()) for s in _specs()]
    items = store.capture(located, be)
    assert isinstance(items, list) and be.calls == [[19, 23]] * 2
    store.cells_for(store.Store(tmp_path, REV, "bf16"), "mine", _specs(), Tok(), backend=be)
    assert not (tmp_path / "side").exists()
    monkeypatch.setenv(store.SIDE_ENV, "side")
    with pytest.raises(ValueError, match="layers csv"):
        store.side_layers()
    # an item without a read position has no side cell either
    monkeypatch.setenv(store.SIDE_ENV, "side:20")
    empty = ReadSpec("mine", "e", "captured", {"kind": "positions", "positions": []}, [19],
                     extra={"input_ids": [1, 2]})  # fmt: skip
    items, extra = store.capture([store.locate(empty, Tok())], be, store.side_layers())
    assert items[0].rows == [] and extra["side"][0].rows == []


# ---------------------------------------------------------------- one plain residual stream


@pytest.mark.skipif(
    not hasattr(transformers, "DeepseekV3ForCausalLM"), reason="no DeepSeek-V3 class"
)
def test_plain_subject_row_and_its_head_folder(tmp_path, monkeypatch):
    row = sharded.SUBJECTS["deepseek_v3"]
    assert row.model_class == "DeepseekV3ForCausalLM" and row.streams == "" and not row.dequantize
    assert dict(row.load_kwargs) == {
        "attn_implementation": "sdpa",
        "experts_implementation": "grouped_mm",
    }
    assert not (row.shared or row.equal_length or row.cached_loop or row.generate_attention)
    cfg = transformers.DeepseekV3Config(
        vocab_size=VOCAB,
        hidden_size=32,
        intermediate_size=64,
        moe_intermediate_size=16,
        num_hidden_layers=3,
        num_attention_heads=4,
        num_key_value_heads=4,
        n_shared_experts=1,
        n_routed_experts=4,
        num_experts_per_tok=2,
        first_k_dense_replace=1,
        kv_lora_rank=8,
        q_lora_rank=8,
        qk_rope_head_dim=4,
        v_head_dim=8,
        qk_nope_head_dim=4,
        n_group=1,
        topk_group=1,
        pad_token_id=1,
        eos_token_id=1,
        bos_token_id=0,
    )
    torch.manual_seed(0)
    model = transformers.DeepseekV3ForCausalLM(cfg).eval()
    full = backend.Backend(model=model, tokenizer=Tok(), device="cpu", model_id="tiny")
    ids = [0, 5, 9, 33, 7, 12, 40, 3]
    with torch.no_grad():
        out = model(torch.tensor([ids]), output_hidden_states=True)
    cells = full.capture(ids, [1, 2], [3, 7])
    # the capture is the block's raw output: hidden_states[L + 1], except after the last block,
    # where transformers reports the state AFTER the final norm
    assert torch.equal(cells[1], out.hidden_states[2][0, [3, 7]].float())
    with torch.no_grad():
        assert torch.allclose(
            model.model.norm(cells[2]), out.hidden_states[3][0, [3, 7]].float(), atol=1e-5
        )
    files = tmp_path / "tok"
    files.mkdir()
    (files / "tokenizer.json").write_text("{}")
    folder = streams.save_head(model, tmp_path / "head", files)
    assert streams.is_head(folder)
    from safetensors import safe_open

    with safe_open(str(folder / streams.HEAD_FILE), framework="pt") as f:
        assert sorted(f.keys()) == ["norm.weight", "unembed"]  # no collapse module
    monkeypatch.setattr(backend, "load_tokenizer", lambda *a, **k: Tok())
    head = backend.Backend.load(str(folder), device="cpu")
    assert isinstance(head.model, streams.Head) and head.streams == "" and head.n_layers == 0
    for b in (full, head):
        lens = LogitLens(k=5)
        lens.bind(b)
        for row_, pos in zip(cells[2], [3, 7], strict=True):
            with torch.no_grad():
                got = lens.read(row_, 2)
            want = torch.topk(out.logits[0, pos], 5)
            assert got.tokens == [f"t{i}" for i in want.indices.tolist()]
    with pytest.raises(RuntimeError, match="head path only"):
        head.capture(ids, [1], [0])


# ---------------------------------------------------------------- the bundle script


def _reader_folder(tmp_path):
    from tokenizers import Tokenizer, models, pre_tokenizers

    words = [
        "<pad>",
        "<eos>",
        "<user>",
        "<assistant>",
        "layer",
        ":",
        "act",
        "〓",
        "end",
        "say",
        ".",
    ]
    words += [str(n) for n in range(64)]
    tk = Tokenizer(models.WordLevel({w: i for i, w in enumerate(words)}, unk_token="<pad>"))
    tk.pre_tokenizer = pre_tokenizers.WhitespaceSplit()
    fast = transformers.PreTrainedTokenizerFast(
        tokenizer_object=tk, pad_token="<pad>", eos_token="<eos>"
    )
    fast.chat_template = "{% for m in messages %}<user> {{ m['content'] }} {% endfor %}<assistant>"
    folder = tmp_path / "reader"
    fast.save_pretrained(str(folder))
    (folder / "config.json").write_text(
        json.dumps({"model_type": "llama", "hidden_size": D_READER, "vocab_size": len(words)})
    )
    (folder / "model.safetensors").write_text("not copied")
    return folder


def _card(transform="unit"):
    return {
        "base_model": "org/subject",
        "adapter_base_model": "org/reader",
        "repo": "r",
        "run": "x",
        "read": {
            "transform": transform,
            "alpha": 16000.0,
            "global_scale": 185.5,
            "slot_char": "〓",
            "slot_id": 7,
            "prompt_template": "layer {layer} : act {char} end say .",
            "layers": [20, 24],
            "sampling_of_record": {
                "temperature": 1.0,
                "top_p": 0.95,
                "top_k": 64,
                "max_new_tokens": 256,
                "k": 1,
            },
            "stop_ids": [1, 3],
            "reader": {
                "model": "org/reader",
                "revision": "r" * 40,
                "d_in": D_SUBJECT,
                "d_out": D_READER,
            },
        },
        "subject_notes": {"subject_revision": "s" * 40},
    }


def _run_script(monkeypatch, argv):
    spec = importlib.util.spec_from_file_location(
        "reader_bridge_bundle",
        Path(__file__).resolve().parents[1] / "scripts" / "reader_bridge_bundle.py",
    )
    mod = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(mod)
    monkeypatch.setattr(sys, "argv", ["reader_bridge_bundle.py", *argv])
    mod.main()


def test_bundle_script_follows_the_card(tmp_path, monkeypatch):
    from wsbench.produce.served import bundle

    folder = _reader_folder(tmp_path)
    w, b = _maps()
    torch.save(
        {"d_in": D_SUBJECT, "d_out": D_READER, "state": {"linear.weight": w, "linear.bias": b}},
        tmp_path / "bridge.pt",
    )
    (tmp_path / "olens.json").write_text(json.dumps(_card()))
    common = [
        "--reader",
        str(folder),
        "--card",
        str(tmp_path / "olens.json"),
        "--bridge",
        str(tmp_path / "bridge.pt"),
    ]
    out = tmp_path / "bundle"
    _run_script(
        monkeypatch,
        [*common, "--no-adapter", "--out", str(out), "--layers", "19,57", "--neighbours", "6,8"],
    )
    made = bundle.load(out)
    m = made.meta
    assert made.layers == [19, 20, 24, 57] and m["trained_layers"] == [20, 24]
    assert (
        m["model"] == "org/subject" and m["model_revision"] == "s" * 40
    )  # the store's key: the subject
    assert m["weights"] == str(folder) and m["reader"] == {
        "model": "org/reader",
        "revision": "r" * 40,
    }
    assert (
        "adapter" not in m
        and not (out / "adapter").exists()
        and not (out / "model.safetensors").exists()
    )
    assert m["slot_check"] == {"id": 7, "left": 6, "right": 8} and m["stop_ids"] == [1, 3]
    assert m["sampling"] == {
        "temperature": 1.0,
        "top_p": 0.95,
        "top_k": 64,
        "max_new_tokens": 256,
        "k": 1,
    }
    p = m["prompts"]["57"]  # {layer} is the subject's block number, in the reader's template
    assert p["norm"] == 16000.0 and p["ids"][p["slot"]] == 7
    assert p["ids"] == [2, 4, 11 + 57, 5, 6, 7, 8, 9, 10, 3]
    br = bridge.Bridge(out, m["bridge"])  # the neutral file, its sha checked
    assert m["bridge"]["in"] == "unit" and m["bridge"]["out"] == "" and br.layers is None
    h = torch.randn(2, D_SUBJECT)
    assert torch.allclose(
        br.vectors(h, 57, p["norm"]),
        (16000.0 * h / h.norm(dim=-1, keepdim=True)) @ w.T + b,
        atol=1e-3,
    )
    # a `scaled` card: the frozen global scale is the prompt's magnitude
    (tmp_path / "olens.json").write_text(json.dumps(_card("scaled")))
    _run_script(monkeypatch, [*common, "--no-adapter", "--out", str(tmp_path / "scaled")])
    m2 = bundle.load(tmp_path / "scaled").meta
    assert m2["bridge"]["in"] == "scaled" and m2["prompts"]["20"]["norm"] == 185.5
    with pytest.raises(SystemExit, match="neighbours"):
        _run_script(
            monkeypatch,
            [*common, "--no-adapter", "--out", str(tmp_path / "x"), "--neighbours", "5,8"],
        )
    with pytest.raises(SystemExit, match="--adapter"):
        _run_script(monkeypatch, [*common, "--out", str(tmp_path / "y")])
    # a per-layer bridge.pt is written as the per-layer file
    torch.save(
        {"layers": [20, 24], "state": {"weight": torch.stack([w, w]), "bias": torch.stack([b, b])}},
        tmp_path / "bridge.pt",
    )
    card = _card()
    del card["read"]["reader"]["d_in"], card["read"]["reader"]["d_out"]
    (tmp_path / "olens.json").write_text(json.dumps(card))
    _run_script(monkeypatch, [*common, "--no-adapter", "--out", str(tmp_path / "per")])
    assert bridge.Bridge(tmp_path / "per", bundle.load(tmp_path / "per").meta["bridge"]).layers == [
        20,
        24,
    ]


def test_no_top_k_and_no_top_p_sample_the_whole_distribution():
    from transformers import TopPLogitsWarper

    from wsbench.produce.served.sampling import hf_top_k_top_p

    torch.manual_seed(0)
    x = torch.randn(3, 50)
    assert torch.equal(hf_top_k_top_p(x.clone(), 0, 1.0), x)  # top-k off, top-p 1.0: untouched
    want = TopPLogitsWarper(top_p=0.8)(None, x.clone())  # top-k off: HF's top-p over every token
    got = hf_top_k_top_p(x.clone(), 0, 0.8)
    assert torch.equal(got.isfinite(), want.isfinite())
    assert torch.allclose(got[got.isfinite()], want[want.isfinite()])
    with_k = hf_top_k_top_p(x.clone(), 8, 0.95)  # a positive top-k is as before
    assert int(with_k.isfinite().sum(dim=-1).max()) <= 8
