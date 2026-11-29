"""Read-only analysis of stage 10: cutoff sensitivity and why copies go stale.

Reads ``copy_staleness``, ``copy_files``, ``lineages``, ``repo_roles_final`` and
``sync_events`` (stage 10 and earlier) and the GitSkills ``artifacts`` dates.
Writes nothing; prints the tables behind the sections "Effect (full run)"
(cutoff table) and "Why copies go stale (full run)" of
docs/skill_genealogy/design/16_staleness.md. The figures are associations,
not causes.

The cutoff table needs no rerun of stage 10: A47 is a function of the saved
versions behind and ``time_lag_days``, so any ``--stale-days`` value is
derived from one output.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/16_why_stale.py``
with ``--dev`` and ``--cutoffs 30,60,90,180`` (the default).
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

import duckdb

sys.path.insert(0, str(Path(__file__).resolve().parents[3] / "src"))
from skill_genealogy import settings  # noqa: E402

# States A47 sets before the cutoff is looked at.
FIXED_STATES = ("removed", "orphaned", "predates_registry", "diverged", "unknown")
# The registry that holds about 28% of measured copies; shares are also given without it.
BIGGEST_REGISTRY = "sickn33/agentic-awesome-skills"


def state_at(cutoff: int) -> str:
    """SQL for the A47 state at another stale cutoff."""
    fixed = ", ".join(f"'{state}'" for state in FIXED_STATES)
    return f"""case when copy_state in ({fixed}) then copy_state
        when behind_n = 0 then 'up_to_date'
        when time_lag_days > {cutoff} then 'stale' else 'behind' end"""


def connect(dev: bool) -> duckdb.DuckDBPyConnection:
    """Views ``s`` (every copy file) and ``base`` (copies holding a version)."""
    folder = settings.data_dir(dev)
    con = duckdb.connect()
    con.sql(f"""create view s as select *,
        coalesce(skill_md_versions_behind, 0) + coalesce(package_versions_behind, 0) behind_n,
        least(coalesce(first_missed_release, first_missed_package),
              coalesce(first_missed_package, first_missed_release)) first_miss
        from '{folder / "copy_staleness.parquet"}'""")
    con.sql(f"""create view base as
        select s.*, s.copy_state = 'stale' is_stale, s.behind_n > 0 is_behind,
            c.same_owner_as_registry, l.version_count, r.stars
        from s
        join '{folder / "copy_files.parquet"}' c using (repo, path, lineage_id)
        join '{folder / "lineages.parquet"}' l using (lineage_id)
        left join '{folder / "repo_roles_final.parquet"}' r on r.repo = s.repo
        where s.copy_state in ('up_to_date', 'behind', 'stale')""")
    con.sql(f"""create view updated as select distinct repo, path
        from '{folder / "sync_events.parquet"}' where event_kind = 'update'""")
    return con


def show(con: duckdb.DuckDBPyConnection, title: str, query: str) -> None:
    print(f"\n## {title}")
    con.sql(query).show(max_width=200)


def cutoff_tables(con: duckdb.DuckDBPyConnection, cutoffs: list[int]) -> None:
    for cutoff in cutoffs:
        show(
            con,
            f"states at a {cutoff}-day cutoff",
            f"""
            select {state_at(cutoff)} state, count(*) files,
                round(100 * count(*) / sum(count(*)) over (), 1) pct
            from s group by 1 order by 2 desc""",
        )
    shares = ", ".join(
        f"round(100 * avg(({state_at(c)} = 'stale')::int), 1) \"{c}d\"" for c in cutoffs
    )
    for column in ("arrival_group", "link"):
        show(
            con,
            f"stale % by {column} and cutoff",
            f"select {column}, count(*) files, {shares} from s group by 1 order by 2 desc",
        )


def reason_tables(con: duckdb.DuckDBPyConnection) -> None:
    show(
        con,
        "copies holding a version",
        """
        select count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct from base""",
    )
    show(
        con,
        "did the copy change after the registry moved on? (behind or stale)",
        """
        select case when stopped_changing_at is null then 'no history date'
            when stopped_changing_at < first_miss then 'frozen before the first miss'
            else 'edited after a missed release' end k,
            count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct
        from base where is_behind group by 1 order by 2 desc""",
    )
    show(
        con,
        "ever took a registry update (copies with history)",
        """
        select u.repo is not null ever_updated, count(*) copies,
            round(100 * avg(is_stale::int), 1) stale_pct
        from base b left join updated u using (repo, path)
        where current_basis = 'history' group by 1""",
    )
    show(
        con,
        "registry pace: lineage versions",
        """
        select case when version_count <= 2 then '1-2' when version_count <= 5 then '3-5'
            when version_count <= 15 then '6-15' when version_count <= 50 then '16-50'
            else '50+' end versions,
            count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct,
            median(time_lag_days) filter (where is_behind) median_lag
        from base group by 1 order by min(version_count)""",
    )
    show(
        con,
        "pace x exposure (stale %; exposure = as-of - held release)",
        """
        select case when version_count <= 2 then '1-2' when version_count <= 5 then '3-5'
            else '6+' end versions,
            round(100 * avg(is_stale::int) filter (where d < 90), 1) "<3m",
            round(100 * avg(is_stale::int) filter (where d between 90 and 179), 1) "3-6m",
            round(100 * avg(is_stale::int) filter (where d >= 180), 1) "6m+"
        from (select *, date_diff('day', held_release_date, as_of_date) d from base)
        group by 1 order by min(version_count)""",
    )
    show(
        con,
        "registries with the most copies",
        """
        select split_part(lineage_id, '::', 1) registry, count(*) copies,
            round(100 * avg(is_stale::int), 1) stale_pct,
            median(time_lag_days) filter (where is_behind) median_lag
        from base group by 1 order by 2 desc limit 12""",
    )
    show(
        con,
        "arrival, with and without the biggest registry",
        f"""
        select arrival_group, count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct,
            round(100 * avg(is_stale::int) filter (
                where lineage_id not like '{BIGGEST_REGISTRY}::%'), 1) without_biggest
        from base group by 1 order by 2 desc""",
    )
    show(
        con,
        "stale copies by copies per repo",
        """
        with r as (select repo, count(*) copies, sum(is_stale::int) stale from base group by 1)
        select case when copies = 1 then '1' when copies <= 10 then '2-10'
            when copies <= 100 then '11-100' when copies <= 500 then '101-500'
            else '500+' end k,
            count(*) repos, sum(copies) copies, sum(stale) stale,
            round(100 * sum(stale) / sum(sum(stale)) over (), 1) pct_of_all_stale
        from r group by 1 order by min(copies)""",
    )
    show(
        con,
        "same owner as the registry",
        """
        select same_owner_as_registry, count(*) copies,
            round(100 * avg(is_stale::int), 1) stale_pct from base group by 1""",
    )
    show(
        con,
        "repo stars",
        """
        select case when stars is null then 'n/a' when stars = 0 then '0'
            when stars < 10 then '1-9' when stars < 100 then '10-99' else '100+' end stars,
            count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct
        from base group by 1 order by min(stars) nulls last""",
    )
    show(
        con,
        "exact vs modified copies",
        """
        select held_basis, count(*) copies, round(100 * avg(is_stale::int), 1) stale_pct
        from base group by 1""",
    )
    show(
        con,
        "what stale copies missed (text side)",
        """
        select case when missed_commands > 0 or missed_network > 0 or missed_scripts > 0
                then 'added commands, network or scripts'
            when missed_substantive > 0 then 'other substantive edit'
            else 'minor edits only' end k,
            count(*) copies, round(100 * count(*) / sum(count(*)) over (), 1) pct
        from base where is_stale group by 1 order by 2 desc""",
    )
    con.sql(f"""create temp table repo_last as select repo_full_name repo,
        max(last_commit_at::timestamptz) repo_last
        from '{settings.ARTIFACTS_GLOB}' group by 1""")
    show(
        con,
        "stale copies: did the repo commit any skill after the first miss?",
        """
        select case when r.repo_last is null then 'unknown'
            when r.repo_last > b.first_miss then 'repo active after the miss'
            else 'repo quiet since before the miss' end k,
            count(*) copies, round(100 * count(*) / sum(count(*)) over (), 1) pct
        from base b left join repo_last r using (repo) where is_stale group by 1 order by 2 desc""",
    )


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--dev", action="store_true", help="read the dev outputs")
    parser.add_argument("--cutoffs", default="30,60,90,180", help="stale cutoffs in days")
    args = parser.parse_args()
    con = connect(args.dev)
    cutoff_tables(con, [int(c) for c in args.cutoffs.split(",")])
    reason_tables(con)


if __name__ == "__main__":
    main()
