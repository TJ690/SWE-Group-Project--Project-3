# Skill Lineage Explorer: walkthrough

This page shows the app screen by screen, in the order a user moves through it. All screenshots come from the full
genealogy tables (registry snapshot 2026-11-06) and use the four examples on the home screen. How to run the app is in
[README.md](README.md).

Every screen keeps its state in the URL, so each screenshot below can be opened again with the link under it
(after `http://localhost:8501/`).

## Overview of the flow

```
Search ──► Follow forward ──► pick a version ──► pick a child (one level down) ──► …
   │              │                    └──► pick a copy file ──► Changes / Trace back
   │              └──► Trace back from here
   ├──► Trace back ──► Follow forward (any step)
   ├──► Changes ──► Trace back / Follow forward the origin
   └──► Scan a repo ──► pick a copy ──► Changes / Trace back / Changes vs newest
```

The tab bar at the top opens any screen directly. The note in the top right says that numbers are as of the registry
snapshot and that nothing is fetched except a repo the user scans.

## 1. Search (home)

![Home screen](screenshots/01_home.png)

`?view=search`

The home screen has four example cards, one for each main screen: a registry skill to follow forward, a re-hosted
copy to trace back, a copy that changed a lot, and a repository to scan. Under them are totals for the whole data
set (distinct SKILL.md texts, source and copier registries, copy files, registry skill lineages), a bar with the
freshness of all copies in repos still online, and the number of families by kind.

![Search results](screenshots/02_search_results.png)

`?view=search&q=skill-creator`

A search takes a skill name, `owner/repo`, a github.com URL or a lineage id. Results are registry skills, most copied
first, with their role (original or re-host), re-host hops, number of versions and copy counts. Picking a row opens
**Follow forward** for that skill. If the search is a repo that is not a registry, the screen offers **Scan this repo**
instead.

## 2. Follow forward: where did a registry skill go?

![Follow forward, lineage summary](screenshots/03_forward_lineage.png)

`?view=forward&lineage=anthropics/skills::skills/skill-creator`

The top of the screen sums up the registry skill: copies in repos still online (1,979), registries that re-host it
(117) and stale copies (1,436), with a bar of copy states (stale, up to date, deleted by the copier, behind,
diverged). Two controls change the counts:

- **Add copies of re-hosts (whole family)** adds the copies held through re-hosting registries.
- **Stale after** sets the threshold to 30 days (the pipeline value), 60 days or 90 days.

The **Versions** table lists each registry version with its date, size and how many copies hold it in each state.
Picking a version goes one level down.

![Follow forward, one version selected](screenshots/04_forward_version.png)

`?view=forward&lineage=anthropics/skills::skills/skill-creator&path=anthropics/skills::skills/skill-creator%231`

With version 1 selected, the left side shows the version (files holding it, texts one step down, texts below it) and
a **Trace back from here** button. The right side lists its **children**: first the five most copied onward, each with
an **Open** button, then all children in buckets that use the pipeline cut-offs: registries (re-hosts and next
versions), near copies (≥ 0.80), partial copies (0.50–0.80) and weak links (< 0.50). A bucket can be filtered by repo,
sorted and paged. The breadcrumb row ("Path from the registry version down") records each step and lets the user go
back up.

![Follow forward, one level down](screenshots/05_forward_child.png)

`…&path=anthropics/skills::skills/skill-creator%231,daymade/claude-code-skills::daymade-skill/skill-creator%231`

Opening a child moves one level down the tree. Here the re-host `daymade/claude-code-skills · skill-creator v1` is
selected. It has one child (its own next version) and the breadcrumb now has two steps.

![Follow forward, a copy file selected](screenshots/06_forward_copy_selected.png)

The bottom table, **Copy files on this version**, lists every copy file that holds the selected version, with its
match type (exact, near, history_exact), state, versions behind and days stale. Picking a row shows two buttons:
**What this copy changed →** opens **Changes**, and **← Trace back this copy** opens **Trace back**.

## 3. Trace back: where did this skill come from?

![Trace back](screenshots/07_trace_back.png)

`?view=trace&node=Peiiii/nextclaw::packages/nextclaw-core/src/features/agent/shared/skills/skill-creator%231`

