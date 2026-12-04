# Threats to Validity: Skill Genealogy

A link says two texts are the same skill; it does not prove who copied whom. Numbers are from the full run of 27 November 2026. The [Sprint 3 report](report/sprint3_report.md) gives the checks behind them, and the [design pages](docs/skill_genealogy/design/README.md) list the limits of each stage.

## Measurement error
1. **Origin is not authorship.** The origin is the earliest version found among the selected registries; the true author may be elsewhere. 99,803 copy files (6.9%) are dated before the release they match, so their link means "same skill as", not "copied from".
2. **Link precision is not measured by hand, and recall was measured on previously linked copies.** The links find 98.5% of 42,560 copies proven by git history (93.1% of those whose text changed since the crawl). These copies were drawn from copies the search had already linked, so this is not recall across all copies; a copy that no method found cannot be in the set. Planted copies test what the search misses, and no planted non-copy was linked. Precision of the looser links (`near`, `near_contained`) on real data has not been checked by hand.
3. **Staleness is measured by release dates, not by what a release changed.** A copy is stale when the release it holds is more than 30 days older than the newest registry release (text or folder). A typo fix counts as much as a changed command. What a missed update added (a command, a network reference, a script) comes from pattern rules. Targeted fixes come from commit subjects, and many "fix" commits are clean-ups. No registry change has been labelled by hand yet.
4. **Change labels and risk flags are rules.** "Substantive" means at least 5% of body lines differ, and a script risk flag is a regex match that can hit a comment.
5. **Registry labels are rule-based.** Source and copier labels come from a date vote and a README vote. 487 registries have a confidence below 0.5, and none has a hand label.
6. **Git dates and the cutoff move the lag.** Authors can set commit dates, and rewritten histories move them. The stale share is 63.8% at 30 days and 39.4% at 180 days. Repositories that sync automatically pull the median update lag to 0 days.

## Dataset bias and generalizability
7. **GitSkills is a code-search sample.** It holds only part of each repository's skills, so some sources may be missing.
8. **The time window is short.** 91% of copied folders first appear between January and June 2026, so copies have had little time to fall behind or update.
9. **English only, almost no forks.** 13.0% of texts are not English and are left out. The dataset holds only 3 forks.
10. **Copying among non-registry repositories is not measured.** Texts with no registry source are not linked to each other.

## Confounding
11. **One hub carries a quarter of the copies.** 26.8% of present copies come from `sickn33/agentic-awesome-skills`. Without them, the stale share falls from 63.8% to 52.9%.
12. **Link kind goes with change.** Exact links are almost never substantive, while containment links almost always are, so RQ2 is reported by link kind.
13. **Arrival goes with hub and age.** Bundles come more often from the hub, which releases often. That bundle copies lag more may come from what is bundled, not from how it arrived.

## Missing data
14. **A quarter of copy files are outside RQ2 and RQ3.** They are deleted repositories (11.9%), repositories not cloned (9.2%) and removed folders (2.9%). If deleted copies were more often stale, RQ2 and RQ3 are biased. With all copy files, the stale share is 56.9%.
15. **Updates are visible for only some copies.** The update rate is measured on 856,896 of the 1,094,213 present copies, the ones whose history holds a release text exactly.
16. **Registry histories are incomplete.** 33 registries were gone, 2 failed to download, and 59 have no English lineage.

## Reproducibility
17. **The clones cannot be downloaded again as they were.** GitHub changes over time, so a new download gives different numbers. The steps after the download run offline and give the same output, but the saved clones (about 20 GB) are not in the repository.
18. **Dev runs and older documents are not evidence.** The 30-registry dev sample gives very different shares, and the security scan has run on dev only. Reviews and stage reports written before the 27 November rerun use older tables.
