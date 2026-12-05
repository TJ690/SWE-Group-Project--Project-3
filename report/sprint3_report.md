# Sprint 3 Report: Where Do Skills Come From?

## Sprint 3 deliverables

| Item | Where |
|---|---|
| Sprint 3 report | This file, [`report/sprint3_report.md`](sprint3_report.md) |
| Final report | [`report/final_report/final_report.pdf`](final_report/final_report.pdf) |
| Error analysis | [`docs/skill_genealogy/ERROR_ANALYSIS.md`](../docs/skill_genealogy/ERROR_ANALYSIS.md) |
| Hand review | [`hand_review/`](../hand_review/README.md) |
| Skill Lineage Explorer (UI app) | [`lineage_explorer/README.md`](../lineage_explorer/README.md) |
| Threats to validity | [`THREATS_TO_VALIDITY.md`](../THREATS_TO_VALIDITY.md) |
| Presentation materials | [`presentation/`](../presentation) |
| Individual reflections | [`reflections/`](../reflections) |
| Tagged revision | [`v1.0-skill-geneaology`](https://github.com/TJ690/SWE-Group-Project--Project-3/tree/v1.0-skill-geneaology) |

This report follows the [Sprint 2 report](sprint2_report.md). Sprint 2 built the authorship pipeline and found that copied content is a large part of the signal: 16% of skills are highly templated, and 36% of skills with a disclosed agent also show reuse. Sprint 3 asks where those copies come from. It builds a skill genealogy: which registry skill each copy started from, what the copier changed, and whether the copy kept up with later updates.

Section 6 gives only measured results. Section 7 gives our interpretation of them, with other explanations. Numbers are from the full run in `src/data/skill_genealogy/` after the rerun of 27 November 2026.

## 1. The question in plain words

A **skill** is a `SKILL.md` file, often with scripts next to it, that tells an AI coding agent how to do a task [[10]](#ref-10). A **registry** is a popular repository that publishes many skills. People copy skills from registries into their own projects.

Our genealogy questions:

> **RQ1, origin.** Is a skill a copy of a registry skill, and of which version?
>
> **RQ2, change.** What do people change when they copy a skill?
>
> **RQ3, staleness.** Do copies fall behind the registry they came from?

The full statement is in [RESEARCH_QUESTION.md](../RESEARCH_QUESTION.md).

**What we did in this sprint:**

1. **Chose the registries by a rule.** Sprint 2 used 31 hand-picked registries. We labelled the language of every skill text and chose every repository with 100+ stars and 5+ English skills. A check of repository file trees added 1,240 registries that GitSkills under-counted, such as `anthropics/skills`. The result is 4,806 registries. Stories: [#58](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/58), [#60](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/60), [#59](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/59).
2. **Downloaded the registry histories.** We cloned the git history of every registry (7.9 million file changes) without using the GitHub API, and fetched each registry's README. Stories: [#61](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/61), [#62](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/62), [#63](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/63), [#64](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/64).
3. **Labelled each registry as a source or a copier.** Crawlers and catalogues that only collect other people's skills (702 registries) are never used as an origin. Stories: [#65](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/65).
4. **Built the version history of each registry skill.** 188,787 registry skills (lineages) with 817,485 text versions, for the `SKILL.md` text and for the whole skill folder. Stories: [#66](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/66), [#67](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/67).
5. **Found the registries that re-host each other.** 10.5% of registry skills are re-hosts of an older registry skill, so each copy is linked to the registry that had the skill first. Stories: [#68](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/68), [#69](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/69).
6. **Linked every dataset copy to a registry version.** Exact text, MinHash similarity [8] and a line check found 1,443,524 copy files in 62,613 repositories. Stories: [#70](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/70).
7. **Downloaded the history of every repository with a copy.** 12.1 million file changes, so we can see when each copy arrived and what happened to it later. Stories: [#71](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/71).
8. **Gave each copy an origin and a family tree.** Each copy gets the registry version it came from, and each family of copies gets one tree. Stories: [#72](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/72), [#87](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/87), [#88](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/88).
9. **Measured what copiers change (RQ2).** Each copy is compared with its origin: the text, every later version of the copy, the scripts in the folder and the `allowed-tools` field. Stories: [#89](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/89), [#90](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/90), [#91](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/91).
10. **Measured whether copies keep up (RQ3).** Each copy gets a state (stale, behind, up to date, orphaned and others), a lag in days, the updates it missed, and the updates it took. A separate rule finds copies that missed a fix. Stories: [#92](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/92).
11. **Checked the results.** Recall on 42,560 copies proven by git history, planted copies run through the real pipeline code, a search for missed copies, sensitivity splits, and an error analysis sheet. Stories: [#73](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/73), [#77](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/77), [#80](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/80).
12. **Reran everything on 27 November** after three fixes: signatures on the full text, no similarity chains, and RQ2 and RQ3 counted only on copies still online. Stories: [#76](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/76).
13. **Built extra outputs.** A security scan of skill folders with six static scanners (dev run only), the Skill Lineage Explorer web app (`lineage_explorer/`), and the final presentation, with every figure drawn by code. Stories: [#81](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/81).

**All Sprint 3 stories:**

| Story | Title | Status |
|---|---|---|
| [#58](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/58) | Label the language of every skill text | done |
| [#59](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/59) | Choose the registries (skill sources) | done |
| [#60](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/60) | Skill language labelling runs out of memory | done |
| [#61](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/61) | Download the git history of the registries | done |
| [#62](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/62) | Registry history misses skills that were deleted before the download | done |
| [#63](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/63) | Registry history stalls on very large registries | done |
| [#64](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/64) | Download the README of every registry | done |
| [#65](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/65) | Label each registry as a source or a copier | done |
| [#66](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/66) | Build registry lineages (versions of each source skill) | done |
| [#67](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/67) | Build package versions (versions of the whole skill folder) | done |
| [#68](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/68) | Remove template lines and make text signatures | done |
| [#69](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/69) | Find registries that copy from other registries | done |
| [#70](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/70) | Find copies of registry skills in the dataset | done |
| [#71](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/71) | Download the history of copied skills | done |
| [#72](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/72) | Assign each copy its origin and each text its family | done |
| [#73](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/73) | Measure how many proven copies each text method finds | done |
| [#74](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/74) | Decide Sprint 3 research focus and update RESEARCH_QUESTION.md | done |
| [#75](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/75) | Clean up generated files and ignore rules | done |
| [#76](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/76) | Produce final results for the pipeline | done |
| [#77](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/77) | Robustness and sensitivity checks | done |
| [#78](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/78) | Complete draft report | done |
| [#79](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/79) | Updates THREATS_TO_VALIDITY.md for the final report | done |
| [#80](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/80) | Check that a new user can reproduce the main results | done |
| [#81](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/81) | Presentation materials | done |
| [#82](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/82) | Update ai-use-log.md | done |
| [#83](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/83) | Sprint 3 retrospective | done |
| [#84](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/84) | Individual contribution and reflection | done |
| [#87](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/87) | Build a tree for each family | done |
| [#88](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/88) | Build a tree for each family | done |
| [#89](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/89) | Compare each copy with the version it started from | done |
| [#90](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/90) | Score every version of each copy against four texts | done |
| [#91](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/91) | Compare each copy's folder and flag risky scripts | done |
| [#92](https://github.com/TJ690/SWE-Group-Project--Project-3/issues/92) | Measure how far each copy is behind its registry | done |

The full sprint record is in [docs/sprints/sprint3/progress.md](../docs/sprints/sprint3/progress.md).

## 2. Background

### 2.1 What Sprint 2 left open

- Templated labels find reuse but cannot say who copied whom. Exact sharing does not give a direction.
- The 31 hand-picked registries covered only part of the copied skills.
- A reader of a single file cannot see that 500 other files share its text.

Why we changed the question:

*Data: [`report_tables/s2_1_sprint2_labels.csv`](../results/skill_genealogy/report_tables/s2_1_sprint2_labels.csv)*

| Sprint 2 label | Skills | Hand check: same label |
|---|---:|---|
| Agent-assisted (an AI co-author line in a commit) | 142,667 | 25 of 30 |
| Likely human (no AI line, no copy found) | 60,930 | 6 of 30 |
| Highly templated (same text in many repos) | 303,517 | not testable: a reader sees one file |
| Not enough evidence | 1,370,867 | 15 of 29 |

- **No answer key.** Two readers chose the same label for only 53–67% of skills.
- **Text is a weak clue.** The best text model reaches AUC 0.71. At 90% precision it labels under 1% of agent skills.
- **Missing proof.** Only 1 in 4 skills has commit history, and a missing AI line proves nothing.

What we could measure was copying: half of all `SKILL.md` files are exact copies, and 36% of skills with an AI line are also copied text. So Sprint 3 asks where each copy comes from.

### 2.2 How earlier research shaped our choices

- **Code is copied across projects at scale.** Large studies of GitHub found that much code is duplicated across repositories [[1]](#ref-1) and that reuse often happens by copying whole files [[2]](#ref-2).
- **Clones have a history.** Clone genealogies follow a group of clones across versions and ask whether they change together [[3]](#ref-3). We build the same kind of genealogy for skills, across repositories instead of inside one.
- **Copied snippets go stale.** Stack Overflow code copied into projects is often outdated or unattributed, and copies rarely receive later fixes [[4]](#ref-4), [[5]](#ref-5).
- **Dependencies are not updated.** Many projects keep old library versions even after a security release [[6]](#ref-6). **Technical lag** measures how far a dependency is behind its newest release [[7]](#ref-7). We apply the same idea to a copied skill and the registry it came from.
- **What is new for skills.** An agent carries out a skill with little review, and the skill can carry scripts and permissions (`allowed-tools`) [[10]](#ref-10), [[11]](#ref-11). A missed update is a behaviour the agent still follows.

## 3. The data

*Data: [`report_tables/s3_data_counts.csv`](../results/skill_genealogy/report_tables/s3_data_counts.csv)*

| What | Count |
|---|---:|
| Distinct skill texts in GitSkills [[9]](#ref-9) | 1,877,981 |
| English texts (used) | 1,633,285 (87.0%) |
| English texts outside the registries | 1,576,434 |
| Registries chosen by rule | 4,806 |
| – source registries | 4,060 |
| – copier registries (crawlers and catalogues) | 702 |
| – unclear (treated as sources) | 44 |
| English registry skills (lineages) | 188,787 |
| Registry text versions | 817,485 |
| Copy files found in the dataset | 1,443,524 |
| Repositories holding a copy | 62,613 |
| Copy files still online, with their own history (RQ2, RQ3) | 1,094,213 in 54,107 repos |

**New data.** On top of GitSkills, we downloaded the git history of two groups of repositories. We used blobless clones (history without full file contents) and made no GitHub API calls. We kept only the history of the skill folders, plus the text of `SKILL.md` and of small scripts.

*Data: [`report_tables/s3_downloads.csv`](../results/skill_genealogy/report_tables/s3_downloads.csv)*

| Download | Repositories cloned | File-change records | Texts | Text size |
|---|---:|---:|---:|---:|
| Registries | 4,806 (4,771 still online) | 7,926,625 | 1,992,550 | 20 GB |
| Repositories holding a copy | 60,958 (55,296 still online) | 12,079,171 | 635,021 | 8.0 GB |
| **Total** | **65,764** | **20,005,796** | **2,627,571** | **about 28 GB** |

The clones are from November 2026; GitSkills was captured in July 2026.

**Collectors hold more skills than sources.** 385,400 skill folders sit in the 702 copier registries, more than in all source and unclear registries together (224,042).

**Two populations.** RQ1 counts every copy file. RQ2 and RQ3 count only copies that are still online and have their own git history (`presence = present`), because a deleted or uncloned copy  cannot be compared with its source today:

*Data: [`report_tables/s3_presence.csv`](../results/skill_genealogy/report_tables/s3_presence.csv)*

| Presence | Files | Share |
|---|---:|---:|
| present | 1,094,213 | 75.8% |
| repository deleted or private | 171,909 | 11.9% |
| not cloned (3 crawler mirrors too large, errors) | 132,694 | 9.2% |
| skill folder no longer in the repository | 42,394 | 2.9% |
| found after the download ran | 2,314 | 0.2% |

**Why the uncloned copies do not change the answers.** Of the 132,694 uncloned files, 131,522 (99.1%) are in three crawler mirrors: `majiayu000/claude-skill-registry-data`, `gabrielmoreira/agent-skills-mirror` and `David-Li0406/meta-skill-evloving`. Each one holds more than 20,000 copied folders. The other 1,172 files (0.1% of all copies) are in repositories whose download failed.

- **RQ1 does not need the clones.** It counts copies from the GitSkills texts, so these 132,694 files are still counted.
- **The mirrors are outside the question of RQ2 and RQ3.** These two questions ask what a project does with a skill it copied: does it edit the skill, and does it take the source's later fixes? A mirror is a script that copies whole registries. Its git history records when the script ran, not a choice by a person. If we counted the mirrors, their 131,522 folders would measure a crawler's schedule and push the results toward whatever that schedule did. The study already treats crawlers this way: the 702 copier registries are never used as a source, and they are never cloned.
- **The failed downloads are too few to matter.** At 0.1% of copies, they cannot move any share by more than about 0.1 percentage points.

## 4. Method

### 4.1 Pipeline

![Skill genealogy pipeline: overview](../figures/skill_genealogy_presentation/pipeline.png)

*Figure 1. Overview. There are two inputs: the 4,806 registries and the 1.9 million distinct GitSkills texts. We rebuild every release of each registry skill and fingerprint every dataset text, then link each copy to one release. The copy's own git history shows when it arrived and whether it was updated. These steps give the three answers: where a copy came from (RQ1), what changed (RQ2) and whether it kept up (RQ3).*

![Skill genealogy pipeline: detailed stages](../figures/skill_genealogy_presentation/pipeline_detailed.png)

*Figure 2. The same pipeline in four stages.*

- ***Choose sources:*** *keep English texts, check repository trees, and select registries by a written rule.*
- ***Rebuild registries:*** *download each registry's history and README, label it a source or a collector, and build the versions of each skill and of its whole folder.*
- ***Link copies:*** *fingerprint every text, find registries that re-host each other, link each copy to one release, and download the copy's history.*
- ***Answer RQs:*** *group copies into families and trees, measure changes and staleness, and write the summary tables.*

*Boxes marked "GitHub" are the only steps that download data.*

| Step | What it does |
|---|---|
| Language labels, registry tree check, registry selection | Label each text's language; choose registries by a written rule (100+ stars, 5+ English skills); check the file trees of under-counted repos, which added 1,240 registries such as `anthropics/skills` |
| Registry history, READMEs, kinds | Download each registry's history and README; label each registry a source or a copier |
| Registry lineages, package versions | Build the versions of each source skill, for the text and for the whole folder |
| Text signatures, re-hosts, dataset copies | Remove boilerplate lines, sign every full text with MinHash [[8]](#ref-8), find registries that re-host each other, and link dataset texts to registry versions |
| Copied-skill history | Download the history of every copied folder |
| Copy families, family trees | Give each copy an origin version and a family; build a tree for each family |
| Copy changes | Compare each copy with its origin: text, every version, and the folder's scripts |
| Staleness | Measure how far each copy is behind, and when copies took updates |
| Summary tables | Write one table per RQ, with sensitivity splits, to `results/skill_genealogy/` |

### 4.2 Key decisions

- **A copier is never an origin.** Crawler registries such as `majiayu000/claude-skill-registry` (312,153 folders) hold other people's skills. They are labelled once by the registry-kinds step and left out of the lineages.
- **Every fuzzy link must pass a line check.** A link is kept only when at least 50% of the registry version's lines are in the copy. 5,043 candidate links failed it and were dropped.
- **No similarity chains.** Texts with no registry source are not grouped with each other. A chain of near-duplicates can join texts that share almost nothing, so these texts are counted as `no_source` and not as families.
- **The same code measures registries and copies.** A registry update and a copier's edit are described by the same functions, so their shares can be compared.
- **Held version, not origin, for staleness.** A copy that synced later is measured from the version it holds now.
- **Each copy is measured at a date it could have known.** Copies still online are compared on the registry snapshot day; deleted copies on the day they were deleted.

### 4.3 How we got the history

A blobless clone downloads every commit and file list, but no file contents. File texts are then fetched one at a time, only for the versions we need. No GitHub API call is made, so there is no API quota.

```bash
git clone --filter=blob:none --no-checkout --single-branch https://github.com/obra/superpowers   # 1. every commit, no contents
git log --format='%h %ad %s' --date=short -- skills/using-git-worktrees/SKILL.md            # 2. every version, dated
git cat-file -p <blob sha>                                                                    # 3. one version's text
```

For `obra/superpowers` step 1 takes 0.5 seconds and 1.1 MB (a normal clone is 4.6 MB), and step 3 about 0.3 seconds. A copy repository took a median 2.4 seconds; 8 at a time, the run over about 61,000 copy repositories took 10.6 hours.

### 4.4 Validation design

- **Link recall on proven copies.** 42,560 copies whose git history holds an exact registry blob are a test set. Each text method is scored on whether it finds the proven source.
- **Planted copies.** Real registry texts edited in known ways (renamed, lines added, lines deleted, sections reordered or dropped) and texts that are not copies, run through the real linking, family and staleness code.
- **Missed copies.** A random sample of 30,000 texts with no source, searched again with a looser search.
- **Sensitivity.** Headline numbers with and without the largest hub, same-owner copies, the largest copier and copies dated before their release; stale cutoffs of 30, 60, 90 and 180 days; all copy files against present copies only.
- **Error analysis.** A sheet of inspected cases for each known failure mode (Section 8).

## 5. Implementation

The genealogy is a separate Python package, `src/skill_genealogy/`, with one module per stage.

```bash
python -m skill_genealogy.<module> [--dev] [--force]
```

- **Settings in one file.** Every cutoff is a named value in one settings file, with a comment saying where it comes from.
- **Network only in four steps.** The registry tree check, registry history, README and copied-skill history downloads use GitHub; every other step reads saved tables and can be rerun offline.
- **Resumable downloads.** Each repository is stored when it finishes, so a stop costs only the repos in flight.
- **Dev mode is a sample of registries.** 30 registries drawn with a fixed seed, so families are not cut apart. Dev and full outputs go to different folders.
- **Memory.** DuckDB with a memory cap for large tables, and texts in batches: the registry history alone is 20 GB of text on a 16 GB laptop.
- **Tests.** `python -m pytest -q tests/skill_genealogy`.
- **Figures and tables from code.** Every figure below is drawn from the parquet tables by a script in `scripts/skill_genealogy/report_figures/`; numbers not in a table are printed by read-only scripts in `scripts/skill_genealogy/analysis/`.

Commands are in [PIPELINE_RUNBOOK.md](../PIPELINE_RUNBOOK.md), tables in [DATA_DICTIONARY.md](../DATA_DICTIONARY.md), and design notes in [docs/skill_genealogy/design](../docs/skill_genealogy/design/README.md).

## 6. Results

This section reports what was measured. Interpretation is in Section 7.

### 6.1 About one in five English texts outside the registries is a copy (RQ1)

306,672 of the 1,576,434 English texts outside the registries (19.5%) copy a registry version. They sit in 1,443,524 files in 62,613 repositories.

*Data: [`report_tables/s6_1_link_types.csv`](../results/skill_genealogy/report_tables/s6_1_link_types.csv)*

| Link | Files | Share |
|---|---:|---:|
| exact | 1,121,631 | 77.7% |
| near (MinHash Jaccard ≥ 0.80) | 241,225 | 16.7% |
| history_exact (proved by the copy's history) | 42,560 | 2.9% |
| near_contained | 37,884 | 2.6% |
| history_near | 224 | < 0.1% |

The most copied skills are from `anthropics/skills`: `skill-creator` (8,115 copy files in 3,847 repos) and `frontend-design` (4,965 in 3,711).

![The five most-copied registry skills](../figures/skill_genealogy_presentation/rq1_top_skills.png)

Copying grew fast over the dataset window. Most copied folders first appear between January and June 2026.

![Copy files added per month](../figures/skill_genealogy_presentation/growth.png)

*Copy files added per month, October 2025 – June 2026.*

**Registries copy each other.** 19,779 of the 188,787 registry skills (10.5%) are re-hosts of an older registry skill, and they carry 22.5% of copy files. 23.5% of copies still online came from a re-hosting registry, not from the registry that first had the skill.

**Copies seldom say where they came from.** The `SKILL.md` format has no field for the source or version [[11]](#ref-11). Among 1,080,741 copies with text, 2.5% name the registry they came from (`owner/repo`) and 3.7% name it or the original registry. 17.3% hold any GitHub link.

### 6.2 Most copies arrive in bundles

Of the copies with a known arrival commit (1,093,931), 77.9% arrived in a commit that added 20 or more skill folders at once (`bundle`). 9.4% were chosen one to four at a time (`chosen`). Half of the bundle copies arrived in the repository's first commit.

![Real edits by how the copy arrived](../figures/skill_genealogy_presentation/rq2_edits_by_arrival.png)

*Share = real edits ÷ copies. Arrival = how many skills were added in the same commit as the copy.*

**Why the table counts fewer copies than the text.** The text counts the 1,093,931 copies still online with a known arrival commit. The table counts the 995,829 of them that can be compared with the release they were copied from. The other 98,102 are dated before the registry release they match, so they have no origin release to compare with: either the copying repository had the text first, or its git dates are wrong. These early-dated copies come more often from small arrivals (23% of chosen copies, 15% of small sets, 6% of bundles), so the bundle share is 80.2% in the table and 77.9% in the text.

### 6.3 The linking finds proven and planted copies

**Recall on proven copies.** For 42,560 copies, the copy's own git history holds a text identical to a registry release, so we know their true source. We ran each text method on the crawled text of these copies and counted how often it found that source. The second column repeats this for the 6,236 copies whose text changed after the crawl. Those are the hardest cases, because they no longer match the source exactly.

*Data: [`report_tables/s6_3_recall_proven.csv`](../results/skill_genealogy/report_tables/s6_3_recall_proven.csv)*

| Method | Recall | Recall on texts changed since the crawl (6,236) |
|---|---:|---:|
| exact (normalised text) | 16.9% | 24.8% |
| MinHash Jaccard ≥ 0.80 | 91.9% | 76.2% |
| containment ≥ 0.80 | 97.6% | 89.2% |
| line check ≥ 0.50 | 98.4% | 93.0% |
| any method | 98.5% | 93.1% |

**Planted copies.** We took real registry texts and changed them in known ways: renamed, lines added, lines deleted, sections reordered, large parts cut. We also added texts that are not copies at all. All of them went through the same linking, start-version and staleness code as the real data, and we checked each result against the known answer.

*Data: [`report_tables/s6_3_planted_checks.csv`](../results/skill_genealogy/report_tables/s6_3_planted_checks.csv)*

| Check | Tested | Result |
|---|---:|---:|
| Exact, renamed, or 30% lines added | 739 | 95.3% right source |
| 10% of lines deleted | 186 | 89.2% right source |
| Sections reordered | 186 | 76.3% right source |
| 30% or more of the text cut | 558 | 3.8% found (the line check's limit) |
| Texts that are not copies | 558 | 0 wrong links |
| Planted copies linked to the right source | 1,033 | 100% right state (stale, up to date…) |
| Random texts with no source: copies we missed | 30,000 | 201 (0.67%) |

![Validation table](../figures/skill_genealogy_presentation/validation_table.png)

**Why planted copies.** The proven copies cannot show what the linking misses. They were found among copies that a text method had already linked, so a copy that no method found can never be in that set. Checking thousands of links by hand was not possible either. A planted copy has a known answer by construction, so every case can be scored, for each kind of edit. The texts that are not copies also test for false links.

**What we found.** Light edits are found well: 95.3% of exact, renamed or extended copies and 89.2% of copies with 10% of lines deleted get the right source. Reordered sections are harder (76.3%), and copies with 30% or more of the text cut are almost never found (3.8%), because the line check requires most of the source's lines. No text that is not a copy was linked. Every planted copy linked to the right source also got the right staleness state.

**What this means for the RQs.**

- **RQ1:** the 19.5% copy share is a slight undercount, not an overcount. There were no false links, but heavily cut or reordered copies are missed, and 0.67% of texts with no source turned out to be copies.
- **RQ2:** the copies we find lean toward lightly edited ones, so the 87.5% unchanged share is an upper bound.
- **RQ3:** once a copy has the right source, its state (stale, behind, up to date) is reliable, so the staleness shares depend on the link, not on the staleness rule.

### 6.4 Copiers rarely change what they copy (RQ2)

Each copy's text today, compared line by line with the release it was copied from (995,829 copies still online). These are the same copies as in the arrival table in [Section 6.2](#62-most-copies-arrive-in-bundles), which explains why they are fewer than the 1,093,931 copies with a known arrival commit. The 75,680 substantive copies below are the "Real edits" in that table:

*Data: [`report_tables/s6_4_change_states.csv`](../results/skill_genealogy/report_tables/s6_4_change_states.csv)*

| State | Copies | Share |
|---|---:|---:|
| unchanged body | 870,910 | 87.5% |
| cosmetic (under 5% of lines) | 49,239 | 4.9% |
| substantive (5% of lines or more) | 75,680 | 7.6% |

The substantive share depends on how the copy was found (for how it arrived, see the table in [Section 6.2](#62-most-copies-arrive-in-bundles)).

1.1% of copies changed `allowed-tools`; 2,060 copies in 584 repos added `Bash` to it.

Measured the same way, a copier's own edit is smaller than a registry update:

*Data: [`report_tables/s6_4_edits_vs_updates.csv`](../results/skill_genealogy/report_tables/s6_4_edits_vs_updates.csv)*

| Population | Changes | Substantive | Adds a command | Adds a network reference |
|---|---:|---:|---:|---:|
| Registry updates | 232,132 | 39.1% | 12.4% | 6.7% |
| Copy syncs to a registry version | 20,991 | 48.1% | 19.0% | 8.5% |
| Copy local edits | 127,522 | 31.5% | 9.2% | 4.6% |
| Copy against origin | 996,094 | 7.6% | 2.0% | 1.2% |

**The folder.** 19.9% of copies with an origin package have a folder that differs from it, for mixed reasons: 41.9% of them added a file (most often a metadata file written by an installer or catalogue, such as `metadata.json` or `agents/openai.yaml`), 38.1% lack a file of the origin package (12.0% lack a script), 29.6% edited or renamed a file, and 9.9% differ only in a file mode. 5,554 copies (0.6%) hold a script that gained a capability the registry's file did not have (network access, running commands, reading secrets); 1.7% of chosen copies do.

*Data: [`report_tables/s6_4_folder_differences.csv`](../results/skill_genealogy/report_tables/s6_4_folder_differences.csv)*

| How the folder differs (197,822 copies) | Copies | Share |
|---|---:|---:|
| Added at least one file | 82,979 | 41.9% |
| – added a metadata file (`metadata.json`, `agents/openai.yaml`, `_meta.json`, `skill-report.json`…) | 48,577 | 24.6% |
| Lacks at least one file of the origin | 75,413 | 38.1% |
| – lacks only files, no other change | 45,854 | 23.2% |
| – lacks a script | 23,726 | 12.0% |
| Edited or renamed a file | 58,638 | 29.6% |
| Only a file mode changed | 19,548 | 9.9% |

*One copy can fall into several rows.*

*Data: [`report_tables/s6_4_new_risky_capabilities.csv`](../results/skill_genealogy/report_tables/s6_4_new_risky_capabilities.csv)*

| Capability the registry's file did not have | Copies |
|---|---:|
| Network access | 3,375 |
| Reads secrets | 2,797 |
| Runs commands | 2,662 |
| Installs packages | 1,188 |
| Deletes files | 1,066 |
| Obfuscated code | 94 |

*One copy can have several capabilities, so the rows add up to more than 5,554.*

### 6.5 Copies fall behind and rarely update (RQ3)

State of each present copy against its source (30-day cutoff):

*Data: [`report_tables/s6_5_copy_states.csv`](../results/skill_genealogy/report_tables/s6_5_copy_states.csv)*

| State | Files | Share |
|---|---:|---:|
| stale (holds a release over 30 days older than the newest release) | 698,342 | 63.8% |
| behind (holds an older release, at most 30 days older) | 27,790 | 2.5% |
| up to date | 221,221 | 20.2% |
| orphaned (registry removed the skill) | 60,592 | 5.5% |
| removed (copy deleted) | 65,975 | 6.0% |
| predates the registry | 19,584 | 1.8% |
| diverged | 709 | 0.1% |

- **Updates are rare.** 856,896 present copies have at least one commit that holds a release's text exactly, so we can see whether they ever took a newer one. 26,417 of them (3.1%) did. On this base, 67.2% are stale and 2.2% behind. *Data: [`report_tables/s6_5_update_rate.csv`](../results/skill_genealogy/report_tables/s6_5_update_rate.csv)*
- **Lag.** A behind or stale copy holds content a median 192 days older than the newest release, and its first missed release is a median 186 days old. *Data: [`report_tables/s6_5_lag.csv`](../results/skill_genealogy/report_tables/s6_5_lag.csv)*
- **When copies do update, many do it automatically.** 34,010 of 62,078 update events happen on the release day. Leaving out the 678 repositories that ever update on the release day, the median lag is 17 days. *Data: [`report_tables/s6_5_update_timing.csv`](../results/skill_genealogy/report_tables/s6_5_update_timing.csv)*
- **Bundle copies lag more.** 67.9% of bundle copies are stale, against 49.0% of chosen copies. *Data: [`report_tables/s6_5_stale_by_arrival.csv`](../results/skill_genealogy/report_tables/s6_5_stale_by_arrival.csv)*
- **What was missed.** 37.3% of behind or stale copies missed an update that added a command, a network reference or a script (chosen 49.7%, bundle 35.1%). 141,484 missed a new network reference. *Data: [`report_tables/s6_5_missed_changes.csv`](../results/skill_genealogy/report_tables/s6_5_missed_changes.csv)*

- **Missed script changes.** 146,538 lagging copies missed a script that was added or changed in the registry. *Data: [`report_tables/s6_5_missed_changes.csv`](../results/skill_genealogy/report_tables/s6_5_missed_changes.csv)*

![Copy states and updates](../figures/skill_genealogy_presentation/copy_states.png)

**By source.** The 8 registries copied into the most repositories differ widely (present copies):

*Data: [`report_tables/s6_5_top_sources.csv`](../results/skill_genealogy/report_tables/s6_5_top_sources.csv)*

| Registry | Repos | Copy files | Behind or stale | Up to date | Missed a risky update |
|---|---:|---:|---:|---:|---:|
| `anthropics/skills` | 5,016 | 16,000 | 75.7% | 19.0% | 41.1% |
| `sickn33/agentic-awesome-skills` | 2,821 | 293,699 | 94.0% | 0.8% | 26.3% |
| `obra/superpowers` | 2,639 | 16,382 | 89.3% | 2.0% | 51.5% |
| `wshobson/agents` | 1,912 | 18,080 | 83.6% | 12.8% | 11.3% |
| `amazingloft999-droid/mattpocock-skills` | 1,883 | 5,405 | 17.2% | 63.9% | 0.0% |
| `vercel-labs/agent-skills` | 1,857 | 3,428 | 59.1% | 35.2% | 19.8% |
| `github/awesome-copilot` | 1,502 | 23,737 | 24.9% | 72.7% | 11.7% |
| `mattpocock/skills` | 1,448 | 4,807 | 57.5% | 4.9% | 0.0% |
| All present copies | 54,107 | 1,094,213 | 66.4% | 20.2% | 26.6% |

A registry that releases often leaves its copies behind faster: `obra/superpowers` has a mean 17.5 releases per copied skill, `github/awesome-copilot` 1.7.

![Behind share by source](../figures/skill_genealogy_presentation/sources_table.png)

**One skill, followed.** `obra/superpowers` using-git-worktrees has 9 releases. v6 (4 May 2026) rewrote the shell commands the agent runs, and v8 (12 May) removed a global worktree path. Of 1,045 live copies, 687 still hold v5 or older, and 41 hold the latest version.

![Which version each live copy of the worktree skill holds](../figures/skill_genealogy_presentation/versions_held.png)

### 6.6 One in seven copies missed a targeted fix

A registry release counts as a **fix** when its commit subject starts with `fix`, `bugfix` or `hotfix`, or names security, a vulnerability or a CVE. 99,030 of 628,698 registry releases after the first (15.8%) match. 46,734 of these are bulk commits that touch 20 or more skills, mostly clean-ups. *Data: [`report_tables/s6_6_fix_releases.csv`](../results/skill_genealogy/report_tables/s6_6_fix_releases.csv)*

*Data: [`report_tables/s6_6_missed_fixes.csv`](../results/skill_genealogy/report_tables/s6_6_missed_fixes.csv)*

| Rule | Live copies | Missed one | Repos | Median days since |
|---|---:|---:|---:|---:|
| any fix commit | 947,353 | 53.0% | 22,584 | 178 |
| targeted fix (under 20 skills) | 947,353 | 15.2% | 19,740 | 121 |

17,005 repositories hold a copy that missed a targeted fix and still contain a line the fix removed. *Data: [`report_tables/s6_6_fix_old_text.csv`](../results/skill_genealogy/report_tables/s6_6_fix_old_text.csv)* Three examples from the registry histories (*Data: [`report_tables/s6_6_fix_examples.csv`](../results/skill_genealogy/report_tables/s6_6_fix_examples.csv)*):

- `nextlevelbuilder/ui-ux-pro-max-skill` changed "install Python with `sudo apt`" to "stop and ask the user" on 10 July 2026. 904 repos still have the old step.
- `obra/superpowers` using-git-worktrees removed the fallback to a global worktree path (`~/.config/superpowers/worktrees/`) on 12 May 2026. 689 repos still have the old step.
- `vercel-labs/agent-browser` removed `allowed-tools: Bash(npx agent-browser:*)` on 29 October 2026 ("remove unpinned npx permission"). 884 live copies that are stale or behind still hold a version with it.

![Fixes still missing from the most repos](../figures/skill_genealogy_presentation/fixes_table.png)

**What this measures, and what it misses.** We find security fixes only by reading commit messages: a release counts when its subject says `fix`, security, a vulnerability or a CVE. A registry that fixes a vulnerability without saying so in its commit message is not counted, so the share of copies that missed a security fix is a lower bound. At the same time, a subject that starts with `fix` is not always a real fix, which is why bulk clean-up commits are reported separately. Checking the changed text and scripts themselves for vulnerabilities is planned future work. A first step is the static scan in [Section 6.8](#68-skill-security-scan-dev-run-only), which so far runs only on the dev sample; [Future work](#future-work) describes extending it to every copy and following each risk down the family tree.

### 6.7 The stale share depends on choices we report

*Data: [`report_tables/s6_7_variants.csv`](../results/skill_genealogy/report_tables/s6_7_variants.csv)*

| Variant | Copy files | Stale | Up to date |
|---|---:|---:|---:|
| Present copies (default) | 1,094,213 | 63.8% | 20.2% |
| Without lineages of `sickn33/agentic-awesome-skills` | 795,193 | 52.9% | 27.4% |
| Without same-owner copies | 1,080,741 | 64.4% | 19.8% |
| Without copies in `majiayu000/*` repos | 1,094,186 | 63.8% | 20.2% |
| Without copies dated before their release | 996,111 | 66.4% | 19.8% |
| All copy files, including deleted ones | 1,443,524 | 56.9% | 28.0% |

*Data: [`report_tables/s6_7_stale_cutoffs.csv`](../results/skill_genealogy/report_tables/s6_7_stale_cutoffs.csv)*

| Stale cutoff | 30 days | 60 days | 90 days | 180 days |
|---|---:|---:|---:|---:|
| Stale share | 63.8% | 61.4% | 57.3% | 39.4% |

One hub carries 26.8% of present copies and moves the stale share by 10.9 points, so it is reported both ways.

### 6.8 Skill security scan (dev run only)

A scan of skill folders with six static scanners (Bandit, Semgrep, ShellCheck, detect-secrets, OSV-Scanner, skill-scanner) runs on the 30-registry dev sample. It reads texts and never runs them. 4.6% of registry skills and 4.4% of copies with folder files have a HIGH or CRITICAL finding. Scanner precision on skills has not been measured, so these are counts of pattern matches, not of exploitable skills. Details: [stage report](../docs/skill_genealogy/report/18_skill_security_report.md).

### 6.9 A hand review of the rules

We built a review app ([hand_review/](../hand_review/README.md)) to check the rules behind RQ1–RQ3 by hand. It shows 150 cases. Each case shows the two texts the way the code compared them: a line diff of the body, the front matter on its own, and, for scripts and commands, the lines the code's patterns matched. One author answered the question behind each rule, such as "Is the copy the same skill?" or "Is this update a fix?".

| Rule | Agree |
|---|---:|
| Version held (closest earlier version) | 15/15 |
| Risk flags on a script | 14/15 |
| Contained link (containment ≥ 0.80) | 18/20 |
| Near link (Jaccard ≥ 0.80), away from the cutoff | 9/10 |
| Near link, close to the cutoff | 2/10 |
| Copy names its source (`owner/repo` in the text) | 4/10 |
| Fix words in the commit subject | 22/28 |
| 5% rule: update changes what the agent does | 14/27 |

*Source: `results/skill_genealogy/report_tables/s6_9_hand_review.csv` (`scripts/skill_genealogy/analysis/27_hand_review.py`).*

**Where the rules went wrong.**

- **Near links close to 0.80.** Most were different skills that share a template.
- **Naming the source.** In 6 of 10 cases the repository name was there because the skill works on that repository, not to credit it. The 2.5% is an upper bound.
- **The 5% rule.** It was the hardest to judge by hand. A person can tell whether a copy is about 80% the same, but not whether 5% of lines changed or a bit more. The rater judged whether the agent would act differently instead. A one-line fix often does, while the 5% rule calls it cosmetic.

**Where they held.** Scripts, commands and network references reached high agreement, because the app showed the matched patterns and the changed lines. These marks come from the code, so this agreement is not fully independent of it. One rater labelled all cases, so agreement between raters is not reported.

## 7. Interpretation

This section says what we think the results mean. Each point lists the main other explanation.

1. **Copying is common, and copies are snapshots.** About one in five English skill texts is a registry copy, and 87.5% of present copies keep the body unchanged. Copies are taken as they are, often in bundles of 20 or more, and are seldom updated (3.1%). *Other explanation:* the linking finds unchanged copies more easily than edited ones. The planted copies show this for heavy edits (3.8% found when 30% or more is cut), so the unchanged share is an upper bound. Recall on proven copies changed since the crawl is 93.1%, so light edits are found.
2. **Copiers do not maintain their copies.** A copier's own edits are fewer and smaller than registry updates (7.6% substantive against origin vs 39.1% for registry updates). Most stale copies were never touched. *Other explanation:* some copies are kept on purpose at an old version. We have no data on intent.
3. **Lag can carry behaviour, not only wording.** 37.3% of lagging copies missed an update that added a command, network reference or script, and 15.2% of live copies missed a targeted fix. The examples in 6.6 show that some missed fixes change what the agent runs. *Other explanation:* the fix rule reads commit subjects, and many "fix" commits are clean-ups. The share is an upper bound until two raters label a sample of registry changes.
4. **The source chain is hidden.** 23.5% of copies came through a re-hosting registry, and under 4% name their source. A security team that learns a skill is unsafe cannot find its copies from the copies' text alone. The genealogy tables give that list.
5. **The headline depends on one hub.** Without `sickn33/agentic-awesome-skills` the stale share is 52.9%, not 63.8%. Both numbers support "most copies are behind", but the exact share should always be quoted with the hub split.

### Who can use this

- **Security teams: a source for every copy.** The genealogy tables link 1.44 million copy files to their source skill and version. When a skill is found unsafe, every repository that holds it can be listed, such as the copies that still grant unpinned `npx`.
- **Repository owners: a missed-fix list.** For each copy in a repository: its source, the releases it missed, and which of them touched commands, scripts or the network.
- **Repository owners: do not wait for updates.** Only 3.1% of copies ever update. Record where each skill came from and which version, and check it as you check dependencies.

We built the **Skill Lineage Explorer** (`lineage_explorer/`) for these uses. It is a Streamlit app over the genealogy tables with four screens: trace a copy back to its origin, follow a registry skill forward to its copies, show what a copy changed, and scan a repository for copies and their states (Markdown, JSON or SARIF report). It reads only saved tables; scanning a repository outside the dataset makes one blobless clone.

The screenshots below show one example on each screen. A step-by-step walkthrough of every flow, with 13 screenshots, is in [lineage_explorer/WALKTHROUGH.md](../lineage_explorer/WALKTHROUGH.md).

![Lineage Explorer: Follow forward](../lineage_explorer/screenshots/04_forward_version.png)

*Follow forward for `anthropics/skills · skill-creator` v1: copy states at the top, the children of the selected version on the right (grouped by link type), and the copy files that hold this version at the bottom.*

![Lineage Explorer: Trace back](../lineage_explorer/screenshots/07_trace_back.png)

*Trace back from `Peiiii/nextclaw · skill-creator`: five registry re-host hops lead back to `anthropics/skills · skill-creator` v1. Each line between two cards says how they are linked.*

![Lineage Explorer: Changes](../lineage_explorer/screenshots/10_changes_script_diff.png)

*Changes for the `comfyui` copy in `519lab/thoth-agent`: 6 versions behind, 13 scripts with a risk flag the registry side did not have, and the line diff of `scripts/run_workflow.py`. The skill checks at the bottom mark each finding as inherited from the registry or introduced by the copier.*

![Lineage Explorer: Scan a repo](../lineage_explorer/screenshots/11_scan.png)

*Scan of `OfirGavish/NinjaClaw-Nano`: 31 copied SKILL.md files from one registry, 14 stale, and 26 that missed an update adding a command, network reference or script.*

## 8. Error analysis and inspected examples

[docs/skill_genealogy/ERROR_ANALYSIS.md](../docs/skill_genealogy/ERROR_ANALYSIS.md) lists the known failure modes and a seeded sample of cases for each, written to `results/skill_genealogy/error_analysis_sheet.csv`. The verdict columns are filled by team members, not by code.

Failure modes found so far by the code checks and by inspection of scanner output:

| Failure mode | Evidence | Effect |
|---|---|---|
| Heavily cut copies are missed | Planted copies with 30%+ cut: 3.8% found | Unchanged share in RQ2 is an upper bound |
| Reordered sections lower recall | Planted reorders: 76.3% found | Some edited copies count as `no_source` |
| Copies with no source that are copies | 201 of 30,000 random `no_source` texts (0.67%) pass the line check on a looser search | RQ1 copy share is a slight undercount |
| Copy dated before its release | 99,803 copy files (98,102 present); git dates can be rewritten | Read as "same skill as", not "copied from"; reported without them in 6.7 |
| `unclear` registry used as origin | 44 registries with a tied date vote | 7,466 copy files (0.5%) have such a root |
| Script risk flag on a comment | Regex match on script text | New-risky-script counts are upper bounds |
| Fix rule on bulk clean-ups | 46,734 bulk "fix" commits | Reported separately; targeted rule under 20 skills |
| Scanner false positives | `model.eval()`, DNA strings as AWS keys, `--wallet` arguments | Filtered by rule; precision not measured |

## 9. What this means for the research questions

| Question | Where we stand after Sprint 3 |
|---|---|
| **RQ1**: Where do skills come from? | **Answered.** 19.5% of English texts outside the registries copy a registry version, mostly unchanged and mostly in bundles. One in ten registry skills is itself a re-host. Recall is 98.5% on proven copies and 95.3% on lightly edited planted copies; no planted non-copy was linked. |
| **RQ2**: What do copiers change? | **Answered.** Almost nothing: 87.5% of copies keep the body as it was. Copier edits are smaller than registry updates. |
| **RQ3**: Do copies fall behind? | **Answered, with a caveat.** 64% are stale (53% without the largest hub) and 3.1% ever update. 15.2% missed a targeted fix by the commit-subject rule; a hand review agreed with the rule in 22 of 28 updates. |
| Link to the authorship study | **Not done.** Copies should not count as independent evidence of how a text was written. |

### Future work

- **Security across the family tree.** Scan every script, including batch and PowerShell files, and follow each risk down the tree: where it started and who still has it.
- **A stronger Lineage Explorer.** Show the security scan for each copy, find edited copies in live scans (MinHash index), and run it as a GitHub Action that flags stale or risky skills.

### Still open

1. **Hand-label registry changes.** Two raters label about 300 registry version changes as security, correctness, capability, wording or cosmetic, with Cohen's kappa. This turns the fix rule into a measured share. See [paper direction](../docs/skill_genealogy/paper_direction.md).
2. **Hand-check link precision and registry kinds.** Fill the error analysis sheet and the 487 low-confidence registry kinds.
3. **Time to update.** Survival curves for taking an update, with copies not yet updated counted as censored.
4. **Security scan on the full data.** The scan runs on dev only.
5. **Link back to authorship.** Report how much of the Sprint 2 labelled set is copies, and whether the labels change when copies are removed.

## 10. Challenges and how we handled them

| Challenge | What we did |
|---|---|
| **Under-counted registries.** Code search returns only part of each repository. | We listed the file trees of 6,834 popular repositories, which added 1,240 registries, including `anthropics/skills`. |
| **History at scale.** We needed the git history of about 61,000 copy repositories. | Blobless clones: about 10 hours, no API quota. |
| **One huge copier.** One registry holds 312,153 skill folders. | Labelled a copier, so it is never the source of a link. |
| **Updates we cannot see.** 237,317 present copies (22%) have no commit that holds a release's text exactly; most were edited a little from the start. | The update rate (3.1%) is reported on the 856,896 copies that can be checked. |

## 11. Limits

- The origin is the earliest version among the selected registries, not the author.
- The rules were checked by one rater on 150 cases ([Section 6.9](#69-a-hand-review-of-the-rules)).
- A copy is stale if it missed any release, even one that only fixed a typo. So the stale share is larger than the share that missed a change that matters: 37.3% of behind or stale copies missed a new command, network reference or script, and that share comes from a pattern rule, not from hand labels ([Section 6.5](#65-copies-fall-behind-and-rarely-update-rq3)).
- Most lineages are only months old, so lag depends on the snapshot date.
- 24% of copy files are not online or have no history and are left out of RQ2 and RQ3.
- One hub (`sickn33/agentic-awesome-skills`) carries 27% of present copies. Without it the stale share falls from 63.8% to 52.9% ([Section 6.7](#67-the-stale-share-depends-on-choices-we-report)).
- Three large crawler mirrors were not downloaded, because each holds more than 20,000 copied folders: `majiayu000/claude-skill-registry-data` (52,358), `gabrielmoreira/agent-skills-mirror` (50,481) and `David-Li0406/meta-skill-evloving` (28,683). Their 131,522 folders are in RQ1 but not in RQ2 or RQ3.
- The genealogy is English only.

The full list is in [THREATS_TO_VALIDITY.md](../THREATS_TO_VALIDITY.md).

## 12. Where to find things

| Item | Location |
|---|---|
| Research questions | [RESEARCH_QUESTION.md](../RESEARCH_QUESTION.md) |
| How to run it | [PIPELINE_RUNBOOK.md](../PIPELINE_RUNBOOK.md) |
| Tables and columns | [DATA_DICTIONARY.md](../DATA_DICTIONARY.md) |
| Threats to validity | [THREATS_TO_VALIDITY.md](../THREATS_TO_VALIDITY.md) |
| Error analysis | [docs/skill_genealogy/ERROR_ANALYSIS.md](../docs/skill_genealogy/ERROR_ANALYSIS.md) |
| Stage design notes | [docs/skill_genealogy/design/](../docs/skill_genealogy/design/README.md) |
| Skill Lineage Explorer | [lineage_explorer/README.md](../lineage_explorer/README.md) |
| Lineage Explorer walkthrough and screenshots | [lineage_explorer/WALKTHROUGH.md](../lineage_explorer/WALKTHROUGH.md) |
| Presentation | `presentation/skills.pptx` |
| Stage reports (numbers) | [docs/skill_genealogy/report/](../docs/skill_genealogy/report/) |
| Summary tables | `results/skill_genealogy/*.csv` |
| Figure code | `scripts/skill_genealogy/report_figures/` |
| Numbers not in a table | `scripts/skill_genealogy/analysis/` |
| Pipeline code | `src/skill_genealogy/` |
| Tests | `tests/skill_genealogy/` |
| Sprint record | [docs/sprints/sprint3/](../docs/sprints/sprint3/progress.md) |
| References (BibTeX) | [references.bib](references.bib) |

## References

1. <a id="ref-1"></a>C. V. Lopes, P. Maj, P. Martins, V. Saini, D. Yang, J. Zitny, H. Sajnani and J. Vitek. "DéjàVu: A Map of Code Duplicates on GitHub." *Proc. ACM Program. Lang.* 1 (OOPSLA), 2017.
2. <a id="ref-2"></a>M. Gharehyazie, B. Ray and V. Filkov. "Some from Here, Some from There: Cross-Project Code Reuse in GitHub." *MSR 2017*.
3. <a id="ref-3"></a>M. Kim, V. Sazawal, D. Notkin and G. Murphy. "An Empirical Study of Code Clone Genealogies." *ESEC/FSE 2005*.
4. <a id="ref-4"></a>C. Ragkhitwetsagul, J. Krinke, M. Paixao, G. Bianco and R. Oliveto. "Toxic Code Snippets on Stack Overflow." *IEEE Transactions on Software Engineering* 47(3), 2021.
5. <a id="ref-5"></a>S. Baltes and S. Diehl. "Usage and Attribution of Stack Overflow Code Snippets in GitHub Projects." *Empirical Software Engineering* 24, 2019.
6. <a id="ref-6"></a>R. G. Kula, D. M. German, A. Ouni, T. Ishio and K. Inoue. "Do Developers Update Their Library Dependencies?" *Empirical Software Engineering* 23, 2018.
7. <a id="ref-7"></a>A. Zerouali, E. Constantinou, T. Mens, G. Robles and J. González-Barahona. "An Empirical Analysis of Technical Lag in npm Package Dependencies." *ICSR 2018*.
8. <a id="ref-8"></a>A. Z. Broder. "On the Resemblance and Containment of Documents." *Compression and Complexity of Sequences*, 1997.
9. <a id="ref-9"></a>GitSkills dataset. Hugging Face, `mvaccargiu/gitskills`, snapshot ending 20 July 2026. MSR 2027 Mining Challenge.
10. <a id="ref-10"></a>Anthropic. "Agent Skills" documentation. 2026.
11. <a id="ref-11"></a>Agent Skills specification. agentskills.io, 2026.
