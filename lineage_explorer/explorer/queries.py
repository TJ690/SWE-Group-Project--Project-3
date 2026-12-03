"""Read-only queries behind every screen. Each function runs one or a few DuckDB queries.

Node ids follow `family_tree`: a registry version is `<lineage_id>#<version_seq>`,
a copied text is `text:<blob>`. A copy file (repo, path) sits on node
`text:<file_sha>`.
"""

from __future__ import annotations

import re
from dataclasses import dataclass
from functools import lru_cache

import numpy as np
import pandas as pd

from explorer.data import df, one, rows

STRONG = 0.8
MEDIUM = 0.5
LICENCE_RE = r"(^|/)(license|licence|copying)(\.|$)"

BUCKETS = {
    "registry": "Registries (re-hosts, next versions)",
    "strong": "Near copies ≥ 0.8",
    "medium": "Partial copies 0.5–0.8",
    "weak": "Weak links < 0.5",
}


# --------------------------------------------------------------------------- home


@lru_cache(maxsize=1)
def home_stats() -> dict:
    """Headline numbers for the home screen."""
    kinds = dict(rows("SELECT registry_kind, count(*) FROM registry_kinds GROUP BY 1"))
    family_kinds = df(
        "SELECT family_kind, count(*) AS families, sum(texts) AS texts, max(depth) AS max_depth "
        "FROM family_summary GROUP BY 1 ORDER BY families DESC"
    )
    states = df(
        "SELECT copy_state, count(*) AS copies FROM present_staleness "
        "GROUP BY 1 ORDER BY copies DESC"
    )
    return {
        "texts": one("SELECT count(*) FROM families"),
        "source_registries": kinds.get("source", 0),
        "copier_registries": kinds.get("copier", 0),
        "lineages": one("SELECT count(*) FROM lineages"),
        "copy_files": one("SELECT count(*) FROM copy_files"),
        "copy_repos": one("SELECT count(DISTINCT repo) FROM copy_files"),
        "online_files": one("SELECT count(*) FROM present_staleness"),
        "family_kinds": family_kinds,
        "states": states,
        "snapshot": snapshot_date(),
    }


@lru_cache(maxsize=1)
def snapshot_date() -> str:
    """Date of the newest registry version: the 'as of' date of every freshness number."""
    return str(one("SELECT max(commit_date)::DATE FROM lineage_versions"))


@lru_cache(maxsize=1)
def _lineage_copy_counts() -> pd.DataFrame:
    """Copy files and repos per registry lineage (direct copies).

    ``copy_files`` counts every copy found, ``online_files`` only those that
    still exist (the population of every copy-state count in the app).
    """
    return df(
        "SELECT lineage_id, count(*) AS copy_files, count(DISTINCT repo) AS copy_repos, "
        "count(*) FILTER (WHERE presence = 'present') AS online_files "
        "FROM copy_files GROUP BY 1"
    )


# --------------------------------------------------------------------------- search


@dataclass
class SearchResult:
    kind: str  # lineage | repo | none
    lineages: pd.DataFrame
    repo: str | None = None
    repo_has_copies: bool = False
    repo_is_registry: bool = False


GITHUB_RE = re.compile(r"(?:https?://)?(?:www\.)?github\.com/([^/\s]+)/([^/\s#?]+)")


def parse_repo(text: str) -> str | None:
    """`owner/repo` from a GitHub URL or a bare `owner/repo`, else None."""
    text = text.strip()
    match = GITHUB_RE.search(text)
    if match:
        return f"{match.group(1)}/{match.group(2).removesuffix('.git')}"
    if re.fullmatch(r"[A-Za-z0-9_.-]+/[A-Za-z0-9_.-]+", text):
        return text
    return None


