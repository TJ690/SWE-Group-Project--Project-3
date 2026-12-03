# Skill security

Stage 12. For every registry folder version and every copy, this stage lists what the skill can do: tools, permissions, programs, commands, network calls, credential paths, packages and files. It also runs six open-source scanners on the stored texts. Texts are written to a temporary folder, read by the scanners and deleted; nothing is executed. The only network use is the optional OSV database download.

The code is `src/skill_genealogy/scan_skill_security.py`; the Semgrep rules are `src/skill_genealogy/rules/skill_security.yml`; the settings are the `SECURITY_*` names and `OSV_DB_DIR` in `settings.py`. [Design](../design/18_skill_security.md).

## Scripts

```bash
bash scripts/skill_genealogy/dev_mode/18_skill_security.sh [--force] [--download-osv-db]
bash scripts/skill_genealogy/full_run/18_skill_security.sh [--force] [--download-osv-db]
bash scripts/skill_genealogy/tests/18_skill_security.sh
```

The stage skips when its three tables exist; `--force` rebuilds them. `--download-osv-db` is needed once per machine, and again only to refresh the vulnerability database.

## Tools to install

All into the project `.venv` except OSV-Scanner:

```bash
.venv/bin/pip install bandit detect-secrets shellcheck-py semgrep cisco-ai-skill-scanner
```

```bash
.venv/bin/pip install "opentelemetry-api==1.37.0" "opentelemetry-sdk==1.37.0" "opentelemetry-exporter-otlp-proto-http==1.37.0" "opentelemetry-exporter-otlp-proto-common==1.37.0" "opentelemetry-proto==1.37.0"
```

```bash
brew install osv-scanner
```

The second command is needed because `cisco-ai-skill-scanner` pulls a newer `opentelemetry-api` than Semgrep accepts. With 1.37 pinned, Semgrep runs and the skill-scanner CLI still works; only the skill-scanner API server (FastAPI), which this stage does not use, complains. A scanner that is missing is skipped with a note, and the stage still finishes.

## Inputs

- Dev or full data folder: `lineages`, `lineage_versions` (stage 4a), `lineage_package_versions`, `lineage_folder_manifests` (4b), `copy_files` (7a).
- Shared full folder: `registry_history/registry_history_texts.parquet` (stage 3).
- GitSkills: `artifacts` (SKILL.md texts) and `artifact_siblings` (folder files).

## Steps

Skill texts never sit in Python all at once. They are copied into a temporary on-disk DuckDB database under the data folder, capped at `SECURITY_DUCKDB_MEMORY_LIMIT` (2 GB) and `SECURITY_DUCKDB_THREADS`, which spills to disk above the cap. Steps 4 and 5 then run on one batch of `SECURITY_SCAN_BATCH_FOLDERS` (5,000) folders at a time. Peak memory depends on the batch size, not on how many skills are in scope.

**Step 1: File rows (`stage_file_rows`).** Two DuckDB tables, with content ids but no text:
- `reg_files`: one row per (lineage, package version, file). SKILL.md is the blob of the package version's lineage version; the other files come from the newest manifest at or before that package version.
- `copy_rows`: one row per (copy, file). SKILL.md is the copy's `file_sha`; folder files come from `artifact_siblings` by (repo, path).

