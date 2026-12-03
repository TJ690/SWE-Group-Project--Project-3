"""Screen 3c: what a copy changed, compared with a registry version.

SKILL.md and folder numbers come from stage 9 tables. Line diffs of SKILL.md
and of scripts are worked out here from the stored blob texts.
"""

from __future__ import annotations

import json
from dataclasses import asdict

import pandas as pd
import streamlit as st

from explorer import checks, diffs, ui
from explorer import queries as q
from explorer.data import text_by_sha

TARGETS = {
    "origin": "the version it started from",
    "newest": "the newest registry version",
    "at_date": "the registry version current when this copy version was made",
    "prev": "this copy's previous version",
}


def render() -> None:
    repo, path = ui.param("repo"), ui.param("path")
    if not (repo and path):
        pick()
        return
    copy = q.copy(repo, path)
    if copy is None:
        st.warning("This file is not a known copy.")
        return
    lineage_id = copy["lineage_id"]
    versions = q.folder_versions(repo, path)
    copy_versions = q.copy_versions(repo, path)

    st.markdown(
        f"#### {ui.esc(repo)} · {ui.esc(path.rsplit('/', 2)[-2] if '/' in path else path)}",
    )
    st.markdown(
        f'<div class="small mono">{ui.esc(path)}</div><div class="small">copy of '
        f"<b>{ui.esc(lineage_id)}</b> · matched by {ui.esc(copy['link'])}</div>",
        unsafe_allow_html=True,
    )
    st.markdown(freshness_sentence(copy), unsafe_allow_html=True)

    cols = st.columns([2, 2, 3])
    target = cols[0].selectbox(
        "Compare with",
        list(TARGETS),
        format_func=TARGETS.get,
        index=list(TARGETS).index(ui.param("target", "origin")),
    )
    version = None
    if versions:
        default = int(ui.param("version", versions[-1]))
        version = cols[1].selectbox(
            "Copy version",
            versions,
            index=versions.index(default) if default in versions else len(versions) - 1,
            format_func=lambda v: f"version {v}" + (" (newest)" if v == versions[-1] else ""),
        )
    with cols[2]:
        b1, b2 = st.columns(2)
        if b1.button("← Trace back"):
            ui.go("trace", repo=repo, path=path)
        if b2.button("Follow forward the origin"):
            ui.go("forward", lineage=lineage_id)

    origin_text, copy_text, target_label = _texts(copy, copy_versions, target, version)
    summary = q.folder_summary(repo, path, version, target) if version is not None else None
    folder = (
        q.folder_changes(repo, path, version, target) if version is not None else pd.DataFrame()
    )
    licence = q.licence_dropped(repo, path, version, target) if version is not None else False
    text_diff = (
        diffs.body_diff(origin_text, copy_text)
        if (origin_text is not None and copy_text is not None)
        else None
    )
    tools = checks.tools_change(origin_text, copy_text)

    metric_row(text_diff, tools, summary, origin_text, copy_text)
    st.caption(f"Compared with {target_label}.")
    if text_diff is not None and text_diff.added == 0 and text_diff.removed == 0:
        st.info(
            f"The SKILL.md body is the same as {target_label}. Any differences are in the "
            "front matter or in the other files of the folder (below)."
        )
    left, right = st.columns(2, gap="large")
    with left:
        skill_md_block(copy, text_diff, target)
    with right:
        tools_block(tools, copy_text)
    scripts_block(folder)
    checks_block(copy, origin_text, copy_text, summary, licence, path)


def freshness_sentence(copy: dict) -> str:
    """One line saying what 'versions behind' and 'days stale' mean for this copy."""
    state = copy.get("copy_state")
    held, latest = copy.get("held_seq"), copy.get("latest_seq")
    behind, days = copy.get("skill_md_versions_behind"), copy.get("days_stale")
    missed = copy.get("first_missed_release")
    parts = [ui.state_pill(state)]
    if pd.notna(held) and pd.notna(latest):
        parts.append(f"holds registry v{int(held)} of v{int(latest)}")
    if pd.notna(behind) and behind:
        parts.append(
            f"<b>{int(behind)} versions behind</b> (newer registry versions it did not take)"
        )
    if pd.notna(days) and pd.notna(missed):
        parts.append(
            f"<b>{int(days)} days stale</b> (since the first missed release on {str(missed)[:10]}, "
            "counted to the snapshot or the date the copy was captured)"
        )
    if state == "orphaned":
        parts.append("the registry has since deleted this skill")
    return '<div class="small">' + " · ".join(parts) + "</div>"


def pick() -> None:
    with st.form("changes_pick", border=False):
        cols = st.columns([3, 4, 1])
        repo = cols[0].text_input("Repo", placeholder="owner/repo")
        path = cols[1].text_input("Path to SKILL.md")
        if cols[2].form_submit_button("Open", type="primary"):
            ui.go("changes", repo=repo.strip(), path=path.strip())


