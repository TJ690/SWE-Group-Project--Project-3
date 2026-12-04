"""Draw validation_table.png: the checks behind the copy links and states (validation slide).

Every number is read from saved outputs, nothing is typed in:

- results/skill_genealogy_validation/planted_copies.csv  planted copies with a known
  source and start version, run through the real stage 5c, 7a and 10 code
  (scripts/skill_genealogy/checks/planted_copies.py)
- results/skill_genealogy/scope_link_recall.csv  copies proven by their own git history
  (stage 7b): how many the linking finds
- logs/missed_copies.parquet  a random sample of 30,000 texts with no source, searched
  again with a looser search (scripts/skill_genealogy/checks/missed_copies.py)

Run: .venv/bin/python -m scripts.skill_genealogy.report_figures.make_validation_table --out <folder>
"""

from __future__ import annotations

import argparse
from pathlib import Path

import pandas as pd
from matplotlib.patches import Rectangle

from .style import INK, MUTED, RULE, figure, font, save

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
PLANTED = ROOT / "results" / "skill_genealogy_validation" / "planted_copies.csv"
RECALL = ROOT / "results" / "skill_genealogy" / "scope_link_recall.csv"
MISSED = ROOT / "logs" / "missed_copies.parquet"

# Planted kinds grouped the way the slide talks about them.
LIGHT = ["exact_newest", "exact_old", "renamed_old", "add_local30_old"]
HEAVY = ["delete30_old", "delete50_old", "drop_sections30_old"]
NEGATIVE = ["neg_reworded", "neg_template_only", "delete70_old"]

def pct(x: float) -> str:
    return f"{x:.1%}" if x < 0.995 else f"{x:.0%}"


def planted_rows(df: pd.DataFrame) -> list[list[str]]:
    def part(kinds):
        return df[df["kind"].isin(kinds)]

    light, heavy, neg = part(LIGHT), part(HEAVY), part(NEGATIVE)
    one = part(["delete10_old"])
    reorder = part(["reorder_old"])
    linked_ok = df["link_correct"].sum()
    state_ok = df["state_correct"].sum()
    return [
        ["Planted copies: exact, renamed, or 30% lines added", f"{light.planted.sum():,}",
         f"{pct(light.link_correct.sum() / light.planted.sum())} right source"],
        ["Planted copies: 10% of lines deleted", f"{one.planted.sum():,}",
         f"{pct(one.link_correct.sum() / one.planted.sum())} right source"],
        ["Planted copies: sections reordered", f"{reorder.planted.sum():,}",
         f"{pct(reorder.link_correct.sum() / reorder.planted.sum())} right source"],
        ["Planted copies: 30% or more cut", f"{heavy.planted.sum():,}",
         f"{pct(heavy.link_correct.sum() / heavy.planted.sum())} found (limit)"],
        ["Planted texts that are not copies", f"{neg.planted.sum():,}",
         f"{int(neg.linked.sum())} wrong links"],
        ["Planted copies linked to the right source", f"{int(linked_ok):,}",
         f"{pct(state_ok / linked_ok)} right state (stale, up to date…)"],
    ]


def recall_row(df: pd.DataFrame) -> list[str]:
    r = df.set_index("method").loc["any_text_method"]
    return ["Copies proven by their own git history", f"{int(r.proven_pairs):,}",
            f"{pct(r.recall)} found ({pct(r.recall_changed_since_crawl)} if edited)"]


def missed_row(df: pd.DataFrame, sample: int) -> list[str]:
    # The file holds every candidate; only those passing the line rule are missed copies.
    missed = int(df["passes"].sum())
    return ["Random texts with no source: copies we missed", f"{sample:,}",
            f"{missed} ({missed / sample:.2%})"]


HEADERS = ["Check", "Tested", "Result"]
X = [40, 1180, 1840]  # left edge of column 0, right edges of the others
W, ROW_H, HEAD_H, TOP = 1880, 62, 70, 20


def draw(rows, out: Path) -> None:
    n = len(rows)
    h = TOP + HEAD_H + ROW_H * n + 20
    fig = figure(W, h)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(h, 0)
    ax.axis("off")
    for i, text in enumerate(HEADERS):
        ax.text(X[i], TOP + HEAD_H / 2, text, ha="left" if i == 0 else "right", va="center",
                color=MUTED, fontproperties=font(22, "bold"))
    ax.plot([X[0], X[-1]], [TOP + HEAD_H] * 2, color=INK, lw=1.5)
    for r, row in enumerate(rows):
        y = TOP + HEAD_H + ROW_H * (r + 0.5)
        if r % 2 == 1:
            ax.add_patch(Rectangle((X[0] - 16, y - ROW_H / 2), X[-1] - X[0] + 32, ROW_H,
                                   color="whitesmoke", lw=0))
        for i, text in enumerate(row):
            ax.text(X[i], y, text, ha="left" if i == 0 else "right", va="center", color=INK,
                    fontproperties=font(24, "bold" if i == 2 else "regular"))
    ax.plot([X[0], X[-1]], [TOP + HEAD_H + ROW_H * n] * 2, color=RULE, lw=1)
    save(fig, out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for the PNG file")
    parser.add_argument("--missed-sample", type=int, default=30000,
                        help="sample size missed_copies.py was run with")
    args = parser.parse_args()
    rows = planted_rows(pd.read_csv(PLANTED))
    rows += [recall_row(pd.read_csv(RECALL)),
             missed_row(pd.read_parquet(MISSED), args.missed_sample)]
    for row in rows:
        print(" | ".join(row))
    draw(rows, args.out / "validation_table.png")


if __name__ == "__main__":
    main()