def search(text: str, limit: int = 40) -> SearchResult:
    """Match a lineage id, a repo, or a skill name."""
    text = text.strip()
    if not text:
        return SearchResult("none", pd.DataFrame())
    if "::" in text:
        found = _lineage_rows("l.lineage_id = ?", [text], limit)
        return SearchResult("lineage", found)
    repo = parse_repo(text)
    if repo:
        found = _lineage_rows("lower(l.repo) = lower(?)", [repo], limit)
        has_copies = bool(
            one("SELECT count(*) FROM copy_files WHERE lower(repo) = lower(?)", [repo])
        )
        return SearchResult("repo", found, repo, has_copies, not found.empty)
    pattern = f"%{text.lower()}%"
    found = _lineage_rows(
        "lower(regexp_extract(l.skill_folder, '[^/]+$')) LIKE ?", [pattern], limit
    )
    return SearchResult("lineage", found)


def _lineage_rows(where: str, params: list, limit: int) -> pd.DataFrame:
    counts = _lineage_copy_counts()
    found = df(
        f"""
        SELECT l.lineage_id, l.repo, l.skill_folder, l.version_count,
               strftime(l.first_date, '%Y-%m-%d') AS first_date, strftime(l.last_date, '%Y-%m-%d') AS last_date,
               l.registry_removed, r.is_original, r.chain_length, r.root_lineage,
               r.copied_from_lineage
        FROM lineages l LEFT JOIN lineage_roots r USING (lineage_id)
        WHERE {where}
        """,
        params,
    )
    if found.empty:
        return found
    found = found.merge(counts, on="lineage_id", how="left")
    numbers = ["copy_files", "copy_repos", "online_files"]
    found[numbers] = found[numbers].fillna(0).astype(int)
    return found.sort_values(["copy_files", "first_date"], ascending=[False, True]).head(limit)


# --------------------------------------------------------------------------- lineages


def lineage(lineage_id: str) -> dict | None:
    """One registry lineage with its re-host facts."""
    found = df(
        """
        SELECT l.*, r.copied_from_lineage, r.copied_from_seq, r.rehost_link,
               r.rehost_similarity, r.root_lineage, r.is_original, r.chain_length
        FROM lineages l LEFT JOIN lineage_roots r USING (lineage_id)
        WHERE l.lineage_id = ?
        """,
        [lineage_id],
    )
    return None if found.empty else found.iloc[0].to_dict()


STALE_DAYS = (30, 60, 90)


def state_at(stale_days: int, alias: str = "") -> str:
    """SQL for a copy's state with another stale cutoff (A45b, same rule as stage 16).

    Only ``stale`` and ``behind`` depend on the cutoff: stale = behind with a time
    lag over ``stale_days``. The lag uses release dates only, so this matches the
    stored ``copy_state`` when ``stale_days`` equals the run's ``stale_after_days``.
    """
    days = int(stale_days)
    if days not in STALE_DAYS:
        raise ValueError(f"stale_days must be one of {STALE_DAYS}")
    a = f"{alias}." if alias else ""
    return (
        f"CASE WHEN {a}copy_state IN ('stale', 'behind') THEN "
        f"CASE WHEN {a}time_lag_days > {days} THEN 'stale' ELSE 'behind' END "
        f"ELSE {a}copy_state END"
    )


def versions(lineage_id: str, stale_days: int = 30) -> pd.DataFrame:
    """Version timeline: direct copies holding each version, split by state."""
    state = state_at(stale_days)
    return df(
        f"""
        SELECT v.version_seq, strftime(v.commit_date, '%Y-%m-%d') AS date, v.blob, v.body_chars,
               coalesce(h.copies, 0) AS copies_holding,
               coalesce(h.removed, 0) AS removed,
               coalesce(h.up_to_date, 0) AS up_to_date,
               coalesce(h.behind, 0) AS behind,
               coalesce(h.stale, 0) AS stale
        FROM lineage_versions v
        LEFT JOIN (
            SELECT held_seq, count(*) AS copies,
                   count(*) FILTER (WHERE st = 'removed') AS removed,
                   count(*) FILTER (WHERE st = 'up_to_date') AS up_to_date,
                   count(*) FILTER (WHERE st = 'behind') AS behind,
                   count(*) FILTER (WHERE st = 'stale') AS stale
            FROM (SELECT held_seq, {state} AS st FROM present_staleness WHERE lineage_id = ?)
            GROUP BY 1
        ) h ON h.held_seq = v.version_seq
        WHERE v.lineage_id = ?
        ORDER BY v.version_seq
        """,
        [lineage_id, lineage_id],
    )


