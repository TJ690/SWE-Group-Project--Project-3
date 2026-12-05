# Reproducing the skill genealogy results

The chain has no single `run_all` command. It was run stage by stage, and each stage has its own script. This page lists the scripts in order, what each needs, and roughly how long the full run takes, so the chain can be rebuilt by hand.

## Before you start

- Run from the repository root with `.venv/` set up (see `docs/PIPELINE_RUNBOOK_SKILLSIGNAL.md`, steps 0–1).
- The GitSkills dataset is in `src/data/gitskills_data/data/`.
- Dev and full runs write to different folders (`src/data/skill_genealogy_dev/` and `src/data/skill_genealogy/`, results in `results/skill_genealogy[_dev]/`). The one exception is stage 5a: `boilerplate_lines.parquet`, `dataset_signatures/` and `full_dataset_signatures/` sit in the full folder and are shared, and `--force` on that stage deletes them in either mode.
- Every stage skips when its outputs exist. Pass `--force` to rebuild a stage, and then rebuild every stage after it: a later stage does not notice that an earlier one changed.

## Network stages: do not rerun unless you mean to

Four stages read from GitHub: 2b, 3, 3b and 6. Their outputs are the snapshot every later number is built on. Running them again fetches a newer state of the registries and the copying repos, and every result after that changes. To rebuild the analysis, start at stage 3c and reuse the saved downloads.

## The chain

Scripts are in `scripts/skill_genealogy/full_run/` (and `dev_mode/` with the same names). Times are those of the full runs behind the report, on one laptop; "not recorded" means the log did not keep a total.

| Order | Script | Stage | Module | Network | Full run takes |
|---|---|---|---|---|---|
| 1 | `01_language_labels.sh` | 2a | `select_registries --force-languages` | no | not recorded |
| 2 | `02_registry_tree_check.sh` (then `_retry.sh` for failures) | 2b | `check_registry_trees` | **yes** | not recorded |
| 3 | `03_registry_selection.sh` | 2c | `select_registries --force` | no | not recorded (short) |
| 4 | `04_registry_history.sh` (then `_retry.sh`) | 3 | `download_registry_history` | **yes** | about 80 min |
| 5 | `05_registry_readmes.sh` (then `_retry.sh`) | 3b | `download_registry_readmes` | **yes** | about 9 min |
| 6 | `06_registry_kinds.sh` | 3c | `label_registry_kinds --force` | no | under a minute |
| 7 | `07_registry_lineages.sh` | 4a | `build_registry_lineages --force` | no | about 3 h |
| 8 | `08_package_versions.sh` | 4b | `build_registry_lineages --packages-only --force` | no | about 6 min |
| 9 | `09_boilerplate_signatures.sh` | 5a | `find_copies --only signatures`, then `--only full-signatures` | no | about 17 min (plus 80 min the first time), then about 60 min |
| 10 | `10_registry_rehosts.sh` | 5b | `find_copies --only rehost` | no | not recorded (minutes) |
| 11 | `11_dataset_copies.sh` | 5c | `find_copies --only copies` | no | about 5 min |
| 12 | `12_copied_skill_history.sh` (then `_retry.sh`) | 6 | `download_copied_skill_history --yes` | **yes** | about 10.6 h |
| 13 | `13_copy_families.sh` | 7a, 7b | `assign_families` | no | about 10 min |
| 14 | `14_family_trees.sh` | 8 | `build_family_trees` | no | about 31 min the first time (signing), 13 min after |
| 15 | `15_copy_changes.sh` | 9a, 9b, 9c | `measure_copy_changes` (`--only origin`, `versions`, `folders`) | no | about 4 h 10 min, 65 min and 35 min |
| 16 | `16_staleness.sh` | 10 | `measure_staleness` | no | about 75 min |
| 17 | `17_summary_tables.sh` | 11 | `summarize_results` | no | about 5 s |

Rebuilding the analysis from saved downloads (orders 6–17, skipping 12) takes about 11 hours of run time. Most scripts run in the background with `caffeinate` and write `logs/<module>_<date>.log`; a closed laptop lid still sleeps the machine, so keep it open.

## Checking a rebuild

- `python scripts/output_status.py <outputs>` shows each output's rows and build time.
- Each stage prints its summary counts at the end of its log. Compare them with the stage's design page (`design/NN_*.md`, section "Effect (full run)").
- The tests run without data: `bash scripts/skill_genealogy/tests/NN_*.sh` per stage, or `.venv/bin/python -m pytest -q tests/skill_genealogy` for all of them.

## Limits

- No single command runs the chain, and the chain was never run end to end in one go: stages were run and rerun one at a time as they were built, each on the outputs of the stage before.
- A stage rerun with `--force` does not rerun the stages after it; rerun each later stage yourself.
