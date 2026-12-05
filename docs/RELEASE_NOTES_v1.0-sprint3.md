# Release v1.0-skill-geneaology

Tag: [`v1.0-skill-geneaology`](https://github.com/TJ690/SWE-Group-Project--Project-3/tree/v1.0-skill-geneaology) · Sprint 3 submission

The Sprint 3 release of the project. It holds two studies of the GitSkills dataset (MSR 2027 Mining Challenge): the authorship-signal pipeline from Sprints 1–2 (`skillsig`) and the skill genealogy from Sprint 3 (`skill_genealogy`).

## What is in it

| Part | Where |
|---|---|
| Authorship pipeline (Sprints 1–2) | `src/skillsig/`, [docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md](PIPELINE_RUNBOOK_SKILLSIGNAL.md), [report/sprint2_report.md](../report/sprint2_report.md) |
| Skill genealogy pipeline (Sprint 3) | `src/skill_genealogy/`, [PIPELINE_RUNBOOK.md](../PIPELINE_RUNBOOK.md) |
| Sprint 3 report, with references | [report/sprint3_report.md](../report/sprint3_report.md), [report/references.bib](../report/references.bib) |
| Research question, data dictionary, threats | [RESEARCH_QUESTION.md](../RESEARCH_QUESTION.md), [DATA_DICTIONARY.md](../DATA_DICTIONARY.md), [THREATS_TO_VALIDITY.md](../THREATS_TO_VALIDITY.md) |
| Summary tables | `results/skill_genealogy/*.csv` |
| Validation | `results/skill_genealogy_validation/`, [error analysis](skill_genealogy/ERROR_ANALYSIS.md) |
| Figures and their code | `figures/skill_genealogy_presentation/`, [scripts/skill_genealogy/report_figures/](../scripts/skill_genealogy/report_figures/README.md) |
| Presentation and demo plan | [presentation/skills.pptx](../presentation/skills.pptx), [presentation/DEMO_PLAN.md](../presentation/DEMO_PLAN.md) |
| Skill Lineage Explorer (web app) | `lineage_explorer/` |
| Sprint records | [docs/sprints/](sprints/README.md) |
| AI use | [ai-use-log.md](../ai-use-log.md) |

## Main results

- 19.5% of English skill texts outside the registries are copies of a registry skill (1,443,524 copy files in 62,613 repositories).
- 87.5% of the 995,829 copies that can be compared with the release they started from keep the body as it was copied.
- 63.8% of the 1,094,213 copies still online are stale (52.9% without the largest hub).
- 3.1% of the 856,896 copies whose history holds an exact registry release ever took a newer release.
- 15.2% of 947,353 live copies missed a targeted fix: a release whose commit subject names a fix and that touched fewer than 20 skills. This is a keyword rule, not a hand label.

## Reproduce

**Rebuild the Sprint 3 results.** This needs the saved GitHub downloads from November 2026, which are not in the repository (about 20 GB).

1. Set up and download the dataset: [README.md](../README.md) (Python environment, 13 GB Hugging Face download).
2. Follow [Rebuilding the Sprint 3 report's numbers](../PIPELINE_RUNBOOK.md#rebuilding-the-sprint-3-reports-numbers) in the runbook. It runs the offline stages on the saved downloads, then the summary tables, the validation checks, the report tables and the figures ([figure README](../scripts/skill_genealogy/report_figures/README.md)).
3. Tests: `python -m pytest -q tests/skill_genealogy`.

**Rerun with current GitHub histories.** Without the saved downloads, run every stage in [PIPELINE_RUNBOOK.md](../PIPELINE_RUNBOOK.md), including the four GitHub download stages. The GitSkills dataset stays at the same pinned revision; the GitHub histories have changed since November 2026, so the numbers will differ from the report.

A dev run on 30 registries (`--dev`) checks the chain; its numbers are not results.

## Data

- GitSkills: Hugging Face `mvaccargiu/gitskills`, snapshot ending 20 July 2026. Not in the repository.
- Registry and copy histories: cloned from GitHub in November 2026. Not in the repository (about 20 GB of text). A new download gives different numbers, because repositories change.
- Stage tables (`src/data/skill_genealogy/`) are rebuilt by the pipeline and not committed.

## Known limits

- Link precision, registry kinds and registry change kinds are not hand-checked yet.
- The skill security scan has run on the dev sample only.
- The stale share depends on one large hub and on the 30-day cutoff; both are reported in the [report](../report/sprint3_report.md#67-the-stale-share-depends-on-choices-we-report).
- The full list is in [THREATS_TO_VALIDITY.md](../THREATS_TO_VALIDITY.md).
