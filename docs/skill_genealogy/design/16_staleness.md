# Design: staleness (stage 10)

Card G22 · Code: `measure_staleness.py` · [Code flow](../code_flow/16_staleness.md)

## Problem

RQ3 asks whether copies fall behind the registry they came from. Stage 9 says what a copier changed against the version the copy started from. It does not say whether the registry moved on, what the copy missed, or whether a missed update mattered. A copy whose `SKILL.md` is current can still run an old script the registry has since fixed, and a copy that was deleted or whose registry skill was removed has nothing to be behind.

## Design at a glance

Each copy is placed on its lineage's timeline at two points: the version its text holds now, and the as-of date it is measured at. The releases between them are what it missed. The same is done for the folder with package versions. Each copy gets one state, and its history gives the moments it did take a registry version.

## Decisions

**Held version, not origin.** The origin (stage 7) is where the copy started. A copy that synced later holds a newer version and is not as far behind as its origin says. So the held version is the version the current text is, exactly or up to whitespace; only a modified copy is matched by similarity.

**A modified copy is matched only against versions that existed.** The most similar version released on or before the copy's date. A copy edited in March cannot hold a version released in May, even when the edit happens to look like it.

**An exact match needs no date.** Git dates can be set freely. A copy whose text is a registry version holds that version whatever its date says. When a registry went back to an older text, the newest version with that text is held, because that is the release the copy is equal to.

**Copies without a held version are counted, and their state says why.** Stage 9 left these copies out because it needs an origin; staleness does not, and a share needs the right denominator. A modified copy dated before the lineage's first release is `predates_registry`: the registry cannot be its source, so the link points the wrong way (a re-host, or a shared upstream outside the selected registries). Of the 351 `history_exact` copies in this state, 330 held the registry's exact text in their own history a median 31.5 days before the registry released it. A copy whose current text shares no 5-word shingle with any version is `diverged`: it was linked as a copy (448 of them by an exact or history-exact link), and later the file was replaced with other text. `unknown` is left for a copy with no text to compare.

**The as-of date depends on the copy.** A deleted copy is measured to the day it was deleted: after that it cannot fall further behind. A copy with history is measured at its registry's snapshot, because releases after the snapshot are not in the data. A dataset-only copy is measured at the day the dataset captured it, because that is the text the dataset saw.

**A registry's snapshot has a floor.** Registries were mined on three days (2026-11-02, 11-06, 11-07), and no table records which day each one was. The newest commit of a registry's history is a lower bound, but a registry that went quiet in May would then be measured in May, and every copy of it would look months less stale than it is. The snapshot is the later of the newest commit and the first mining day, so it is at most 5 days early and never before a release the history holds.

**Versions behind are counted by number.** Stage 4a numbers versions in release order, and two versions can share a commit date. Counting by date would drop the second one.

**The package counts, but only for copies that kept the files.** The held package is the package version sharing the most files with the copy's folder, `SKILL.md` included, so a copy with the current text and an old script holds the older package. A copy that kept none of the package's files besides `SKILL.md` took the text only; it is `files_not_kept` and has no package lag. Without this rule every aggregator that drops `scripts/` would be "behind" on every script change it never had.

**The lags take the text or the package, whichever is worse.** The time lag is the larger of the two, and `days_stale` starts at the earlier first miss. Otherwise a missed script fix would leave a copy `behind` forever and never `stale`.

**Two lags: time lag and days stale.** `time_lag_days` is the days from the held release to the registry's newest release (text or package, whichever is larger). It needs no "today", so it does not move with the snapshot floor above, and it matches the time lag of technical-lag studies of package dependencies. `days_stale` runs from the first missed release to the as-of date: how long an update has been left untaken. It is kept for the survival analysis of time to update. The time lag says how old the content is; `days_stale` says how long the copier has not acted.

**`stale` is set by the time lag.** A behind copy is `stale` when its time lag is more than `STALE_AFTER_DAYS`. The state then describes the content and does not change with the download day: a copy of v1 whose registry released v2 a day later is `behind`, however long ago that was, and a copy two releases and four months behind is `stale` even if the last release came yesterday.

**Missed content is counted per update.** `missed_commands` is the number of missed updates that added a command, not the number of commands, so an update that adds ten lines of one example does not outweigh ten updates. `missed_risky` is true when any missed update added a command, a network reference or a script, or changed a script's risk flags (A16).

**Orphaned and removed are their own states.** A deleted copy (`removed`) and a copy of a skill the registry removed (`orphaned`) are not stale: one is gone, the other has no current version. A removal after the copy's as-of date does not orphan it.