Paths are normalised (`\` to `/`), and unsafe ones are dropped in SQL (`safe_relpath_sql`, the same rule as `safe_relpath`).

**Step 2: Texts (`stage_texts`).** `texts(sha, text)` holds every content id in scope, taken from `registry_history_texts`, the dataset SKILL.md texts and fetched `artifact_siblings` contents. A content id is a git blob id, so one text fills every file that has it, from any source. The small `text_sizes(sha, bytes)` table answers "has text" and "size" without reading texts.

**Step 3: Distinct folders and batches (`build_folder_tables`).** Each registry version and each copy gets `folder_key`, a sha256 of its `path\0sha` lines sorted by path (`FOLDER_KEY_SQL`, the same as the Python `folder_key`), plus `file_count`, `text_file_count` and `folder_listed`. Equal folders share a key and are scanned once. `folder_map(batch_no, folder_key, relpath, sha)` lists the files of every distinct folder, with its batch number, sorted by batch. `batch_texts` reads one batch with its texts.

**Step 4: Inventory (`folder_inventory`).** For each folder of the batch:
- `allowed_tools`, `risky_permissions`, `mcp_servers` from the front matter.
- `command_lines` and `programs` from shell blocks in SKILL.md and from `.sh`/`.bash`/`.zsh` files.
- `network_calls` and `network_domains` from scripts, configs and shell blocks.
- `doc_link_domains`: domains linked only in prose.
- `sensitive_paths` from every text.
- `packages` from `requirements*.txt`, `package.json`, Python imports outside the standard library, and non-relative JS imports.

**Step 5: Scan (`scan_folders`).** Write the batch's folders under `<tmp>/folders/shard_<n>/<folder_key>/` (`write_tree`; files without text or with an unsafe path are skipped). Then run each scanner once over the batch tree:
- `skill-scanner scan-all --recursive`
- `bandit -r`
- `semgrep scan --config rules/skill_security.yml --metrics=off`
- `shellcheck -f json1 -S warning` in batches of `SECURITY_FILE_BATCH`
- detect-secrets file by file
- `osv-scanner scan source -r --offline-vulnerabilities`

Each finding is mapped back to (folder_key, file) from its path and given one severity. Repeated (folder, file, line, tool, rule) rows are dropped. Then `drop_line_false_positives` drops a finding when its line matches the regex that `SECURITY_LINE_FALSE_POSITIVES` gives for its rule. detect-secrets has its own filter, `is_secret_false_positive`: DNA strings and PEM headers inside a pattern are dropped, and its entropy plugins are off. The temporary folder is deleted.

**Step 6: Origin of copy findings (`origin_of_copy_findings`).** Each copy finding's key (`tool|rule|file`) is compared with the registry folder of the copy's `origin_seq` and with the newest registry version. The result is `inherited`, `fixed_upstream`, `inherited_later`, `introduced` or `no_origin`. Only HIGH and CRITICAL findings are counted into the `high_<origin>` columns.

**Step 7: Save.** Build the file table from `folder_map` and `text_sizes` (`file_table`), delete the work database, and write three tables and six CSVs.

## Outputs

`skill_security.parquet`: one row per registry folder version (`role = registry`, with `package_version_seq`, `version_seq`, `is_newest`) and per copy (`role = copy`, with `repo`, `path`, `origin_seq`, `arrival_group`). Columns:
- `folder_key`, `file_count`, `text_file_count`, `folder_listed`
- the inventory columns of step 4
- `finding_count`, `high_count`, `max_severity`, `finding_tools`, `vulnerable`
- copies only: `high_inherited`, `high_fixed_upstream`, `high_inherited_later`, `high_introduced`, `high_no_origin`, `permissions_added`

`skill_security_findings.parquet`: one row per finding per distinct folder: `folder_key`, `file`, `line`, `tool`, `rule_id`, `category`, `severity`, `title`. No code snippet and no secret value is stored.

`skill_security_files.parquet`: one row per file per distinct folder: `folder_key`, `file`, `category` (`skill`, `script`, `reference`, `config`, `asset`), `has_text`, `bytes`.

CSVs in `results_dir(dev)`. Registry rows count the newest version only:

| File | Content |
|---|---|
| `security_overview.csv` | Per role: skills, vulnerable share, any-finding share, shares with declared tools, risky permissions, network calls, credential paths |
| `security_permissions.csv` | Skills per risky permission label |
| `security_top_rules.csv` | The 25 most common rules per role, by distinct folders |
| `security_copy_origin.csv` | Copies with a HIGH/CRITICAL finding, by origin class |
| `security_programs.csv`, `security_domains.csv` | The 40 most common external programs and network domains per role |

## Effect (dev run)

See [the report](../report/18_skill_security_report.md).

## Limits

- Only stored texts are scanned. See the design page, "What it cannot see".
- `folder_listed = false` for a copy means the dataset has no folder listing for it, not that its folder is empty.
- Rule identities include the file path, so a copier who renames `scripts/run.py` turns an inherited finding into an `introduced` one.
