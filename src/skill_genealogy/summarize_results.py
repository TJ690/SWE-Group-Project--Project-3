"""Stage 11: small CSV tables that answer RQ1-RQ3.

What: reads the stage 7-10 tables and writes one small CSV per question:
where copied texts come from and how they arrived (RQ1), what copiers change
in the text and the folder (RQ2), how far copies are behind their registry and
whether they update (RQ3), and what the study covers (scope). Every table that
counts copies has an ``all`` row and one row per ``arrival_group``, so a bundle
effect is not read as a finding about chosen copies. Counts
and shares (three decimals); a row never names a person.

Inputs (dev or full data folder): ``copy_files``, ``families``,
``copier_seen_files``, ``link_method_recall`` (stage 7), ``family_summary``
(8), ``lineage_roots`` (5b), ``copy_changes``, ``change_profile``,
``copy_version_folder_summary``, ``copy_folder_changes`` (9),
``copy_staleness``, ``sync_events`` (10). Shared full folder:
``skill_language`` (2a), ``registry_kinds`` (3c), ``dev_registries`` (dev
only). Optional: the old genealogy outputs in ``settings.OLD_GENEALOGY_DIRS``.

Outputs: ``results_dir(dev)/*.csv``, small and tracked in git.

Run: ``python -m skill_genealogy.summarize_results [--dev] [--force]``.
Design note: docs/skill_genealogy/design/17_summary_tables.md.
"""

from __future__ import annotations

import time
from pathlib import Path

import duckdb
import pandas as pd

from skill_genealogy import settings
from skill_genealogy.file_helpers import (
    build_arg_parser,
    check_inputs_exist,
    connect_duckdb,
    outputs_exist,
    print_summary,
)

# The arrival group of a grouping-set row: ``all`` for the total row.
ARRIVAL = "CASE WHEN grouping(arrival_group) = 1 THEN 'all' ELSE arrival_group END"
# Arrival groups in reading order; anything else sorts last.
ARRIVAL_ORDER = (
    "CASE arrival_group WHEN 'all' THEN 0 WHEN 'chosen' THEN 1 WHEN 'small_set' THEN 2 "
    "WHEN 'bundle' THEN 3 ELSE 4 END"
)
# Mode-folder inputs: view name -> file name.
MODE_INPUTS = {
    "copy_files": "copy_files.parquet",
    "families": "families.parquet",
    "copier_seen_files": "copier_seen_files.parquet",
    "link_method_recall": "link_method_recall.parquet",
    "family_summary": "family_summary.parquet",
    "lineage_roots": "lineage_roots.parquet",
    "copy_changes": "copy_changes.parquet",
    "change_profile": "change_profile.parquet",
    "copy_version_folder_summary": "copy_version_folder_summary.parquet",
    "copy_folder_changes": "copy_folder_changes.parquet",
    "copy_staleness": "copy_staleness.parquet",
    "sync_events": "sync_events.parquet",
}
# Full-folder inputs (stage 2 and 3 write only there).
FULL_INPUTS = {
    "skill_language": "skill_language.parquet",
    "registry_kinds": "registry_kinds.parquet",
}
BUILDERS = {
    "copy_files": "python -m skill_genealogy.assign_families",
    "families": "python -m skill_genealogy.assign_families",
    "copier_seen_files": "python -m skill_genealogy.assign_families",
    "link_method_recall": "python -m skill_genealogy.assign_families",
    "family_summary": "python -m skill_genealogy.build_family_trees",
    "lineage_roots": "python -m skill_genealogy.find_copies --only rehost",
    "copy_changes": "python -m skill_genealogy.measure_copy_changes",
    "change_profile": "python -m skill_genealogy.measure_copy_changes",
    "copy_version_folder_summary": "python -m skill_genealogy.measure_copy_changes",
    "copy_folder_changes": "python -m skill_genealogy.measure_copy_changes",
    "copy_staleness": "python -m skill_genealogy.measure_staleness",
    "sync_events": "python -m skill_genealogy.measure_staleness",
    "skill_language": "python -m skill_genealogy.select_registries --force-languages",
    "registry_kinds": "python -m skill_genealogy.label_registry_kinds",
    "dev_registries": "python -m skill_genealogy.select_registries",
}
# Every CSV main writes; compare_old_genealogy is optional and not listed.
TABLE_NAMES = (
    "rq1_arrival_groups", "rq1_top_families_chosen", "rq1_family_kinds", "rq1_family_sizes",
    "rq1_top_families", "rq1_registry_original_vs_rehosted", "rq1_presence",
    "rq2_change_states", "rq2_customisation", "rq2_change_profile", "rq2_folder_changes",
    "rq2_risky_scripts",
    "rq3_copy_states", "rq3_missed_risky", "rq3_sync_events", "rq3_stale_cutoffs",
    "scope_language", "scope_registries", "scope_link_recall", "scope_copier_seen",
    "sensitivity_weak_copiers", "sensitivity_population",
)  # fmt: skip


# Step 1: inputs


def read_inputs(dev: bool) -> dict[str, Path]:
    """Check every input is on disk and return view name -> path.

    The old genealogy folders are optional and not checked here.
    """
    mode, full = settings.data_dir(dev), settings.data_dir(False)
    paths = {name: mode / file for name, file in MODE_INPUTS.items()}
    paths.update({name: full / file for name, file in FULL_INPUTS.items()})
    if dev:
        paths["dev_registries"] = full / "dev_registries.parquet"
    check_inputs_exist(paths, BUILDERS)
    return paths


# Stage 9 and 10 tables with one row (or more) per copy file. RQ2 and RQ3 read
# them through views that keep only present copies (see open_views); the full
# tables stay readable as ``<name>_all``.
PER_COPY_INPUTS = (
    "copy_changes",
    "copy_version_folder_summary",
    "copy_folder_changes",
    "copy_staleness",
    "sync_events",
)


