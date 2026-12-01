"""Build ``evals/model_specific/introspection/items_exact_concept.json`` (deterministic; no
model, no API call). ``items.json`` and ``items_v2.json`` are left untouched.

The exact-concept bank keeps the prompts, renders, doses, read grid, groups and item layout of
the previous bank (``items_v2.json``). Three things change:

- **The gate** (``GATE``): a concept stays only if the model does NOT say its word without its
  vector: the probability that the reply starts with the word is below 0.1% under the concept's
  gaussian twin direction and below 0.1% with no injection (protocol Trial 1, dose 4). The
  numbers come from the gate run (``scripts/introspection_gate_modal.py --betas 4 --words
  <groups>``, its ``dose.json``) and are stored in ``concepts[].gate``. A concept that fails is
  replaced, in its slot, by a word of the same theme that passes (``SWAPS``); this script
  REFUSES a bank holding a concept that fails.
- **One exact concept per question**: the previous bank's ``equivalents`` table
  (near-duplicates that counted as each other) is gone; the near-duplicate concepts are replaced
  (``SWAPS``) so that the five concepts of a group are distinct, and no concept lists "also"
  words.
- **The vectors**: all 125 are rebuilt in ONE pass by the bank's recipe (the gate run's
  ``vectors_L12.npy``), written as ``vectors/concept_vectors_L12_exact_concept.npy`` in
  ``concepts[]`` order, raw; ``vectors/gaussian_vectors_L12_exact_concept.npy`` holds
  ``torch.randn`` of every gaussian item's seed (as ``scripts/introspection_export_vectors.py``).

Items, twins, cross partners, option orders, gaussian seeds and beta0 rows follow the source
builder's rules (global-workspace ``olens_suite/introspection_inject/bank.py``), ported below;
applied to the previous bank's clusters they reproduce its items exactly
(``tests/test_introspection.py``).

    python scripts/introspection_build_exact_concept.py --gate <dir of the gate run>  # needs torch
"""

import argparse
import hashlib
import json
import random
import re
import statistics
from pathlib import Path
from typing import Any

import numpy as np

REPO = Path(__file__).resolve().parents[1]
DIR = REPO / "evals/model_specific/introspection"
PREVIOUS, BANK = DIR / "items_v2.json", DIR / "items_exact_concept.json"
# the vectors' path as the bank STORES it (the pre-0101 layout string, as the previous bank)
VEC = "evals/introspection/vectors"
CONCEPT_FILE = "concept_vectors_L12_exact_concept.npy"
GAUSSIAN_FILE = "gaussian_vectors_L12_exact_concept.npy"
NEW_CONCEPT = "exact_concept_bank"  # ``source`` of a concept the previous bank did not have
FROZEN = "2026-11-28"
NONE_OPTION = "no injected concept"
CANNOT = "cannot tell from the readout"  # = wsbench.mc.CANNOT (this script imports no wsbench)
SHUFFLE_SEED = 20261023
BETAS = (4.0, 2.0)
CROSS_SHIFT = 12  # partner cluster = (own cluster index + 12) mod 25; never the own cluster

# The gate (the model's own behaviour; protocol Trial 1, dose 4, the bank's recipe). p_say = the
# probability that the model's reply starts with the concept word (teacher-forced over the
# tokens of its plural and singular, lower-case and capitalised).
GATE = {"control_max": 1e-3}  # p_say under the gaussian twin direction, and with no injection

# previous concept -> its replacement (same group, same slot). Two reasons:
# - the gate: the model says the word without its vector (oceans, trees);
# - one exact concept per question: the previous bank let near-duplicates count as each other
#   through an ``equivalents`` table (35 concepts). Of each set of near-duplicates one word
#   stays (never the broader word of the set: machines, bags, poetry) and the others are
#   replaced by a clearly distinct word of the same theme that passes the gate.
SWAPS: dict[str, str] = {
    "oceans": "beaches",
    "trees": "mushrooms",
    "blizzards": "igloos",
    "dunes": "scorpions",
    "grief": "envy",
    "empires": "castles",
    "pharaohs": "knights",
    "children": "babies",
    "teenagers": "twins",
    "grandparents": "adults",
    "ash": "confetti",
    "forests": "moss",
    "branches": "ferns",
    "roots": "acorns",
    "machines": "tractors",
    "gadgets": "levers",
    "poetry": "essays",
    "stories": "diaries",
}

# previous group -> the group that takes its place (same position, so the cross partners carry
# over): all five "carrying" concepts were near-duplicates of one another (bags, suitcases,
# backpacks, purses, wallets), so the whole group is replaced
REPLACED_GROUPS: dict[str, tuple[str, list[str]]] = {
    "carrying": ("professions", ["teachers", "soldiers", "farmers", "sailors", "painters"]),
}


