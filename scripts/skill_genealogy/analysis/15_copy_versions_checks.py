"""Read-only consistency checks of stage 9b (every copy version against four targets).

Reads ``copy_version_similarity`` (9b), ``copy_changes`` and
``copy_history_edits`` (9a), ``lineage_versions`` (4a) and, when present, the
pre-rerun snapshot in ``_before_rerun/``. Writes nothing. Every check prints
the number of rows that break a rule; 0 is a pass. A ``note`` row is a count
to read, not a rule. See docs/skill_genealogy/code_flow/15_copy_changes.md
(part ``versions``, Algorithms A40 and A41).

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/15_copy_versions_checks.py [--dev]``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from skill_genealogy import settings  # noqa: E402

SCORES = ("jaccard", "containment", "verified")
TARGETS = ("prev", "origin", "at_date", "newest")
RANGE = " OR ".join(
    f"{t}_{s} < 0 OR {t}_{s} > 1.000001" for t in TARGETS for s in SCORES
)

CHECKS = [
    # the copies and their version numbers
    ("copies in 9b but not in 9a copy_changes",
     "SELECT count(*) FROM (SELECT DISTINCT repo, path FROM v) ANTI JOIN cc USING (repo, path)", "rule"),
    ("copies in 9a copy_changes but not in 9b",
     "SELECT count(*) FROM cc ANTI JOIN v USING (repo, path)", "rule"),
    ("duplicate (repo, path, version_seq)",
     "SELECT count(*) - count(DISTINCT (repo, path, version_seq)) FROM v", "rule"),
    ("files whose version_seq is not 1..n",
     "SELECT count(*) FROM (SELECT repo, path, min(version_seq) lo, max(version_seq) hi, count(*) n "
     "FROM v GROUP BY ALL) WHERE lo <> 1 OR hi <> n", "rule"),
    ("lineage_id / link / origin_seq differ from 9a",
     "SELECT count(*) FROM v JOIN cc USING (repo, path) WHERE v.lineage_id <> cc.lineage_id "
     "OR v.link <> cc.link OR v.origin_seq <> cc.origin_seq", "rule"),
    ("dataset-basis copy with more than one version",
     "SELECT count(*) FROM (SELECT repo, path FROM v WHERE basis = 'dataset' GROUP BY ALL "
     "HAVING count(*) > 1)", "rule"),
    # first version and prev target
    ("version 1 not labelled copy, or copy label after version 1",
     "SELECT count(*) FROM v WHERE (version_seq = 1) <> (change_kind = 'copy')", "rule"),
    ("prev diff set on version 1, or missing after it",
     "SELECT count(*) FROM v WHERE (version_seq = 1 AND prev_lines_added IS NOT NULL) "
     "OR (version_seq > 1 AND prev_lines_added IS NULL)", "rule"),
    ("later version with a NaN prev Jaccard (note: body too short for shingles)",
     "SELECT count(*) FROM v WHERE version_seq > 1 AND isnan(prev_jaccard)", "note"),
    # edits against 9a
    ("local/sync/other_source versions with no matching 9a edit",
     "SELECT count(*) FROM v WHERE change_kind IN ('local', 'sync', 'other_source') AND NOT EXISTS "
     "(SELECT 1 FROM he WHERE he.repo = v.repo AND he.path = v.path AND he.to_blob = v.blob "
     "AND he.change_kind = v.change_kind)", "rule"),
    ("edit count per kind differs from 9a (sum of abs differences)",
     "SELECT sum(abs(coalesce(a.n, 0) - coalesce(b.n, 0))) FROM "
     "(SELECT change_kind k, count(*) n FROM v WHERE change_kind IN ('local','sync','other_source') "
     "GROUP BY 1) a FULL JOIN (SELECT change_kind k, count(*) n FROM he GROUP BY 1) b USING (k)",
     "rule"),
    ("inherited versions (note: kept as versions, not edits)",
     "SELECT count(*) FROM v WHERE change_kind = 'inherited'", "note"),
    # last version against 9a current text
    ("last version origin diff differs from 9a copy-vs-origin diff",
     "SELECT count(*) FROM last JOIN cc USING (repo, path) WHERE last.origin_lines_added <> "
     "cc.lines_added OR last.origin_lines_removed <> cc.lines_removed", "rule"),
    ("  of which 9a used the dataset text (note)",
     "SELECT count(*) FROM last JOIN cc USING (repo, path) WHERE (last.origin_lines_added <> "
     "cc.lines_added OR last.origin_lines_removed <> cc.lines_removed) AND cc.current_basis = "
     "'dataset' AND last.basis = 'history'", "note"),
    # targets
    ("origin_seq or at_date_seq after newest_seq",
     "SELECT count(*) FROM v WHERE origin_seq > newest_seq OR at_date_seq > newest_seq", "rule"),
    ("newest_seq is not the lineage's last version",
     "SELECT count(*) FROM v JOIN (SELECT lineage_id, max(version_seq) m FROM lv GROUP BY 1) x "
     "USING (lineage_id) WHERE v.newest_seq <> x.m", "rule"),
    ("dated version with no at_date target (note)",
     "SELECT count(*) FROM v WHERE commit_date IS NOT NULL AND at_date_seq IS NULL", "note"),
    ("undated version with an at_date target",
     "SELECT count(*) FROM v WHERE commit_date IS NULL AND at_date_seq IS NOT NULL", "rule"),
    ("at_date before origin (note: dated before the origin's release)",
     "SELECT count(*) FROM v WHERE at_date_seq < origin_seq", "note"),
    ("a score outside [0, 1]", f"SELECT count(*) FROM v WHERE {RANGE}", "rule"),
    ("version blob equals the origin blob but origin lines differ",
     "SELECT count(*) FROM v JOIN lv ON lv.lineage_id = v.lineage_id AND lv.version_seq = "
     "v.origin_seq WHERE v.blob = lv.blob AND (v.origin_lines_added <> 0 OR "
     "v.origin_lines_removed <> 0)", "rule"),
    ("version blob equals the newest blob but newest lines differ",
     "SELECT count(*) FROM v JOIN lv ON lv.lineage_id = v.lineage_id AND lv.version_seq = "
     "v.newest_seq WHERE v.blob = lv.blob AND (v.newest_lines_added <> 0 OR "
     "v.newest_lines_removed <> 0)", "rule"),
    ("version 1 with change notes",
     "SELECT count(*) FROM v WHERE version_seq = 1 AND change_notes <> '[]'", "rule"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    data = settings.data_dir(args.dev)
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    views = {
        "v": data / "copy_version_similarity.parquet",
        "cc": data / "copy_changes.parquet",
        "he": data / "copy_history_edits.parquet",
        "lv": data / "lineage_versions.parquet",
    }
    for name, path in views.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    con.execute("CREATE TEMP TABLE last AS SELECT * FROM v "
                "QUALIFY version_seq = max(version_seq) OVER (PARTITION BY repo, path)")
    failed = 0
    for name, sql, kind in CHECKS:
        value = con.execute(sql).fetchone()[0] or 0
        flag = "note" if kind == "note" else ("ok" if value == 0 else "FAIL")
        failed += flag == "FAIL"
        print(f"{flag:4}  {int(value):>10,}  {name}", flush=True)
    before = data / "_before_rerun" / "copy_version_similarity.parquet"
    if before.exists():
        print("\nrows and kinds, new against before the rerun")
        print(con.execute(f"""
            SELECT change_kind, n.rows AS new, b.rows AS before FROM
            (SELECT change_kind, count(*) rows FROM v GROUP BY 1) n FULL JOIN
            (SELECT change_kind, count(*) rows FROM read_parquet('{before}') GROUP BY 1) b
            USING (change_kind) ORDER BY 1""").df().to_string(index=False))
    print(f"\n{failed} rule(s) failed")


if __name__ == "__main__":
    main()