def open_views(paths: dict[str, Path]) -> duckdb.DuckDBPyConnection:
    """A DuckDB connection with one view per input, named as in ``paths``.

    RQ1 counts every copy file. RQ2 and RQ3 count only copies that still exist
    and were measured from their own history (``copy_files.presence =
    'present'``): copies in deleted repos or folders, and in repos stage 6
    could not clone (the 3 crawler mirrors, errors), are left out. So each
    view in ``PER_COPY_INPUTS`` keeps present copies only, and the unfiltered
    table is ``<name>_all``. A ``copy_files`` without ``presence`` (built
    before the full-body rerun) keeps every copy.
    """
    con = connect_duckdb()
    for name, path in paths.items():
        view = f"{name}_all" if name in PER_COPY_INPUTS else name
        con.execute(f"CREATE VIEW {view} AS SELECT * FROM read_parquet('{path}')")
    if "copy_files" in paths:
        columns = {row[0] for row in con.execute("DESCRIBE copy_files").fetchall()}
        if "presence" not in columns:
            con.execute(
                "CREATE OR REPLACE VIEW copy_files AS SELECT *, 'present' AS presence "
                f"FROM read_parquet('{paths['copy_files']}')"
            )
        con.execute(
            "CREATE VIEW present_copies AS "
            "SELECT DISTINCT repo, path FROM copy_files WHERE presence = 'present'"
        )
        for name in PER_COPY_INPUTS:
            if name in paths:
                con.execute(
                    f"CREATE VIEW {name} AS SELECT * FROM {name}_all "
                    "SEMI JOIN present_copies USING (repo, path)"
                )
    return con


def _query(con: duckdb.DuckDBPyConnection, sql: str) -> pd.DataFrame:
    """Run one statement; share columns come back as floats with three decimals."""
    frame = con.execute(sql).df()
    for column in frame.columns:
        if column.startswith("share") or column.startswith("recall"):
            frame[column] = frame[column].astype(float).round(3)
    return frame


# Step 2: RQ1, where copied texts come from

# Query Q11.1, see code_flow/17_summary_tables.md
ARRIVAL_GROUPS_SQL = f"""
SELECT arrival_group, folders, files, repos, arrived_in_first_commit,
    arrived_in_first_commit / files AS share_first_commit, removed,
    removed / files AS share_removed, files_present, repos_present,
    files_present / files AS share_files_present
FROM (
    SELECT {ARRIVAL} AS arrival_group,
        count(DISTINCT repo || '/' || regexp_replace(path, '/?[^/]*$', '')) AS folders,
        count(*) AS files, count(DISTINCT repo) AS repos,
        count(*) FILTER (WHERE arrival_in_first_commit) AS arrived_in_first_commit,
        count(*) FILTER (WHERE removed) AS removed,
        count(*) FILTER (WHERE presence = 'present') AS files_present,
        count(DISTINCT repo) FILTER (WHERE presence = 'present') AS repos_present
    FROM copy_files GROUP BY GROUPING SETS ((arrival_group), ())
)
ORDER BY {ARRIVAL_ORDER}
"""

# Query Q11.2, see code_flow/17_summary_tables.md
TOP_FAMILIES_CHOSEN_SQL = f"""
SELECT root_lineage AS family_id,
    count(*) FILTER (WHERE arrival_group = 'chosen') AS chosen_copies,
    count(DISTINCT repo) FILTER (WHERE arrival_group = 'chosen') AS chosen_repos,
    count(*) AS copy_files, count(DISTINCT repo) AS repos,
    count(*) FILTER (WHERE arrival_group = 'chosen') / count(*) AS share_chosen,
    count(*) FILTER (WHERE presence = 'present') AS copy_files_present,
    count(DISTINCT repo) FILTER (WHERE presence = 'present') AS repos_present
FROM copy_files
GROUP BY root_lineage
ORDER BY chosen_copies DESC, family_id
LIMIT {settings.SUMMARY_TOP_FAMILIES}
"""

# One row per family with its totals (the same on every text of the family).
FAMILY_ROWS_SQL = """
SELECT family_id, family_kind, count(*) AS texts, any_value(files) AS files,
    any_value(files_without_forks) AS files_without_forks, any_value(repos) AS repos,
    any_value(repos_without_forks) AS repos_without_forks, any_value(owners) AS owners
FROM families GROUP BY family_id, family_kind
"""

# Query Q11.3, see code_flow/17_summary_tables.md
FAMILY_KINDS_SQL = f"""
WITH family AS ({FAMILY_ROWS_SQL})
SELECT family_kind, count(*) AS families, sum(texts)::BIGINT AS texts,
    sum(files)::BIGINT AS files, sum(files_without_forks)::BIGINT AS files_without_forks,
    sum(repos)::BIGINT AS repos, sum(repos_without_forks)::BIGINT AS repos_without_forks,
    sum(texts) / sum(sum(texts)) OVER () AS share_texts,
    sum(files) / sum(sum(files)) OVER () AS share_files,
    sum(files_without_forks) / sum(sum(files_without_forks)) OVER () AS share_files_without_forks
FROM family GROUP BY family_kind
ORDER BY CASE family_kind WHEN 'source' THEN 0 WHEN 'copier_seen' THEN 1 ELSE 2 END
"""

# Query Q11.4, see code_flow/17_summary_tables.md
FAMILY_SIZES_SQL = """
SELECT family_kind, count(*) AS families,
    median(texts) AS median_texts, quantile_disc(texts, 0.9) AS p90_texts, max(texts) AS max_texts,
    median(repos) AS median_repos, quantile_disc(repos, 0.9) AS p90_repos, max(repos) AS max_repos,
    median(depth) AS median_depth, quantile_disc(depth, 0.9) AS p90_depth, max(depth) AS max_depth
FROM family_summary GROUP BY family_kind
ORDER BY CASE family_kind WHEN 'source' THEN 0 WHEN 'copier_seen' THEN 1 ELSE 2 END
"""

