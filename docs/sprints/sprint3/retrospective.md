# Sprint 3 Retrospective

## Most important process improvement

**One issue, one stage, one design note.** In Sprint 2 large changes went in as a few big commits, and it was hard to see why a number had changed. In Sprint 3 each pipeline stage had its own issue (#58–#92), was committed with the issue number in the message, and got a design note and a stage report. A dev run on 30 registries came before each full run. When the 27 November rerun changed the numbers, every change could be traced to a stage, an issue and a setting.

Other process improvements:

- The Sprint 2 results were weak: readers agreed with only 20% of the likely-human labels, and with each other at a kappa of about 0.3. Before building Sprint 3, we read how other studies measure copied code and outdated software. This helped us choose a question our data could answer, using measures that others already use.
- **Code split into stages.** Each stage reads the saved tables of earlier stages and writes its own, so a stage can be rerun on its own without repeating the ones before it.
- **Saving and logging during downloads.** The downloads took many hours: the full history of 4,806 registries and about 61,000 copy repositories. Each repository was saved as soon as it finished, so a stopped run started again where it stopped. Every repository wrote a log line and every run kept a log file, so failures could be found and rerun.
- **A small run before the full run.** Each stage ran first on 30 registries (with at least 3 hubs) in a separate dev folder. The full run started only after the dev output was checked, and the two runs could not overwrite each other.

What we still need to improve: pull requests were not reviewed. The genealogy work reached `main` through one large pull request (#93, 28 commits) with no review. The course asks that major work is not merged without review from another member.

## What went well

- The new question could be checked against real evidence. In Sprint 2 there was no reliable way to know who wrote a skill. In Sprint 3, git history showed where 42,560 copies came from, so we could measure how well the pipeline found copies.
- **Blobless git clones** gave the full history of 4,806 registries and about 61,000 copy repositories in about 10 hours, with no GitHub API quota.
- **Validation without hand labels.** Copies proven by their own git history (42,560) and planted copies with a known source gave measured recall and showed the limits of the line check.
- **Sensitivity splits from the start.** Reporting with and without the largest hub showed early that one registry moves the stale share by 11 points.
- **Figures from code.** Every figure in the deck is drawn from the stage tables, so the slides were redrawn after the rerun without retyping numbers.
- **Offline after the downloads.** Only four stages use the network. Every other stage reruns on saved tables.

## What was challenging

- **Scale on a laptop.** The registry history is 20 GB of text on a 16 GB machine. Several stages had to be rewritten to batch texts and cap DuckDB memory (#60, #63).
- **Copiers look like sources.** One crawler holds 312,153 skill folders. Without the registry-kinds stage it would have been the origin of most copies.
- **A late rerun.** Similarity chains between texts with no source joined texts that shared almost nothing. Removing them on 27 November changed many numbers, and the stage reports and the report draft had to be updated after the presentation.
- **Hand checks were left to the end.** The registry-change labels, link precision and registry kinds are still unchecked by hand, so the missed-fix result is an upper bound.
- Contribution to the coding work was uneven across the team.

## What we learned about the data and the problem

- About one in five English skill texts is a copy of a registry skill, and copies are rarely edited or updated.
- Exact matching finds only 17% of proven copies. A line check finds 98%, because copies grow but keep the registry's lines.
- "Stale" alone says little. What matters is what the missed update changed, which needs hand labels.
- Skills have no field for their source or version, and under 4% of copies name their source in the text.

## What changed in our backlog and plan

- The research question moved from authorship (RQ in Sprint 1–2) to genealogy (#74). The authorship study is kept as the first part of the project and is the reason for the change.
- RQ2 (maintenance), a stretch goal in Sprint 2 (#54, #56), became a main question.
- The provenance web app became the Skill Lineage Explorer.
- New items: missed fixes, source credit and a skill security scan, added after the first RQ3 results.
