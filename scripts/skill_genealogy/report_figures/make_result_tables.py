"""Draw the result tables of slides 13-15 (RQ1, RQ2, RQ3) as images.

Every number is read from src/data/skill_genealogy/*.parquet:

- rq1_top_skills.png      slide 13: the five most-copied source skills (every copy file)
- rq2_change_states.png   slide 14 left: body of the copy vs its origin release
- rq2_edits_by_link.png   real edits by how the copy was found (no longer on the slide)
- rq2_edits_by_arrival.png slide 14 right: real edits by how the copy arrived
- rq3_updates.png         slide 15 right: copies ever updated, by state now

RQ2 and RQ3 use present copies (copy_files.presence = 'present'). The two slide 14
tables also need the copy's own git history (copy_changes.current_basis =
'latest_history'): 265 present copies have none (the folder sits in a submodule or
another branch), so their arrival is unknown and they are left out of both tables. Each image is
drawn at the width it has on the slide, so text sizes are slide pixels.

Run: .venv/bin/python -m scripts.skill_genealogy.report_figures.make_result_tables --out <folder>
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
from matplotlib.patches import Rectangle

from .style import INK, MUTED, figure, font, save

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
ROW_H, HEAD_H, TOP = 62, 64, 8


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


PRESENT = f"(SELECT repo, path, lineage_id FROM {t('copy_files')} WHERE presence = 'present')"


def pct(x: float) -> str:
    return f"{x:.1%}"


def draw(out: Path, width: int, headers, rows, xs, bold_rows=(), total=True) -> None:
    """A plain table. ``xs``: left edge of column 0, then the right edge of each other column."""
    n = len(rows)
    h = TOP + HEAD_H + ROW_H * n + 8
    fig = figure(width, h)
    ax = fig.add_axes([0, 0, 1, 1])
    ax.set_xlim(0, width)
    ax.set_ylim(h, 0)
    ax.axis("off")

    def put(i, y, text, **kw):
        ax.text(xs[i], y, text, ha="left" if i == 0 else "right", va="center", **kw)

    for i, text in enumerate(headers):
        put(i, TOP + HEAD_H / 2, text, color=MUTED, fontproperties=font(22, "bold"), linespacing=1.1)
    ax.plot([xs[0], xs[-1]], [TOP + HEAD_H] * 2, color=INK, lw=1.5)

    for r, row in enumerate(rows):
        y = TOP + HEAD_H + ROW_H * (r + 0.5)
        last = total and r == n - 1
        if last:
            ax.plot([xs[0], xs[-1]], [y - ROW_H / 2] * 2, color=INK, lw=2)
        elif r % 2 == 1:
            ax.add_patch(Rectangle((0, y - ROW_H / 2), width, ROW_H, color="whitesmoke", lw=0))
        weight = "bold" if last or r in bold_rows else "regular"
        for i, text in enumerate(row):
            put(i, y, text, color=INK, fontproperties=font(24, weight))
    ax.plot([xs[0], xs[-1]], [TOP + HEAD_H + ROW_H * n] * 2, color=INK, lw=1)
    save(fig, out)


def rq1_top_skills(con, out: Path) -> None:
    rows = con.execute(f"""
        SELECT root_lineage, count(*) AS files, count(DISTINCT repo) AS repos
        FROM {t('copy_files')} GROUP BY 1 ORDER BY 2 DESC LIMIT 5""").fetchall()
    cells = []
    for lineage, files, repos in rows:
        repo, folder = lineage.split("::")
        cells.append([f"{repo} · {folder.rsplit('/', 1)[-1]}", f"{files:,}", f"{repos:,}"])
    draw(out / "rq1_top_skills.png", 1064, ["Most-copied source skill", "Files", "Repos"], cells,
         [8, 880, 1056], total=False)


def rq2_change_states(con, out: Path) -> None:
    counts = dict(con.execute(f"""
        SELECT state, count(*) FROM {t('copy_changes')} SEMI JOIN {PRESENT} USING (repo, path, lineage_id)
        WHERE current_basis = 'latest_history'
        GROUP BY 1""").fetchall())
    total = sum(counts.values())
    labels = [("unchanged", "Unchanged"), ("cosmetic", "Cosmetic (< 5% of lines)"),
              ("substantive", "Real edit (5%+ of lines)")]
    cells = [[label, f"{counts.get(k, 0):,}", pct(counts.get(k, 0) / total)] for k, label in labels]
    cells.append(["All", f"{total:,}", "100%"])
    draw(out / "rq2_change_states.png", 760, ["Body of the copy", "Copies", "Share"], cells,
         [8, 590, 752], bold_rows=(2,))


def rq2_edits_by_link(con, out: Path) -> None:
    # history_exact and history_near are both proven by the copy's own history.
    names = {"exact": "Exact", "near": "MinHash", "history_exact": "Own history",
             "history_near": "Own history", "near_contained": "Contained"}
    rows = con.execute(f"""
        SELECT link, count(*), sum((state = 'substantive')::INT)
        FROM {t('copy_changes')} SEMI JOIN {PRESENT} USING (repo, path, lineage_id)
        GROUP BY 1""").fetchall()
    agg: dict[str, list[int]] = {}
    for link, n, real in rows:
        a = agg.setdefault(names[link], [0, 0])
        a[0] += n
        a[1] += real
    cells = [[k, f"{n:,}", f"{real:,}", pct(real / n)]
             for k, (n, real) in sorted(agg.items(), key=lambda kv: -kv[1][0])]
    n_all = sum(v[0] for v in agg.values())
    real_all = sum(v[1] for v in agg.values())
    cells.append(["All", f"{n_all:,}", f"{real_all:,}", pct(real_all / n_all)])
    draw(out / "rq2_edits_by_link.png", 824, ["How the copy\nwas found", "Copies", "Real edits", "Share"],
         cells, [8, 450, 650, 816])


def rq2_edits_by_arrival(con, out: Path) -> None:
    # arrival_group comes from the commit that added the copy (settings
    # ARRIVAL_CHOSEN_MAX = 4, ARRIVAL_BUNDLE_MIN = 20). Copies with no own history
    # (arrival "unknown") are filtered out above.
    names = {"chosen": "Picked alone (1–4)", "small_set": "Small set (5–19)",
             "bundle": "Bundle (20+)", "unknown": "Unknown"}
    rows = dict((g, (n, real)) for g, n, real in con.execute(f"""
        SELECT f.arrival_group, count(*), sum((c.state = 'substantive')::INT)
        FROM {t('copy_changes')} c
        JOIN (SELECT repo, path, lineage_id, arrival_group FROM {t('copy_files')}
              WHERE presence = 'present') f USING (repo, path, lineage_id)
        WHERE c.current_basis = 'latest_history'
        GROUP BY 1""").fetchall())
    cells = [[names[g], f"{rows[g][0]:,}", f"{rows[g][1]:,}", pct(rows[g][1] / rows[g][0])]
             for g in names if g in rows]
    n_all = sum(n for n, _ in rows.values())
    real_all = sum(real for _, real in rows.values())
    cells.append(["All", f"{n_all:,}", f"{real_all:,}", pct(real_all / n_all)])
    draw(out / "rq2_edits_by_arrival.png", 824, ["How the copy\narrived", "Copies", "Real edits", "Share"],
         cells, [8, 450, 650, 816])


def rq3_updates(con, out: Path) -> None:
    rows = con.execute(f"""
        WITH p AS (SELECT s.repo, s.path, s.lineage_id, s.copy_state
                   FROM {t('copy_staleness')} s SEMI JOIN {PRESENT} USING (repo, path, lineage_id)),
        e AS (SELECT repo, path, lineage_id, bool_or(event_kind = 'update') AS updated
              FROM {t('sync_events')} GROUP BY ALL)
        SELECT CASE WHEN copy_state IN ('stale', 'behind') THEN 1
                    WHEN copy_state = 'up_to_date' THEN 2 ELSE 3 END AS g,
               count(e.repo) AS checked, sum(e.updated::INT) AS updated
        FROM p LEFT JOIN e USING (repo, path, lineage_id)
        GROUP BY ROLLUP (g) ORDER BY g NULLS LAST""").fetchall()
    # Checked = copies with a sync event; make_charts.copy_states uses the same base.
    labels = {1: "Stale or behind", 2: "Up to date", 3: "Deleted, older, diverged", None: "All"}
    cells = [[labels[g], f"{checked:,}", f"{int(updated):,}", pct(updated / checked)]
             for g, checked, updated in rows]
    draw(out / "rq3_updates.png", 708, ["State now\n(left chart)", "Checked", "Updated", "Share"],
         cells, [8, 450, 590, 700])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for the PNG files")
    args = parser.parse_args()
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    for make in (rq1_top_skills, rq2_change_states, rq2_edits_by_link, rq2_edits_by_arrival,
                 rq3_updates):
        make(con, args.out)


if __name__ == "__main__":
    main()
