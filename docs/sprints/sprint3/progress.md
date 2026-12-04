# Sprint 3 Progress

This document records work completed in Sprint 3 (29 October – 18 November 2026, with the analysis and presentation finished by 3 December). See the [Sprint 3 retrospective](retrospective.md) for lessons learned. The full results are in the [Sprint 3 report](../../../report/sprint3_report.md).

## Change of focus

Sprint 2 found that copied text is a large part of the authorship signal: 16% of skills are highly templated, and 36% of skills with a disclosed agent also show reuse. The authorship labels could not say who copied whom. Sprint 3 therefore built a **skill genealogy**: which registry skill each copy came from (RQ1), what copiers change (RQ2), and whether copies keep up (RQ3). The decision is issue #74; the questions are in [RESEARCH_QUESTION.md](../../../RESEARCH_QUESTION.md).

## Completed work

Each stage is a module in `src/skill_genealogy/` with a design note in [docs/skill_genealogy/design](../../skill_genealogy/design/README.md) and a stage report in [docs/skill_genealogy/report](../../skill_genealogy/report/).

| Stage | Issue | Result |
|---|---|---|
| Language of every skill text | #58, #60 | 1,633,285 English texts (87.0%) |
| Choose the registries | #59 | 4,806 registries by a written rule; a file-tree check added 1,240 |
| Registry history | #61, #62, #63 | Git history of every registry by blobless clone, no API quota |
| Registry READMEs and kinds | #64, #65 | 4,060 sources, 702 copiers, 44 unclear |
| Registry lineages and package versions | #66, #67 | 188,787 lineages, 817,485 text versions |
| Text signatures and re-hosts | #68, #69 | 19,779 registry skills (10.5%) are re-hosts |
| Copies in the dataset | #70 | 1,443,524 copy files linked to a registry version |
| Copied-skill history | #71 | History of every repository holding a copy |
| Origins and families | #72 | Origin version for each copy |
| Family trees | #87, #88 | One tree per family |
| Copy changes | #89, #91 | Text and folder compared with the origin; risky script flags |
| Staleness | #92 | Copy state, lag, missed updates, sync events |
| Summary tables and sensitivity | #76, #77 | `results/skill_genealogy/*.csv` |
| Link recall | #73 | 98.5% of 42,560 proven copies found |
| Skill security scan | – | Six static scanners, dev run only |
| Reproduction check | #80 | README and runbook followed from a clean checkout |

Also done:
- **Rerun on 27 November.** Text signatures now use the full body. Similarity chains between texts with no registry source were removed (no `cluster` link, no `independent` families). Copies are split by presence, so RQ2 and RQ3 count only copies still online.
- **Validation.** Planted copies run through the real pipeline code (`scripts/skill_genealogy/checks/planted_copies.py`) and a search for missed copies (`missed_copies.py`).
- **Follow-up analyses.** Missed fixes, source credit and unchecked updates (`scripts/skill_genealogy/analysis/19`–`24`).
- **Skill Lineage Explorer** (`lineage_explorer/`): a web app where a user submits a repository and sees each skill's source, edits and missed releases.
- **Final presentation** (`presentation/skills.pptx`), with every figure drawn by `scripts/skill_genealogy/report_figures/`.
- **Report and threats.** [Sprint 3 report](../../../report/sprint3_report.md) with references, [threats to validity](../../../THREATS_TO_VALIDITY.md) mapped to the six course categories, and an [error analysis](../../skill_genealogy/ERROR_ANALYSIS.md).
- **Process files.** [ai-use-log.md](../../../ai-use-log.md) updated (#82).

## Results in one table

| Question | Result |
|---|---|
| RQ1 | 19.5% of English texts outside the registries are registry copies; 77.9% of copies with a known arrival came in bundles of 20+ folders |
| RQ2 | 87.5% of copies keep the body unchanged; a copier's edits are smaller than registry updates |
| RQ3 | 63.8% of present copies are stale (52.9% without the largest hub); 3.1% ever took a newer release; 15.2% missed a targeted fix (commit-subject rule) |

## Not done in Sprint 3

| Item | Issue | Status |
|---|---|---|
| Score every version of each copy against four texts | #90 | Built (`copy_version_similarity`); issue not closed |
| Hand-label about 300 registry changes (two raters) | – | Not started; needed before the missed-fix claim is a measured share |
| Fill the error analysis sheet | – | Replaced by the [hand review](../../../hand_review/README.md): 150 cases, one rater, done ([report §6.9](../../../report/sprint3_report.md#69-a-hand-review-of-the-rules)) |
| Hand-check 487 low-confidence registry kinds | – | Not started |
| Resolve annotators' disagreements (authorship study) | #55 | Open |
| Decide whether RQ2 stays in scope | #56 | Decided in practice (RQ2 is answered); issue not closed |
| Security scan on the full data | – | Dev only |

## Planned work for the final week

- Tag the release `v1.0-sprint3` and close the issues that the release finishes.
- Write individual reflections ([template](../reflection_template.md)).
