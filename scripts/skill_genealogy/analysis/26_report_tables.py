"""Write the CSV behind each table in report/sprint3_report.md.

One function per report table. Each reads the stage tables in src/data/skill_genealogy/,
the stage 11 summary CSVs in results/skill_genealogy/ or a validation output, and
returns the rows the report shows. Nothing is typed in by hand. Shares are percentages
rounded to one decimal, as in the report.

Populations follow the report: RQ1 counts every copy file; RQ2 and RQ3 count copies
still online with their own git history (``copy_files.presence = 'present'``).

Read-only for the pipeline. Writes only to ``--out``
(default ``results/skill_genealogy/report_tables/``).

Run (about 10 minutes, most of it summing the downloaded text sizes):
    .venv/bin/python scripts/skill_genealogy/analysis/26_report_tables.py
"""

from __future__ import annotations

import argparse
import importlib.util
from collections.abc import Callable
from decimal import ROUND_HALF_UP, Decimal
from pathlib import Path

import duckdb
import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
DATA = ROOT / "src" / "data" / "skill_genealogy"
RESULTS = ROOT / "results" / "skill_genealogy"
OUT = RESULTS / "report_tables"
PLANTED = ROOT / "results" / "skill_genealogy_validation" / "planted_copies.csv"
MISSED = ROOT / "logs" / "missed_copies.parquet"
MISSED_SAMPLE = 30000  # sample size scripts/skill_genealogy/checks/missed_copies.py ran with
SPRINT2_COUNTS = ROOT / "results" / "base_before_fullbody" / "comparison" / "labels_v21_counts.csv"
SPRINT2_SPOT = ROOT / "results" / "s4_spot_precision.csv"
REGISTRY_HISTORY = DATA / "registry_history"
COPY_HISTORY = DATA / "copied_skill_history"

HUB = "sickn33/agentic-awesome-skills"
LARGEST_COPIER = "majiayu000/%"
TOP_SOURCES = 8
STALE_CUTOFFS = [30, 60, 90, 180]



def _load(name: str, file: str):
    """Load a numbered analysis script as a module (its file name starts with a digit)."""
    spec = importlib.util.spec_from_file_location(name, ROOT / "scripts" / "skill_genealogy" / "analysis" / file)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


s19 = _load("missed_fixes", "19_missed_fixes.py")
s21 = _load("missed_fix_text", "21_missed_fix_text.py")
s22 = _load("fix_examples", "22_fix_examples.py")

s20 = _load("fix_case", "20_fix_case.py")

# The report's three examples of fixes copies still miss.
UI_UX = ("nextlevelbuilder/ui-ux-pro-max-skill::.claude/skills/ui-ux-pro-max", "2026-07-10")
NPX_REGISTRY = "vercel-labs/agent-browser"
NPX_RULE = "Bash(npx agent-browser"


def t(name: str) -> str:
    return f"read_parquet('{DATA / name}.parquet')"


def pct(x: float) -> float:
    """A share as a percentage with one decimal, halves rounded up, as the report prints it."""
    return float((Decimal(str(float(x))) * 100).quantize(Decimal("0.1"), rounding=ROUND_HALF_UP))


def connect() -> duckdb.DuckDBPyConnection:
    con = duckdb.connect()
    con.execute("SET memory_limit = '6GB'; SET threads = 8")
    con.execute(f"CREATE VIEW cf AS SELECT * FROM {t('copy_files')}")
    con.execute("CREATE VIEW present AS SELECT * FROM cf WHERE presence = 'present'")
    return con


# Section 2.1


def sprint2_labels(con) -> pd.DataFrame:
    """Sprint 2 label counts (label rules v2.1) and the blind hand check of the same labels.

    The templated label is not hand-checked: a reader sees one file, not its copies.
    """
    counts = pd.read_csv(SPRINT2_COUNTS).set_index("label")["after"]
    spot = pd.read_csv(SPRINT2_SPOT)
    spot = spot[spot.version == "label_v21"].set_index("label")
    rows = [("agent_assisted", "Agent-assisted", "an AI co-author line in a commit"),
            ("likely_human", "Likely human", "no AI line, no copy found"),
            ("highly_templated", "Highly templated", "same text in many repos"),
            ("insufficient_evidence", "Not enough evidence", "")]
    out = []
    for key, name, desc in rows:
        if key == "highly_templated":
            out.append([name, desc, int(counts[key]), None, None, "not testable: a reader sees one file"])
        else:
            out.append([name, desc, int(counts[key]), int(spot.loc[key, "agree"]),
                        int(spot.loc[key, "n_predicted"]), ""])
    return pd.DataFrame(out, columns=["sprint2_label", "description", "skills", "hand_check_same",
                                      "hand_check_total", "note"])


