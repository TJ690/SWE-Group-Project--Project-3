"""Tests for stage 11 (summary tables) on tiny hand-made stage tables.

Lineage ``acme/skills::a`` (original) and ``other/hub::a`` (a re-host of it).
Two chosen copies and one bundle copy; one source family of two texts, one
independent family, one singleton.
"""

from __future__ import annotations

from pathlib import Path

import pandas as pd
import pytest

from skill_genealogy import settings, summarize_results
from skill_genealogy.summarize_results import (
    compare_with_old_genealogy,
    rq1_family_tables,
    rq2_change_tables,
    rq3_staleness_tables,
    scope_tables,
    write_tables,
)

A, B = "acme/skills::a", "other/hub::a"


def _copies() -> pd.DataFrame:
    return pd.DataFrame({
        "repo": ["r1", "r2", "r3"], "path": ["s/a/SKILL.md", "s/a/SKILL.md", "x/a/SKILL.md"],
        "lineage_id": [A, A, B], "root_lineage": [A, A, A],
        "arrival_group": ["chosen", "chosen", "bundle"],
        "arrival_in_first_commit": [True, False, True], "removed": [False, False, True],
        "repo_role": ["repository"] * 3,
    })  # fmt: skip


def _inputs() -> dict[str, pd.DataFrame]:
    """Every stage 11 input as a small frame."""
    empty: list[str] = []
    return {
        "copy_files": _copies(),
        "families": pd.DataFrame({
            "file_sha": ["t1", "t2", "t3", "t4"], "family_id": [A, A, "cluster:1", "t4"],
            "family_kind": ["source", "source", "independent", "singleton"],
            "files": [3, 3, 2, 1], "files_without_forks": [2, 2, 2, 1],
            "repos": [3, 3, 2, 1], "repos_without_forks": [2, 2, 2, 1], "owners": [3, 3, 2, 1],
        }),
        "copier_seen_files": pd.DataFrame({
            "file_sha": ["c1", "c1", "c2"], "copier_result": ["repo_first", "no_date", "no_date"],
            "weak_copiers_only": [False, False, True],
        }),
        "link_method_recall": pd.DataFrame({
            "method": ["exact", "line_check"], "proven_pairs": [4, 4], "found": [1, 4],
            "recall": [0.25, 1.0], "recall_without_forks": [0.25, 1.0], "changed_pairs": [2, 2],
            "recall_changed_since_crawl": [0.0, 1.0],
        }),
        "family_summary": pd.DataFrame({
            "family_id": [A, "cluster:1", "t4"],
            "family_kind": ["source", "independent", "singleton"],
            "texts": [2, 1, 1], "repos": [3, 2, 1], "depth": [2, 1, 0],
            "mean_generation": [1.5, 1.0, 0.0],
        }),
        "lineage_roots": pd.DataFrame({"lineage_id": [A, B], "is_original": [True, False]}),
        "copy_changes": pd.DataFrame({
            "repo": ["r1", "r2"], "path": ["s/a/SKILL.md"] * 2, "lineage_id": [A, A],
            "state": ["unchanged", "substantive"], "customized": [False, True],
            # r1's body is unchanged but its name changed: front matter only.
            "name_changed": [True, False], "description_changed": [False, True],
            "fm_keys_added": [empty, empty], "fm_keys_removed": [empty, empty],
            "fm_keys_changed": [["name"], empty],
            "headings_added": [empty, ["Setup"]], "commands_added": [empty, empty],
            "network_refs_added": [empty, empty], "scripts_mentioned_added": [empty, empty],
            "permissions_changed": [False, False],
        }),
        "change_profile": pd.DataFrame({
            "population": ["copy_vs_origin", "registry_update"], "changes": [2, 5],
            "share_substantive": [0.5, 0.4], "share_headings_added": [0.5, 0.2],
            "share_commands_added": [0.0, 0.2], "share_network_added": [0.0, 0.0],
            "share_scripts_added": [0.0, 0.0], "share_permissions_changed": [0.0, 0.0],
        }),
        # r1 has two versions: only its last one (seq 2) counts.
        "copy_version_folder_summary": pd.DataFrame({
            "repo": ["r1", "r1", "r2"], "path": ["s/a/SKILL.md"] * 3, "version_seq": [1, 2, 1],
            "target": ["origin"] * 3, "scripts_added": [1, 0, 0], "scripts_modified": [0, 0, 0],
            "new_risky_scripts": [1, 0, 0], "missing_scripts": [0, 0, 1],
            "hidden_scripts": [0, 0, 0],
        }),
        "copy_folder_changes": pd.DataFrame({
            "repo": ["r1", "r1"], "path": ["s/a/SKILL.md"] * 2, "version_seq": [1, 2],
            "target": ["origin"] * 2, "result": ["added", "modified"],
            "new_risk_flags": [["network"], ["deletes_files"]],
        }),
        "copy_staleness": pd.DataFrame({
            "repo": ["r1", "r2", "r3"], "path": ["s/a/SKILL.md", "s/a/SKILL.md", "x/a/SKILL.md"],
            "lineage_id": [A, A, B], "arrival_group": ["chosen", "chosen", "bundle"],
            "copy_state": ["stale", "up_to_date", "removed"],
            "as_of_basis": ["registry_snapshot", "registry_snapshot", "copy_removed"],
            "current_basis": ["history", "history", "dataset"],
            "skill_md_versions_behind": [2, 0, 1], "package_versions_behind": [0, 0, 0],
            "time_lag_days": [125, 0, 40], "days_stale": [236, None, 50],
            "missed_commands": [1, 0, 0], "missed_network": [0, 0, 0], "missed_scripts": [0, 0, 0],
            "missed_script_updates": [0, 0, 0], "missed_risky": [True, False, False],
        }),
        "sync_events": pd.DataFrame({
            "repo": ["r1", "r2", "r2"], "path": ["s/a/SKILL.md"] * 3, "lineage_id": [A, A, A],
            "event_kind": ["copy", "copy", "update"], "lag_days": [22, 5, 0],
        }),
        "skill_language": pd.DataFrame({
            "file_sha": ["t1", "t2", "t3", "t4"], "language": ["en", "en", "en", "zh"],
            "is_english": [True, True, True, False],
        }),
        "registry_kinds": pd.DataFrame({
            "repo": ["acme/skills", "other/hub", "weak/copier"],
            "registry_kind": ["source", "source", "copier"], "confidence": [0.9, 0.6, 0.3],
            "kind_basis": ["date", "date", "date"], "skill_folders": [10, 5, 4],
        }),
        "dev_registries": pd.DataFrame({"repo": ["acme/skills", "weak/copier"]}),
    }  # fmt: skip


