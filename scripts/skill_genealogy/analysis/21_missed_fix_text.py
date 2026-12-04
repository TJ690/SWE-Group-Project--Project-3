"""Read-only: copies that missed a registry fix and still have the text the fix took out.

Script 19 counts copies that are behind a release whose commit subject says it is a
fix. That says nothing about the copy's text: the copy may have made the same change
itself. This script applies the line check of the lineage app's Scan a repo page
(``lineage_explorer/explorer/fixes.py``) to every such copy:

1. A fix is a release whose commit subject matches ``FIX_PATTERN`` and whose commit
   touched fewer than ``BULK_SKILLS`` skill folders (script 19's targeted rule).
2. The fix's lines: lines of the version before the fix that the fix took out and the
   newest version does not have, and lines the fix put in that the newest version
   still has. Lines are trimmed, lower-cased, list markers dropped, spaces joined;
   lines under ``MIN_CHARS`` characters or without a letter are ignored.
3. A copy still has the old text if its current SKILL.md has any taken-out line; for
   a fix that only put lines in, if it has none of them.

Population: copies in repos still online (``presence = 'present'``) in state behind or
stale, with at least one targeted fix release between the version they hold and the
newest. A copy whose current text is not stored is counted as "no text". The line test
errs both ways (fixes.py docstring): a reworded old step is missed, a generic shared
line can flag. Queries Q10.15-Q10.17 in docs/skill_genealogy/code_flow/16_staleness.md.
Writes nothing.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/21_missed_fix_text.py``
"""

from __future__ import annotations

import re
from collections import defaultdict
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
CHANGES = DATA / "registry_history" / "registry_history_changes.parquet"
REGISTRY_TEXTS = DATA / "registry_history" / "registry_history_texts.parquet"
COPY_TEXTS = DATA / "copied_skill_history" / "copied_skill_history_texts.parquet"
# Same rule and constants as script 19 and lineage_explorer/explorer/fixes.py.
FIX_PATTERN = r"^(fix|fixes|fixed|bugfix|hotfix)\b|^fix[(:!]|\bsecurity\b|\bvulnerab|\bcve-\d"
BULK_SKILLS = 20
MIN_CHARS = 15
DAYS_PER_MONTH = 30.44
_MARKER_RE = re.compile(r"^(?:[-*+>]|\d+[.)])\s+")


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def lines(text: str | None) -> set[str]:
    if not text:
        return set()
    out = set()
    for raw in text.splitlines():
        line = _MARKER_RE.sub("", " ".join(raw.split()).lower())
        if len(line) >= MIN_CHARS and any(ch.isalpha() for ch in line):
            out.add(line)
    return out


def missed_fix_rows(con) -> pd.DataFrame:
    """One row per behind copy that missed a targeted fix, with what its text shows (Q10.15-Q10.17).

    Also used by 26_report_tables.py, so the report's count and this script agree.
    """
    # Q10.15: targeted fix releases, and the behind copies that missed at least one.
    con.execute(f"""
        CREATE TEMP TABLE commits AS
        SELECT repo, commit, any_value(subject) AS subject,
               count(DISTINCT skill_folder) AS skills_touched
        FROM read_parquet('{CHANGES}') GROUP BY 1, 2""")
    con.execute(f"""
        CREATE TEMP TABLE fixes AS
        SELECT v.lineage_id, v.version_seq, v.release_date
        FROM {t("lineage_versions")} v
        JOIN commits c ON c.commit = v.commit AND c.repo = split_part(v.lineage_id, '::', 1)
        WHERE v.version_seq > 1 AND c.skills_touched < {BULK_SKILLS}
          AND regexp_matches(lower(c.subject), '{FIX_PATTERN}')""")
    con.execute(f"""
        CREATE TEMP TABLE pop AS
        SELECT s.repo, s.path, s.lineage_id, s.held_seq, s.latest_seq, s.as_of_date,
               s.current_blob, coalesce(cf.same_owner_as_registry, false) AS same_owner
        FROM {t("copy_staleness")} s JOIN {t("copy_files")} cf USING (repo, path)
        WHERE cf.presence = 'present' AND s.copy_state IN ('behind', 'stale')
          AND EXISTS (SELECT 1 FROM fixes f WHERE f.lineage_id = s.lineage_id
                      AND f.version_seq > s.held_seq AND f.version_seq <= s.latest_seq)""")

    # Q10.16: the lines each fix took out and put in (version before, fix, newest).
    texts = con.execute(f"""
        WITH need AS (
            SELECT DISTINCT f.lineage_id, f.version_seq FROM fixes f
            JOIN (SELECT DISTINCT lineage_id FROM pop) p USING (lineage_id)),
        top AS (SELECT lineage_id, max(version_seq) AS top FROM {t("lineage_versions")}
                GROUP BY 1)
        SELECT n.lineage_id, n.version_seq, b.text AS before, a.text AS after, z.text AS newest
        FROM need n JOIN top USING (lineage_id)
        JOIN {t("lineage_versions")} vb ON vb.lineage_id = n.lineage_id
             AND vb.version_seq = n.version_seq - 1
        JOIN {t("lineage_versions")} va ON va.lineage_id = n.lineage_id
             AND va.version_seq = n.version_seq
        JOIN {t("lineage_versions")} vz ON vz.lineage_id = n.lineage_id
             AND vz.version_seq = top.top
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') b ON b.sha = vb.blob
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') a ON a.sha = va.blob
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') z ON z.sha = vz.blob""").df()
    fix_lines: dict[str, list[tuple[int, frozenset, frozenset]]] = defaultdict(list)
    no_change = 0
    for r in texts.itertuples():
        old, new, top = lines(r.before), lines(r.after), lines(r.newest)
        out, put_in = frozenset(old - new - top), frozenset((new - old) & top)
        if out or put_in:
            fix_lines[r.lineage_id].append((int(r.version_seq), out, put_in))
        else:
            no_change += 1
    dates = {(lid, int(seq)): d for lid, seq, d in con.execute("SELECT * FROM fixes").fetchall()}
    print(
        f"\n== Q10.16 Fix releases missed by some copy: {len(texts):,}; with a line change "
        f"left to test: {len(texts) - no_change:,}; none left (not tested): {no_change:,}"
    )

    # Q10.17: each copy's current text against the fixes it missed.
    cur = con.execute(f"""
        SELECT p.repo, p.path, p.lineage_id, p.held_seq, p.latest_seq, p.as_of_date,
               p.same_owner, coalesce(h.text, r.text) AS text
        FROM pop p
        LEFT JOIN read_parquet('{COPY_TEXTS}') h ON h.sha = p.current_blob
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') r ON r.sha = p.current_blob""")
    out_rows = []
    while batch := cur.fetchmany(20_000):
        for repo, path, lid, held, latest, as_of, same_owner, text in batch:
            if text is None:
                out_rows.append((repo, path, same_owner, "no text", None, None, 0))
                continue
            have = lines(text)
            hit_seq, tested, evidence = None, False, 0
            for seq, out, put_in in fix_lines.get(lid, ()):
                if not held < seq <= latest:
                    continue
                tested = True
                found = out & have
                if found or (not out and not put_in & have):
                    hit_seq = seq if hit_seq is None else min(hit_seq, seq)
                    evidence = max(evidence, len(found) or len(put_in))
            if hit_seq is not None:
                days = (as_of - dates[(lid, hit_seq)]).days
                out_rows.append(
                    (repo, path, same_owner, "still has old text", hit_seq, days, evidence)
                )
            else:
                status = "has the fix's change" if tested else "fix changed no comparable line"
                out_rows.append((repo, path, same_owner, status, None, None, 0))
    return pd.DataFrame(
        out_rows,
        columns=["repo", "path", "same_owner", "status", "fix_seq", "days_since_fix", "lines"],
    )


