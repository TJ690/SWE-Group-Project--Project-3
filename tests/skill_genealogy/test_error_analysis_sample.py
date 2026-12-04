"""Tests for the error analysis sampler (scripts/skill_genealogy/analysis/25_error_analysis_sample.py).

Runs on tiny hand-made tables, without the full data.
"""

from __future__ import annotations

import importlib.util
import sys
from pathlib import Path

import pandas as pd
import pytest

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "error_analysis_sample", ROOT / "scripts" / "skill_genealogy" / "analysis" / "25_error_analysis_sample.py"
)
eas = importlib.util.module_from_spec(_SPEC)
sys.modules["error_analysis_sample"] = eas
_SPEC.loader.exec_module(eas)


def _write_tables(folder: Path, n: int = 12) -> None:
    links = ["near_contained", "near", "exact"]
    files = pd.DataFrame({
        "repo": [f"o{i}/r{i}" for i in range(n)],
        "path": [f"skills/s{i}/SKILL.md" for i in range(n)],
        "lineage_id": [f"reg/a::skills/s{i}" for i in range(n)],
        "root_lineage": [("unclear/u" if i % 4 == 0 else "reg/a") + f"::skills/s{i}" for i in range(n)],
        "link": [links[i % 3] for i in range(n)],
        "link_similarity": [0.8 + i / 100 for i in range(n)],
        "presence": ["present" if i != n - 1 else "repo_gone" for i in range(n)],
        "first_commit_date": pd.to_datetime(["2026-01-01"] * n),
        "origin_date": pd.to_datetime(["2026-02-01"] * n),
        "copied_before_release": [i % 2 == 0 for i in range(n)],
    })
    stale = pd.DataFrame({
        "repo": files.repo, "path": files.path, "lineage_id": files.lineage_id,
        "copy_state": ["stale" if i % 3 else "up_to_date" for i in range(n)],
        "held_seq": [1] * n, "latest_seq": [3] * n, "days_stale": [40] * n,
        "missed_substantive": [0 if i % 2 else 2 for i in range(n)],
    })
    folders = pd.DataFrame({
        "repo": list(files.repo[:4]) * 2,
        "path": list(files.path[:4]) * 2,
        "target": ["origin"] * 8,
        "result": ["added"] * 8,
        "file_path": ["scripts/a.py"] * 4 + ["scripts/b.sh"] * 4,
        "new_risk_flags": [["network"]] * 8,
    })
    hubs = pd.DataFrame({"repo": ["unclear/u", "reg/a"], "registry_kind": ["unclear", "source"]})
    for name, df in [("copy_files", files), ("copy_staleness", stale),
                     ("copy_folder_changes", folders), ("registry_hubs", hubs)]:
        df.to_parquet(folder / f"{name}.parquet", index=False)


@pytest.fixture()
def data(tmp_path: Path) -> Path:
    _write_tables(tmp_path)
    return tmp_path


def test_same_seed_gives_same_sheet(data: Path) -> None:
    a = eas.build_sheet(data, seed=7, per_type=2)
    b = eas.build_sheet(data, seed=7, per_type=2)
    pd.testing.assert_frame_equal(a, b)


def test_sheet_shape_and_blank_verdicts(data: Path) -> None:
    sheet = eas.build_sheet(data, seed=7, per_type=2)
    assert list(sheet.columns) == eas.COLUMNS
    assert set(sheet["case_type"]) <= set(eas.CASES)
    assert (sheet.groupby("case_type").size() <= 2).all()
    assert (sheet["verdict"] == "").all() and (sheet["note"] == "").all()
    assert sheet["case_id"].is_unique


def test_only_present_copies_and_one_row_per_copy(data: Path) -> None:
    sheet = eas.build_sheet(data, seed=7, per_type=10)
    assert "o11/r11" not in set(sheet["repo"])  # the one copy that is not present
    risky = sheet[sheet["case_type"] == "new_risky_script"]
    assert not risky.duplicated(["repo", "path"]).any()  # two risky scripts, one row


def test_case_filters(data: Path) -> None:
    sheet = eas.build_sheet(data, seed=7, per_type=10)
    by = {k: g for k, g in sheet.groupby("case_type")}
    assert (by["near_contained_low_containment"]["link"] == "near_contained").all()
    assert (by["near_at_threshold"]["link"] == "near").all()
    assert (by["stale_cosmetic_only"]["copy_state"] == "stale").all()
    assert by["unclear_registry_root"]["detail"].str.contains("unclear/u").all()


def test_pool_keeps_the_lowest_similarity(data: Path) -> None:
    sheet = eas.build_sheet(data, seed=7, per_type=1, pool=1)
    near = sheet[sheet["case_type"] == "near_at_threshold"]
    assert near["link_similarity"].iloc[0] == pytest.approx(0.81)  # lowest `near` row


def test_urls() -> None:
    assert eas.copy_url("a/b", "x/SKILL.md") == "https://github.com/a/b/blob/HEAD/x/SKILL.md"
    assert eas.source_url("a/b::skills/x") == "https://github.com/a/b/tree/HEAD/skills/x"
    assert eas.source_url("a/b") == "https://github.com/a/b"
