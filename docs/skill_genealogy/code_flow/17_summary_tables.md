# Summary tables

Stage 11, card G23. Stages 7 to 10 leave large parquet tables. This stage reads them and writes small CSV files that answer the three research questions, plus the tables that say what the study covers. It runs no algorithm of its own: every table is one SQL query. It reads saved tables only; no network.

The code is `src/skill_genealogy/summarize_results.py`. The tables count files, texts and repos; a row never names a person, and every label is as heuristic as the stage that made it.

## Scripts

```bash
bash scripts/skill_genealogy/dev_mode/17_summary_tables.sh [--force]
bash scripts/skill_genealogy/full_run/17_summary_tables.sh [--force]
bash scripts/skill_genealogy/tests/17_summary_tables.sh
```

Both modes run in the foreground (the full run takes about 5 seconds), logs in `logs/summarize_results[_dev]_<date>.log`. The stage skips when all its tables exist; `--force` rebuilds them.

## Inputs

- Dev or full data folder: `copy_files`, `families`, `copier_seen_files`, `link_method_recall` (stage 7), `family_summary` (8), `lineage_roots` (5b), `copy_changes`, `change_profile`, `copy_version_folder_summary`, `copy_folder_changes` (9), `copy_staleness`, `sync_events` (10).
- Shared full folder: `skill_language` (2a), `registry_kinds` (3c), and in dev `dev_registries` (2c).
- Optional: the old 31- and 100-registry genealogy folders in `OLD_GENEALOGY_DIRS`. They are only read.

A missing input names the command that builds it.

## Steps

**Step 1: Read the inputs.** Check that every input is on disk; each table function opens one DuckDB connection with a view per input (`open_views`). RQ1 counts every copy file; RQ2 and RQ3 count only copies that still exist and were measured from their own history (`copy_files.presence = 'present'`). So the per-copy tables of stages 9 and 10 (`copy_changes`, `copy_version_folder_summary`, `copy_folder_changes`, `copy_staleness`, `sync_events`) are opened as `<name>_all`, and the view `<name>` keeps only rows of `present_copies` (`SELECT DISTINCT repo, path FROM copy_files WHERE presence = 'present'`, joined with `SEMI JOIN … USING (repo, path)`). Every RQ2 and RQ3 query reads the filtered view. A `copy_files` without `presence` counts every copy as present.

**Step 2: RQ1 tables (Q11.1–Q11.6b).** How copies arrived, the family kinds, family sizes, the largest families, original against re-hosted lineages, and how many copy files still exist.

**Step 3: RQ2 tables (Q11.7–Q11.11).** The text state of each copy against its origin, customisation, the change profile of four populations, the folder against the origin package, and new script risk flags.

**Step 4: RQ3 tables (Q11.12–Q11.15).** Copy states, what behind copies missed, sync events, and the stale share at other cutoffs.

**Step 5: Scope tables (Q11.16–Q11.20b).** Languages, registries by kind, recall of each link method, copier-seen texts, the size of the weak-copier set, and the RQ2 and RQ3 headlines on present copies against every measured copy.

**Step 6: The old study (Q11.21).** When an old folder is on disk, a few shares side by side with this run's.

**Step 7: Save and print.** Write every table to `results_dir(dev)`, print the first rows of each and the headline numbers.

## Rules every table follows

1. **Arrival groups.** Every table that counts copies has an `all` row first, then `chosen`, `small_set`, `bundle` and `unknown` (G16 rule 7c). `unknown` is shown, never dropped. The rows come from one `GROUPING SETS` query, so `all` is the same population as the groups.
2. **Family totals once.** `families` repeats a family's totals on every text, so family tables first reduce to one row per family.
3. **Shares** are three decimals and sum to 1 within the group they are a share of (up to rounding).
4. **Copiers are not a split.** Every lineage is from a source registry (stage 4a); `scope_registries` says what was left out.

## Tables