# Query Q11.5, see code_flow/17_summary_tables.md
TOP_FAMILIES_SQL = f"""
WITH family AS ({FAMILY_ROWS_SQL})
SELECT f.family_id, f.family_kind, f.texts, f.files, f.files_without_forks, f.repos, f.owners,
    s.depth, s.mean_generation, c.copy_files, c.copy_repos, c.copy_files_present,
    c.copy_repos_present
FROM family f LEFT JOIN family_summary s USING (family_id)
LEFT JOIN (
    SELECT root_lineage AS family_id, count(*) AS copy_files, count(DISTINCT repo) AS copy_repos,
        count(*) FILTER (WHERE presence = 'present') AS copy_files_present,
        count(DISTINCT repo) FILTER (WHERE presence = 'present') AS copy_repos_present
    FROM copy_files GROUP BY root_lineage
) c USING (family_id)
ORDER BY f.files DESC, f.family_id
LIMIT {settings.SUMMARY_TOP_FAMILIES}
"""

# Query Q11.6, see code_flow/17_summary_tables.md
ORIGINAL_VS_REHOSTED_SQL = f"""
WITH lineage AS (
    SELECT lineage_id, CASE WHEN is_original THEN 'original' ELSE 'rehosted' END AS lineage_kind
    FROM lineage_roots
), total AS (SELECT lineage_kind, count(*) AS lineages FROM lineage GROUP BY lineage_kind),
counted AS (
    SELECT {ARRIVAL} AS arrival_group, lineage_kind,
        count(DISTINCT lineage_id) AS lineages_with_copies, count(*) AS copy_files
    FROM copy_files JOIN lineage USING (lineage_id)
    GROUP BY GROUPING SETS ((arrival_group, lineage_kind), (lineage_kind))
)
SELECT arrival_group, lineage_kind, lineages, lineages_with_copies, copy_files,
    copy_files / sum(copy_files) OVER (PARTITION BY arrival_group) AS share_copy_files
FROM counted JOIN total USING (lineage_kind)
ORDER BY {ARRIVAL_ORDER}, lineage_kind
"""


# Query Q11.6b: copy files by whether they still exist (RQ1 reports both).
PRESENCE_SQL = """
WITH counted AS (
    SELECT CASE WHEN grouping(presence) = 1 THEN 'all' ELSE presence END AS presence,
        count(*) AS files, count(DISTINCT repo) AS repos,
        count(DISTINCT root_lineage) AS families
    FROM copy_files GROUP BY GROUPING SETS ((presence), ())
)
SELECT presence, files, repos, families, files / max(files) OVER () AS share_files,
    CASE presence WHEN 'present' THEN 'in RQ2 and RQ3: still exists, own git history'
        WHEN 'repo_gone' THEN 'repo deleted or private before stage 6'
        WHEN 'folder_gone' THEN 'repo cloned, the skill folder is no longer there'
        WHEN 'not_cloned' THEN 'exists but not cloned: 3 crawler mirrors too large, errors'
        WHEN 'not_downloaded' THEN 'found after stage 6 ran; never downloaded'
        ELSE 'every copy file (RQ1)' END AS note
FROM counted
ORDER BY CASE presence WHEN 'all' THEN 0 WHEN 'present' THEN 1 WHEN 'repo_gone' THEN 2
    WHEN 'folder_gone' THEN 3 WHEN 'not_cloned' THEN 4 ELSE 5 END
"""


def rq1_family_tables(dev: bool) -> dict[str, pd.DataFrame]:
    """RQ1: arrival groups, family kinds and sizes, largest families, re-hosts."""
    con = open_views(read_inputs(dev))
    return {
        "rq1_arrival_groups": _query(con, ARRIVAL_GROUPS_SQL),
        "rq1_top_families_chosen": _query(con, TOP_FAMILIES_CHOSEN_SQL),
        "rq1_family_kinds": _query(con, FAMILY_KINDS_SQL),
        "rq1_family_sizes": _query(con, FAMILY_SIZES_SQL),
        "rq1_top_families": _query(con, TOP_FAMILIES_SQL),
        "rq1_registry_original_vs_rehosted": _query(con, ORIGINAL_VS_REHOSTED_SQL),
        "rq1_presence": _query(con, PRESENCE_SQL),
    }


# Step 3: RQ2, what copiers change

# Query Q11.7, see code_flow/17_summary_tables.md
CHANGE_STATES_SQL = f"""
WITH counted AS (
    SELECT {ARRIVAL} AS arrival_group, state, count(*) AS files
    FROM copy_changes JOIN copy_files USING (repo, path, lineage_id)
    GROUP BY GROUPING SETS ((arrival_group, state), (state))
)
SELECT arrival_group, state, files,
    files / sum(files) OVER (PARTITION BY arrival_group) AS share_files
FROM counted
ORDER BY {ARRIVAL_ORDER}, CASE state WHEN 'unchanged' THEN 0 WHEN 'cosmetic' THEN 1 ELSE 2 END
"""

# A copy's front matter changed: name, description, allowed-tools or any other key.
FRONT_MATTER_CHANGED = (
    "(name_changed OR description_changed OR permissions_changed OR "
    "len(coalesce(fm_keys_added, [])) + len(coalesce(fm_keys_removed, [])) "
    "+ len(coalesce(fm_keys_changed, [])) > 0)"
)

