#!/usr/bin/env python3
"""Draw the eval-review score charts and their table from the committed scores file.

    uv run --extra dev python scripts/draw_eval_review_charts.py

Reads `docs/results/eval_review/eval_review_scores.json` (per eval and method: the headline
score, its interval and n; the floors; the macros with their number of evals) and writes, beside
it:

- `scores_by_eval.png` / `.svg`: every eval, one bar per lens (O-lens after RL, O-lens before RL,
  NLA, J-lens) with its 95% interval, and the prompt-only baseline as a marker, because a floor
  is not a method. Evals are grouped by the README's categories; core and extended are marked.
- `macro.png` / `.svg`: the macros of the same series on the full, core, extended, fast and
  text-blind sets, each with the number of evals it averages.
- `scores_table.md`: the numbers behind both, the logit lens included, with the footnotes.

Nothing is computed here but the layout: the scores, the macros and the footnotes are the file's.
Needs matplotlib (the `dev` extra).
"""

import argparse
import io
import json
import textwrap
from pathlib import Path

import matplotlib

matplotlib.use("Agg")
import matplotlib.patheffects as pe
import matplotlib.pyplot as plt
from matplotlib.lines import Line2D
from matplotlib.patches import Patch
from PIL import Image  # a dependency of matplotlib

HERE = Path(__file__).resolve().parents[1] / "docs" / "results" / "eval_review"
# one fixed colour per method, the same in both charts; the logit lens is in the table only
COLORS = {
    "olens_after_rl": "#257de0",
    "olens_before_rl": "#f47230",
    "nla": "#00b894",
    "jlens": "#f2a600",
}
BARS = list(COLORS)
INK, INK2, GRID, SURFACE = "#191919", "#666666", "#e7e7e7", "#ffffff"
RING = [
    pe.withStroke(linewidth=3.2, foreground=SURFACE)
]  # the surface gap around the baseline's line
BOX = {
    "boxstyle": "square,pad=0.12",
    "facecolor": SURFACE,
    "edgecolor": "none",
}  # a label interrupts that line
BAR_H = 0.17  # in row units; one eval or one set is a band of four bars

plt.rcParams.update(
    {"font.family": "DejaVu Sans", "svg.fonttype": "none", "svg.hashsalt": "eval-review"}
)


def labels(data):
    return {s["key"]: s["label"] for s in data["series"]}


def axes_style(ax):
    for side in ("top", "right", "left", "bottom"):
        ax.spines[side].set_visible(False)
    ax.tick_params(axis="both", length=0, colors=INK2, labelsize=8.5)
    ax.xaxis.grid(True, color=GRID, linewidth=0.8)
    ax.set_axisbelow(True)
    ax.set_xlim(0, 1)
    ax.set_xticks([0, 0.25, 0.5, 0.75, 1.0])
    ax.set_xticklabels(["0", "0.25", "0.5", "0.75", "1"])
    ax.set_yticks([])


def legend(fig, data, x, y, interval):
    lab = labels(data)
    handles = [Patch(facecolor=COLORS[k], label=lab[k]) for k in BARS]
    handles.append(
        Line2D(
            [],
            [],
            color=INK,
            marker="D",
            markersize=5.5,
            linewidth=1.4,
            label="Prompt-only baseline (a floor, not a method)",
        )
    )
    if interval:
        handles.append(Line2D([], [], color=INK, linewidth=0.9, label="95% interval"))
    fig.legend(
        handles=handles,
        loc="upper left",
        bbox_to_anchor=(x, y),
        ncol=3,
        frameon=False,
        fontsize=8.8,
        handlelength=1.3,
        handleheight=1.0,
        columnspacing=1.6,
        labelspacing=0.5,
        labelcolor=INK,
    )