# Section 3


def data_counts(con) -> pd.DataFrame:
    one = lambda sql: con.execute(sql).fetchone()[0]  # noqa: E731
    lang = con.execute(f"SELECT count(*), count(*) FILTER (WHERE is_english) FROM {t('skill_language')}").fetchone()
    kinds = dict(con.execute(f"SELECT registry_kind, count(*) FROM {t('registry_kinds')} GROUP BY 1").fetchall())
    outside = one(f"""SELECT count(*) FROM (SELECT file_sha FROM {t('skill_language')} WHERE is_english
                      EXCEPT SELECT file_sha FROM {t('families')} WHERE registry_self)""")
    files, repos = con.execute("SELECT count(*), count(DISTINCT repo) FROM cf").fetchone()
    p_files, p_repos = con.execute("SELECT count(*), count(DISTINCT repo) FROM present").fetchone()
    rows = [
        ["Distinct skill texts in GitSkills", lang[0], None, None],
        ["English texts (used)", lang[1], pct(lang[1] / lang[0]), None],
        ["English texts outside the registries", outside, None, None],
        ["Registries chosen by rule", one(f"SELECT count(*) FROM {t('registries')}"), None, None],
        ["Source registries", kinds["source"], None, None],
        ["Copier registries (crawlers and catalogues)", kinds["copier"], None, None],
        ["Unclear registries (treated as sources)", kinds["unclear"], None, None],
        ["English registry skills (lineages)",
         one(f"SELECT count(*) FROM {t('lineages')} WHERE is_english"), None, None],
        ["Registry text versions", one(f"SELECT count(*) FROM {t('lineage_versions')}"), None, None],
        ["Copy files found in the dataset", files, None, None],
        ["Repositories holding a copy", repos, None, None],
        ["Copy files still online, with their own history (RQ2, RQ3)", p_files, None, p_repos],
    ]
    return pd.DataFrame(rows, columns=["item", "count", "share_pct", "repos"])


def downloads(con) -> pd.DataFrame:
    """Repositories selected and downloaded, file-change records and texts kept, for both downloads.

    Text size is the summed length of the stored texts in bytes, shown in GB (10^9).
    """
    rows = []
    for name, folder, prefix in [("Registries", REGISTRY_HISTORY, "registry_history"),
                                 ("Repositories holding a copy", COPY_HISTORY, "copied_skill_history")]:
        cloned, ok = con.execute(f"""SELECT count(*), count(*) FILTER (WHERE status = 'ok')
            FROM read_parquet('{folder / prefix}_status.parquet')""").fetchone()
        changes = con.execute(f"SELECT count(*) FROM read_parquet('{folder / prefix}_changes.parquet')").fetchone()[0]
        texts, size = con.execute(f"""SELECT count(*), sum(strlen(text))
            FROM read_parquet('{folder / prefix}_texts.parquet')""").fetchone()
        rows.append([name, cloned, ok, changes, texts, round(size / 1e9, 1)])
    df = pd.DataFrame(rows, columns=["download", "repositories_selected", "repositories_downloaded",
                                     "file_change_records", "texts", "stored_text_gb"])
    total = df.drop(columns="download").sum()
    total["stored_text_gb"] = round(total["stored_text_gb"], 1)
    df.loc[len(df)] = ["Total", *total.tolist()]
    return df


