"""The lens bundle (`wsbench.produce.served.bundle`) of an O-lens whose READER is another model
than the subject, behind a bridge (`wsbench.produce.served.bridge`), for `wsbench read
engine=hf`. Written for the reader lens of Kimi-K2 (agu18dec/mOre-lenses
`kimi-k2-instruct-0905/`: Kimi-K2's residual, 7168 wide -> alpha * unit -> one Linear
7168 -> 2304 with bias -> the slot token's input embedding of Kimi-Linear-48B-A3B with a LoRA),
from its card (`olens.json`) and its `bridge.pt`.

The folder holds the READER's small files (config, tokenizer, chat template), the adapter
unmerged under `adapter/` (none with `--no-adapter`: the bare reader, a control), the bridge in
the neutral file format (`bridge.safetensors`), `lens.json` and `MERGE_DONE`. `lens.json`
names the reader's own folder under "weights" (never copied), the SUBJECT under "model" /
"model_revision" (the residual store's key), and carries:

- the carrier prompt per layer, rendered with the READER's tokenizer and chat template (one user
  turn, generation prompt, thinking off), `{layer}` = the SUBJECT's block number; prompts for
  the card's layers and for `--layers` (plan layers the lens was not trained on: read with
  their own number, reported aside; `trained_layers` records which are which);
- the slot character, its token id and both neighbours as the card states them (`slot_check`:
  the engine checks every prompt again when it loads the bundle); `--neighbours L,R` when the
  card does not list them;
- the card's transform (`unit` with alpha, or `scaled` with its frozen global scale) as the
  prompt's `norm` and the bridge block's "in"; the bridge has no output step for this lens;
- the card's sampling of record and stop ids, `--samples` readouts per cell.

    PYTHONPATH=src python scripts/reader_bridge_bundle.py --reader <reader snapshot dir> \\
        --adapter <PEFT dir> --card <olens.json> --bridge <bridge.pt> --out <bundle dir> \\
        --name olens-after-rl --layers 19,23,27 [--neighbours 29,993]
"""

import argparse
import json
import shutil
from pathlib import Path


def prompts_of(tok, read: dict, layers: list[int], norm: float) -> dict[str, dict]:
    """Per layer: the rendered carrier prompt's ids, its slot index and the input magnitude."""
    (slot_id,) = tok(read["slot_char"], add_special_tokens=False)["input_ids"]
    if "slot_id" in read and int(read["slot_id"]) != slot_id:
        raise SystemExit(f"slot character is token {slot_id}, the card says {read['slot_id']}")
    out = {}
    for layer in layers:
        text = read["prompt_template"].format(layer=layer, char=read["slot_char"])
        ids = tok.apply_chat_template(
            [{"role": "user", "content": text}],
            tokenize=True,
            add_generation_prompt=True,
            enable_thinking=False,
        )
        ids = list(ids["input_ids"] if hasattr(ids, "keys") else ids)
        slots = [i for i, t in enumerate(ids) if t == slot_id]
        if len(slots) != 1:
            raise SystemExit(f"layer {layer}: the slot token appears {len(slots)} times")
        out[str(layer)] = {"ids": ids, "slot": slots[0], "norm": float(norm)}
    return out


