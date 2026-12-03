"""Scan a repo that is not in the dataset. The only network use in the app.

Steps (plan, Screen 4):
1. Blobless clone of the given repo only; deleted afterwards.
2. Exact match: each SKILL.md blob id against registry versions and known copy texts.
3. Match after cleanup: `normalized_sha` of the text against registry versions.
5. `git log` in the clone: first date, revisions, and revisions that took a registry version.
6. Freshness from `lineage_versions`, "as of the registry snapshot".
Near matches (step 4, MinHash) need a band-key index and are not built yet.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import tempfile
from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd

from explorer.data import df
from skill_genealogy.build_registry_lineages import normalized_sha

REPO_RE = re.compile(r"^[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+$")
MAX_SKILLS = 300
CLONE_TIMEOUT = 180


class ScanError(RuntimeError):
    pass


@dataclass
class LiveScan:
    repo: str
    head: str
    skills: pd.DataFrame  # one row per SKILL.md
    revisions: pd.DataFrame  # one row per (path, commit)
    texts: dict[str, str | None] = field(default_factory=dict)  # path -> SKILL.md text today


def _git(args: list[str], cwd: Path, timeout: int = 120) -> str:
    env = os.environ | {"GIT_TERMINAL_PROMPT": "0", "GIT_ASKPASS": "true"}
    done = subprocess.run(
        ["git", *args], cwd=cwd, env=env, capture_output=True, text=True, timeout=timeout
    )
    if done.returncode != 0:
        raise ScanError(
            done.stderr.strip().splitlines()[-1] if done.stderr.strip() else "git failed"
        )
    return done.stdout


def scan(repo: str) -> LiveScan:
    """Clone `owner/repo` without file contents, match its SKILL.md files, delete the clone."""
    if not REPO_RE.match(repo):
        raise ScanError("expected owner/repo")
    work = Path(tempfile.mkdtemp(prefix="lineage_scan_"))
    try:
        target = work / "repo"
        _git(
            [
                "clone",
                "--filter=blob:none",
                "--no-checkout",
                "--quiet",
                f"https://github.com/{repo}.git",
                str(target),
            ],
            work,
            timeout=CLONE_TIMEOUT,
        )
        head = _git(["rev-parse", "HEAD"], target).strip()
        listing = _git(["ls-tree", "-r", "--full-tree", "HEAD"], target)
        files = []
        for line in listing.splitlines():
            meta, _, path = line.partition("\t")
            parts = meta.split()
            if len(parts) == 3 and parts[1] == "blob" and path.rsplit("/", 1)[-1] == "SKILL.md":
                files.append((path, parts[2]))
        files = files[:MAX_SKILLS]
        skills = pd.DataFrame(files, columns=["path", "blob"])
        if skills.empty:
            return LiveScan(repo, head, _empty_result(), pd.DataFrame())
        revisions = _revisions(target, [p for p, _ in files])
        texts = _read_texts(target, [p for p, _ in files])
        skills["normalized_sha"] = [
            normalized_sha(texts[p]) if texts.get(p) is not None else None for p in skills["path"]
        ]
        return LiveScan(repo, head, match(skills, revisions), revisions, texts)
    finally:
        shutil.rmtree(work, ignore_errors=True)


def _revisions(target: Path, paths: list[str]) -> pd.DataFrame:
    """Every commit that changed a SKILL.md, with the new blob id (no contents needed)."""
    out = _git(
        ["log", "--format=C %H %cI", "--raw", "--no-abbrev", "--no-renames", "--", *paths],
        target,
        timeout=180,
    )
    wanted = set(paths)
    records = []
    commit = date = None
    for line in out.splitlines():
        if line.startswith("C "):
            _, commit, date = line.split(" ", 2)
        elif line.startswith(":"):
            meta, _, path = line.partition("\t")
            parts = meta.split()
            if path in wanted and len(parts) >= 4:
                records.append((path, commit, date, parts[3]))
    frame = pd.DataFrame(records, columns=["path", "commit", "date", "blob"])
    frame["date"] = pd.to_datetime(frame["date"], utc=True)
    return frame


def _read_texts(target: Path, paths: list[str]) -> dict[str, str | None]:
    """Check out only the SKILL.md files (one batched blob fetch) and read them as text."""
    for start in range(0, len(paths), 100):
        _git(["checkout", "HEAD", "--", *paths[start : start + 100]], target, timeout=180)
    texts = {}
    for path in paths:
        file = target / path
        try:
            texts[path] = (
                file.read_text(encoding="utf-8", errors="replace")
                if file.is_file() and not file.is_symlink()
                else None
            )
        except OSError:
            texts[path] = None
    return texts


def _empty_result() -> pd.DataFrame:
    return pd.DataFrame(
        columns=[
            "path",
            "blob",
            "match",
            "lineage_id",
            "node_id",
            "held_seq",
            "latest_seq",
            "versions_behind",
            "first_missed_release",
            "copy_state",
            "first_date",
            "revisions",
            "synced_revisions",
        ]
    )


def match(skills: pd.DataFrame, revisions: pd.DataFrame) -> pd.DataFrame:
    """Match blob ids and normalised hashes against stored data. No network."""
    blobs = list(skills["blob"])
    norms = [n for n in skills["normalized_sha"] if n]
    registry = df(
        """
        SELECT v.blob, v.normalized_sha, v.lineage_id, v.version_seq, v.commit_date
        FROM lineage_versions v
        WHERE list_contains(?, v.blob) OR list_contains(?, v.normalized_sha)
        """,
        [blobs, norms],
    ).sort_values("commit_date")
    copies = df(
        """
        SELECT c.file_sha AS blob, c.lineage_id, coalesce(s.held_seq, c.origin_seq) AS held_seq
        FROM copy_files c LEFT JOIN copy_staleness s USING (repo, path)
        WHERE list_contains(?, c.file_sha)
        """,
        [blobs],
    )
    copy_texts = set(
        df(
            "SELECT blob FROM family_tree WHERE node_kind = 'copy' AND list_contains(?, blob)",
            [blobs],
        )["blob"]
    )
    out = []
    for row in skills.to_dict("records"):
        exact = registry[registry["blob"] == row["blob"]]
        norm = (
            registry[registry["normalized_sha"] == row["normalized_sha"]]
            if row["normalized_sha"]
            else registry.iloc[0:0]
        )
        known = copies[copies["blob"] == row["blob"]]
        record = {
            "path": row["path"],
            "blob": row["blob"],
            "match": "none",
            "lineage_id": None,
            "node_id": None,
            "held_seq": None,
        }
        if not exact.empty:
            hit = exact.iloc[0]
            record |= {
                "match": "exact registry version",
                "lineage_id": hit["lineage_id"],
                "held_seq": int(hit["version_seq"]),
                "node_id": f"{hit['lineage_id']}#{int(hit['version_seq'])}",
            }
        elif not known.empty or row["blob"] in copy_texts:
            if not known.empty:
                top = known.groupby(["lineage_id", "held_seq"], dropna=False).size().idxmax()
                record |= {
                    "lineage_id": top[0],
                    "held_seq": None if pd.isna(top[1]) else int(top[1]),
                }
            record |= {"match": "exact known copy text", "node_id": f"text:{row['blob']}"}
        elif not norm.empty:
            hit = norm.iloc[0]
            record |= {
                "match": "same text after cleanup",
                "lineage_id": hit["lineage_id"],
                "held_seq": int(hit["version_seq"]),
                "node_id": f"{hit['lineage_id']}#{int(hit['version_seq'])}",
            }
        out.append(record)
    result = pd.DataFrame(out)
    return _add_freshness(result, revisions)


def _add_freshness(result: pd.DataFrame, revisions: pd.DataFrame) -> pd.DataFrame:
    lineages = [x for x in result["lineage_id"].dropna().unique()]
    info = df(
        """
        SELECT l.lineage_id, l.registry_removed, max(v.version_seq) AS latest_seq
        FROM lineages l JOIN lineage_versions v USING (lineage_id)
        WHERE list_contains(?, l.lineage_id) GROUP BY ALL
        """,
        [lineages],
    ).set_index("lineage_id")
    releases = df(
        "SELECT lineage_id, version_seq, blob, strftime(commit_date, '%Y-%m-%d') AS date FROM lineage_versions "
        "WHERE list_contains(?, lineage_id)",
        [lineages],
    )
    registry_blobs = set(releases["blob"])
    latest, behind, missed, state = [], [], [], []
    for row in result.to_dict("records"):
        lid, held = row["lineage_id"], row["held_seq"]
        if lid is None or lid not in info.index:
            (
                latest.append(None),
                behind.append(None),
                missed.append(None),
                state.append("not a known copy"),
            )
            continue
        top = int(info.loc[lid, "latest_seq"])
        latest.append(top)
        if held is None or pd.isna(held):
            behind.append(None), missed.append(None), state.append("unknown")
            continue
        held = int(held)
        behind.append(top - held)
        nxt = releases[(releases["lineage_id"] == lid) & (releases["version_seq"] == held + 1)]
        missed.append(None if nxt.empty else nxt.iloc[0]["date"])
        if bool(info.loc[lid, "registry_removed"]):
            state.append("orphaned")
        elif held >= top:
            state.append("up_to_date")
        else:
            state.append("behind")
    result["latest_seq"] = latest
    result["versions_behind"] = behind
    result["first_missed_release"] = missed
    result["copy_state"] = state
    for column in ("held_seq", "latest_seq", "versions_behind"):
        result[column] = pd.array(result[column], dtype="Int64")
    if not revisions.empty:
        per_path = revisions.groupby("path").agg(
            first_date=("date", "min"), revisions=("commit", "nunique")
        )
        synced = (
            revisions[revisions["blob"].isin(registry_blobs)].groupby("path")["commit"].nunique()
        )
        result = result.merge(per_path, left_on="path", right_index=True, how="left")
        result["synced_revisions"] = result["path"].map(synced).fillna(0).astype(int)
        result["first_date"] = result["first_date"].dt.date
    else:
        result["first_date"] = None
        result["revisions"] = 0
        result["synced_revisions"] = 0
    return result
