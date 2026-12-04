"""Shared Streamlit pieces: theme CSS, navigation through the query string, pills and cards."""

from __future__ import annotations

import html

import pandas as pd
import streamlit as st

VIEWS = {
    "search": "Search",
    "trace": "Trace back",
    "forward": "Follow forward",
    "changes": "Changes",
    "scan": "Scan a repo",
    "about": "About the data",
}

STATE_COLOURS = {
    "up_to_date": "var(--ok)",
    "behind": "var(--behind)",
    "diverged": "var(--behind)",
    "stale": "var(--stale)",
    "orphaned": "var(--orphan)",
    "removed": "var(--removed)",
    "unknown": "var(--line)",
    "predates_registry": "var(--line)",
}

# Legend words for the copy-state bar: each count is a number of copies, so "behind 8"
# must not read as "8 versions behind".
STATE_LABELS = {
    "up_to_date": "up to date",
    "behind": "behind, by {days} days or less",
    "stale": "stale, behind by over {days} days",
    "removed": "deleted by the copier later",
    "diverged": "diverged, no single version",
    "predates_registry": "older than the registry",
    "orphaned": "registry deleted the skill",
}

RESULT_PILLS = {
    "pass": "g",
    "warn": "a",
    "inherited": "a",
    "introduced": "k",
    "fail": "r",
    "n/a": "x",
}

CSS = """
<style>
:root{--bg:#f5f6f8;--surface:#ffffff;--sunk:#eceef2;--fg:#1b2230;--muted:#5b6475;--line:#d5d9e1;
--accent:#2a5a9e;--accent-soft:#dde7f5;--ok:#2e8b57;--behind:#d9736a;--stale:#c62f2f;--orphan:#5d7a9e;
--removed:#8a909a;--risk:#9b1c1c}
.block-container{padding-top:2.2rem;max-width:1400px}
h1,h2,h3{letter-spacing:-.01em}
.pill{display:inline-block;padding:0 8px;border-radius:999px;font:500 12px ui-monospace,Menlo,monospace;
white-space:nowrap;border:1px solid currentColor;margin-right:4px}
.g{color:var(--ok)} .a{color:var(--behind)} .r{color:var(--stale)} .o{color:var(--orphan)}
.x{color:var(--removed)} .k{color:var(--risk)} .b{color:var(--accent)}
.card{background:var(--surface);border:1px solid var(--line);border-radius:10px;padding:12px 14px;margin-bottom:6px}
.card .small,.small{color:var(--muted);font-size:13px}
.card .title{font-weight:600;font-size:15px}
.stat{font-size:26px;font-weight:600;font-variant-numeric:tabular-nums;line-height:1.2}
.mono{font-family:ui-monospace,Menlo,monospace;font-size:13px}
.edge{color:var(--muted);font-size:13px;padding:2px 0 6px 18px;border-left:2px solid var(--line);margin-left:14px}
.edge.solid{border-left:2px solid var(--accent)} .edge.dashed{border-left:2px dashed var(--accent)}
.edge.dotted{border-left:2px dotted var(--removed)}
.statebar{display:flex;height:18px;border-radius:5px;overflow:hidden;border:1px solid var(--line)}
.statebar div{height:100%}
.legend span{margin-right:14px;font-size:13px;color:var(--muted)} .legend i{display:inline-block;width:10px;height:10px;border-radius:2px;margin-right:4px}
.diff{max-height:560px;overflow:auto;border:1px solid var(--line);border-radius:8px;background:var(--surface)}
.diff table{border-collapse:collapse;width:100%;font:12px/1.45 ui-monospace,Menlo,monospace}
.diff td{padding:0 8px;vertical-align:top;white-space:pre-wrap;word-break:break-word;border:0}
.diff td.no{color:var(--removed);text-align:right;width:44px;user-select:none;white-space:nowrap}
.diff tr.add{background:#e6f4ea} .diff tr.del{background:#fbe9e9}
.diff tr.hunk td{background:var(--sunk);color:var(--muted);text-align:center}
.diff .op{display:inline-block;width:14px;color:var(--muted)}
.stamp{color:var(--muted);font-size:12px;text-align:right}
</style>
"""


COPY_COLUMNS = {
    "repo": "Repo",
    "path": "Path",
    "link": st.column_config.TextColumn(
        "Match",
        help="How the copy was matched to the registry: exact text, near (MinHash), "
        "near_contained, or from the copy's own history (history_exact, history_near).",
    ),
    "presence": st.column_config.TextColumn(
        "Presence",
        help="present: still exists, measured from its own git history. repo_gone, "
        "folder_gone: deleted before the download. not_cloned: one of 3 mirrors too large "
        "to clone. Only present copies count in the copy-state totals.",
    ),
    "copy_state": st.column_config.TextColumn(
        "State",
        help="up_to_date: holds the newest version. behind: missed a release, but by "
        "30 days or less. stale: missed a release by more than 30 days. orphaned: the registry "
        "deleted the skill. removed: the copy was deleted in its own repo.",
    ),
    "skill_md_versions_behind": st.column_config.NumberColumn(
        "Versions behind",
        help="Registry SKILL.md versions released after the one this copy "
        "holds, up to the snapshot. 0 = up to date.",
    ),
    "versions_behind": st.column_config.NumberColumn(
        "Versions behind",
        help="Registry SKILL.md versions released after the one this copy "
        "holds, up to the snapshot. 0 = up to date.",
    ),
    "days_stale": st.column_config.NumberColumn(
        "Days stale",
        help="Days from the first registry release this copy missed (SKILL.md or "
        "folder) to the as-of date: the registry snapshot, or the date the copy was captured or "
        "removed. Empty when nothing was missed.",
    ),
}


