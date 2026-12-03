"""Screen 3 and 3b: follow forward, registry → copies → copies of copies.

A node can have hundreds of children, so the picker never lists them all at once:
the top 5 by descendants are pinned, the rest sit in similarity buckets, and an
open bucket is a searchable, sorted, paged table. Picking a row moves one level
down; the breadcrumb goes back up.
"""

from __future__ import annotations

import pandas as pd
import streamlit as st

from explorer import queries as q
from explorer import ui

PAGE = 50


def render() -> None:
    lineage_id = ui.param("lineage")
    path = [p for p in (ui.param("path") or "").split(",") if p]
    if not lineage_id and not path:
        st.info("Pick a registry skill on the Search screen first.")
        if st.button("Go to Search"):
            ui.go("search")
        return
    info = q.lineage(lineage_id) if lineage_id else None
    if info:
        lineage_header(info)
    if not path:
        if not info:
            st.warning("Unknown lineage.")
            return
        pick_version(
            lineage_id, bool(st.session_state.get(f"whole_{lineage_id}")), stale_days()
        )
        return
    family_id = q.family_of(path[0])
    if family_id is None:
        st.warning("This node is not in the family tree.")
        return
    breadcrumb(lineage_id, path, family_id)
    current = q.node(path[-1])
    left, right = st.columns([2, 3], gap="large")
    with left:
        node_panel(current, lineage_id, path)
    with right:
        child_picker(family_id, current, lineage_id, path)
    spread_panel(family_id, current, lineage_id, path)
    copy_files_table(current)


def stale_days() -> int:
    """The stale cutoff picked in the header; 30 days is the pipeline's rule."""
    return int(st.session_state.get("stale_days") or 30)


# --------------------------------------------------------------------------- header


def lineage_header(info: dict) -> None:
    lineage_id = info["lineage_id"]
    repo, folder = lineage_id.split("::", 1)
    original = bool(info.get("is_original"))
    role = (
        "original registry skill"
        if original
        else (f"re-host of {info.get('copied_from_lineage')} ({info.get('rehost_link')})")
    )
    st.markdown(f"#### {ui.esc(repo)} · {ui.esc(folder.rsplit('/', 1)[-1])}")
    st.markdown(
        f'<div class="small">{ui.esc(role)} · {int(info["version_count"])} versions · '
        f"{str(info['first_date'])[:10]} → {str(info['last_date'])[:10]}"
        + (" · " + ui.pill("deleted by registry", "o") if info.get("registry_removed") else "")
        + "</div>",
        unsafe_allow_html=True,
    )
    switches = st.columns([2, 3])
    with switches[0]:
        whole = st.toggle(
            "Add copies of re-hosts (whole family)",
            value=False,
            key=f"whole_{lineage_id}",
        )
    with switches[1]:
        days = (
            st.segmented_control(
                "Stale after",
                q.STALE_DAYS,
                default=30,
                key="stale_days",
                format_func=lambda d: f"{d} days" + (" (pipeline)" if d == 30 else ""),
                help="A copy is stale when it missed a release and the version it holds is "
                "more than this many days older than the registry's newest release. "
                "30 days is the rule in the pipeline and on the slides; 60 and 90 only "
                "change the counts on this screen.",
            )
            or 30
        )
    states = q.state_counts(lineage_id, whole_family=whole, stale_days=days)
    cols = st.columns([1, 1, 1, 3])
    total = int(states["copies"].sum()) if not states.empty else 0
    with cols[0]:
        ui.stat(
            "Copies in repos still online", f"{total:,}", "whole family" if whole else "direct only"
        )
    rehosts = q.rehosts_of(lineage_id)
    with cols[1]:
        ui.stat("Re-hosted by", f"{len(rehosts):,}", "registries, one hop")
    with cols[2]:
        stale = int(states.loc[states["copy_state"] == "stale", "copies"].sum()) if total else 0
        ui.stat("Stale", f"{stale:,}", f"over {days} days", colour="var(--stale)")
    with cols[3]:
        st.markdown("**Copy states** (number of copies in each)")
        ui.state_bar(states, days)
    st.caption(count_trail(q.copy_breakdown(lineage_id), whole, days))


