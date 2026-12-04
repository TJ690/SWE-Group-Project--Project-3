# Copy changes report

Results of stages 9a, 9b and 9c, read from `src/data/skill_genealogy/` on 2026-11-26. How the step runs is in [copy changes](../code_flow/15_copy_changes.md); why it is built this way is in the [design note](../design/15_copy_changes.md).

## How the tables were built

| Date | Run | What it did |
|---|---|---|
| 2026-11-16 | Full 9a (`measure_copy_changes --only origin --force`), 4 h 9 min | Compared 1,275,893 copies with their origin version, classified 150,657 history edits, wrote `copy_changes`, `copy_history_edits` and `change_profile` |
| 2026-11-17 | Full 9b (`--only versions --force`), 65 min | Scored 1,453,150 copy versions against four comparison texts, wrote `copy_version_similarity` |
| 2026-11-17 | Full 9c (`--only folders --force`), 35 min | Compared the folders of those versions against four comparison packages, wrote `copy_folder_changes` and `copy_version_folder_summary` |

A 9b run on 2026-11-16 removed boilerplate lines before scoring and took 8 hours; it was replaced by the 2026-11-17 run, which scores the whole body.

## Size of the tables

| Table | Rows | Meaning |
|---|---:|---|
| `copy_changes` | 1,275,893 | one per copy: its current text against its origin version |
| `copy_history_edits` | 150,657 | one per edit in a copy's own history |
| `change_profile` | 4 | substantive and added-content shares of four populations |
| `copy_version_similarity` | 1,453,150 | one per copy version |
| `copy_version_folder_summary` | 3,771,118 | one per version and comparison package |
| `copy_folder_changes` | 9,151,147 | one per file that differs |

No copy was left out: 999,864 current texts come from the copy's history and 276,029 from the dataset.

## The text against its origin (9a)

| State | Copies | Share |
|---|---:|---:|
| unchanged body | 1,139,332 | 89.3% |
| cosmetic (under 5% of lines) | 49,707 | 3.9% |
| substantive | 86,854 | 6.8% |

`unchanged` is about the body. 69,622 copies (5.5% of all) kept the body but edited the front matter: renamed the skill, rewrote the description, or added keys such as `model`, `metadata`, `license` or `allowed-tools`. So 83.8% are unchanged in body and front matter. 86,389 copies (6.8%) are customised: they added a project name, a script mention, a step, a command or a heading.

**By how the copy arrived**, the picture changes:

| Arrival | Copies | Substantive | Customised | Front matter only |
|---|---:|---:|---:|---:|
| chosen | 79,695 | 22.4% | 17.7% | 5.9% |
| small_set | 119,245 | 15.4% | 11.2% | 6.2% |
| bundle | 800,924 | 6.2% | 7.2% | 7.1% |
| unknown | 276,029 | 0.5% | 0.4% | 0.3% |

Skills people pick one by one are edited three to four times as often as skills that came in a bundle. Bundles edit front matter most, as collections rewrite metadata in bulk.

**By link kind**, substantive shares rise as the link loosens: `exact` 0.6%, `near` 18.7%, `history_exact` 36.3%, `near_contained` 66.8%, `cluster` 84.0%. A looser link admits copies that differ more, so RQ2 shares are read per link kind or per arrival group, not only in all.

Heading overlap averages 0.097 over the 65,546 copies that added a heading: a section a copier adds is seldom one its registry adds later. 12,379 copies (1.0%) changed `allowed-tools`.

**Hand check (near links).** 77,773 `near`-linked copies have an unchanged body. None is byte-identical to its origin, so they are not copies that synced later. 54,412 of them (70%) changed front matter only. In 13 diffs read by hand, the others differed only in whitespace, blank lines, quoting or a byte-order mark. `near` means "not byte-identical", `unchanged` means "same normalised body", so the two labels agree.

## Copiers' own edits against registry updates (9a)

Inside copy histories: 128,285 `local` edits, 20,985 `sync` edits (to a registry version) and 1,387 `other_source`; 11,190 whitespace-only pairs are not edits.

| Population | Changes | Substantive | Headings added | Commands added | Network added | Scripts added |
|---|---:|---:|---:|---:|---:|---:|
| registry updates | 277,763 | 39.1% | 25.6% | 11.7% | 6.4% | 5.1% |
| copy against origin | 1,275,893 | 6.8% | 5.1% | 1.6% | 1.0% | 0.9% |
| copier's local edit | 128,285 | 31.5% | 23.7% | 9.0% | 4.6% | 4.1% |
| copier's sync | 20,985 | 48.1% | 32.4% | 19.0% | 8.5% | 6.8% |

A copier's own edit is smaller than a registry update, and most copies make none.

## Every version over time (9b)

76,984 copies (6.0%) have more than one version. Kinds: `copy` 1,275,893, `local` 128,285, `inherited` 26,600, `sync` 20,985, `other_source` 1,387. Among copies with two or more versions, the median Jaccard against the origin is 1.0 at the first version and 0.968 at the last: a copy that changes at all moves away from its origin slowly. Against the newest registry text the median is 0.76, so copies stay close to where they started while the registry moves on. 22.8% of dated versions are behind the registry version of their date. 268,031 dataset versions (18.4%) have no date to compare.

## The folder next to the text (9c)

At each copy's last version, against its origin package (1,027,114 copies):

| Arrival | Copies | Folder differs | New risky script |
|---|---:|---:|---:|
| chosen | 79,695 | 34.6% | 1.9% |
| small_set | 119,245 | 23.8% | 0.8% |
| bundle | 800,924 | 18.2% | 0.4% |
| unknown | 27,250 | 27.5% | 0.3% |
| all | 1,027,114 | 20.4% | 0.6% |

24,817 copies added or edited a script; 6,105 have a script that gained a risk flag the registry file did not have: network 3,688, reads_secrets 3,093, runs_commands 2,936, installs_packages 1,250, deletes_files 1,154, obfuscated 94. In chosen copies, `reads_secrets` is the most common new flag (933 copies, 1.2%).

Most folder differences are files the copy does not have: aggregator copies keep `SKILL.md` and drop the registry's scripts and references. 249,558 copies name a script their folder does not hold (an upper bound, because examples in the text count), and 98,590 hold a script their `SKILL.md` never names. 265,201 rows are a mode change only, 238,673 of them scripts that lost their executable bit.

## Check against the cards

- Every 9a history edit is a 9b step with the same new text, kind and line counts (1,402 start from a whitespace variant of 9a's old text).
- 9b's `local`, `sync` and `other_source` counts equal 9a's edit counts.
- 9c: no duplicate keys, no change row without a summary row, no risk flag on a non-script file, no `prev` row on version 1.

## What the numbers cannot say

- A state is about the text and the folder, not about intent: an unchanged copy may still be used and adapted elsewhere.
- Origin versions of modified copies are the most similar version by date, an estimate.
- Risk flags are pattern matches on script text, not a security review.
- Missing scripts include examples named in prose, so the count is an upper bound.