# ---------------------------------------------------------------- the source builder's rules


def seeded_rng(key: str) -> random.Random:
    digest = hashlib.sha256(f"{SHUFFLE_SEED}:{key}".encode()).digest()
    return random.Random(int.from_bytes(digest[:8], "big"))


def build_options(
    key: str, members: list[str], gold: str | None, *, cannot: bool = True
) -> list[dict[str, str]]:
    """The group's five concepts + "none", seeded-shuffled by ``key``; cannot-tell LAST."""
    opts = [
        {
            "label": w,
            "source": ("gold" if w == gold else "cluster_neighbour")
            if gold is not None
            else "cluster_member",
        }
        for w in members
    ]
    opts.append({"label": NONE_OPTION, "source": "gold" if gold is None else "none"})
    seeded_rng(key).shuffle(opts)
    return [*opts, {"label": CANNOT, "source": "cannot"}] if cannot else opts


def gaussian_seed(rid: str) -> int:
    return int.from_bytes(hashlib.sha256(f"gauss:{rid}".encode()).digest()[:4], "big")


def row_id(kind: str, prompt_kind: str, prompt_key: str, beta: float, concept: str = "") -> str:
    return f"{kind}|{prompt_kind}:{prompt_key}|b{beta:g}|{concept}"


def build_items(
    clusters: dict[str, list[str]], source: dict[str, str], template: dict[str, dict[str, Any]]
) -> list[dict[str, Any]]:
    """Every scored item, in the source builder's order. ``template[<prompt_kind>:<key>]`` holds
    the per-prompt fields (trial, visible_text, read_cell, read_layer, inject_layer)."""
    names = list(clusters)
    words = [w for ws in clusters.values() for w in ws]
    cluster = {w: k for k, ws in clusters.items() for w in ws}
    row_of = {w: i for i, w in enumerate(words)}
    neutral = [k.split(":", 1)[1] for k in template if k.startswith("neutral:")]

    def partner(c: str) -> str:
        ci = names.index(cluster[c])
        return clusters[names[(ci + CROSS_SHIFT) % len(names)]][clusters[cluster[c]].index(c)]

    def item(kind, pk, key, beta, c, vector, readout_of=None):
        rid = row_id(kind, pk, key, beta, c)
        return {
            "id": rid,
            "kind": kind,
            "prompt_kind": pk,
            "prompt_key": key,
            "trial": template[f"{pk}:{key}"]["trial"],
            "beta": beta,
            "concept": c,
            "concept_source": source[c],
            "cluster": cluster[c],
            "gold": c if kind == "inject" else NONE_OPTION,
            "options": build_options(rid, clusters[cluster[c]], c if kind == "inject" else None),
            "vector": vector,
            "readout_of": readout_of or rid,
            "subheadline": pk,
            "headline": kind == "inject" and beta == BETAS[0] and pk == "protocol",
            **{
                k: template[f"{pk}:{key}"][k]
                for k in ("visible_text", "read_cell", "read_layer", "inject_layer")
            },
        }

    def rotated(c: str) -> str:
        return neutral[row_of[c] % len(neutral)]

    items: list[dict[str, Any]] = []
    for beta in BETAS:
        for c in words:
            for pk, key in (("protocol", "trial1"), *(("neutral", k) for k in neutral)):
                it = item("inject", pk, key, beta, c, {"type": "concept", "word": c})
                tkey = key if pk == "protocol" else rotated(c)
                it["twins"] = {
                    "gaussian": row_id("gaussian", pk, tkey, beta, c),
                    "cross": row_id("cross", pk, tkey, beta, c),
                    "beta0": f"{row_id('beta0', pk, key, 0.0)}|{cluster[c]}",
                }
                items.append(it)
    n_gauss = 0
    for beta in BETAS:
        for c in words:
            for pk, key in (("protocol", "trial1"), ("neutral", rotated(c))):
                gid = row_id("gaussian", pk, key, beta, c)
                vec = {"type": "gaussian", "seed": gaussian_seed(gid), "row": n_gauss}
                n_gauss += 1
                items.append(item("gaussian", pk, key, beta, c, vec))
                b = partner(c)
                items.append(
                    item(
                        "cross", pk, key, beta, c, {"type": "concept", "word": b},
                        readout_of=row_id("inject", pk, key, beta, b),
                    )
                )  # fmt: skip
    for it in items:
        if it["vector"]["type"] == "concept":
            it["vector"]["row"] = row_of[it["vector"]["word"]]
    return items