def count_trail(b: dict, whole: bool, days: int = 30) -> str:
    """One line from the Search screen's count to the counts on this one."""
    gone = b["found"] - b["online"]
    line = (
        f"Search columns: {b['found']:,} direct copy files found → "
        f"{b['online']:,} in repos still online "
        f"({gone:,} in deleted repos or folders, or never downloaded)"
    )
    added = b["family_online"] - b["online"]
    if b["rehosts"] and added:
        if whole:
            line += (
                f" · + {added:,} copies of the {b['rehosts']:,} re-hosts that have copies = "
                f"{b['family_online']:,}"
            )
        else:
            line += (
                f" · the switch adds {added:,} copies of {b['rehosts']:,} re-hosts "
                f"({b['family_online']:,} in all)"
            )
    line += (
        f". Stale: missed a release, and the held version is over {days} days older than "
        "the registry's newest release; behind: missed one, but by less"
    )
    return line + "."


def pick_version(lineage_id: str, whole: bool = False, days: int = 30) -> None:
    table = q.versions(lineage_id, days)
    st.markdown(
        "**Versions.** Direct copies in repos still online, by the version they hold. "
        "Pick one to see what was copied from it."
    )
    event = st.dataframe(
        table.drop(columns=["blob"]),
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key="versions_table",
        column_config={
            "version_seq": "Version",
            "body_chars": "Characters",
            "copies_holding": "Direct copies holding it",
            "removed": st.column_config.NumberColumn(
                "Deleted by copier later", help="The copier deleted this SKILL.md after copying."
            ),
            "up_to_date": st.column_config.NumberColumn(
                "Up to date", help="Only the newest version can be up to date."
            ),
            "behind": f"Behind, {days} days or less",
            "stale": f"Stale, over {days} days",
        },
    )
    st.caption(version_note(q.copy_breakdown(lineage_id), table, whole))
    row = ui.selected_row(event, table)
    if row:
        ui.go("forward", lineage=lineage_id, path=f"{lineage_id}#{int(row['version_seq'])}")


def version_note(b: dict, table: pd.DataFrame, whole: bool) -> str:
    """How the versions table adds up to the copy-state bar above it."""
    held = int(table["copies_holding"].sum())
    line = f"Total {held:,} direct copies"
    no_version = b["no_version"]
    if no_version:
        parts = ", ".join(f"{n:,} {state.replace('_', ' ')}" for state, n in no_version.items())
        line += (
            f", plus {sum(no_version.values()):,} that match no single version ({parts}) "
            f"= {b['online']:,}"
        )
    line += (
        ". Each row splits into the next four columns. A copy is up to date only if it holds "
        "the newest version, so older rows are all behind, stale or deleted later."
    )
    added = b["family_online"] - b["online"]
    if whole and added:
        line += (
            f" The switch above is on, so the bar also counts {added:,} copies of re-hosts; they "
            "hold the re-host's own versions and have no row here. Turn it off to compare "
            "the bar with this table."
        )
    return line


def breadcrumb(lineage_id: str | None, path: list[str], family_id: str) -> None:
    frame = q.family_frame(family_id)
    st.markdown(
        '<div class="small">Path from the registry version down</div>', unsafe_allow_html=True
    )
    cols = st.columns(min(len(path) + 1, 8))
    if cols[0].button("Versions", key="bc_root"):
        ui.go("forward", lineage=lineage_id or family_id)
    shown = path[-7:]
    offset = len(path) - len(shown)
    for i, node_id in enumerate(shown, start=1):
        record = (
            frame.loc[node_id].to_dict()
            if node_id in frame.index
            else {"node_id": node_id, "node_kind": "copy", "repo": node_id, "files": 1}
        )
        label = q.node_title(record)
        label = label if len(label) < 34 else label[:32] + "…"
        is_last = offset + i == len(path)
        if cols[i].button(
            ("▸ " if is_last else "") + label, key=f"bc_{i}", disabled=is_last, help=node_id
        ):
            ui.go("forward", lineage=lineage_id, path=",".join(path[: offset + i]))


# --------------------------------------------------------------------------- node


