"""Draw the skill genealogy pipeline as one image for the presentation deck.

Boxes name the real modules in src/skill_genealogy/; counts come from the
pipeline tables, so the picture stays in step with the data.

    .venv/bin/python scripts/skill_genealogy/presentation/make_pipeline.py --out <folder>
"""

import argparse
from pathlib import Path

import duckdb
from matplotlib.patches import FancyArrowPatch, FancyBboxPatch

from style import CREAM, INK, MUTED, RULE, SIENNA, figure, save, short
from style import font as _font

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"

W, H = 1760, 640      # drawing area, in slide pixels
PAD_X, PAD_Y = 48, 24  # white margin around the drawing
SCALE = 1.2            # text is enlarged because the slide shows the image at about 80%


def font(size_px, weight="regular", serif=False):
    return _font(size_px * SCALE, weight, serif)


def count(sql: str) -> int:
    return duckdb.sql(sql).fetchall()[0][0]


def numbers() -> dict:
    t = lambda name: f"'{DATA / name}.parquet'"  # noqa: E731
    return {
        "collections": count(f"select count(*) from {t('registries')}"),
        "versions": count(f"select count(*) from {t('lineage_versions')}"),
        "copies": count(f"select count(*) from {t('copy_files')}"),
        "repos": count(f"select count(distinct repo) from {t('copy_files')}"),
        "with_history": count(f"select count(*) from {t('copy_files')} where history_source <> 'none'"),
    }


def box(ax, x, y, w, h, tag, title, num=None, detail=None, module=None, kind="step"):
    fill = {"input": "none", "step": CREAM, "answer": SIENNA}[kind]
    edge = {"input": MUTED, "step": RULE, "answer": SIENNA}[kind]
    text = CREAM if kind == "answer" else INK
    sub = CREAM if kind == "answer" else MUTED
    ax.add_patch(FancyBboxPatch((x, y), w, h, boxstyle="round,pad=0,rounding_size=10",
                                facecolor=fill, edgecolor=edge, linewidth=1.6,
                                linestyle="--" if kind == "input" else "-"))
    if kind == "step":
        ax.add_patch(FancyBboxPatch((x, y), w, 6, boxstyle="square,pad=0", facecolor=SIENNA, edgecolor="none"))
    cy = y + 20
    ax.text(x + 18, cy, tag, color=SIENNA if kind != "answer" else CREAM, va="top",
            fontproperties=font(15, "bold"))
    cy += round(26 * SCALE)
    ax.text(x + 18, cy, title, color=text, va="top", fontproperties=font(21, "bold"))
    cy += round(34 * SCALE)
    if num:
        ax.text(x + 18, cy, num, color=SIENNA if kind != "answer" else CREAM, va="top",
                fontproperties=font(30, serif=True))
        cy += round(42 * SCALE)
    if detail:
        ax.text(x + 18, cy, detail, color=sub, va="top", fontproperties=font(18), linespacing=1.35)
    if module:
        ax.text(x + 18, y + h - 14, module, color=sub, va="bottom", family="monospace",
                fontsize=12 * SCALE * 72 / 100)


def arrow(ax, *points):
    """A line through the given points with an arrowhead at the last one."""
    for a, b in zip(points[:-2], points[1:-1]):
        ax.plot([a[0], b[0]], [a[1], b[1]], color=MUTED, linewidth=1.8, solid_capstyle="butt")
    ax.add_patch(FancyArrowPatch(points[-2], points[-1], arrowstyle="-|>", mutation_scale=18,
                                 color=MUTED, linewidth=1.8, shrinkA=0, shrinkB=2))


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for pipeline.png")
    args = parser.parse_args()
    n = numbers()

    fig = figure(W + 2 * PAD_X, H + 2 * PAD_Y)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(-PAD_X, W + PAD_X)
    ax.set_ylim(H + PAD_Y, -PAD_Y)
    ax.axis("off")

    # inputs
    box(ax, 0, 20, 270, 220, "INPUT", "Skill collections",
        num=f"{n['collections']:,}", detail="registries on GitHub", kind="input")
    box(ax, 0, 420, 270, 220, "INPUT", "GitSkills dataset",
        num="1.9M", detail="distinct texts, Jul 2026", kind="input")
    # steps 1-2 and 3a
    box(ax, 320, 20, 330, 220, "STEP 1–2", "Registry history",
        num=f"{short(n['versions'])} versions", detail="every release of every skill",
        module="download_registry_history.py")
    box(ax, 320, 420, 330, 220, "STEP 3a", "Fingerprint texts",
        detail="MinHash of every text,\nwhole body", module="compare_texts.py")
    # step 3
    box(ax, 700, 190, 340, 260, "STEP 3", "Link each copy",
        num=f"{short(n['copies'])} copies",
        detail="exact, MinHash,\ncontainment, own history", module="find_copies.py")
    # step 3c
    box(ax, 1090, 190, 320, 260, "STEP 3c", "Copy history",
        num=f"{short(n['repos'])} repos", detail="when each copy arrived\nand if it updated",
        module="download_copied_skill_history.py")
    # answers
    box(ax, 1460, 10, 300, 190, "ANSWER", "Where from?", detail="source skill + release", kind="answer")
    box(ax, 1460, 225, 300, 190, "STEP 4 · ANSWER", "Changed?", detail="diff against that release",
        module="measure_copy_changes.py", kind="answer")
    box(ax, 1460, 440, 300, 190, "STEP 5 · ANSWER", "Kept up?", detail="releases missed,\nwhat they added",
        module="measure_staleness.py", kind="answer")

    arrow(ax, (270, 130), (320, 130))
    arrow(ax, (270, 530), (320, 530))
    arrow(ax, (650, 130), (675, 130), (675, 280), (700, 280))
    arrow(ax, (650, 530), (675, 530), (675, 360), (700, 360))
    arrow(ax, (1040, 320), (1090, 320))
    arrow(ax, (870, 190), (870, 105), (1460, 105))
    arrow(ax, (1410, 320), (1460, 320))
    arrow(ax, (1250, 450), (1250, 535), (1460, 535))

    save(fig, args.out / "pipeline.png")


if __name__ == "__main__":
    main()
