"""Skill checks: ideas from SkillEvaluator's Tier 1 that our stored data can answer.

Every check runs on both sides of a copy link (registry origin and copy), so the
result can say whether a finding was inherited or introduced by the copier.
A finding is a pattern match, not a verdict.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass

from skill_genealogy.settings import SCRIPT_RISK_PATTERNS
from skill_genealogy.text_helpers import normalize_text, parse_front_matter, split_front_matter

NAME_MAX = 64
DESCRIPTION_MAX = 1024
NAME_RE = re.compile(r"^[a-z0-9]+(-[a-z0-9]+)*$")

# Zero-width characters, bidi embeddings/overrides/isolates, word joiners, BOM, tag characters.
HIDDEN_RE = re.compile("[​-‏‪-‮⁠-⁤⁦-⁩﻿\U000e0000-\U000e007f]")

SECRET_PATTERNS = {
    "AWS access key": r"AKIA[0-9A-Z]{16}",
    "GitHub token": r"gh[pousr]_[A-Za-z0-9]{36}",
    "Slack token": r"xox[baprs]-[A-Za-z0-9-]{10,}",
    "OpenAI-style key": r"sk-(?:proj-)?[A-Za-z0-9_-]{32,}",
    "Private key block": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
}

RISK_LABELS = {
    "network": "network",
    "runs_commands": "runs commands",
    "deletes_files": "deletes files",
    "reads_secrets": "reads secrets",
    "installs_packages": "installs packages",
    "obfuscated": "obfuscated",
}


@dataclass
class Check:
    name: str
    origin: str
    copy: str
    result: str  # pass | warn | inherited | introduced | fail | n/a
    note: str = ""


# --------------------------------------------------------------------------- front matter


def front_matter(text: str | None) -> dict:
    """Parsed YAML front matter, {} when missing or broken."""
    if not text:
        return {}
    front, _body = split_front_matter(normalize_text(text))
    try:
        return parse_front_matter(front) or {}
    except Exception:  # noqa: BLE001 - a broken block counts as missing
        return {}


def front_matter_problems(text: str | None, folder: str | None) -> list[str]:
    """Problems with the front matter, empty when it passes.

    >>> front_matter_problems("---\\nname: demo\\ndescription: Does a thing.\\n---\\nBody", "demo")
    []
    >>> front_matter_problems("Body only", "demo")
    ['no front matter']
    """
    if text is None:
        return ["text not stored"]
    fm = front_matter(text)
    if not fm:
        return ["no front matter"]
    problems = []
    name = fm.get("name")
    description = fm.get("description")
    if not name:
        problems.append("no name")
    else:
        name = str(name)
        if len(name) > NAME_MAX:
            problems.append(f"name over {NAME_MAX} chars")
        if not NAME_RE.match(name):
            problems.append("name not lowercase-hyphen")
        if folder and name.lower() != folder.lower():
            problems.append(f"name ≠ folder '{folder}'")
    if not description:
        problems.append("no description")
    elif len(str(description)) > DESCRIPTION_MAX:
        problems.append(f"description over {DESCRIPTION_MAX} chars")
    return problems


def front_matter_summary(text: str | None) -> str:
    fm = front_matter(text)
    if not fm:
        return "—" if text is None else "none"
    name = fm.get("name") or "no name"
    description = fm.get("description")
    size = f"{len(str(description))} chars" if description else "no description"
    return f"{name} · {size}"


# --------------------------------------------------------------------------- text scans


def hidden_characters(text: str | None) -> list[str]:
    """Code points of hidden characters, e.g. ['U+200B ZERO WIDTH SPACE'].

    >>> hidden_characters("a\\u200bb")
    ['U+200B ZERO WIDTH SPACE']
    """
    if not text:
        return []
    return [f"U+{ord(ch):04X} {unicodedata.name(ch, 'UNKNOWN')}" for ch in HIDDEN_RE.findall(text)]


def secrets(text: str | None) -> list[str]:
    """Kinds of secret-like strings found (one entry per match).

    >>> secrets("key = AKIAABCDEFGHIJKLMNOP")
    ['AWS access key']
    """
    if not text:
        return []
    found = []
    for kind, pattern in SECRET_PATTERNS.items():
        found.extend(kind for _ in re.finditer(pattern, text))
    return found


def risk_flags(text: str | None) -> list[str]:
    """Stage 9 script capability flags for one text.

    >>> risk_flags("import subprocess\\nsubprocess.run(['rm', '-rf'])")
    ['runs_commands']
    """
    if not text:
        return []
    return [
        flag
        for flag, patterns in SCRIPT_RISK_PATTERNS.items()
        if any(re.search(p, text) for p in patterns)
    ]


# --------------------------------------------------------------------------- tools


_TOOL_SPLIT = re.compile(r"[,\s]+(?![^()]*\))")


def tool_list(value: object) -> list[str]:
    """Tool names from an allowed-tools string or YAML list.

    Splits on commas and on spaces outside parentheses, so `Read Write`,
    `Read, Write` and `[Read, Write]` give the same list, and
    `Bash(git status:*)` stays one tool. (Stage 9 splits on commas only.)

    >>> tool_list("Read Write Bash(git log:*)")
    ['Read', 'Write', 'Bash(git log:*)']
    >>> tool_list(["Read", "Write"])
    ['Read', 'Write']
    """
    if value is None:
        return []
    items = value if isinstance(value, list) else [value]
    tools: list[str] = []
    for item in items:
        if item is None:
            continue
        for part in _TOOL_SPLIT.split(str(item).strip()):
            part = part.strip()
            if part and part not in tools:
                tools.append(part)
    return tools


WIDENING = re.compile(r"^(Bash|Write|Edit|MultiEdit|NotebookEdit|WebFetch|WebSearch)\b")


def tools_change(origin_text: str | None, copy_text: str | None) -> dict:
    """Added and removed tools after normalising both lists."""
    old = tool_list(front_matter(origin_text).get("allowed-tools"))
    new = tool_list(front_matter(copy_text).get("allowed-tools"))
    added = [t for t in new if t not in old]
    removed = [t for t in old if t not in new]
    return {
        "origin": old,
        "copy": new,
        "added": added,
        "removed": removed,
        "widened": [t for t in added if WIDENING.match(t)],
    }


# --------------------------------------------------------------------------- one copy


def _count_result(origin: int | None, copy: int) -> str:
    if copy == 0:
        return "pass"
    if origin is None:
        return "warn"
    return "inherited" if origin > 0 else "introduced"


def text_checks(origin_text: str | None, copy_text: str | None, folder: str | None) -> list[Check]:
    """Checks that read the two SKILL.md texts."""
    checks = []
    origin_problems = front_matter_problems(origin_text, folder) if origin_text else None
    copy_problems = front_matter_problems(copy_text, folder)
    if copy_text is None:
        result = "n/a"
    elif not copy_problems:
        result = "pass"
    elif origin_problems and set(copy_problems) <= set(origin_problems):
        result = "inherited"
    else:
        result = "warn"
    checks.append(
        Check(
            "Front matter: name and description present, name matches folder",
            front_matter_summary(origin_text),
            front_matter_summary(copy_text),
            result,
            "; ".join(copy_problems),
        )
    )
    for name, func in (
        ("Hidden Unicode (zero-width, bidi controls)", hidden_characters),
        ("Secret-like strings (cloud keys, tokens, private keys)", secrets),
    ):
        old = func(origin_text) if origin_text is not None else None
        new = func(copy_text)
        checks.append(
            Check(
                name,
                "—" if old is None else str(len(old)),
                "—" if copy_text is None else str(len(new)),
                "n/a"
                if copy_text is None
                else _count_result(None if old is None else len(old), len(new)),
                ", ".join(sorted(set(new)))[:200],
            )
        )
    tools = tools_change(origin_text, copy_text)
    if copy_text is None:
        tool_result, note = "n/a", ""
    elif tools["widened"]:
        tool_result, note = "warn", "widened: " + ", ".join(tools["widened"])
    elif tools["added"] or tools["removed"]:
        tool_result = "pass"
        note = "; ".join(
            p
            for p in (
                "added: " + ", ".join(tools["added"]) if tools["added"] else "",
                "removed: " + ", ".join(tools["removed"]) if tools["removed"] else "",
            )
            if p
        )
    else:
        tool_result, note = "pass", "unchanged"
    checks.append(
        Check(
            "Tool permissions widened",
            ", ".join(tools["origin"]) or "none",
            ", ".join(tools["copy"]) or "none",
            tool_result,
            note,
        )
    )
    return checks


def folder_checks(summary: dict | None, licence_dropped: bool, stale: dict) -> list[Check]:
    """Checks read from the stage 9 and 10 tables."""
    checks = []
    if summary:
        checks += [
            Check(
                "Scripts named in SKILL.md but not in the folder",
                "—",
                str(summary["missing_scripts"]),
                "pass" if summary["missing_scripts"] == 0 else "warn",
            ),
            Check(
                "Scripts in the folder that SKILL.md never names",
                "—",
                str(summary["hidden_scripts"]),
                "pass" if summary["hidden_scripts"] == 0 else "warn",
            ),
            Check(
                "Scripts with a risk flag the origin did not have",
                "—",
                str(summary["new_risky_scripts"]),
                "pass" if summary["new_risky_scripts"] == 0 else "introduced",
            ),
            Check(
                "LICENSE file kept",
                "",
                "dropped" if licence_dropped else f"{summary['files_removed']} files removed",
                "fail" if licence_dropped else "pass",
            ),
        ]
    state = stale.get("copy_state")
    behind = stale.get("skill_md_versions_behind")
    days = stale.get("days_stale")
    checks.append(
        Check(
            "Up to date with the registry",
            "",
            f"{state}"
            + (f" · {int(behind)} versions behind" if behind else "")
            + (f" · {int(days)} days" if days else ""),
            "pass"
            if state == "up_to_date"
            else ("warn" if state in ("behind", "diverged") else "fail"),
        )
    )
    return checks


def script_flags_note(flags: list[str] | None) -> str:
    return ", ".join(RISK_LABELS.get(f, f) for f in (flags or [])) or "none"
