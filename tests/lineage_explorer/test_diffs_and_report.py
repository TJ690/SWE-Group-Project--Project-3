"""Line diffs and scan reports. No data needed."""

import json

import pandas as pd
from explorer import diffs, report


def test_line_diff_counts():
    d = diffs.line_diff("a\nb\nc\n", "a\nx\nc\nd\n")
    assert (d.added, d.removed, d.kept) == (2, 1, 2)
    assert d.net_bytes == len("a\nx\nc\nd\n") - len("a\nb\nc\n")


def test_body_diff_ignores_front_matter_and_blank_lines():
    d = diffs.body_diff("---\nname: a\n---\nKeep\n\nDrop", "---\nname: b\n---\nKeep\nAdd")
    assert (d.added, d.removed, d.kept) == (1, 1, 1)


def test_hunks_keep_context_and_render():
    old = "\n".join(str(i) for i in range(30))
    new = old.replace("15", "fifteen")
    hunks = diffs.hunks(diffs.line_diff(old, new).pairs, context=2)
    assert len(hunks) == 1 and len(hunks[0]) == 6
    html = diffs.diff_html(diffs.line_diff(old, new).pairs)
    assert 'class="add"' in html and 'class="del"' in html


SCAN = pd.DataFrame(
    [
        {
            "path": "a/SKILL.md",
            "lineage_id": "o/r::a",
            "copy_state": "stale",
            "versions_behind": 3,
            "missed_risky": True,
            "new_risky_scripts": 0,
            "missing_scripts": 1,
            "licence_dropped": False,
            "permissions_changed": False,
        },
        {
            "path": "b/SKILL.md",
            "lineage_id": "o/r::b",
            "copy_state": "up_to_date",
            "versions_behind": 0,
            "missed_risky": False,
            "new_risky_scripts": 2,
            "missing_scripts": 0,
            "licence_dropped": True,
            "permissions_changed": True,
        },
    ]
)


def test_findings_per_row():
    rows = SCAN.to_dict("records")
    assert report.findings(rows[0]) == ["stale-copy", "missed-risky-update", "missing-script"]
    assert report.findings(rows[1]) == ["new-risky-script", "licence-dropped", "tools-changed"]


def test_reports_are_valid():
    md = report.to_markdown("o/x", "2026-11-06", SCAN)
    assert md.startswith("**o/x: 2 copied skills, 1 stale**")
    data = json.loads(report.to_json("o/x", "2026-11-06", SCAN))
    assert data["copies"][1]["findings"] == ["new-risky-script", "licence-dropped", "tools-changed"]
    sarif = json.loads(report.to_sarif("o/x", "2026-11-06", SCAN))
    assert sarif["version"] == "2.1.0"
    assert len(sarif["runs"][0]["results"]) == 6
    assert (
        sarif["runs"][0]["results"][0]["locations"][0]["physicalLocation"]["artifactLocation"][
            "uri"
        ]
        == "a/SKILL.md"
    )
