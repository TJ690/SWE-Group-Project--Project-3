"""Draw the charts used in the presentation deck from the skill genealogy tables.

Every number in a chart is computed here from src/data/skill_genealogy/*.parquet,
so rerunning after a pipeline run refreshes the slides.

    .venv/bin/python -m scripts.skill_genealogy.report_figures.make_charts --out <folder>
"""

import argparse
from pathlib import Path

import duckdb

from .style import (
    INK, MUTED, RULE, SIENNA, TAN, bare, figure, font, save, short, swatch,
)

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
EXAMPLE = "obra/superpowers::skills/using-git-worktrees"


def table(name: str) -> str:
    return f"'{DATA / name}.parquet'"


def present(name: str) -> str:
    """A stage 9/10 table limited to copies RQ2 and RQ3 report: still there, own history.

    Copies in deleted repos or folders and in the 3 mirrors stage 6 could not
    clone are left out, as in stage 11 (summarize_results.open_views).
    """
    return (f"(select t.* from {table(name)} t semi join (select repo, path from "
            f"{table('copy_files')} where presence = 'present') p using (repo, path))")


def rows(sql: str):
    return duckdb.sql(sql).fetchall()


def hbars(ax, labels, values, colors, texts, label_px=24, value_px=24, gap=0.28):
    """Horizontal bars, top to bottom, with the value written after each bar."""
    n = len(values)
    ys = list(range(n))[::-1]
    ax.barh(ys, values, height=1 - gap, color=colors)
    top = max(values)
    for y, v, t in zip(ys, values, texts):
        ax.text(v + top * 0.015, y, t, va="center", ha="left", color=INK,
                fontproperties=font(value_px, "bold"))
    ax.set_yticks(ys, labels)
    for lab in ax.get_yticklabels():
        lab.set_fontproperties(font(label_px))
        lab.set_color(MUTED)
    ax.set_xticks([])
    ax.set_xlim(0, top * 1.18)
    bare(ax)


def growth(out: Path):
    """Copy files added per month, Oct 2025 to Jun 2026 (the snapshot ends in July)."""
    data = rows(f"""
        select strftime(coalesce(arrival_date, first_commit_date), '%Y-%m') m, count(*)
        from {table('copy_files')}
        where coalesce(arrival_date, first_commit_date) >= '2025-10-01'
          and coalesce(arrival_date, first_commit_date) <  '2026-07-01'
        group by 1 order by 1""")
    names = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
    labels = [names[int(m[5:]) - 1] for m, _ in data]
    values = [n for _, n in data]
    fig = figure(900, 290)
    ax = fig.add_axes([0, 0.13, 1, 0.8])
    xs = range(len(values))
    ax.bar(xs, values, width=0.78, color=SIENNA)
    for x, v in zip(xs, values):
        ax.text(x, v + max(values) * 0.03, short(v), ha="center", va="bottom",
                color=INK, fontproperties=font(20, "bold"))
    ax.set_xticks(list(xs), labels)
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(font(20))
        lab.set_color(MUTED)
    ax.set_yticks([])
    ax.set_ylim(0, max(values) * 1.15)
    bare(ax)
    ax.spines["bottom"].set_visible(True)
    ax.spines["bottom"].set_color(RULE)
    save(fig, out / "growth.png")


def link_methods(out: Path):
    """How the copies of the example skill were found, by first method that linked them."""
    names = {"exact": "Exact hash", "near": "MinHash", "near_contained": "Contained",
             "history_exact": "Own history", "history_near": "Own history"}
    counts = {}
    for link, n in rows(f"select link, count(*) from {table('copy_files')} "
                        f"where lineage_id = '{EXAMPLE}' group by 1"):
        counts[names[link]] = counts.get(names[link], 0) + n
    order = ["Exact hash", "MinHash", "Contained", "Own history"]
    values = [counts.get(k, 0) for k in order]
    fig = figure(960, 380)
    ax = fig.add_axes([0.24, 0.02, 0.74, 0.96])
    hbars(ax, order, values, [SIENNA] + [TAN] * 3, [f"{v:,}" for v in values])
    save(fig, out / "link_methods.png")


def recall(out: Path):
    """Share of copies proven by their own git history that each method finds."""
    raw = rows(f"select * from {table('link_method_recall')}")
    data = {m: (r_all, r_edit) for m, _, _, r_all, _, _, r_edit in raw}
    proven = (raw[0][1], raw[0][5])  # proven copies, and those edited since the crawl
    order = [("exact", "Exact text"), ("minhash_jaccard", "MinHash"),
             ("containment", "Containment"), ("line_check", "Line check")]
    fig = figure(980, 420)
    ax = fig.add_axes([0.2, 0.0, 0.78, 0.86])
    h = 0.36
    for i, (key, _) in enumerate(order):
        y = len(order) - 1 - i
        a, e = data[key]
        ax.barh(y + h / 2, a, height=h, color=SIENNA)
        ax.barh(y - h / 2, e, height=h, color=TAN)
        ax.text(a + 0.012, y + h / 2, f"{a:.0%}", va="center", color=INK, fontproperties=font(22, "bold"))
        ax.text(e + 0.012, y - h / 2, f"{e:.0%}", va="center", color=INK, fontproperties=font(22, "bold"))
    ax.set_yticks(range(len(order))[::-1], [lab for _, lab in order])
    for lab in ax.get_yticklabels():
        lab.set_fontproperties(font(24))
        lab.set_color(MUTED)
    ax.set_xticks([])
    ax.set_xlim(0, 1.12)
    bare(ax)
    x = swatch(fig, 0.2, 0.92, SIENNA, f"all {short(proven[0])} proven copies", 22)
    swatch(fig, x, 0.92, TAN, f"{short(proven[1])} edited since the crawl", 22)
    save(fig, out / "recall.png")


