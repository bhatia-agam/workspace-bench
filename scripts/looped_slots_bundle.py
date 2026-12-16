"""The lens bundle (`wsbench.produce.served.bundle`) of an O-lens that reads SEVERAL vectors per
site (the all-slots lens of Thinking Machines Inkling-2-Mini: agu18dec/mOre-lenses
`inkling-2-mini/`), for `wsbench read engine=hf`.

What differs from `scripts/looped_bundle.py`, all read from the lens's own card (`olens.json`)
and its prompts file (`code/prompts.json`, the prompts as token ids rendered by the training
code, with the marker positions):
- a prompt holds one marker per slot; `prompts[site]["slots"]` lists, per marker, the layer
  whose vector fills it ([layer, prompt index]; layer -1 = the token embedding) and `slot` is
  the last marker, the site's own vector. `wsbench read engine=hf` takes the other vectors from
  the side store `scripts/looped_slot_capture.py` fills;
- the prompt ids are the file's, not a render of this tokenizer;
- stop tokens are the card's (`read.stop_tokens`).
The adapter stays unmerged under `adapter/`, as in `scripts/looped_bundle.py`.

    PYTHONPATH=src python scripts/looped_slots_bundle.py --snapshot <model snapshot dir> \\
        --adapter <PEFT dir> --card <olens.json> --prompts <prompts.json> --out <bundle dir> \\
        --name olens-after-rl --revision <model sha> [--sites 15,19,...]
"""

import argparse
import json
import re
import shutil
from pathlib import Path


def prompts_of(tok, card: dict, table: dict, sites: list[int]) -> dict[str, dict]:
    read = card["read"]
    (slot_id,) = tok(read["slot_char"], add_special_tokens=False)["input_ids"]
    alpha = float(re.search(r"alpha (\d+(?:\.\d+)?)", read["inject"])[1])
    out = {}
    for site in sites:
        p = table[str(site)]
        want = [[role, int(v)] for role, v in read["slots_per_site"][str(site)]]
        if [[role, int(v)] for role, v in p["slots"]] != want:
            raise SystemExit(f"site {site}: the prompts file and the card list different slots")
        at = [int(i) for i in p["slot_positions"]]
        marks = [i for i, t in enumerate(p["input_ids"]) if t == slot_id]
        if marks != at:
            raise SystemExit(f"site {site}: marker tokens at {marks}, the prompts file says {at}")
        if want[-1] != ["stream", site]:
            raise SystemExit(f"site {site}: the last slot is not the site's own vector")
        out[str(site)] = {
            "ids": [int(t) for t in p["input_ids"]],
            "slot": at[-1],
            "norm": alpha,
            "slots": [[v, i] for (_, v), i in zip(want, at, strict=True)],
            "label": p.get("label", ""),
        }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--snapshot", required=True)
    ap.add_argument("--adapter", required=True)
    ap.add_argument("--card", required=True, help="the checkpoint's olens.json")
    ap.add_argument("--prompts", required=True, help="the lens repo's code/prompts.json")
    ap.add_argument("--out", required=True)
    ap.add_argument("--name", default="")
    ap.add_argument("--revision", required=True, help="the subject model's revision sha")
    ap.add_argument("--sites", default="", help="comma list (default: every site of the card)")
    ap.add_argument("--samples", type=int, default=1)
    a = ap.parse_args()
    from wsbench.produce.backend import load_tokenizer
    from wsbench.produce.served import bundle

    snapshot, adapter, out = Path(a.snapshot), Path(a.adapter), Path(a.out)
    if (out / bundle.DONE).exists():
        raise SystemExit(f"{out} already holds a bundle")
    card = json.loads(Path(a.card).read_text())
    read = card["read"]
    table = json.loads(Path(a.prompts).read_text())[read["prompt_kind"]]
    sites = [int(x) for x in a.sites.split(",") if x] or [int(x) for x in read["sites"]]
    bundle.lora_scaling(adapter)  # refuses anything but a plain LoRA
    tok = load_tokenizer(str(snapshot))
    stops = sorted({int(tok.convert_tokens_to_ids(t)) if t != "<eos>" else int(tok.eos_token_id)
                    for t in read["stop_tokens"]})  # fmt: skip
    rec = read["sampling_of_record"]
    meta = {
        "name": a.name or out.name,
        "model": card["base_model"],
        "model_revision": a.revision,
        "prompts": prompts_of(tok, card, table, sites),
        "stop_ids": stops,
        "ban_ids": [],
        "ban_min_new": 0,
        "base_vocab": len(tok),
        "prefix_ids": [],
        "sampling": {
            "temperature": float(rec["temperature"]),
            "top_p": float(rec["top_p"]),
            "top_k": int(rec["top_k"]),
            "max_new_tokens": int(rec["max_new_tokens"]),
            "k": a.samples,
        },
        "sampling_kind": "prose1",
        "adapter": "adapter",  # unmerged, mounted by `engine=hf`
        "lens_card": {
            k: card.get(k)
            for k in ("repo", "run", "role", "adapter_subfolder", "adapter_sha256", "base_revision")
        },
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
        f"{made.name}: {len(made.layers)} sites {made.layers}, stop ids {meta['stop_ids']}, "
        f"alpha {meta['prompts'][str(made.layers[0])]['norm']}, adapter unmerged"
    )


if __name__ == "__main__":
    main()