# Query Q11.8, see code_flow/17_summary_tables.md. ``front_matter_only``: the body is
# unchanged (stage 9a state) but the front matter is not.
CUSTOMISATION_SQL = f"""
SELECT * FROM (
SELECT {ARRIVAL} AS arrival_group, count(*) AS copies,
    count(*) FILTER (WHERE customized) AS customized,
    avg(customized::INT) AS share_customized,
    count(*) FILTER (WHERE state = 'unchanged' AND {FRONT_MATTER_CHANGED}) AS front_matter_only,
    avg((state = 'unchanged' AND {FRONT_MATTER_CHANGED})::INT) AS share_front_matter_only,
    avg(name_changed::INT) AS share_name_changed,
    avg(description_changed::INT) AS share_description_changed,
    avg((len(coalesce(headings_added, [])) > 0)::INT) AS share_headings_added,
    avg((len(coalesce(commands_added, [])) > 0)::INT) AS share_commands_added,
    avg((len(coalesce(network_refs_added, [])) > 0)::INT) AS share_network_added,
    avg((len(coalesce(scripts_mentioned_added, [])) > 0)::INT) AS share_scripts_mentioned_added,
    avg(permissions_changed::INT) AS share_permissions_changed
FROM copy_changes JOIN copy_files USING (repo, path, lineage_id)
GROUP BY GROUPING SETS ((arrival_group), ())
)
ORDER BY {ARRIVAL_ORDER}
"""

# Query Q11.9, see code_flow/17_summary_tables.md
CHANGE_PROFILE_SQL = """
SELECT population, changes, share_substantive, share_headings_added, share_commands_added,
    share_network_added, share_scripts_added, share_permissions_changed
FROM change_profile
ORDER BY CASE population WHEN 'registry_update' THEN 0 WHEN 'copy_vs_origin' THEN 1
    WHEN 'copy_local_edit' THEN 2 ELSE 3 END
"""

# Each copy's last version against its origin package (as stage 9c's headline).
LAST_ORIGIN_SQL = """
SELECT * FROM copy_version_folder_summary WHERE target = 'origin'
QUALIFY version_seq = max(version_seq) OVER (PARTITION BY repo, path)
"""

# Query Q11.10, see code_flow/17_summary_tables.md
FOLDER_CHANGES_SQL = f"""
WITH last AS ({LAST_ORIGIN_SQL}),
differs AS (
    SELECT DISTINCT repo, path, version_seq FROM copy_folder_changes WHERE target = 'origin'
)
SELECT * FROM (
SELECT {ARRIVAL} AS arrival_group, count(*) AS copies_with_origin_package,
    count(d.repo) AS folder_differs, count(d.repo) / count(*) AS share_folder_differs,
    count(*) FILTER (WHERE scripts_added + scripts_modified > 0) AS scripts_added_or_modified,
    count(*) FILTER (WHERE new_risky_scripts > 0) AS new_risky_scripts,
    avg((new_risky_scripts > 0)::INT) AS share_new_risky_scripts,
    count(*) FILTER (WHERE coalesce(missing_scripts, 0) > 0) AS missing_scripts,
    count(*) FILTER (WHERE coalesce(hidden_scripts, 0) > 0) AS hidden_scripts
FROM last JOIN copy_files USING (repo, path)
LEFT JOIN differs d USING (repo, path, version_seq)
GROUP BY GROUPING SETS ((arrival_group), ())
)
ORDER BY {ARRIVAL_ORDER}
"""

# Query Q11.11, see code_flow/17_summary_tables.md
RISKY_SCRIPTS_SQL = f"""
WITH last AS ({LAST_ORIGIN_SQL}),
base AS (
    SELECT {ARRIVAL} AS arrival_group, count(*) AS copies_with_origin_package
    FROM last JOIN copy_files USING (repo, path) GROUP BY GROUPING SETS ((arrival_group), ())
),
flagged AS (
    SELECT DISTINCT c.repo, c.path, unnest(c.new_risk_flags) AS flag
    FROM copy_folder_changes c JOIN last l USING (repo, path, version_seq, target)
    WHERE c.result IN ('added', 'modified')
),
counted AS (
    SELECT {ARRIVAL} AS arrival_group, flag, count(*) AS copies
    FROM flagged JOIN copy_files USING (repo, path)
    GROUP BY GROUPING SETS ((arrival_group, flag), (flag))
)
SELECT arrival_group, flag, copies, copies_with_origin_package,
    copies / copies_with_origin_package AS share_copies
FROM counted JOIN base USING (arrival_group)
ORDER BY {ARRIVAL_ORDER}, copies DESC, flag
"""


def rq2_change_tables(dev: bool) -> dict[str, pd.DataFrame]:
    """RQ2: text states, customisation, change profile, folder changes, risky scripts."""
    con = open_views(read_inputs(dev))
    return {
        "rq2_change_states": _query(con, CHANGE_STATES_SQL),
        "rq2_customisation": _query(con, CUSTOMISATION_SQL),
        "rq2_change_profile": _query(con, CHANGE_PROFILE_SQL),
        "rq2_folder_changes": _query(con, FOLDER_CHANGES_SQL),
        "rq2_risky_scripts": _query(con, RISKY_SCRIPTS_SQL),
    }


# Step 4: RQ3, how far copies are behind

STATE_ORDER = (
    "CASE state WHEN 'up_to_date' THEN 0 WHEN 'behind' THEN 1 WHEN 'stale' THEN 2 "
    "WHEN 'orphaned' THEN 3 WHEN 'removed' THEN 4 WHEN 'predates_registry' THEN 5 "
    "WHEN 'diverged' THEN 6 ELSE 7 END"
)

