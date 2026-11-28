"""Read-only consistency checks of stage 10 (copy staleness and sync events).

Reads ``copy_staleness`` and ``sync_events`` (stage 10), ``copy_files`` (7a),
``lineage_versions`` (4a) and, when present, the pre-rerun snapshot in
``_before_rerun/``. Writes nothing. Every check prints the number of rows that
break a rule; 0 is a pass. A ``note`` row is a count to read, not a rule. The
state rule is recomputed from the saved columns (A47). See
docs/skill_genealogy/code_flow/16_staleness.md.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/16_staleness_checks.py [--dev]``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from skill_genealogy import settings  # noqa: E402

# A47 recomputed from the saved columns, in the order of classify_copy_state.
STATE_SQL = """
CASE
    WHEN coalesce(cf.removed, false) THEN 'removed'
    WHEN coalesce(st.registry_removed, false) THEN 'orphaned'
    WHEN st.skill_md_versions_behind IS NULL THEN CASE st.held_basis
        WHEN 'copied_before_release' THEN 'predates_registry'
        WHEN 'no_overlap' THEN 'diverged' ELSE 'unknown' END
    WHEN st.skill_md_versions_behind + coalesce(st.package_versions_behind, 0) = 0 THEN 'up_to_date'
    WHEN st.time_lag_days IS NOT NULL AND st.time_lag_days > st.stale_after_days THEN 'stale'
    ELSE 'behind'
