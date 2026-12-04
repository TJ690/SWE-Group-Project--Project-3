"""Line diffs of SKILL.md texts and scripts, worked out when a screen opens.

Uses the pipeline's own line diff (`compare_texts._diff_line_lists`) so the
numbers match stage 9. Texts come from the stored blob texts by blob id.
"""

from __future__ import annotations

import html
from dataclasses import dataclass, field

from explorer.checks import risk_flags
from explorer.data import text_by_sha
from skill_genealogy.compare_texts import _diff_line_lists
from skill_genealogy.text_helpers import body_lines


@dataclass
class LineDiff:
    old_lines: int
    new_lines: int
    added: int
    removed: int
    kept: int
    pairs: list[tuple[str, str]] = field(repr=False)
    old_bytes: int = 0
    new_bytes: int = 0

    @property
    def net_bytes(self) -> int:
        return self.new_bytes - self.old_bytes


def line_diff(old_text: str | None, new_text: str | None) -> LineDiff:
    """Diff two texts line by line. A missing side counts as empty.

    >>> d = line_diff("a\\nb\\nc", "a\\nx\\nc")
    >>> (d.added, d.removed, d.kept)
    (1, 1, 2)
    """
    old = (old_text or "").splitlines()
    new = (new_text or "").splitlines()
    pairs = _diff_line_lists(old, new)
    return LineDiff(
        old_lines=len(old),
        new_lines=len(new),
        added=sum(1 for op, _ in pairs if op == "+"),
        removed=sum(1 for op, _ in pairs if op == "-"),
        kept=sum(1 for op, _ in pairs if op == " "),
        pairs=pairs,
        old_bytes=len((old_text or "").encode("utf-8")),
        new_bytes=len((new_text or "").encode("utf-8")),
    )


def body_diff(old_text: str | None, new_text: str | None) -> LineDiff:
    """Stage 9's SKILL.md diff: normalised body lines, no front matter, no blank lines.

    >>> body_diff("---\\nname: a\\n---\\nKeep\\nDrop", "---\\nname: b\\n---\\nKeep\\nAdd").added
    1
    """
    old = body_lines(old_text or "")
    new = body_lines(new_text or "")
    pairs = _diff_line_lists(old, new)
    return LineDiff(
        old_lines=len(old),
        new_lines=len(new),
        added=sum(1 for op, _ in pairs if op == "+"),
        removed=sum(1 for op, _ in pairs if op == "-"),
        kept=sum(1 for op, _ in pairs if op == " "),
        pairs=pairs,
        old_bytes=len((old_text or "").encode("utf-8")),
        new_bytes=len((new_text or "").encode("utf-8")),
    )


@dataclass
class ScriptDiff:
    old_sha: str | None
    new_sha: str | None
    old_stored: bool
    new_stored: bool
    diff: LineDiff | None
    old_flags: list[str]
    new_flags: list[str]

    @property
    def new_risk(self) -> list[str]:
        return [f for f in self.new_flags if f not in self.old_flags]


def script_diff(old_sha: str | None, new_sha: str | None) -> ScriptDiff:
    """Diff one script between two blob ids, plus risk flags on each side."""
    old_text = text_by_sha(old_sha) if old_sha else None
    new_text = text_by_sha(new_sha) if new_sha else None
    old_ok = old_sha is None or old_text is not None
    new_ok = new_sha is None or new_text is not None
    diff = line_diff(old_text, new_text) if (old_ok and new_ok) else None
    return ScriptDiff(
        old_sha, new_sha, old_ok, new_ok, diff, risk_flags(old_text), risk_flags(new_text)
    )


def hunks(pairs: list[tuple[str, str]], context: int = 3) -> list[list[tuple[str, str, int, int]]]:
    """Group a diff into hunks with `context` unchanged lines around each change.

    Each entry is (op, line, old_no, new_no); a number is 0 when the side has no line.
    """
    numbered = []
    old_no = new_no = 0
    for op, line in pairs:
        if op != "+":
            old_no += 1
        if op != "-":
            new_no += 1
        numbered.append((op, line, old_no if op != "+" else 0, new_no if op != "-" else 0))
    changed = [i for i, (op, *_rest) in enumerate(numbered) if op != " "]
    if not changed:
        return []
    groups: list[list[int]] = [[changed[0], changed[0]]]
    for i in changed[1:]:
        if i - groups[-1][1] <= 2 * context + 1:
            groups[-1][1] = i
        else:
            groups.append([i, i])
    return [
        numbered[max(0, start - context) : min(len(numbered), end + context + 1)]
        for start, end in groups
    ]


def diff_html(pairs: list[tuple[str, str]], context: int = 3, max_lines: int = 1500) -> str:
    """Render hunks as an HTML table (green added, red removed)."""
    out = ['<div class="diff"><table>']
    shown = 0
    for hunk in hunks(pairs, context):
        out.append('<tr class="hunk"><td colspan="3">⋯</td></tr>')
        for op, line, old_no, new_no in hunk:
            if shown >= max_lines:
                out.append(
                    '<tr class="hunk"><td colspan="3">diff cut at %d lines</td></tr>' % max_lines
                )
                out.append("</table></div>")
                return "".join(out)
            cls = {"+": "add", "-": "del", " ": "ctx"}[op]
            out.append(
                f'<tr class="{cls}"><td class="no">{old_no or ""}</td><td class="no">{new_no or ""}</td>'
                f'<td><span class="op">{op}</span>{html.escape(line)}</td></tr>'
            )
            shown += 1
    out.append("</table></div>")
    return "".join(out)