# Query Q11.12, see code_flow/17_summary_tables.md
COPY_STATES_SQL = f"""
WITH s AS (
    SELECT st.*, cf.repo_role FROM copy_staleness st JOIN copy_files cf USING (repo, path)
), counted AS (
    SELECT 'arrival_group' AS split, {ARRIVAL} AS "group", copy_state AS state, count(*) AS files
    FROM s GROUP BY GROUPING SETS ((arrival_group, copy_state), (copy_state))
    UNION ALL
    SELECT 'as_of_basis', as_of_basis, copy_state, count(*) FROM s GROUP BY ALL
    UNION ALL
    SELECT 'repo_role', repo_role, copy_state, count(*) FROM s GROUP BY ALL
)
SELECT split, "group", state, files,
    files / sum(files) OVER (PARTITION BY split, "group") AS share_files
FROM counted
ORDER BY split, CASE "group" WHEN 'all' THEN 0 WHEN 'chosen' THEN 1 WHEN 'small_set' THEN 2
    WHEN 'bundle' THEN 3 ELSE 4 END, "group", {STATE_ORDER}
"""

# Query Q11.13, see code_flow/17_summary_tables.md
MISSED_RISKY_SQL = f"""
SELECT * FROM (
SELECT {ARRIVAL} AS arrival_group, count(*) AS behind_or_stale,
    avg((missed_commands > 0)::INT) AS share_missed_command,
    avg((missed_network > 0)::INT) AS share_missed_network,
    avg((missed_scripts > 0)::INT) AS share_missed_script_added,
    avg((coalesce(missed_script_updates, 0) > 0)::INT) AS share_missed_script_update,
    avg(missed_risky::INT) AS share_missed_risky,
    avg((skill_md_versions_behind = 0)::INT) AS share_package_only,
    median(time_lag_days) AS median_time_lag_days, median(days_stale) AS median_days_stale
FROM copy_staleness WHERE copy_state IN ('behind', 'stale')
GROUP BY GROUPING SETS ((arrival_group), ())
)
ORDER BY {ARRIVAL_ORDER}
"""

# Query Q11.14, see code_flow/17_summary_tables.md
SYNC_EVENTS_SQL = f"""
WITH history AS (
    SELECT {ARRIVAL} AS arrival_group, count(*) AS copies_with_history
    FROM copy_staleness WHERE current_basis = 'history' GROUP BY GROUPING SETS ((arrival_group), ())
), counted AS (
    SELECT {ARRIVAL} AS arrival_group, e.event_kind, count(*) AS events,
        count(DISTINCT (e.repo, e.path)) AS copies, median(e.lag_days) AS median_lag_days,
        count(*) FILTER (WHERE e.lag_days = 0) AS same_day_events,
        count(*) FILTER (WHERE e.lag_days < 0) AS events_before_release
    FROM sync_events e JOIN copy_staleness s USING (repo, path, lineage_id)
    GROUP BY GROUPING SETS ((arrival_group, e.event_kind), (e.event_kind))
)
SELECT arrival_group, event_kind, events, copies, copies_with_history,
    copies / copies_with_history AS share_copies, median_lag_days, same_day_events,
    events_before_release
FROM counted JOIN history USING (arrival_group)
ORDER BY {ARRIVAL_ORDER}, CASE event_kind WHEN 'copy' THEN 0 WHEN 'update' THEN 1 ELSE 2 END
"""


def stale_cutoffs_sql(cutoffs: tuple[int, ...]) -> str:
    """Query Q11.15: stale and behind shares if the cutoff were each of ``cutoffs``.

    A47 is a function of saved columns: a copy that holds a version and missed
    one (text or package) is ``stale`` when its time lag exceeds the cutoff,
    else ``behind``; every other state does not depend on the cutoff.

    >>> "unnest([30, 90])" in stale_cutoffs_sql((30, 90))
    True
    """
    listed = ", ".join(str(int(days)) for days in cutoffs)
    return f"""
WITH s AS (
    SELECT arrival_group, time_lag_days,
        copy_state IN ('up_to_date', 'behind', 'stale')
            AND coalesce(skill_md_versions_behind, 0) + coalesce(package_versions_behind, 0) > 0
            AS missed
    FROM copy_staleness
), cut AS (SELECT unnest([{listed}]) AS cutoff_days)
SELECT * FROM (
    SELECT cutoff_days, {ARRIVAL} AS arrival_group, count(*) AS files,
        avg((missed AND time_lag_days > cutoff_days)::INT) AS share_stale,
        avg((missed AND NOT coalesce(time_lag_days > cutoff_days, false))::INT) AS share_behind
    FROM s CROSS JOIN cut
    GROUP BY GROUPING SETS ((cutoff_days, arrival_group), (cutoff_days))
)
ORDER BY cutoff_days, {ARRIVAL_ORDER}
"""


def rq3_staleness_tables(dev: bool) -> dict[str, pd.DataFrame]:
    """RQ3: copy states, missed content, sync events, stale share by cutoff."""
    con = open_views(read_inputs(dev))
    return {
        "rq3_copy_states": _query(con, COPY_STATES_SQL),
        "rq3_missed_risky": _query(con, MISSED_RISKY_SQL),
        "rq3_sync_events": _query(con, SYNC_EVENTS_SQL),
        "rq3_stale_cutoffs": _query(con, stale_cutoffs_sql(settings.SUMMARY_STALE_CUTOFFS)),
    }


# Step 5: scope

# Query Q11.16, see code_flow/17_summary_tables.md
SCOPE_LANGUAGE_SQL = f"""
WITH counted AS (
    SELECT language, bool_or(is_english) AS is_english, count(*) AS texts
    FROM skill_language GROUP BY language
), ranked AS (
    SELECT *, row_number() OVER (ORDER BY texts DESC, language) AS rank FROM counted
)
SELECT CASE WHEN rank <= {settings.SUMMARY_TOP_LANGUAGES} THEN language ELSE 'other' END
        AS language,
    bool_or(is_english) AS is_english, sum(texts)::BIGINT AS texts,
    sum(texts) / sum(sum(texts)) OVER () AS share_texts
FROM ranked GROUP BY 1 ORDER BY min(rank)
"""