END
"""

CHECKS = [
    # rows against copy_files
    ("copy files with no staleness row",
     "SELECT count(*) FROM cf ANTI JOIN st USING (repo, path)", "rule"),
    ("staleness rows not in copy_files",
     "SELECT count(*) FROM st ANTI JOIN cf USING (repo, path)", "rule"),
    ("duplicate (repo, path)",
     "SELECT count(*) - count(DISTINCT (repo, path)) FROM st", "rule"),
    ("lineage_id / link / arrival_group differ from copy_files",
     "SELECT count(*) FROM st JOIN cf USING (repo, path) WHERE st.lineage_id <> cf.lineage_id "
     "OR st.link <> cf.link OR st.arrival_group IS DISTINCT FROM cf.arrival_group", "rule"),
    ("stale_after_days is not the setting",
     f"SELECT count(*) FROM st WHERE stale_after_days <> {settings.STALE_AFTER_DAYS}", "rule"),
    # state rule
    ("copy_state differs from A47 recomputed",
     f"SELECT count(*) FROM st JOIN cf USING (repo, path) WHERE st.copy_state <> ({STATE_SQL})",
     "rule"),
    ("state outside the eight states",
     "SELECT count(*) FROM st WHERE copy_state NOT IN ('up_to_date', 'behind', 'stale', "
     "'orphaned', 'removed', 'diverged', 'predates_registry', 'unknown')", "rule"),
    # versions and dates
    ("held_seq after latest_seq but not up to date",
     "SELECT count(*) FROM st WHERE held_seq > latest_seq AND (skill_md_versions_behind <> 0 "
     "OR copy_state NOT IN ('up_to_date', 'removed'))", "rule"),
    ("held version released after the as-of date (note: allowed, 0 behind)",
     "SELECT count(*) FROM st WHERE held_seq > latest_seq", "note"),
    ("held_seq not a version of the lineage",
     "SELECT count(*) FROM st WHERE held_seq IS NOT NULL AND NOT EXISTS (SELECT 1 FROM lv "
     "WHERE lv.lineage_id = st.lineage_id AND lv.version_seq = st.held_seq)", "rule"),
    ("text versions behind differ from latest_seq - held_seq (note)",
     "SELECT count(*) FROM st WHERE skill_md_versions_behind <> latest_seq - held_seq", "note"),
    ("first missed release on or before the held release",
     "SELECT count(*) FROM st WHERE first_missed_release <= held_release_date", "rule"),
    ("negative days_stale or time_lag_days",
     "SELECT count(*) FROM st WHERE days_stale < 0 OR time_lag_days < 0", "rule"),
    ("missed text versions but no first missed release",
     "SELECT count(*) FROM st WHERE skill_md_versions_behind > 0 AND first_missed_release IS NULL",
     "rule"),
    ("up_to_date with something missed",
     "SELECT count(*) FROM st WHERE copy_state = 'up_to_date' AND (missed_substantive > 0 OR "
     "missed_commands > 0 OR missed_network > 0 OR missed_scripts > 0 OR "
     "coalesce(missed_risky, false) OR missed_script_updates > 0)", "rule"),
    ("missed_risky without a missed command, network or script",
     "SELECT count(*) FROM st WHERE coalesce(missed_risky, false) AND missed_commands = 0 AND "
     "missed_network = 0 AND missed_scripts = 0 AND missed_script_updates = 0", "rule"),
    ("orphaned without registry_removed, or removed without the copy removed",
     "SELECT count(*) FROM st JOIN cf USING (repo, path) WHERE (copy_state = 'orphaned' AND NOT "
     "coalesce(registry_removed, false)) OR (copy_state = 'removed' AND NOT coalesce(cf.removed, false))",
     "rule"),
    ("predates_registry but not copied_before_release in 7a (note)",
     "SELECT count(*) FROM st JOIN cf USING (repo, path) WHERE copy_state = 'predates_registry' "
     "AND NOT coalesce(cf.copied_before_release, false)", "note"),
    # sync events
    ("sync events of files not in copy_files",
     "SELECT count(*) FROM se ANTI JOIN cf USING (repo, path)", "rule"),
    ("event kind outside copy/update/downgrade",
     "SELECT count(*) FROM se WHERE event_kind NOT IN ('copy', 'update', 'downgrade')", "rule"),
    ("update not to a later version, or downgrade not to an earlier one",
     "SELECT count(*) FROM se WHERE (event_kind = 'update' AND to_seq <= from_seq) OR "
     "(event_kind = 'downgrade' AND to_seq >= from_seq)", "rule"),
    ("copy event with a from version",
     "SELECT count(*) FROM se WHERE event_kind = 'copy' AND from_seq IS NOT NULL", "rule"),
    ("update with versions_skipped <> to - from - 1",
     "SELECT count(*) FROM se WHERE event_kind = 'update' AND versions_skipped <> to_seq - from_seq - 1",
     "rule"),
    ("event to_seq not a version of the lineage",
     "SELECT count(*) FROM se WHERE NOT EXISTS (SELECT 1 FROM lv WHERE lv.lineage_id = "
     "se.lineage_id AND lv.version_seq = se.to_seq)", "rule"),
    ("duplicate (repo, path, commit) events",
     "SELECT count(*) - count(DISTINCT (repo, path, commit)) FROM se", "rule"),
    ("events dated before their release (note: lag_days < 0)",
     "SELECT count(*) FROM se WHERE lag_days < 0", "note"),
    ("files with more than one copy event (note)",
     "SELECT count(*) FROM (SELECT repo, path FROM se WHERE event_kind = 'copy' GROUP BY ALL "
     "HAVING count(*) > 1)", "note"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    data = settings.data_dir(args.dev)
    con = duckdb.connect()
    con.execute("SET memory_limit = '8GB'; SET threads = 8")
    views = {
        "st": data / "copy_staleness.parquet",
        "se": data / "sync_events.parquet",
        "cf": data / "copy_files.parquet",
        "lv": data / "lineage_versions.parquet",
    }
    for name, path in views.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    failed = 0
    for name, sql, kind in CHECKS:
        value = con.execute(sql).fetchone()[0] or 0
        flag = "note" if kind == "note" else ("ok" if value == 0 else "FAIL")
        failed += flag == "FAIL"
        print(f"{flag:4}  {int(value):>10,}  {name}", flush=True)
    print("\nstates, present copies against all")
    print(con.execute("""
        SELECT copy_state, count(*) AS all_files,
            count(*) FILTER (WHERE cf.presence = 'present') AS present_files,
            round(count(*) FILTER (WHERE cf.presence = 'present') * 1.0
                / sum(count(*) FILTER (WHERE cf.presence = 'present')) OVER (), 4) AS present_share
        FROM st JOIN cf USING (repo, path) GROUP BY 1 ORDER BY 2 DESC""").df().to_string(index=False))
    before = data / "_before_rerun"
    if (before / "copy_staleness.parquet").exists():
        print("\nstates, new against before the rerun (all copies)")
        print(con.execute(f"""
            SELECT copy_state, n.files AS new, b.files AS before FROM
            (SELECT copy_state, count(*) files FROM st GROUP BY 1) n FULL JOIN
            (SELECT copy_state, count(*) files FROM read_parquet('{before}/copy_staleness.parquet')
             GROUP BY 1) b USING (copy_state) ORDER BY new DESC NULLS LAST""").df().to_string(index=False))
        print(con.execute(f"""
            SELECT 'sync_events' t, (SELECT count(*) FROM se) new,
                (SELECT count(*) FROM read_parquet('{before}/sync_events.parquet')) before
            """).df().to_string(index=False))
    print(f"\n{failed} rule(s) failed")


if __name__ == "__main__":
    main()