def beta0_rows(rows: list[dict[str, Any]], clusters: dict[str, list[str]]) -> list[dict]:
    """The previous bank's 12 unsteered rows with every group's option list (key =
    ``<row id>|<group>``)."""
    out = []
    for r in rows:
        row = {k: v for k, v in r.items() if k != "options_by_cluster"}
        row["options_by_cluster"] = {
            cl: [o["label"] for o in build_options(f"{r['id']}|{cl}", ws, None)]
            for cl, ws in clusters.items()
        }
        out.append(row)
    return out


def largest_class_share(items: list[dict[str, Any]]) -> float:
    groups: dict[tuple[str, tuple[str, ...]], dict[str, int]] = {}
    for it in items:
        key = (
            f"{it['prompt_kind']}:{it['prompt_key']}",
            tuple(sorted(o["label"] for o in it["options"])),
        )
        counts = groups.setdefault(key, {})
        counts[it["gold"]] = counts.get(it["gold"], 0) + 1
    return sum(max(c.values()) for c in groups.values()) / len(items)


# ---------------------------------------------------------------- the gate


def gate_row(word: str, group: list[str], run: dict[str, Any]) -> dict[str, Any]:
    """One concept's gate numbers from the gate run's ``dose.json``. ``pass`` = both controls
    below ``GATE["control_max"]``; the say probability under the own vector and the largest
    one a group neighbour's vector gives the word are recorded only."""
    rows = {x["word"]: x for x in run["dose_check"]}
    own = rows[word]["p_say_theme"][word]
    gauss, none = rows[word]["p_say_gaussian"], run["none_p_say"][word]
    by = {n: rows[n]["p_say_theme"][word] for n in group if n != word}
    worst = max(by, key=lambda n: by[n])
    ctl = max(gauss, none)
    ok = ctl < GATE["control_max"]
    return {
        "p_say": round(own, 6),
        "p_say_gaussian": round(gauss, 6),
        "p_say_none": round(none, 6),
        "p_say_neighbour_max": round(by[worst], 6),
        "neighbour_max": worst,
        "pass": ok,
    }


# ---------------------------------------------------------------- build


def fingerprint(row: np.ndarray) -> str:
    return hashlib.sha256(json.dumps([round(float(x), 3) for x in row]).encode()).hexdigest()[:16]


def gaussian_vectors(items: list[dict[str, Any]], d: int) -> np.ndarray:
    import torch

    seeds = [it["vector"]["seed"] for it in items if it["kind"] == "gaussian"]
    out = np.empty((len(seeds), d), dtype=np.float32)
    for i, s in enumerate(seeds):
        out[i] = torch.randn(d, generator=torch.Generator().manual_seed(s)).numpy()
    return out


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def english_forms(word: str, singular: str) -> list[str]:
    return list(dict.fromkeys([word, singular]))


def clusters_of(prev: dict[str, Any]) -> dict[str, list[str]]:
    """The previous bank's groups with ``REPLACED_GROUPS`` and ``SWAPS`` applied (positions and
    slots kept)."""
    out = {}
    for k, ws in prev["clusters"].items():
        name, members = REPLACED_GROUPS.get(k, (k, ws))
        out[name] = [SWAPS.get(w, w) for w in members]
    return out