def _texts(copy: dict, copy_versions: pd.DataFrame, target: str, version: int | None):
    """(registry-side text, copy text, label) for the chosen target and copy version."""
    lineage_id = copy["lineage_id"]
    row = None
    if version is not None and not copy_versions.empty:
        match = copy_versions[copy_versions["version_seq"] == version]
        row = None if match.empty else match.iloc[0].to_dict()
    copy_blob = (row or {}).get("blob") or copy.get("current_blob") or copy["file_sha"]
    if target == "origin":
        seq = copy["origin_seq"]
        blob, label = q.registry_blob(lineage_id, seq), f"registry v{ui.fmt_int(seq)} (origin)"
    elif target == "newest":
        seq = q.latest_seq(lineage_id)
        blob, label = q.registry_blob(lineage_id, seq), f"registry v{ui.fmt_int(seq)} (newest)"
    elif target == "at_date":
        seq = (row or {}).get("at_date_seq")
        blob, label = (
            q.registry_blob(lineage_id, seq),
            f"registry v{ui.fmt_int(seq)} (current at the copy's date)",
        )
    else:
        prev = copy_versions[copy_versions["version_seq"] < (version or 0)].tail(1)
        blob = None if prev.empty else prev.iloc[0]["blob"]
        label = "the copy's previous version" if blob else "no previous copy version"
    return text_by_sha(blob), text_by_sha(copy_blob), label


def metric_row(text_diff, tools, summary, origin_text, copy_text) -> None:
    cols = st.columns(4)
    with cols[0]:
        if text_diff:
            kept = text_diff.kept / text_diff.old_lines if text_diff.old_lines else 0
            ui.stat(
                "SKILL.md text",
                f"+{text_diff.added} / −{text_diff.removed} lines",
                f"{kept:.0%} of registry lines kept",
            )
        else:
            ui.stat("SKILL.md text", "—", "one side's text is not stored")
    with cols[1]:
        changed = tools["added"] or tools["removed"]
        ui.stat(
            "Permissions (allowed-tools)",
            "changed" if changed else "unchanged",
            ("+" + ", ".join(tools["added"]) if tools["added"] else "")
            + (" −" + ", ".join(tools["removed"]) if tools["removed"] else ""),
            colour="var(--stale)" if tools["widened"] else None,
        )
    with cols[2]:
        if summary:
            ui.stat(
                "Folder",
                f"{summary['files_added']} added · {summary['files_modified']} modified",
                f"{summary['scripts_added']} scripts added, {summary['scripts_modified']} modified · "
                f"{summary['files_removed']} removed",
            )
        else:
            ui.stat("Folder", "—", "no folder comparison")
    with cols[3]:
        risky = summary["new_risky_scripts"] if summary else None
        ui.stat(
            "Scripts with new risk",
            ui.fmt_int(risky),
            "flags the registry side did not have",
            colour="var(--risk)" if risky else None,
        )


def _as_list(value) -> list:
    """Stored list columns arrive as numpy arrays or None."""
    return [] if value is None else list(value)


def skill_md_block(copy: dict, text_diff, target: str) -> None:
    st.markdown("**SKILL.md**")
    change = copy.get("changes")
    if change and target == "origin":
        heads = _as_list(change.get("headings_added"))
        cmds = _as_list(change.get("commands_added"))
        nets = _as_list(change.get("network_refs_added"))
        st.markdown(
            f'<div class="small">{change["state"]} · {len(cmds)} commands added · '
            f"{len(_as_list(change.get('scripts_mentioned_added')))} script mentions added · "
            f"{len(nets)} network references added · {len(heads)} headings added</div>",
            unsafe_allow_html=True,
        )
        fm = [
            f"{k.removeprefix('fm_keys_')}: {', '.join(_as_list(change.get(k)))}"
            for k in ("fm_keys_added", "fm_keys_removed", "fm_keys_changed")
            if _as_list(change.get(k))
        ]
        if fm:
            st.markdown(
                '<div class="small">front matter — ' + ui.esc(" · ".join(fm)) + "</div>",
                unsafe_allow_html=True,
            )
        if nets:
            st.markdown(
                '<div class="mono small">'
                + "<br>".join(ui.esc(n) for n in nets[:4])
                + (f"<br>… {len(nets) - 4} more" if len(nets) > 4 else "")
                + "</div>",
                unsafe_allow_html=True,
            )
    if text_diff is None:
        st.caption("Line diff needs both texts; one is not stored.")
        return
    if st.toggle("Show line diff", key="md_diff"):
        st.caption(
            "Body lines after normalising, as stage 9 counts them: front matter and blank lines left out."
        )
        st.markdown(diffs.diff_html(text_diff.pairs), unsafe_allow_html=True)


def tools_block(tools: dict, copy_text) -> None:
    st.markdown("**Permissions and tools**")
    if copy_text is None:
        st.caption("Copy text not stored.")
        return
    table = pd.DataFrame(
        [
            ("Registry", ", ".join(tools["origin"]) or "none"),
            ("Copy", ", ".join(tools["copy"]) or "none"),
        ],
        columns=["side", "allowed-tools"],
    )
    st.dataframe(table, hide_index=True, width="stretch")
    pills = [ui.pill(f"{t} added", "r" if t in tools["widened"] else "a") for t in tools["added"]]
    pills += [ui.pill(f"{t} removed", "g") for t in tools["removed"]]
    st.markdown(" ".join(pills) or ui.pill("no change", "g"), unsafe_allow_html=True)
    st.caption(
        "Lists are split the same way on both sides (commas, spaces, YAML lists), so a format "
        "change alone is not a tool change. Dropping a tool narrows what the skill may do (green); "
        "adding Bash, Write, Edit or web tools widens it (red)."
    )