| File | Question it answers | Query |
|---|---|---|
| `rq1_arrival_groups.csv` | How did copies arrive: folders, files, repos, how many came with the repo's first commit, how many were deleted? | Q11.1 |
| `rq1_top_families_chosen.csv` | Which skills do people pick one by one: the 20 families with most `chosen` copies, next to all their copies | Q11.2 |
| `rq1_family_kinds.csv` | Where do texts come from: families, texts, files and repos per family kind, with and without forks and root-owner files | Q11.3 |
| `rq1_family_sizes.csv` | How large and deep are families: median, 90th percentile and maximum of texts, repos and depth per kind | Q11.4 |
| `rq1_top_families.csv` | The 20 families with most files, with depth | Q11.5 |
| `rq1_registry_original_vs_rehosted.csv` | Do copies come from an original lineage or a re-host? | Q11.6 |
| `rq1_presence.csv` | How many copy files still exist and were measured from their own history, and why the others were not | Q11.6b |
| `rq2_change_states.csv` | Is a copy unchanged, cosmetic or substantive against its origin? | Q11.7 |
| `rq2_customisation.csv` | What did copiers change: name, description, headings, commands, network, scripts, permissions | Q11.8 |
| `rq2_change_profile.csv` | Do copiers change what registries change (stage 9 profile) | Q11.9 |
| `rq2_folder_changes.csv` | Does the folder of a copy's last version differ from its origin package, and are scripts added, risky, missing or hidden? | Q11.10 |
| `rq2_risky_scripts.csv` | Which risk flags do added or edited scripts gain? | Q11.11 |
| `rq3_copy_states.csv` | Copy state by arrival group, as-of basis and repo role | Q11.12 |
| `rq3_missed_risky.csv` | What did behind and stale copies miss, and how old is their content? | Q11.13 |
| `rq3_sync_events.csv` | How often do copies take a registry version, and how late? | Q11.14 |
| `rq3_stale_cutoffs.csv` | Does the stale share depend on the 30-day cutoff? | Q11.15 |
| `scope_language.csv` | How many texts are English (the study's scope)? | Q11.16 |
| `scope_registries.csv` | Which registries are sources, which copiers were left out, how sure are the labels? | Q11.17 |
| `scope_link_recall.csv` | How often does each text method find a history-proven copy? | Q11.18 |
| `scope_copier_seen.csv` | Copier-seen texts by result, with the `no_date` share | Q11.19 |
| `sensitivity_weak_copiers.csv` | How much could the weak copiers move the headline numbers? | Q11.20 |
| `sensitivity_population.csv` | Do the RQ2 and RQ3 headlines change when copies that are gone or not cloned are kept? | Q11.20b |
| `compare_old_genealogy.csv` | The same shares in the old 31- and 100-registry study (only when on disk) | Q11.21 |

## Queries

- **Q11.1** `ARRIVAL_GROUPS_SQL`: per arrival group, distinct folders (`repo` + the path without its file), files, repos, `arrival_in_first_commit` and `removed` with shares of files.
- **Q11.2** `TOP_FAMILIES_CHOSEN_SQL`: per `root_lineage`, chosen copies and repos, all copies and repos; the `SUMMARY_TOP_FAMILIES` with most chosen copies.
- **Q11.3** `FAMILY_KINDS_SQL`: one row per family (`FAMILY_ROWS_SQL`), then per kind the sums and the shares of texts, files and fork-free files.
- **Q11.4** `FAMILY_SIZES_SQL`: per kind of `family_summary`, median, `quantile_disc` 0.9 and max of texts, repos, depth.
- **Q11.5** `TOP_FAMILIES_SQL`: the families with most files, with `depth` and `mean_generation`, and their copy files and repos from `copy_files` per `root_lineage`, all and `present` only (`copy_files_present`, `copy_repos_present`).
- **Q11.6** `ORIGINAL_VS_REHOSTED_SQL`: lineages per kind (`is_original`), lineages with copies and copy files per arrival group.
- **Q11.6b** `PRESENCE_SQL`: copy files, repos and families (`root_lineage`) per `presence`, with an `all` row from one `GROUPING SETS` query, the share of all files, and a note per group.
- **Q11.7** `CHANGE_STATES_SQL`: `copy_changes` joined to `copy_files` for the arrival group; files per state.
- **Q11.8** `CUSTOMISATION_SQL`: shares of copies with each change; a list column counts when it is not empty. `front_matter_only` counts copies whose body is `unchanged` (stage 9a) but whose front matter is not (`FRONT_MATTER_CHANGED`: name, description, allowed-tools or any other key added, removed or changed).
- **Q11.9** `CHANGE_PROFILE_SQL`: `change_profile` as written by stage 9.
- **Q11.10** `FOLDER_CHANGES_SQL`: each copy's last version against its origin package (`LAST_ORIGIN_SQL`, the rule of stage 9c's headline); a folder differs when it has a change row.
- **Q11.11** `RISKY_SCRIPTS_SQL`: copies with an added or modified script that gained each flag, over copies with an origin package.
- **Q11.12** `COPY_STATES_SQL`: files per state in three splits; shares within each split and group.
- **Q11.13** `MISSED_RISKY_SQL`: behind and stale copies, the share that missed each kind of update, and median time lag and days stale.
- **Q11.14** `SYNC_EVENTS_SQL`: events and copies per event kind; `share_copies` is over copies with a history; same-day events and events dated before their release.
- **Q11.15** `stale_cutoffs_sql`: for each of `SUMMARY_STALE_CUTOFFS`, the A47 state recomputed from saved columns (a copy that missed a version is `stale` when its time lag is over the cutoff).
- **Q11.16** `SCOPE_LANGUAGE_SQL`: texts per language, the `SUMMARY_TOP_LANGUAGES` largest named and the rest `other`.
- **Q11.17** `scope_registries_sql`: registries and skill folders per kind and confidence band (below `WEAK_COPIER_BELOW`, up to 0.8, 0.8 or more), whether stage 4a keeps the kind, and a note. Dev keeps only `dev_registries`.
- **Q11.18** `SCOPE_RECALL_SQL`: `link_method_recall` as written by stage 7b.
- **Q11.19** `SCOPE_COPIER_SEEN_SQL`: texts and files per `copier_result` and in all, files held only by weak copiers.
- **Q11.20** `sensitivity_weak_copiers_sql`: weak copier registries and their folders, copier-seen files held only by weak copiers, and the two default headline shares.
- **Q11.20b** `SENSITIVITY_POPULATION_SQL`: two populations, `present` (the filtered views) and `all_measured` (the `_all` tables), stacked with `UNION ALL BY NAME`. Per population: staleness copies and the shares `up_to_date`, `behind`, `stale` from `copy_staleness`; changed copies and the shares `unchanged`, `substantive`, `customized` from `copy_changes`; joined with `FULL JOIN` on `population`.
- **Q11.21** `OLD_MEASURES`: pairs of one old and one new query per share. Change and staleness shares are per text on both sides (`TEXT_CHANGES_SQL`, `TEXT_STALENESS_SQL`: one row per current text and lineage, the most severe state of its files).

