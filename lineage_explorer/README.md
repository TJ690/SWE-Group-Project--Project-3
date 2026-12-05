# Skill Lineage Explorer

A Streamlit app over the `skill_genealogy` tables. It answers four questions:

| Screen | Question |
|---|---|
| **Trace back** | Where did this skill come from? Copy → copy of copy → … → original registry version, with each link's similarity. |
| **Follow forward** | Where did this registry skill go? Versions, copy states, then children level by level. |
| **Changes** | What did a copy change? SKILL.md body diff, tools, folder files, script line diffs, and skill checks. |
| **Scan a repo** | Which SKILL.md files in a repo are copies, how stale are they? Markdown / JSON / SARIF report. |

The plan and screen designs were made with Claude.

For a screen-by-screen walkthrough with screenshots of each flow, see [WALKTHROUGH.md](WALKTHROUGH.md).

## Run

> **Note on data.** The Lineage Explorer reads about 5.5 GB of parquet files that the pipeline creates. These files
> are too large to check into git, so the repository contains screenshots of every screen instead
> ([WALKTHROUGH.md](WALKTHROUGH.md)).

From the repository root, with the `.venv` set up:

```bash
.venv/bin/pip install -e ".[app]"
cd lineage_explorer && ../.venv/bin/streamlit run app.py
```

Then open http://localhost:8501. Each screen's state is in the URL, so any view can be linked, for example
`?view=forward&lineage=anthropics/skills::skills/skill-creator`.

## Data and the download rule

The app reads only what is already on disk:

- `src/data/skill_genealogy/*.parquet`: stage 2a–10 tables (`family_tree`, `lineages`, `copy_files`, `copy_staleness`, `copy_changes`, `copy_folder_changes`, …)
- `registry_history/registry_history_texts.parquet` and `copied_skill_history/copied_skill_history_texts.parquet`: texts by blob id, for SKILL.md and script diffs
- `src/data/gitskills_data/data/artifacts`: the dataset's SKILL.md texts, for copies without downloaded history

It makes no GitHub API calls and never re-fetches registries. The one download is a repo given to **Scan** that is
not in the dataset: a blobless clone (commits and file lists, plus the contents of its SKILL.md files only), deleted
after the scan. Live scans match exact blob ids and text after cleanup (`normalized_sha`); MinHash near matches need a
band-key index that is not built yet.

## Layout

| File | What it does |
|---|---|
| `app.py` | Entry point and routing by `?view=` |
| `explorer/data.py` | Paths, one DuckDB connection with a view per table, text lookup by blob id |
| `explorer/queries.py` | Every read: search, lineage, family tree with descendant counts, children buckets and pages, trace back, copy details, repo scan |
| `explorer/checks.py` | Skill checks taken from SkillEvaluator's Tier 1 ideas, run on both the registry side and the copy |
| `explorer/diffs.py` | SKILL.md body diff (same as stage 9) and script line diffs |
| `explorer/live_scan.py` | Scan of a repo outside the dataset (the only network use) |
| `explorer/report.py` | Scan reports as Markdown, JSON and SARIF |
| `explorer/ui.py` | Theme CSS, pills, cards, state bar, navigation |
| `explorer/pages/*.py` | One module per screen |
| `.streamlit/config.toml` | Blue and grey theme |

## Tests

```bash
.venv/bin/python -m pytest -q tests/lineage_explorer
```

```bash
.venv/bin/python -m pytest -q -m data tests/lineage_explorer
```

The first runs the checks, diffs and reports on small texts. The second runs the query layer on the full tables
against the numbers on the plan page (skill-creator family, NinjaClaw-Nano scan, comfyui changes, `run_workflow.py`
diff), with network connections blocked.

## Notes

- Copy-of-copy links are the closest earlier text by MinHash. Links under 0.5 are guesses and are hidden by default.
- Children buckets use the pipeline's cutoffs exactly (≥ 0.80, 0.50–0.80, < 0.50).
- Tool lists are split on commas and on spaces outside parentheses, so a format change alone is not a tool change
  (stage 9 splits on commas only; fixing it there is still to do).
- Skill checks are pattern matches, not security verdicts.