def scope_registries_sql(dev: bool) -> str:
    """Query Q11.17: registries and skill folders by kind and confidence band.

    ``in_lineages`` is True for the kinds stage 4a keeps (``source``,
    ``unclear``); copiers are left out of every later stage. ``note`` says
    which rows were excluded and which labels are rule-based and unreviewed
    (confidence below ``WEAK_COPIER_BELOW`` and no hand label).

    >>> "dev_registries" in scope_registries_sql(True)
    True
    """
    kept = ", ".join(f"'{kind}'" for kind in settings.LINEAGE_REGISTRY_KINDS)
    weak = settings.WEAK_COPIER_BELOW
    where = "WHERE repo IN (SELECT repo FROM dev_registries)" if dev else ""
    return f"""
WITH k AS (
    SELECT registry_kind, skill_folders, kind_basis = 'hand' AS hand,
        CASE WHEN confidence < {weak} THEN 'below_{weak}'
            WHEN confidence < 0.8 THEN '{weak}_to_0.8' ELSE '0.8_or_more' END AS confidence_band,
        confidence < {weak} AS weak
    FROM registry_kinds {where}
)
SELECT registry_kind, confidence_band, registry_kind IN ({kept}) AS in_lineages,
    count(*) AS registries, count(*) FILTER (WHERE hand) AS hand_checked,
    sum(skill_folders)::BIGINT AS skill_folders,
    sum(skill_folders) / sum(sum(skill_folders)) OVER () AS share_skill_folders,
    CASE WHEN registry_kind NOT IN ({kept}) THEN 'excluded from lineages: copier'
        ELSE 'kept as a source' END
    || CASE WHEN bool_and(weak) AND count(*) FILTER (WHERE hand) = 0
        THEN '; rule-based label, not reviewed' ELSE '' END AS note
FROM k GROUP BY registry_kind, confidence_band
ORDER BY registry_kind, confidence_band
"""


# Query Q11.18, see code_flow/17_summary_tables.md
SCOPE_RECALL_SQL = """
SELECT method, proven_pairs, found, recall, recall_without_forks, changed_pairs,
    recall_changed_since_crawl
FROM link_method_recall ORDER BY recall
"""

# Query Q11.19, see code_flow/17_summary_tables.md
SCOPE_COPIER_SEEN_SQL = """
WITH counted AS (
    SELECT CASE WHEN grouping(copier_result) = 1 THEN 'all' ELSE copier_result END
            AS copier_result,
        count(DISTINCT file_sha) AS texts, count(*) AS files,
        count(*) FILTER (WHERE weak_copiers_only) AS files_weak_copiers_only
    FROM copier_seen_files GROUP BY GROUPING SETS ((copier_result), ())
)
SELECT copier_result, texts, files, files_weak_copiers_only,
    files / max(files) OVER () AS share_files
FROM counted
ORDER BY CASE copier_result WHEN 'all' THEN 0 WHEN 'repo_first' THEN 1
    WHEN 'copier_first' THEN 2 ELSE 3 END
"""


def sensitivity_weak_copiers_sql(dev: bool) -> str:
    """Query Q11.20: how much the weak copiers could move RQ1 and RQ3.

    Keeping the weak copiers (confidence below ``WEAK_COPIER_BELOW``) as
    sources means running stages 4a-10 again, which this stage does not do.
    The rows give the default headline numbers and the size of what the
    rerun would add, so the possible change can be bounded.

    >>> "weak_copiers_only" in sensitivity_weak_copiers_sql(False)
    True
    """
    where = "AND repo IN (SELECT repo FROM dev_registries)" if dev else ""
    weak = settings.WEAK_COPIER_BELOW
    return f"""
SELECT 'weak_copier_registries' AS measure,
    count(*)::DOUBLE AS value, 'copiers with confidence below {weak}; left out of lineages' AS note
FROM registry_kinds WHERE registry_kind = 'copier' AND confidence < {weak} {where}
UNION ALL
SELECT 'weak_copier_skill_folders', coalesce(sum(skill_folders), 0)::DOUBLE,
    'skill folders the rerun would add as candidate lineages (an upper bound)'
FROM registry_kinds WHERE registry_kind = 'copier' AND confidence < {weak} {where}
UNION ALL
SELECT 'copier_seen_files_weak_copiers_only', count(*)::DOUBLE,
    'copier_seen files whose copiers are all weak: the files that could move to source'
FROM copier_seen_files WHERE weak_copiers_only
UNION ALL
SELECT 'default_share_texts_source', round(avg((family_kind = 'source')::INT), 3),
    'RQ1 headline with weak copiers excluded (default)'
FROM families
UNION ALL
SELECT 'default_share_copy_files_stale', round(avg((copy_state = 'stale')::INT), 3),
    'RQ3 headline with weak copiers excluded (default); not rerun with them kept'
FROM copy_staleness
"""


# Query Q11.20b: RQ2 and RQ3 headlines on present copies (reported) and on every
# copy measured (``*_all``), so the effect of leaving copies out can be read.
SENSITIVITY_POPULATION_SQL = """
WITH s AS (
    SELECT 'present' AS population, * FROM copy_staleness
    UNION ALL BY NAME SELECT 'all_measured' AS population, * FROM copy_staleness_all
), c AS (
    SELECT 'present' AS population, * FROM copy_changes
    UNION ALL BY NAME SELECT 'all_measured' AS population, * FROM copy_changes_all
), staleness AS (
    SELECT population, count(*) AS staleness_copies,
        avg((copy_state = 'up_to_date')::INT) AS share_up_to_date,
        avg((copy_state = 'behind')::INT) AS share_behind,
        avg((copy_state = 'stale')::INT) AS share_stale
    FROM s GROUP BY population
), changes AS (
    SELECT population, count(*) AS changed_copies,
        avg((state = 'unchanged')::INT) AS share_unchanged,
        avg((state = 'substantive')::INT) AS share_substantive,
        avg(customized::INT) AS share_customized
    FROM c GROUP BY population
)
SELECT * FROM staleness FULL JOIN changes USING (population)
ORDER BY CASE population WHEN 'present' THEN 0 ELSE 1 END
"""


