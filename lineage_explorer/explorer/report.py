"""Scan reports as Markdown, JSON and SARIF, built from the rows on screen. Nothing is uploaded."""

from __future__ import annotations

import json
import math

import pandas as pd

RULES = {
    "stale-copy": ("warning", "Copy is behind its registry"),
    "orphaned-copy": ("note", "The registry deleted this skill"),
    "missed-risky-update": (
        "warning",
        "A missed registry update added a command, network call or script",
    ),
    "missed-fix": (
        "warning",
        "The copy is behind a registry fix and still has the text the fix took out",
    ),
    "new-risky-script": ("error", "A script has a risk flag the registry origin did not have"),
    "missing-script": ("note", "SKILL.md names a script that is not in the folder"),
    "licence-dropped": (
        "warning",
        "The registry folder had a LICENSE file and the copy dropped it",
    ),
    "tools-changed": ("warning", "allowed-tools differs from the registry origin"),
}


def _clean(value):
    if value is None:
        return None
    if isinstance(value, float) and math.isnan(value):
        return None
    if hasattr(value, "item"):
        return value.item()
    return value


def findings(row: dict) -> list[str]:
    """Rule ids that apply to one scan row."""
    found = []
    state = row.get("copy_state")
    if state in ("stale", "behind"):
        found.append("stale-copy")
    if state == "orphaned":
        found.append("orphaned-copy")
    if _clean(row.get("missed_risky")):
        found.append("missed-risky-update")
    if _clean(row.get("missed_fix")):
        found.append("missed-fix")
    if (_clean(row.get("new_risky_scripts")) or 0) > 0:
        found.append("new-risky-script")
    if (_clean(row.get("missing_scripts")) or 0) > 0:
        found.append("missing-script")
    if _clean(row.get("licence_dropped")):
        found.append("licence-dropped")
    if _clean(row.get("permissions_changed")):
        found.append("tools-changed")
    return found


def summary_line(repo: str, scan: pd.DataFrame) -> str:
    copies = len(scan)
    stale = int(scan["copy_state"].isin(["stale", "behind"]).sum()) if copies else 0
    return f"{repo}: {copies} copied skills, {stale} stale"


def to_json(repo: str, snapshot: str, scan: pd.DataFrame) -> str:
    records = [
        {k: _clean(v) for k, v in row.items()} | {"findings": findings(row)}
        for row in scan.to_dict("records")
    ]
    return json.dumps(
        {"repo": repo, "as_of_registry_snapshot": snapshot, "copies": records},
        indent=2,
        default=str,
    )


def to_markdown(repo: str, snapshot: str, scan: pd.DataFrame) -> str:
    lines = [
        f"**{summary_line(repo, scan)}** (as of registry snapshot {snapshot})",
        "",
        f"# Skill copy report: {repo}",
        "",
        "| Path | Copy of | State | Versions behind | Findings |",
        "|---|---|---|---:|---|",
    ]
    for row in scan.to_dict("records"):
        behind = _clean(row.get("versions_behind"))
        lines.append(
            f"| `{row['path']}` | `{row.get('lineage_id') or '—'}` | {row.get('copy_state') or '—'} "
            f"| {'' if behind is None else int(behind)} | {', '.join(findings(row)) or '—'} |"
        )
    lines += ["", "Findings are pattern matches from stored data, not security verdicts."]
    return "\n".join(lines)


def to_sarif(repo: str, snapshot: str, scan: pd.DataFrame) -> str:
    results = []
    for row in scan.to_dict("records"):
        for rule in findings(row):
            level, text = RULES[rule]
            results.append(
                {
                    "ruleId": rule,
                    "level": level,
                    "message": {"text": f"{text}. Copy of {row.get('lineage_id')}."},
                    "locations": [{"physicalLocation": {"artifactLocation": {"uri": row["path"]}}}],
                }
            )
    sarif = {
        "version": "2.1.0",
        "$schema": "https://json.schemastore.org/sarif-2.1.0.json",
        "runs": [
            {
                "tool": {
                    "driver": {
                        "name": "skill-lineage-explorer",
                        "informationUri": "https://github.com/",
                        "rules": [
                            {
                                "id": rid,
                                "shortDescription": {"text": text},
                                "defaultConfiguration": {"level": level},
                            }
                            for rid, (level, text) in RULES.items()
                        ],
                    }
                },
                "properties": {"repo": repo, "asOfRegistrySnapshot": snapshot},
                "results": results,
            }
        ],
    }
    return json.dumps(sarif, indent=2)
