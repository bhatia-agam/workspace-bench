# Published residuals: the map

`map.json` describes the public dataset
[agu18dec/workspacebench_residuals](https://huggingface.co/datasets/agu18dec/workspacebench_residuals)
for the residual store (`src/wsbench/produce/dataset.py`). The dataset holds vectors, item ids,
layers and positions, and no prompt text, so the map records what the dataset cannot say about
itself: for each capture (today one, `fp32` under `float32-capture/`) and
each dataset folder, every item's store key at the benchmark commit the keys were built on.
The key is the sha256 of the item's exact token ids, read positions, layers and steering.

A read takes an item from the dataset only when the recorded key equals the key of today's
plan row. An item whose prompt, positions or layers changed since the capture is therefore not
found there and is captured with the model instead, until the eval is captured and uploaded
again and the map follows.

The dataset only grows: nothing is replaced or removed when a question bank changes. Its
`full/` folders hold the read plan as it was at commit `e0d62fcd`; the map's capture entry
names that commit, and those folders carry no commit of their own. Its `full-2026-12-02/`
folders hold the questions of the plan at commit `5575a3da` that `full/` lacks (3,057 questions
of 13 evals); each of them carries that commit as its `bench_commit`. A question id can
therefore be listed under both folders of an eval with two keys: the lookup takes the folder
whose key is today's, and the other entry, like every entry of a question that left the bank,
is never matched. With the map as it is, every question of the plan at `5575a3da` is found
except 39 `knowledge_cutoff` questions that are left out of the dataset on purpose.

The dataset's `fast/` folders repeat the fast subset's questions as of `e0d62fcd`. The map
lists an item where the lookup by id and key finds it, under `full/` or `full-2026-12-02/`, so
it names no `fast/` folder. The dataset no longer holds a 16-bit capture: `dtype=bf16` has
nothing to pull and says so.

The file is written by `scripts/residuals_map.py` and is never edited by hand. When every
folder of the capture matches one benchmark commit's plan (the script prints `0 differ` for
each), key the whole capture at that commit and `merge` the part. When folders are added for a
later plan and the others no longer match it whole, key the added folders alone at the commit
they were captured on and `splice` them in; each spliced folder then carries its own
`bench_commit`. That is how the current map was written: `merge` at `e0d62fcd`, then `splice`
of the `full-2026-12-02/` folders at `5575a3da`. A folder whose first path part is not `fast`
is keyed against the full plan. The script's docstring has the commands.
`wsbench capture families=all check=True` then shows what the dataset holds of the current plan.

Run the script with the package versions of `uv.lock`: the keys are hashes of token ids, and a
tokenizer release that splits a text differently gives other keys (transformers 5.25.1 does,
for the Arabic text of 15 questions).

## Other subject models

`models/<set>.json` (one file per subject model, `<set>` being its folder under `adapted/`)
has the same shape as `map.json` for that model's capture, whose vectors live in the same
dataset under `models/<org>--<name>/<model revision, first 12 characters>/<dtype>/`. The
capture's `manifest.json` names that folder as `subdir`; build the part with
`WSB_BANK_ROOT=adapted/<set>` so the keys are those of the model's own banks, and `merge` it
into `models/<set>.json`. `dataset.map_for(model_revision)` returns the map that holds a
capture of the revision, so `wsbench capture model=<id> revision=<sha>` pulls from it. No
model has a file yet.
