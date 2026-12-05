# SWE-Group-Project--Project-3 - Agent Skills in the GitSkills Dataset

## Overview
This project studies agent skills (`SKILL.md` files) in the GitSkills dataset, for the MSR 2027 Mining Challenge. The question changed over three sprints:

| Sprint | Question | Outcome | Report |
|---|---|---|---|
| 1 | What does the dataset hold, and can simple rules label who wrote a skill? | Half of all `SKILL.md` files are exact copies; first label rules for human, agent-assisted and templated skills | [Sprint 1](report/sprint1_report.md) |
| 2 | Can structure, wording and commit history tell human, agent-assisted and templated skills apart, and how reliable are these signals? | The `skillsig` pipeline. The signals proved weak: two readers agreed on only 53–67% of labels, and the best text model reached an AUC of 0.71 | [Sprint 2](report/sprint2_report.md) |
| 3 | Where do skills come from, what do copiers change, and do copies keep up with their source? | The skill genealogy pipeline: about one in five English skill texts outside the registries is a copy of a registry skill | [Sprint 3](report/sprint3_report.md), [final report (PDF)](report/final_report/final_report.pdf), [release notes](docs/RELEASE_NOTES_v1.0-sprint3.md) |

The authorship labels are clues, not confirmed facts. Sprint 3 changed question because copying could be measured and authorship could not.

