"""Draw the seeded hand review sample: 150 cases that check the rules behind RQ1-RQ3.

Read-only on the stage tables. Each case type checks one rule the report relies on,
and each case stores the two texts to compare, so the review app needs no database:

| case type         | rule checked                                   | result checked     | n  |
|-------------------|------------------------------------------------|--------------------|----|
| ``link_near``       | MinHash Jaccard >= 0.80 makes a copy           | RQ1 near links     | 20 |
| ``link_contained``  | containment >= 0.80 makes a copy               | RQ1 contained      | 20 |
| ``names_source``    | the text holds the registry's ``owner/repo``   | RQ1 names source   | 20 |
| ``copy_change``     | 5% of body lines; command and network patterns | RQ2 change states  | 30 |
| ``risky_script``    | regex risk flags on a script the copy added    | RQ2 risky scripts  | 15 |
| ``held_version``    | the closest earlier version is the one held    | RQ3 stale, behind  | 15 |
| ``registry_update`` | fix rule; 5% rule; command/network/script      | RQ3 missed updates | 30 |

Each type is split into strata (column ``stratum``) so the rule's edge and both of its
answers get cases: for the two link types half the cases come from the 500 links with
the lowest score. Only copies still online (``copy_files.presence = 'present'``) are drawn.
Rows are ordered by an md5 hash of the seed and the case key, so the same tables and
seed always give the same sample.

What the code decided is stored in ``rule_*`` columns for the later comparison; the
app hides them unless the question is about that decision (the risk flags of a script).

Writes results/skill_genealogy/hand_review/sample.parquet and a text-free sample.csv.
It refuses to overwrite the sample once any answers file exists.

Run: ``.venv/bin/python hand_review/draw_sample.py``  (--seed 2026)
"""

from __future__ import annotations

import argparse
import importlib.util
import sys
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "src" / "data" / "skill_genealogy"
OUT = ROOT / "results" / "skill_genealogy" / "hand_review"
FIX_RULE = ROOT / "scripts" / "skill_genealogy" / "analysis" / "19_missed_fixes.py"
SEED = 2026
EDGE_POOL = 500  # the lowest-scoring links the edge stratum draws from
NAMES_POOL = 2000  # copies whose text is read for the names_source rule
TEXT_FILES = [
    DATA / "copied_skill_history" / "copied_skill_history_texts.parquet",
    DATA / "registry_history" / "registry_history_texts.parquet",
]
# The dataset holds one text per distinct file_sha: the fallback for a copy text that the
# history download does not have (a link made on the dataset's text).
DATASET = ROOT / "src" / "data" / "gitskills_data" / "data" / "artifacts" / "*.parquet"
SCRATCH = ROOT / "src" / "data" / "skill_genealogy" / "duckdb_temp"