def edits_by_link(out: Path):
    """Share of copies with a substantive edit, by how the copy was linked."""
    names = {"exact": "Exact", "near": "MinHash", "history_exact": "Own history",
             "history_near": "Own history", "near_contained": "Contained"}
    agg = {}
    for link, n, s in rows(f"select link, count(*), sum((state = 'substantive')::int) "
                           f"from {present('copy_changes')} group by 1"):
        k = names[link]
        tn, ts = agg.get(k, (0, 0))
        agg[k] = (tn + n, ts + s)
    order = ["Exact", "MinHash", "Own history", "Contained"]
    values = [agg[k][1] / agg[k][0] for k in order]
    fig = figure(1500, 300)
    ax = fig.add_axes([0.15, 0.02, 0.83, 0.96])
    hbars(ax, order, values, [SIENNA] * 4, [f"{v:.0%}" if v >= 0.01 else "<1%" for v in values],
          label_px=22, value_px=22, gap=0.3)
    save(fig, out / "edits_by_link.png")


def copy_states(out: Path):
    """State of each checked present copy against its source (slide 15 left).

    Same copies as the slide 15 update table (make_result_tables.rq3_updates):
    present copies with at least one sync event, i.e. a commit that holds a
    release's text exactly, so both halves of the slide share one base.
    """
    names = {"stale": "Stale", "behind": "Behind", "up_to_date": "Up to date",
             "orphaned": "Source deleted", "removed": "Copy deleted",
             "predates_registry": "Older than source", "diverged": "Diverged"}
    data = rows(f"select copy_state, count(*) from {present('copy_staleness')} "
                f"semi join (select distinct repo, path, lineage_id from {table('sync_events')}) "
                "using (repo, path, lineage_id) group by 1 order by 2 desc")
    total = sum(n for _, n in data)
    order = ["stale", "behind", "up_to_date", "orphaned", "removed", "predates_registry", "diverged"]
    counts = dict(data)
    values = [counts.get(k, 0) / total for k in order]
    colors = [SIENNA if k in ("stale", "behind") else TAN for k in order]
    texts = [f"{v:.0%}" if v >= 0.01 else "<1%" for v in values]
    fig = figure(1000, 440)
    ax = fig.add_axes([0.24, 0.02, 0.74, 0.96])
    hbars(ax, [names[k] for k in order], values, colors, texts)
    save(fig, out / "copy_states.png")


def versions_held(out: Path):
    """Which release each live copy of the example skill holds."""
    data = dict(rows(f"""
        select held_seq, count(*) from {present('copy_staleness')}
        where lineage_id = '{EXAMPLE}' and copy_state in ('stale', 'behind', 'up_to_date')
        group by 1"""))
    latest = rows(f"select max(version_seq) from {table('lineage_versions')} where lineage_id = '{EXAMPLE}'")[0][0]
    commands, fix = 6, 8  # v6 rewrote the shell commands; v8 removed the global path fallback
    seqs = list(range(1, latest + 1))
    values = [data.get(s, 0) for s in seqs]
    colors = ["tab:red" if s < commands else "tab:orange" if s < fix else "tab:gray" if s < latest else "tab:green" for s in seqs]
    fig = figure(880, 300)
    ax = fig.add_axes([0, 0.24, 1, 0.72])
    ax.bar(seqs, values, width=0.8, color=colors)
    for s, v in zip(seqs, values):
        ax.text(s, v + max(values) * 0.03, f"{v:,}", ha="center", va="bottom", color=INK,
                fontproperties=font(20, "bold"))
    ax.set_xticks(seqs, [f"v{s}" for s in seqs])
    for lab in ax.get_xticklabels():
        lab.set_fontproperties(font(20))
        lab.set_color(MUTED)
    ax.set_yticks([])
    ax.set_ylim(0, max(values) * 1.18)
    bare(ax)
    ax.spines["bottom"].set_visible(True)
    ax.spines["bottom"].set_color(RULE)
    x = 0.0
    for color, text in [("tab:red", "missed the new commands"), ("tab:orange", "missed the fix"),
                        ("tab:gray", "has the fix"), ("tab:green", "latest")]:
        x = swatch(fig, x, 0.02, color, text)
    save(fig, out / "versions_held.png")


def main():
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, required=True, help="folder for the PNG files")
    args = parser.parse_args()
    for draw in (growth, link_methods, recall, edits_by_link, copy_states, versions_held):
        draw(args.out)


if __name__ == "__main__":
    main()
