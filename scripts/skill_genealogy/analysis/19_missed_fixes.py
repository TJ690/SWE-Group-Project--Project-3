"""Read-only: how many copies missed a registry release whose commit says it is a fix.

A first, rule-based test of the paper's Claim A ("copies keep defects their source
already fixed", docs/skill_genealogy/paper_direction.md). A release counts as a fix
when the subject of the commit that made it matches ``FIX_PATTERN``. This is a
keyword rule on commit subjects, not a hand label: it is an upper bound until the
pilot labels registry changes by hand. Queries Q10.5-Q10.10 in
docs/skill_genealogy/code_flow/16_staleness.md.

Population: copies in repos still online (``copy_files.presence = 'present'``) that
hold a registry version (``up_to_date``, ``behind`` or ``stale``), as RQ3 counts.
Writes nothing.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/19_missed_fixes.py``
"""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
CHANGES = DATA / "registry_history" / "registry_history_changes.parquet"
# A conventional "fix" subject, or a security word anywhere in it.
FIX_PATTERN = r"^(fix|fixes|fixed|bugfix|hotfix)\b|^fix[(:!]|\bsecurity\b|\bvulnerab|\bcve-\d"
# A commit touching this many skill folders or more is a bulk commit. Bulk "fix" commits
# are mostly clean-ups (typos, front matter, validator warnings; Q10.10), so the
# targeted rule leaves them out.
BULK_SKILLS = 20
AGGREGATOR = "majiayu000/claude-skill-registry"


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def show(con, title: str, sql: str) -> None:
    print(f"\n== {title}")
    print(con.execute(sql).df().to_string(index=False))


def prepare(con) -> None:
    """Create the temp tables ``commits``, ``rel`` and ``p`` (Q10.5-Q10.7).

    Also used by 26_report_tables.py, so the report's missed-fix table and this
    script count the same copies.
    """
    # Q10.5: one subject per registry commit, and how many skill folders the commit touched.
    con.execute(f"""
        CREATE TEMP TABLE commits AS
        SELECT repo, commit, any_value(subject) AS subject,
               count(DISTINCT skill_folder) AS skills_touched
        FROM read_parquet('{CHANGES}') GROUP BY 1, 2""")
    # Q10.6: every release after v1, flagged as a fix by its commit subject.
    con.execute(f"""
        CREATE TEMP TABLE rel AS
        SELECT v.lineage_id, v.version_seq, v.release_date, c.subject, c.skills_touched,
               coalesce(regexp_matches(lower(c.subject), '{FIX_PATTERN}'), false) AS is_fix
        FROM {t("lineage_versions")} v
        LEFT JOIN commits c ON c.commit = v.commit AND c.repo = split_part(v.lineage_id, '::', 1)
        WHERE v.version_seq > 1""")
    # Q10.7: live copies in repos still online, with the first fix release each one missed.
    con.execute(f"""
        CREATE TEMP TABLE p AS
        SELECT s.repo, s.path, s.lineage_id, s.link, s.copy_state, s.as_of_date,
               cf.same_owner_as_registry AS same_owner,
               (SELECT min(r.release_date) FROM rel r
                WHERE r.lineage_id = s.lineage_id AND r.is_fix
                  AND r.version_seq > s.held_seq AND r.version_seq <= s.latest_seq) AS first_missed_fix,
               (SELECT min(r.release_date) FROM rel r
                WHERE r.lineage_id = s.lineage_id AND r.is_fix AND r.skills_touched < {BULK_SKILLS}
                  AND r.version_seq > s.held_seq AND r.version_seq <= s.latest_seq) AS first_missed_small_fix
        FROM {t("copy_staleness")} s JOIN {t("copy_files")} cf USING (repo, path)
        WHERE cf.presence = 'present' AND s.copy_state IN ('up_to_date', 'behind', 'stale')""")


def main() -> None:
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    prepare(con)

    show(
        con,
        "Q10.6 Registry releases after v1 flagged as fixes",
        f"""
        SELECT count(*) releases, count(subject) with_subject, count(*) FILTER (WHERE is_fix) fixes,
               round(avg(is_fix::INT), 3) fix_share,
               count(*) FILTER (WHERE is_fix AND skills_touched >= {BULK_SKILLS}) fixes_in_bulk_commits
        FROM rel""",
    )
    show(
        con,
        "Q10.6 Twelve fix subjects, for a look (seeded)",
        """
        SELECT subject FROM (SELECT DISTINCT subject FROM rel WHERE is_fix)
        USING SAMPLE reservoir(12 ROWS) REPEATABLE (7)""",
    )

    # Q10.8: share of copies that missed a fix release, for both rules, with and without
    # copies in a repo of the registry's own owner (template reuse, not copying).
    def rule(label: str, column: str, where: str) -> str:
        hit = f"{column} IS NOT NULL"
        return f"""
        SELECT '{label}' AS rule_and_population, count(*) copies,
               count(*) FILTER (WHERE {hit}) missed_fix,
               count(DISTINCT repo) FILTER (WHERE {hit}) missed_fix_repos,
               round(avg(({hit})::INT), 3) share,
               median(date_diff('day', {column}, as_of_date)) FILTER (WHERE {hit}) median_days_since
        FROM p WHERE {where}"""

    other_owner = "NOT coalesce(same_owner, false)"
    show(
        con,
        "Q10.8 Copies that missed at least one fix release",
        " UNION ALL ".join(
            [
                rule("any fix commit, all live copies", "first_missed_fix", "true"),
                rule("any fix commit, other owners", "first_missed_fix", other_owner),
                rule(
                    f"targeted fix (< {BULK_SKILLS} skills), all live copies",
                    "first_missed_small_fix",
                    "true",
                ),
                rule(
                    f"targeted fix (< {BULK_SKILLS} skills), other owners",
                    "first_missed_small_fix",
                    other_owner,
                ),
            ]
        ),
    )
    print(
        f"\n{AGGREGATOR} is a registry (kind copier), so its folders are not copy files "
        "and are already outside this population."
    )
    # Q10.9: the same by link kind; exact links cannot be wrongly matched on text.
    show(
        con,
        "Q10.9 Missed a fix release, by link kind",
        """
        SELECT link, count(*) copies,
               round(avg((first_missed_fix IS NOT NULL)::INT), 3) any_fix,
               round(avg((first_missed_small_fix IS NOT NULL)::INT), 3) targeted_fix
        FROM p GROUP BY 1 ORDER BY 2 DESC""",
    )
    # Q10.10: the biggest fix commits, to see what a bulk "fix" is.
    show(
        con,
        f"Q10.10 Largest fix commits (>= {BULK_SKILLS} skills)",
        f"""
        SELECT repo, skills_touched, left(subject, 90) subject FROM commits
        WHERE skills_touched >= {BULK_SKILLS} AND regexp_matches(lower(subject), '{FIX_PATTERN}')
        ORDER BY skills_touched DESC LIMIT 10""",
    )


if __name__ == "__main__":
    main()