def _fix_rule():
    """FIX_PATTERN and BULK_SKILLS from the missed-fix script itself, so the two never differ."""
    spec = importlib.util.spec_from_file_location("missed_fixes", FIX_RULE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module.FIX_PATTERN, module.BULK_SKILLS


def _views(con: duckdb.DuckDBPyConnection, data: Path) -> None:
    names = ["copy_files", "copy_candidates", "copy_changes", "copy_staleness",
             "copy_folder_changes", "lineage_versions", "lineage_changes", "lineages"]  # fmt: skip
    for name in names:
        con.execute(f"create view {name} as select * from read_parquet('{data / name}.parquet')")
    hist = data / "registry_history"
    con.execute(f"""create view reg_commits as
        select repo, commit, any_value(subject) as subject,
               count(distinct skill_folder) as skills_touched
        from read_parquet('{hist / "registry_history_changes.parquet"}') group by 1, 2""")
    con.execute("""create view present as
        select * from copy_files where presence = 'present'""")


def _texts(con, shas: pd.Series) -> dict[str, str]:
    """The texts of ``shas`` only, from the history downloads, then the dataset.

    Each text file is filtered on its own, so only the wanted rows are read; a join over
    all texts does not fit in memory."""
    wanted = pd.DataFrame({"sha": pd.unique(shas.dropna())})
    con.register("wanted", wanted)
    text: dict[str, str] = {}
    for path in TEXT_FILES:
        found = con.execute(
            f"select sha, text from read_parquet('{path}') where sha in (select sha from wanted)"
        ).df()
        for sha, body in zip(found.sha, found.text, strict=True):
            text.setdefault(sha, body)
    missing = wanted[~wanted.sha.isin(text)]
    if len(missing):
        con.register("wanted", missing)
        found = con.execute(
            f"select file_sha as sha, any_value(content) as text from read_parquet('{DATASET}') "
            "where file_sha in (select sha from wanted) and content is not null group by 1"
        ).df()
        text.update(zip(found.sha, found.text, strict=True))
    con.unregister("wanted")
    return text


def _draw(con, sql: str, n: int, seed: int, key: str = "repo || '|' || path") -> pd.DataFrame:
    """The first ``n`` rows of ``sql`` in seeded md5 order of ``key``."""
    return con.execute(f"select * from ({sql}) order by md5('{seed}|' || {key}) limit {n}").df()


def link_cases(con, seed: int, link: str, score: str) -> pd.DataFrame:
    base = f"""
        select c.repo, c.path, c.lineage_id, c.version_seq as right_seq, c.file_sha as left_sha,
               c.{score} as rule_score
        from copy_candidates c join present f using (repo, path)
        where c.link = '{link}' and not coalesce(c.same_owner_as_registry, false)"""
    edge = _draw(con, f"select * from ({base}) order by rule_score limit {EDGE_POOL}", 10, seed)
    edge["stratum"] = "edge"
    rest = _draw(con, f"select * from ({base}) where rule_score > (select max(rule_score) from ("
                      f"select rule_score from ({base}) order by rule_score limit {EDGE_POOL}))",
                 10, seed)  # fmt: skip
    rest["stratum"] = "random"
    return pd.concat([edge, rest], ignore_index=True)


def names_source_cases(con, seed: int) -> pd.DataFrame:
    """10 copies whose text names the registry's ``owner/repo`` and 10 that do not.

    The rule needs the text, so it is applied to a seeded pool of ``NAMES_POOL`` copies,
    not to every copy: reading every copy's text does not fit in memory.
    """
    base = """
        select f.repo, f.path, f.lineage_id, s.current_blob as left_sha
        from present f join copy_staleness s using (repo, path)
        where not coalesce(f.same_owner_as_registry, false) and s.current_blob is not null"""
    pool = _draw(con, base, NAMES_POOL, seed)
    text = _texts(con, pool.left_sha)
    pool["rule_names_source"] = [
        src.split("::")[0].lower() in text[sha].lower() if sha in text else None
        for src, sha in zip(pool.lineage_id, pool.left_sha, strict=True)
    ]
    parts = []
    for flag in (True, False):
        part = pool[pool.rule_names_source == flag].head(10).copy()
        part["stratum"] = "rule_yes" if flag else "rule_no"
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def copy_change_cases(con, seed: int) -> pd.DataFrame:
    base = """
        select c.repo, c.path, c.lineage_id, c.origin_seq as right_seq, s.current_blob as left_sha,
               c.state as rule_state, c.body_change_pct as rule_body_change_pct,
               c.commands_added as rule_commands_added,
               c.network_refs_added as rule_network_refs_added
        from copy_changes c join present f using (repo, path)
        join copy_staleness s using (repo, path)
        where c.current_basis = 'latest_history' and c.origin_seq is not null"""
    strata = {
        "cosmetic": "rule_state = 'cosmetic' and len(rule_commands_added) = 0 "
                    "and len(rule_network_refs_added) = 0",
        "substantive": "rule_state = 'substantive' and len(rule_commands_added) = 0 "
                       "and len(rule_network_refs_added) = 0",
        "adds_command_or_network": "len(rule_commands_added) > 0 "
                                   "or len(rule_network_refs_added) > 0",
    }  # fmt: skip
    parts = []
    for name, where in strata.items():
        part = _draw(con, f"select * from ({base}) where {where}", 10, seed)
        part["stratum"] = name
        parts.append(part)
    return pd.concat(parts, ignore_index=True)


def risky_script_cases(con, seed: int) -> pd.DataFrame:
    sql = """
        select g.repo, g.path, f.lineage_id, g.file_path as script_path,
               g.new_sha as left_sha, g.old_sha as right_script_sha, g.result as rule_result,
               g.new_risk_flags as rule_new_risk_flags
        from copy_folder_changes g join present f using (repo, path)
        where g.target = 'origin' and g.category = 'script' and len(g.new_risk_flags) > 0
        -- one case per distinct script: many copies hold the same file
        qualify row_number() over (
            partition by g.new_sha order by md5(g.repo || '|' || g.path || '|' || g.file_path)
        ) = 1"""
    df = _draw(con, sql, 15, seed, key="repo || '|' || path || '|' || script_path")
    df["stratum"] = df.rule_result
    return df


def held_version_cases(con, seed: int) -> pd.DataFrame:
    sql = """
        select s.repo, s.path, s.lineage_id, s.held_seq as right_seq, s.current_blob as left_sha,
               s.held_similarity as rule_score, s.latest_seq
        from copy_staleness s join present f using (repo, path)
        where s.held_basis = 'similar_before_date'"""
    df = _draw(con, sql, 15, seed)
    df["stratum"] = "similar_before_date"
    return df


def registry_update_cases(con, seed: int, fix_pattern: str, bulk: int) -> pd.DataFrame:
    sql = f"""
        with copied as (select distinct lineage_id from present where lineage_id is not null)
        select l.repo, c.lineage_id, c.from_seq as right_seq, c.to_seq as left_seq,
               rc.subject, rc.skills_touched,
               coalesce(regexp_matches(lower(rc.subject), '{fix_pattern}'), false)
                   and rc.skills_touched < {bulk} as rule_targeted_fix,
               coalesce(regexp_matches(lower(rc.subject), '{fix_pattern}'), false) as rule_fix,
               c.state as rule_state, c.commands_added as rule_commands_added,
               c.network_refs_added as rule_network_refs_added,
               c.scripts_mentioned_added as rule_scripts_mentioned_added
        from lineage_changes c join copied using (lineage_id) join lineages l using (lineage_id)
        join lineage_versions v on v.lineage_id = c.lineage_id and v.version_seq = c.to_seq
        left join reg_commits rc on rc.repo = l.repo and rc.commit = v.commit
        where l.is_english"""
    key = "lineage_id || '|' || left_seq"
    fixes = _draw(con, f"select * from ({sql}) where rule_targeted_fix", 15, seed, key)
    fixes["stratum"] = "rule_targeted_fix"
    other = _draw(con, f"select * from ({sql}) where not rule_fix", 15, seed, key)
    other["stratum"] = "rule_no_fix"
    return pd.concat([fixes, other], ignore_index=True)


def _attach_texts(con, df: pd.DataFrame) -> pd.DataFrame:
    """left_text and right_text, plus the registry version texts and commits."""
    con.register("cases", df)
    version_cols = """
        select case_id, v.blob, v.commit from cases c
        join lineage_versions v on v.lineage_id = c.lineage_id and v.version_seq = c.{col}"""
    right = con.execute(version_cols.format(col="right_seq")).df()
    left_v = con.execute(version_cols.format(col="left_seq")).df()
    df = df.merge(right.rename(columns={"blob": "right_blob", "commit": "right_commit"}),
                  on="case_id", how="left")  # fmt: skip
    df = df.merge(left_v.rename(columns={"blob": "left_version_blob", "commit": "left_commit"}),
                  on="case_id", how="left")  # fmt: skip
    df["left_sha"] = df.left_sha.fillna(df.left_version_blob)
    df["right_sha"] = df.right_blob.fillna(df.get("right_script_sha"))
    # held_version: also the versions just before and after, to judge whether the held
    # one is the closest
    con.register("cases2", df)
    for name, step in (("prev", -1), ("next", 1)):
        near = con.execute(f"""
            select case_id, v.blob as {name}_sha, v.version_seq as {name}_seq from cases2 c
            join lineage_versions v
              on v.lineage_id = c.lineage_id and v.version_seq = c.right_seq + {step}
            where c.case_type = 'held_version'""").df()
        df = df.merge(near, on="case_id", how="left")
    text = _texts(con, pd.concat([df.left_sha, df.right_sha, df.prev_sha, df.next_sha]))
    df["left_text"] = df.left_sha.map(text)
    df["right_text"] = df.right_sha.map(text)
    df["prev_text"] = df.prev_sha.map(text)
    df["next_text"] = df.next_sha.map(text)
    return df


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--data", type=Path, default=DATA, help="folder with the stage tables")
    parser.add_argument("--out", type=Path, default=OUT, help="folder for the sample and answers")
    parser.add_argument("--seed", type=int, default=SEED)
    args = parser.parse_args()

    answers = sorted(args.out.glob("answers_*.csv"))
    if answers:
        sys.exit(f"Answers already exist ({', '.join(p.name for p in answers)}); "
                 "the sample is not drawn again. Use another --out for a new sample.")  # fmt: skip

    con = duckdb.connect()
    # Small limits so a draw never takes the machine down; DuckDB spills to SCRATCH.
    con.execute(f"set memory_limit = '3GB'; set threads = 4; set temp_directory = '{SCRATCH}'")
    con.execute("set preserve_insertion_order = false")
    _views(con, args.data)
    fix_pattern, bulk = _fix_rule()
    seed = args.seed
    parts = {
        "link_near": link_cases(con, seed, "near", "jaccard"),
        "link_contained": link_cases(con, seed, "near_contained", "containment"),
        "names_source": names_source_cases(con, seed),
        "copy_change": copy_change_cases(con, seed),
        "risky_script": risky_script_cases(con, seed),
        "held_version": held_version_cases(con, seed),
        "registry_update": registry_update_cases(con, seed, fix_pattern, bulk),
    }
    frames = []
    for case_type, part in parts.items():
        part = part.copy()
        part.insert(0, "case_type", case_type)
        frames.append(part)
    df = pd.concat(frames, ignore_index=True)
    for col in ["left_seq", "right_seq", "right_script_sha", "script_path", "subject"]:
        if col not in df:
            df[col] = None
    df.insert(0, "case_id", [f"H{i:03d}" for i in range(1, len(df) + 1)])
    df["seed"] = seed
    df = _attach_texts(con, df)

    args.out.mkdir(parents=True, exist_ok=True)
    df.to_parquet(args.out / "sample.parquet", index=False)
    df.drop(columns=["left_text", "right_text", "prev_text", "next_text"]).to_csv(
        args.out / "sample.csv", index=False
    )
    print(f"{len(df)} cases -> {args.out}")
    print(df.groupby(["case_type", "stratum"]).size().to_string())
    no_left = df.left_text.isna() & (df.case_type != "risky_script")
    print(f"missing texts: left {int(no_left.sum())}, "
          f"right {int((df.right_text.isna() & df.right_sha.notna()).sum())}")  # fmt: skip


if __name__ == "__main__":
    main()