def scope_tables(dev: bool) -> dict[str, pd.DataFrame]:
    """Scope: languages, registries in this run, recall per method, copier-seen texts."""
    con = open_views(read_inputs(dev))
    return {
        "scope_language": _query(con, SCOPE_LANGUAGE_SQL),
        "scope_registries": _query(con, scope_registries_sql(dev)),
        "scope_link_recall": _query(con, SCOPE_RECALL_SQL),
        "scope_copier_seen": _query(con, SCOPE_COPIER_SEEN_SQL),
        "sensitivity_weak_copiers": _query(con, sensitivity_weak_copiers_sql(dev)),
        "sensitivity_population": _query(con, SENSITIVITY_POPULATION_SQL),
    }


# Step 6: the old 31- and 100-registry study

# One row per copied text (current blob) and lineage, the most severe change of its
# files: 0 unchanged, 1 cosmetic, 2 substantive (as the old per-text copy summary).
TEXT_CHANGES_SQL = """
SELECT st.current_blob, cc.lineage_id,
    max(CASE cc.state WHEN 'unchanged' THEN 0 WHEN 'cosmetic' THEN 1 ELSE 2 END) AS severity,
    bool_or(cc.customized) AS customized
FROM copy_changes cc JOIN copy_staleness st USING (repo, path, lineage_id)
GROUP BY st.current_blob, cc.lineage_id
"""

# One row per copied text and lineage: stale when any file is, not behind when no file
# holding a version missed a text release.
TEXT_STALENESS_SQL = """
SELECT current_blob, lineage_id, bool_or(copy_state = 'stale') AS stale,
    bool_and(skill_md_versions_behind = 0) AS not_behind
FROM copy_staleness GROUP BY current_blob, lineage_id
"""

# Query Q11.21, see code_flow/17_summary_tables.md. Each measure: (name, old SQL
# over the old folder's file, new SQL over the views, note). Shares only, and
# only where the labels mean the same thing.
OLD_MEASURES: tuple[tuple[str, str, str, str], ...] = (
    ("share_texts_registry_family",
     "SELECT avg((family_kind = 'registry')::INT) FROM read_parquet('{old}/g1_families.parquet')",
     "SELECT avg((family_kind = 'source')::INT) FROM families",
     "Old: every text of the hand-picked list, any language, family_kind registry. "
     "New: English texts, family_kind source; copier_seen is a kind of its own."),
    ("share_texts_no_source",
     "SELECT avg((family_kind IN ('independent', 'singleton'))::INT) "
     "FROM read_parquet('{old}/g1_families.parquet')",
     "SELECT avg((family_kind = 'no_source')::INT) FROM families",
     "Old: independent plus singleton, all languages. New: no_source, English only."),
    ("share_texts_unchanged",
     "SELECT avg((state = 'unchanged')::INT) FROM read_parquet('{old}/g2_copy_summary.parquet')",
     f"SELECT avg((severity = 0)::INT) FROM ({TEXT_CHANGES_SQL})",
     "One row per copied text and lineage on both sides; a new text takes the most severe "
     "state of its files (current text, stage 9a). Not like for like: old near links are "
     "never unchanged, new near texts often are, and the new run has more exact copies."),
    ("share_texts_substantive",
     "SELECT avg((state = 'substantive')::INT) FROM read_parquet('{old}/g2_copy_summary.parquet')",
     f"SELECT avg((severity = 2)::INT) FROM ({TEXT_CHANGES_SQL})",
     "Per text on both sides (see share_texts_unchanged)."),
    ("share_texts_customized",
     "SELECT avg(customized::INT) FROM read_parquet('{old}/g2_copy_summary.parquet')",
     f"SELECT avg(customized::INT) FROM ({TEXT_CHANGES_SQL})",
     "Per text; a new text is customised when any of its files is."),
    ("share_substantive_registry_update",
     "SELECT share_substantive FROM read_parquet('{old}/g2_change_profile.parquet') "
     "WHERE population = 'registry_update'",
     "SELECT share_substantive FROM change_profile WHERE population = 'registry_update'",
     "Same population name; new registries are chosen by the star rule, copiers excluded."),
    ("share_substantive_copy_local_edit",
     "SELECT share_substantive FROM read_parquet('{old}/g2_change_profile.parquet') "
     "WHERE population = 'copy_local_edit'",
     "SELECT share_substantive FROM change_profile WHERE population = 'copy_local_edit'",
     "Same population name."),
    ("share_texts_not_behind",
     "SELECT avg((versions_behind = 0)::INT) FROM read_parquet('{old}/g3_copy_staleness.parquet') "
     "WHERE versions_behind IS NOT NULL",
     f"SELECT avg(not_behind::INT) FROM ({TEXT_STALENESS_SQL}) WHERE not_behind IS NOT NULL",
     "Text versions only (the old study had no package lag). Per text; a new text is not "
     "behind when none of its files is."),
    ("share_texts_stale",
     "SELECT avg(stale::INT) FROM read_parquet('{old}/g3_copy_staleness.parquet')",
     f"SELECT avg(stale::INT) FROM ({TEXT_STALENESS_SQL})",
     "Per text; a new text is stale when any of its files is. Old: days since the first "
     "missed release over 30. New: time lag over STALE_AFTER_DAYS, text or package."),
    ("share_events_update",
     "SELECT avg((event_kind = 'update')::INT) FROM read_parquet('{old}/g3_sync_events.parquet')",
     "SELECT avg((event_kind = 'update')::INT) FROM sync_events",
     "Share of sync events that are updates. The old study had 283 (31) and 1,111 (100) "
     "events; the new history holds every copy event, so the update share is far lower."),
)  # fmt: skip