def state_counts(lineage_id: str, whole_family: bool, stale_days: int = 30) -> pd.DataFrame:
    """Copy states for direct copies of a lineage, or for every copy under its root."""
    column = "root_lineage" if whole_family else "lineage_id"
    return df(
        f"""
        SELECT {state_at(stale_days, "s")} AS copy_state, count(*) AS copies
        FROM copy_files c JOIN present_staleness s USING (repo, path)
        WHERE c.{column} = ?
        GROUP BY 1 ORDER BY copies DESC
        """,
        [lineage_id],
    )


@lru_cache(maxsize=64)
def copy_breakdown(lineage_id: str) -> dict:
    """How the app's copy numbers for one lineage relate to each other.

    ``found``: every direct copy file (the Search table). ``online``: direct
    copies that still exist. ``family_online`` and ``rehosts``: copies still
    online under this root, and how many other lineages they come through.
    ``no_version``: direct online copies whose text matches no single version,
    by state; they are in the state counts but not in the versions table.
    ``stale_after_days``: the run's stale cutoff, stored in every row.
    """
    found, online = rows(
        "SELECT count(*), count(*) FILTER (WHERE presence = 'present') "
        "FROM copy_files WHERE lineage_id = ?",
        [lineage_id],
    )[0]
    family_online, rehosts = rows(
        "SELECT count(*), count(DISTINCT c.lineage_id) FILTER (WHERE c.lineage_id <> ?) "
        "FROM copy_files c JOIN present_staleness s USING (repo, path) WHERE c.root_lineage = ?",
        [lineage_id, lineage_id],
    )[0]
    no_version = dict(
        rows(
            "SELECT copy_state, count(*) FROM present_staleness "
            "WHERE lineage_id = ? AND held_seq IS NULL GROUP BY 1 ORDER BY 2 DESC",
            [lineage_id],
        )
    )
    cutoff = one(
        "SELECT max(stale_after_days) FROM present_staleness WHERE lineage_id = ?", [lineage_id]
    )
    return {
        "stale_after_days": int(cutoff) if cutoff is not None else None,
        "found": int(found or 0),
        "online": int(online or 0),
        "family_online": int(family_online or 0),
        "rehosts": int(rehosts or 0),
        "no_version": no_version,
    }


def rehosts_of(lineage_id: str) -> pd.DataFrame:
    """Registries that copied this lineage (one hop)."""
    return df(
        """
        SELECT r.lineage_id, l.repo, r.copied_from_seq, r.rehost_link, r.rehost_similarity
        FROM lineage_roots r JOIN lineages l USING (lineage_id)
        WHERE r.copied_from_lineage = ?
        ORDER BY l.first_date
        """,
        [lineage_id],
    )


# --------------------------------------------------------------------------- family tree


def family_of(node_id: str) -> str | None:
    return one("SELECT family_id FROM family_tree WHERE node_id = ? LIMIT 1", [node_id])


@lru_cache(maxsize=6)
def family_frame(family_id: str) -> pd.DataFrame:
    """Every node of one family, with child and descendant counts. Cached per family."""
    frame = df(
        """
        SELECT node_id, node_kind, blob, repo, strftime(first_date, '%Y-%m-%d') AS first_date, files,
               nullif(parent_id, '') AS parent_id, parent_similarity, generation
        FROM family_tree WHERE family_id = ?
        """,
        [family_id],
    )
    # A root has no parent. Keep that as None: pandas would read NULL as NaN, a float that is truthy.
    frame["parent_id"] = frame["parent_id"].astype(object).where(frame["parent_id"].notna(), None)
    frame["descendants"] = _descendant_counts(frame)
    child_counts = frame["parent_id"].value_counts()
    frame["children"] = frame["node_id"].map(child_counts).fillna(0).astype(int)
    frame["bucket"] = [
        _bucket(kind, sim) for kind, sim in zip(frame["node_kind"], frame["parent_similarity"])
    ]
    return frame.set_index("node_id", drop=False)


