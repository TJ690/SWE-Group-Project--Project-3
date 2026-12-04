# Demo plan: Sprint 3

The Sprint 3 demo was given with the slide deck [skills.pptx](skills.pptx) (24 slides, title slide dated 30 November 2026). This page records what the demo showed and in what order.

## Goal

Show the audience three things:

1. Some copied skills keep instructions that their source later changed, and those instructions may affect what an agent does.
2. The genealogy pipeline links copies to a source skill and version, and measures what changed and which updates were missed.
3. The results answer the three research questions, and the checks behind them are reported.

## Presenters

The four team members split the slides among themselves:

| Presenter | Slides | Covers |
|---|---|---|
| Jayden | 1–5 | Opening example, and the first half of the problem: no source field, and how an agent reads a skill |
| Terry | 6–10 | What skills can do (commands, permissions, scripts), the move from Sprint 2 to Sprint 3, and the data |
| Venkat | 11–16 | Pipeline, history download, RQ1, RQ2, and RQ3 updates and lag by source |
| Jalil | 17–24 | Missed updates and fixes, validation, challenges, takeaways, use, future work and questions |

## Running order

| Part | Slides | What it shows |
|---|---|---|
| Opening example | 1–2 | Two registry fixes that copies missed: a step that runs `sudo apt install` (still in 904 repositories) and an old worktree path (still in 689). 17,005 repositories hold a copy that missed a fix and still contain a line the fix removed. |
| Problem | 3–7 | A copied skill has no field for its source or version. How an agent reads a skill (name and description, the whole file, extra files). Skills run commands, grant tool permissions in `allowed-tools`, and run scripts the model does not read. |
| From Sprint 2 to Sprint 3 | 8–9 | Why the authorship question was dropped (low agreement between readers, weak text signals, little commit history), and the new question: where each copy comes from. Headline numbers. |
| Data and method | 10–12 | The data (GitSkills snapshot, 4,806 registries, 1.44 million copy files), the pipeline diagram, and how the history was downloaded with blobless clones and no GitHub API calls. |
| RQ1: origin | 13 | About one in five English skill texts outside the registries is a copy; the five most-copied registry skills. |
| RQ2: change | 14 | 87.5% of the 995,829 copies that can be compared with their starting release have the same body text; change states, and edits by arrival group. |
| RQ3: staleness | 15–17 | Most copies are not updated (3.1% ever update), lag by source, and missed updates that changed commands, network references or scripts. |
| RQ3 follow-up: missed fixes | 18 | One in seven live copies missed a targeted fix (keyword rule on commit subjects, not a hand label). |
| Validation | 19 | Recall on copies proven by git history and the planted-copy checks. |
| Challenges, takeaways, use | 20–22 | Under-counted registries, history at scale, one large copier, updates that cannot be followed; three takeaways; who can use the results, including the Skill Lineage Explorer. |
| Future work and close | 23–24 | Security scans across the family tree, a stronger Lineage Explorer, questions. |

## Points to make clear

- A link says two texts are the same skill. It does not prove who copied whom.
- Each share has its own base: 995,829 comparable copies for edits, 856,896 checkable copies for updates, 947,353 live copies for missed fixes.
- The missed-fix figure comes from a rule on commit subjects and has not been checked by hand.
- The stale share depends on one large hub (63.8% with it, 52.9% without) and on the 30-day cutoff.

## Materials

| Material | Where |
|---|---|
| Slide deck | [presentation/skills.pptx](skills.pptx) |
| Figures | `figures/skill_genealogy_presentation/`, drawn by the modules in [scripts/skill_genealogy/report_figures/](../scripts/skill_genealogy/report_figures/README.md). The pipeline diagrams have no code. |
| Numbers on the slides | The summary tables in `results/skill_genealogy/` and the report tables in `results/skill_genealogy/report_tables/`; see the [Sprint 3 report](../report/sprint3_report.md) |
| Skill Lineage Explorer | `lineage_explorer/`; run it as described in [lineage_explorer/README.md](../lineage_explorer/README.md) |
