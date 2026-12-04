"""Draw sources_table.png: how far behind copies are, for the 8 sources copied into the most repos.

The same copies as slide 15: present copies (copy_files.presence = 'present') with at
least one sync event, i.e. a commit that holds a release's text exactly (856,896 copies).
Behind + Up to date + Other = 100% in every row. Other = copy deleted, source
removed the skill, older than every release, or diverged. "Missed a risky
update" is a separate share of all copies, not part of that sum.

Run: .venv/bin/python -m scripts.skill_genealogy.report_figures.make_sources_table --out <folder>
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
from matplotlib.patches import Rectangle

from .style import INK, MUTED, RULE, SIENNA, figure, font, save

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"

SQL = f"""
WITH p AS (
    SELECT st.copy_state, st.missed_risky, st.lineage_id, cf.repo AS r
    FROM read_parquet('{DATA}/copy_staleness.parquet') st
    JOIN read_parquet('{DATA}/copy_files.parquet') cf USING (repo, path)
    SEMI JOIN (SELECT DISTINCT repo, path, lineage_id
               FROM read_parquet('{DATA}/sync_events.parquet')) se
         ON se.repo = st.repo AND se.path = st.path AND se.lineage_id = st.lineage_id
    WHERE cf.presence = 'present'),
q AS (SELECT li.repo AS reg, p.* FROM p
      JOIN read_parquet('{DATA}/lineages.parquet') li USING (lineage_id)),
top AS (SELECT reg, count(DISTINCT r) AS repos FROM q GROUP BY 1 ORDER BY 2 DESC LIMIT 8),
agg AS (
    SELECT reg, count(DISTINCT r) AS repos, count(*) AS files,
           round(avg((copy_state IN ('stale', 'behind'))::INT), 3) AS behind,
           round(avg((copy_state = 'up_to_date')::INT), 3) AS up,
           round(avg((copy_state NOT IN ('stale', 'behind', 'up_to_date'))::INT), 3) AS other,
           round(avg(coalesce(missed_risky, false)::INT), 3) AS risky
    FROM q WHERE reg IN (SELECT reg FROM top) GROUP BY 1)
SELECT reg, repos, files, behind, up, other, risky
FROM agg ORDER BY repos DESC
"""

# Total row: every checked copy, not only the 8 sources above.
TOTAL_SQL = f"""
WITH p AS (
    SELECT st.copy_state, st.missed_risky, st.lineage_id, cf.repo AS r
    FROM read_parquet('{DATA}/copy_staleness.parquet') st
    JOIN read_parquet('{DATA}/copy_files.parquet') cf USING (repo, path)
    SEMI JOIN (SELECT DISTINCT repo, path, lineage_id
               FROM read_parquet('{DATA}/sync_events.parquet')) se
         ON se.repo = st.repo AND se.path = st.path AND se.lineage_id = st.lineage_id
    WHERE cf.presence = 'present')
SELECT 'All checked copies', count(DISTINCT p.r), count(*),
       round(avg((copy_state IN ('stale', 'behind'))::INT), 3),
       round(avg((copy_state = 'up_to_date')::INT), 3),
       round(avg((copy_state NOT IN ('stale', 'behind', 'up_to_date'))::INT), 3),
       round(avg(coalesce(missed_risky, false)::INT), 3)
FROM p
"""

HEADERS = ["Source collection", "Repos with\ncopies", "Copy\nfiles",
           "Behind", "Up to\ndate", "Other", "Missed a\nrisky update"]
OTHER = HEADERS.index("Other")
# x position of each column in slide pixels; text column is left-aligned, the rest right-aligned
X = [40, 860, 1060, 1260, 1450, 1640, 1840]
W, ROW_H, HEAD_H, TOP = 1880, 62, 96, 20


def cells(row) -> list[str]:
    reg, repos, files, behind, up, other, risky = row
    return [reg, f"{repos:,}", f"{files:,}", f"{behind:.1%}", f"{up:.1%}",
            f"{other:.1%}", f"{risky:.1%}"]


def draw(rows, out: Path) -> None:
    n = len(rows)
    h = TOP + HEAD_H + ROW_H * n + 120
    fig = figure(W, h)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, W)
    ax.set_ylim(h, 0)
    ax.axis("off")

    y_head = TOP + HEAD_H / 2
    for i, text in enumerate(HEADERS):
        ax.text(X[i], y_head, text, ha="left" if i == 0 else "right", va="center",
                color=MUTED, fontproperties=font(22, "bold"), linespacing=1.1)
    ax.plot([X[0], X[-1]], [TOP + HEAD_H] * 2, color=INK, lw=1.5)

    for r, row in enumerate(rows):
        y = TOP + HEAD_H + ROW_H * (r + 0.5)
        is_total = r == n - 1
        if is_total:
            ax.plot([X[0], X[-1]], [y - ROW_H / 2] * 2, color=INK, lw=2)
        elif r % 2 == 1:
            ax.add_patch(Rectangle(
                (X[0] - 16, y - ROW_H / 2), X[-1] - X[0] + 32, ROW_H, color="whitesmoke", lw=0))
        for i, text in enumerate(cells(row)):
            color = SIENNA if i == OTHER else INK
            ax.text(X[i], y, text, ha="left" if i == 0 else "right", va="center", color=color,
                    fontproperties=font(24, "bold" if is_total else "regular"))
    y_end = TOP + HEAD_H + ROW_H * n
    ax.plot([X[0], X[-1]], [y_end] * 2, color=RULE, lw=1)

    note = ("Behind + Up to date + Other = 100% per row. "
            "Behind: stale or behind. Other: copy deleted, source removed the skill,\n"
            "older than every release, or diverged. Missed a risky update: share of all copies "
            "that missed an update adding a command, network reference or script.")
    ax.text(X[0], y_end + 24, note, ha="left", va="top", color=MUTED,
            fontproperties=font(19), linespacing=1.4)
    save(fig, out)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for the PNG file")
    args = parser.parse_args()
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    rows = con.execute(SQL).fetchall() + con.execute(TOTAL_SQL).fetchall()
    for row in rows:
        print(" | ".join(cells(row)))
    draw(rows, args.out / "sources_table.png")


if __name__ == "__main__":
    main()