@pytest.fixture
def data(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """Write the inputs into a fake data folder (dev and full share it) and point settings there."""
    folder = tmp_path / "data"
    folder.mkdir()
    for name, frame in _inputs().items():
        frame.to_parquet(folder / f"{name}.parquet", index=False)
    monkeypatch.setattr(settings, "data_dir", lambda dev: folder)
    monkeypatch.setattr(settings, "results_dir", lambda dev: tmp_path / "results")
    monkeypatch.setattr(settings, "OLD_GENEALOGY_DIRS", {"31": tmp_path / "old31"})
    return tmp_path


def _row(frame: pd.DataFrame, **match: object) -> pd.Series:
    mask = pd.Series(True, index=frame.index)
    for column, value in match.items():
        mask &= frame[column] == value
    assert mask.sum() == 1, match
    return frame.loc[mask].iloc[0]


def test_family_tables_count_families_once_and_split_arrival(data: Path) -> None:
    tables = rq1_family_tables(dev=False)
    arrival = tables["rq1_arrival_groups"]
    assert arrival["arrival_group"].tolist() == ["all", "chosen", "bundle"]
    assert _row(arrival, arrival_group="all")["files"] == 3
    # r1 and r2 share the folder name but not the repo: three folders.
    assert _row(arrival, arrival_group="all")["folders"] == 3
    assert _row(arrival, arrival_group="chosen")["share_first_commit"] == 0.5
    kinds = tables["rq1_family_kinds"]
    source = _row(kinds, family_kind="source")
    # Family totals are on every text; counted once per family, not per text.
    assert (source["texts"], source["files"], source["files_without_forks"]) == (2, 3, 2)
    assert kinds["share_texts"].sum() == pytest.approx(1.0)
    assert kinds["share_files"].sum() == pytest.approx(1.0)
    assert tables["rq1_top_families"].iloc[0]["family_id"] == A
    chosen = tables["rq1_top_families_chosen"].iloc[0]
    assert (chosen["chosen_copies"], chosen["copy_files"], chosen["share_chosen"]) == (2, 3, 0.667)
    rehost = tables["rq1_registry_original_vs_rehosted"]
    assert _row(rehost, arrival_group="all", lineage_kind="rehosted")["copy_files"] == 1
    shares = rehost.groupby("arrival_group")["share_copy_files"].sum()
    assert shares.tolist() == pytest.approx([1.0] * len(shares))


def test_change_tables_have_expected_shares(data: Path) -> None:
    tables = rq2_change_tables(dev=False)
    states = tables["rq2_change_states"]
    all_states = states.loc[states["arrival_group"] == "all"]
    assert all_states["share_files"].tolist() == [0.5, 0.5]
    custom = _row(tables["rq2_customisation"], arrival_group="all")
    assert (custom["share_customized"], custom["share_headings_added"]) == (0.5, 0.5)
    # Only the unchanged copy counts as front matter only, not the substantive one.
    assert (custom["front_matter_only"], custom["share_front_matter_only"]) == (1, 0.5)
    assert tables["rq2_customisation"]["arrival_group"].tolist()[0] == "all"
    folder = _row(tables["rq2_folder_changes"], arrival_group="all")
    # r1's last version (seq 2) differs; its first version's new script does not count.
    assert (folder["copies_with_origin_package"], folder["folder_differs"]) == (2, 1)
    assert folder["new_risky_scripts"] == 0 and folder["missing_scripts"] == 1
    risky = tables["rq2_risky_scripts"]
    assert _row(risky, arrival_group="all", flag="deletes_files")["share_copies"] == 0.5
    assert "network" not in risky["flag"].tolist()


def test_staleness_tables_split_state_and_misses(data: Path) -> None:
    tables = rq3_staleness_tables(dev=False)
    states = tables["rq3_copy_states"]
    sums = states.groupby(["split", "group"])["share_files"].sum()
    # Shares are rounded to three decimals, so three thirds sum to 0.999.
    assert sums.tolist() == pytest.approx([1.0] * len(sums), abs=0.002)
    assert _row(states, split="arrival_group", group="chosen", state="stale")["share_files"] == 0.5
    missed = _row(tables["rq3_missed_risky"], arrival_group="all")
    assert (missed["behind_or_stale"], missed["share_missed_command"]) == (1, 1.0)
    events = tables["rq3_sync_events"]
    update = _row(events, arrival_group="all", event_kind="update")
    assert (update["copies"], update["copies_with_history"], update["share_copies"]) == (1, 2, 0.5)
    assert update["same_day_events"] == 1
    cutoffs = tables["rq3_stale_cutoffs"]
    # r1 has a time lag of 125: stale at 30, 60 and 90 days, behind at 180.
    assert _row(cutoffs, cutoff_days=90, arrival_group="all")["share_stale"] == pytest.approx(0.333)
    at_180 = _row(cutoffs, cutoff_days=180, arrival_group="all")
    assert (at_180["share_stale"], at_180["share_behind"]) == (0.0, pytest.approx(0.333))


def test_scope_tables_keep_the_dev_registries_and_recall(data: Path) -> None:
    full = scope_tables(dev=False)
    language = full["scope_language"]
    assert _row(language, language="en")["share_texts"] == 0.75
    registries = full["scope_registries"]
    assert registries["registries"].sum() == 3
    weak = _row(registries, registry_kind="copier")
    assert not weak["in_lineages"] and "not reviewed" in weak["note"]
    dev = scope_tables(dev=True)["scope_registries"]
    assert dev["registries"].sum() == 2
    recall = full["scope_link_recall"]
    assert recall["method"].tolist() == ["exact", "line_check"]
    seen = full["scope_copier_seen"]
    assert _row(seen, copier_result="all")["texts"] == 2
    assert _row(seen, copier_result="no_date")["files"] == 2
    sensitivity = full["sensitivity_weak_copiers"].set_index("measure")["value"]
    assert sensitivity["weak_copier_registries"] == 1
    assert sensitivity["copier_seen_files_weak_copiers_only"] == 1


def test_compare_names_the_old_run_and_returns_none_without_it(data: Path) -> None:
    assert compare_with_old_genealogy(dev=False) is None
    old = data / "old31"
    old.mkdir()
    pd.DataFrame({"file_sha": ["o1", "o2"], "family_kind": ["registry", "singleton"]}).to_parquet(
        old / "g1_families.parquet"
    )
    table = compare_with_old_genealogy(dev=False)
    assert table is not None
    row = _row(table, measure="share_texts_registry_family")
    assert row["old_31_or_100"] == "31: 0.500" and row["new"] == 0.5 and row["note"]
    # Measures whose old file is missing are left out, not filled with a guess.
    assert "share_texts_stale" not in table["measure"].tolist()


def test_write_tables_and_main_skip(
    data: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    write_tables({"one": pd.DataFrame({"a": [1]})}, data / "out")
    assert (data / "out" / "one.csv").read_text().splitlines() == ["a", "1"]
    monkeypatch.setattr("sys.argv", ["summarize_results"])
    summarize_results.main()
    assert (data / "results" / "rq3_copy_states.csv").is_file()
    assert "share of copy files stale: 0.333" in capsys.readouterr().out
    summarize_results.main()
    assert "skip" in capsys.readouterr().out


def test_rq2_rq3_keep_present_copies_and_rq1_counts_both(data: Path) -> None:
    """r3 is in a mirror stage 6 could not clone: counted in RQ1, left out of RQ3 (G39)."""
    copies = _copies().assign(presence=["present", "present", "not_cloned"])
    copies.to_parquet(data / "data" / "copy_files.parquet", index=False)
    presence = rq1_family_tables(dev=False)["rq1_presence"]
    assert _row(presence, presence="all")["files"] == 3
    assert _row(presence, presence="not_cloned")["files"] == 1
    arrivals = rq1_family_tables(dev=False)["rq1_arrival_groups"]
    assert _row(arrivals, arrival_group="all")[["files", "files_present"]].tolist() == [3, 2]
    states = rq3_staleness_tables(dev=False)["rq3_copy_states"]
    every = states.loc[(states["split"] == "arrival_group") & (states["group"] == "all")]
    assert set(every["state"]) == {"stale", "up_to_date"}
    assert every["files"].sum() == 2
    population = scope_tables(dev=False)["sensitivity_population"].set_index("population")
    assert population.loc["present", "staleness_copies"] == 2
    assert population.loc["all_measured", "staleness_copies"] == 3