def baseline_mark(ax, x, top, bottom):
    """The floor of one band: a line across the band's bars and a diamond above them."""
    ax.plot(
        [x, x],
        [top, bottom],
        color=INK,
        linewidth=1.4,
        zorder=5,
        path_effects=RING,
        solid_capstyle="butt",
        clip_on=False,
    )
    ax.plot(
        [x],
        [top],
        marker="D",
        markersize=5.5,
        color=INK,
        markeredgecolor=SURFACE,
        markeredgewidth=1.0,
        zorder=6,
        clip_on=False,
    )


def save(fig, out, name):
    raw = io.BytesIO()
    fig.savefig(raw, format="png", dpi=130, facecolor=SURFACE)
    # a flat chart needs few colours: a 128-colour palette keeps the file small
    Image.open(raw).convert("RGB").quantize(colors=128, dither=Image.Dither.NONE).save(
        out / f"{name}.png", optimize=True
    )
    fig.savefig(out / f"{name}.svg", facecolor=SURFACE, metadata={"Date": None, "Creator": None})
    plt.close(fig)


def wrap(text, width):
    return "\n".join(textwrap.wrap(text, width))


# ------------------------------------------------------------------ chart 1: every eval


def by_eval(data, out):
    evals = data["evals"]
    groups = list(dict.fromkeys(e["group"] for e in evals))
    # y layout, top to bottom: a header line per group, then one band per eval
    y, rows, heads = 0.0, [], []
    for g in groups:
        heads.append((y + 0.1, g))
        y += 0.62
        for e in (e for e in evals if e["group"] == g):
            rows.append((y + 0.5, e))
            y += 1.0
        y += 0.18
    total = y
    fig_h = total * 0.5 + 3.5
    fig = plt.figure(figsize=(9.6, fig_h), facecolor=SURFACE)
    top, bottom = 1 - 1.72 / fig_h, 1.42 / fig_h
    ax = fig.add_axes((0.335, bottom, 0.50, top - bottom))
    axes_style(ax)
    ax.set_ylim(total, 0)
    ax.tick_params(axis="x", top=True, labeltop=True)
    ax.set_xlabel("score (0 to 1)", fontsize=8.8, color=INK2)
    tx = ax.get_yaxis_transform()  # x in axes fraction, y in data
    for yy, g in heads:
        ax.text(
            -0.61, yy + 0.2, g, transform=tx, fontsize=9.6, color=INK, weight="bold", va="center"
        )
        ax.plot(
            [-0.61, 1.31],
            [yy - 0.14, yy - 0.14],
            transform=tx,
            color=GRID,
            linewidth=0.8,
            clip_on=False,
        )
    ax.text(
        1.115,
        -0.55,
        "O-lens\nafter RL",
        transform=tx,
        fontsize=7.8,
        color=INK2,
        ha="center",
        va="bottom",
    )
    ax.text(
        1.25,
        -0.55,
        "prompt-only\nbaseline",
        transform=tx,
        fontsize=7.8,
        color=INK2,
        ha="center",
        va="bottom",
    )
    for yc, e in rows:
        marks = "".join(f" [{k}]" for k in e["footnotes"])
        ax.text(
            -0.61, yc - 0.17, e["title"] + marks, transform=tx, fontsize=9, color=INK, va="center"
        )
        n = e["scores"]["olens_after_rl"]["n"]
        ax.text(
            -0.61,
            yc + 0.2,
            f"{e['tier']} · n {n:,} {e['n_counts']}",
            transform=tx,
            fontsize=7.6,
            color=INK if e["tier"] == "core" else INK2,
            va="center",
        )
        for i, k in enumerate(BARS):
            yb = yc + (i - 1.5) * BAR_H
            s = e["scores"].get(k)
            if s is None:
                ax.text(
                    0.008, yb, "not scored", fontsize=7.2, color=INK2, va="center", style="italic"
                )
                continue
            ax.barh(
                yb,
                s["value"],
                height=BAR_H,
                color=COLORS[k],
                edgecolor=SURFACE,
                linewidth=0.9,
                zorder=3,
            )
            if s["value"] == 0:
                ax.text(0.008, yb, "0", fontsize=7.2, color=INK2, va="center")
            if s["ci_lo"] is not None and s["ci_hi"] > s["ci_lo"]:
                ax.plot(
                    [s["ci_lo"], s["ci_hi"]],
                    [yb, yb],
                    color=INK,
                    linewidth=0.9,
                    zorder=4,
                    alpha=0.75,
                    solid_capstyle="butt",
                )
        floor = e["floors"].get("prompt_only")
        if floor:
            baseline_mark(ax, floor["value"], yc - 2 * BAR_H - 0.07, yc + 2 * BAR_H)
        ax.text(
            1.115,
            yc,
            f"{e['scores']['olens_after_rl']['value']:.2f}",
            transform=tx,
            fontsize=8.6,
            color=INK,
            ha="center",
            va="center",
        )
        ax.text(
            1.25,
            yc,
            f"{floor['value']:.2f}" if floor else "none",
            transform=tx,
            fontsize=8.6,
            color=INK if floor else INK2,
            ha="center",
            va="center",
        )
    fig.text(
        0.03,
        1 - 0.22 / fig_h,
        f"Scores by eval, {data['model']}: four lenses and the prompt-only baseline",
        fontsize=13.5,
        color=INK,
        weight="bold",
        va="top",
    )
    fig.text(
        0.03,
        1 - 0.56 / fig_h,
        "Every eval's headline score. The columns on the right print two of the series; every "
        "number, the logit lens included,\nis in scores_table.md. Where the diamond is right of "
        "the bars, a reader of the prompt text alone scores above the lenses.",
        fontsize=8.8,
        color=INK2,
        va="top",
        linespacing=1.4,
    )
    legend(fig, data, 0.022, 1 - 0.98 / fig_h, interval=True)
    f = data["footnotes"]
    cap = (
        "[a] a rate difference, not a pass rate.  [b] the specificity score; lucky guessing "
        "scores 0.165, above every method.  [c] not scored for token lenses by design; a "
        "precision, in no macro.  [d] the J-lens zeros come from a judge rule: a token list "
        "cannot state a chain or who did what to whom.  [e] the judge model refused 2 "
        "questions for the O-lens before RL; decided ones only.  [f] the judge model refused "
        "some questions; scores are over the decided ones.  The full notes are in "
        "scores_table.md."
    )
    assert set("abcdef") == set(f), "the caption's letters are the file's footnotes"
    fig.text(
        0.03, 0.14 / fig_h, wrap(cap, 142), fontsize=7.9, color=INK2, va="bottom", linespacing=1.4
    )
    save(fig, out, "scores_by_eval")


