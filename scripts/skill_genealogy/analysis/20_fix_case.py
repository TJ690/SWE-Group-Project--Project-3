"""Read-only: one registry fix, followed into the copies that still lack it.

The case study behind the opening slide: obra/superpowers ``using-git-worktrees``,
whose v8 (12 May 2026) removed a step that sent the agent to a legacy global folder
(``~/.config/superpowers/worktrees``). For a lineage, a fix version and a marker
string that only the pre-fix text has, it reports:

- Q10.11 the fix: its commit, and which versions contain the marker (it must be in
  every version before the fix and in none from the fix on, or the case is refused);
- Q10.12 the count trail from every direct copy file to the live copies whose
  current SKILL.md text still contains the marker, by held version;
- Q10.13 how long those copies have gone without the fix: each copy's as-of date
  (stage 16 rule 2) minus the fix's release date;
- Q10.14 whether they ever synced with the registry (stage 16 sync events, A48).

"Still has the old step" is a substring test on the copy's current text, not the
held version: a copy on an old version that rewrote the step itself does not count,
and a copy on a newer version that put the step back does. Queries Q10.11-Q10.14 in
docs/skill_genealogy/code_flow/16_staleness.md. Writes nothing.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/20_fix_case.py``
(``--lineage``, ``--fix-seq`` and ``--marker`` pick another case.)
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
REGISTRY_TEXTS = DATA / "registry_history" / "registry_history_texts.parquet"
COPY_TEXTS = DATA / "copied_skill_history" / "copied_skill_history_texts.parquet"
CHANGES = DATA / "registry_history" / "registry_history_changes.parquet"

LINEAGE = "obra/superpowers::skills/using-git-worktrees"
FIX_SEQ = 8
MARKER = ".config/superpowers/worktrees"
# Live states: the copy file still exists and holds a registry version (as RQ3 counts).
LIVE = "('up_to_date', 'behind', 'stale')"
DAYS_PER_MONTH = 30.44


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def show(con, title: str, sql: str, params: list | None = None) -> None:
    print(f"\n== {title}")
    print(con.execute(sql, params or []).df().to_string(index=False))


def prepare(con, lineage: str, fix_seq: int, marker: str, verbose: bool = True):
    """Create the temp tables ``versions`` and ``copies`` (Q10.11, Q10.12) and return the
    fix's release date. Refuses a marker that is not in exactly the versions before the fix.

    Also used by 26_report_tables.py for the report's example.
    """
    like = f"%{marker}%"
    # Q10.11: every version of the lineage, with the marker test and the commit subject.
    con.execute(
        f"""
        CREATE TEMP TABLE versions AS
        SELECT v.version_seq, v.release_date, v.commit,
               coalesce(x.text LIKE ?, false) AS has_marker,
               (SELECT any_value(c.subject) FROM read_parquet('{CHANGES}') c
                WHERE c.commit = v.commit AND c.repo = split_part(v.lineage_id, '::', 1)) AS subject
        FROM {t("lineage_versions")} v
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') x ON x.sha = v.blob
        WHERE v.lineage_id = ?""",
        [like, lineage],
    )
    if verbose:
        show(
            con,
            f"Q10.11 Versions of {lineage}: does the text contain '{marker}'?",
            """SELECT version_seq, strftime(release_date, '%Y-%m-%d') released, has_marker,
                      left(subject, 80) commit_subject
               FROM versions ORDER BY version_seq""",
        )
    bad = con.execute(
        "SELECT count(*) FROM versions WHERE (version_seq < ?) <> has_marker", [fix_seq]
    ).fetchone()[0]
    if bad:
        raise SystemExit(
            f"Refused: the marker is not in exactly the versions before v{fix_seq}; "
            "pick a marker the fix removed and no later version restored."
        )
    fix_date = con.execute(
        "SELECT release_date FROM versions WHERE version_seq = ?", [fix_seq]
    ).fetchone()[0]
    if verbose:
        print(f"\nFix: v{fix_seq}, released {fix_date:%Y-%m-%d}.")

    # Q10.12: direct copies, their presence and state, and the marker in their current text.
    con.execute(
        f"""
        CREATE TEMP TABLE copies AS
        SELECT cf.repo, cf.path, cf.presence, coalesce(cf.same_owner_as_registry, false) same_owner,
               s.copy_state, s.held_seq, s.as_of_date,
               coalesce(h.text, r.text) LIKE ? AS has_marker
        FROM {t("copy_files")} cf
        LEFT JOIN {t("copy_staleness")} s USING (repo, path)
        LEFT JOIN read_parquet('{COPY_TEXTS}') h ON h.sha = s.current_blob
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') r ON r.sha = s.current_blob
        WHERE cf.lineage_id = ?""",
        [like, lineage],
    )
    return fix_date


# Q10.12: the count trail from every direct copy file to the live copies with the old step.
COUNT_TRAIL_SQL = f"""
        SELECT 'direct copy files found' step, count(*) files, count(DISTINCT repo) repos
          FROM copies
        UNION ALL SELECT 'in repos still online', count(*), count(DISTINCT repo)
          FROM copies WHERE presence = 'present'
        UNION ALL SELECT 'live (file not deleted, holds a version)', count(*), count(DISTINCT repo)
          FROM copies WHERE presence = 'present' AND copy_state IN {LIVE}
        UNION ALL SELECT 'current text still has the old step', count(*), count(DISTINCT repo)
          FROM copies WHERE presence = 'present' AND copy_state IN {LIVE} AND has_marker
        UNION ALL SELECT '  of which in repos of other owners', count(*), count(DISTINCT repo)
          FROM copies WHERE presence = 'present' AND copy_state IN {LIVE} AND has_marker
                        AND NOT same_owner"""


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--lineage", default=LINEAGE)
    parser.add_argument("--fix-seq", type=int, default=FIX_SEQ)
    parser.add_argument("--marker", default=MARKER, help="text only the pre-fix versions hold")
    args = parser.parse_args()
    lineage, fix_seq, marker = args.lineage, args.fix_seq, args.marker

    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    fix_date = prepare(con, lineage, fix_seq, marker)
    show(con, "Q10.12 Count trail: direct copy files → still has the old step", COUNT_TRAIL_SQL)
    show(
        con,
        "Q10.12 Live copies by held version: how many still have the old step",
        f"""
        SELECT held_seq, count(*) live_copies, count(*) FILTER (WHERE has_marker) old_step,
               count(*) FILTER (WHERE NOT coalesce(has_marker, false)) step_gone
        FROM copies WHERE presence = 'present' AND copy_state IN {LIVE}
        GROUP BY 1 ORDER BY 1""",
    )

    # Q10.13: days each such copy has gone without the fix, to its own as-of date.
    show(
        con,
        f"Q10.13 Days from the fix (v{fix_seq}) to each copy's as-of date, old-step copies",
        f"""
        SELECT count(*) copies, min(d) min_days, median(d) median_days, max(d) max_days,
               round(median(d) / {DAYS_PER_MONTH}, 1) median_months,
               strftime(min(as_of_date), '%Y-%m-%d') first_as_of,
               strftime(max(as_of_date), '%Y-%m-%d') last_as_of
        FROM (SELECT as_of_date, date_diff('day', ?::TIMESTAMPTZ, as_of_date) d FROM copies
              WHERE presence = 'present' AND copy_state IN {LIVE} AND has_marker)""",
        [fix_date],
    )

    # Q10.14: sync events (A48) of the copies with the old step.
    show(
        con,
        "Q10.14 Did the copies with the old step ever take a registry update?",
        f"""
        WITH m AS (SELECT repo, path FROM copies
                   WHERE presence = 'present' AND copy_state IN {LIVE} AND has_marker),
        e AS (SELECT repo, path,
                     count(*) FILTER (WHERE event_kind = 'update') updates,
                     count(*) FILTER (WHERE event_kind = 'update' AND commit_date >= ?)
                         AS updates_after_fix
              FROM {t("sync_events")} WHERE lineage_id = ? GROUP BY 1, 2)
        SELECT CASE WHEN coalesce(updates, 0) = 0 THEN 'never updated from the registry'
                    ELSE 'updated ' || updates || 'x' END sync,
               count(*) copies, sum(coalesce(updates_after_fix, 0)) updates_after_fix
        FROM m LEFT JOIN e USING (repo, path) GROUP BY 1 ORDER BY 2 DESC""",
        [fix_date, lineage],
    )


if __name__ == "__main__":
    main()
