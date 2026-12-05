# Report figures

Code that draws the figures in the sprint 3 report and the skill genealogy talk. Every number in a figure is read from `src/data/skill_genealogy/*.parquet`, so rerunning after a pipeline run refreshes them.

| Module | Draws |
|---|---|
| `make_charts` | `growth.png`, `link_methods.png`, `recall.png`, `edits_by_link.png`, `copy_states.png`, `versions_held.png` |
| `make_sources_table` | `sources_table.png`: per-source table with an Other column (rows sum to 100%) |
| `make_fixes_table` | `fixes_table.png`: fixes still missing from the most repos (counts from analysis script 22) |
| `make_result_tables` | `rq1_top_skills.png`, `rq2_change_states.png`, `rq2_edits_by_link.png`, `rq2_edits_by_arrival.png`, `rq3_updates.png` |
| `make_validation_table` | `validation_table.png`: the checks behind the copy links and states |
| `make_pipeline_figures` | `pipeline.png`: method overview for the final report; `data_prep.png`: the top two rows of `pipeline_detailed.png` |
| `style` | Shared colours, sizes and helpers |

Run each module from the repository root:

```
.venv/bin/python -m scripts.skill_genealogy.report_figures.make_charts --out figures/skill_genealogy_presentation
```

The slide diagram `pipeline_detailed.png` is kept as an image; no code draws it.

Sizes are in slide pixels (the deck is 1920×1080); images are saved at 2x. Figures use matplotlib's standard colours and font.
