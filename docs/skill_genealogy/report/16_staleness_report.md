# Staleness report

Results of stage 10, read from `src/data/skill_genealogy/` on 2026-11-26. How the step runs is in [staleness](../code_flow/16_staleness.md); why it is built this way is in the [design note](../design/16_staleness.md).

## How the tables were built

| Date | Run | What it did |
|---|---|---|
| 2026-11-17 | Full run (`measure_staleness --force`), 71 min | First full measurement: held version and package, releases missed, state, sync events |
| 2026-11-26 | Full run, 74 min | Copies without a held version split into `predates_registry` and `diverged`; new column `time_lag_days` |
| 2026-11-26 | Full run, 75 min | `stale` set by the time lag instead of `days_stale` (the current outputs) |

The 60-, 90- and 180-day results below are derived from the 30-day output (the state depends only on saved columns), checked against real `--stale-days` dev runs at 30 and 90 days. Script: `scripts/skill_genealogy/analysis/16_why_stale.py`.

## Size of the tables

| Table | Rows | Meaning |
|---|---:|---|
| `copy_staleness` | 1,414,080 | one per copy file |
| `sync_events` | 892,559 | one per copy, update or downgrade in a copy's history |

No copy file was left out. Held version: exact text 1,153,768, matched by similarity 236,431, dated before every release 22,806, no shared phrase with any version 1,075. As-of date: registry snapshot 1,032,108, dataset capture 317,178, the day the copy was deleted 64,794.

## States

A copy that missed a release (text or package) is `stale` when its content is more than 30 days older than the registry's newest release, else `behind`.

| State | Files | Share |
|---|---:|---:|
| `stale` | 811,485 | 57.4% |
| `behind` | 52,109 | 3.7% |
| `up_to_date` | 391,756 | 27.7% |
| `orphaned` (registry removed the skill) | 72,578 | 5.1% |
| `removed` (copy deleted) | 66,148 | 4.7% |
| `predates_registry` | 19,237 | 1.4% |
| `diverged` | 767 | 0.1% |

A stale copy's content is a median 188 days older than the newest release (90th percentile 241); it missed a median 3 releases, and its first missed release has been left untaken for a median 163 days. A `behind` copy missed a median 1 release with a time lag of 15 days. Counting distinct texts by their worst file, 148,370 of 300,124 texts are stale.

**By arrival group:**

| Arrival | Files | Up to date | Behind | Stale |
|---|---:|---:|---:|---:|
| chosen | 103,420 | 26.7% | 4.6% | 49.0% |
| small_set | 139,470 | 28.5% | 3.3% | 49.8% |
| bundle | 853,730 | 18.7% | 2.0% | 67.6% |
| unknown | 317,460 | 51.9% | 8.1% | 36.0% |

`unknown` copies are mostly dataset-only copies, measured at the July capture date: a shorter window leaves less to miss. **By link kind**, stale is 60.2% for `exact` links and 37–54% for the looser ones.

## Does it depend on the cutoff?

| Cutoff | Stale | Behind | Bundle stale | Chosen stale |
|---|---:|---:|---:|---:|
| 30 days | 57.4% | 3.7% | 67.6% | 49.0% |
| 60 days | 52.5% | 8.6% | 65.6% | 45.0% |
| 90 days | 47.8% | 13.3% | 61.5% | 40.9% |
| 180 days | 31.0% | 30.1% | 43.6% | 22.9% |

Even at six months, almost a third of all copy files hold content more than six months older than their registry, and bundles stay about 20 points staler than chosen copies at every cutoff.

## What stale copies missed

Of 863,594 behind or stale copies, 36.2% missed an update that added a command, a network reference or a script, or changed a script's risk flags (chosen 49.9%, bundle 35.3%). 22.8% missed a new command, 18.8% a new network reference, 15.1% a new script and 10.5% a change to a script they hold. 15,519 copies (1.8%) are behind only on their package: their `SKILL.md` is current, a script or other file is not. Of stale copies, 36.7% missed added commands, network or scripts, 30.4% another substantive edit, and 32.8% minor edits only.

Package lag is measured for 1,009,703 copies; 90,319 took only the text (`files_not_kept`), 271,716 have no known folder and 42,342 are older than every package.

## Do copies update?

| Event | Events | Copies | Median lag (days) |
|---|---:|---:|---:|
| copy | 829,998 | 829,998 | 28 |
| update | 61,424 | 25,906 | 0 |
| downgrade | 1,137 | 1,100 | 59 |

Of 1,096,620 copies with a history, 25,906 (2.4%) ever took a later registry version (chosen 3.8%, bundle 2.0%). 33,951 updates came on the day of the release, from 672 repos that sync automatically; the other updates came a median 8 days after the release. 23,141 `copy` events are dated before the release they took (the copy's git date is earlier than the registry's).

## Why copies go stale

Over the 1,255,350 copies that hold a registry version (64.6% stale). Associations, not causes.

| Finding | Number |
|---|---|
| Behind or stale copies with a history date that never changed after the registry moved on | 504,547 of 723,717 (70%), 97.6% of them stale |
| Behind or stale copies edited after a release they missed | 219,170, 93.5% stale |
| Stale share by lineage versions: 1–2 / 3–5 / 6–15 / 16–50 / 50+ | 15.4% / 69.0% / 83.4% / 89.5% / 95.0% |
| Copies older than six months: stale share for lineages with 1–2 versions vs 6+ | 17.7% vs 95.6% |
| Bundle vs chosen copies stale (without `sickn33/agentic-awesome-skills`) | 76.6% vs 61.0% (64.2% vs 59.7%) |
| Repos with more than 500 copies: share of all stale copies | 56.2% (397 repos) |
| Copies in a repo of the registry's owner vs others | 26.1% vs 65.0% stale |
| Repos with 10 or more stars vs fewer | about 45% vs 68% stale |
| Modified (held by similarity) vs exact copies | 56.0% vs 66.3% stale |

A copy is a one-time snapshot, and fast registries leave it behind. Local edits are not the reason: most stale copies were never touched. Registries differ widely: 0.4% of `ComposioHQ/awesome-claude-skills` copies are stale, 20.8% of `github/awesome-copilot`, 94.9% of `K-Dense-AI/scientific-agent-skills`.

## Check against the card

- The v1–v3 timeline of the tests holds on real data: no `up_to_date` copy with a missed release, no `stale` copy with a time lag of 30 days or less, every `behind` copy at 30 days or less.
- No duplicate keys, no negative `days_stale`, no package lag where the package is not measured.
- Every copy that holds a version has a time lag; `predates_registry` and `diverged` copies have none.

## What the numbers cannot say

- A state describes files at a date. It does not say who maintains the copy, or whether the copier should have updated.
- A registry's snapshot can be up to 5 days early; dataset copies are measured at the July capture date.
- 2,157 copies missed a version released the same day as the one they hold (time lag 0); they are `behind`, however long ago that was.
- One registry (`sickn33/agentic-awesome-skills`) holds 28% of measured copies; shares are given without it where it changes them.
- Repo activity is unknown for 38.8% of stale copies (no `last_commit_at`).
