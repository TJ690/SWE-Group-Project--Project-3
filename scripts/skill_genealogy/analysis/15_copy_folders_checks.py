"""Read-only consistency checks of stage 9c (copy folders against registry packages).

Reads ``copy_folder_changes`` and ``copy_version_folder_summary`` (9c),
``copy_version_similarity`` (9b), ``copy_files`` (7a) and, when present, the
pre-rerun snapshot in ``_before_rerun/``. Writes nothing. Every check prints
the number of rows that break a rule; 0 is a pass. A ``note`` row is a count
to read, not a rule. See docs/skill_genealogy/code_flow/15_copy_changes.md
(part ``folders``, Algorithms A42 and A43).

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/15_copy_folders_checks.py [--dev]``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from skill_genealogy import settings  # noqa: E402

KEY = "repo, path, version_seq, target"

CHECKS = [
    # summary rows against 9b versions
    ("summary rows whose copy version is not in 9b",
     "SELECT count(*) FROM s ANTI JOIN v USING (repo, path, version_seq)", "rule"),
    (f"duplicate ({KEY}) in the summary",
     f"SELECT count(*) - count(DISTINCT ({KEY})) FROM s", "rule"),
    ("target outside prev/origin/at_date/newest",
     "SELECT count(*) FROM s WHERE target NOT IN ('prev', 'origin', 'at_date', 'newest')", "rule"),
    ("prev target on version 1",
     "SELECT count(*) FROM s WHERE target = 'prev' AND version_seq = 1", "rule"),
    ("9b later versions with no prev summary (history folders)",
     "SELECT count(*) FROM v WHERE version_seq > 1 AND basis = 'history' AND NOT EXISTS "
     "(SELECT 1 FROM s WHERE s.repo = v.repo AND s.path = v.path AND s.version_seq = v.version_seq "
     "AND s.target = 'prev')", "rule"),
    ("at_date summary for a 9b version with no at_date target",
     "SELECT count(*) FROM s JOIN v USING (repo, path, version_seq) WHERE s.target = 'at_date' "
     "AND v.at_date_seq IS NULL", "rule"),
    ("history versions with no origin summary (note: lineage has no package)",
     "SELECT count(*) FROM v WHERE basis = 'history' AND NOT EXISTS (SELECT 1 FROM s WHERE "
     "s.repo = v.repo AND s.path = v.path AND s.version_seq = v.version_seq AND s.target = 'origin')",
     "note"),
    ("dataset versions with no folder listing (note)",
     "SELECT count(*) FROM v WHERE basis = 'dataset' AND NOT EXISTS (SELECT 1 FROM s WHERE "
     "s.repo = v.repo AND s.path = v.path AND s.version_seq = v.version_seq)", "note"),
    ("registry target with no package number",
     "SELECT count(*) FROM s WHERE target <> 'prev' AND target_package_seq IS NULL", "rule"),
    # summary counts recomputed from the file rows
    ("summary counts differ from the file rows",
     f"""SELECT count(*) FROM s LEFT JOIN (
        SELECT {KEY},
            count(*) FILTER (WHERE result = 'added') a,
            count(*) FILTER (WHERE result = 'removed') r,
            count(*) FILTER (WHERE result = 'modified') m,
            count(*) FILTER (WHERE result = 'renamed') n,
            count(*) FILTER (WHERE result = 'added' AND category = 'script') sa,
            count(*) FILTER (WHERE result = 'modified' AND category = 'script') sm,
            count(*) FILTER (WHERE result IN ('added', 'modified') AND category = 'script'
                AND len(new_risk_flags) > 0) risky
        FROM f GROUP BY ALL) x USING (repo, path, version_seq, target)
        WHERE s.files_added <> coalesce(x.a, 0) OR s.files_removed <> coalesce(x.r, 0)
           OR s.files_modified <> coalesce(x.m, 0) OR s.files_renamed <> coalesce(x.n, 0)
           OR s.scripts_added <> coalesce(x.sa, 0) OR s.scripts_modified <> coalesce(x.sm, 0)
           OR s.new_risky_scripts <> coalesce(x.risky, 0)""", "rule"),
    ("file rows with no summary row",
     f"SELECT count(*) FROM (SELECT DISTINCT {KEY} FROM f) ANTI JOIN s USING (repo, path, "
     "version_seq, target)", "rule"),
    # file rows
    ("duplicate (key, file_path) file rows",
     f"SELECT count(*) - count(DISTINCT ({KEY}, file_path)) FROM f", "rule"),
    ("result outside added/removed/modified/renamed/same",
     "SELECT count(*) FROM f WHERE result NOT IN ('added', 'removed', 'modified', 'renamed', 'same')",
     "rule"),
    ("same with different shas, or modified with equal shas",
     "SELECT count(*) FROM f WHERE (result = 'same' AND old_sha IS DISTINCT FROM new_sha) OR "
     "(result = 'modified' AND old_sha IS NOT DISTINCT FROM new_sha)", "rule"),
    ("added with an old sha, or removed with a new sha",
     "SELECT count(*) FROM f WHERE (result = 'added' AND old_sha IS NOT NULL) OR "
     "(result = 'removed' AND new_sha IS NOT NULL)", "rule"),
    ("renamed without old_file_path, or old path equal to the new one",
     "SELECT count(*) FROM f WHERE result = 'renamed' AND (old_file_path IS NULL OR "
     "old_file_path = file_path)", "rule"),
    ("new risk flag not among the file's risk flags",
     "SELECT count(*) FROM f WHERE len(list_filter(new_risk_flags, lambda x: NOT "
     "list_contains(risk_flags, x))) > 0", "rule"),
    ("new risk flag on a removed or unchanged file",
     "SELECT count(*) FROM f WHERE result IN ('removed', 'same') AND len(new_risk_flags) > 0", "rule"),
    ("new risk flag on a non-script file",
     "SELECT count(*) FROM f WHERE category <> 'script' AND len(new_risk_flags) > 0", "rule"),
    ("renamed scripts with a new risk flag, not counted as new risky (note)",
     "SELECT count(*) FROM f WHERE result = 'renamed' AND category = 'script' "
     "AND len(new_risk_flags) > 0", "note"),
    ("SKILL.md itself in the file rows",
     "SELECT count(*) FROM f WHERE lower(file_path) = 'skill.md'", "rule"),
    # population
    ("present copies whose last-version origin folder differs (note)",
     """SELECT count(*) FROM s JOIN last USING (repo, path, version_seq) SEMI JOIN present
        USING (repo, path) WHERE s.target = 'origin' AND
        files_added + files_removed + files_modified + files_renamed > 0""", "note"),
    ("present copies with a new risky script against origin (note)",
     """SELECT count(DISTINCT (repo, path)) FROM s SEMI JOIN present USING (repo, path)
        WHERE s.target = 'origin' AND new_risky_scripts > 0""", "note"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    data = settings.data_dir(args.dev)
    con = duckdb.connect()
    con.execute("SET memory_limit = '8GB'; SET threads = 8")
    views = {
        "f": data / "copy_folder_changes.parquet",
        "s": data / "copy_version_folder_summary.parquet",
        "v": data / "copy_version_similarity.parquet",
        "cf": data / "copy_files.parquet",
    }
    for name, path in views.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    con.execute("CREATE TEMP TABLE present AS SELECT DISTINCT repo, path FROM cf "
                "WHERE presence = 'present'")
    con.execute("CREATE TEMP TABLE last AS SELECT repo, path, max(version_seq) version_seq "
                "FROM v GROUP BY ALL")
    failed = 0
    for name, sql, kind in CHECKS:
        value = con.execute(sql).fetchone()[0] or 0
        flag = "note" if kind == "note" else ("ok" if value == 0 else "FAIL")
        failed += flag == "FAIL"
        print(f"{flag:4}  {int(value):>10,}  {name}", flush=True)
    before = data / "_before_rerun"
    if (before / "copy_folder_changes.parquet").exists():
        print("\nrows, new against before the rerun")
        print(con.execute(f"""
            SELECT 'copy_folder_changes' t, (SELECT count(*) FROM f) new,
                (SELECT count(*) FROM read_parquet('{before}/copy_folder_changes.parquet')) before
            UNION ALL SELECT 'copy_version_folder_summary', (SELECT count(*) FROM s),
                (SELECT count(*) FROM read_parquet('{before}/copy_version_folder_summary.parquet'))
            """).df().to_string(index=False))
    print(f"\n{failed} rule(s) failed")


if __name__ == "__main__":
    main()
