"""The lens bundle (`wsbench.produce.served.bundle`) of an O-lens trained on a multi-stream
subject with the slot vector written into the streams at a block's input (DeepSeek-V4: 4
residual streams of 4096, agu18dec/mOre-lenses `deepseek-v4-flash/`), for
`wsbench read engine=hf`. The folder is the one `scripts/unmerged_bundle.py` writes (the
subject's small files, the adapter unmerged under `adapter/`, `lens.json` naming the subject's
own folder under "weights", `MERGE_DONE`), with what that script has no place for:

- the injection site. The slot vector is not an input embedding: it is `alpha * h / |h|` of
  the flat cell (streams * d, stream after stream), written into every stream of the slot
  position at the INPUT of decoder block `read.inject_layer_input`, on the prefill
  (`lens.json` "inject": "block_input", "inject_block"; `produce.streams.slot_write`);
- several samples per cell as the single-bullet kind (`--samples 4`: `sampling_kind`
  bullet4), with the benchmark's sampling when the card records none;
- the slot character, its token id and position, alpha, the end token and the layers are the
  card's; `--layers` adds prompts for layers the lens was not trained on (a set whose read plan
  holds one: it is read with that layer's own number in the prompt and reported aside);
- a card whose `read.transform` is `scaled` (an inverter trained on reconstructions scaled by
  `global_scale`) is bundled only with `--true-residuals`: true residuals are then read with
  the unit transform and the card's alpha, which is what such a card says to do; the bundle
  records it.

    PYTHONPATH=src python scripts/multi_stream_bundle.py --snapshot <model snapshot dir> \\
        --adapter <PEFT dir> --card <olens.json> --out <bundle dir> --name olens-after-rl \\
        --revision <model sha> --samples 4
"""

import argparse
import json
import shutil
from pathlib import Path


def prompts_of(tok, read: dict, layers: list[int]) -> dict[str, dict]:
    """Per layer: the rendered carrier prompt's ids, its slot index and the slot norm."""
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
        if "slot_position" in read and slots[0] != int(read["slot_position"]):
            raise SystemExit(
                f"layer {layer}: the slot is at {slots[0]}, the card says {read['slot_position']}"
            )
        out[str(layer)] = {"ids": ids, "slot": slots[0], "norm": float(read["alpha"])}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--snapshot", required=True, help="the subject's folder (named, not copied)")
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--card", required=True, help="the checkpoint's olens.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--revision", required=True, help="the subject model's revision sha")
    ap.add_argument("--layers", default="", help="extra layers (comma list) beside the card's")
    ap.add_argument("--true-residuals", action="store_true")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--top-k", type=int, default=64)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--samples", type=int, default=1)
    a = ap.parse_args()
    from wsbench.produce.backend import load_tokenizer
    from wsbench.produce.served import bundle

    files, adapter, out = Path(a.snapshot), Path(a.adapter), Path(a.out)
    if (out / bundle.DONE).exists():
        raise SystemExit(f"{out} already holds a bundle")
    card = json.loads(Path(a.card).read_text())
    read = card["read"]
    if "inject_layer_input" not in read:
        raise SystemExit("the card names no inject_layer_input: not a block-input slot lens")
    note = ""
    if read["transform"] != "unit":
        if read["transform"] != "scaled" or not a.true_residuals:
            raise SystemExit(
                f"transform {read['transform']!r}: only a unit-norm slot lens is bundled "
                "(--true-residuals reads a `scaled` inverter's card as it says to read true "
                "residuals: unit transform, the card's alpha)"
            )
        note = (
            "the card's transform is `scaled` (trained on reconstructions times global_scale "
            f"{read.get('global_scale')}); true residuals are read as the card says: "
            "alpha * h / |h| with the card's alpha"
        )
    bundle.lora_scaling(adapter)  # refuses anything but a plain LoRA
    tok = load_tokenizer(str(files))
    extra = [int(x) for x in a.layers.split(",") if x.strip()]
    layers = sorted({int(x) for x in read["layers"]} | set(extra))
    stop = [int(read["eos_id"])] if "eos_id" in read else bundle.stop_ids(files, tok)
    meta = {
        "name": a.name or out.name,
        "model": card["base_model"],
        "model_revision": a.revision,
        "prompts": prompts_of(tok, read, layers),
        "stop_ids": stop,
        "ban_ids": [],
        "ban_min_new": 0,
        "base_vocab": len(tok),
        "prefix_ids": [],
        "sampling": {
            "temperature": a.temperature,
            "top_p": a.top_p,
            "top_k": a.top_k,
            "max_new_tokens": a.max_new_tokens,
            "k": a.samples,
        },
        # 4 separate generations per cell are the single-bullet kind (`readouts.normalize`)
        "sampling_kind": "bullet4" if a.samples == 4 else "prose1",
        "adapter": "adapter",  # unmerged, mounted by `engine=hf`
        "weights": str(files),  # the subject's own files, not copied
        "inject": "block_input",  # the slot vector goes into the streams at a block's input
        "inject_block": int(read["inject_layer_input"]),
        "trained_layers": sorted(int(x) for x in read["layers"]),
        "transform": "unit",
        "transform_note": note,
        "lens_card": {k: card.get(k) for k in ("repo", "run", "label", "adapter_subfolder")},
    }
    bundle.check(meta, out)
    out.mkdir(parents=True, exist_ok=True)
    for f in files.iterdir():  # the subject's small files, as `unmerged_bundle.py` copies them
        if f.is_file() and f.suffix != ".safetensors" and f.name != "model.safetensors.index.json":
            shutil.copy2(f, out / f.name)
    # the template the prompts were rendered with travels with the bundle
    (out / "chat_template.jinja").write_text(tok.chat_template, encoding="utf-8")
    shutil.copytree(adapter, out / "adapter", dirs_exist_ok=True)
    (out / bundle.META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (out / bundle.DONE).write_text("ok\n")
    made = bundle.load(out)
    n = len(next(iter(meta["prompts"].values()))["ids"])
    print(f"lens bundle -> {made.path}")
    print(
        f"{made.name}: {len(made.layers)} layers {made.layers} (trained {meta['trained_layers']}), "
        f"prompt {n} tokens, slot {read['slot_char']!r} "
        f"at {meta['prompts'][str(layers[0])]['slot']}, "
        f"stop ids {stop}, k {a.samples} ({meta['sampling_kind']}), adapter unmerged, "
        f"slot written at the input of block {meta['inject_block']}, weights at {files}"
    )


if __name__ == "__main__":
    main()
