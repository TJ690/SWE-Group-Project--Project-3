# Error Analysis: Skill Genealogy

This page lists the ways the genealogy can be wrong and how each one is checked. Three checks run in code: copies proven by git history, planted copies, and missed copies (results in [Sprint 3 report §6.3](../../report/sprint3_report.md#63-the-linking-finds-proven-and-planted-copies)). The fourth check is done by people: the [hand review](../../hand_review/README.md) shows 150 real cases with the texts the code compared and asks whether each rule gave the right answer (results in [report §6.9](../../report/sprint3_report.md#69-a-hand-review-of-the-rules)).

## Failure modes checked by hand

| Failure mode | Why it is doubtful | Agreement with the code |
|---|---|---:|
| Two skills built from one template are linked as a copy | Near links with Jaccard just over 0.80 | 2/10 |
| The same, for near links further from the cut-off | Near links with higher Jaccard | 9/10 |
| A file that only shares lines with a registry skill is linked as containing it | Containment ≥ 0.80 | 18/20 |
| A copy is said to name its source when it does not | The registry's `owner/repo` appears in the text for another reason | 4/10 |
| A script risk flag fires on a comment or a string | The flag is a regex on the script text | 14/15 |
| The wrong earlier version is said to be held | Closest earlier version by Jaccard | 15/15 |
| A release is counted as a fix when it is not | Fix words in the commit subject | 22/28 |
| A small edit is counted as changing what the agent does | 5% of body lines | 14/27 |

Two failure modes were not checked by hand: a copy dated before the release it matches, and a collector chosen as the root registry after a tied vote.

## Known failure modes

| Failure mode | Evidence | Effect on results |
|---|---|---|
| Heavily cut copies are missed | Planted copies with 30% or more cut: 3.8% found | The RQ2 unchanged share (87.5%) is an upper bound |
| Reordered sections lower recall | Planted reorders: 76.3% found | Some edited copies are counted as `no_source` |
| Copies edited since the crawl are found less | Proven copies changed since the crawl: 93.1% found, against 98.5% overall | Recall is lower for edited copies |
| Copies with no source that are copies | 201 of 30,000 random `no_source` texts (0.67%) pass the line check on a looser search | RQ1 copy share is a slight undercount |
| Fix rule counts clean-ups | 46,734 of 99,030 "fix" releases are bulk commits of 20+ skills | Missed-fix share uses the targeted rule (under 20 skills) and is still an upper bound |
| Scanner false positives | `model.eval()`, DNA strings read as AWS keys, `--wallet` arguments | Filtered by rule; scanner precision not measured |
| Template siblings linked as copies | Hand review: 2 of 10 near links close to 0.80 are the same skill | Near links at the edge are an overcount |
| Source named for other reasons | Hand review: 4 of 10 copies the code says name their source really do | The RQ1 share that names its source (2.5%) is an overcount |
| 5% rule is a rough cut | Hand review: 14 of 27 updates agree on whether behaviour changed | The substantive and cosmetic shares in RQ2 and RQ3 are rough |

## Limits

- With 10–15 cases per stratum, each hand-review figure is only accurate to about ±20 points.
- One rater, so there is no agreement between raters (kappa).