def bridge_maps(path: Path):
    """(weight, bias, layers) of the lens repo's `bridge.pt`: one Linear for every layer
    (`{"d_in", "d_out", "state": {"linear.weight", "linear.bias"}}`), or a per-layer stack
    (`{"layers", "state": {"weight": [n, d_out, d_in], "bias": [n, d_out]}}`)."""
    import torch

    blob = torch.load(path, map_location="cpu", weights_only=True)
    state = blob["state"]
    if "linear.weight" in state:
        w, b = state["linear.weight"], state["linear.bias"]
        if (int(blob["d_out"]), int(blob["d_in"])) != tuple(w.shape):
            raise SystemExit(f"{path}: d_in / d_out do not match the weight {tuple(w.shape)}")
        return w, b, None
    return state["weight"], state["bias"], [int(x) for x in blob["layers"]]


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--reader", required=True, help="the READER's folder (named, not copied)")
    ap.add_argument("--adapter", default="", help="the lens's PEFT folder (on the reader)")
    ap.add_argument("--no-adapter", action="store_true", help="the bare reader behind the bridge")
    ap.add_argument("--card", required=True, help="the checkpoint's olens.json")
    ap.add_argument("--bridge", required=True, help="the checkpoint's bridge.pt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--revision", default="", help="the SUBJECT's revision; default: the card's")
    ap.add_argument("--layers", default="", help="extra layers (comma list) beside the card's")
    ap.add_argument("--neighbours", default="", help="the tokens left,right of the slot (ids)")
    ap.add_argument("--samples", type=int, default=0, help="readouts per cell; default: the card's")
    a = ap.parse_args()
    from transformers import AutoTokenizer

    from wsbench.produce.served import bridge, bundle

    reader, out = Path(a.reader), Path(a.out)
    if (out / bundle.DONE).exists():
        raise SystemExit(f"{out} already holds a bundle")
    if bool(a.adapter) == bool(a.no_adapter):
        raise SystemExit("give --adapter <PEFT dir>, or --no-adapter for the bare reader")
    card = json.loads(Path(a.card).read_text())
    read = card["read"]
    rd = read.get("reader") or {}
    if "inject_layer_input" in read:
        raise SystemExit("the card names a block-input slot: scripts/multi_stream_bundle.py")
    if read["transform"] == "unit":
        norm = float(read["alpha"])
    elif read["transform"] == "scaled":
        norm = float(read["global_scale"])
    else:
        raise SystemExit(f"transform {read['transform']!r}: unit or scaled")
    if a.adapter:
        bundle.lora_scaling(Path(a.adapter))  # refuses anything but a plain LoRA
        cfg = json.loads((Path(a.adapter) / "adapter_config.json").read_text())
        want = card.get("adapter_base_model") or rd.get("model")
        if want and cfg.get("base_model_name_or_path") not in (want, str(reader)):
            raise SystemExit(
                f"the adapter was trained on {cfg.get('base_model_name_or_path')}, the card's "
                f"reader is {want}"
            )
    if rd.get("bridge_sha256") and bridge.sha256(a.bridge) != rd["bridge_sha256"]:
        raise SystemExit(f"{a.bridge}: sha256 is not the card's ({rd['bridge_sha256']})")
    weight, bias, per_layer = bridge_maps(Path(a.bridge))
    if (rd.get("d_out"), rd.get("d_in")) != (None, None) and (
        int(rd["d_out"]), int(rd["d_in"])) != tuple(weight.shape[-2:]):  # fmt: skip
        raise SystemExit(
            f"bridge {tuple(weight.shape)} is not the card's {rd['d_in']} -> {rd['d_out']}"
        )
    reader_cfg = json.loads((reader / "config.json").read_text())
    width = reader_cfg.get("hidden_size") or (reader_cfg.get("text_config") or {}).get(
        "hidden_size"
    )
    if width and int(width) != int(weight.shape[-2]):
        raise SystemExit(
            f"the bridge writes {weight.shape[-2]}-wide vectors, the reader is {width} wide"
        )
    # the READER's own tokenizer and template: never the template a per-model set pins for
    # its SUBJECT (`backend.load_tokenizer` would put that one on it under WSB_BANK_ROOT)
    try:
        tok = AutoTokenizer.from_pretrained(str(reader))
    except Exception:
        from transformers import PreTrainedTokenizerFast

        tok = PreTrainedTokenizerFast.from_pretrained(str(reader))
    extra = [int(x) for x in a.layers.split(",") if x.strip()]
    trained = sorted(int(x) for x in read["layers"])
    layers = sorted(set(trained) | set(extra))
    prompts = prompts_of(tok, read, layers, norm)
    first = prompts[str(layers[0])]
    at = first["slot"]
    check = {"id": first["ids"][at], "left": first["ids"][at - 1], "right": first["ids"][at + 1]}
    if a.neighbours:
        left, right = (int(x) for x in a.neighbours.split(","))
        if (check["left"], check["right"]) != (left, right):
            raise SystemExit(
                f"the slot's neighbours are {check['left']}, {check['right']}; "
                f"the card says {left}, {right}"
            )
    s = read["sampling_of_record"]
    k = a.samples or int(s.get("k", 1))
    vocab = reader_cfg.get("vocab_size") or (reader_cfg.get("text_config") or {})["vocab_size"]
    meta = {
        "name": a.name or out.name,
        "model": card["base_model"],  # the SUBJECT: whose stored cells are read
        "model_revision": a.revision or (card.get("subject_notes") or {})["subject_revision"],
        "prompts": prompts,
        "stop_ids": [int(x) for x in read["stop_ids"]],
        "ban_ids": [],
        "ban_min_new": 0,
        "base_vocab": int(vocab),
        "prefix_ids": [],
        "sampling": {
            "temperature": float(s["temperature"]),
            "top_p": float(s["top_p"]),
            "top_k": int(s["top_k"]),
            "max_new_tokens": int(s["max_new_tokens"]),
            "k": k,
        },
        # 4 separate generations per cell are the single-bullet kind (`readouts.normalize`)
        "sampling_kind": "bullet4" if k == 4 else "prose1",
        "weights": str(reader),  # the READER's own files, not copied
        "reader": {
            "model": rd.get("model") or card.get("adapter_base_model"),
            "revision": rd.get("revision"),
        },
        "bridge": {"file": bridge.FILE, "in": read["transform"], "out": ""},
        "slot_check": check,
        "trained_layers": trained,
        "transform": read["transform"],
        "lens_card": {k_: card.get(k_) for k_ in ("repo", "run", "label", "adapter_subfolder")},
    }
    if a.adapter:
        meta["adapter"] = "adapter"  # unmerged, mounted by `engine=hf`
    bundle.check(meta, out)
    bridge.slot_check(meta, out)
    out.mkdir(parents=True, exist_ok=True)
    for f in reader.iterdir():  # the reader's small files: its config, tokenizer, template
        if f.is_file() and f.suffix != ".safetensors" and f.name != "model.safetensors.index.json":
            shutil.copy2(f, out / f.name)
    if a.adapter:
        shutil.copytree(a.adapter, out / "adapter", dirs_exist_ok=True)
    meta["bridge"]["sha256"] = bridge.write(out / bridge.FILE, weight, bias, per_layer)
    (out / bundle.META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (out / bundle.DONE).write_text("ok\n")
    made = bundle.load(out)
    print(f"lens bundle -> {made.path}")
    print(
        f"{made.name}: reader {meta['reader']['model']} at {reader}, "
        f"{'adapter unmerged' if a.adapter else 'NO adapter'}; subject {meta['model']} @ "
        f"{meta['model_revision'][:12]}; {len(made.layers)} layers {made.layers} "
        f"(trained {trained}); prompt {len(first['ids'])} tokens, "
        f"slot {read['slot_char']!r} = {check['id']} at {at} between "
        f"{check['left']} and {check['right']}; bridge {weight.shape[-1]} -> {weight.shape[-2]} "
        f"({'one map' if per_layer is None else f'{len(per_layer)} maps'}), "
        f"in {read['transform']} x {norm:g}; "
        f"stop ids {meta['stop_ids']}, k {k} ({meta['sampling_kind']})"
    )


if __name__ == "__main__":
    main()
