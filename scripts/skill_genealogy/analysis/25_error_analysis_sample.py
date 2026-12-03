"""Read-only: draw the error analysis sheet, a seeded sample of cases for each known failure mode.

Each case type picks copies where the pipeline is most likely to be wrong, so a person can
open the copy and its registry source on GitHub and judge the pipeline's label. The sheet
has blank ``verdict`` and ``note`` columns; ``verdict`` takes only ``correct``, ``wrong``
or ``unsure``. The case types and what each verdict means are in
docs/skill_genealogy/ERROR_ANALYSIS.md.

Only copies still online (``copy_files.presence = 'present'``) are drawn, so every link
can be opened. The sample is fixed by ``--seed``: rows are ordered by an md5 hash of the
seed and the copy's repo and path, so the same tables always give the same sheet.

Reads src/data/skill_genealogy/{copy_files,copy_staleness,copy_folder_changes,
registry_hubs}.parquet. Writes results/skill_genealogy/error_analysis_sheet.csv (or --out).

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/25_error_analysis_sample.py``
"""

from __future__ import annotations

import argparse
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
OUT = ROOT / "results" / "skill_genealogy" / "error_analysis_sheet.csv"

SEED = 2026
PER_TYPE = 3
# Candidates per case type before the seeded draw: the most doubtful rows by the
# type's own measure (lowest link_similarity first: MinHash Jaccard for `near`,
# containment for `near_contained`), so the sheet tests the edge, not the
# typical case.
POOL = 500