def _bucket(kind: str, similarity: float | None) -> str:
    if kind == "registry":
        return "registry"
    if similarity is None or pd.isna(similarity) or similarity >= STRONG:
        return "strong"
    if similarity >= MEDIUM:
        return "medium"
    return "weak"


def _descendant_counts(frame: pd.DataFrame) -> np.ndarray:
    """Nodes below each node (not counting itself). Iterative, safe on cycles."""
    index = {node: i for i, node in enumerate(frame["node_id"])}
    parent = np.array([index.get(p, -1) for p in frame["parent_id"]], dtype=np.int64)
    children: list[list[int]] = [[] for _ in range(len(parent))]
    for child, par in enumerate(parent):
        if par >= 0 and par != child:
            children[par].append(child)
    counts = np.zeros(len(parent), dtype=np.int64)
    state = np.zeros(len(parent), dtype=np.int8)  # 0 new, 1 open, 2 done
    for start in range(len(parent)):
        if state[start]:
            continue
        stack = [start]
        while stack:
            node = stack[-1]
            if state[node] == 0:
                state[node] = 1
                stack.extend(c for c in children[node] if state[c] == 0)
            else:
                stack.pop()
                if state[node] == 1:
                    state[node] = 2
                    counts[node] = sum(counts[c] + 1 for c in children[node] if state[c] == 2)
    return counts


def node(node_id: str) -> dict | None:
    family_id = family_of(node_id)
    if family_id is None:
        return None
    frame = family_frame(family_id)
    record = frame.loc[node_id].to_dict()
    record["family_id"] = family_id
    return record


def same_lineage(a: str | None, b: str | None) -> bool:
    """True when two registry node ids are versions of one lineage."""
    if not (isinstance(a, str) and isinstance(b, str) and "#" in a and "#" in b):
        return False
    return a.rpartition("#")[0] == b.rpartition("#")[0]


def link_label(record: dict) -> str:
    """How a node is tied to its parent: next version, re-host, or a similarity."""
    if not isinstance(record.get("parent_id"), str) or not record["parent_id"]:
        return "root"
    if record["node_kind"] == "registry":
        return "next version" if same_lineage(record["node_id"], record["parent_id"]) else "re-host"
    sim = record.get("parent_similarity")
    return "copied" if sim is None or pd.isna(sim) else f"{sim:.2f}"


def copies_holding(record: dict) -> int:
    """Copy files on a node: files with this text, or copies holding this registry version."""
    if record["node_kind"] == "registry":
        lineage_id, _, seq = record["node_id"].rpartition("#")
        return (
            one(
                "SELECT count(*) FROM present_staleness WHERE lineage_id = ? AND held_seq = ?",
                [lineage_id, int(seq)],
            )
            or 0
        )
    return int(record.get("files") or 0)


def node_title(record: dict) -> str:
    """Short label: `owner/repo · folder vN` for registry nodes, `owner/repo` for texts."""
    node_id = record["node_id"]
    if record["node_kind"] == "registry":
        lineage_id, _, seq = node_id.rpartition("#")
        repo, _, folder = lineage_id.partition("::")
        return f"{repo} · {folder.rsplit('/', 1)[-1]} v{seq}"
    extra = int(record.get("files") or 1) - 1
    return f"{record['repo']}" + (f"  (+{extra} more files)" if extra > 0 else "")


def next_version_child(family_id: str, node_id: str) -> str | None:
    """The child that is the next version of the same lineage, or None."""
    frame = family_frame(family_id)
    kids = frame.index[frame["parent_id"] == node_id]
    return next((k for k in kids if same_lineage(k, node_id)), None)


@dataclass
class Spread:
    """Texts below a node, split into its own spread and what came through later versions."""

    own: int
    via_later: int
    next_id: str | None


def spread(family_id: str, node_id: str) -> Spread:
    """`own` counts every text below the node except the next version and its subtree.

    The tree hangs each version under the one before it, so a registry version's
    descendants include all later versions and their copies. `own` is what was
    copied from this version itself (its copies, re-hosts and their copies).
    """
    frame = family_frame(family_id)
    total = int(frame.loc[node_id, "descendants"])
    nxt = next_version_child(family_id, node_id)
    later = 0 if nxt is None else int(frame.loc[nxt, "descendants"]) + 1
    return Spread(total - later, later, nxt)


