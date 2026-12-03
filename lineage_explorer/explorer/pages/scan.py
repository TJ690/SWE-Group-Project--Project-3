"""Screen 4: scan a repository for copied skills.

A dataset repo is a table lookup. Any other repo is cloned (that repo only,
contents only for its SKILL.md files), matched against stored data, then deleted.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from explorer import fixes, report, ui
from explorer import queries as q
from explorer.data import text_by_sha


def render() -> None:
    repo_param = ui.param("repo", "")
    with st.form("scan", border=False):
        cols = st.columns([6, 1])
        text = cols[0].text_input(
            "Repository",
            value=repo_param,
            label_visibility="collapsed",
            placeholder="github.com/owner/repo or owner/repo",
        )
        if cols[1].form_submit_button("Scan", type="primary", width="stretch"):
            ui.go("scan", repo=q.parse_repo(text) or text.strip())
    if not repo_param:
        st.caption(
            "A repo in the dataset is answered from stored tables. Any other repo is cloned "
            "once, without file contents except its SKILL.md files, and deleted after the scan."
        )
        return
    repo = q.parse_repo(repo_param)
    if not repo:
        st.warning("Expected owner/repo or a github.com URL.")
        return
    scan = q.repo_scan(repo)
    if not scan.empty:
        dataset_result(repo, scan)
    else:
        outside(repo)


def dataset_result(repo: str, scan: pd.DataFrame) -> None:
    origins = scan["root_lineage"].str.split("::").str[0].value_counts()
    top = ", ".join(origins.index[:2]) + (f" +{len(origins) - 2} more" if len(origins) > 2 else "")
    cols = st.columns(4)
    with cols[0]:
        ui.stat("Copied SKILL.md files", len(scan), "repo is in the dataset")
    with cols[1]:
        ui.stat("Original registries", len(origins), top)
    with cols[2]:
        ui.stat("Stale", int((scan["copy_state"] == "stale").sum()), colour="var(--stale)")
    with cols[3]:
        ui.stat(
            "Missed a risky update",
            int(scan["missed_risky"].fillna(False).sum()),
            "command, network or script change",
            colour="var(--risk)",
        )
    cols = st.columns(4)
    with cols[0]:
        ui.stat(
            "Name a script not in their folder",
            int((scan["missing_scripts"] > 0).sum()),
            f"{int(scan['missing_scripts'].sum())} scripts in all",
            colour="var(--behind)",
        )
    with cols[1]:
        ui.stat("New risky scripts vs origin", int(scan["new_risky_scripts"].sum()))
    with cols[2]:
        ui.stat("Tool permissions changed", int(scan["permissions_changed"].fillna(False).sum()))
    with cols[3]:
        ui.stat("Dropped the registry's LICENSE", int(scan["licence_dropped"].sum()))
    scan = scan.copy()
    behind = scan[scan["copy_state"].isin(["behind", "stale"])]
    with st.spinner("Checking the releases these copies missed…"):
        texts = {r.path: text_by_sha(r.current_blob) for r in behind.itertuples()}
        fix_results = fixes.add_column(scan, texts)
    table = scan[
        [
            "path",
            "lineage_id",
            "link",
            "versions_behind",
            "days_stale",
            "copy_state",
            "missed_risky",
            "missed_fix",
            "missing_scripts",
            "new_risky_scripts",
            "permissions_changed",
            "licence_dropped",
        ]
    ]
    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="scan_table",
        column_config={
            "path": "Path in repo",
            "lineage_id": "Copy of",
            "versions_behind": ui.COPY_COLUMNS["versions_behind"],
            "days_stale": ui.COPY_COLUMNS["days_stale"],
            "copy_state": ui.COPY_COLUMNS["copy_state"],
            "link": ui.COPY_COLUMNS["link"],
            "missed_risky": "Missed risky",
            "missed_fix": MISSED_FIX_COLUMN,
            "missing_scripts": "Missing scripts",
            "new_risky_scripts": "New risky",
            "permissions_changed": "Tools changed",
            "licence_dropped": "LICENSE dropped",
        },
    )
    row = ui.selected_row(event, table)
    if row:
        fix_detail(fix_results.get(row["path"]))
        cols = st.columns(4)
        if cols[0].button("What this copy changed", type="primary"):
            ui.go("changes", repo=repo, path=row["path"])
        if cols[1].button("← Trace back"):
            ui.go("trace", repo=repo, path=row["path"])
        if cols[2].button("Changes vs newest"):
            ui.go("changes", repo=repo, path=row["path"], target="newest")
    downloads(repo, scan)
    st.caption(
        '"Orphaned" means the registry deleted the skill. Freshness is as of the registry snapshot.'
    )


MISSED_FIX_COLUMN = st.column_config.TextColumn(
    "Missed fix",
    help="Only for copies behind their registry: a missed release whose commit says it is a "
    "fix (and touched fewer than 20 skills), where the copy still has a line the fix took "
    "out. Empty otherwise. Select the row to see the lines. Not the same as Missed risky, "
    "which is a missed release that added a command, network call or script.",
)


def fix_detail(result: fixes.FixResult | None) -> None:
    """The missed fixes of the selected copy whose old text it still has."""
    if result is None or not result.missed_fixes:
        return
    for hit in result.hits:
        st.markdown(f"**Missed fix: v{hit.version_seq}**, released {hit.date}")
        if hit.subject:
            st.caption(f"Commit: {hit.subject}")
        if hit.old_lines_found:
            st.caption("Taken out by the fix, still in this copy")
            st.code("\n".join(f"- {line}" for line in hit.old_lines_found), language="diff")
        if hit.new_lines_missing:
            st.caption("Put in by the fix, missing from this copy")
            st.code("\n".join(f"+ {line}" for line in hit.new_lines_missing), language="diff")
    applied = sorted(set(result.missed_fixes) - {h.version_seq for h in result.hits})
    if applied:
        versions = ", ".join(f"v{v}" for v in applied)
        st.caption(
            f"Also missed {versions}, marked as a fix, but this copy's text already has the "
            "change or the fix changed no comparable line."
        )


def downloads(repo: str, scan: pd.DataFrame) -> None:
    snap = q.snapshot_date()
    name = repo.replace("/", "_")
    cols = st.columns([1, 1, 1, 3])
    cols[0].download_button(
        "Report · Markdown",
        report.to_markdown(repo, snap, scan),
        f"{name}_skills.md",
        "text/markdown",
    )
    cols[1].download_button(
        "Report · JSON", report.to_json(repo, snap, scan), f"{name}_skills.json", "application/json"
    )
    cols[2].download_button(
        "Report · SARIF",
        report.to_sarif(repo, snap, scan),
        f"{name}_skills.sarif",
        "application/json",
    )
    cols[3].caption("Made in the app from the rows above; nothing is uploaded.")


def outside(repo: str) -> None:
    in_dataset = q.repo_in_dataset(repo)
    if in_dataset:
        st.info(f"{repo} is in the dataset, and no copied skills were found in it.")
    else:
        st.markdown(f"**{ui.esc(repo)}** is not in the dataset.")
    key = f"live_{repo}"
    if key not in st.session_state:
        st.caption(
            "Scanning downloads this one repo: a blobless clone (commits and file lists), then the "
            "contents of its SKILL.md files only. It is deleted after the scan. Nothing else is fetched. "
            "Matches are exact or same-text-after-cleanup; near matches are not built yet."
        )
        if st.button("Download and scan this repo", type="primary"):
            from explorer import live_scan

            with st.spinner(f"Cloning {repo} and matching its SKILL.md files…"):
                try:
                    st.session_state[key] = live_scan.scan(repo)
                except live_scan.ScanError as error:
                    st.error(f"Scan failed: {error}")
                    return
                except Exception as error:  # noqa: BLE001 - show any git or timeout failure
                    st.error(f"Scan failed: {error}")
                    return
            st.rerun()
        return
    result = st.session_state[key]
    skills = result.skills.copy()
    fix_results = fixes.add_column(skills, getattr(result, "texts", {}) or {})
    matched = skills[skills["match"] != "none"]
    cols = st.columns(4)
    with cols[0]:
        ui.stat("SKILL.md files", len(skills), f"at {result.head[:8]}")
    with cols[1]:
        ui.stat("Matched to stored data", len(matched))
    with cols[2]:
        ui.stat(
            "Behind the registry",
            int((skills["copy_state"] == "behind").sum()),
            "as of the snapshot",
            colour="var(--stale)",
        )
    with cols[3]:
        ui.stat(
            "Ever took a registry update",
            int((skills["synced_revisions"] > 1).sum()),
            "revisions matching a registry version",
        )
    table = skills[
        [
            "path",
            "match",
            "lineage_id",
            "held_seq",
            "latest_seq",
            "versions_behind",
            "first_missed_release",
            "copy_state",
            "missed_fix",
            "first_date",
            "revisions",
            "synced_revisions",
            "node_id",
        ]
    ]
    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="live_table",
        column_config={
            "lineage_id": "Copy of",
            "held_seq": "Holds v",
            "latest_seq": "Latest v",
            "versions_behind": "Behind",
            "first_missed_release": "First missed release",
            "copy_state": "State",
            "missed_fix": MISSED_FIX_COLUMN,
            "first_date": "First commit",
            "revisions": "Revisions",
            "synced_revisions": "Revisions = a registry version",
            "node_id": None,
        },
    )
    row = ui.selected_row(event, table)
    if row:
        fix_detail(fix_results.get(row["path"]))
    if row and row["node_id"]:
        if st.button("← Trace back from the matched text", type="primary"):
            ui.go("trace", node=row["node_id"])
    if st.button("Scan again"):
        del st.session_state[key]
        st.rerun()
    st.caption(
        "Live-scan rows join their family at the matched text, so Trace back works as for dataset copies. "
        "Folder and script comparison needs the copy's folder files, which are not downloaded."
    )
