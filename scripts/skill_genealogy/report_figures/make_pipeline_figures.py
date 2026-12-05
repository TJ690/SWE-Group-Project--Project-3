"""Draw the two pipeline figures used in the final report.

- pipeline.png   overview of the method: two inputs, steps 1-5 as in the report's
                 Methodology list, and the three answers
- data_prep.png  the top two rows of pipeline_detailed.png (choose sources and
                 rebuild registries), used in the report's Dataset section

The counts in the overview are the report's headline counts (report/final_report/
final_report.tex, Table "Data counts"). pipeline_detailed.png is the slide diagram;
data_prep.png is cut from it, so it changes when that image changes.

Run: .venv/bin/python -m scripts.skill_genealogy.report_figures.make_pipeline_figures --out <folder>
"""

from __future__ import annotations

import argparse
from pathlib import Path

from matplotlib.patches import FancyArrowPatch, FancyBboxPatch
from PIL import Image, ImageDraw

from .style import INK, MUTED, SIENNA, figure, font, save

W, H = 1856, 690
GRAY = "#6f6f6f"

# Pixel rows of pipeline_detailed.png: the second row's side label ends at 691;
# below FOLDER_BOTTOM the connector to the third row starts, which is blanked out.
DETAILED_CROP_Y = 691
FOLDER_BOTTOM = 646
LANE_LABEL_RIGHT = 120
STUB = (3030, 638, 3046, DETAILED_CROP_Y)  # connector line just under "Folder versions"


def box(ax, x, y, w, h, label, title, number=None, desc=None, kind="step"):
    filled = kind == "answer"
    ax.add_patch(FancyBboxPatch(
        (x, y), w, h, boxstyle="round,pad=0,rounding_size=10",
        facecolor=SIENNA if filled else "white",
        edgecolor=SIENNA if filled else GRAY,
        linewidth=1.6, linestyle="--" if kind == "input" else "-"))
    if kind == "step":
        ax.plot([x + 4, x + w - 4], [y + 2, y + 2], color=SIENNA, linewidth=5, solid_capstyle="butt")
    head = "white" if filled else SIENNA
    text = "white" if filled else INK
    body = "white" if filled else MUTED
    tx = x + 20
    ax.text(tx, y + 30, label, color=head, fontproperties=font(19, "bold"), va="center")
    ax.text(tx, y + 68, title, color=text, fontproperties=font(27, "bold"), va="center")
    ty = y + 68
    if number:
        ax.text(tx, y + 122, number, color="white" if filled else SIENNA, fontproperties=font(40), va="center")
        ty = y + 122
    if desc:
        ax.text(tx, ty + 40, desc, color=body, fontproperties=font(21), va="top", linespacing=1.35)


def arrow(ax, points):
    for (x0, y0), (x1, y1) in zip(points[:-2], points[1:-1]):
        ax.plot([x0, x1], [y0, y1], color=GRAY, linewidth=1.8, solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>", mutation_scale=18,
                                 color=GRAY, linewidth=1.8, shrinkA=0, shrinkB=0))


def overview(out: Path):
    fig = figure(W, H)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(H, 0)
    ax.axis("off")

    bw, bh = 300, 250
    x_in, x_s1, x_s3, x_s4, x_ans = 30, 380, 740, 1100, 1490
    y_top, y_bot, y_mid = 20, 420, 205
    aw, ah = 336, 196

    box(ax, x_in, y_top, bw, bh, "INPUT", "Registries", "4,806", "skill collections\non GitHub", "input")
    box(ax, x_in, y_bot, bw, bh, "INPUT", "GitSkills dataset", "1.9M", "distinct skill texts,\nJuly 2026", "input")
    box(ax, x_s1, y_top, 320, bh, "STEP 1", "Registry history", "817K versions", "every release of\nevery skill")
    box(ax, x_s1, y_bot, 320, bh, "STEP 2", "Text signatures", "1.6M texts", "MinHash of every\nEnglish text, re-hosts")
    box(ax, x_s3, y_mid, 320, 260, "STEP 3", "Link each copy", "1.4M copies", "exact, MinHash,\ncontainment, own history")
    box(ax, x_s4, y_mid, 320, 260, "STEP 4", "Copy history", "63K repos", "when each copy arrived\nand if it updated")
    box(ax, x_ans, 20, aw, ah, "STEP 5 · ANSWER", "Where from?", desc="source skill\nand release", kind="answer")
    box(ax, x_ans, 247, aw, ah, "STEP 5 · ANSWER", "Changed?", desc="compared with\nthat release", kind="answer")
    box(ax, x_ans, 474, aw, ah, "STEP 5 · ANSWER", "Kept up?", desc="releases missed,\nwhat they added", kind="answer")

    gap = 8
    arrow(ax, [(x_in + bw, y_top + 125), (x_s1 - gap, y_top + 125)])
    arrow(ax, [(x_in + bw, y_bot + 125), (x_s1 - gap, y_bot + 125)])
    mid_x = (x_s1 + 320 + x_s3) / 2
    arrow(ax, [(x_s1 + 320, y_top + 125), (mid_x, y_top + 125), (mid_x, y_mid + 70), (x_s3 - gap, y_mid + 70)])
    arrow(ax, [(x_s1 + 320, y_bot + 125), (mid_x, y_bot + 125), (mid_x, y_mid + 190), (x_s3 - gap, y_mid + 190)])
    arrow(ax, [(x_s3 + 320, y_mid + 130), (x_s4 - gap, y_mid + 130)])
    arrow(ax, [(x_s3 + 160, y_mid), (x_s3 + 160, 118), (x_ans - gap, 118)])
    arrow(ax, [(x_s4 + 320, 345), (x_ans - gap, 345)])
    arrow(ax, [(x_s4 + 160, y_mid + 260), (x_s4 + 160, 572), (x_ans - gap, 572)])

    save(fig, out / "pipeline.png")


def data_prep(out: Path):
    src = Image.open(out / "pipeline_detailed.png")
    part = src.convert("RGB").crop((0, 0, src.width, DETAILED_CROP_Y))
    draw = ImageDraw.Draw(part)
    draw.rectangle((LANE_LABEL_RIGHT, FOLDER_BOTTOM, src.width - 12, DETAILED_CROP_Y), fill="white")
    draw.rectangle(STUB, fill="white")
    part.save(out / "data_prep.png")
    print(f"wrote {out / 'data_prep.png'}")


def main():
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=Path("figures/skill_genealogy_presentation"))
    args = ap.parse_args()
    overview(args.out)
    data_prep(args.out)


if __name__ == "__main__":
    main()