def inject_css() -> None:
    st.markdown(CSS, unsafe_allow_html=True)


# --------------------------------------------------------------------------- navigation


def param(name: str, default: str | None = None) -> str | None:
    return st.query_params.get(name, default)


def scroll_to_top_on_new_view() -> None:
    """Streamlit keeps the scroll position on rerun; a new screen should start at the top."""
    location = tuple(sorted(st.query_params.to_dict().items()))
    if st.session_state.get("_location") != location:
        st.session_state["_location"] = location
        # The nonce makes each script unique, so Streamlit mounts (and runs) it again on every
        # new screen. It retries for a moment because the old page is still being replaced.
        nonce = st.session_state["_nav_count"] = st.session_state.get("_nav_count", 0) + 1
        st.html(
            f"<script>/* {nonce} */ (function () {{"
            "  const top = () => {"
            "    const d = window.parent ? window.parent.document : document;"
            "    const main = d.querySelector('.stMain, main');"
            "    if (main) main.scrollTo(0, 0);"
            "    window.scrollTo(0, 0);"
            "  };"
            "  [0, 100, 300, 600].forEach((ms) => setTimeout(top, ms));"
            "})();</script>",
            unsafe_allow_javascript=True,
        )


def go(view: str, **params) -> None:
    """Open a view with its parameters in the query string (so every screen has a link)."""
    st.query_params.clear()
    st.query_params.update(
        {"view": view, **{k: str(v) for k, v in params.items() if v is not None}}
    )
    st.rerun()


def header(view: str, snapshot: str) -> None:
    left, right = st.columns([5, 2])
    with left:
        st.markdown("### Skill Lineage Explorer")
    with right:
        st.markdown(
            f'<div class="stamp">as of the registry snapshot {snapshot}<br>nothing is fetched except a repo you scan</div>',
            unsafe_allow_html=True,
        )
    choice = st.segmented_control(
        "View",
        list(VIEWS),
        format_func=VIEWS.get,
        default=view,
        key=f"nav_{view}",
        label_visibility="collapsed",
    )
    if choice and choice != view:
        go(choice)


# --------------------------------------------------------------------------- pieces


def esc(value) -> str:
    return html.escape("" if value is None else str(value))


def pill(text: str, cls: str = "b") -> str:
    return f'<span class="pill {cls}">{esc(text)}</span>'


def state_pill(state: str | None) -> str:
    cls = {
        "up_to_date": "g",
        "behind": "a",
        "diverged": "a",
        "stale": "r",
        "orphaned": "o",
        "removed": "x",
    }.get(state or "", "x")
    return pill(state or "unknown", cls)


def similarity_pill(value) -> str:
    if value is None or pd.isna(value):
        return pill("re-host", "b")
    cls = "g" if value >= 0.8 else ("a" if value >= 0.5 else "x")
    return pill(f"{value:.2f}", cls)


def link_pill(record: dict) -> str:
    """Pill for a node's link to its parent."""
    from explorer.queries import link_label

    label = link_label(record)
    if label in ("next version", "re-host", "root", "copied"):
        return pill(label, "b")
    return similarity_pill(record.get("parent_similarity"))


def card(title: str, body: str = "", small: str = "") -> None:
    st.markdown(
        f'<div class="card"><div class="small">{small}</div><div class="title">{title}</div>'
        f'<div class="small">{body}</div></div>',
        unsafe_allow_html=True,
    )


def stat(label: str, value, note: str = "", colour: str | None = None) -> None:
    style = f' style="color:{colour}"' if colour else ""
    st.markdown(
        f'<div class="card"><div class="small">{esc(label)}</div><div class="stat"{style}>{esc(value)}</div>'
        f'<div class="small">{esc(note)}</div></div>',
        unsafe_allow_html=True,
    )


def state_label(state: str, days: int = 30) -> str:
    return STATE_LABELS.get(state, state).format(days=days)


def state_bar(states: pd.DataFrame, days: int = 30) -> None:
    """Horizontal stacked bar of copy states with a legend (stale cutoff ``days``)."""
    if states.empty:
        st.caption("No copies.")
        return
    total = states["copies"].sum()
    parts = "".join(
        f'<div title="{esc(state_label(r.copy_state, days))}: {r.copies:,} copies" style="width:{100 * r.copies / total:.3f}%;'
        f'background:{STATE_COLOURS.get(r.copy_state, "var(--line)")}"></div>'
        for r in states.itertuples()
    )
    legend = "".join(
        f'<span><i style="background:{STATE_COLOURS.get(r.copy_state, "var(--line)")}"></i>'
        f"{esc(state_label(r.copy_state, days))}: {r.copies:,}</span>"
        for r in states.itertuples()
    )
    st.markdown(
        f'<div class="statebar">{parts}</div><div class="legend">{legend}</div>',
        unsafe_allow_html=True,
    )


def selected_row(event, frame: pd.DataFrame) -> dict | None:
    """The row picked in a selectable st.dataframe, or None."""
    try:
        picked = event.selection.rows
    except AttributeError:
        return None
    if not picked:
        return None
    return frame.iloc[picked[0]].to_dict()


def fmt_int(value) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return "—"
    return f"{int(value):,}"