def main() -> None:
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    res = missed_fix_rows(con)
    con.register("res", res)

    def show(title: str, sql: str) -> None:
        print(f"\n== {title}")
        print(con.execute(sql).df().to_string(index=False))

    show(
        "Q10.17 Behind copies that missed a targeted fix, by what their text shows",
        """SELECT status, count(*) copies, count(DISTINCT repo) repos FROM res
           GROUP BY 1 ORDER BY 2 DESC""",
    )
    show(
        "Q10.17 Count trail (repos)",
        """
        SELECT 'missed a targeted fix commit' step, count(*) copies, count(DISTINCT repo) repos
          FROM res
        UNION ALL SELECT 'still has the old text', count(*), count(DISTINCT repo)
          FROM res WHERE status = 'still has old text'
        UNION ALL SELECT '  of which in repos of other owners', count(*), count(DISTINCT repo)
          FROM res WHERE status = 'still has old text' AND NOT same_owner""",
    )
    show(
        "Q10.17 Days from the first fix still missing to the copy's as-of date",
        f"""
        SELECT count(*) copies, median(days_since_fix) median_days,
               round(median(days_since_fix) / {DAYS_PER_MONTH}, 1) median_months,
               quantile_cont(days_since_fix, 0.25) p25, quantile_cont(days_since_fix, 0.75) p75
        FROM res WHERE status = 'still has old text'""",
    )
    show(
        "Q10.17 Repos with the old text, by months since the oldest fix they still miss",
        """
        WITH r AS (SELECT repo, max(days_since_fix) d FROM res
                   WHERE status = 'still has old text' GROUP BY 1)
        SELECT CASE WHEN d < 30 THEN '0: under 1 month' WHEN d < 91 THEN '1: 1-3 months'
                    WHEN d < 183 THEN '2: 3-6 months' WHEN d < 365 THEN '3: 6-12 months'
                    ELSE '4: over a year' END since_fix, count(*) repos
        FROM r GROUP BY 1 ORDER BY 1""",
    )
    # A flag resting on one line is weaker (a generic line, or one rewritten description).
    show(
        "Q10.17 Strength of the evidence: most fix lines matched in one copy",
        """
        SELECT CASE WHEN lines = 1 THEN '1 line' WHEN lines <= 4 THEN '2-4 lines'
                    ELSE '5+ lines' END evidence, count(*) copies, count(DISTINCT repo) repos
        FROM res WHERE status = 'still has old text' GROUP BY 1 ORDER BY 1""",
    )
    show(
        "Q10.17 Repos with at least one copy flagged on 2+ lines",
        """SELECT count(DISTINCT repo) repos, count(*) copies FROM res
           WHERE status = 'still has old text' AND lines >= 2""",
    )


if __name__ == "__main__":
    main()
