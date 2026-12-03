# Design documents

One page per stage of the `skill_genealogy` package, for the stages that have run. Each page says what problem the stage solves, the decisions it makes, why, which alternatives were rejected, and what the design cannot see. How the code runs is in [code_flow](../code_flow/); the numbers of the full run are in [report](../report/). The page numbers match both folders.

| Page | Stage | Card | Question it answers |
|---|---|---|---|
| [01 Language labels](01_skill_language_labeling.md) | 2a | G07 | Which skill texts are English? |
| [02 Registry tree check](02_registry_tree_check.md) | 2b | G36 | Which popular repos does the dataset under-count? |
| [03 Registry selection](03_registry_selection.md) | 2c | G08 | Which repos are skill sources (registries)? |
| [04 Registry history](04_registry_history.md) | 3 | G09 | How did each registry skill change over time? |
| [05 Registry READMEs](05_registry_readmes.md) | 3b | G37 | What does each registry say about itself? |
| [06 Registry kinds](06_registry_kinds.md) | 3c | G38 | Does a registry write its skills or collect them? |
| [07 Registry lineages](07_registry_lineages.md) | 4a | G10 | What are the versions of each source skill? |
| [08 Package versions](08_package_versions.md) | 4b | G11 | What are the versions of the whole skill folder? |
| [09 Boilerplate and signatures](09_boilerplate_signatures.md) | 5a | G12 | How do we compare 2.4 million texts fairly and fast? |
| [10 Registry re-hosts](10_registry_rehosts.md) | 5b | G13 | Which registry skills were copied from another registry? |
| [11 Dataset copies](11_dataset_copies.md) | 5c | G14 | Which dataset skills are copies of a registry skill? |
| [12 Copied-skill history](12_copied_skill_history.md) | 6 | G15 | How did each copy change after it was copied? |
| [13 Copy families](13_copy_families.md) | 7a, 7b | G16, G17 | Which registry version did each copy start from, which family is each text in, and how often does each text method find a proven copy? |
| [14 Family trees](14_family_trees.md) | 8 | G18 | How large and how deep is each family, and which earlier text is each copy closest to? |
| [15 Copy changes](15_copy_changes.md) | 9a, 9b, 9c | G19, G20, G21 | What do copiers change against the version they started from, is it what a registry changes, how does each version compare with the registry over time, and what happens to the scripts next to the text? |
| [16 Staleness](16_staleness.md) | 10 | G22 | Which registry version does each copy still hold, how many releases (text and package) has it missed and for how long, did the missed updates touch commands, network or scripts, and when did copies take an update? |
| [17 Summary tables](17_summary_tables.md) | 11 | G23 | What are the RQ1–RQ3 numbers, split by how each copy arrived, and what does the study leave out? |
| [18 Skill security](18_skill_security.md) | 12 | — | Which skill folders have vulnerabilities, what can each skill do (tools, permissions, commands, network, files), and did a copier inherit, keep or add a finding? |

## The research questions

- **RQ1, origin.** Where do skills come from: a registry, an independent author, or nobody else?
- **RQ2, change.** What do people change when they copy a skill?
- **RQ3, staleness.** Do copies fall behind the registry they came from?

Stages 2–6 build the evidence; stages 7–11 answer the questions. To rebuild the chain, see [reproduce.md](../reproduce.md): there is no single command (G29 is deferred).

```text
dataset (GitSkills, one snapshot)          registries (git history, cloned)
        |                                           |
   2a language ── 2b tree check ── 2c select ── 3 history ── 3b READMEs ── 3c kinds
                                                    |
                                     4a lineages ── 4b packages
                                                    |
                         5a signatures ── 5b re-hosts ── 5c dataset copies
                                                                 |
                                                     6 copied-skill history ── 7 families ── 8 trees ── 9+ change, staleness
```

## Decisions that hold for every stage

**English only.** Every stage from 2c on uses only texts that stage 2a labels English (`en` or `unknown`). Two texts can only be "the same skill" or "a copy" in one language, and a translated copy cannot be matched line by line. The non-English share (13% of texts) is counted and reported as a limit, not hidden.

**One text normaliser.** Every text goes through `normalize_text()` (Unicode NFKC, LF line endings, no trailing spaces, unified quotes and dashes, no zero-width characters) before it is hashed, shingled, diffed or scored. A line-ending change or a curly quote is not an edit. The raw text is kept for display.

**Network only in the download stages.** Only stages 2b, 3, 3b and 6 talk to GitHub. Every other stage reads saved tables, so it can be rerun, tested and reviewed without the network, and a download that changes what later stages see is easy to find.

**A copier is never an origin, and is filtered once.** Stage 3c labels each registry a source or a copier. Stage 4a leaves copiers out of the lineages, so no later stage can take a crawler mirror as the origin of a skill, and no later stage has to filter again.

**Dev mode is a sample of registries, not of skills.** Dev runs use 30 registries drawn with a fixed seed, plus every dataset file that matches them. A random sample of skills would cut families apart, so trees and staleness would look wrong even when the code is right. Dev and full outputs go to different folders and never mix.

**Resumable downloads.** A download stage stores one repo at a time and skips repos that finished (`ok`, `gone`, `empty`). `timeout` and `error` are retried only on request. A stop costs only the repos in flight.

**DuckDB for large tables, batches for large texts.** Tables over about 100,000 rows are read with DuckDB under a memory cap. Texts are read in batches (`LINEAGE_TEXT_BATCH`), never all at once: the registry history alone holds 20 GB of text on a 16 GB machine.

**Dates are UTC.** Git dates carry their author's offset. They are stored as git gives them and parsed as UTC before any comparison, so "older" means older in real time.

**Every threshold is a named setting.** Cutoffs live in `settings.py` with a comment saying where the value comes from, so a reviewer can find and change each one.