# ------------------------------------------------------------------ chart 2: the macros

SET_NOTE = {
    "full": "every eval but J-lens concept precision, which is in no macro",
    "core": "the 20 evals a method is reported on",
    "extended": "the evals of the full set that are not core",
    "fast": "18 core evals, part of their questions",
    "text_blind": "questions no text-only reader answers from the prompt",
}


def two_tone(ax, x, y, main, sub, left, pad=5):
    """`main` in ink and `sub` in grey, side by side, right of the point (x, y) or left of it."""
    kw = {
        "textcoords": "offset points",
        "va": "center",
        "zorder": 7,
        "bbox": BOX,
        "annotation_clip": False,
    }
    first, second = (sub, main) if left else (main, sub)
    size = {main: 8.8, sub: 7.8}
    color = {main: INK, sub: INK2}
    sign, ha = (-1, "right") if left else (1, "left")
    t = ax.annotate(
        first, (x, y), xytext=(sign * pad, 0), ha=ha, fontsize=size[first], color=color[first], **kw
    )
    fig = ax.figure
    width = t.get_window_extent(fig.canvas.get_renderer()).width * 72 / fig.dpi  # in points
    ax.annotate(
        second,
        (x, y),
        xytext=(sign * (pad + width + 5), 0),
        ha=ha,
        fontsize=size[second],
        color=color[second],
        **kw,
    )


