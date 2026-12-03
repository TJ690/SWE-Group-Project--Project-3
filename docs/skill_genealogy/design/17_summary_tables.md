# Design: summary tables (stage 11)

Card G23 · Code: `summarize_results.py` · [Code flow](../code_flow/17_summary_tables.md)

## Problem

The answers to RQ1–RQ3 are spread over a dozen parquet tables with millions of rows. A reader of the report, or of the presentation, needs a few small tables that can be checked by hand, that split the numbers the same way everywhere, and that say what the study left out.

## Design at a glance

One SQL query per CSV, over views of the saved stage tables. Every table that counts copies is split by how the copy arrived. Scope tables sit next to the results, so a share is never read without its denominator.

## Decisions

**Split by arrival group, always with an `all` row.** 60% of copy files arrived in a bundle of 20 or more, and bundle copies behave differently (they are edited less and fall behind more). An all-copies number mostly describes bundles. So every copy table has an `all` row and one row per group, built by one `GROUPING SETS` query so the total and the groups are the same population. A finding that holds in every group is robust; one that holds only for bundles is a bundle effect. `unknown` (dataset-only copies) is shown, never dropped.

**No registry-hub split.** Copiers were left out in stage 4a, so every lineage is from a source registry. `scope_registries` says how many registries and folders were left out, and that labels below `WEAK_COPIER_BELOW` are rule-based and not reviewed unless checked by hand.

**`copier_seen` is its own family kind.** Its texts were seen first in a copier, so they are neither from a source nor independent.

**Families counted once.** `families` repeats a family's totals on every text; summing them per text counts a family as many times as it has texts (the independent families would hold 6.4 billion files). The family tables reduce to one row per family first.

**The stale-cutoff table needs no rerun.** The A47 state depends only on saved columns (versions behind and time lag), so the stale share at 60, 90 and 180 days is read from the one output. It answers "does the result depend on the 30-day cutoff?" for free.

**Weak copiers: bound, not rerun.** Keeping the 359 weak copiers as sources means running stages 4a–10 again. The sensitivity table gives what such a run could add (their 9,266 skill folders, and 12,549 copier-seen files held only by them) next to the default headline numbers, so the possible change is bounded without the rerun.

**The old study: shares per text, with notes.** The old 31- and 100-registry study counted one row per text, in any language, from hand-picked registries. The comparison uses shares only, never counts, and counts the new run per text too (a text takes the most severe state of its files). Every row has a note saying what still differs.

## Alternatives rejected

- **With and without "collection" repos.** Replaced by arrival groups (decided 2026-11-10): the arrival commit says how a copy came, a repo label only guesses.
- **Rerun stages 4a–10 with the weak copiers kept.** Several hours (stages 9 and 10 alone take about three) for a bound the scope counts already give.
- **Compare old and new per file.** The old study has one row per text; per file, a text copied unchanged into many repos dominates.
- **One wide table per question.** Long tables with a group column are easier to check and to chart.

## Effect (full run)

20 tables in 5 seconds, 80 KB in all. Every number equals the stage that made it: the folder headline of stage 9c (1,027,114 copies, 209,325 differ, 6,105 with a new risky script), the recall table of stage 7b, the states of stage 10.

**RQ1.** Of 1,633,285 English texts, 20.6% are in a source family, 5.5% were seen first in a copier, 16.5% are in an independent cluster and 57.4% are singletons. Counted by files, source families hold 45.5% (43.4% without forks and root-owner files). The largest source families are `anthropics/skills` skill-creator (950 texts, 7,440 files, 3,394 repos) and frontend-design (808 texts, 5,094 files); the most chosen skill is frontend-design (1,961 chosen copies). 80.5% of copy files come from an original lineage, 19.5% from a re-host.

**RQ2.** 89.3% of copy files keep the body of their origin unchanged, 3.9% change it cosmetically, 6.8% substantively. `unchanged` is about the body only: 69,622 copies (5.5% of all) kept the body but edited the front matter, renaming the skill, rewriting the description or adding keys such as `model`, `metadata` or `license`; bundles do this most (7.1%, chosen 5.9%), as collections rewrite metadata in bulk. So 83.8% of copies are unchanged in body and front matter. Chosen copies are changed far more: 22.4% substantive and 17.7% customised, against 6.2% and 7.2% for bundles. The folder of 20.4% of copies differs from its origin package (chosen 34.6%, bundle 18.2%); 0.6% added or edited a script that gained a risk flag, most often network access.

**RQ3.** 57.4% of copy files are stale, 3.7% behind and 27.7% up to date. Bundles are 67.6% stale, chosen copies 49.0%. The share falls with the cutoff (52.5% at 60 days, 47.8% at 90, 31.0% at 180), and bundles stay about 20 points above chosen copies at every cutoff. 36.2% of behind or stale copies missed an update that added a command, network reference or script. 2.4% of copies with a history ever took a later registry version.

**Scope.** 86.5% of texts are English. 4,104 registries are kept as sources, 44 of them `unclear` (224,042 skill folders), and 702 copiers left out (385,400 folders). The line check finds 98.4% of history-proven copies, exact matching 16.9%.

**Against the old study** (when its folders are on disk): the share of texts in a source family is 0.206, against 0.027 (31 registries) and 0.104 (100); stale texts 0.493 against 0.642 and 0.530. The change-state shares are not like for like: the old study's near links are never unchanged, the new run's near texts often are.

## Effect (dev run)

10,679 copies in under a second: the same tables on the 30-registry sample. The sample is mostly `cluster` and `near` links dated before the registry's first release (34.5% `predates_registry`), so it is a smoke test, not an estimate.

## Limits

- The tables come from outputs built stage by stage, not by one end-to-end run: there is no `run_all` (G29 deferred). The order and commands to rebuild them are in [reproduce.md](../reproduce.md).
- A repo in two families is counted twice in `repos`.
- The weak-copier rows bound the change; they are not a rerun.
- A `near` link and an `unchanged` state do not contradict each other: `near` means the file is not byte-identical, `unchanged` that the normalised body is the same. Of 77,773 near-linked unchanged copies, 70% changed only front matter and the rest only whitespace, quoting or a byte-order mark.
- The old-study rows compare shares between different registry lists, languages and link methods; read them with their notes.