## Outputs

The CSVs above in `results/skill_genealogy/` (full) or `results/skill_genealogy_dev/` (dev): about 80 KB in all, tracked in git. Long tables have a `split` and `group` column (`rq3_copy_states`) or one column per group (`rq3_stale_cutoffs` has one row per cutoff and group).

## Settings

| Setting | Value | Meaning |
|---|---|---|
| `SUMMARY_STALE_CUTOFFS` | 30, 60, 90, 180 | time-lag cutoffs of `rq3_stale_cutoffs` |
| `SUMMARY_TOP_FAMILIES` | 20 | rows of the two "top families" tables |
| `SUMMARY_TOP_LANGUAGES` | 10 | languages named in `scope_language` |
| `OLD_GENEALOGY_DIRS` | `src/data/genealogy`, `src/data/genealogy_100/genealogy` | old study folders, read when present |
| `WEAK_COPIER_BELOW` | 0.5 | (stage 5c) confidence below which a copier is weak |
| `LINEAGE_REGISTRY_KINDS` | source, unclear | (stage 4a) kinds that become lineages |

## Tests

`tests/skill_genealogy/test_summarize_results.py` builds every input as a tiny table: lineage `acme/skills::a` and its re-host `other/hub::a`, two chosen copies and one bundle copy, a source family of two texts, an independent family and a singleton.

- Arrival rows start with `all`; three folders in three repos; family totals are counted once per family (2 texts, 3 files, 2 without forks); shares sum to 1; re-host shares sum to 1 per group.
- One unchanged and one substantive copy give 0.5 and 0.5; customised and headings-added shares are 0.5; the unchanged copy with a renamed `name` is the one front-matter-only copy; only a copy's last version counts for the folder and the risk flags.
- State shares sum to 1 per split and group; a copy with time lag 125 is stale at 30, 60 and 90 days and behind at 180; one update of two copies with history is a share of 0.5.
- Dev scope keeps only the dev registries; the weak copier is excluded and marked not reviewed.
- Without an old folder the comparison is None; with one, the measure names the run (`31: 0.500`), has a note, and a measure whose old file is missing is left out.
- A CSV is written with a header and no index; a second `main` prints `skip`.

## Limits

- `repos` in the family tables sums each family's own repo count: a repo in two families is counted twice.
- `rq1_arrival_groups` counts `arrival_in_first_commit` as 0 for `unknown` copies, which have no arrival commit.
- The sensitivity table bounds the effect of the weak copiers; it does not rerun stages 4a–10 with them kept.
- The old-study rows compare shares, never counts, and their notes say what differs; the change-state rows are not like for like (see the note on `share_texts_unchanged`).

The full-run numbers are in the [summary tables report](../report/17_summary_tables_report.md).
