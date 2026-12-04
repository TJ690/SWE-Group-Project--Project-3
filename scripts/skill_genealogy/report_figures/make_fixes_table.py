"""Draw fixes_table.png: registry fixes still missing from the most repos (slide 18).

Counts come from ``fix_table`` in scripts/skill_genealogy/analysis/22_fix_examples.py:
for each targeted fix release, the repos of other owners whose behind copy still has
two or more lines the fix took out. The fixes shown are chosen by hand in ``CHOSEN``
(lineage, fix version, a plain description of the change); every number is read from
the data.

Run: .venv/bin/python -m scripts.skill_genealogy.report_figures.make_fixes_table --out <folder>
"""

from __future__ import annotations

import argparse
import importlib.util
from pathlib import Path

from matplotlib.patches import Rectangle

from .style import INK, MUTED, figure, font, save

ROOT = Path(__file__).resolve().parents[3]
_spec = importlib.util.spec_from_file_location(
    "fix_examples", ROOT / "scripts/skill_genealogy/analysis/22_fix_examples.py")
s22 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s22)

# (lineage_id, fix version, what the fix did)
CHOSEN = [
    ("nextlevelbuilder/ui-ux-pro-max-skill::.claude/skills/ui-ux-pro-max", 17,
     "Stop the agent running sudo to install Python"),
    ("obra/superpowers::skills/finishing-a-development-branch", 6,
     "Check the platform before opening a PR"),
    ("addyosmani/agent-skills::skills/security-and-hardening", 14,
     "Allowlist and depth floor for destructive paths"),
    ("sickn33/agentic-awesome-skills::skills/environment-setup-guide", 8,
     "Remove pipe-to-shell install steps"),
    ("sickn33/agentic-awesome-skills::skills/bun-development", 13,
     "Remove pipe-to-shell install steps"),
]

HEADERS = ["Source", "Skill", "What the fix did", "Fixed on", "Repos"]
X = [16, 500, 950]                      # left edges of the text columns
RIGHT = {3: 1740, 4: 1864}              # right edges of the date and count columns
W, ROW_H, HEAD_H, TOP = 1880, 64, 64, 8


def rows():
    table = s22.fix_table("")
    out = []
    for lineage, seq, what in CHOSEN:
        hit = table[(table["lineage"] == lineage) & (table["fix_v"] == seq)]
        if hit.empty:
            raise SystemExit(f"no repos found for {lineage} v{seq}")
        r = hit.iloc[0]
        source, folder = lineage.split("::")
        out.append((source, folder.rsplit("/", 1)[-1], what, r["released"], int(r["repos_2plus"])))
    return sorted(out, key=lambda r: -r[4])


def date_text(iso: str) -> str:
    from datetime import date
    d = date.fromisoformat(iso)
    return f"{d.day} {d:%b %Y}"


def draw(data, out: Path) -> None:
    h = TOP + HEAD_H + ROW_H * len(data) + 8
    fig = figure(W, h)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(h, 0)
    ax.axis("off")

    y = TOP + HEAD_H / 2
    for i, text in enumerate(HEADERS):
        x, ha = (RIGHT[i], "right") if i in RIGHT else (X[i], "left")
        ax.text(x, y, text, ha=ha, va="center", color=MUTED, fontproperties=font(23, "bold"))
    ax.plot([X[0], RIGHT[4]], [TOP + HEAD_H] * 2, color=INK, lw=1.5)

    for r, (source, skill, what, released, repos) in enumerate(data):
        y = TOP + HEAD_H + ROW_H * (r + 0.5)
        if r % 2 == 1:
            ax.add_patch(Rectangle((0, y - ROW_H / 2), W, ROW_H, color="whitesmoke", lw=0))
        cells = [source, skill, what, date_text(released), f"{repos:,}"]
        for i, text in enumerate(cells):
            x, ha = (RIGHT[i], "right") if i in RIGHT else (X[i], "left")
            ax.text(x, y, text, ha=ha, va="center", color=INK,
                    fontproperties=font(25, "bold" if i == 4 else "regular"))
    y_end = TOP + HEAD_H + ROW_H * len(data)
    ax.plot([X[0], RIGHT[4]], [y_end] * 2, color=INK, lw=1)
    # Repos = repos of other owners whose copy is behind the fix and still has 2 or more
    # lines the fix took out; the slide states this above the image.
    save(fig, out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for the PNG file")
    args = parser.parse_args()
    data = rows()
    for row in data:
        print(" | ".join(map(str, row)))
    draw(data, args.out / "fixes_table.png")


if __name__ == "__main__":
    main()
