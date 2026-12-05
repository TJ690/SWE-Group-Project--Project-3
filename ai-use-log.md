# AI Use Log

This log lists every AI tool the team used, what each tool did, and how the work was checked, as the course requires.

## Rules for the whole project

| Rule | What it means |
|---|---|
| **No AI labels** | No AI tool labelled any skill in a hand-labelling sheet: spot-check, trailer check, template-pair review or Sprint 3 hand review. All labels come from people. |
| **Answer keys stay apart** | Scoring code uses private answer keys to join answers to predictions. Keys are not shown to annotators or used to make their answers. |
| **People check AI work** | Each person checked their own AI-assisted work. The checks are listed in each entry below. |

## Tools at a glance

| Sprint | Tools | Main use |
|---|---|---|
| 1–2 | Cursor agent | `skillsig` pipeline code |
| 2 | Claude Code (Claude Opus 5.5) | Sprint 2 documents, planning notes |
| 2 | OpenAI Codex | Requirement review, scoring code |
| 3 | Cursor agent, Claude Code (Claude Opus 5.5), GitHub Copilot | Genealogy pipeline, apps, reports |
| 3 | ChatGPT (GPT-4o), GitHub Copilot | Slides 1–3 |
| 3 | Claude Code, ChatGPT (GPT-4o) | Subgroup check, threats section, slides 4–7 |

## Entries

### 1. Sprint 1–2 pipeline (Cursor agent)

| | |
|---|---|
| **Used for** | Writing the `skillsig` package from task cards T00–T32 in `docs/CODING_PLAN.md`; design notes in `docs/stages/`; `docs/EXECUTION_STEPS.md`. |
| **Checked by** | 437 automated tests (`python -m pytest -q`). The v1 labels are tested against the Sprint 1 notebook counts (35,768 / 80,114 / 62,798 / 1,699,301). Every output has a manifest with its inputs, settings and git commit. |

### 2. Sprint 2 documents and planning (Claude Code)

| | |
|---|---|
| **Used for** | Drafting `docs/sprints/sprint2/progress.md`, `retrospective.md`, `report/sprint2_report.md`, `SKILLS_RUNBOOK.md` and the first version of this log. Research notes in `research_notes/GitSkills provenance sprint 2 plan/`. |
| **Checked by** | Every number was read from the `results/` files. All links were checked. The team reviewed the drafts. The "What was challenging" points and the RQ2 explanation are the team's own wording. Planning estimates are not treated as findings. |

### 3. Sprint 2 review and scoring code (OpenAI Codex)

| | |
|---|---|
| **Used for** | Reviewing code, documents and results against the Sprint 2 requirements. Writing rater-agreement and scoring code, the reuse evidence report and the paired-text review package. Making conclusions and captions keep proxy labels, disclosure, reuse and authorship apart. |
| **Checked by** | Tests of agreement, label validation, paired review and answer preservation. Workbook hashes were compared with the recorded values. Wording was compared with saved results. No full rebuild of the pipeline was run. |
| **Note** | Codex did not make any human pair-review judgment. |

### 4. Sprint 3 genealogy pipeline (Venkat Repaka)

| | |
|---|---|
| **Decisions** | All architecture decisions are Venkat's: the pipeline stages and their order, the data sources, the matching rules and thresholds, and the validation design. AI tools wrote code and drafts to these decisions; they did not make them. |
| **Used for** | Writing the `src/skill_genealogy/` pipeline from task cards G01–G39 (registry history, copy detection, families, changes, staleness, security scan). Writing the hand review app (`hand_review/`), the Lineage Explorer (`lineage_explorer/`) and the figure scripts (`scripts/skill_genealogy/report_figures/`). Drafting the design notes, stage reports, `report/sprint3_report.md`, `docs/skill_genealogy/ERROR_ANALYSIS.md`, `THREATS_TO_VALIDITY.md`, the final report and the progress notes. |
| **Checked by** | 412 automated tests in `tests/skill_genealogy/` and `tests/lineage_explorer/`. A planted-copy check runs copies with a known source through the real pipeline and scores the result (`results/skill_genealogy_validation/planted_copies.csv`). Every number in the reports and slides comes from `results/skill_genealogy/`, and tables and figures are made by code. Venkat read each draft before commit. |

### 5. Sprint 3 hand review (no AI labelling)

| | |
|---|---|
| **Used for** | AI wrote the app code only (entry 4). One person labelled all 150 cases. |
| **Checked by** | The app hides the code's answers until the reviewer turns them on. |
| **Limit** | Risky-script flags are always shown, so agreement on that question is not fully independent of the code (`hand_review/README.md`). |

### 6. Sprint 3 slides 1–3

| | |
|---|---|
| **Used for** | Drafting slides 1–3 of `presentation/skills.pptx` (staleness, how risks spread, problem framing). Reviewing the staleness figures, such as the 17,005 lagging repositories. |
| **Checked by** | Each number was compared with the pipeline's results files, and each claim with the registry source files. |

### 7. Sprint 3 subgroup check and threats section

| | |
|---|---|
| **Used for** | Writing `scripts/subgroups.py`. Drafting the subgroup stability part of `THREATS_TO_VALIDITY.md` and the speaker notes for slides 4–7. |
| **Checked by** | The script was compiled with `py_compile`, run on the dataset files, and its output columns were checked. Its outputs (`results/threshold_sensitivity_subgroups.csv` and `.json`) are local and not committed. Inter-rater figures were spot-checked against the raw review records. |