# case_type -> (question for the rater, SQL for the candidate rows, doubt column or None).
# Every query returns repo, path, lineage_id, link, link_similarity, copy_state, detail.
# With a doubt column, the draw is from the POOL rows lowest on it; without one, from all rows.
CASES: dict[str, tuple[str, str, str | None]] = {
    "near_contained_low_containment": (
        "Is the copy the registry skill (or a file that holds it), not a different skill?",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  'containment ' || round(f.link_similarity, 3) AS detail
           FROM present f LEFT JOIN staleness s USING (repo, path, lineage_id)
           WHERE f.link = 'near_contained'""",
        'link_similarity',
    ),
    "near_at_threshold": (
        "Is the copy the same skill, not a different skill built from the same template?",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  'Jaccard ' || round(f.link_similarity, 3) AS detail
           FROM present f LEFT JOIN staleness s USING (repo, path, lineage_id)
           WHERE f.link = 'near'""",
        'link_similarity',
    ),
    "stale_cosmetic_only": (
        "Does the copy really lack the newer release, and is the label 'stale' fair? "
        "Say in the note whether the missed change matters to what the agent does.",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  'holds v' || s.held_seq || ' of v' || s.latest_seq || ', '
                  || s.days_stale || ' days stale, 0 substantive misses' AS detail
           FROM present f JOIN staleness s USING (repo, path, lineage_id)
           WHERE s.copy_state = 'stale' AND coalesce(s.missed_substantive, 0) = 0""",
        None,
    ),
    "dated_before_release": (
        "Is the registry the source of this text (correct), or did this repo have it first (wrong)?",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  'copy first seen ' || f.first_commit_date::DATE || ', origin release '
                  || f.origin_date::DATE AS detail
           FROM present f LEFT JOIN staleness s USING (repo, path, lineage_id)
           WHERE f.copied_before_release""",
        None,
    ),
    "unclear_registry_root": (
        "Is the root registry the place the skill was written (correct), or a collector (wrong)?",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  'root ' || f.root_lineage AS detail
           FROM present f LEFT JOIN staleness s USING (repo, path, lineage_id)
           WHERE split_part(f.root_lineage, '::', 1) IN
                 (SELECT repo FROM hubs WHERE registry_kind = 'unclear')""",
        None,
    ),
    "new_risky_script": (
        "Does the script really gain this capability (correct), not only in a comment or string (wrong)?",
        """SELECT f.repo, f.path, f.lineage_id, f.link, f.link_similarity, s.copy_state,
                  c.file_path || ': ' || array_to_string(c.new_risk_flags, ', ') AS detail
           FROM present f
           JOIN folders c USING (repo, path)
           LEFT JOIN staleness s USING (repo, path, lineage_id)
           WHERE c.target = 'origin' AND c.result IN ('added', 'modified')
             AND len(c.new_risk_flags) > 0""",
        None,
    ),
}

COLUMNS = ["case_id", "case_type", "question", "repo", "path", "lineage_id", "link",
           "link_similarity", "copy_state", "detail", "copy_url", "source_url",
           "verdict", "note"]


def copy_url(repo: str, path: str) -> str:
    return f"https://github.com/{repo}/blob/HEAD/{path}"


def source_url(lineage_id: str) -> str:
    """lineage_id is ``owner/repo::folder``; link to the folder on the default branch."""
    repo, _, folder = lineage_id.partition("::")
    return f"https://github.com/{repo}/tree/HEAD/{folder}" if folder else f"https://github.com/{repo}"


def open_views(con: duckdb.DuckDBPyConnection, data: Path) -> None:
    def t(name: str) -> str:
        return f"read_parquet('{data / name}.parquet')"

    con.execute(f"CREATE OR REPLACE VIEW present AS SELECT * FROM {t('copy_files')} "
                "WHERE presence = 'present'")
    con.execute(f"CREATE OR REPLACE VIEW staleness AS SELECT * FROM {t('copy_staleness')}")
    con.execute(f"CREATE OR REPLACE VIEW folders AS SELECT * FROM {t('copy_folder_changes')}")
    con.execute(f"CREATE OR REPLACE VIEW hubs AS SELECT * FROM {t('registry_hubs')}")


def build_sheet(data: Path, seed: int = SEED, per_type: int = PER_TYPE, pool: int = POOL) -> pd.DataFrame:
    con = duckdb.connect()
    open_views(con, data)
    parts = []
    for case_type, (question, sql, doubt) in CASES.items():
        # One row per copy (a copy with two risky scripts counts once), then the seeded draw.
        edge = (f"SELECT * FROM one ORDER BY {doubt}, repo, path LIMIT {int(pool)}"
                if doubt else "SELECT * FROM one")
        rows = con.execute(f"""
            WITH c AS ({sql}), one AS (
                SELECT * FROM c QUALIFY row_number() OVER (PARTITION BY repo, path ORDER BY detail) = 1),
            edge AS ({edge})
            SELECT * FROM edge
            ORDER BY md5('{int(seed)}' || '|' || repo || '|' || path)
            LIMIT {int(per_type)}""").df()
        rows.insert(0, "question", question)
        rows.insert(0, "case_type", case_type)
        parts.append(rows)
    con.close()
    sheet = pd.concat(parts, ignore_index=True)
    sheet["copy_url"] = [copy_url(r, p) for r, p in zip(sheet["repo"], sheet["path"])]
    sheet["source_url"] = [source_url(x) for x in sheet["lineage_id"]]
    sheet["verdict"] = ""
    sheet["note"] = ""
    sheet.insert(0, "case_id", [f"E{i + 1:02d}" for i in range(len(sheet))])
    return sheet[COLUMNS]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA, help="folder with the stage tables")
    parser.add_argument("--out", type=Path, default=OUT, help="CSV to write")
    parser.add_argument("--seed", type=int, default=SEED)
    parser.add_argument("--per-type", type=int, default=PER_TYPE)
    args = parser.parse_args()
    if args.out.exists():
        old = pd.read_csv(args.out, keep_default_na=False)
        if (old["verdict"].astype(str).str.strip() != "").any():
            raise SystemExit(f"{args.out} already has verdicts; move it before drawing a new sheet.")
    sheet = build_sheet(args.data, args.seed, args.per_type)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    sheet.to_csv(args.out, index=False)
    print(sheet.groupby("case_type", sort=False).size().to_string())
    print(f"wrote {len(sheet)} cases to {args.out}")


if __name__ == "__main__":
    main()
