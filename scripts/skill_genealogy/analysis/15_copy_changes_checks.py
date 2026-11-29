"""Read-only consistency checks of stage 9a (copy against origin, history edits, profile).

Reads ``copy_changes``, ``copy_history_edits``, ``change_profile`` (stage 9a) and
``copy_files``, ``families``, ``skill_language``, ``lineage_versions``,
``lineage_changes`` (stages 2a, 4a, 7a). Writes nothing. Every check prints the
number of rows that break a rule; 0 is a pass. A ``note`` row is a count to
read, not a rule. See docs/skill_genealogy/code_flow/15_copy_changes.md.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/15_copy_changes_checks.py [--dev]``
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(ROOT / "src"))

from skill_genealogy import settings  # noqa: E402

# Each check: (name, SQL giving one number, kind). kind "rule": must be 0.
CHECKS = [
    # copy_changes against copy_files and the selection rule
    ("copy_changes keys not in copy_files",
     "SELECT count(*) FROM cc ANTI JOIN cf USING (repo, path)", "rule"),
    ("duplicate (repo, path) in copy_changes",
     "SELECT count(*) - count(DISTINCT (repo, path)) FROM cc", "rule"),
    ("lineage_id / link / origin_seq differ from copy_files",
     "SELECT count(*) FROM cc JOIN cf USING (repo, path) WHERE cc.lineage_id <> cf.lineage_id "
     "OR cc.link <> cf.link OR cc.origin_seq <> cf.origin_seq", "rule"),
    ("selected by the rule but not in copy_changes",
     "SELECT count(*) FROM selected ANTI JOIN cc USING (repo, path)", "rule"),
    ("in copy_changes but not selected by the rule",
     "SELECT count(*) FROM cc ANTI JOIN selected USING (repo, path)", "rule"),
    ("origin version missing from lineage_versions",
     "SELECT count(*) FROM cc ANTI JOIN lv ON lv.lineage_id = cc.lineage_id "
     "AND lv.version_seq = cc.origin_seq", "rule"),
    ("exact link whose origin blob is not the file's blob",
     "SELECT count(*) FROM cc JOIN cf USING (repo, path) JOIN lv ON lv.lineage_id = cc.lineage_id "
     "AND lv.version_seq = cc.origin_seq WHERE cc.link = 'exact' AND lv.blob <> cf.file_sha", "rule"),
    ("exact link, dataset text, but not unchanged",
     "SELECT count(*) FROM cc WHERE link = 'exact' AND current_basis = 'dataset' "
     "AND state <> 'unchanged'", "rule"),
    # state rule (A15 of compare_texts: identical body, else 5% of old lines)
    ("unchanged with lines added or removed",
     "SELECT count(*) FROM cc WHERE state = 'unchanged' AND lines_added + lines_removed > 0", "rule"),
    ("cosmetic or substantive with no line changed",
     "SELECT count(*) FROM cc WHERE state <> 'unchanged' AND lines_added + lines_removed = 0", "rule"),
    ("state disagrees with body_change_pct and the 5% cutoff",
     f"SELECT count(*) FROM cc WHERE (state = 'cosmetic' AND body_change_pct >= "
     f"{settings.SUBSTANTIVE_BODY_CHANGE_PCT}) OR (state = 'substantive' AND body_change_pct < "
     f"{settings.SUBSTANTIVE_BODY_CHANGE_PCT})", "rule"),
    ("unchanged body with headings, commands, scripts or network added",
     "SELECT count(*) FROM cc WHERE state = 'unchanged' AND (len(headings_added) > 0 OR "
     "len(commands_added) > 0 OR len(scripts_mentioned_added) > 0 OR len(network_refs_added) > 0)",
     "rule"),
    # customized and heading overlap
    ("not customized although a heading, command, script or step was added",
     "SELECT count(*) FROM cc WHERE NOT customized AND (len(headings_added) > 0 OR "
     "len(commands_added) > 0 OR len(scripts_mentioned_added) > 0 OR steps_added > 0)", "rule"),
    ("customized only through body names (note)",
     "SELECT count(*) FROM cc WHERE customized AND len(headings_added) = 0 AND "
     "len(commands_added) = 0 AND len(scripts_mentioned_added) = 0 AND steps_added <= 0", "note"),
    ("customized by body names but no names_added stored",
     "SELECT count(*) FROM cc WHERE customized AND len(headings_added) = 0 AND "
     "len(commands_added) = 0 AND len(scripts_mentioned_added) = 0 AND steps_added <= 0 "
     "AND len(names_added) = 0", "rule"),
    ("heading_overlap set without headings added, or missing with them",
     "SELECT count(*) FROM cc WHERE (len(headings_added) = 0 AND heading_overlap IS NOT NULL "
     "AND NOT isnan(heading_overlap)) OR (len(headings_added) > 0 AND (heading_overlap IS NULL "
     "OR isnan(heading_overlap)))", "rule"),
    ("allowed-tools changed but permissions_changed false",
     "SELECT count(*) FROM cc WHERE NOT permissions_changed AND "
     "(len(allowed_tools_added) > 0 OR len(allowed_tools_removed) > 0)", "rule"),
    # history edits
    ("edits of files not in copy_changes",
     "SELECT count(*) FROM he ANTI JOIN cc USING (repo, path)", "rule"),
    ("edit lineage_id differs from the copy's",
     "SELECT count(*) FROM he JOIN cc USING (repo, path) WHERE he.lineage_id <> cc.lineage_id", "rule"),
    ("inherited edits kept",
     "SELECT count(*) FROM he WHERE inherited", "rule"),
    ("edit with from_blob = to_blob",
     "SELECT count(*) FROM he WHERE from_blob = to_blob", "rule"),
    ("duplicate (repo, path, commit) edits",
     "SELECT count(*) - count(DISTINCT (repo, path, commit)) FROM he", "rule"),
    ("sync edit whose new blob is not a version of its lineage",
     "SELECT count(*) FROM he WHERE change_kind = 'sync' AND NOT EXISTS (SELECT 1 FROM lv "
     "WHERE lv.lineage_id = he.lineage_id AND lv.blob = he.to_blob)", "rule"),
    ("local edit whose new blob is a registry version",
     "SELECT count(*) FROM he WHERE change_kind = 'local' AND to_blob IN (SELECT blob FROM lv)", "rule"),
    ("other_source edit not in another lineage, or in its own",
     "SELECT count(*) FROM he WHERE change_kind = 'other_source' AND (to_blob NOT IN "
     "(SELECT blob FROM lv) OR EXISTS (SELECT 1 FROM lv WHERE lv.lineage_id = he.lineage_id "
     "AND lv.blob = he.to_blob))", "rule"),
    ("edit labelled unchanged (should be whitespace-only, left out)",
     "SELECT count(*) FROM he WHERE state = 'unchanged' AND lines_added + lines_removed > 0", "rule"),
    ("edits with an unchanged body (front matter only) (note)",
     "SELECT count(*) FROM he WHERE state = 'unchanged'", "note"),
    ("edits of copies that are not present (note)",
     "SELECT count(*) FROM he ANTI JOIN present USING (repo, path)", "note"),
    # profile recomputed from the saved rows
    ("profile copy_vs_origin count differs from present copy_changes",
     "SELECT abs((SELECT changes FROM cp WHERE population = 'copy_vs_origin') - "
     "(SELECT count(*) FROM cc SEMI JOIN present USING (repo, path)))", "rule"),
    ("profile copy_local_edit count differs from present local edits",
     "SELECT abs((SELECT changes FROM cp WHERE population = 'copy_local_edit') - "
     "(SELECT count(*) FROM he SEMI JOIN present USING (repo, path) WHERE change_kind = 'local'))",
     "rule"),
    ("profile copy_sync count differs from present sync edits",
     "SELECT abs((SELECT changes FROM cp WHERE population = 'copy_sync') - "
     "(SELECT count(*) FROM he SEMI JOIN present USING (repo, path) WHERE change_kind = 'sync'))",
     "rule"),
    ("profile registry_update count differs from lineage_changes of present lineages",
     "SELECT abs((SELECT changes FROM cp WHERE population = 'registry_update') - "
     "(SELECT count(*) FROM lc WHERE lineage_id IN (SELECT lineage_id FROM cc SEMI JOIN present "
     "USING (repo, path))))", "rule"),
    ("profile copy_vs_origin substantive share differs (x1e6)",
     "SELECT round(1e6 * abs((SELECT share_substantive FROM cp WHERE population = 'copy_vs_origin') "
     "- (SELECT avg((state = 'substantive')::INT) FROM cc SEMI JOIN present USING (repo, path))))",
     "rule"),
    ("present copies selected but with dataset text (note)",
     "SELECT count(*) FROM cc SEMI JOIN present USING (repo, path) WHERE current_basis = 'dataset'",
     "note"),
]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true")
    args = parser.parse_args()
    data, full = settings.data_dir(args.dev), settings.data_dir(False)
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    views = {
        "cc": data / "copy_changes.parquet",
        "he": data / "copy_history_edits.parquet",
        "cp": data / "change_profile.parquet",
        "cf": data / "copy_files.parquet",
        "fam": data / "families.parquet",
        "lv": data / "lineage_versions.parquet",
        "lc": data / "lineage_changes.parquet",
        "lang": full / "skill_language.parquet",
    }
    for name, path in views.items():
        con.execute(f"CREATE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    con.execute("CREATE TEMP TABLE present AS SELECT DISTINCT repo, path FROM cf "
                "WHERE presence = 'present'")
    con.execute("""CREATE TEMP TABLE selected AS SELECT repo, path FROM cf
        WHERE origin_seq IS NOT NULL AND NOT coalesce(copied_before_release, false)
          AND file_sha IN (SELECT file_sha FROM lang WHERE is_english)
          AND file_sha NOT IN (SELECT file_sha FROM fam WHERE registry_self)""")
    failed = 0
    for name, sql, kind in CHECKS:
        value = con.execute(sql).fetchone()[0] or 0
        flag = "note" if kind == "note" else ("ok" if value == 0 else "FAIL")
        failed += flag == "FAIL"
        print(f"{flag:4}  {int(value):>10,}  {name}", flush=True)
    print(f"\n{failed} rule(s) failed")


if __name__ == "__main__":
    main()
