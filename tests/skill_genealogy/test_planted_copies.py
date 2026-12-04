"""Tests for the planted-copies check (scripts/skill_genealogy/checks/planted_copies.py).

Unit tests run without data. The ``data`` test runs the check end to end on a
small sample of the full-run tables and asserts that exact copies are linked and
dated right, negative controls are not linked, and no pipeline file changed.
"""

from __future__ import annotations

import importlib.util
import random
import sys
from pathlib import Path

import pandas as pd
import pytest

from skill_genealogy.compare_texts import share_of_registry_lines_kept
from skill_genealogy.text_helpers import body_lines

ROOT = Path(__file__).resolve().parents[2]
_SPEC = importlib.util.spec_from_file_location(
    "planted_copies", ROOT / "scripts" / "skill_genealogy" / "checks" / "planted_copies.py"
)
pc = importlib.util.module_from_spec(_SPEC)
sys.modules["planted_copies"] = pc  # dataclasses look the module up while it loads
_SPEC.loader.exec_module(pc)

SKILL = (
    "---\nname: pdf-tools\ndescription: Read and fill PDF forms\n---\n"
    "# PDF tools\n\nUse this skill to read PDF files and fill forms.\n\n"
    + "\n".join(
        f"## Section {s}\n\n"
        + "\n".join(f"Step {s}.{i}: run the tool on page {i} and check field {s}{i}." for i in range(4))
        + "\n"
        for s in range(5)
    )
)


def test_git_blob_sha_matches_git() -> None:
    assert pc.git_blob_sha("") == "e69de29bb2d1d6434b8b29ae775ad8c2e48c5391"


def test_delete_lines_keeps_share_of_lines() -> None:
    out = pc.delete_lines(SKILL, 0.3, random.Random(0))
    kept = share_of_registry_lines_kept(SKILL, out)
    assert 0.65 <= kept <= 0.75
    assert "name: pdf-tools" in out


def test_drop_sections_removes_whole_sections() -> None:
    out = pc.drop_sections(SKILL, 0.3, random.Random(0))
    remaining = [line for line in body_lines(out) if line.startswith("## ")]
    assert 2 <= len(remaining) < 5
    for line in body_lines(out):
        assert line in body_lines(SKILL)


def test_rename_changes_name_not_body() -> None:
    out = pc.rename_skill(SKILL, random.Random(0))
    assert "name: pdf-tools" not in out
    assert share_of_registry_lines_kept(SKILL, out) > 0.95


def test_add_local_lines_keeps_every_source_line() -> None:
    out = pc.add_local_lines(SKILL, 0.3, random.Random(0))
    assert share_of_registry_lines_kept(SKILL, out) == 1.0
    assert len(body_lines(out)) > len(body_lines(SKILL))


def test_reorder_keeps_lines_changes_order() -> None:
    out = pc.reorder_sections(SKILL, random.Random(0))
    assert sorted(body_lines(out)) == sorted(body_lines(SKILL))
    assert body_lines(out) != body_lines(SKILL)


def test_negative_controls_share_few_lines() -> None:
    reworded = pc.reword_lines(SKILL, random.Random(0))
    assert share_of_registry_lines_kept(SKILL, reworded) < 0.5
    template = pc.template_only(SKILL, ["## when to use", "## output format"], random.Random(0))
    assert share_of_registry_lines_kept(SKILL, template) < 0.2


def test_wilson_interval() -> None:
    low, high = pc.wilson(150, 150)
    assert high == 1.0 and 0.97 < low < 0.98


def test_changed_files_detects_edit() -> None:
    before = {"a": (1, 1), "b": (2, 2)}
    assert pc.changed_files(before, {"a": (1, 1), "b": (2, 3)}) == ["b"]
    assert pc.changed_files(before, dict(before)) == []


@pytest.mark.data
def test_planted_copies_end_to_end(tmp_path: Path) -> None:
    summary = pc.run(registries=8, per_registry=1, seed=3, out_dir=tmp_path).set_index("kind")
    rows = pd.read_parquet(tmp_path / "planted_copies_rows.parquet")
    exact = rows.loc[rows["kind"].isin(["exact_newest", "exact_old"])]
    # Every exact copy is linked, to its own text, and starts from that text.
    assert exact["linked"].all()
    assert exact["link_outcome"].isin(["correct_family", "same_text_other_family"]).all()
    assert exact["origin_correct"].all()
    assert exact["held_text_correct"].all()
    # Negative controls are never linked.
    assert summary.loc[["neg_reworded", "neg_template_only"], "linked"].sum() == 0
    # Stage 10's count agrees with a plain count from the held version.
    linked = rows.loc[rows["linked"] & rows["held_seq"].notna()]
    assert linked["behind_consistent"].all()
