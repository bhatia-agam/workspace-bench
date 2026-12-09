"""Capture the extra vectors of a lens that reads several vectors per cell (the all-slots O-lens
of Thinking Machines Inkling-2-Mini, agu18dec/mOre-lenses `inkling-2-mini/`): for every plan row
of the evals, the subject's states at the bundle's slot layers (the token embedding and the
saved states the next block reads) at the row's read positions, into the side store
`<store>/slots` that `wsbench read engine=hf` reads them from. The residual store itself is
untouched: it holds the plan layers.

    WSB_BANK_ROOT=adapted/<set> python scripts/looped_slot_capture.py --families a,b \\
        --lens <bundle dir> --model <id or snapshot> --revision <sha> --store <store root> \\
        [--dtype bf16] [--shard 0 --shards 1]
"""

import argparse
from pathlib import Path


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--families", required=True)
    ap.add_argument("--lens", required=True, help="a bundle whose prompts list `slots`")
    ap.add_argument("--model", required=True)
    ap.add_argument("--revision", required=True)
    ap.add_argument("--store", required=True)
    ap.add_argument("--dtype", default="bf16")
    ap.add_argument("--shard", type=int, default=0)
    ap.add_argument("--shards", type=int, default=1)
    a = ap.parse_args()
    from wsbench import readplan
    from wsbench.produce import read, store
    from wsbench.produce.served import bundle

    meta = bundle.load(a.lens).meta
    # a site's own vector is the cell's stored vector; every other slot is captured here
    layers = sorted(
        {
            int(v)
            for layer, p in meta["prompts"].items()
            for v, _ in p.get("slots", [])
            if int(v) != int(layer)
        }
    )
    own = {int(layer) for layer in meta["prompts"]}
    if not layers:
        raise SystemExit(f"{a.lens}: this lens reads one vector per cell; nothing to capture")
    print(f"slot layers {layers} (lens sites {sorted(own)})", flush=True)
    subject = store.Subject(a.model, a.revision, a.dtype)
    side = read.slot_store(store.Store(Path(a.store), a.revision, a.dtype))
    for family in a.families.split(","):
        specs = store.shard(readplan.plan(family), a.shard, a.shards)
        _, counts = store.cells_for(
            side, family, read.slot_specs(specs, layers), subject.tokenizer, backend=subject
        )
        print(counts.line(family), flush=True)
    print(f"slot store -> {side.folder('<eval>')}")


if __name__ == "__main__":
    main()
