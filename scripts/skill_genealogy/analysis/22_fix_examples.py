"""Read-only: which single registry fixes are still missing from the most repos.

Script 21 counts copies that missed a targeted fix and still have its old text. This
script breaks the same count down by fix, to find examples worth showing: for each
targeted fix release (``FIX_PATTERN``, fewer than ``BULK_SKILLS`` skills), the number
of repos of other owners whose behind copy still has a line the fix took out, and how
many of them match on two or more such lines (the stronger evidence). Lines and the
line test are those of script 21 and ``lineage_explorer/explorer/fixes.py``.

Only fixes that took lines out are ranked, so a fix that only added text is not
listed. ``--pattern`` keeps fixes whose commit subject matches a regular expression
(default: security and permission words); ``--pattern ''`` lists all. The second
example on the opening slide (nextlevelbuilder/ui-ux-pro-max v17, which stopped the
agent from running ``sudo apt install`` itself) came from this list. Query Q10.18 in
docs/skill_genealogy/code_flow/16_staleness.md. Writes nothing.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/22_fix_examples.py``
"""

from __future__ import annotations

import argparse
import importlib.util
from collections import defaultdict
from pathlib import Path

import duckdb
import pandas as pd

HERE = Path(__file__).resolve().parent
# Script 21 holds the fix rule, the paths and the line test; load it by path, since
# its file name starts with a digit.
_spec = importlib.util.spec_from_file_location("missed_fix_text", HERE / "21_missed_fix_text.py")
s21 = importlib.util.module_from_spec(_spec)
_spec.loader.exec_module(s21)

SERIOUS = (
    r"secur|vulnerab|cve|inject|secret|token|credential|permission|allowed-tools|sudo"
    r"|privilege|sandbox|approval|confirm|bypass|destructive|unsafe|danger|pipe-to-shell"
)


def fix_table(pattern: str = SERIOUS) -> pd.DataFrame:
    """One row per targeted fix: repos of other owners whose behind copy still has its old text."""
    t = s21.t

    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8; SET preserve_insertion_order = false")

    # Q10.18: targeted fix releases with their texts before, at and newest, then every
    # behind copy of another owner tested against the fixes it missed.
    con.execute(f"""
        CREATE TEMP TABLE commits AS
        SELECT repo, commit, any_value(subject) AS subject,
               count(DISTINCT skill_folder) AS skills_touched
        FROM read_parquet('{s21.CHANGES}') GROUP BY 1, 2""")
    con.execute(f"""
        CREATE TEMP TABLE f AS
            SELECT v.lineage_id, v.version_seq, v.release_date, c.subject
            FROM {t("lineage_versions")} v
            JOIN commits c ON c.commit = v.commit
                 AND c.repo = split_part(v.lineage_id, '::', 1)
            WHERE v.version_seq > 1 AND c.skills_touched < {s21.BULK_SKILLS}
              AND regexp_matches(lower(c.subject), '{s21.FIX_PATTERN}')""")
    fixes = con.execute(f"""
        WITH top AS (SELECT lineage_id, max(version_seq) AS top FROM {t("lineage_versions")}
                GROUP BY 1)
        SELECT f.*, b.text AS before, a.text AS after, z.text AS newest
        FROM f JOIN top USING (lineage_id)
        JOIN {t("lineage_versions")} vb ON vb.lineage_id = f.lineage_id
             AND vb.version_seq = f.version_seq - 1
        JOIN {t("lineage_versions")} va ON va.lineage_id = f.lineage_id
             AND va.version_seq = f.version_seq
        JOIN {t("lineage_versions")} vz ON vz.lineage_id = f.lineage_id
             AND vz.version_seq = top.top
        LEFT JOIN read_parquet('{s21.REGISTRY_TEXTS}') b ON b.sha = vb.blob
        LEFT JOIN read_parquet('{s21.REGISTRY_TEXTS}') a ON a.sha = va.blob
        LEFT JOIN read_parquet('{s21.REGISTRY_TEXTS}') z ON z.sha = vz.blob""").df()
    if pattern:
        fixes = fixes[fixes["subject"].str.lower().str.contains(pattern, regex=True)]

    taken_out: dict[str, list[tuple[int, frozenset]]] = defaultdict(list)
    info = {}
    for r in fixes.itertuples():
        out = frozenset(s21.lines(r.before) - s21.lines(r.after) - s21.lines(r.newest))
        if out:
            taken_out[r.lineage_id].append((int(r.version_seq), out))
            info[(r.lineage_id, int(r.version_seq))] = (r.subject, r.release_date, len(out))

    cur = con.execute(f"""
        SELECT s.repo, s.lineage_id, s.held_seq, s.latest_seq, coalesce(h.text, r.text)
        FROM {t("copy_staleness")} s JOIN {t("copy_files")} cf USING (repo, path)
        LEFT JOIN read_parquet('{s21.COPY_TEXTS}') h ON h.sha = s.current_blob
        LEFT JOIN read_parquet('{s21.REGISTRY_TEXTS}') r ON r.sha = s.current_blob
        WHERE cf.presence = 'present' AND s.copy_state IN ('behind', 'stale')
          AND NOT coalesce(cf.same_owner_as_registry, false)""")
    repos, strong = defaultdict(set), defaultdict(set)
    while batch := cur.fetchmany(20_000):
        for repo, lid, held, latest, text in batch:
            if lid not in taken_out or text is None:
                continue
            have = s21.lines(text)
            for seq, out in taken_out[lid]:
                if held < seq <= latest:
                    found = len(out & have)
                    if found:
                        repos[(lid, seq)].add(repo)
                    if found >= 2:
                        strong[(lid, seq)].add(repo)

    table = pd.DataFrame(
        [
            (
                lid,
                seq,
                info[(lid, seq)][1].strftime("%Y-%m-%d"),
                info[(lid, seq)][2],
                len(repos[key]),
                len(strong[key]),
                info[(lid, seq)][0][:90],
            )
            for key in repos
            for lid, seq in [key]
        ],
        columns=["lineage", "fix_v", "released", "lines_out", "repos", "repos_2plus", "subject"],
    )
    return table


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pattern", default=SERIOUS, help="regex on the commit subject")
    parser.add_argument("--top", type=int, default=30)
    args = parser.parse_args()
    table = fix_table(args.pattern)
    pd.set_option("display.width", 250)
    pd.set_option("display.max_colwidth", 90)
    print(
        f"\n== Q10.18 Fixes still missing from the most repos of other owners "
        f"(subject filter: {args.pattern or 'none'}; {len(table):,} fixes with a hit)"
    )
    print(table.sort_values("repos_2plus", ascending=False).head(args.top).to_string(index=False))


if __name__ == "__main__":
    main()
