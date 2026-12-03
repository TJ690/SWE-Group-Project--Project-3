"""Tests for the report table writer (scripts/skill_genealogy/analysis/26_report_tables.py).

Runs on tiny hand-made tables, without the full data.
"""

from __future__ import annotations

import importlib.util
import re
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "report_tables", ROOT / "scripts" / "skill_genealogy" / "analysis" / "26_report_tables.py"
)
rt = importlib.util.module_from_spec(_SPEC)
sys.modules["report_tables"] = rt
_SPEC.loader.exec_module(rt)


def _folder_con(changes: list[tuple]) -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    df = pd.DataFrame(changes, columns=["repo", "path", "version_seq", "target", "result", "category"])
    con.register("folder_changes", df)
    last = df[["repo", "path"]].drop_duplicates().assign(version_seq=2)
    con.register("last_origin", last)
    return con


def test_folder_rows_count_each_copy_once_per_row_and_allow_overlap():
    con = _folder_con([
        # a: added a metadata file and lost a script -> added, metadata, lacks, lacks a script
        ("a", "s", 2, "origin", "added", "config"),
        ("a", "s", 2, "origin", "removed", "script"),
        # b: only lost a reference -> lacks, lacks only
        ("b", "s", 2, "origin", "removed", "reference"),
        # c: only a mode change -> mode only
        ("c", "s", 2, "origin", "same", "script"),
        # d: edited a file, plus a mode change -> edited, not mode only
        ("d", "s", 2, "origin", "modified", "reference"),
        ("d", "s", 2, "origin", "same", "script"),
    ])
    rows = rt.folder_difference_rows(con).set_index("difference")["copies"]
    assert rows["added at least one file"] == 1
    assert rows["added a metadata file"] == 1
    assert rows["lacks at least one file of the origin"] == 2
    assert rows["lacks only files (no other change)"] == 1
    assert rows["lacks a script"] == 1
    assert rows["edited or renamed a file"] == 1
    assert rows["only a file mode changed"] == 1


def test_folder_rows_use_only_the_last_version_against_the_origin():
    con = _folder_con([
        ("a", "s", 2, "origin", "added", "script"),
        ("a", "s", 1, "origin", "removed", "script"),   # older version: ignored
        ("a", "s", 2, "newest", "removed", "script"),   # other target: ignored
    ])
    out = rt.folder_difference_rows(con).set_index("difference")
    assert out.loc["added at least one file", "copies"] == 1
    assert out.loc["lacks at least one file of the origin", "copies"] == 0
    assert (out["base_copies"] == 1).all()
    assert out.loc["added at least one file", "share_pct"] == 100.0


def test_pct_rounds_to_one_decimal_with_halves_up():
    assert rt.pct(0.19534) == 19.5
    assert rt.pct(0.1125) == 11.3
    assert rt.pct(0.0) == 0.0


def test_every_report_table_has_a_writer():
    report = (ROOT / "report" / "sprint3_report.md").read_text()
    cited = set(re.findall(r"\*Data: \[`report_tables/(\w+)\.csv`\]", report))
    assert cited == set(rt.TABLES)
