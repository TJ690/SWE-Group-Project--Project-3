"""Read-only numbers quoted in the presentation deck that no stage 11 table holds.

Reads the stage tables in src/data/skill_genealogy/ and the registry texts. Writes
nothing. RQ2 and RQ3 numbers use present copies (``copy_files.presence =
'present'``), as the stage 11 tables do; RQ1 numbers use every copy file.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/18_presentation_numbers.py``
"""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
WORKTREE = "obra/superpowers::skills/using-git-worktrees"
NPX_RULE = "Bash(npx agent-browser"


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def show(con, title: str, sql: str) -> None:
    print(f"\n== {title}")
    print(con.execute(sql).df().to_string(index=False))


def main() -> None:
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    con.execute(f"CREATE VIEW cf AS SELECT * FROM {t('copy_files')}")
    con.execute(f"CREATE VIEW st AS SELECT * FROM {t('copy_staleness')}")
    con.execute(f"CREATE VIEW lv AS SELECT * FROM {t('lineage_versions')}")
    con.execute(f"CREATE VIEW li AS SELECT * FROM {t('lineages')}")
    con.execute("CREATE TEMP TABLE p AS SELECT st.*, cf.repo AS r FROM st JOIN cf USING (repo, path) "
                "WHERE cf.presence = 'present'")
    behind = "copy_state IN ('behind', 'stale')"

    show(con, "RQ1: copy texts among English texts outside the registries", f"""
        WITH eng AS (SELECT file_sha FROM {t('skill_language')} WHERE is_english
                     EXCEPT SELECT file_sha FROM {t('families')} WHERE registry_self)
        SELECT *, round(copy_texts / english_texts, 4) share FROM
            (SELECT (SELECT count(*) FROM eng) english_texts,
                    (SELECT count(DISTINCT file_sha) FROM cf SEMI JOIN eng USING (file_sha)) copy_texts)""")
    show(con, "RQ1: copy files by link (all copy files)", """
        SELECT link, count(*) files, round(count(*) / sum(count(*)) OVER (), 4) share
        FROM cf GROUP BY 1 ORDER BY 2 DESC""")
    show(con, "RQ1: lineages re-hosted from another registry", """
        SELECT *, round(rehosted / lineages, 4) share FROM (SELECT count(*) lineages,
            count(*) FILTER (WHERE copied_from IS NOT NULL) rehosted FROM li WHERE is_english)""")

    show(con, "Worktree: present copies by held version (live states)", f"""
        SELECT held_seq, count(*) files, count(DISTINCT r) repos FROM p
        WHERE lineage_id = '{WORKTREE}' AND copy_state IN ('stale', 'behind', 'up_to_date')
        GROUP BY 1 ORDER BY 1""")
    show(con, "Worktree: releases", f"""
        SELECT version_seq, strftime(release_date, '%Y-%m-%d') released FROM lv
        WHERE lineage_id = '{WORKTREE}' ORDER BY 1""")
    show(con, "Worktree: copy files by link (all copy files)", f"""
        SELECT link, count(*) files FROM cf WHERE lineage_id = '{WORKTREE}' GROUP BY 1 ORDER BY 2 DESC""")

    con.execute(f"""CREATE TEMP TABLE npx AS SELECT lv.lineage_id, lv.version_seq FROM lv
        JOIN read_parquet('{DATA}/registry_history/registry_history_texts.parquet') x ON x.sha = lv.blob
        WHERE x.text LIKE '%{NPX_RULE}%'""")
    show(con, "npx agent-browser: present live copies holding a version with the rule", """
        SELECT count(*) files, count(DISTINCT r) repos, count(DISTINCT lineage_id) lineages FROM p
        SEMI JOIN npx ON npx.lineage_id = p.lineage_id AND npx.version_seq = p.held_seq
        WHERE copy_state IN ('stale', 'behind', 'up_to_date')""")

    show(con, "RQ2: present copies that added Bash to allowed-tools", f"""
        SELECT count(*) files, count(DISTINCT c.repo) repos FROM {t('copy_changes')} c
        SEMI JOIN (SELECT repo, path FROM cf WHERE presence = 'present') USING (repo, path)
        WHERE len(list_filter(allowed_tools_added, lambda x: x LIKE 'Bash%')) > 0""")

    show(con, "RQ3: present copies missing a network or script change", f"""
        SELECT count(*) FILTER (WHERE missed_network > 0) network,
               count(*) FILTER (WHERE missed_scripts > 0 OR missed_script_updates > 0) script,
               count(*) FILTER (WHERE missed_risky) risky, count(*) behind_or_stale
        FROM p WHERE {behind}""")
    show(con, "RQ3: copies of skills that changed, on the latest release", """
        SELECT count(*) files, round(avg((copy_state = 'up_to_date')::INT), 4) share_up_to_date
        FROM p JOIN li USING (lineage_id) WHERE li.version_count > 1""")

    show(con, "Sources: 8 registries copied into the most repos (present copies)", f"""
        SELECT li.repo AS registry, count(DISTINCT p.r) repos, count(*) files,
               round(avg(({behind})::INT), 3) behind, round(avg((copy_state = 'up_to_date')::INT), 3) up_to_date,
               round(avg(coalesce(missed_risky, false)::INT), 3) missed_risky
        FROM p JOIN li USING (lineage_id)
        GROUP BY 1 ORDER BY repos DESC LIMIT 8""")
    show(con, "Sources: per-registry releases per copied skill (one row per lineage)", f"""
        WITH top AS (SELECT li.repo, count(DISTINCT p.r) repos FROM p JOIN li USING (lineage_id)
                     GROUP BY 1 ORDER BY 2 DESC LIMIT 8)
        SELECT li.repo, round(avg(li.version_count), 1) releases_per_skill
        FROM li SEMI JOIN (SELECT DISTINCT lineage_id FROM p) USING (lineage_id)
        WHERE li.repo IN (SELECT repo FROM top) GROUP BY 1""")
    show(con, "Sources: all present copies", f"""
        SELECT round(avg(li.version_count), 1) releases_per_copy, count(DISTINCT p.r) repos, count(*) files,
               round(avg(({behind})::INT), 3) behind, round(avg((copy_state = 'up_to_date')::INT), 3) up_to_date,
               round(avg(coalesce(missed_risky, false)::INT), 3) missed_risky
        FROM p JOIN li USING (lineage_id)""")

    show(con, "Staleness by link (present copies)", f"""
        SELECT link, count(*) files, round(avg(({behind})::INT), 3) behind_or_stale,
               median(days_stale) FILTER (WHERE copy_state = 'stale') median_days_stale
        FROM p GROUP BY 1 ORDER BY 2 DESC""")
    show(con, "Staleness by arrival (present copies)", f"""
        SELECT arrival_group, count(DISTINCT r) repos, count(*) files,
               round(avg(({behind})::INT), 3) behind_or_stale,
               round(avg(coalesce(missed_risky, false)::INT), 3) missed_risky
        FROM p GROUP BY 1 ORDER BY files""")

    show(con, "Line check: dropped links by reason", f"""
        SELECT reason, count(*) rows, count(DISTINCT file_sha) texts FROM {t('links_dropped')} GROUP BY 1""")


if __name__ == "__main__":
    main()
