"""Missed fixes: does a copy that is behind still have text a registry fix took out?

Used by Scan a repo, only for copies that are behind their registry (held version
older than the newest). Each release the copy missed is checked:

1. **Is it a fix?** The subject of the commit that made the release matches
   ``FIX_PATTERN`` (the rule of analysis script 19, Q10.6) and the commit touched
   fewer than ``BULK_SKILLS`` skill folders. Bulk "fix" commits are mostly clean-ups
   (typos, front matter), so they are left out.
2. **What did the fix change?** Lines of the version before the fix that the fix
   took out and that the newest version does not have either (so the fix was not
   undone), and lines the fix put in that the newest version still has. Lines are
   compared after trimming, lower-casing, dropping list markers and joining spaces;
   lines shorter than ``MIN_CHARS`` are ignored.
3. **Does the copy still have the old text?** Yes if its current text has any line
   the fix took out. For a fix that only put lines in, yes if the copy has none of
   them. A fix with no line change left after step 2 is not checked.

The test is on lines, so it can err both ways. A copy that words the old step
differently and shares no taken-out line is missed. A copy that rewrote the step
but kept a generic taken-out line (such as a shell setup line) is flagged; the
detail panel shows the lines found, so a reader can judge. Checked on
obra/superpowers using-git-worktrees v8 against script 20's hand-picked marker:
all 864 behind copies with the marker are flagged, plus 38 without it (34 of them
on one generic line only). Reads stored tables and texts only; writes nothing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from functools import lru_cache

import pandas as pd

from explorer.data import DATA, df, text_by_sha

CHANGES = DATA / "registry_history" / "registry_history_changes.parquet"
# Same rule as scripts/skill_genealogy/analysis/19_missed_fixes.py.
FIX_PATTERN = r"^(fix|fixes|fixed|bugfix|hotfix)\b|^fix[(:!]|\bsecurity\b|\bvulnerab|\bcve-\d"
BULK_SKILLS = 20
MIN_CHARS = 15
_FIX_RE = re.compile(FIX_PATTERN)
_MARKER_RE = re.compile(r"^(?:[-*+>]|\d+[.)])\s+")


@dataclass
class FixHit:
    """One missed fix whose old text is still in the copy."""

    version_seq: int
    date: str
    subject: str
    old_lines_found: list[str] = field(default_factory=list)  # taken out by the fix, still here
    new_lines_missing: list[str] = field(default_factory=list)  # put in by the fix, absent here


@dataclass
class FixResult:
    missed_fixes: list[int]  # fix releases the copy missed, by version
    hits: list[FixHit]  # those whose old text the copy still has

    @property
    def label(self) -> str | None:
        return ", ".join(f"v{h.version_seq}" for h in self.hits) or None


def _norm(line: str) -> str:
    line = " ".join(line.split()).lower()
    return _MARKER_RE.sub("", line)


def lines(text: str | None) -> set[str]:
    """Comparable lines of a text: normalised, long enough, and containing a letter."""
    if not text:
        return set()
    out = set()
    for raw in text.splitlines():
        line = _norm(raw)
        if len(line) >= MIN_CHARS and any(ch.isalpha() for ch in line):
            out.add(line)
    return out


def _display(text: str | None, wanted: set[str]) -> list[str]:
    """Original wording of the wanted lines, in text order."""
    out, seen = [], set()
    for raw in (text or "").splitlines():
        key = _norm(raw)
        if key in wanted and key not in seen:
            seen.add(key)
            out.append(raw.strip())
    return out


@lru_cache(maxsize=512)
def releases(lineage_id: str) -> pd.DataFrame:
    """Every version of a lineage with its commit subject and whether it counts as a fix."""
    repo = lineage_id.split("::", 1)[0]
    frame = df(
        f"""
        WITH c AS (
            SELECT commit, any_value(subject) AS subject,
                   count(DISTINCT skill_folder) AS skills_touched
            FROM read_parquet('{CHANGES}')
            WHERE repo = ? AND commit IN (
                SELECT commit FROM lineage_versions WHERE lineage_id = ?)
            GROUP BY 1
        )
        SELECT v.version_seq, v.blob, strftime(v.release_date, '%Y-%m-%d') AS date,
               coalesce(c.subject, '') AS subject, coalesce(c.skills_touched, 0) AS skills_touched
        FROM lineage_versions v LEFT JOIN c USING (commit)
        WHERE v.lineage_id = ?
        ORDER BY v.version_seq
        """,
        [repo, lineage_id, lineage_id],
    )
    frame["is_fix"] = [
        bool(_FIX_RE.search(s.lower())) and n < BULK_SKILLS
        for s, n in zip(frame["subject"], frame["skills_touched"], strict=True)
    ]
    return frame


@lru_cache(maxsize=1024)
def fix_lines(lineage_id: str, fix_seq: int) -> tuple[frozenset, frozenset, str | None, str | None]:
    """Lines a fix took out and put in, kept only where the newest version agrees.

    Returns (taken_out, put_in, text before the fix, text of the fix).
    """
    rel = releases(lineage_id).set_index("version_seq")
    if fix_seq - 1 not in rel.index or fix_seq not in rel.index:
        return frozenset(), frozenset(), None, None
    before = text_by_sha(rel.loc[fix_seq - 1, "blob"])
    after = text_by_sha(rel.loc[fix_seq, "blob"])
    newest = text_by_sha(rel.loc[rel.index.max(), "blob"])
    if before is None or after is None or newest is None:
        return frozenset(), frozenset(), before, after
    old, new, top = lines(before), lines(after), lines(newest)
    return frozenset(old - new - top), frozenset((new - old) & top), before, after


def check(lineage_id: str | None, held_seq, latest_seq, copy_text: str | None) -> FixResult | None:
    """Missed fixes of one copy; None when it is not behind or cannot be checked."""
    if not lineage_id or held_seq is None or latest_seq is None or copy_text is None:
        return None
    if pd.isna(held_seq) or pd.isna(latest_seq) or int(held_seq) >= int(latest_seq):
        return None
    held, latest = int(held_seq), int(latest_seq)
    rel = releases(lineage_id)
    missed = rel[(rel["version_seq"] > held) & (rel["version_seq"] <= latest) & rel["is_fix"]]
    have = lines(copy_text)
    hits = []
    for fix in missed.itertuples():
        out, put_in, before, after = fix_lines(lineage_id, int(fix.version_seq))
        if out:
            found = out & have
            if not found:
                continue
            missing = put_in - have
        elif put_in:
            if put_in & have:
                continue
            found, missing = set(), put_in
        else:
            continue
        hits.append(
            FixHit(
                int(fix.version_seq),
                fix.date,
                fix.subject,
                _display(before, set(found)),
                _display(after, set(missing)),
            )
        )
    return FixResult([int(v) for v in missed["version_seq"]], hits)


def add_column(scan: pd.DataFrame, texts: dict[str, str | None]) -> dict[str, FixResult]:
    """Add a ``missed_fix`` column to a scan table; return the results by path.

    ``texts`` maps each path to the copy's current SKILL.md text.
    """
    results = {}
    labels = []
    for row in scan.to_dict("records"):
        result = check(
            row.get("lineage_id"),
            row.get("held_seq"),
            row.get("latest_seq"),
            texts.get(row["path"]),
        )
        if result is not None:
            results[row["path"]] = result
        labels.append(result.label if result else None)
    scan["missed_fix"] = labels
    return results