def presence(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq1_presence.csv")
    names = {"present": "present", "repo_gone": "repository deleted or private",
             "not_cloned": "not cloned (3 crawler mirrors too large, errors)",
             "folder_gone": "skill folder no longer in the repository",
             "not_downloaded": "found after the download ran"}
    df = df[df.presence != "all"].set_index("presence").loc[list(names)].reset_index()
    total = df.files.sum()
    return pd.DataFrame({"presence": df.presence.map(names), "files": df.files,
                         "share_pct": (df.files / total).map(pct)})


# Section 6.1 to 6.3


def link_types(con) -> pd.DataFrame:
    df = con.execute("SELECT link, count(*) AS files FROM cf GROUP BY 1 ORDER BY 2 DESC").df()
    desc = {"near": "MinHash Jaccard >= 0.80", "history_exact": "proved by the copy's history"}
    df.insert(1, "description", df.link.map(desc).fillna(""))
    df["share_pct"] = (df.files / df.files.sum()).map(lambda x: round(100 * x, 2) if x < 0.001 else pct(x))
    return df


def recall_proven(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "scope_link_recall.csv")
    names = {"exact": "exact (normalised text)", "minhash_jaccard": "MinHash Jaccard >= 0.80",
             "containment": "containment >= 0.80", "line_check": "line check >= 0.50",
             "any_text_method": "any method"}
    return pd.DataFrame({"method": df.method.map(names), "recall_pct": df.recall.map(pct),
                         "recall_changed_since_crawl_pct": df.recall_changed_since_crawl.map(pct)})


# Planted kinds grouped the way the report talks about them.
LIGHT = ["exact_newest", "exact_old", "renamed_old", "add_local30_old"]
HEAVY = ["delete30_old", "delete50_old", "drop_sections30_old"]
NEGATIVE = ["neg_reworded", "neg_template_only", "delete70_old"]


def planted_checks(con) -> pd.DataFrame:
    df = pd.read_csv(PLANTED)

    def part(kinds):
        p = df[df.kind.isin(kinds)]
        return int(p.planted.sum()), p.link_correct.sum()

    rows = []
    for label, kinds, measure in [
        ("Exact, renamed, or 30% lines added", LIGHT, "right source"),
        ("10% of lines deleted", ["delete10_old"], "right source"),
        ("Sections reordered", ["reorder_old"], "right source"),
        ("30% or more of the text cut", HEAVY, "right source; count = any link"),
    ]:
        n, ok = part(kinds)
        linked = int(df[df.kind.isin(kinds)].linked.sum()) if kinds is HEAVY else None
        rows.append([label, n, pct(ok / n), linked, measure])
    neg = df[df.kind.isin(NEGATIVE)]
    rows.append(["Negative controls (reworded, template only, 70% cut)", int(neg.planted.sum()), None, int(neg.linked.sum()), "wrong links"])
    linked_ok = int(df.link_correct.sum())
    rows.append(["Planted copies linked to the right source", linked_ok,
                 pct(df.state_correct.sum() / linked_ok), None, "right state (stale, up to date...)"])
    missed = int(pd.read_parquet(MISSED, columns=["passes"]).passes.sum())
    rows.append(["Random texts with no source: candidate missed copies", MISSED_SAMPLE,
                 round(100 * missed / MISSED_SAMPLE, 2), missed, "candidate missed copies"])
    return pd.DataFrame(rows, columns=["check", "tested", "result_pct", "result_count", "result_measure"])


# Section 6.4


def change_states(con) -> pd.DataFrame:
    """Copies still online compared with their origin release on their own latest history
    (the same 995,829 copies as the arrival table in Section 6.2)."""
    df = con.execute(f"""
        SELECT c.state, count(*) AS copies FROM {t('copy_changes')} c
        SEMI JOIN present USING (repo, path, lineage_id)
        WHERE c.current_basis = 'latest_history' GROUP BY 1""").df().set_index("state")
    order = [("unchanged", "unchanged body", ""), ("cosmetic", "cosmetic", "under 5% of lines"),
             ("substantive", "substantive", "5% of lines or more")]
    total = df.copies.sum()
    return pd.DataFrame([[name, desc, int(df.copies[k]), pct(df.copies[k] / total)] for k, name, desc in order],
                        columns=["state", "description", "copies", "share_pct"])


def edits_vs_updates(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq2_change_profile.csv").set_index("population")
    order = [("registry_update", "Registry updates"), ("copy_sync", "Copy syncs to a registry version"),
             ("copy_local_edit", "Copy local edits"), ("copy_vs_origin", "Copy against origin")]
    return pd.DataFrame([[name, int(df.changes[k]), pct(df.share_substantive[k]),
                          pct(df.share_commands_added[k]), pct(df.share_network_added[k])] for k, name in order],
                        columns=["population", "changes", "substantive_pct", "adds_command_pct",
                                 "adds_network_reference_pct"])


# Each copy's last version against its origin package, as stage 11's folder summary.
LAST_ORIGIN_SQL = f"""
    SELECT l.repo, l.path, l.version_seq FROM {t('copy_version_folder_summary')} l
    SEMI JOIN (SELECT repo, path FROM cf WHERE arrival_group <> 'unknown') USING (repo, path)
    WHERE l.target = 'origin'
    QUALIFY l.version_seq = max(l.version_seq) OVER (PARTITION BY l.repo, l.path)"""

# A file an installer or catalogue writes next to SKILL.md is a config file in the folder comparison.
FOLDER_DIFFERENCES_SQL = """
    WITH ch AS (
        SELECT c.repo, c.path,
            bool_or(c.result = 'added') AS added,
            bool_or(c.result = 'added' AND c.category = 'config') AS added_metadata,
            bool_or(c.result = 'removed') AS lacks,
            bool_and(c.result = 'removed') AS lacks_only,
            bool_or(c.result = 'removed' AND c.category = 'script') AS lacks_script,
            bool_or(c.result IN ('modified', 'renamed')) AS edited,
            bool_and(c.result = 'same') AS mode_only
        FROM folder_changes c JOIN last_origin USING (repo, path, version_seq)
        WHERE c.target = 'origin' GROUP BY 1, 2)
    SELECT count(*) AS differs,
        count(*) FILTER (WHERE added) AS added, count(*) FILTER (WHERE added_metadata) AS added_metadata,
        count(*) FILTER (WHERE lacks) AS lacks, count(*) FILTER (WHERE lacks_only) AS lacks_only,
        count(*) FILTER (WHERE lacks_script) AS lacks_script, count(*) FILTER (WHERE edited) AS edited,
        count(*) FILTER (WHERE mode_only) AS mode_only
    FROM ch"""


def folder_difference_rows(con) -> pd.DataFrame:
    """Rows of the folder table from views ``folder_changes`` and ``last_origin``.

    A copy can fall into several rows. ``same`` is a file with the same content and a new mode.
    """
    r = con.execute(FOLDER_DIFFERENCES_SQL).df().iloc[0]
    base = int(r.differs)
    rows = [("added at least one file", "", "added"),
            ("added a metadata file", "added at least one file", "added_metadata"),
            ("lacks at least one file of the origin", "", "lacks"),
            ("lacks only files (no other change)", "lacks at least one file of the origin", "lacks_only"),
            ("lacks a script", "lacks at least one file of the origin", "lacks_script"),
            ("edited or renamed a file", "", "edited"),
            ("only a file mode changed", "", "mode_only")]
    return pd.DataFrame([[name, parent, int(r[k]), pct(r[k] / base) if base else None, base]
                         for name, parent, k in rows],
                        columns=["difference", "parent", "copies", "share_pct", "base_copies"])


def folder_differences(con) -> pd.DataFrame:
    con.execute(f"CREATE OR REPLACE TEMP VIEW folder_changes AS SELECT * FROM {t('copy_folder_changes')}")
    con.execute(f"CREATE OR REPLACE TEMP TABLE last_origin AS {LAST_ORIGIN_SQL}")
    return folder_difference_rows(con)


def new_risky_capabilities(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq2_risky_scripts.csv")
    df = df[df.arrival_group == "all"].sort_values("copies", ascending=False)
    names = {"network": "network access", "reads_secrets": "reads secrets", "runs_commands": "runs commands",
             "installs_packages": "installs packages", "deletes_files": "deletes files",
             "obfuscated": "obfuscated code"}
    return pd.DataFrame({"capability": df.flag.map(names), "copies": df.copies,
                         "copies_with_origin_package": df.copies_with_origin_package})


# Section 6.5 to 6.7

STATE_ORDER = [("stale", "holds a release over 30 days older than the newest release"),
               ("behind", "holds an older release, at most 30 days older"),
               ("up_to_date", ""), ("orphaned", "registry removed the skill"),
               ("removed", "copy deleted"), ("predates_registry", ""), ("diverged", "")]
STATE_NAMES = {"up_to_date": "up to date", "predates_registry": "predates the registry"}


def copy_states(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq3_copy_states.csv")
    df = df[(df.split == "arrival_group") & (df.group == "all")].set_index("state")
    return pd.DataFrame([[STATE_NAMES.get(k, k), desc, int(df.files[k]), pct(df.share_files[k])]
                         for k, desc in STATE_ORDER], columns=["state", "description", "files", "share_pct"])


def _present_staleness(con) -> None:
    con.execute(f"""CREATE OR REPLACE TEMP TABLE ps AS
        SELECT s.copy_state, s.missed_risky, s.missed_commands, s.missed_network, s.missed_scripts,
               s.missed_script_updates, f.* FROM {t('copy_staleness')} s
        JOIN present f USING (repo, path)""")


def top_sources(con) -> pd.DataFrame:
    _present_staleness(con)
    behind = "copy_state IN ('behind', 'stale')"
    agg = f"""count(DISTINCT ps.repo) AS repos, count(*) AS copy_files,
        avg(({behind})::INT) AS behind_or_stale, avg((copy_state = 'up_to_date')::INT) AS up_to_date,
        avg(coalesce(missed_risky, false)::INT) AS missed_risky"""
    df = con.execute(f"""
        SELECT li.repo AS registry, {agg} FROM ps JOIN {t('lineages')} li USING (lineage_id)
        GROUP BY 1 ORDER BY repos DESC LIMIT {TOP_SOURCES}""").df()
    df.loc[len(df)] = ["All present copies", *con.execute(f"SELECT {agg} FROM ps").fetchone()]
    for col in ["behind_or_stale", "up_to_date", "missed_risky"]:
        df[col] = df[col].map(pct)
    return df.rename(columns={"behind_or_stale": "behind_or_stale_pct", "up_to_date": "up_to_date_pct",
                              "missed_risky": "missed_risky_update_pct"})


def _present_events(con) -> None:
    con.execute(f"""CREATE OR REPLACE TEMP TABLE pe AS
        SELECT e.* FROM {t('sync_events')} e SEMI JOIN present USING (repo, path, lineage_id)""")


def update_rate(con) -> pd.DataFrame:
    """Present copies whose own history holds a release text exactly: how many ever took
    a newer release, and their states on this base."""
    _present_events(con)
    checkable, updated = con.execute("""SELECT count(DISTINCT (repo, path, lineage_id)),
        count(DISTINCT (repo, path, lineage_id)) FILTER (WHERE event_kind = 'update') FROM pe""").fetchone()
    stale, behind = con.execute(f"""SELECT avg((copy_state = 'stale')::INT), avg((copy_state = 'behind')::INT)
        FROM {t('copy_staleness')} SEMI JOIN (SELECT DISTINCT repo, path, lineage_id FROM pe)
        USING (repo, path, lineage_id)""").fetchone()
    return pd.DataFrame([[checkable, updated, pct(updated / checkable), pct(stale), pct(behind)]],
                        columns=["checkable_copies", "ever_updated", "ever_updated_pct", "stale_pct", "behind_pct"])


def _by_arrival(df: pd.DataFrame) -> pd.DataFrame:
    order = ["all", "chosen", "small_set", "bundle"]
    return df[df.arrival_group.isin(order)].set_index("arrival_group").loc[order].reset_index()


def lag(con) -> pd.DataFrame:
    """Median days a behind or stale copy's content is older than the newest release
    (time lag) and median age of its first missed release (days stale)."""
    df = _by_arrival(pd.read_csv(RESULTS / "rq3_missed_risky.csv"))
    return df[["arrival_group", "behind_or_stale", "median_time_lag_days", "median_days_stale"]] \
        .astype({"median_time_lag_days": int, "median_days_stale": int})


def update_timing(con) -> pd.DataFrame:
    """Update events on present copies: how many land on the release day, and the median lag
    once the repositories that ever update on the release day are left out."""
    _present_events(con)
    row = con.execute("""
        WITH u AS (SELECT * FROM pe WHERE event_kind = 'update'),
             same_day AS (SELECT DISTINCT repo FROM u WHERE lag_days = 0)
        SELECT count(*), count(*) FILTER (WHERE lag_days = 0), (SELECT count(*) FROM same_day),
               median(lag_days) FILTER (WHERE repo NOT IN (SELECT repo FROM same_day))
        FROM u""").fetchone()
    return pd.DataFrame([[row[0], row[1], pct(row[1] / row[0]), row[2], int(row[3])]],
                        columns=["update_events", "same_day_events", "same_day_pct",
                                 "repos_updating_on_release_day", "median_lag_days_other_repos"])


def arrival_groups(con) -> pd.DataFrame:
    """Copy files with a known arrival commit, by how many skill folders that commit added."""
    df = pd.read_csv(RESULTS / "rq1_arrival_groups.csv")
    df = df[df.arrival_group.isin(["chosen", "small_set", "bundle"])].copy()
    known = df.files.sum()
    return pd.DataFrame({
        "arrival_group": df.arrival_group,
        "folders_added_in_commit": df.arrival_group.map(
            {"chosen": "1-4", "small_set": "5-19", "bundle": "20 or more"}),
        "files": df.files,
        "share_pct": (df.files / known).map(pct),
        "repos": df.repos,
        "first_commit_pct": (df.arrived_in_first_commit / df.folders).map(pct),
    })


def stale_by_arrival(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq3_stale_cutoffs.csv")
    df = _by_arrival(df[df.cutoff_days == 30])
    return pd.DataFrame({"arrival_group": df.arrival_group, "files": df.files,
                         "stale_pct": df.share_stale.map(pct), "behind_pct": df.share_behind.map(pct)})


def missed_changes(con) -> pd.DataFrame:
    """Behind or stale present copies by arrival: how many missed each kind of registry change.

    A risky update added a command, a network reference or a script.
    """
    _present_staleness(con)
    df = con.execute("""
        SELECT CASE WHEN grouping(arrival_group) = 1 THEN 'all' ELSE arrival_group END AS arrival_group,
            count(*) AS behind_or_stale,
            count(*) FILTER (WHERE missed_risky) AS missed_risky,
            count(*) FILTER (WHERE missed_commands > 0) AS missed_command,
            count(*) FILTER (WHERE missed_network > 0) AS missed_network,
            count(*) FILTER (WHERE missed_scripts > 0 OR coalesce(missed_script_updates, 0) > 0)
                AS missed_script_added_or_changed
        FROM ps WHERE copy_state IN ('behind', 'stale')
        GROUP BY GROUPING SETS ((arrival_group), ())""").df()
    df = _by_arrival(df)
    for col in ["missed_risky", "missed_command", "missed_network", "missed_script_added_or_changed"]:
        df[f"{col}_pct"] = (df[col] / df.behind_or_stale).map(pct)
    return df


_FIX_CON = None


def _fix_con() -> duckdb.DuckDBPyConnection:
    """A connection holding the temp tables of 19_missed_fixes.py (built once, shared)."""
    global _FIX_CON
    if _FIX_CON is None:
        _FIX_CON = duckdb.connect()
        _FIX_CON.execute("SET memory_limit = '6GB'; SET threads = 8")
        s19.prepare(_FIX_CON)
    return _FIX_CON


def fix_releases(con) -> pd.DataFrame:
    """Registry releases after the first whose commit subject marks a fix (19_missed_fixes.py, Q10.6)."""
    releases, fixes, bulk = _fix_con().execute(f"""
        SELECT count(*), count(*) FILTER (WHERE is_fix),
               count(*) FILTER (WHERE is_fix AND skills_touched >= {s19.BULK_SKILLS}) FROM rel""").fetchone()
    return pd.DataFrame([[releases, fixes, pct(fixes / releases), bulk, s19.BULK_SKILLS]],
                        columns=["releases_after_first", "fix_releases", "fix_releases_pct",
                                 "fix_releases_in_bulk_commits", "bulk_commit_min_skills"])


def fix_old_text(con) -> pd.DataFrame:
    """Behind copies that missed a targeted fix, and those whose text still has a line the
    fix took out (21_missed_fix_text.py, Q10.17)."""
    fx = duckdb.connect()
    fx.execute("SET memory_limit = '6GB'; SET threads = 8")
    res = s21.missed_fix_rows(fx)
    old = res[res.status == "still has old text"]
    rows = [["missed a targeted fix commit", len(res), res.repo.nunique()],
            ["still has a line the fix took out", len(old), old.repo.nunique()],
            ["of which in repos of other owners", int((~old.same_owner).sum()),
             old[~old.same_owner].repo.nunique()]]
    return pd.DataFrame(rows, columns=["step", "copies", "repos"])


def fix_examples(con) -> pd.DataFrame:
    """The report's three examples, each counted the way its case was studied.

    1. ui-ux-pro-max v17: repos of other owners whose behind copy still has two or more
       lines the fix took out (22_fix_examples.py).
    2. superpowers using-git-worktrees v8: repos whose live copy's current text still has
       the removed folder path (20_fix_case.py, Q10.12).
    3. agent-browser's ``allowed-tools`` rule: stale or behind live copies holding a registry
       version that has the rule (18_presentation_numbers.py); the registry removed it later.
    """
    table = s22.fix_table(pattern="")
    lineage, released = UI_UX
    r = table[(table.lineage == lineage) & (table.released == released)].iloc[0]
    rows = [[lineage, released, int(r.fix_v), int(r.repos_2plus), "repos",
             "other owners' behind copies still have 2+ lines the fix took out", r.subject]]

    fc = duckdb.connect()
    fc.execute("SET memory_limit = '6GB'; SET threads = 8")
    fix_date = s20.prepare(fc, s20.LINEAGE, s20.FIX_SEQ, s20.MARKER, verbose=False)
    trail = fc.execute(s20.COUNT_TRAIL_SQL).df().set_index("step")
    subject = fc.execute("SELECT subject FROM versions WHERE version_seq = ?", [s20.FIX_SEQ]).fetchone()[0]
    rows.append([s20.LINEAGE, f"{fix_date:%Y-%m-%d}", s20.FIX_SEQ,
                 int(trail.loc["current text still has the old step", "repos"]), "repos",
                 f"live copies whose current text still has '{s20.MARKER}'", subject])

    con.execute(f"""CREATE OR REPLACE TEMP TABLE npx AS
        SELECT lv.lineage_id, lv.version_seq FROM {t('lineage_versions')} lv
        JOIN read_parquet('{REGISTRY_HISTORY / 'registry_history_texts.parquet'}') x ON x.sha = lv.blob
        WHERE x.text LIKE '%{NPX_RULE}%'""")
    n = con.execute(f"""SELECT count(*) FROM {t('copy_staleness')} s SEMI JOIN present USING (repo, path)
        SEMI JOIN npx ON npx.lineage_id = s.lineage_id AND npx.version_seq = s.held_seq
        WHERE s.copy_state IN ('stale', 'behind')""").fetchone()[0]
    rows.append([NPX_REGISTRY, None, None, n, "copies",
                 f"stale or behind live copies holding a version with allowed-tools {NPX_RULE}:*)", ""])
    return pd.DataFrame(rows, columns=["lineage", "fix_released", "fix_version", "count", "unit",
                                       "count_measure", "fix_commit_subject"])


def missed_fixes(con) -> pd.DataFrame:
    """The two fix rules of 19_missed_fixes.py on all live copies."""
    fx = _fix_con()
    rows = []
    for label, column in [("any fix commit", "first_missed_fix"),
                          (f"targeted fix (under {s19.BULK_SKILLS} skills)", "first_missed_small_fix")]:
        hit = f"{column} IS NOT NULL"
        n, share, repos, days = fx.execute(f"""
            SELECT count(*), avg(({hit})::INT), count(DISTINCT repo) FILTER (WHERE {hit}),
                   median(date_diff('day', {column}, as_of_date)) FILTER (WHERE {hit})
            FROM p""").fetchone()
        rows.append([label, n, pct(share), repos, int(days)])
    return pd.DataFrame(rows, columns=["rule", "live_copies", "missed_one_pct", "repos", "median_days_since"])


def variants(con) -> pd.DataFrame:
    _present_staleness(con)
    hub = f"'{HUB}'"
    filters = [
        ("Present copies (default)", "true"),
        (f"Without lineages of {HUB}",
         f"split_part(lineage_id, '::', 1) <> {hub} AND split_part(root_lineage, '::', 1) <> {hub}"),
        ("Without same-owner copies", "NOT coalesce(same_owner_as_registry, false)"),
        (f"Without copies in {LARGEST_COPIER.replace('%', '*')} repos", f"repo NOT LIKE '{LARGEST_COPIER}'"),
        ("Without copies dated before their release", "NOT copied_before_release"),
    ]
    rows = []
    for name, where in filters:
        n, stale, up = con.execute(f"""SELECT count(*), avg((copy_state = 'stale')::INT),
            avg((copy_state = 'up_to_date')::INT) FROM ps WHERE {where}""").fetchone()
        rows.append([name, n, pct(stale), pct(up)])
    allp = pd.read_csv(RESULTS / "sensitivity_population.csv").set_index("population").loc["all_measured"]
    rows.append(["All copy files, including deleted ones", int(allp.staleness_copies), pct(allp.share_stale),
                 pct(allp.share_up_to_date)])
    return pd.DataFrame(rows, columns=["variant", "copy_files", "stale_pct", "up_to_date_pct"])


def stale_cutoffs(con) -> pd.DataFrame:
    df = pd.read_csv(RESULTS / "rq3_stale_cutoffs.csv")
    df = df[(df.arrival_group == "all") & df.cutoff_days.isin(STALE_CUTOFFS)]
    return pd.DataFrame({"stale_cutoff_days": df.cutoff_days, "stale_share_pct": df.share_stale.map(pct)})


TABLES: dict[str, Callable] = {
    "s2_1_sprint2_labels": sprint2_labels,
    "s3_data_counts": data_counts,
    "s3_downloads": downloads,
    "s3_presence": presence,
    "s6_1_link_types": link_types,
    "s6_1_arrival_groups": arrival_groups,
    "s6_3_recall_proven": recall_proven,
    "s6_3_planted_checks": planted_checks,
    "s6_4_change_states": change_states,
    "s6_4_edits_vs_updates": edits_vs_updates,
    "s6_4_folder_differences": folder_differences,
    "s6_4_new_risky_capabilities": new_risky_capabilities,
    "s6_5_copy_states": copy_states,
    "s6_5_top_sources": top_sources,
    "s6_5_update_rate": update_rate,
    "s6_5_lag": lag,
    "s6_5_update_timing": update_timing,
    "s6_5_stale_by_arrival": stale_by_arrival,
    "s6_5_missed_changes": missed_changes,
    "s6_6_fix_releases": fix_releases,
    "s6_6_missed_fixes": missed_fixes,
    "s6_6_fix_old_text": fix_old_text,
    "s6_6_fix_examples": fix_examples,
    "s6_7_variants": variants,
    "s6_7_stale_cutoffs": stale_cutoffs,
}


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--out", type=Path, default=OUT, help="folder for the CSV files")
    parser.add_argument("--only", nargs="*", choices=sorted(TABLES), help="write only these tables")
    args = parser.parse_args()
    args.out.mkdir(parents=True, exist_ok=True)
    con = connect()
    for name in args.only or TABLES:
        df = TABLES[name](con)
        # Count columns with gaps stay whole numbers in the CSV (pandas would make them floats).
        for col in df.columns:
            if df[col].dtype == float and df[col].dropna().apply(float.is_integer).all() \
                    and not col.endswith(("_pct", "_gb")):
                df[col] = df[col].astype("Int64")
        df.to_csv(args.out / f"{name}.csv", index=False)
        print(f"\n== {name}.csv")
        print(df.to_string(index=False))


if __name__ == "__main__":
    main()
