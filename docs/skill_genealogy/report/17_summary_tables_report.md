# Summary tables report

Results of stage 11, read from `results/skill_genealogy/` on 2026-11-26. How the step runs is in [summary tables](../code_flow/17_summary_tables.md); why it is built this way is in the [design note](../design/17_summary_tables.md). The CSVs themselves are the result: this page names the headline numbers and where each one lives.

## How the tables were built

| Date | Run | What it did |
|---|---|---|
| 2026-11-26 | Full run (`bash scripts/skill_genealogy/full_run/17_summary_tables.sh --force`), 5 s | Read the stage 7–10 outputs, wrote 20 CSVs (80 KB) into `results/skill_genealogy/` |

The stage tables it reads are those of the [copy families](13_copy_families_report.md), [family trees](14_family_trees_report.md), [copy changes](15_copy_changes_report.md) and [staleness](16_staleness_report.md) reports. Every number below equals the stage that made it. `compare_old_genealogy.csv` is not written, because the old 31- and 100-registry tables are not in this checkout.

## RQ1: where copied skills come from

| Family kind | Texts | Share of texts | Files | Share of files |
|---|---:|---:|---:|---:|
| source (a registry skill) | 335,976 | 20.6% | 1,568,751 | 45.5% |
| copier_seen (seen first in a copier) | 89,212 | 5.5% | 313,347 | 9.1% |
| independent (a cluster with no registry) | 269,847 | 16.5% | 436,999 | 12.7% |
| singleton | 938,250 | 57.4% | 1,131,907 | 32.8% |

`rq1_family_kinds.csv`. Over 1,633,285 English texts. Without forks and files of the root registry's owner, source families hold 43.4% of files.

| Arrival | Copy files | Repos | Arrived with the repo's first commit | Deleted |
|---|---:|---:|---:|---:|
| chosen (1–4 in the commit) | 103,420 | 40,993 | 48.8% | 7.8% |
| small_set (5–19) | 139,470 | 12,909 | 47.1% | 7.9% |
| bundle (20+) | 853,730 | 5,510 | 50.8% | 5.5% |
| unknown (no history) | 317,460 | 6,756 | | 0.1% |

`rq1_arrival_groups.csv`. 60% of copy files arrived in bundles, held by 5,510 repos; the 103,420 chosen copies are spread over 40,993 repos.

The skills most often picked one by one (`rq1_top_families_chosen.csv`): `anthropics/skills` frontend-design (1,961 chosen copies of 4,651) and skill-creator (1,566 of 7,203), `vercel-labs/agent-skills` react-best-practices (834), `vercel-labs/agent-browser` agent-browser (803) and `nextlevelbuilder/ui-ux-pro-max-skill` ui-ux-pro-max (717). The largest families by files (`rq1_top_families.csv`) are an independent cluster of 59,851 near-identical texts in 3 repos, then skill-creator (950 texts, 7,440 files, 3,394 repos).

80.5% of copy files come from an original lineage and 19.5% from a re-host of another registry's skill (bundles 22.5%, chosen 11.7%; `rq1_registry_original_vs_rehosted.csv`). Families are shallow: median depth 1 for source and independent families (`rq1_family_sizes.csv`).

## RQ2: what copiers change

| Arrival | Copies | Body substantive | Customised | Front matter only | Folder differs | New risky script |
|---|---:|---:|---:|---:|---:|---:|
| all | 1,275,893 | 6.8% | 6.8% | 5.5% | 20.4% | 0.6% |
| chosen | 79,695 | 22.4% | 17.7% | 5.9% | 34.6% | 1.9% |
| small_set | 119,245 | 15.4% | 11.2% | 6.2% | 23.8% | 0.8% |
| bundle | 800,924 | 6.2% | 7.2% | 7.1% | 18.2% | 0.4% |
| unknown | 276,029 | 0.5% | 0.4% | 0.3% | 27.5% | 0.3% |

From `rq2_change_states.csv`, `rq2_customisation.csv` and `rq2_folder_changes.csv` (the folder columns are over the 1,027,114 copies with an origin package). 89.3% of copies keep the body word for word; 83.8% keep body and front matter. A registry update is substantive 39.1% of the time, a copier's own edit 31.5% (`rq2_change_profile.csv`). Network access is the most common new script flag overall (3,688 copies), reading secrets the most common in chosen copies (933; `rq2_risky_scripts.csv`).

## RQ3: do copies fall behind?

| Arrival | Files | Up to date | Behind | Stale | Stale at 180 days |
|---|---:|---:|---:|---:|---:|
| all | 1,414,080 | 27.7% | 3.7% | 57.4% | 31.0% |
| chosen | 103,420 | 26.7% | 4.6% | 49.0% | 22.9% |
| small_set | 139,470 | 28.5% | 3.3% | 49.8% | 24.6% |
| bundle | 853,730 | 18.7% | 2.0% | 67.6% | 43.6% |
| unknown | 317,460 | 51.9% | 8.1% | 36.0% | 2.5% |

From `rq3_copy_states.csv` and `rq3_stale_cutoffs.csv`. 36.2% of behind or stale copies missed an update that added a command, network reference or script (chosen 49.9%; `rq3_missed_risky.csv`). Their content is a median 183 days older than the newest release. 2.4% of copies with a history ever took a later registry version (`rq3_sync_events.csv`).

## Scope

- **Language** (`scope_language.csv`): 86.5% of 1,877,981 texts are English (including 8,362 whose language is `unknown`); Chinese is next at 5.6%.
- **Registries** (`scope_registries.csv`): 4,104 kept as sources (44 of them `unclear`; 224,042 skill folders), 702 copiers left out (385,400 folders). 487 labels have a confidence below 0.5 (359 copiers, 84 sources, 44 unclear) and are rule-based and not reviewed.
- **Link recall** (`scope_link_recall.csv`): of 42,554 history-proven copies, exact matching finds 16.9%, MinHash 70.6%, containment 88.8%, the line check 98.4%. On the 6,230 whose text changed since the crawl: 24.7%, 59.8%, 81.8%, 93.0%.
- **Copier-seen** (`scope_copier_seen.csv`): 282,429 files of 83,594 texts; 92.3% have no date to tell whether the repo or the copier was first.
- **Weak copiers** (`sensitivity_weak_copiers.csv`): 359 copiers below 0.5 confidence with 9,266 skill folders; 12,549 copier-seen files are held only by them. Keeping them as sources was not rerun; these counts bound the change.

## What the numbers cannot say

- The tables are as heuristic as the stages behind them: links, states and flags are rules, not readings of each file.
- A repo in two families is counted twice in a family's `repos`.
- Shares of all copies mostly describe bundles; read the `chosen` rows for skills people picked.
- The tables were built from outputs made stage by stage, not one end-to-end run ([reproduce.md](../reproduce.md)).
