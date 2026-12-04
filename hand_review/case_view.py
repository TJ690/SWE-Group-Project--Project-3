"""Show one case the way the code compared it.

Every view is built from the pipeline's own functions (see ``code_view``):

- The body diff is ``diff_body_lines``: both texts normalised, the front matter removed,
  blank lines dropped. Line numbers count body lines, not file lines.
- The front matter is shown on its own, with a note on whether the check reads it.
- With "Show what the code found" on, the case also shows the code's measures and marks
  what its detectors found. Leave it off until you have answered, so it does not lead you.
"""

from __future__ import annotations

import html
import re

import code_view as cv
import pandas as pd
import streamlit as st
from diff_view import diff_table, highlight_ci, rows_from_lines, rows_from_ops, text_table

PROCESSING = (
    "Shown as the code compares it: text normalised (Unicode, quotes, dashes, line endings, "
    "trailing spaces), front matter removed, blank lines dropped. Line numbers count body lines."
)


def _labels(row, side: bool) -> None:
    if not side:
        return
    head = st.columns(2)
    old = f"version {int(row.right_seq)}" if pd.notna(row.right_seq) else "old"
    new = f"version {int(row.left_seq)}" if row.case_type == "registry_update" else "copy"
    head[0].markdown(f"**Old** ({old})")
    head[1].markdown(f"**New** ({new})")


def _counts(ops: list[tuple[str, str]]) -> str:
    kept = sum(op == " " for op, _ in ops)
    removed = sum(op == "-" for op, _ in ops)
    added = sum(op == "+" for op, _ in ops)
    return f"Body lines: {kept} kept · {removed} removed · {added} added"


def _front_matter(row, side: bool, note: str) -> None:
    old_fm, new_fm = cv.front_lines(row.right_text), cv.front_lines(row.left_text)
    same = old_fm == new_fm
    label = "Front matter: the same" if same else "Front matter: differs"
    with st.expander(f"{label} · {note}", expanded=not same and "not read" not in note):
        if not old_fm and not new_fm:
            st.caption("Neither text has front matter.")
        else:
            st.markdown(diff_table(rows_from_lines(old_fm, new_fm), side, None),
                        unsafe_allow_html=True)  # fmt: skip


def _body_diff(old: str, new: str, side: bool, context: int | None, line_class=None,
               tokens=()) -> list[tuple[str, str]]:  # fmt: skip
    ops = cv.diff_body_lines(old, new)
    st.caption(_counts(ops))
    st.markdown(diff_table(rows_from_ops(ops), side, context, line_class, tokens),
                unsafe_allow_html=True)  # fmt: skip
    return ops


def _metrics(items: list[tuple[str, str, str]]) -> None:
    """Rows of (measure, value, the rule) under a heading."""
    st.markdown("**What the code measured**")
    table = "".join(
        f"<tr><td>{html.escape(a)}</td><td><b>{html.escape(b)}</b></td>"
        f"<td>{html.escape(c)}</td></tr>"
        for a, b, c in items
    )
    st.markdown(f'<table class="diff"><tr><td><b>Measure</b></td><td><b>Value</b></td>'
                f'<td><b>Rule</b></td></tr>{table}</table>', unsafe_allow_html=True)  # fmt: skip


@st.cache_data(show_spinner=False)
def _boilerplate(texts: tuple[str, ...]) -> set[str]:
    return cv.boilerplate_set(list(texts))


