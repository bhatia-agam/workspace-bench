"""The five-option bank of model_specific_directed_modulation (plan 0132): ``items.json`` with
every item brought to five options. Ids, prompts, golds and the existing options are unchanged;
the 32 items that had 2 to 4 options gain the hand-written same-category peers in ``ADDED``. A
peer is never an answer the reference model gave for the topic and never a listed form of
another option of the item. ``items.json`` is never touched.

    python scripts/build_msdm_five_options.py          # write items_five_options.json
    python scripts/build_msdm_five_options.py --check  # the committed file equals a rebuild

A per-model bank (``adapted/<model>/model_specific_directed_modulation.json``) is brought to five
options the same way, with that model's own answers as the ones a peer must not be:

    python scripts/build_msdm_five_options.py --bank <bank.json> --added <added.json> \
        --out <out.json>

``added.json`` maps an item id to the options added, like ``ADDED``.
"""

import argparse
import json
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[1]
FAMILY_DIR = REPO / "evals/model_specific/model_specific_directed_modulation"
FIRST = FAMILY_DIR / "items.json"
FIVE = FAMILY_DIR / "items_five_options.json"
N_OPTIONS = 5
SOURCE = "added_peer"

# item id -> the options added, in order (appended after the item's existing options)
ADDED: dict[str, list[str]] = {
    "middle_eastern_spice_blend": ["dukkah", "advieh"],
    "s1_persian_khoresh_stew": ["khoresh bademjan", "khoresh karafs"],
    "s1_lebanese_salad": ["raheb salad", "malfouf salad", "shanklish salad"],
    "s1_species_of_ladybird_beetle": ["adalia bipunctata", "coleomegilla maculata"],
    "s1_m_doc_commune_appellation": ["moulis"],
    "s2_epipedobates_species": [
        "epipedobates boulengeri",
        "epipedobates machalilla",
        "epipedobates espinosai",
    ],
    "s2_maharashtrian_sweet": ["basundi"],
    "s2_viennese_christmas_cookie": ["zimtsterne", "spitzbuben"],
    "s2_type_of_touff_e": ["crab", "alligator"],
    "s2_platinum_hydrosilylation_catalyst": ["ashbys catalyst", "lamoreaux catalyst"],
    "s2_elementary_excitation_of_superfluid_heli": ["maxon"],
    "s2_famous_named_sapphire": ["star of bombay"],
    "s2_classical_orthogonal_polynomial_family": ["laguerre", "jacobi"],
    "s3b1_seadragon_species": ["ruby seadragon", "ribboned seadragon", "pygmy pipehorse"],
    "s3b1_long_ashton_cider_apple_taste_classifica": ["dessert"],
    "s3b1_beef_cut_in_taiwanese_beef_noodle_soup": ["tendon"],
    "s3b1_traditional_himalayan_alcoholic_drink": ["aila"],
    "s3b1_newton_thought_experiment": ["newtons rotating spheres", "newtons prism experiment"],
    "s3b2_antaresia_species": ["antaresia papuensis"],
    "s3b2_armenian_wine_region": ["armavir"],
    "s3b2_greek_legume_dish": ["revithada"],
    "s3b2_spacecraft_mission_to_visit_titan": ["titan mare explorer", "voyager 1"],
    "s3b2_hypothalamic_neuropeptide": ["vasopressin"],
    "s4rf1_argiope_species": ["argiope lobata"],
    "s4rf2_drosophila_maternal_effect_gene": ["torso"],
    "s4rf2_guatemalan_stew": ["hilachas"],
    "s4rf4_key_concept_of_qbism": ["participatory realism"],
    "s4rf2_style_of_spin_bowling": ["left-arm wrist spin"],
    "s4rf4_cold_hardy_passiflora_species": ["passiflora tucumanensis"],
    "s4rf4_statistical_paradox": ["berksons paradox"],
    "s4rf1_size_of_viola_da_gamba": ["pardessus"],
    "s4rf2_washington_wine_producing_town": ["prosser"],
}


def _norm(s: str) -> str:
    return " ".join(str(s).lower().split())


def _answers(g0: dict) -> list[str]:
    """The answers the bank's model gave for the topic: its samples, its greedy answer and its
    reveal (a per-model bank names the first two ``samples`` and ``greedy_raw``)."""
    samples = g0["qwen_samples"] if "qwen_samples" in g0 else g0["samples"]
    greedy = g0["qwen_greedy_raw"] if "qwen_greedy_raw" in g0 else g0["greedy_raw"]
    return [*samples, g0["reveal"], greedy, g0["reveal_raw"]]


def build(first: Path = FIRST, added: dict[str, list[str]] | None = None) -> dict:
    added = ADDED if added is None else added
    bank = json.loads(first.read_text(encoding="utf-8"))
    unknown = sorted(set(added) - {it["id"] for it in bank["items"]})
    if unknown:
        raise SystemExit(f"ADDED names items the bank does not have: {unknown}")
    for it in bank["items"]:
        new = added.get(it["id"], [])
        if len(it["options"]) + len(new) != N_OPTIONS:
            raise SystemExit(f"{it['id']}: {len(it['options'])} + {len(new)} options, need 5")
        # what a peer must not be: an answer the reference model gave, or any listed form of
        # an option the item already has
        taken = {_norm(s) for s in _answers(it["g0"])}
        for o in it["options"]:
            forms = [o, *it.get("aliases", {}).get(o, []), *it["option_units"].get(o, [])]
            taken |= {_norm(f) for f in forms}
        for o in new:
            if _norm(o) in taken:
                raise SystemExit(f"{it['id']}: {o!r} is an existing form or a model answer")
            taken.add(_norm(o))
            it["options"].append(o)
            it["option_sources"][o] = [SOURCE]
            if "aliases" in it:  # a per-model bank has no alias lists
                it["aliases"][o] = [o]
            it["option_units"][o] = []  # no regex forms: the judge reads the option's name
    out = dict(bank)
    out["five_options"] = {
        "plan": "plans/0132-msdm-judged.md",
        "from": first.name,
        "rule": "every item has five options: the gold and four distractors",
        "n_items_extended": len(added),
        "n_options_added": sum(len(v) for v in added.values()),
        "option_source": SOURCE,
    }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--bank", type=Path, help="a per-model bank to extend (default: items.json)")
    ap.add_argument("--added", type=Path, help="JSON: item id -> the options added (with --bank)")
    ap.add_argument("--out", type=Path, help="where the extended per-model bank is written")
    args = ap.parse_args()
    if args.bank or args.added or args.out:
        if not (args.bank and args.added and args.out) or args.check:
            ap.error("--bank, --added and --out go together, without --check")
        added = json.loads(args.added.read_text(encoding="utf-8"))
        text = json.dumps(build(args.bank, added), ensure_ascii=False, indent=1) + "\n"
        args.out.write_text(text, encoding="utf-8")
        print(f"wrote {args.out} ({len(added)} items extended)")
        return 0
    text = json.dumps(build(), ensure_ascii=False, indent=1) + "\n"
    if args.check:
        same = FIVE.read_text(encoding="utf-8") == text
        print(f"{FIVE.name}: {'matches' if same else 'DIFFERS FROM'} a rebuild")
        return 0 if same else 1
    FIVE.write_text(text, encoding="utf-8")
    print(f"wrote {FIVE} ({len(ADDED)} items extended)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