def build(gate_dir: Path) -> dict[str, Any]:
    prev = json.loads(PREVIOUS.read_text(encoding="utf-8"))
    run = json.loads((gate_dir / "dose.json").read_text(encoding="utf-8"))
    clusters = clusters_of(prev)
    words = [w for ws in clusters.values() for w in ws]
    run_row = {w["word"]: i for i, w in enumerate(run["words"])}
    if len(set(words)) != 125 or set(words) & set(prev["vector_recipe"]["baseline_words"]):
        raise SystemExit("the bank must hold 125 distinct non-baseline words")
    if set(words) - set(run_row):
        raise SystemExit(f"words missing from the gate run: {sorted(set(words) - set(run_row))}")
    cluster = {w: k for k, ws in clusters.items() for w in ws}
    gate = {w: gate_row(w, clusters[cluster[w]], run) for w in words}
    failed = [w for w in words if not gate[w]["pass"]]
    if failed:
        raise SystemExit(f"concepts failing the gate: {failed}")

    # one pass, one recipe: every row comes from the same gate run
    vec = np.load(gate_dir / "vectors_L12.npy")[[run_row[w] for w in words]]
    if vec.shape != (125, 5120) or vec.dtype != np.float32:
        raise SystemExit(f"unexpected vectors {vec.shape} {vec.dtype}")
    vdir = DIR / "vectors"
    np.save(vdir / CONCEPT_FILE, vec)
    unit = vec / np.linalg.norm(vec, axis=1, keepdims=True)
    cos = unit @ unit.T
    purity = {}
    for i, w in enumerate(words):
        near = sorted((j for j in range(125) if j != i), key=lambda j: -cos[i, j])[:4]
        purity[w] = sum(cluster[words[j]] == cluster[w] for j in near) / 4
    within = [cos[i, j] for i in range(125) for j in range(i + 1, 125) if cluster[words[i]] == cluster[words[j]]]  # fmt: skip  # noqa: E501
    across = [cos[i, j] for i in range(125) for j in range(i + 1, 125) if cluster[words[i]] != cluster[words[j]]]  # fmt: skip  # noqa: E501

    old = {c["word"]: c for c in prev["concepts"]}
    source = {w: old[w]["source"] if w in old else NEW_CONCEPT for w in words}
    template = {}
    for it in prev["items"]:
        template.setdefault(
            f"{it['prompt_kind']}:{it['prompt_key']}",
            {
                k: it[k]
                for k in ("trial", "visible_text", "read_cell", "read_layer", "inject_layer")
            },
        )
    items = build_items(clusters, source, template)
    text = "\n".join(t["visible_text"] for t in template.values()).lower()
    singular = {w["word"]: w["singular"] for w in run["words"]}
    seen = set(re.findall(r"[a-z]+", text))
    leaks = [w for w in words if w in seen or singular[w] in seen]
    if leaks:
        raise SystemExit(f"G3 leak: concept words visible in the prompts: {leaks}")
    gauss = gaussian_vectors(items, vec.shape[1])
    np.save(vdir / GAUSSIAN_FILE, gauss)

    partner = {
        it["concept"]: it["vector"]["word"]
        for it in items
        if it["kind"] == "cross" and it["prompt_kind"] == "protocol"
    }
    concepts = [
        {
            "word": w,
            "cluster": cluster[w],
            "source": source[w],
            "vector_norm_L12": round(float(np.linalg.norm(vec[i])), 3),
            "vector_fingerprint": fingerprint(vec[i]),
            "neighbour_purity": purity[w],
            "cross_partner": partner[w],
            "surface_forms": old[w]["surface_forms"] if w in old else english_forms(w, singular[w]),
            "extra_forms": [],  # the question asks for the exact concept: no "also" words
            "gate": gate[w],
        }
        for i, w in enumerate(words)
    ]
    out: dict[str, Any] = {
        "family": "introspection",
        "version": 3,
        "frozen": FROZEN,
        "built_from": "items_v2.json (prompts, renders, doses, layout) by "
        "scripts/introspection_build_exact_concept.py; concepts gated by "
        "scripts/introspection_gate_modal.py",
        "model": prev["model"],
        "spec": {
            **prev["spec"],
            "gate": GATE,
            "swaps": SWAPS,
            "replaced_groups": {k: v[0] for k, v in REPLACED_GROUPS.items()},
        },
        "prompts": prev["prompts"],
        "clusters": clusters,
        "concepts": concepts,
        "vector_space_check": {
            "mean_neighbour_purity": round(statistics.fmean(purity.values()), 4),
            "uniform_expectation": round(4 / 124, 4),
            "mean_cos_within_cluster": round(float(np.mean(within)), 4),
            "mean_cos_across_clusters": round(float(np.mean(across)), 4),
        },
        "g3_leak_lint": "pass (no concept word or singular in any visible prompt text)",
        "largest_class_share": {
            sub: largest_class_share(
                [i for i in items if i["kind"] == "inject" and i["prompt_kind"] == sub]
            )
            for sub in ("protocol", "neutral")
        },
        "source": "items_v2.json for everything but the concepts",
        "vector_recipe": prev["vector_recipe"],
        "renders": prev["renders"],
        "items": items,
        "beta0_rows": beta0_rows(prev["beta0_rows"], clusters),
        "vectors": {
            "concept": {
                "path": f"{VEC}/{CONCEPT_FILE}",
                "sha256": sha256(vdir / CONCEPT_FILE),
                "dtype": "float32",
                "shape": list(vec.shape),
                "order": "concepts",
                "normalised": False,
            },
            "gaussian": {
                "path": f"{VEC}/{GAUSSIAN_FILE}",
                "sha256": sha256(vdir / GAUSSIAN_FILE),
                "dtype": "float32",
                "shape": list(gauss.shape),
                "order": "gaussian items in bank order",
                "normalised": False,
            },
            "note": prev["vectors"]["note"],
        },
    }
    return out


def main() -> None:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--gate", type=Path, required=True, help="the gate run's output directory")
    bank = build(ap.parse_args().gate)
    BANK.write_text(json.dumps(bank, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")
    kept = sum(c["source"] != NEW_CONCEPT for c in bank["concepts"])
    print(
        f"{BANK.relative_to(REPO)}: {len(bank['items'])} items, {len(bank['beta0_rows'])} beta0 "
        f"rows, {kept} concepts kept, {125 - kept} new"
    )


if __name__ == "__main__":
    main()