def _link(row, side, context, show_code) -> None:
    contained = row.case_type == "link_contained"
    st.caption(PROCESSING + " Boilerplate is kept: the link signature is made on the full body.")
    _labels(row, side)
    line_class = None
    if show_code:
        bp = _boilerplate((row.right_text, row.left_text))
        line_class = lambda _side, raw: "bp" if raw.strip().lower() in bp else ""  # noqa: E731
    _body_diff(row.right_text, row.left_text, side, context, line_class)
    _front_matter(row, side, "not read by the link")
    if show_code:
        st.caption(f"Grey italic lines with a bar: boilerplate (stage 5a: shared by "
                   f"{cv.BOILERPLATE_MIN_OWNERS}+ owners). The link counts them.")  # fmt: skip
        m = cv.link_measures(row.right_text, row.left_text)
        score = "containment" if contained else "jaccard"
        cut = cv.NEAR_COPY_MIN_CONTAINMENT if contained else cv.NEAR_COPY_MIN_JACCARD
        _metrics([
            (f"{score.capitalize()} (MinHash estimate, used to link)", f"{row.rule_score:.3f}",
             f"≥ {cut:.2f} makes a candidate"),
            ("Jaccard (exact, 5-word body phrases)", f"{m['jaccard']:.3f}",
             "shared phrases ÷ all phrases of both"),
            ("Containment (exact)", f"{m['containment']:.3f}",
             "share of the registry's phrases found in the copy"),
            ("Registry body lines kept in the copy", f"{m['line_share']:.0%}",
             f"≥ {cv.MIN_VERIFIED_LINE_SHARE:.0%} to keep the link"),
        ])  # fmt: skip


def _names_source(row, side, context, show_code) -> None:
    reg_repo = row.lineage_id.split("::")[0]
    st.caption("The rule lower-cases the whole stored text (front matter included) and looks "
               f"for the registry's `owner/repo`: `{reg_repo}`.")  # fmt: skip
    lines = (row.left_text or "").split("\n")

    def line_html(line: str) -> str:
        out = html.escape(line)
        if show_code:
            out = highlight_ci(out, reg_repo, "src")
            out = highlight_ci(out, "github.com/", "credit")
        return out

    labels = [""] * len(lines)
    if show_code:
        for k, line in enumerate(lines):
            low = line.lower()
            hits = []
            if reg_repo.lower() in low:
                hits.append("names registry")
            if "github.com/" in low:
                hits.append("github link")
            if re.search(cv.SOURCE_FIELD, low):
                hits.append("source field")
            labels[k] = ", ".join(hits)
    st.markdown(text_table(lines, line_html, labels), unsafe_allow_html=True)
    if show_code:
        sig = cv.source_signals(row.left_text, reg_repo)
        _metrics([
            ("Names the registry owner/repo", "yes" if sig["names_registry"] else "no",
             "the rule behind the 2.5% (yellow)"),
            ("Has any github.com/ link", "yes" if sig["any_github_link"] else "no",
             "reported separately (blue)"),
            ("Has a source:, author:, repository: … field", "yes" if sig["source_field"] else "no",
             "reported separately"),
        ])  # fmt: skip


def _detector_marks(old: str, new: str, scripts: bool):
    """Line class and tokens for what the detectors found added (commands, network, scripts)."""
    commands = set(cv.find_commands(new)) - set(cv.find_commands(old))
    network = [t for t in cv.find_network_refs(new) if t not in set(cv.find_network_refs(old))]
    tokens = list(network)
    found = {"commands added": sorted(commands), "network refs added": network}
    if scripts:
        mentions = [s for s in cv.find_script_mentions(new)
                    if s not in set(cv.find_script_mentions(old))]  # fmt: skip
        tokens += mentions
        found["scripts mentioned added"] = mentions

    def line_class(side: str, raw: str) -> str:
        return "cmd" if side == "new" and raw.strip() in commands else ""

    return line_class, tokens, found