Trace back starts from a copy or a re-hosted registry version and walks up to the original. The cards at the top give
the original registry, the number of copy-of-copy steps, the number of registry re-host hops and the weakest link on
the path. Each step is one card (generation, kind, first seen date, copy files and texts below it), and the line
between two cards says how they are linked: re-hosted by another registry (exact or near), next version of the same
registry skill, or a copy with its similarity. This example goes through five re-host hops, from `Peiiii/nextclaw`
back to `anthropics/skills · skill-creator v1`.

**Show links under 0.5** also shows links below 0.5. These are guesses and are hidden by default. Every card has
a **Follow forward** button.

## 4. Changes: what did a copy change?

![Changes](screenshots/08_changes.png)

`?view=changes&repo=519lab/thoth-agent&path=skills/creative/comfyui/SKILL.md`

The header names the copy, the registry skill it copies, the match method and its freshness (here: stale, holds v7 of
v13, 6 versions behind, 157 days stale). Two selectors choose what to compare: **Compare with** (the version it
started from, or the newest registry version) and **Copy version** (when the copy's own history was downloaded).
Four cards sum up the result:

- **SKILL.md text**: lines added and removed, and the share of registry lines kept.
- **Permissions (allowed-tools)**: changed or unchanged.
- **Folder**: files added, modified and removed.
- **Scripts with new risk**: scripts with a risk flag that the registry side did not have.

Under the cards are the SKILL.md summary (commands, scripts, network references and headings added, front matter
changes), the tool lists side by side, the scripts in the skill folder with their risk flags, the other files
(compared by blob id and size only), and the **Skill checks** table. Each check runs on both sides, so a finding is
marked as inherited from the registry or introduced by the copier. The checks can be downloaded as Markdown or JSON.

![Changes, SKILL.md line diff](screenshots/09_changes_line_diff.png)

**Show line diff** opens the SKILL.md body diff. It is computed in the same way as in pipeline stage 9: body lines after
normalising, without front matter and blank lines.

![Changes, script diff](screenshots/10_changes_script_diff.png)

Picking a script in the folder table opens its line diff. The cards above the diff give the line counts, the lines
changed, the net size and the new risk flags (here `scripts/run_workflow.py`: 352 → 796 lines, new flags "deletes
files, reads secrets").

## 5. Scan a repo: which skills in a repo are copies, and how stale are they?

![Scan a repo](screenshots/11_scan.png)

`?view=scan&repo=OfirGavish/NinjaClaw-Nano`

Scan takes `owner/repo` or a github.com URL. If the repo is in the data set, the scan uses the stored tables and
downloads nothing. The cards count the copied SKILL.md files, their original registries, stale copies, copies that
missed a risky update, copies that name a script not in their folder, new risky scripts, changed tool permissions
and dropped LICENSE files. The table has one row per copied file: path, registry skill it copies, match type, versions
behind, days stale, state (stale, up to date, orphaned) and the missed updates. The whole scan can be downloaded as a
Markdown, JSON or SARIF report. The report is made in the app, and nothing is uploaded.

If the repo is not in the data set, the screen offers **Download and scan this repo**. This is the app's only
download: a blobless clone with only the SKILL.md contents, deleted after the scan. Live scans match exact blob ids
and normalised text only.

![Scan, a copy selected](screenshots/12_scan_row_selected.png)

Picking a row lists the other missed versions of that copy and opens three ways on: **What this copy changed**,
**← Trace back** and **Changes vs newest** (the copy compared with the newest registry version).

## 6. About the data

![About the data](screenshots/13_about.png)

`?view=about`

This screen states the snapshot date, the download rule and the limits of the data (origin is the earliest registry
that held a text, not proof of authorship; copy-of-copy links under 0.5 are guesses; skill checks are pattern
matches, not security verdicts). It also lists every table the app reads and whether it is present.

## Updating the screenshots

The screenshots were taken with headless Chrome at 1440 px wide (2× pixel density), with the app running on the full
tables. To take them again, start the app and run `node screenshots/capture.mjs screenshots/steps.json screenshots`
from this folder.
