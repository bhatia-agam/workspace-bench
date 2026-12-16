"""The lens bundle (`wsbench.produce.served.bundle`) of an O-lens whose adapter is NOT folded
into the subject's weights and whose subject is not copied, for `wsbench read engine=hf`.

For a subject of hundreds of GB with quantized weights (GLM-5.3-Flash: 328 GB of FP8), where
`wsbench bundle` cannot write a merged copy. The folder holds the subject's small files
(config, tokenizer), the adapter under `adapter/`, `lens.json` and `MERGE_DONE`; `lens.json`
names the subject's own folder under "weights", which `engine=hf` loads and mounts the
adapter on, unmerged, as the lens was trained. Everything else is read from the lens's card
(`olens.json`): the carrier prompt (one per layer given, the layer as a number), the slot
character and its token id, alpha, the sampling of record. The carrier prompt is rendered
with `--template` when given (the template the lens was trained with), else the tokenizer's.

    PYTHONPATH=src python scripts/unmerged_bundle.py --snapshot <model snapshot dir> \\
        --adapter <PEFT dir> --card <olens.json> --layers 14,17,20 --out <bundle dir> \\
        --name olens-after-rl --revision <model sha> [--template <jinja file>]
"""

import argparse
import json
import shutil
from pathlib import Path


def prompts_of(tok, card: dict, layers: list[int]) -> dict[str, dict]:
    """Per layer: the rendered carrier prompt's ids, its slot index and the slot norm."""
    read = card["read"]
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
        out[str(layer)] = {"ids": ids, "slot": slots[0], "norm": float(read["alpha"])}
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--card", required=True, help="the checkpoint's olens.json")
    ap.add_argument("--layers", required=True, help="comma list: the layers that get a prompt")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--revision", required=True, help="the subject model's revision sha")
    ap.add_argument("--template", default="", help="chat template file the lens was trained with")
    ap.add_argument("--samples", type=int, default=1)
    a = ap.parse_args()
    from transformers import AutoTokenizer

    from wsbench.produce.served import bundle

    snapshot, adapter, out = Path(a.snapshot), Path(a.adapter), Path(a.out)
    if (out / bundle.DONE).exists():
        raise SystemExit(f"{out} already holds a bundle")
    card = json.loads(Path(a.card).read_text())
    read = card["read"]
    if read["transform"] != "unit":
        raise SystemExit(f"transform {read['transform']!r}: only a unit-norm slot lens is bundled")
    bundle.lora_scaling(adapter)  # refuses anything but a plain LoRA
    tok = AutoTokenizer.from_pretrained(str(snapshot))
    if a.template:
        tok.chat_template = Path(a.template).read_text(encoding="utf-8")
    s = read["sampling_of_record"]
    cfg = json.loads((snapshot / "config.json").read_text())
    vocab = cfg.get("vocab_size") or (cfg.get("text_config") or {})["vocab_size"]
    meta = {
        "name": a.name or out.name,
        "model": card["base_model"],
        "model_revision": a.revision,
        "prompts": prompts_of(tok, card, [int(x) for x in a.layers.split(",")]),
        "stop_ids": bundle.stop_ids(snapshot, tok),
        "ban_ids": [],
        "ban_min_new": 0,
        "base_vocab": int(vocab),
        "prefix_ids": [],
        "sampling": {
            "temperature": float(s["temperature"]),
            "top_p": float(s["top_p"]),
            "top_k": int(s["top_k"]),
            "max_new_tokens": int(s["max_new_tokens"]),
            "k": a.samples,
        },
        "sampling_kind": "prose1",
        "adapter": "adapter",  # unmerged, mounted by `engine=hf`
        "weights": str(snapshot),  # the subject's own files, not copied
        "trained_layers": [int(x) for x in read["layers"]],
        "lens_card": {k: card.get(k) for k in ("repo", "run", "label", "adapter_subfolder")},
    }
    bundle.check(meta, out)
    out.mkdir(parents=True, exist_ok=True)
    for f in snapshot.iterdir():
        if f.is_file() and f.suffix != ".safetensors" and f.name != "model.safetensors.index.json":
            shutil.copy2(f, out / f.name)
    if a.template:  # the tokenizer the engine decodes with keeps the lens's template
        (out / "chat_template.jinja").write_text(tok.chat_template, encoding="utf-8")
    shutil.copytree(adapter, out / "adapter", dirs_exist_ok=True)
    (out / bundle.META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (out / bundle.DONE).write_text("ok\n")
    made = bundle.load(out)
    print(f"lens bundle -> {made.path}")
    print(
        f"{made.name}: {len(made.layers)} layers {made.layers}, stop ids {meta['stop_ids']}, "
        f"vocabulary {meta['base_vocab']}, adapter unmerged, weights at {snapshot}"
    )


if __name__ == "__main__":
    main()