**Sync events by the same text up to whitespace.** A copy took a registry version when its text is that version byte for byte, or the same text up to whitespace (`normalized_sha`). This is the rule that makes the versions and decides the held version (A44), so all three agree. Exact blobs alone missed copies of a whitespace-only registry commit (no new version, so its blob is in no version row) and copies whose editor changed line endings or trailing spaces: their held version was exact, yet they had no event. Inherited commits set where a fork starts but are not events, because they are the registry's releases, not the copier taking them.

**The stale cutoff is a run setting.** `--stale-days` changes it for one run, and the value is stored in every row, so two outputs with different cutoffs cannot be mixed up.

## Alternatives rejected

- **Measure from the origin.** Counts releases a copy later synced to as missed.
- **Sync events by exact blob only.** 26,454 present copies held a version exactly up to whitespace but had no event, so they could not be checked for updates.
- **Every registry blob of a version as its key.** Fixes copies of a whitespace-only registry commit, not copies whose own editor changed whitespace.
- **One global as-of date.** Either counts releases a registry history cannot hold or ignores ones it does.
- **The registry's newest commit as the snapshot.** Shortens the lag of copies of quiet registries by months.
- **The newest package by date as the held package.** Hides the old-script case the package measure exists for.
- **Package lag for every copy.** Makes text-only copies behind on scripts they never had.
- **Lags from the text only.** A missed script fix never makes a copy stale.
- **`stale` from `days_stale`.** The state would move with the snapshot floor and the download day, and a copy one day behind a release from long ago would count as badly stale.
- **Guess a version for copies dated before every release.** Hides a data problem (git dates) behind a made-up number.

## Effect (full run)

The full run measures 1,414,080 copy files in 75 minutes, none left out: 1,153,768 hold a registry version exactly, 236,431 are matched by similarity, 22,806 are dated before every release of their lineage and 1,075 share no 5-word phrase with any version.

| State | Files | Share |
|---|---|---|
| `stale` | 811,485 | 57.4% |
| `behind` | 52,109 | 3.7% |
| `up_to_date` | 391,756 | 27.7% |
| `orphaned` | 72,578 | 5.1% |
| `removed` | 66,148 | 4.7% |
| `predates_registry` | 19,237 | 1.4% |
| `diverged` | 767 | 0.1% |

Copies fall behind and stay there. 61.1% of copy files are behind or stale. A stale copy's content is a median 188 days older than the registry's newest release (90th percentile 241), it missed a median 3 releases, and its first missed release has been left untaken for a median 163 days. A `behind` copy missed a median 1 release, with a time lag of 15 days; its first miss can still be old (median 151 days), because the registry released again soon after the version it holds. The share hardly depends on how the copy was linked: stale is 60.2% for `exact` links and 37–54% for the looser ones. Counting distinct texts by their worst file, 148,370 of 300,124 texts are stale.

The result does not hang on the 30-day cutoff. The state depends only on the versions behind and the time lag, so other cutoffs are read from the same output:

| Cutoff (days) | `stale` | `behind` | Bundle copies stale | Chosen copies stale |
|---|---|---|---|---|
| 30 | 57.4% | 3.7% | 67.6% | 49.0% |
| 60 | 52.5% | 8.6% | 65.6% | 45.0% |
| 90 | 47.8% | 13.3% | 61.5% | 40.9% |
| 180 | 31.0% | 30.1% | 43.6% | 22.9% |

Even at 180 days, almost a third of all copy files hold content more than six months older than their registry, and bundle copies stay about 20 points staler than chosen ones at every cutoff.

How a copy arrived matters more. Copies that came in a bundle (`arrival_group = bundle`, 853,730 files) are 67.6% stale; copies chosen on their own are 49.0%. Files whose arrival is unknown (mostly dataset-only copies, measured at the July capture date) are 51.9% up to date, because a shorter window leaves less to miss.

What was missed: 312,295 behind or stale copies (36% of them) missed an update that added a command, a network reference or a script, or changed a script's risk flags; 162,532 missed a new network reference and 90,526 missed a registry script change. 15,519 copies are behind only on their package: their `SKILL.md` is current but a script or other file is not. The package lag is measured for 1,009,703 copies; 90,319 took only the text (`files_not_kept`), 271,716 have no known folder and 42,342 are older than every package.