def node_panel(record: dict, lineage_id: str | None, path: list[str]) -> None:
    kind = "registry version" if record["node_kind"] == "registry" else "copied text"
    st.markdown(f"**Selected:** {ui.esc(q.node_title(record))}")
    st.markdown(
        f'<div class="small">{kind} · generation {record["generation"]} · first seen '
        f"{record['first_date'] if pd.notna(record['first_date']) else '—'} · link to parent "
        f"{ui.link_pill(record)}</div>",
        unsafe_allow_html=True,
    )
    registry = record["node_kind"] == "registry"
    split = q.spread(record["family_id"], record["node_id"])
    cols = st.columns(3)
    with cols[0]:
        ui.stat(
            "Files holding this version" if registry else "Files with this text",
            f"{q.copies_holding(record):,}",
            "copy files in other repos",
        )
    with cols[1]:
        ui.stat("Texts one step down", f"{int(record['children']):,}", "children in the tree")
    with cols[2]:
        if split.via_later:
            ui.stat(
                "Texts below, from this version",
                f"{split.own:,}",
                f"+ {split.via_later:,} via later versions",
            )
        else:
            ui.stat("Texts below", f"{split.own:,}", "at any depth")
    if st.button("← Trace back from here", key="tb_here"):
        ui.go("trace", node=record["node_id"])


def spread_panel(family_id: str, record: dict, lineage_id: str | None, path: list[str]) -> None:
    """Where the texts below come from: per branch, or every text with its depth."""
    split = q.spread(family_id, record["node_id"])
    if split.own == 0:
        return
    title = q.node_title(record)
    # A toggle, not an expander: an expander closes again when a view switch reruns the page.
    if not st.toggle(
        f"Show where the {split.own:,} texts below {title} come from",
        key=f"spread_open_{record['node_id']}",
    ):
        return
    with st.container(border=True):
        if split.via_later:
            nxt = q.node_title(q.family_frame(family_id).loc[split.next_id].to_dict())
            st.markdown(
                f"The tree hangs each version under the one before it, so **{nxt}** and "
                f"everything under it ({split.via_later:,} texts) also sit below this version. "
                f"They are left out here: these {split.own:,} texts came from this version itself, "
                "through its copies and re-hosts and their copies."
            )
        view = st.segmented_control(
            "View",
            ["branch", "all"],
            default="branch",
            key=f"spread_view_{record['node_id']}",
            format_func={"branch": "By branch", "all": f"All {split.own:,} texts"}.get,
            label_visibility="collapsed",
        )
        if view == "all":
            table = q.spread_texts(family_id, record["node_id"])
            st.caption(
                "Every text, nearest first. Steps = levels below the selected node. "
                "Pick a row to open it here with its path."
            )
            records = table.to_dict("records")
            shown = table.assign(
                label=[q.node_title(r) for r in records],
                link=[q.link_label(r) for r in records],
                kind=table["node_kind"].map({"registry": "registry version", "copy": "copy text"}),
            )[["label", "kind", "steps", "link", "files", "descendants", "first_date", "path"]]
            config = {"steps": "Steps down", "path": None}
        else:
            table = q.spread_branches(family_id, record["node_id"])
            st.caption(
                f"{len(table):,} children (besides the next version). Texts in branch = the child "
                f"plus everything under it; the column adds up to {split.own:,}. "
                "Pick a row to open that child."
            )
            records = table.to_dict("records")
            shown = table.assign(
                label=[q.node_title(r) for r in records],
                link=[q.link_label(r) for r in records],
                kind=table["node_kind"].map({"registry": "registry version", "copy": "copy text"}),
                path=table["node_id"],
            )[["label", "kind", "link", "texts", "files", "first_date", "path"]]
            config = {"texts": "Texts in branch", "path": None}
        event = st.dataframe(
            shown,
            hide_index=True,
            width="stretch",
            height=320,
            on_select="rerun",
            selection_mode="single-row",
            key=f"spread_{view}_{record['node_id']}",
            column_config={
                "label": "Text (repo)",
                "kind": "Kind",
                "link": "Link to parent",
                "files": "Files",
                "descendants": "Texts below it",
                "first_date": "First seen",
                **config,
            },
        )
        row = ui.selected_row(event, shown)
        if row:
            ui.go("forward", lineage=lineage_id, path=",".join([*path, *row["path"].split(",")]))