def spread_branches(family_id: str, node_id: str) -> pd.DataFrame:
    """One row per child outside the next version: the child and the texts under it."""
    frame = family_frame(family_id)
    nxt = next_version_child(family_id, node_id)
    kids = frame[(frame["parent_id"] == node_id) & (frame["node_id"] != (nxt or ""))]
    out = kids.assign(texts=kids["descendants"] + 1)
    return out.sort_values(["texts", "files"], ascending=False)


def spread_texts(family_id: str, node_id: str) -> pd.DataFrame:
    """Every text in the node's own spread, with its depth below the node and its path.

    `steps` is 1 for a child, 2 for a grandchild, and so on. `path` is the node ids
    from the node's child down to the text, for opening it in Follow forward.
    """
    frame = family_frame(family_id)
    nxt = next_version_child(family_id, node_id)
    kids: dict[str, list[str]] = {}
    for nid, par in zip(frame["node_id"], frame["parent_id"], strict=True):
        if isinstance(par, str) and par:
            kids.setdefault(par, []).append(nid)
    rows, stack = [], [(k, [k]) for k in kids.get(node_id, []) if k != nxt]
    seen = {node_id}
    while stack:
        nid, path = stack.pop()
        if nid in seen:
            continue
        seen.add(nid)
        rows.append((nid, len(path), ",".join(path)))
        stack.extend((c, [*path, c]) for c in kids.get(nid, []))
    if not rows:
        return frame.iloc[0:0].assign(steps=pd.Series(dtype=int), path=pd.Series(dtype=str))
    found = pd.DataFrame(rows, columns=["node_id", "steps", "path"]).set_index("node_id")
    out = frame.loc[found.index].join(found)
    return out.sort_values(["steps", "descendants", "files"], ascending=[True, False, False])


@dataclass
class ChildPage:
    total: int
    bucket_counts: dict[str, int]
    pinned: pd.DataFrame
    page: pd.DataFrame
    page_total: int


def children(
    family_id: str,
    node_id: str,
    bucket: str | None = None,
    query: str = "",
    sort: str = "descendants",
    page: int = 0,
    page_size: int = 50,
    pin: int = 5,
) -> ChildPage:
    """Children of one node: bucket counts, the top `pin` by descendants, one page of a bucket."""
    frame = family_frame(family_id)
    kids = frame[frame["parent_id"] == node_id]
    counts = {b: int((kids["bucket"] == b).sum()) for b in BUCKETS}
    pinned = kids[kids["bucket"] != "weak"].sort_values("descendants", ascending=False).head(pin)
    chosen = kids if bucket is None else kids[kids["bucket"] == bucket]
    if query:
        chosen = chosen[chosen["repo"].fillna("").str.contains(query, case=False, regex=False)]
    order = {
        "descendants": ("descendants", False),
        "similarity": ("parent_similarity", False),
        "date": ("first_date", True),
        "files": ("files", False),
    }[sort]
    chosen = chosen.sort_values(order[0], ascending=order[1], na_position="last")
    start = page * page_size
    return ChildPage(len(kids), counts, pinned, chosen.iloc[start : start + page_size], len(chosen))


def trace_back(node_id: str) -> list[dict]:
    """The node, its parent, and so on up to the root of its family. Root last."""
    family_id = family_of(node_id)
    if family_id is None:
        return []
    frame = family_frame(family_id)
    chain: list[dict] = []
    seen: set[str] = set()
    current: str | None = node_id
    while current and current in frame.index and current not in seen:
        seen.add(current)
        record = frame.loc[current].to_dict()
        record["family_id"] = family_id
        chain.append(record)
        current = record["parent_id"]
    _add_rehost_facts(chain)
    return chain