Copies rarely update. Of 1,096,620 copies with a history, 25,906 (2.4%) ever took a later registry version. The history holds 829,998 `copy` events, 61,424 `update` events and 1,137 `downgrade` events. A copy took its version a median 28 days after the release. 33,951 updates came on the day of the release, from 672 repos that sync automatically (skill collections such as `boisenoise/skills-collections` and `TuYv/ccpm`); the other updates came a median 8 days after the release. 23,141 `copy` events are dated before the release they took, from copies whose git date is earlier than the registry's.

## Why copies go stale (full run)

These are associations from the full output, not causes; `scripts/skill_genealogy/analysis/16_why_stale.py` prints every table here and the cutoff table above (read-only). They cover the 1,255,350 copies that hold a registry version (`up_to_date`, `behind` or `stale`); 64.6% of them are stale. Two things have to meet: the registry moves on, and the copier does not follow. Most stale copies have both.

**A copy is a one-time snapshot.** Of the 723,717 behind or stale copies with a history date, 504,547 (70%) stopped changing before the registry's first missed release, and 97.6% of these are stale. Only 21,977 of 950,739 copies with a history (2.3%) ever took a later registry version, and even they are 53.6% stale: one sync does not keep a copy current.

**Copiers edit without pulling.** 219,170 behind or stale copies were edited after a release they missed, and 93.5% of them are stale. Someone maintained these files but did not take the registry's change.

**Fast registries leave copies behind.** The more versions a lineage has, the more of its copies are stale:

| Lineage versions | Copies | Stale | Median time lag of behind/stale copies |
|---|---|---|---|
| 1–2 | 293,509 | 15.4% | 117 days |
| 3–5 | 311,159 | 69.0% | 146 days |
| 6–15 | 531,786 | 83.4% | 192 days |
| 16–50 | 93,770 | 89.5% | 192 days |
| 50+ | 25,126 | 95.0% | 189 days |

This is not only copy age: among copies whose held release is six months or more before the as-of date, 17.7% are stale for lineages with 1–2 versions and 95.6% for lineages with 6 or more. Registries differ as much: 0.4% of `ComposioHQ/awesome-claude-skills` copies are stale, 20.8% of `github/awesome-copilot` and 94.9% of `K-Dense-AI/scientific-agent-skills`.

**Bulk copies are left as they are.** Copies that arrived in a bundle are 76.6% stale, against 61.0% for copies chosen on their own or in a small set. Without `sickn33/agentic-awesome-skills`, which holds 28% of these copies, bundles are 64.2% and chosen copies 59.7%. The 397 repos with more than 500 copies hold 56.2% of all stale copies.

**Ties to the registry keep copies current.** Copies in a repo of the registry's owner are 26.1% stale, others 65.0%. Repos with 10 or more stars are about 45% stale, repos with fewer about 68%.

**Local edits are not the reason.** Modified copies (held by similarity) are 56.0% stale, exact copies 66.3%. Copies are not stale because customising them made a merge hard; most were never touched.

**What they missed matters.** For 36.7% of stale copies the missed updates added a command, a network reference or a script; 32.8% missed only minor edits.

Limits of this analysis: repo activity comes from GitSkills `last_commit_at`, missing for 38.8% of stale copies (of the rest, 278,087 sit in repos quiet since before the miss and 218,375 in repos still committing); stars and owner are repo-level; one registry dominates the counts, so shares are also given without it where it changes them.

## Effect (dev run)

10,679 copies in 55 seconds: 39.7% stale, 14.2% behind, 8.7% up to date, 34.5% with no held version (`predates_registry` or `diverged`). The dev sample is mostly `cluster` and `near` links whose copies are dated before the registry's first release, so it is a smoke test, not an estimate.

## Limits

- A registry's snapshot can be up to 5 days early.
- `days_stale` is time since the release, not since the copier could have noticed it.
- A modified copy's held version is the most similar version by its date, which can differ from the one it was made from.
- Package lag includes changes to references and assets; `missed_script_updates` isolates scripts.
- A dataset copy whose folder GitSkills never listed has text lag only, and no copy without history has sync events.
- 882 copies hold a text the registry released only after the copy's as-of date (the registry took the text later, or git dates disagree). They are 0 behind and `up_to_date`.
- The time lag compares release dates, and two versions can share a commit date, so 2,157 copies that missed a version have a time lag of 0. They are `behind`, never `stale`, however long ago they missed it.
- A `diverged` copy has no time lag but can have `days_stale` from its package side (median 80 days).
- A sync event's lag is negative when the copy's git date is earlier than the release (23,141 `copy` events). Medians include them.
- The same-day updates of auto-syncing collections pull the median update lag to 0; read the update lag without them too.
