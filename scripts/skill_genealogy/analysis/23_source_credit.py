"""Read-only: do copies say where they came from?

A copy has no field for its source, so the only record is what its text says. For copy
files in repos still online that do not belong to the registry's owner, this reports:

- Q10.19 how many copies came from a registry that had itself copied the skill from
  another registry (``lineage_id`` differs from ``root_lineage``), so the place they
  were copied from is not where the skill was written;
- Q10.20 how many current SKILL.md texts name their source: the registry they were
  copied from (``owner/repo``), the original registry, any GitHub link, or a front
  matter field such as ``source:``, ``author:`` or ``repository:``.

The text test is a plain substring match, lower-cased; a README or LICENSE file next
to the SKILL.md is not read, so the share is a lower bound for "credits the source
somewhere in the repo". Most ``source:`` or ``author:`` lines are inherited
unchanged from the registry text and name no repo (``source: community``), so only the
``owner/repo`` share measures credit. Queries Q10.19-Q10.20 in
docs/skill_genealogy/code_flow/16_staleness.md.
Writes nothing.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/23_source_credit.py``
"""

from __future__ import annotations

from pathlib import Path

import duckdb

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
REGISTRY_TEXTS = DATA / "registry_history" / "registry_history_texts.parquet"
COPY_TEXTS = DATA / "copied_skill_history" / "copied_skill_history_texts.parquet"
FIELD = r"(?m)^\s*(source|author|authors|repository|repo|homepage|origin|credits?)\s*:"


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def main() -> None:
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8; SET preserve_insertion_order = false")

    con.execute(f"""
        CREATE TEMP TABLE c AS
        SELECT cf.repo, cf.path,
               lower(split_part(cf.lineage_id, '::', 1)) AS src,
               lower(split_part(cf.root_lineage, '::', 1)) AS root_src,
               cf.lineage_id <> cf.root_lineage AS via_rehost,
               s.current_blob
        FROM {t("copy_files")} cf JOIN {t("copy_staleness")} s USING (repo, path)
        WHERE cf.presence = 'present' AND NOT coalesce(cf.same_owner_as_registry, false)""")

    # Q10.19: copied from a registry that was not the skill's original source.
    print("\n== Q10.19 Copied from the original registry, or from one that re-hosted it")
    print(
        con.execute("""
        SELECT CASE WHEN via_rehost THEN 'from a re-hosting registry'
                    ELSE 'from the original registry' END copied_from,
               count(*) copies, count(DISTINCT repo) repos,
               round(100.0 * count(*) / sum(count(*)) OVER (), 1) pct
        FROM c GROUP BY 1 ORDER BY 2 DESC""")
        .df()
        .to_string(index=False)
    )

    # Q10.20: does the current text name its source?
    con.execute(f"""
        CREATE TEMP TABLE x AS
        SELECT c.*, lower(coalesce(h.text, r.text)) AS txt
        FROM c
        LEFT JOIN read_parquet('{COPY_TEXTS}') h ON h.sha = c.current_blob
        LEFT JOIN read_parquet('{REGISTRY_TEXTS}') r ON r.sha = c.current_blob""")
    print("\n== Q10.20 Does the copy's SKILL.md name where it came from?")
    print(
        con.execute(f"""
        WITH f AS (
            SELECT repo, txt IS NOT NULL AS has_text,
                   contains(txt, src) AS names_src,
                   contains(txt, root_src) AS names_root,
                   contains(txt, 'github.com/') AS any_github,
                   regexp_matches(txt, '{FIELD}') AS source_field
            FROM x)
        SELECT count(*) FILTER (WHERE has_text) copies_with_text,
               round(100.0 * avg(names_src::INT) FILTER (WHERE has_text), 1) pct_names_registry,
               round(100.0 * avg((names_src OR names_root)::INT) FILTER (WHERE has_text), 1)
                   pct_names_registry_or_original,
               round(100.0 * avg(any_github::INT) FILTER (WHERE has_text), 1) pct_any_github_link,
               round(100.0 * avg(source_field::INT) FILTER (WHERE has_text), 1) pct_source_field,
               round(100.0 * avg((names_src OR names_root OR source_field)::INT)
                     FILTER (WHERE has_text), 1) pct_any_credit
        FROM f""")
        .df()
        .T.to_string(header=False)
    )


if __name__ == "__main__":
    main()