def macro(data, out):
    sets = data["sets"]
    band = 6.0  # rows per set: the baseline's line, four bars, a gap
    fig_h = len(sets) * 1.32 + 2.8
    fig = plt.figure(figsize=(9.6, fig_h), facecolor=SURFACE)
    top, bottom = 1 - 1.62 / fig_h, 1.18 / fig_h
    ax = fig.add_axes((0.30, bottom, 0.60, top - bottom))
    axes_style(ax)
    ax.set_ylim(len(sets) * band - 0.4, -0.3)
    ax.set_xlabel("macro: mean score over evals (0 to 1)", fontsize=8.8, color=INK2)
    tx = ax.get_yaxis_transform()
    for si, st in enumerate(sets):
        y0 = si * band
        m = data["macros"][st["key"]]
        ax.text(
            -0.45,
            y0 + 1.3,
            st["label"],
            transform=tx,
            fontsize=10.5,
            color=INK,
            weight="bold",
            va="center",
        )
        ax.text(
            -0.45,
            y0 + 2.9,
            wrap(SET_NOTE[st["key"]], 30),
            transform=tx,
            fontsize=7.8,
            color=INK2,
            va="center",
            linespacing=1.35,
        )
        for i, k in enumerate(BARS):
            yb = y0 + 1 + i + 0.5
            ax.barh(
                yb,
                m[k]["value"],
                height=0.9,
                color=COLORS[k],
                edgecolor=SURFACE,
                linewidth=0.9,
                zorder=3,
            )
            two_tone(
                ax,
                m[k]["value"],
                yb,
                f"{m[k]['value']:.3f}",
                f"{m[k]['n_evals']} evals",
                left=False,
            )
        b = m.get("prompt_only")
        if b:
            baseline_mark(ax, b["value"], y0 + 0.45, y0 + 5)
            two_tone(
                ax,
                b["value"],
                y0 + 0.45,
                f"baseline {b['value']:.3f}",
                f"{b['n_evals']} evals",
                left=b["value"] > 0.75,
                pad=8,
            )
        else:
            ax.text(
                0.008,
                y0 + 0.45,
                "no prompt-only baseline is stored for this set",
                fontsize=7.8,
                color=INK2,
                va="center",
                style="italic",
            )
    fig.text(
        0.03,
        1 - 0.22 / fig_h,
        f"Macro scores, {data['model']}: four lenses and the prompt-only baseline",
        fontsize=13.5,
        color=INK,
        weight="bold",
        va="top",
    )
    fig.text(
        0.03,
        1 - 0.56 / fig_h,
        "The plain mean of the per-eval scores on each set. The series are not averaged over "
        "identical evals, so each\nvalue carries the number of evals behind it. The macros have "
        "no stored interval.",
        fontsize=8.8,
        color=INK2,
        va="top",
        linespacing=1.4,
    )
    legend(fig, data, 0.022, 1 - 0.98 / fig_h, interval=False)
    cap = (
        "Fast and text-blind values are derived from the full run's verdicts on those questions. "
        "The baseline's macro is the mean of the per-eval floors, agentic misalignment's left "
        "out. The text-blind macro averages poetry on its 2 listed questions. What each macro "
        "leaves out, and why, is in scores_table.md."
    )
    fig.text(
        0.03, 0.14 / fig_h, wrap(cap, 142), fontsize=7.9, color=INK2, va="bottom", linespacing=1.4
    )
    save(fig, out, "macro")


# ------------------------------------------------------------------ the table


def cell(s, n_ref):
    if s is None:
        return "-"
    return f"{s['value']:.3f}" + (f" (n {s['n']})" if s.get("n") not in (None, n_ref) else "")


def subset_table(data, key, keys, lab):
    lines = [
        "| eval | n | " + " | ".join(lab[k] for k in keys) + " |",
        "|---|---|" + "---|" * len(keys),
    ]
    for e in data["evals"]:
        if e.get(key):
            n = e[key]["olens_after_rl"]["n"]
            lines.append(
                f"| `{e['eval']}` | {n} | "
                + " | ".join(cell(e[key].get(k), n) for k in keys)
                + " |"
            )
    return lines


