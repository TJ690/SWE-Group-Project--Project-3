"""Screen 2: trace back, copy → … → original registry."""

from __future__ import annotations

import pandas as pd
import streamlit as st

from explorer import queries as q
from explorer import ui


def render() -> None:
    node_id = ui.param("node")
    repo, path = ui.param("repo"), ui.param("path")
    copy = None
    if repo and path:
        copy = q.copy(repo, path)
        if copy is None:
            st.warning("This file is not a known copy.")
            return
        node_id = f"text:{copy['file_sha']}"
    if not node_id:
        start_picker()
        return
    chain = q.trace_back(node_id)
    if not chain:
        st.warning("This node is not in any family.")
        return
    top(chain, copy)
    show_weak = st.toggle(
        "Show links under 0.5",
        value=False,
        help="Copy-of-copy links are the closest earlier text by MinHash. Below 0.5 they are guesses.",
    )
    draw_chain(chain, show_weak)


def start_picker() -> None:
    st.markdown("Start from a copy file or a registry skill.")
    with st.form("trace_start", border=False):
        cols = st.columns([3, 4, 1])
        repo = cols[0].text_input("Repo", placeholder="owner/repo")
        path = cols[1].text_input("Path to SKILL.md", placeholder="skills/x/SKILL.md")
        if cols[2].form_submit_button("Trace", type="primary"):
            ui.go("trace", repo=repo.strip(), path=path.strip())
    st.caption("Or search a skill on the Search screen and choose ← Trace back.")


def top(chain: list[dict], copy: dict | None) -> None:
    start, root = chain[0], chain[-1]
    hops = sum(
        1
        for a, b in zip(chain, chain[1:])
        if a["node_kind"] == "registry"
        and b["node_kind"] == "registry"
        and a["node_id"].rpartition("#")[0] != b["node_id"].rpartition("#")[0]
    )
    copy_steps = sum(1 for r in chain if r["node_kind"] == "copy")
    if copy:
        st.markdown(
            f"**{ui.esc(copy['repo'])}** · <span class='mono'>{ui.esc(copy['path'])}</span> "
            f"{ui.state_pill(copy.get('copy_state'))}",
            unsafe_allow_html=True,
        )
    else:
        st.markdown(f"**{ui.esc(q.node_title(start))}**")
    cols = st.columns(4)
    with cols[0]:
        ui.stat("Original registry", q.node_title(root).split(" · ")[0], q.node_title(root))
    with cols[1]:
        ui.stat("Copy-of-copy steps", copy_steps)
    with cols[2]:
        ui.stat("Registry re-host hops", hops)
    with cols[3]:
        weakest = min(
            (
                r["parent_similarity"]
                for r in chain
                if r["parent_similarity"] == r["parent_similarity"]
                and r["parent_similarity"] is not None
            ),
            default=None,
        )
        ui.stat(
            "Weakest link",
            "—" if weakest is None else f"{weakest:.2f}",
            "below 0.5 is a guess" if weakest is not None and weakest < 0.5 else "",
        )
    if copy:
        cols = st.columns(4)
        if cols[0].button("What this copy changed", type="primary"):
            ui.go("changes", repo=copy["repo"], path=copy["path"])
        if cols[1].button("Follow forward from the origin"):
            ui.go("forward", lineage=root["node_id"].rpartition("#")[0])


def _edge(child: dict, parent: dict) -> tuple[str, str]:
    """(css class, label) for the link from child up to parent."""
    sim = child["parent_similarity"]
    if child["node_kind"] == "registry":
        if child["node_id"].rpartition("#")[0] == parent["node_id"].rpartition("#")[0]:
            return "solid", "next version of the same registry skill"
        link = child.get("rehost_link")
        return "solid", f"re-hosted by another registry ({link or 'link'})"
    if sim is None or pd.isna(sim):
        return "solid", "copied"
    kind = "solid" if sim >= 0.8 else ("dashed" if sim >= 0.5 else "dotted")
    word = {"solid": "near copy", "dashed": "partial copy", "dotted": "weak guess"}[kind]
    return kind, f"{word} · similarity {sim:.2f}"


def draw_chain(chain: list[dict], show_weak: bool) -> None:
    hidden = 0
    for i, record in enumerate(chain):
        parent = chain[i + 1] if i + 1 < len(chain) else None
        weak = (
            parent is not None
            and record["node_kind"] == "copy"
            and record["parent_similarity"] is not None
            and not pd.isna(record["parent_similarity"])
            and record["parent_similarity"] < 0.5
        )
        if weak and not show_weak and i > 0:
            hidden += 1
            continue
        if hidden:
            st.markdown(
                f'<div class="edge dotted">{hidden} step(s) through weak links hidden</div>',
                unsafe_allow_html=True,
            )
            hidden = 0
        node_card(record, i, len(chain))
        if parent is not None:
            kind, label = _edge(record, parent)
            st.markdown(f'<div class="edge {kind}">↑ {ui.esc(label)}</div>', unsafe_allow_html=True)
    if hidden:
        st.markdown(
            f'<div class="edge dotted">{hidden} step(s) through weak links hidden</div>',
            unsafe_allow_html=True,
        )


def node_card(record: dict, index: int, total: int) -> None:
    kind = "registry version" if record["node_kind"] == "registry" else "copied text"
    if index == total - 1:
        kind = "original registry version"
    date = record["first_date"]
    date = "" if date is None or pd.isna(date) else str(date)
    small = f"generation {record['generation']} · {kind}" + (
        f" · first seen {date}" if date else ""
    )
    holding = q.copies_holding(record)
    what = (
        "copy files hold this version"
        if record["node_kind"] == "registry"
        else "copy files have this text"
    )
    family_id = record.get("family_id") or q.family_of(record["node_id"])
    split = q.spread(family_id, record["node_id"])
    below = f"{split.own:,} texts below it" + (
        f" (+ {split.via_later:,} via later versions)" if split.via_later else ""
    )
    body = f"{holding:,} {what} · {below}"
    with st.container(border=True):
        cols = st.columns([6, 1.4, 1.2])
        cols[0].markdown(
            f'<div class="small">{ui.esc(small)}</div><div class="title">{ui.esc(q.node_title(record))}</div>'
            f'<div class="small">{ui.esc(body)}</div>',
            unsafe_allow_html=True,
        )
        if cols[1].button("Follow forward", key=f"ff_{index}"):
            if record["node_kind"] == "registry":
                lineage_id = record["node_id"].rpartition("#")[0]
                ui.go("forward", lineage=lineage_id, path=record["node_id"])
            ui.go("forward", lineage=record["family_id"], path=_path_to(record["node_id"]))
        if record["node_kind"] == "copy" and cols[2].button("Files", key=f"files_{index}"):
            st.session_state[f"show_files_{index}"] = not st.session_state.get(
                f"show_files_{index}", False
            )
        if st.session_state.get(f"show_files_{index}"):
            st.dataframe(q.node_files(record), hide_index=True, width="stretch")


def _path_to(node_id: str) -> str:
    """Comma list of node ids from the family root down to this node."""
    return ",".join(r["node_id"] for r in reversed(q.trace_back(node_id)))