def copy_files_table(record: dict) -> None:
    """Full-width table of the copy files on the selected node; pick one to open it."""
    files = q.node_files(record, stale_days=stale_days())
    what = "version" if record["node_kind"] == "registry" else "text"
    st.markdown(
        f"**Copy files on this {what}** ({len(files):,}{'+' if len(files) >= 500 else ''})"
        " · pick a row, then open what it changed or trace it back"
    )
    if files.empty:
        st.caption("None.")
        return
    event = st.dataframe(
        files,
        hide_index=True,
        width="stretch",
        height=300,
        on_select="rerun",
        selection_mode="single-row",
        key=f"files_{record['node_id']}",
        column_config=ui.COPY_COLUMNS,
    )
    row = ui.selected_row(event, files)
    if row:
        st.markdown(
            f"Selected: **{ui.esc(row['repo'])}** · <span class='mono'>{ui.esc(row['path'])}</span>",
            unsafe_allow_html=True,
        )
        c1, c2, _ = st.columns([1, 1, 3])
        if c1.button("What this copy changed →", type="primary", width="stretch"):
            ui.go("changes", repo=row["repo"], path=row["path"])
        if c2.button("← Trace back this copy", width="stretch"):
            ui.go("trace", repo=row["repo"], path=row["path"])


# --------------------------------------------------------------------------- children


def child_picker(family_id: str, record: dict, lineage_id: str | None, path: list[str]) -> None:
    node_id = record["node_id"]
    overview = q.children(family_id, node_id, page_size=0)
    st.markdown(f"**Children: {overview.total:,} texts**")
    if overview.total == 0:
        st.caption("Nothing was copied from this text.")
        return

    def open_child(child_id: str) -> None:
        ui.go("forward", lineage=lineage_id, path=",".join([*path, child_id]))

    if not overview.pinned.empty:
        st.markdown(
            '<div class="small">Most copied onward (top 5 by texts below)</div>',
            unsafe_allow_html=True,
        )
        for child in overview.pinned.to_dict("records"):
            cols = st.columns([5, 1.2, 1])
            cols[0].markdown(
                f"{ui.esc(q.node_title(child))} {ui.link_pill(child)}", unsafe_allow_html=True
            )
            cols[1].markdown(
                f'<div class="small">{int(child["descendants"]):,} below</div>',
                unsafe_allow_html=True,
            )
            if cols[2].button("Open", key=f"pin_{child['node_id']}"):
                open_child(child["node_id"])

    counts = overview.bucket_counts
    options = [b for b in q.BUCKETS if counts[b] > 0]
    key = f"bucket_{node_id}"
    default = next((b for b in ("registry", "strong", "medium", "weak") if counts[b]), None)
    bucket = (
        st.segmented_control(
            "Bucket",
            options,
            default=default,
            key=key,
            format_func=lambda b: f"{q.BUCKETS[b]} · {counts[b]:,}",
            label_visibility="collapsed",
        )
        or default
    )
    if bucket == "weak":
        st.caption("Below 0.5 the parent is a guess: the closest earlier text, not a proven copy.")
    cols = st.columns([3, 2, 1])
    text = cols[0].text_input(
        "Filter by repo", key=f"filter_{node_id}", placeholder="filter by repo"
    )
    sort = cols[1].selectbox(
        "Sort",
        ["descendants", "similarity", "date", "files"],
        key=f"sort_{node_id}",
        format_func={
            "descendants": "Most texts below",
            "similarity": "Most similar",
            "date": "Earliest",
            "files": "Most files",
        }.get,
    )
    pages = max(
        1, -(-q.children(family_id, node_id, bucket, text, sort, 0, PAGE).page_total // PAGE)
    )
    page = (
        cols[2].number_input("Page", 1, pages, 1, key=f"page_{node_id}_{bucket}_{text}_{sort}") - 1
    )
    result = q.children(family_id, node_id, bucket, text, sort, page, PAGE)
    records = result.page.to_dict("records")
    table = result.page.assign(
        label=[q.node_title(r) for r in records], link=[q.link_label(r) for r in records]
    )[["label", "link", "descendants", "children", "files", "first_date", "node_id"]]
    st.caption(
        f"{result.page_total:,} in this bucket · page {page + 1} of {pages} · pick a row to go one level down"
    )
    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        key=f"kids_{node_id}_{bucket}_{page}_{text}_{sort}",
        column_config={
            "label": "Text (repo)",
            "link": "Link to parent",
            "descendants": "Texts below",
            "children": "Children",
            "files": "Files",
            "first_date": "First seen",
            "node_id": None,
        },
    )
    row = ui.selected_row(event, table)
    if row:
        open_child(row["node_id"])