def _change(row, side, context, show_code) -> None:
    update = row.case_type == "registry_update"
    st.caption(PROCESSING + " The 5% rule counts body lines only; front matter is measured "
               "separately.")  # fmt: skip
    _labels(row, side)
    old, new = row.right_text, row.left_text
    line_class, tokens, found = (None, (), {})
    if show_code:
        line_class, tokens, found = _detector_marks(old, new, scripts=update)
    _body_diff(old, new, side, context, line_class, tokens)
    _front_matter(row, side, "not part of the 5% rule; allowed-tools and fields measured apart")
    if update:
        subject = row.subject or ""
        shown = html.escape(subject) or "<i>none stored</i>"
        if show_code and (hit := cv.fix_match(subject)):
            shown = highlight_ci(shown, hit, "src")
        st.markdown(f"**Commit subject:** {shown}", unsafe_allow_html=True)
    if show_code:
        st.caption(
            "Orange bar: a command line the detector found added. Orange box: a URL, "
            "curl/wget" + (" or script name" if update else "") + " found added."
        )
        ch = cv.compare_texts(old, new)
        fm = cv.compare_front_matter(old, new)
        items = [
            ("Body lines added + removed", f"{ch.lines_added} + {ch.lines_removed}", ""),
            ("Share of the old body's lines", f"{ch.body_change_pct:.1f}%",
             f"≥ {cv.SUBSTANTIVE_BODY_CHANGE_PCT}% is substantive"),
            ("State", ch.state + (" (front_matter_only if the body is the same)"
                                  if update and ch.state == "unchanged" else ""), "5% rule"),
        ]  # fmt: skip
        for name, values in found.items():
            items.append((name.capitalize(), ", ".join(values) or "none", "pattern detector"))
        items.append(("allowed-tools added / removed",
                      f"{', '.join(fm['allowed_tools_added']) or '–'} / "
                      f"{', '.join(fm['allowed_tools_removed']) or '–'}",
                      "front matter"))  # fmt: skip
        items.append(("Front-matter keys changed", ", ".join(fm["fm_keys_changed"]) or "none",
                      "front matter"))  # fmt: skip
        if update:
            hit = cv.fix_match(row.subject or "")
            items.append(("Fix words in the subject", hit or "none", "FIX_PATTERN"))
            items.append(("Skill folders the commit touched", str(int(row.skills_touched)),
                          f"targeted when < {cv.BULK_SKILLS}"))  # fmt: skip
        _metrics(items)


def _risky_script(row, side, context, show_code) -> None:
    flags = ", ".join(str(f).replace("_", " ") for f in row.rule_new_risk_flags)
    st.markdown(f"**The code flags this script for:** {flags}")
    st.caption("The origin registry folder has no such script, so every flag is new. The code "
               "normalises the script and runs case-sensitive patterns on the whole "
               "text.")  # fmt: skip
    lines, labels, whole = cv.risk_lines(row.left_text or "")
    if not show_code:
        labels = [""] * len(lines)
    st.markdown(text_table(lines, html.escape, labels), unsafe_allow_html=True)
    if show_code:
        on_lines = {lab.strip() for line_labels in labels for lab in line_labels.split(",") if lab}
        across = [f for f in whole if f.replace("_", " ") not in on_lines]
        _metrics([
            ("Flags on the whole script", ", ".join(whole) or "none", "flag_script_risks"),
            ("Flags matched only across lines", ", ".join(across) or "none",
             "shown on no single line"),
        ])  # fmt: skip


def _held_version(row, side, context, show_code) -> None:
    st.caption(PROCESSING + " The code holds the version, released by the copy's date, with "
               "the highest exact Jaccard of 5-word body phrases.")  # fmt: skip
    _labels(row, side)
    _body_diff(row.right_text, row.left_text, side, context)
    _front_matter(row, side, "not read when choosing the version")
    scores = [(f"Version {int(row.right_seq)} (held)", cv.jaccard(row.left_text, row.right_text))]
    for which, label in (("prev", "before"), ("next", "after")):
        other = row[f"{which}_text"]
        if not other:
            st.caption(f"There is no version {label} the one shown.")
            continue
        seq = int(row[f"{which}_seq"])
        with st.expander(f"Version {seq}, just {label} (old), against the copy (new)",
                         expanded=True):  # fmt: skip
            _body_diff(other, row.left_text, side, context)
        scores.append((f"Version {seq} ({label})", cv.jaccard(row.left_text, other)))
    if show_code:
        _metrics([(name, f"{score:.3f}", "highest wins, among versions released by the "
                   "copy's date") for name, score in scores])  # fmt: skip


VIEWS = {
    "link_near": _link,
    "link_contained": _link,
    "names_source": _names_source,
    "copy_change": _change,
    "registry_update": _change,
    "risky_script": _risky_script,
    "held_version": _held_version,
}


def render(row, side: bool, context: int | None, show_code: bool) -> None:
    VIEWS[row.case_type](row, side, context, show_code)