**Release:** the Sprint 3 submission is tagged [`v1.0-skill-geneaology`](https://github.com/TJ690/SWE-Group-Project--Project-3/tree/v1.0-skill-geneaology) ([release notes](docs/RELEASE_NOTES_v1.0-sprint3.md)).

## Two studies
This repository holds two studies with different research questions. Sprints 1–2 asked whether structure, wording and commit history can tell human, agent-assisted and templated skills apart (the skill signal study, `skillsig`). We did not continue it, because after two sprints we could not find a reasonably satisfying answer: readers often disagreed with each other, and the text signals were weak. Sprint 3 started a new study, the skill genealogy, which is the final work of the project. Its documents have no suffix (`RESEARCH_QUESTION.md`, `DATA_DICTIONARY.md`, `THREATS_TO_VALIDITY.md`, `PIPELINE_RUNBOOK.md`). We kept the skill signal work as a record of what we did; its documents end in `_SKILLSIGNAL`.

## Quick links

| | Sprint 1 | Sprint 2 | Sprint 3 |
|---|---|---|---|
| Report | [sprint1_report.md](report/sprint1_report.md) | [sprint2_report.md](report/sprint2_report.md) | [sprint3_report.md](report/sprint3_report.md), [final report (PDF)](report/final_report/final_report.pdf) |
| Research question | [RESEARCH_QUESTION_SKILLSIGNAL.md](RESEARCH_QUESTION_SKILLSIGNAL.md) | [RESEARCH_QUESTION_SKILLSIGNAL.md](RESEARCH_QUESTION_SKILLSIGNAL.md) | [RESEARCH_QUESTION.md](RESEARCH_QUESTION.md) |
| Data dictionary | [DATA_DICTIONARY_SKILLSIGNAL.md](DATA_DICTIONARY_SKILLSIGNAL.md) | [DATA_DICTIONARY_SKILLSIGNAL.md](DATA_DICTIONARY_SKILLSIGNAL.md) | [DATA_DICTIONARY.md](DATA_DICTIONARY.md) |
| Threats to validity | [THREATS_TO_VALIDITY_SKILLSIGNAL.md](THREATS_TO_VALIDITY_SKILLSIGNAL.md) | [THREATS_TO_VALIDITY_SKILLSIGNAL.md](THREATS_TO_VALIDITY_SKILLSIGNAL.md) | [THREATS_TO_VALIDITY.md](THREATS_TO_VALIDITY.md) |
| How to run | [notebooks](#sprint-1-exploratory-notebooks) | [PIPELINE_RUNBOOK_SKILLSIGNAL.md](docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md) | [PIPELINE_RUNBOOK.md](PIPELINE_RUNBOOK.md) |
| Progress | [progress](docs/sprints/sprint1/progress.md) | [progress](docs/sprints/sprint2/progress.md) | [progress](docs/sprints/sprint3/progress.md) |
| Retrospective | [retrospective](docs/sprints/sprint1/retrospective.md) | [retrospective](docs/sprints/sprint2/retrospective.md) | [retrospective](docs/sprints/sprint3/retrospective.md) |
| Release and demo | | | [release notes](docs/RELEASE_NOTES_v1.0-sprint3.md), [slides](presentation/skills.pptx), [demo plan](presentation/DEMO_PLAN.md) |

Also: the [AI-use log](ai-use-log.md) (how the team used AI tools and how the output was checked) and the [GitHub project board](https://github.com/users/TJ690/projects/2) (backlog and sprint tasks).

## Getting started
Pick what you need. Only the last two choices need the 13 GB dataset.

| Goal | What you need |
|---|---|
| **Inspect the published results** | This repository only: the [Sprint 3 report](report/sprint3_report.md), its tables in [`results/skill_genealogy/report_tables/`](results/skill_genealogy/report_tables) and the figures in `figures/skill_genealogy_presentation/` |
| **Install and run the tests** | [Setup](#setup), then the core tests below (a few minutes, no dataset) |
| **Reproduce the Sprint 3 snapshot** | The dataset at the pinned revision ([Dataset acquisition](#dataset-acquisition)), plus the GitHub histories saved in November 2026 (about 20 GB, not in the repository) |
| **Rerun with current GitHub histories** | The dataset at the same pinned revision, and new GitHub downloads by four pipeline stages ([Sprint 3](#sprint-3-skill-genealogy)). The GitHub histories have changed since November 2026, so the numbers will differ from the report. |

Core tests, without the dataset, network or optional scanners:

```bash
python -m pytest -q tests/skill_genealogy -m "not data and not network and not scanners"
```

The scanner checks (`-m scanners`) need `bandit`, `semgrep`, `skill-scanner` and the other tools listed in the [runbook](PIPELINE_RUNBOOK.md#skill-security), and their results depend on the installed tool versions.

## Team

The repository history records contributions from Venkat Repaka
(`venkatrepaka-umich`), Jayden Cathey (`Jayden-Cathey`), and Terry (`TJ690`).

| Sprint 2 role | Assignment |
|---|---|
| Product Owner | Jayden Cathey (`Jayden-Cathey`) |
| Scrum Master | Venkat Repaka (`venkatrepaka-umich`) |
| Developer / Researcher | Venkat Repaka (`venkatrepaka-umich`) |
| Researcher | Terry (`TJ690`) |

| Sprint 3 role | Assignment |
|---|---|
| Product Owner | Venkat Repaka (`venkatrepaka-umich`) |
| Scrum Master | Terry (`TJ690`) |
| Developer / Researcher | Venkat Repaka (`venkatrepaka-umich`) |
| Researcher | Jayden Cathey (`Jayden-Cathey`) |

## Repository structure

| Group | Paths |
|---|---|
| Shared | `src/data/download_data.py`, `db/`, `report/`, `docs/`, `figures/` |
| Authorship study (Sprints 1–2) | `src/skillsig/`, `src/notebooks/`, `elicitation/`, `RESEARCH_QUESTION_SKILLSIGNAL.md`, `DATA_DICTIONARY_SKILLSIGNAL.md`, `THREATS_TO_VALIDITY_SKILLSIGNAL.md`, `docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md` |
| Skill genealogy (Sprint 3) | `src/skill_genealogy/`, `scripts/skill_genealogy/`, `lineage_explorer/`, `presentation/`, `RESEARCH_QUESTION.md`, `DATA_DICTIONARY.md`, `THREATS_TO_VALIDITY.md`, `PIPELINE_RUNBOOK.md` |
| Project records | `docs/sprints/`, `ai-use-log.md` |

## Setup
Use Python 3.13 or newer. Commands below are run from the repository root.

1. Clone the repository:
   ```bash
   git clone https://github.com/TJ690/SWE-Group-Project--Project-3
   cd SWE-Group-Project--Project-3
   ```

2. Create and activate a virtual environment.

   macOS and Linux:
   ```bash
   python3 -m venv .venv
   source .venv/bin/activate
   ```

   Windows (PowerShell):
   ```powershell
   python -m venv .venv
   .venv\Scripts\Activate.ps1
   ```
   The shell prompt shows `(.venv)` while the environment is active. Leave it with `deactivate`.

3. Install the project and its dependencies. Use **either** option.

   **Option A: from `pyproject.toml`**
   ```bash
   pip install -e ".[data,notebook,dev]"
   ```
   `-e .` installs both packages from this folder, `skillsig` (Sprints 1–2) and `skill_genealogy` (Sprint 3), and code changes take effect without reinstalling. The groups in brackets add extras:

   | Group | Adds | Needed for |
   |---|---|---|
   | `data` | the dataset downloader | any pipeline run |
   | `dev` | pytest and ruff | the tests |
   | `notebook` | Jupyter and seaborn | Sprint 1 notebooks only |
   | `app` | Streamlit | the Skill Lineage Explorer |
   | `security` | the static scanners | the skill security scan and the scanner tests |

   Leave out any group you don't need; the quotes stop zsh from reading the brackets as a pattern.

   **Option B: from `requirements.txt`**
   ```bash
   pip install -r requirements.txt
   ```
   This installs the `data`, `notebook`, `dev` and `app` groups, but not `security`. `requirements.txt` reads its list from `pyproject.toml`, so versions are defined in one place.

## Dataset acquisition
The analysis uses the full GitSkills dataset (Hugging Face: [mvaccargiu/gitskills](https://huggingface.co/datasets/mvaccargiu/gitskills)). It is about 13 GB, so it is never committed to git. The downloader pins the Hugging Face revision `ebab17454a7c236f8f26b183567f1a126f42e3f8`, the snapshot used in Sprints 1–3, so a new download holds the same files.

### Where the data lives
Both folders sit under `src/data/` and are listed in `.gitignore`:

```
src/data/
  download_data.py          tracked: downloads the dataset
  gitskills_data/           ignored: raw dataset (download)
    data/
      artifacts/*.parquet
      artifact_siblings/*.parquet
      mining_runs/*.parquet
      repos/*.parquet
  generated_data/           ignored: derived files built from the raw data
    skill_features.parquet
    file_agents.parquet
    repo_profile.parquet
    sibling_files.parquet
```

Keep these exact paths. The notebooks in `src/notebooks/` and the SQL in `db/` read from them. Run `git status` after downloading. It should list no files under `src/data/` other than `download_data.py`.

### 1. Download the raw data
With the virtual environment active (see Setup), run the script from `src/data/`. It writes to `./gitskills_data`, relative to the current folder:

```bash
cd src/data
python download_data.py
cd ../..
```

The download is large and can take a long time. Re-running the script resumes and skips files that are already complete. Check that `src/data/gitskills_data/data/artifacts/` contains `part-*.parquet` files.

### 2. Build the generated files
These files are needed only for the Sprint 1 notebooks and the Sprint 2 pipeline, not for the skill genealogy.

The EDA notebooks also read four derived Parquet files. Each is built by one SQL script in `db/`. Run these from the repository root. DuckDB is already installed by step 3 of the Setup:

```bash
mkdir -p src/data/generated_data
python -c "import duckdb; duckdb.connect().execute(open('db/content_and_structure.sql').read())"
python -c "import duckdb; duckdb.connect().execute(open('db/agent_ecosystem.sql').read())"
python -c "import duckdb; duckdb.connect().execute(open('db/repos.sql').read())"
python -c "import duckdb; duckdb.connect().execute(open('db/siblings_data.sql').read())"
```

| Script | Writes |
|---|---|
| `db/content_and_structure.sql` | `generated_data/skill_features.parquet` |
| `db/agent_ecosystem.sql` | `generated_data/file_agents.parquet` |
| `db/repos.sql` | `generated_data/repo_profile.parquet` |
| `db/siblings_data.sql` | `generated_data/sibling_files.parquet` |

On Windows, use `mkdir src\data\generated_data` (PowerShell: `New-Item -ItemType Directory -Force src/data/generated_data`).

### 3. How the paths resolve
Keep the raw data in `src/data/gitskills_data/` and the generated files in `src/data/generated_data/`.

- **Notebooks:** Run from the repository root or a folder inside it. The notebooks find the data folders automatically. If a required file is missing, download the raw data or build the generated files first.

- **SQL scripts:** Run from the repository root. Their paths start with `src/data/`, as shown in the build commands above.

## Sprint 1: Exploratory notebooks

Before opening a notebook, point Jupyter at the project environment:

```bash
python -m ipykernel install --user --name gitskills --display-name "GitSkills (.venv)"
```

The exploratory analysis that the pipeline was built from lives in `src/notebooks/`. Each notebook runs on its own after the generated files are built: open it with the **GitSkills (.venv)** kernel and run all cells top to bottom.

| Notebook | Topic |
|---|---|
| `EDA_integrity` | Row counts, key integrity, mining runs, adoption over time |
| `EDA_copies` | Exact duplicates, most-copied skills, in-repo vs. cross-owner reuse |
| `EDA_near_duplicates` | Near-duplicate detection via whitespace merges and TF-IDF similarity |
| `EDA_names` | Skill-name distribution |
| `EDA_content` | Body length, structure, and front-matter features |
| `EDA_agents` | Agent folders (`.claude`, `.cursor`, etc.) and cross-agent mirroring |
| `EDA_authorship` | Commit history, bots, AI trailers, Claude models, revisions, bulk commits |
| `EDA_repos` | Repository size, age, stars, and context by label |
| `EDA_siblings` | Extra files bundled with skills |

## Sprint 2: Authorship pipeline (skillsig)

### Running the pipeline
After completing the Setup and Dataset acquisition above (including the generated files in step 2), the `skillsig` command-line pipeline rebuilds every table and figure. Run it from the repository root with the project environment active:

```bash
source .venv/bin/activate
pip install -e .
bash scripts/run_full.sh
```

`scripts/run_full.sh` runs every stage in order on the full dataset with `--force`: intake, registry, features, labels, evaluations, the spot-check, and the report figures. It writes tables to `results/`, figures to `figures/report/`, and a log to `logs/`. `DRY_RUN=1 bash scripts/run_full.sh` lists the steps without running them. It never overwrites finished annotations: once `results/annotation/spot_A_done.xlsx` exists, it keeps the sample and scores it instead of drawing new sheets.

To run one step, use `python -m skillsig <stage> [--only <module>] [--dev-sample] [--force]`, for example:

```bash
python -m skillsig label --only rules_v2_1
python -m skillsig export
```

`--dev-sample` runs on a 50,000-skill sample for quick checks. A step whose inputs and config are unchanged is skipped; code changes are not tracked, so add `--force` after editing code. The tests run with `python -m pytest -q`, and the full-data regression checks with `python -m pytest -q -m data tests/regression`.

| Guide | Contents |
|---|---|
| [docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md](docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md) | Every step in order, with what to check after each |
| [docs/EXECUTION_STEPS.md](docs/EXECUTION_STEPS.md) | Each step's command, inputs, outputs and data size |
| [docs/stages/](docs/stages/README.md) | Design notes for each stage |
| [docs/report/FINDINGS.md](docs/report/FINDINGS.md) | The results and their charts |

### With Claude Code or Codex
The `skillsig` stages can also be run through agent skills in Claude Code or Codex; see [SKILLS_RUNBOOK.md](SKILLS_RUNBOOK.md) and [AGENTS.md](AGENTS.md). `python scripts/output_status.py <outputs>` shows whether outputs exist and which mode built them.

## Sprint 3: Skill genealogy
The genealogy pipeline (`src/skill_genealogy/`) links copied skills to the registry skill and version they came from, compares each copy with that version, and measures which later releases it missed. It is separate from `skillsig` and uses the same Setup and dataset download.

| Guide | Contents |
|---|---|
| [PIPELINE_RUNBOOK.md](PIPELINE_RUNBOOK.md) | Every stage in order, with inputs, outputs and run times; how to rebuild the Sprint 3 numbers from saved downloads |
| [docs/skill_genealogy/design/](docs/skill_genealogy/design/README.md) | Design of each stage: what it does and why, and its limits |
| [docs/skill_genealogy/code_flow/](docs/skill_genealogy/code_flow/) | How each stage's code runs, step by step; the algorithm ids (A1, A2, …) in the source comments point here |
| [docs/skill_genealogy/report/](docs/skill_genealogy/report/) | The numbers of each stage on the full run |
| [docs/skill_genealogy/reproduce.md](docs/skill_genealogy/reproduce.md) | The stage scripts in order, and which stages download from GitHub |
| [docs/RELEASE_NOTES_v1.0-sprint3.md](docs/RELEASE_NOTES_v1.0-sprint3.md) | What the release holds, main results, and how to reproduce them |

Four stages download from GitHub. Running them again gives a newer snapshot and different numbers, so the Sprint 3 results are rebuilt from the saved downloads. The tests are in [Getting started](#getting-started).

## Limitations
- **Authorship study.** Only 24.4% of distinct skills have commit history. An AI co-author note can record an installation or sync rather than writing, and a missing note does not prove human authorship. The highly templated label means the same text appears in at least 10 files; it does not prove that a template was used. See [THREATS_TO_VALIDITY_SKILLSIGNAL.md](THREATS_TO_VALIDITY_SKILLSIGNAL.md).
- **Skill genealogy.** A link says two texts are the same skill; it does not prove who copied whom. The results rest on GitHub histories downloaded in November 2026, and a new download gives different numbers. See [THREATS_TO_VALIDITY.md](THREATS_TO_VALIDITY.md).
