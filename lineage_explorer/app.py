"""Skill Lineage Explorer: trace a skill back to its registry, follow a registry skill forward
to its copies, see what a copy changed, and scan a repo for copied skills.

Run from this folder:  ../.venv/bin/streamlit run app.py
"""

from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "src"))

import streamlit as st  # noqa: E402
from explorer import data, ui  # noqa: E402
from explorer import queries as q  # noqa: E402
from explorer.pages import about, changes, forward, scan, search, trace  # noqa: E402

PAGES = {
    "search": search.render,
    "trace": trace.render,
    "forward": forward.render,
    "changes": changes.render,
    "scan": scan.render,
    "about": about.render,
}

st.set_page_config(page_title="Skill Lineage Explorer", page_icon="🌳", layout="wide")
ui.inject_css()

missing = data.missing_tables()
if "family_tree" in missing or "copy_files" in missing:
    st.error(
        "The skill_genealogy tables are missing from src/data/skill_genealogy/. "
        "Build them with the genealogy runbook first."
    )
    st.stop()

view = ui.param("view", "search")
if view not in PAGES:
    view = "search"
ui.scroll_to_top_on_new_view()
ui.header(view, q.snapshot_date())
PAGES[view]()
