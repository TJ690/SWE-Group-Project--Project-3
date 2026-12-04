"""HTML for the review app: line diffs with changed words marked, and single texts.

The diff takes the line operations the pipeline itself produced (``" "``, ``"-"``, ``"+"``,
as from ``compare_texts.diff_body_lines``), so the lines shown as kept, removed and added
are exactly the ones the code counted. Lines can be marked (boilerplate, a detected
command) and words highlighted (a detected URL, a script name, a source name).
"""

from __future__ import annotations

import difflib
import html
import re
from collections.abc import Callable, Iterable

_TOKEN = re.compile(r"\s+|\w+|[^\w\s]")

# A row: (kind, old_no, old_raw, old_html, new_no, new_raw, new_html); kind is eq, del, add, chg.
Row = tuple[str, int | None, str, str, int | None, str, str]


def _words(old: str, new: str) -> tuple[str, str]:
    """Both lines as HTML, with the words that differ wrapped in <mark>."""
    a, b = _TOKEN.findall(old), _TOKEN.findall(new)
    out_a, out_b = [], []
    for tag, i1, i2, j1, j2 in difflib.SequenceMatcher(None, a, b, autojunk=False).get_opcodes():
        left, right = html.escape("".join(a[i1:i2])), html.escape("".join(b[j1:j2]))
        if tag == "equal":
            out_a.append(left)
            out_b.append(right)
        else:
            out_a.append(f"<mark>{left}</mark>" if left else "")
            out_b.append(f"<mark>{right}</mark>" if right else "")
    return "".join(out_a), "".join(out_b)


def rows_from_ops(ops: Iterable[tuple[str, str]]) -> list[Row]:
    """Rows from line operations. A run of removed lines followed by a run of added lines is
    paired line by line, so the changed words inside each pair can be marked."""
    ops = list(ops)
    rows: list[Row] = []
    a_no = b_no = 0
    i = 0
    while i < len(ops):
        op, line = ops[i]
        if op == " ":
            a_no += 1
            b_no += 1
            esc = html.escape(line)
            rows.append(("eq", a_no, line, esc, b_no, line, esc))
            i += 1
            continue
        removed, added = [], []
        while i < len(ops) and ops[i][0] == "-":
            removed.append(ops[i][1])
            i += 1
        while i < len(ops) and ops[i][0] == "+":
            added.append(ops[i][1])
            i += 1
        for k in range(max(len(removed), len(added))):
            old = removed[k] if k < len(removed) else None
            new = added[k] if k < len(added) else None
            if old is not None and new is not None:
                a_no += 1
                b_no += 1
                left, right = _words(old, new)
                rows.append(("chg", a_no, old, left, b_no, new, right))
            elif old is not None:
                a_no += 1
                rows.append(("del", a_no, old, html.escape(old), None, "", ""))
            else:
                b_no += 1
                rows.append(("add", None, "", "", b_no, new, html.escape(new)))
    return rows


def rows_from_lines(old_lines: list[str], new_lines: list[str]) -> list[Row]:
    """Rows from two line lists, with difflib (for the front matter)."""
    ops: list[tuple[str, str]] = []
    sm = difflib.SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in sm.get_opcodes():
        if tag == "equal":
            ops += [(" ", line) for line in old_lines[i1:i2]]
        else:
            ops += [("-", line) for line in old_lines[i1:i2]]
            ops += [("+", line) for line in new_lines[j1:j2]]
    return rows_from_ops(ops)


def _keep(rows: list[Row], context: int | None) -> list[Row | None]:
    """Rows within ``context`` lines of a change; None marks a gap. All rows when None."""
    if context is None:
        return list(rows)
    changed = [i for i, r in enumerate(rows) if r[0] != "eq"]
    keep: set[int] = set()
    for i in changed:
        keep.update(range(max(0, i - context), min(len(rows), i + context + 1)))
    out: list[Row | None] = []
    last = -1
    for i in sorted(keep):
        if last >= 0 and i != last + 1:
            out.append(None)
        out.append(rows[i])
        last = i
    return out


def highlight(text_html: str, tokens: Iterable[str], css: str = "tok") -> str:
    """Wrap each escaped occurrence of each token in a span (longest token first)."""
    for token in sorted({t for t in tokens if t}, key=len, reverse=True):
        esc = html.escape(token)
        text_html = text_html.replace(esc, f'<span class="{css}">{esc}</span>')
    return text_html