def _add_rehost_facts(chain: list[dict]) -> None:
    """For a registry node whose parent is a registry node, attach the re-host link."""
    ids = [r["node_id"].rpartition("#")[0] for r in chain if r["node_kind"] == "registry"]
    if not ids:
        return
    facts = df(
        "SELECT lineage_id, rehost_link, rehost_similarity FROM lineage_roots "
        "WHERE list_contains(?, lineage_id)",
        [ids],
    ).set_index("lineage_id")
    for record in chain:
        lineage_id = record["node_id"].rpartition("#")[0]
        if record["node_kind"] == "registry" and lineage_id in facts.index:
            record["rehost_link"] = facts.loc[lineage_id, "rehost_link"]
            record["rehost_similarity"] = facts.loc[lineage_id, "rehost_similarity"]


def node_files(record: dict, limit: int = 500, stale_days: int = 30) -> pd.DataFrame:
    """Copy files that sit on a node, with their state at the chosen stale cutoff."""
    state = state_at(stale_days, "s")
    if record["node_kind"] == "registry":
        lineage_id, _, seq = record["node_id"].rpartition("#")
        return df(
            f"""
            SELECT s.repo, s.path, s.link, {state} AS copy_state, s.skill_md_versions_behind,
                   s.days_stale
            FROM present_staleness s WHERE s.lineage_id = ? AND s.held_seq = ?
            ORDER BY s.repo LIMIT ?
            """,
            [lineage_id, int(seq), limit],
        )
    return df(
        f"""
        SELECT c.repo, c.path, c.link, c.presence, {state} AS copy_state,
               s.skill_md_versions_behind, s.days_stale
        FROM copy_files c LEFT JOIN copy_staleness s USING (repo, path)
        WHERE c.file_sha = ? ORDER BY c.repo LIMIT ?
        """,
        [record["blob"], limit],
    )


def copy_node_id(repo: str, path: str) -> str | None:
    sha = one("SELECT file_sha FROM copy_files WHERE repo = ? AND path = ?", [repo, path])
    return f"text:{sha}" if sha else None


# --------------------------------------------------------------------------- one copy


def copy(repo: str, path: str) -> dict | None:
    """Everything stored about one copy file."""
    found = df(
        """
        SELECT c.repo, c.path, c.file_sha, c.lineage_id, c.root_lineage, c.link,
               c.link_similarity, c.history_source, c.presence, c.origin_seq, strftime(c.first_commit_date, '%Y-%m-%d') AS first_commit_date,
               s.copy_state, s.current_basis, s.current_blob, s.held_seq, s.latest_seq,
               s.skill_md_versions_behind, s.package_versions_behind, s.days_stale,
               s.missed_risky, s.missed_commands, s.missed_network, s.missed_scripts,
               strftime(s.first_missed_release, '%Y-%m-%d') AS first_missed_release, s.registry_removed
        FROM copy_files c LEFT JOIN copy_staleness s USING (repo, path)
        WHERE c.repo = ? AND c.path = ?
        """,
        [repo, path],
    )
    if found.empty:
        return None
    record = found.iloc[0].to_dict()
    change = df("SELECT * FROM copy_changes WHERE repo = ? AND path = ?", [repo, path])
    record["changes"] = None if change.empty else change.iloc[0].to_dict()
    return record


def copy_versions(repo: str, path: str) -> pd.DataFrame:
    """The copy's own versions, from its downloaded history."""
    return df(
        """
        SELECT version_seq, strftime(commit_date, '%Y-%m-%d') AS date, blob, change_kind, at_date_seq, newest_seq,
               origin_lines_added, origin_lines_removed, newest_lines_added, newest_lines_removed,
               at_date_lines_added, at_date_lines_removed, origin_jaccard, newest_jaccard
        FROM copy_version_similarity WHERE repo = ? AND path = ?
        ORDER BY version_seq
        """,
        [repo, path],
    )


def folder_versions(repo: str, path: str) -> list[int]:
    return [
        r[0]
        for r in rows(
            "SELECT DISTINCT version_seq FROM copy_version_folder_summary "
            "WHERE repo = ? AND path = ? ORDER BY 1",
            [repo, path],
        )
    ]