def scripts_block(folder: pd.DataFrame) -> None:
    st.markdown("**Files in the skill folder**")
    if folder.empty:
        st.caption("No folder differences recorded for this comparison.")
        return
    scripts = folder[folder["category"] == "script"].copy()
    other = folder[folder["category"] != "script"]
    scripts["flags_now"] = scripts["risk_flags"].map(
        lambda f: checks.script_flags_note(list(f) if f is not None else [])
    )
    scripts["new_flags"] = scripts["new_risk_flags"].map(
        lambda f: checks.script_flags_note(list(f) if f is not None else [])
    )
    table = scripts[
        ["file_path", "result", "size_change", "flags_now", "new_flags", "old_sha", "new_sha"]
    ]
    st.caption(
        f"{len(scripts)} scripts and {len(other)} other files differ. Pick a script to diff it."
    )
    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="scripts",
        column_config={
            "file_path": "Script",
            "result": "Change",
            "size_change": st.column_config.NumberColumn("Net size (B)", format="%+d"),
            "flags_now": "Risk flags now",
            "new_flags": "New vs registry",
            "old_sha": None,
            "new_sha": None,
        },
    )
    row = ui.selected_row(event, table)
    if row:
        script_diff_block(row)
    with st.expander(f"Other files ({len(other)}): compared by blob id and size only"):
        st.dataframe(
            other[["file_path", "result", "category", "size_change"]],
            hide_index=True,
            width="stretch",
        )


def script_diff_block(row: dict) -> None:
    result = diffs.script_diff(row["old_sha"] or None, row["new_sha"] or None)
    st.markdown(
        f"**<span class='mono'>{ui.esc(row['file_path'])}</span>** · "
        f"<span class='mono small'>{ui.esc((row['old_sha'] or '—')[:8])} → {ui.esc((row['new_sha'] or '—')[:8])}</span>",
        unsafe_allow_html=True,
    )
    if result.diff is None:
        missing = [
            s
            for s, ok in (("registry side", result.old_stored), ("copy side", result.new_stored))
            if not ok
        ]
        st.info(
            f"Text not stored for the {' and '.join(missing)}; only blob ids and size are known."
        )
        return
    d = result.diff
    cols = st.columns(4)
    with cols[0]:
        ui.stat("Lines", f"{d.old_lines} → {d.new_lines}")
    with cols[1]:
        ui.stat("Changed", f"+{d.added} / −{d.removed}", f"{d.kept} lines kept")
    with cols[2]:
        ui.stat("Net size", f"{d.net_bytes:+,} B")
    with cols[3]:
        ui.stat(
            "New risk flags",
            checks.script_flags_note(result.new_risk),
            colour="var(--risk)" if result.new_risk else None,
        )
    st.markdown(diffs.diff_html(d.pairs), unsafe_allow_html=True)


def checks_block(copy, origin_text, copy_text, summary, licence, path) -> None:
    folder_name = path.rsplit("/", 2)[-2] if path.count("/") >= 1 else None
    rows = checks.text_checks(origin_text, copy_text, folder_name) + checks.folder_checks(
        summary, licence, copy
    )
    st.markdown("**Skill checks** · registry side → this copy")
    html_rows = "".join(
        f"<tr><td>{ui.esc(c.name)}</td><td>{ui.esc(c.origin)}</td><td>{ui.esc(c.copy)}</td>"
        f"<td>{ui.pill('introduced by copier' if c.result == 'introduced' else c.result, ui.RESULT_PILLS[c.result])}</td>"
        f"<td class='small'>{ui.esc(c.note)}</td></tr>"
        for c in rows
    )
    st.markdown(
        "<table style='width:100%'><tr><th>Check</th><th>Registry</th><th>Copy</th><th>Result</th><th>Note</th></tr>"
        f"{html_rows}</table>",
        unsafe_allow_html=True,
    )
    st.caption(
        "Each check runs on both sides, so a finding is marked inherited (the registry has it too) or "
        "introduced by the copier. Findings are pattern matches, not security verdicts."
    )
    data = [asdict(c) for c in rows]
    md = "| Check | Registry | Copy | Result |\n|---|---|---|---|\n" + "\n".join(
        f"| {c.name} | {c.origin} | {c.copy} | {c.result} |" for c in rows
    )
    cols = st.columns(4)
    name = f"{copy['repo'].replace('/', '_')}_{folder_name or 'skill'}_checks"
    cols[0].download_button("Checks · Markdown", md, f"{name}.md", "text/markdown")
    cols[1].download_button(
        "Checks · JSON", json.dumps(data, indent=2), f"{name}.json", "application/json"
    )