def table(data, out):
    lab = labels(data)
    keys = [s["key"] for s in data["series"] if s["kind"] == "lens"]
    lines = [
        f"# Eval review: scores of {data['model']}",
        "",
        "Written by `scripts/draw_eval_review_charts.py` from `eval_review_scores.json` (scores "
        f"as of {data['date']}, describing commit `{data['describes_commit']}`; judge: "
        f"{data['judge']}). Do not edit: change the scores file and run the script.",
        "",
        "## Per eval, full bank",
        "",
        "A dash means the method is not scored on that eval. n is the eval's; a method whose n "
        "differs has it in its cell. Letters point to the footnotes.",
        "",
        "| category | eval | set | n | "
        + " | ".join(lab[k] for k in keys)
        + " | prompt-only baseline | lucky guess | notes |",
        "|---|---|---|---|" + "---|" * len(keys) + "---|---|---|",
    ]
    for e in data["evals"]:
        n = e["scores"]["olens_after_rl"]["n"]
        fl = e["floors"]
        lucky = fl.get("lucky_guess")
        lines.append(
            f"| {e['group']} | `{e['eval']}` | {e['tier']} | {n} {e['n_counts']} | "
            + " | ".join(cell(e["scores"].get(k), n) for k in keys)
            + f" | {cell(fl.get('prompt_only'), n)} | {cell(lucky, lucky and lucky['n'])} | "
            + ", ".join(e["footnotes"])
            + " |"
        )
    lines += ["", "### Footnotes", ""] + [f"- **{k}.** {v}" for k, v in data["footnotes"].items()]
    lines += [
        "",
        "## Macros",
        "",
        "Each cell: the macro, then the number of evals it averages.",
        "",
        "| set | " + " | ".join(lab[k] for k in keys) + " | prompt-only baseline |",
        "|---|" + "---|" * len(keys) + "---|",
    ]
    left = []
    for st in data["sets"]:
        m = data["macros"][st["key"]]
        cells = [
            f"{m[k]['value']:.3f} ({m[k]['n_evals']})" if k in m else "-"
            for k in [*keys, "prompt_only"]
        ]
        lines.append(f"| {st['label']} | " + " | ".join(cells) + " |")
        for k in [*keys, "prompt_only"]:
            if k in m and m[k]["left_out"]:
                left.append(
                    f"- {st['label']}, {lab[k]}: " + ", ".join(f"`{x}`" for x in m[k]["left_out"])
                )
    lines += ["", "Shown per eval but not averaged (the reasons are footnotes b and c):", ""]
    lines += left
    lines += ["", "## Notes", ""] + [f"- {x}" for x in data["notes"]]
    lines += ["", "## Per eval, fast set", "", "The fast questions of each eval.", ""]
    lines += subset_table(data, "fast", keys, lab)
    lines += [
        "",
        "## Per eval, text-blind set",
        "",
        "The fast questions that are on the eval's text-blind list.",
        "",
    ]
    lines += subset_table(data, "text_blind", keys, lab)
    (out / "scores_table.md").write_text("\n".join(lines) + "\n", encoding="utf-8")


def main():
    ap = argparse.ArgumentParser(description=__doc__.split("\n")[0])
    ap.add_argument(
        "--data", type=Path, default=HERE / "eval_review_scores.json", help="the scores file"
    )
    ap.add_argument("--out", type=Path, default=HERE, help="directory for the charts and the table")
    a = ap.parse_args()
    data = json.loads(a.data.read_text(encoding="utf-8"))
    a.out.mkdir(parents=True, exist_ok=True)
    by_eval(data, a.out)
    macro(data, a.out)
    table(data, a.out)
    for st in data["sets"]:
        m = data["macros"][st["key"]]
        print(
            st["label"]
            + ": "
            + ", ".join(f"{k} {v['value']:.3f} ({v['n_evals']})" for k, v in m.items())
        )


if __name__ == "__main__":
    main()
