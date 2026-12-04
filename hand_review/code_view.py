"""The texts and measures of each case, worked out with the pipeline's own functions.

Every check in the review app reads a text the way the code read it: ``normalize_text``
(Unicode, quotes, dashes, line endings, trailing spaces), then ``split_front_matter``,
then the non-empty body lines (``body_lines``). The functions here call the same code,
so what the app shows as kept, removed, added, found or flagged is what the code counted.
"""

from __future__ import annotations

import importlib.util
import re
from pathlib import Path

import duckdb

from skill_genealogy.compare_texts import (
    _RISK_PATTERNS,
    compare_front_matter,
    compare_texts,
    diff_body_lines,
    find_commands,
    find_network_refs,
    find_script_mentions,
    flag_script_risks,
    share_of_registry_lines_kept,
)
from skill_genealogy.settings import (
    BOILERPLATE_MIN_OWNERS,
    MIN_VERIFIED_LINE_SHARE,
    NEAR_COPY_MIN_CONTAINMENT,
    NEAR_COPY_MIN_JACCARD,
    SUBSTANTIVE_BODY_CHANGE_PCT,
)
from skill_genealogy.text_helpers import (
    body_lines,
    exact_containment,
    exact_jaccard,
    make_word_shingles,
    normalize_text,
    split_front_matter,
)

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "data" / "skill_genealogy"
ANALYSIS = ROOT / "scripts" / "skill_genealogy" / "analysis"

__all__ = [
    "BOILERPLATE_MIN_OWNERS", "MIN_VERIFIED_LINE_SHARE", "NEAR_COPY_MIN_CONTAINMENT",
    "NEAR_COPY_MIN_JACCARD", "SUBSTANTIVE_BODY_CHANGE_PCT", "compare_front_matter",
    "compare_texts", "diff_body_lines", "find_commands", "find_network_refs",
    "find_script_mentions", "share_of_registry_lines_kept",
]  # fmt: skip


def _load(name: str):
    spec = importlib.util.spec_from_file_location(name.replace(".py", ""), ANALYSIS / name)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


_FIXES = _load("19_missed_fixes.py")
FIX_PATTERN: str = _FIXES.FIX_PATTERN
BULK_SKILLS: int = _FIXES.BULK_SKILLS
SOURCE_FIELD: str = _load("23_source_credit.py").FIELD


def front_lines(text: str) -> list[str]:
    """The normalised front matter, as lines (empty when there is none)."""
    front, _body = split_front_matter(normalize_text(text))
    return front.splitlines()


def body_shingles(text: str) -> set[str]:
    """5-word shingles of the whole body, front matter left out, nothing else removed.

    The same set as ``measure_copy_changes.comparable_shingles`` and the full-body
    signatures that links are made on."""
    return make_word_shingles("\n".join(body_lines(text)))


def link_measures(registry_text: str, copy_text: str) -> dict[str, float]:
    """Exact Jaccard and containment of the body shingles, and the line check."""
    reg, cop = body_shingles(registry_text), body_shingles(copy_text)
    return {
        "jaccard": exact_jaccard(reg, cop),
        "containment": exact_containment(reg, cop),
        "line_share": share_of_registry_lines_kept(registry_text, copy_text),
    }


def jaccard(a_text: str, b_text: str) -> float:
    """Exact Jaccard of the body shingles (how the held version is chosen)."""
    return exact_jaccard(body_shingles(a_text), body_shingles(b_text))


def boilerplate_set(texts: list[str]) -> set[str]:
    """The lines of ``texts`` that stage 5a counts as boilerplate (shared by many owners).

    Only the lines of the given texts are looked up, so the 0.5 million row table is never
    loaded whole. Keys are ``line.strip().lower()``, as in ``remove_boilerplate_lines``."""
    keys = {line.strip().lower() for text in texts for line in body_lines(text)}
    if not keys:
        return set()
    con = duckdb.connect()
    con.execute("set memory_limit = '1GB'")
    con.register("wanted", __import__("pandas").DataFrame({"line": sorted(keys)}))
    path = DATA / "boilerplate_lines.parquet"
    found = con.execute(
        f"select line from read_parquet('{path}') where line in (select line from wanted)"
    ).df()
    return set(found.line)


def risk_lines(script_text: str) -> tuple[list[str], list[str], list[str]]:
    """The normalised script lines, the flags each line matches, and the whole-text flags.

    The code flags the whole normalised text (``flag_script_risks``); a flag whose pattern
    only matches across lines shows up in the whole-text list and on no single line."""
    lines = normalize_text(script_text).split("\n")
    labels = []
    for line in lines:
        hits = [flag for flag in sorted(_RISK_PATTERNS)
                if any(p.search(line) for p in _RISK_PATTERNS[flag])]  # fmt: skip
        labels.append(", ".join(h.replace("_", " ") for h in hits))
    return lines, labels, flag_script_risks(script_text)


def fix_match(subject: str) -> str | None:
    """The part of the lower-cased commit subject that the fix rule matched, if any."""
    match = re.search(FIX_PATTERN, (subject or "").lower())
    return match.group(0) if match else None


def source_signals(text: str, registry_repo: str) -> dict[str, object]:
    """What ``23_source_credit.py`` tests on a copy's text (lower-cased, whole file)."""
    low = (text or "").lower()  # the rule lower-cases the stored text, nothing else
    return {
        "names_registry": registry_repo.lower() in low,
        "any_github_link": "github.com/" in low,
        "source_field": re.search(SOURCE_FIELD, low) is not None,
    }