def folder_summary(repo: str, path: str, version_seq: int, target: str) -> dict | None:
    found = df(
        "SELECT * FROM copy_version_folder_summary WHERE repo = ? AND path = ? "
        "AND version_seq = ? AND target = ?",
        [repo, path, version_seq, target],
    )
    return None if found.empty else found.iloc[0].to_dict()


def folder_changes(repo: str, path: str, version_seq: int, target: str) -> pd.DataFrame:
    return df(
        """
        SELECT file_path, old_file_path, result, category, size_change, old_sha, new_sha,
               risk_flags, new_risk_flags, mode_changed
        FROM copy_folder_changes
        WHERE repo = ? AND path = ? AND version_seq = ? AND target = ? AND result <> 'same'
        ORDER BY category = 'script' DESC, len(new_risk_flags) DESC, abs(size_change) DESC
        """,
        [repo, path, version_seq, target],
    )


def licence_dropped(repo: str, path: str, version_seq: int, target: str) -> bool:
    return bool(
        one(
            "SELECT count(*) FROM copy_folder_changes WHERE repo = ? AND path = ? "
            "AND version_seq = ? AND target = ? AND result = 'removed' "
            "AND regexp_matches(lower(file_path), ?)",
            [repo, path, version_seq, target, LICENCE_RE],
        )
    )


def registry_blob(lineage_id: str, version_seq: int | None) -> str | None:
    if version_seq is None or pd.isna(version_seq):
        return None
    return one(
        "SELECT blob FROM lineage_versions WHERE lineage_id = ? AND version_seq = ?",
        [lineage_id, int(version_seq)],
    )


def latest_seq(lineage_id: str) -> int | None:
    return one("SELECT max(version_seq) FROM lineage_versions WHERE lineage_id = ?", [lineage_id])


# --------------------------------------------------------------------------- repo scan


def repo_scan(repo: str) -> pd.DataFrame:
    """Every copy in a dataset repo with freshness and folder checks (newest version vs origin)."""
    return df(
        f"""
        WITH last AS (
            SELECT repo, path, max(version_seq) AS v FROM copy_version_folder_summary
            WHERE lower(repo) = lower(?) AND target = 'origin' GROUP BY ALL
        ),
        folder AS (
            SELECT f.repo, f.path, f.missing_scripts, f.hidden_scripts, f.new_risky_scripts
            FROM copy_version_folder_summary f JOIN last l
              ON f.repo = l.repo AND f.path = l.path AND f.version_seq = l.v
            WHERE f.target = 'origin'
        ),
        licence AS (
            SELECT DISTINCT x.repo, x.path FROM copy_folder_changes x JOIN last l
              ON x.repo = l.repo AND x.path = l.path AND x.version_seq = l.v
            WHERE x.target = 'origin' AND x.result = 'removed'
              AND regexp_matches(lower(x.file_path), '{LICENCE_RE}')
        )
        SELECT c.repo, c.path, c.lineage_id, c.root_lineage, c.link, c.link_similarity,
               c.presence, s.copy_state, s.skill_md_versions_behind AS versions_behind, s.days_stale,
               s.missed_risky, s.held_seq, s.latest_seq, s.current_blob, ch.permissions_changed,
               coalesce(f.missing_scripts, 0) AS missing_scripts,
               coalesce(f.hidden_scripts, 0) AS hidden_scripts,
               coalesce(f.new_risky_scripts, 0) AS new_risky_scripts,
               lc.path IS NOT NULL AS licence_dropped
        FROM copy_files c
        LEFT JOIN copy_staleness s USING (repo, path)
        LEFT JOIN copy_changes ch USING (repo, path)
        LEFT JOIN folder f USING (repo, path)
        LEFT JOIN licence lc USING (repo, path)
        WHERE lower(c.repo) = lower(?)
        ORDER BY c.path
        """,
        [repo, repo],
    )


def repo_in_dataset(repo: str) -> bool:
    from explorer.data import DATASET_REPOS

    return bool(
        one(
            f"SELECT count(*) FROM read_parquet('{DATASET_REPOS}') WHERE lower(full_name) = lower(?)",
            [repo],
        )
    )