def highlight_ci(text_html: str, token: str, css: str = "src") -> str:
    """Wrap every case-insensitive occurrence of ``token`` (escaped) in a span."""
    if not token:
        return text_html
    pattern = re.compile(re.escape(html.escape(token)), re.IGNORECASE)
    return pattern.sub(lambda m: f'<span class="{css}">{m.group(0)}</span>', text_html)


LineClass = Callable[[str, str], str]  # (side "old"/"new", raw line) -> extra css class


def diff_table(
    rows: list[Row],
    side_by_side: bool,
    context: int | None,
    line_class: LineClass | None = None,
    tokens: Iterable[str] = (),
) -> str:
    """The rows as an HTML table, unified or side by side."""
    shown = _keep(rows, context)
    if not any(r and r[0] != "eq" for r in shown):
        return '<p class="nodiff">No line differs here.</p>'
    tokens = list(tokens)

    def cell(side: str, kind: str, raw: str, text: str) -> tuple[str, str]:
        cls = {"del": "del", "add": "add", "chg": "del" if side == "old" else "add"}.get(kind, "")
        extra = line_class(side, raw) if (line_class and raw) else ""
        return f"{cls} {extra}".strip(), highlight(text, tokens) if tokens else text

    out = ['<table class="diff">']
    for r in shown:
        if r is None:
            out.append(f'<tr class="gap"><td colspan="{4 if side_by_side else 3}">⋯</td></tr>')
            continue
        kind, a_no, a_raw, a, b_no, b_raw, b = r
        a_cls, a = cell("old", kind, a_raw, a)
        b_cls, b = cell("new", kind, b_raw, b)
        if side_by_side:
            out.append(
                f'<tr><td class="no">{a_no or ""}</td><td class="{a_cls}">{a}</td>'
                f'<td class="no">{b_no or ""}</td><td class="{b_cls}">{b}</td></tr>'
            )
        elif kind == "eq":
            out.append(
                f'<tr><td class="no">{a_no}</td><td class="no">{b_no}</td>'
                f'<td class="{b_cls}">&nbsp; {b}</td></tr>'
            )
        else:
            if kind in ("del", "chg"):
                out.append(
                    f'<tr><td class="no">{a_no}</td><td class="no"></td>'
                    f'<td class="{a_cls}">- {a}</td></tr>'
                )
            if kind in ("add", "chg"):
                out.append(
                    f'<tr><td class="no"></td><td class="no">{b_no}</td>'
                    f'<td class="{b_cls}">+ {b}</td></tr>'
                )
    out.append("</table>")
    return "".join(out)


def text_table(lines: list[str], line_html: Callable[[str], str], labels: list[str]) -> str:
    """One text as an HTML table: line number, the line, and a label column."""
    out = ['<table class="diff single">']
    for no, (line, label) in enumerate(zip(lines, labels, strict=True), start=1):
        cls = "hitline" if label else ""
        out.append(
            f'<tr><td class="no">{no}</td><td class="{cls}">{line_html(line)}</td>'
            f'<td class="lab">{html.escape(label)}</td></tr>'
        )
    out.append("</table>")
    return "".join(out)


CSS = """
<style>
table.diff {border-collapse: collapse; width: 100%; table-layout: fixed;
  font-family: ui-monospace, SFMono-Regular, Menlo, monospace; font-size: 12.5px;}
table.diff td {padding: 1px 6px; vertical-align: top; white-space: pre-wrap; word-break: break-word;
  color: #1f2328 !important; background: #ffffff; border: none;}
table.diff td.no {width: 3.2em; color: #888 !important; text-align: right; user-select: none;
  background: #fafafa;}
table.diff td.lab {width: 11em; color: #8a4b00 !important; font-family: sans-serif;
  font-size: 11.5px; background: #fffaf0;}
table.diff td.del {background: #ffebe9;}
table.diff td.add {background: #e6ffec;}
table.diff td.del mark {background: #ffb3ad; padding: 0;}
table.diff td.add mark {background: #8ce99a; padding: 0;}
table.diff td.bp {color: #8c959f !important; font-style: italic;
  box-shadow: inset 3px 0 0 #c8ccd1;}
table.diff td.cmd {box-shadow: inset 4px 0 0 #bc4c00;}
table.diff td.hitline {background: #fff8c5;}
table.diff span.tok {outline: 2px solid #bc4c00; border-radius: 2px;}
table.diff span.src {background: #ffd33d; font-weight: 600;}
table.diff span.credit {background: #c8e1ff;}
table.diff tr.gap td {background: #f0f3f8; color: #667 !important; text-align: center;}
p.nodiff {color: #888; font-style: italic;}
</style>
"""
