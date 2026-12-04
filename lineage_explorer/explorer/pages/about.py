"""About the data: sources, the download rule and the limits every number carries."""

from __future__ import annotations

import streamlit as st

from explorer import data
from explorer import queries as q


def render() -> None:
    snap = q.snapshot_date()
    st.markdown(f"""
**Snapshot.** Every number comes from the skill_genealogy stage tables built on the registry snapshot
(newest registry version {snap}). Freshness means "as of the registry snapshot": a registry release after it
is not seen.

**Download rule.** The app reads only data already on disk. It makes no GitHub API calls and never re-fetches
registries. The one download is a repo you ask Scan to check, cloned without file contents (only its
`SKILL.md` files are fetched) and deleted afterwards.

**Limits.**
- Origin is the earliest selected registry that held the text, not proof of who wrote it.
- A copy's first link (copy of a registry version) is strong: median similarity 1.0. Copy-of-copy links are
  the closest earlier text by MinHash; below 0.5 they are guesses and are hidden by default.
- 24% of copies have no downloaded history; their current text comes from the dataset snapshot.
- Reference, config and asset files are compared by blob id and size only. Script line diffs need both texts
  stored (at least 96.6% of origin-modified script pairs).
- Skill checks are pattern matches, not security verdicts.
- Live scans match exact text and text after cleanup only; MinHash near matches need an index not built yet.
""")
    missing = data.missing_tables()
    st.markdown("**Tables read**")
    st.dataframe(
        [
            {"table": name, "file": str(path.relative_to(data.REPO_ROOT)), "present": path.exists()}
            for name, path in data.TABLES.items()
        ],
        hide_index=True,
        width="stretch",
    )
    if missing:
        st.warning("Missing: " + ", ".join(missing))
