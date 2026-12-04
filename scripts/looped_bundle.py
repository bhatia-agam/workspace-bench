"""The lens bundle (`wsbench.produce.served.bundle`) of an O-lens trained on a looped subject's
unrolled view (NVIDIA Dory: agu18dec/mOre-lenses `dory-4b/`), for `wsbench read engine=hf`.

What differs from `wsbench bundle`, all read from the lens's own card (`olens.json`):
- the carrier prompt names the read site in words (`loop_layout.Site.label`, e.g. "12/20 of
  loop 2"), not as a layer number, and the bundle has a prompt for the card's `read.layers`
  only (unrolled entries);
- the adapter is NOT folded into the weights. The checkpoint's tensor names
  (`backbone.layers.<2i>.mixer.q_proj.weight`) are not the module names the adapter is keyed
  on (`blocks.<i>.self_attn.q_proj`, one LoRA per physical block of the unrolled view), so the
  merge by name of `bundle.merge` has no target. The bundle holds the subject's own files and
  the adapter under `adapter/`; `engine=hf` mounts it unmerged, as the lens was trained;
- the slot character and alpha are the card's (`read.slot_char`, `read.alpha`).
The folder is otherwise the standard bundle: model files, `lens.json`, `MERGE_DONE`.

    PYTHONPATH=src:<folder with loop_layout.py> python scripts/looped_bundle.py \\
        --snapshot <model snapshot dir> --adapter <PEFT dir> --card <olens.json> \\
        --out <bundle dir> --name olens-after-rl --revision <model sha>
"""

import argparse
import json
import shutil
from pathlib import Path


def prompts_of(tok, card: dict) -> dict[str, dict]:
    """Per card layer: the rendered carrier prompt's ids, its slot index and the slot norm."""
    from loop_layout import layout  # mOre-lenses dory-4b/code

    read = card["read"]
    shape = tuple(int(x) for x in read["loop_shape"])
    table = layout(*shape, tuple(int(x) for x in read["loop_exits"]))
    (slot_id,) = tok(read["slot_char"], add_special_tokens=False)["input_ids"]
    if "slot_id" in read and int(read["slot_id"]) != slot_id:
        raise SystemExit(f"slot character is token {slot_id}, the card says {read['slot_id']}")
    out = {}
    for layer in read["layers"]:
        text = read["prompt_template"].format(
            layer=table[layer].label(*shape), char=read["slot_char"]
        )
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
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--revision", required=True, help="the subject model's revision sha")
    ap.add_argument("--temperature", type=float, default=1.0)
    ap.add_argument("--top-p", type=float, default=0.95)
    ap.add_argument("--top-k", type=int, default=64)
    ap.add_argument("--max-new-tokens", type=int, default=256)
    ap.add_argument("--samples", type=int, default=1)
    a = ap.parse_args()
    from wsbench.produce.backend import load_tokenizer
    from wsbench.produce.served import bundle

    snapshot, adapter, out = Path(a.snapshot), Path(a.adapter), Path(a.out)
    if (out / bundle.DONE).exists():
        raise SystemExit(f"{out} already holds a bundle")
    card = json.loads(Path(a.card).read_text())
    read = card["read"]
    if read["transform"] != "unit":
        raise SystemExit(f"transform {read['transform']!r}: only a unit-norm slot lens is bundled")
    bundle.lora_scaling(adapter)  # refuses anything but a plain LoRA
    tok = load_tokenizer(str(snapshot))
    meta = {
        "name": a.name or out.name,
        "model": card["base_model"],
        "model_revision": a.revision,
        "prompts": prompts_of(tok, card),
        "stop_ids": bundle.stop_ids(snapshot, tok),
        "ban_ids": [],
        "ban_min_new": 0,
        "base_vocab": int(json.loads((snapshot / "config.json").read_text())["vocab_size"]),
        "prefix_ids": [],
        "sampling": {
            "temperature": a.temperature,
            "top_p": a.top_p,
            "top_k": a.top_k,
            "max_new_tokens": a.max_new_tokens,
            "k": a.samples,
        },
        "sampling_kind": "prose1",
        "adapter": "adapter",  # unmerged, mounted by `engine=hf`
        "lens_card": {k: card.get(k) for k in ("repo", "run", "label", "adapter_subfolder")},
    }
    bundle.check(meta, out)
    out.mkdir(parents=True, exist_ok=True)
    for f in snapshot.iterdir():
        if f.is_file():
            shutil.copy2(f, out / f.name)
    shutil.copytree(adapter, out / "adapter", dirs_exist_ok=True)
    (out / bundle.META).write_text(json.dumps(meta, ensure_ascii=False), encoding="utf-8")
    (out / bundle.DONE).write_text("ok\n")
    made = bundle.load(out)
    print(f"lens bundle -> {made.path}")
    print(
        f"{made.name}: {len(made.layers)} layers {made.layers}, stop ids {meta['stop_ids']}, "
        f"vocabulary {meta['base_vocab']}, adapter unmerged"
    )


if __name__ == "__main__":
    main()
