"""Screen 1: home and search."""

from __future__ import annotations

import streamlit as st

from explorer import queries as q
from explorer import ui

EXAMPLES = [
    (
        "Registry skill",
        "anthropics/skills · skill-creator",
        "Follow forward →",
        ("forward", {"lineage": "anthropics/skills::skills/skill-creator"}),
    ),
    (
        "Re-hosted 4 hops from the original",
        "Peiiii/nextclaw · skill-creator",
        "← Trace back",
        (
            "trace",
            {
                "node": "Peiiii/nextclaw::packages/nextclaw-core/src/features/agent/shared/skills/skill-creator#1"
            },
        ),
    ),
    (
        "A copy that changed a lot",
        "519lab/thoth-agent · comfyui",
        "Changes",
        ("changes", {"repo": "519lab/thoth-agent", "path": "skills/creative/comfyui/SKILL.md"}),
    ),
    (
        "Repository with 30 copies",
        "OfirGavish/NinjaClaw-Nano",
        "Scan",
        ("scan", {"repo": "OfirGavish/NinjaClaw-Nano"}),
    ),
]


def render() -> None:
    query = ui.param("q", "")
    with st.form("search", border=False):
        cols = st.columns([6, 1])
        text = cols[0].text_input(
            "Search",
            value=query,
            label_visibility="collapsed",
            placeholder="Skill name, owner/repo, github.com URL or lineage id",
        )
        if cols[1].form_submit_button("Search", type="primary", width="stretch"):
            ui.go("search", q=text.strip())
    if query:
        results(query)
    else:
        home()


def home() -> None:
    stats = q.home_stats()
    cols = st.columns(4)
    for col, (small, title, button, (view, params)) in zip(cols, EXAMPLES):
        with col:
            ui.card(ui.esc(title), small=ui.esc(small))
            if st.button(button, key=f"ex_{title}", width="stretch"):
                ui.go(view, **params)
    cols = st.columns(4)
    with cols[0]:
        ui.stat("Distinct SKILL.md texts", f"{stats['texts']:,}")
    with cols[1]:
        ui.stat(
            "Registries (source / copier)",
            f"{stats['source_registries']:,} / {stats['copier_registries']:,}",
        )
    with cols[2]:
        ui.stat(
            "Copy files found",
            f"{stats['copy_files']:,}",
            f"in {stats['copy_repos']:,} repos · {stats['online_files']:,} in repos still online",
        )
    with cols[3]:
        ui.stat("Registry skill lineages", f"{stats['lineages']:,}")
    st.markdown("**Copy freshness across the data** (copies in repos still online)")
    ui.state_bar(stats["states"])
    st.markdown("**Families by kind**")
    st.dataframe(
        stats["family_kinds"],
        hide_index=True,
        width="stretch",
        column_config={
            "family_kind": "Kind",
            "families": st.column_config.NumberColumn("Families", format="%d"),
            "texts": st.column_config.NumberColumn("Texts", format="%d"),
            "max_depth": "Max depth",
        },
    )
    st.caption(
        "source: started in a registry · copier_seen: held by a copier registry, source unknown · "
        "no_source: no registry or copier explains it (older data: independent, singleton)"
    )


def results(query: str) -> None:
    found = q.search(query)
    if found.kind == "repo":
        st.markdown(f"**{ui.esc(found.repo)}**")
        cols = st.columns(3)
        if cols[0].button("Scan this repo for copies", type="primary"):
            ui.go("scan", repo=found.repo)
        if found.repo_has_copies:
            cols[1].caption("This repo is in the dataset and holds copies.")
        if found.lineages.empty:
            st.caption("It is not one of the registries. Its skills are listed only by a scan.")
            return
        st.markdown("Registry skills in this repo")
    if found.lineages.empty:
        st.info(
            "No registry skill matches. Try part of a folder name, `owner/repo`, or a lineage id."
        )
        return
    table = found.lineages.assign(
        skill=found.lineages["skill_folder"].str.rsplit("/", n=1).str[-1],
        role=found.lineages["is_original"].map({True: "original", False: "re-host"}).fillna("—"),
    )[
        [
            "skill",
            "repo",
            "role",
            "chain_length",
            "version_count",
            "copy_files",
            "copy_repos",
            "online_files",
            "first_date",
            "last_date",
            "lineage_id",
        ]
    ]
    st.caption(
        f"{len(table)} registry skills, most copied first. Pick one. Counts are direct copies; "
        "the next screen can add copies of re-hosts."
    )
    event = st.dataframe(
        table,
        hide_index=True,
        width="stretch",
        on_select="rerun",
        selection_mode="single-row",
        column_config={
            "chain_length": "Re-host hops",
            "version_count": "Versions",
            "copy_files": st.column_config.NumberColumn(
                "Copy files (all found)",
                help="Every direct copy file found, also ones in repos or folders since deleted",
            ),
            "copy_repos": "Copy repos",
            "online_files": st.column_config.NumberColumn(
                "In repos still online",
                help="Repo still exists and its history was read; the next screen counts these",
            ),
            "lineage_id": None,
        },
        key="search_table",
    )
    row = ui.selected_row(event, table)
    if row:
        cols = st.columns(4)
        if cols[0].button("Follow forward →", type="primary"):
            ui.go("forward", lineage=row["lineage_id"])
        if cols[1].button("← Trace back"):
            seq = q.latest_seq(row["lineage_id"]) or 1
            ui.go("trace", node=f"{row['lineage_id']}#{seq}")
