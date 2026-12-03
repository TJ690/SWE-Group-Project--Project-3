"""Paths and the DuckDB connection for the Skill Lineage Explorer.

The app reads only files that are already on disk: the skill_genealogy stage
tables, the stored registry and copy texts, and the GitSkills dataset. It never
calls GitHub. The one exception is `live_scan.py`, which clones a repo the user
submits.
"""

from __future__ import annotations

import threading
from functools import lru_cache
from pathlib import Path

import duckdb
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[2]
DATA = REPO_ROOT / "src" / "data" / "skill_genealogy"
DATASET = REPO_ROOT / "src" / "data" / "gitskills_data" / "data"

REGISTRY_TEXTS = DATA / "registry_history" / "registry_history_texts.parquet"
COPY_TEXTS = DATA / "copied_skill_history" / "copied_skill_history_texts.parquet"
DATASET_ARTIFACTS = DATASET / "artifacts" / "*.parquet"
DATASET_REPOS = DATASET / "repos" / "*.parquet"

# Stage tables registered as views. Name -> parquet file.
TABLES = {
    "family_tree": DATA / "family_tree.parquet",
    "family_summary": DATA / "family_summary.parquet",
    "families": DATA / "families.parquet",
    "lineages": DATA / "lineages.parquet",
    "lineage_roots": DATA / "lineage_roots.parquet",
    "lineage_versions": DATA / "lineage_versions.parquet",
    "lineage_changes": DATA / "lineage_changes.parquet",
    "lineage_package_versions": DATA / "lineage_package_versions.parquet",
    "lineage_folder_manifests": DATA / "lineage_folder_manifests.parquet",
    "copy_files": DATA / "copy_files.parquet",
    "copy_staleness": DATA / "copy_staleness.parquet",
    "copy_changes": DATA / "copy_changes.parquet",
    "copy_folder_changes": DATA / "copy_folder_changes.parquet",
    "copy_version_folder_summary": DATA / "copy_version_folder_summary.parquet",
    "copy_version_similarity": DATA / "copy_version_similarity.parquet",
    "sync_events": DATA / "sync_events.parquet",
    "registry_kinds": DATA / "registry_kinds.parquet",
}

_lock = threading.Lock()


@lru_cache(maxsize=1)
def connection() -> duckdb.DuckDBPyConnection:
    """One shared DuckDB connection with a view per stage table.

    Timestamps are read as UTC so pandas needs no time-zone database.
    """
    con = duckdb.connect()
    con.execute("SET TimeZone = 'UTC'")
    for name, path in TABLES.items():
        if path.exists():
            con.execute(f"CREATE OR REPLACE VIEW {name} AS SELECT * FROM read_parquet('{path}')")
    _add_present_staleness(con)
    return con


def _add_present_staleness(con: duckdb.DuckDBPyConnection) -> None:
    """View ``present_staleness``: copy states of copies that still exist (G39).

    The study's RQ2 and RQ3 numbers leave out copies in deleted repos or
    folders and in the 3 mirrors stage 6 could not clone, so every count of
    copy states in the app does too. Lists of single copies still show every
    copy, with its ``presence``. Older ``copy_files`` without ``presence``
    keep every copy.
    """
    have = {name for (name,) in con.execute("SELECT view_name FROM duckdb_views()").fetchall()}
    if not {"copy_files", "copy_staleness"} <= have:
        return
    columns = {row[0] for row in con.execute("DESCRIBE copy_files").fetchall()}
    if "presence" not in columns:
        con.execute(
            "CREATE OR REPLACE VIEW copy_files AS SELECT *, 'present' AS presence "
            f"FROM read_parquet('{TABLES['copy_files']}')"
        )
    con.execute(
        "CREATE OR REPLACE VIEW present_staleness AS SELECT * FROM copy_staleness "
        "SEMI JOIN (SELECT repo, path FROM copy_files WHERE presence = 'present') "
        "USING (repo, path)"
    )


def missing_tables() -> list[str]:
    """Stage tables the app expects but cannot find."""
    return [name for name, path in TABLES.items() if not path.exists()]


def df(sql: str, params: list | None = None) -> pd.DataFrame:
    """Run a query and return a DataFrame. Calls are serialised on one connection."""
    with _lock:
        cur = connection().cursor()
        return cur.execute(sql, params or []).df()


def rows(sql: str, params: list | None = None) -> list[tuple]:
    """Run a query and return plain tuples."""
    with _lock:
        cur = connection().cursor()
        return cur.execute(sql, params or []).fetchall()


def one(sql: str, params: list | None = None):
    """First column of the first row, or None."""
    result = rows(sql, params)
    return result[0][0] if result else None


@lru_cache(maxsize=4096)
def text_by_sha(sha: str | None) -> str | None:
    """A stored text by git blob id: registry texts, then copy texts, then the dataset.

    Each lookup is a filtered parquet scan, about 10-40 ms.
    """
    if not sha:
        return None
    for path in (REGISTRY_TEXTS, COPY_TEXTS):
        if path.exists():
            found = rows(f"SELECT text FROM read_parquet('{path}') WHERE sha = ? LIMIT 1", [sha])
            if found and found[0][0] is not None:
                return found[0][0]
    found = rows(
        f"SELECT content FROM read_parquet('{DATASET_ARTIFACTS}') WHERE file_sha = ? "
        "AND content IS NOT NULL LIMIT 1",
        [sha],
    )
    return found[0][0] if found else None
