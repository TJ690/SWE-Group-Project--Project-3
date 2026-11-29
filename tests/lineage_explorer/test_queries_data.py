"""Query layer against the full skill_genealogy tables: the fixed cases on the plan page.

Run with:  python -m pytest -q -m data tests/lineage_explorer
"""

import socket

import pytest

pytestmark = pytest.mark.data

from explorer import checks, diffs  # noqa: E402
from explorer import queries as q
from explorer.data import DATA, text_by_sha  # noqa: E402

if not (DATA / "family_tree.parquet").exists():
    pytest.skip("skill_genealogy tables not built", allow_module_level=True)

SKILL_CREATOR = "anthropics/skills::skills/skill-creator"
COMFY = ("519lab/thoth-agent", "skills/creative/comfyui/SKILL.md")


@pytest.fixture(autouse=True)
def no_network(monkeypatch):
    """Everything outside live_scan must work with no network at all."""

    def refuse(*args, **kwargs):
        raise AssertionError("the explorer opened a network connection")

    monkeypatch.setattr(socket.socket, "connect", refuse)
    monkeypatch.setattr(socket, "create_connection", refuse)


def test_search_finds_skill_creator_first():
    found = q.search("skill-creator")
    top = found.lineages.iloc[0]
    assert top["lineage_id"] == SKILL_CREATOR and bool(top["is_original"])


def test_family_counts():
    states = q.state_counts(SKILL_CREATOR, whole_family=True)
    assert states["copies"].sum() == 7203
    assert len(q.versions(SKILL_CREATOR)) == 5


def test_v2_children_split_and_top_five():
    page = q.children(SKILL_CREATOR, f"{SKILL_CREATOR}#2")
    assert page.total == 234
    assert page.bucket_counts["registry"] == 45
    assert sum(page.bucket_counts.values()) == 234
    assert page.bucket_counts["weak"] == 0
    assert list(page.pinned["descendants"]) == [205, 143, 99, 90, 73]
    assert page.pinned.iloc[0]["repo"] == "openai/skills"


def test_exact_copies_of_v1_sit_under_v1():
    # 306 files hold v1's exact text, first seen on v1's release day (stage 14 fix).
    exact = q.node("text:40699358f2f8098e860838cd68b0382a31c72262")
    assert exact["parent_id"] == f"{SKILL_CREATOR}#1"
    assert exact["generation"] == 1 and exact["files"] == 306


def test_texts_below_v1_split_into_own_and_later_versions():
    v1 = f"{SKILL_CREATOR}#1"
    family = q.family_of(v1)
    split = q.spread(family, v1)
    assert (split.own, split.via_later) == (216, 1005)
    assert split.next_id == f"{SKILL_CREATOR}#2"
    assert split.own + split.via_later == q.node(v1)["descendants"]
    branches = q.spread_branches(family, v1)
    assert len(branches) == 111 and branches["texts"].sum() == 216
    texts = q.spread_texts(family, v1)
    assert len(texts) == 216 and (texts["node_kind"] == "copy").sum() == 173
    assert f"{SKILL_CREATOR}#2" not in texts.index
    # Each path starts at a child of v1 and ends at the text itself.
    row = texts.iloc[-1]
    hops = row["path"].split(",")
    assert hops[-1] == row["node_id"] and len(hops) == row["steps"]
    assert q.node(hops[0])["parent_id"] == v1
    # The newest version has no later version; a copy text has nothing below.
    assert q.spread(family, f"{SKILL_CREATOR}#5").via_later == 0


def test_children_pages_and_filter():
    first = q.children(SKILL_CREATOR, f"{SKILL_CREATOR}#2", "strong", page=0, page_size=10)
    assert len(first.page) == 10 and first.page_total == first.bucket_counts["strong"]
    filtered = q.children(SKILL_CREATOR, f"{SKILL_CREATOR}#2", "strong", query="1337hero")
    assert list(filtered.page["repo"]) == ["1337hero/skills"]


def test_trace_back_deepest_copy():
    # The deepest copy of skill-creator after full-body scoring (stage 14).
    chain = q.trace_back("text:f2b9b5de390020a4a9a845c8507573b7403420e9")
    assert [r["repo"] for r in chain][:3] == [
        "theguega/.dotfiles",
        "ericmjl/skills",
        "tforster/devjournal",
    ]
    assert [r["generation"] for r in chain] == [5, 4, 3, 2, 1, 0, 0]
    assert chain[-1]["node_id"].startswith(SKILL_CREATOR + "#")


def test_trace_back_rehost_chain():
    chain = q.trace_back(
        "Peiiii/nextclaw::packages/nextclaw-core/src/features/agent/shared/skills/skill-creator#1"
    )
    lineages = []
    for r in chain:
        repo = r["node_id"].rpartition("#")[0].split("::")[0]
        if repo not in lineages:
            lineages.append(repo)
    assert lineages == [
        "Peiiii/nextclaw",
        "HKUDS/nanobot",
        "TermiX-official/cryptoclaw",
        "openai/skills",
        "anthropics/skills",
    ]


def test_repo_scan_ninjaclaw():
    scan = q.repo_scan("OfirGavish/NinjaClaw-Nano")
    assert len(scan) == 30
    assert set(scan["root_lineage"].str.split("::").str[0]) == {"nanocoai/nanoclaw"}
    assert (scan["copy_state"] == "stale").sum() == 14
    assert scan["missed_risky"].sum() == 25
    assert (scan["missing_scripts"] > 0).sum() == 25 and scan["missing_scripts"].sum() == 127


def test_comfyui_changes_and_checks():
    copy = q.copy(*COMFY)
    assert copy["changes"]["lines_added"] == 368 and copy["changes"]["lines_removed"] == 175
    origin = text_by_sha(q.registry_blob(copy["lineage_id"], copy["origin_seq"]))
    current = text_by_sha(copy["current_blob"] or copy["file_sha"])
    body = diffs.body_diff(origin, current)
    assert (body.added, body.removed) == (368, 175)
    summary = q.folder_summary(*COMFY, 8, "origin")
    assert (summary["files_added"], summary["files_modified"], summary["new_risky_scripts"]) == (
        25,
        7,
        13,
    )
    assert (summary["missing_scripts"], summary["hidden_scripts"]) == (1, 6)
    results = {c.name: c.result for c in checks.text_checks(origin, current, "comfyui")}
    assert set(results.values()) == {"pass"}


def test_run_workflow_script_diff():
    folder = q.folder_changes(*COMFY, 8, "origin")
    row = folder[folder["file_path"] == "scripts/run_workflow.py"].iloc[0]
    result = diffs.script_diff(row["old_sha"], row["new_sha"])
    d = result.diff
    assert (d.old_lines, d.new_lines, d.added, d.removed, d.kept) == (352, 796, 702, 258, 94)
    assert d.net_bytes == 17656
    assert set(result.new_risk) == {"deletes_files", "reads_secrets"}


def test_root_node_has_no_parent():
    """Regression: the root's missing parent came back as NaN and broke the link label."""
    root = q.node(f"{SKILL_CREATOR}#1")
    assert root["parent_id"] is None
    assert q.link_label(root) == "root"
    assert q.link_label(q.node(f"{SKILL_CREATOR}#2")) == "next version"
    assert q.link_label(q.node("openai/skills::skills/.system/skill-creator#1")) == "re-host"
    assert q.trace_back(f"{SKILL_CREATOR}#1")[-1]["node_id"] == f"{SKILL_CREATOR}#1"