def _scalar(con: duckdb.DuckDBPyConnection, sql: str) -> float | None:
    """One number from one query; None when the query fails or finds nothing."""
    try:
        rows = con.execute(sql).fetchall()
    except duckdb.Error:
        return None
    if not rows or rows[0][0] is None:
        return None
    return round(float(rows[0][0]), 3)


def old_genealogy_roots() -> list[tuple[str, Path]]:
    """The old study folders on disk (label, folder), those with ``g1_families``."""
    return [
        (label, folder)
        for label, folder in settings.OLD_GENEALOGY_DIRS.items()
        if (folder / "g1_families.parquet").is_file()
    ]


def compare_with_old_genealogy(dev: bool) -> pd.DataFrame | None:
    """Shares of the old 31- and 100-registry study next to this run's.

    Columns ``measure``, ``old_31_or_100`` (for example ``31: 0.027; 100:
    0.104``), ``new`` and ``note`` (what differs between the two). Returns
    None when no old folder is on disk. A measure is kept only when both sides
    have a number. Old files are only read.
    """
    roots = old_genealogy_roots()
    if not roots:
        return None
    con = open_views(read_inputs(dev))
    rows = []
    for measure, old_sql, new_sql, note in OLD_MEASURES:
        old = [(label, _scalar(con, old_sql.format(old=folder))) for label, folder in roots]
        old = [(label, value) for label, value in old if value is not None]
        new = _scalar(con, new_sql)
        if old and new is not None:
            shown = "; ".join(f"{label}: {value:.3f}" for label, value in old)
            rows.append({"measure": measure, "old_31_or_100": shown, "new": new, "note": note})
    return pd.DataFrame(rows, columns=["measure", "old_31_or_100", "new", "note"])


# Step 7: save and print


def write_tables(tables: dict[str, pd.DataFrame], out_dir: Path) -> None:
    """Write each frame to ``out_dir / "{name}.csv"`` with a header and no index."""
    out_dir.mkdir(parents=True, exist_ok=True)
    for name, frame in tables.items():
        frame.to_csv(out_dir / f"{name}.csv", index=False)


def output_paths(dev: bool) -> list[Path]:
    """The CSVs a run always writes (not the optional old-study comparison)."""
    return [settings.results_dir(dev) / f"{name}.csv" for name in TABLE_NAMES]


def save_outputs(tables: dict[str, pd.DataFrame], dev: bool) -> None:
    """Write the tables into ``results_dir(dev)``."""
    write_tables(tables, settings.results_dir(dev))


def print_tables(tables: dict[str, pd.DataFrame], rows: int = 6) -> None:
    """Print each table's name, size and first rows."""
    with pd.option_context("display.width", 200, "display.max_columns", 30):
        for name, frame in tables.items():
            print(f"\n## {name} ({len(frame)} rows)")
            print(frame.head(rows).to_string(index=False))


def headline_numbers(tables: dict[str, pd.DataFrame]) -> dict[str, object]:
    """The RQ1-RQ3 headline numbers, read from the tables."""
    kinds = tables["rq1_family_kinds"].set_index("family_kind")
    states = tables["rq3_copy_states"]
    arrival_states = states.loc[(states["split"] == "arrival_group") & (states["group"] == "all")]
    stale = arrival_states.loc[arrival_states["state"] == "stale", "share_files"]
    changes = tables["rq2_change_states"]
    all_changes = changes.loc[changes["arrival_group"] == "all"].set_index("state")
    return {
        "copy files": int(tables["rq1_arrival_groups"].iloc[0]["files"]),
        "share of texts in source families": _cell(kinds, "source", "share_texts"),
        "share of files in source families": _cell(kinds, "source", "share_files"),
        "share of copies changed substantively": _cell(all_changes, "substantive", "share_files"),
        "share of copy files stale": float(stale.iloc[0]) if len(stale) else None,
    }


def _cell(frame: pd.DataFrame, row: str, column: str) -> float | None:
    """One value of an indexed frame, None when the row is missing."""
    return float(frame.loc[row, column]) if row in frame.index else None


def main() -> None:
    """Run stage 11: ``--dev``, ``--force``."""
    args = build_arg_parser("Write the RQ1-RQ3 summary tables (stage 11).").parse_args()
    if outputs_exist(output_paths(args.dev)) and not args.force:
        print("skip: stage 11 tables exist; pass --force to rebuild")
        return
    started = time.perf_counter()
    # Step 1: read inputs (fails with the builder of any missing input).
    read_inputs(args.dev)
    # Step 2-5: RQ1, RQ2, RQ3 and scope tables.
    tables = {
        **rq1_family_tables(args.dev),
        **rq2_change_tables(args.dev),
        **rq3_staleness_tables(args.dev),
        **scope_tables(args.dev),
    }
    # Step 6: the old study, when its folders are on disk.
    old = compare_with_old_genealogy(args.dev)
    if old is not None:
        tables["compare_old_genealogy"] = old
    # Step 7: save and print.
    save_outputs(tables, args.dev)
    print_tables(tables)
    print_summary(
        "\nstage 11 summary tables",
        {
            **headline_numbers(tables),
            "tables written": len(tables),
            "old study compared": old is not None,
            "folder": settings.results_dir(args.dev),
            "seconds": round(time.perf_counter() - started, 1),
        },
    )


if __name__ == "__main__":
    main()
