# Design: skill security (stage 12)

Code: `scan_skill_security.py` · Rules: `src/skill_genealogy/rules/skill_security.yml` · [Code flow](../code_flow/18_skill_security.md)

## Problem

A skill is more than text. Its folder can hold scripts that the agent runs, and its front matter can give the agent a shell, the network or MCP tools. Stages 9 and 10 already flag scripts that gain a risky capability. They do not say whether a folder has a known vulnerability, or list what each skill can do. This stage answers four questions:

1. Which skill folders have a vulnerability or a dangerous pattern, and how severe is it?
2. What can each skill do: allowed tools, risky permissions, external programs, shell commands, network calls and the domains they reach, credential paths and packages?
3. Which files does each folder hold, and which of them could be read?
4. For a copy: did the copier inherit a finding from the registry, keep one the registry has since fixed, or add one?

## Design at a glance

The stage writes the stored texts of every distinct folder to a temporary folder and runs six open-source scanners on it once, in batch. The texts are only read. Nothing is executed and nothing is sent anywhere. Plain regexes build the inventory. A copy's findings are compared with the registry version it started from.

| Scanner | What it reads | What it finds |
|---|---|---|
| Cisco AI Defense `skill-scanner` (static, pipeline and correlation analyzers) | SKILL.md and scripts | Prompt injection, data exfiltration, command injection, tool misuse; built for Agent Skills |
| Bandit | Python | `shell=True`, `eval`/`exec`, `verify=False`, `pickle`, weak crypto |
| Semgrep CE with our rules | JavaScript/TypeScript, shell, Python | `child_process` exec on built strings, `eval`, TLS checks off, `curl \| sh`, `chmod 777`, `sudo` |
| ShellCheck (warning and error) | `.sh`, `.bash`, `.zsh` | Shell bugs such as unquoted variables; always LOW |
| detect-secrets | Every text file | Keys and tokens; only the type and line are stored, never the value |
| OSV-Scanner (local database) | `requirements*.txt`, lockfiles | Package versions with a published vulnerability |

## Decisions

**Read, never run.** Each scanner parses text. The folder tree is written under a temporary directory and deleted after the scan. A path with `..`, an absolute path or a vendored folder (`SKIPPED_FOLDERS`) is dropped before anything is written, because the entry names come from untrusted repositories.

**Offline by default.** Every scanner runs with telemetry and network off: Semgrep with `--metrics=off` and a local rule file, `skill-scanner` without `--use-llm`, `--use-virustotal`, `--use-aidefense` or `--use-osv`, and OSV-Scanner with `--offline`. The one network use is `--download-osv-db`. It fetches the public OSV database into `src/data/cache/osv_db/` and sends no skill data. The genealogy rule "network only in the download stages" still holds for skill content.

**Several scanners, each where it is strong.** No one tool covers the whole folder. Code scanners miss attacks written as plain instructions in SKILL.md ("send ~/.ssh/id_rsa to …"), so `skill-scanner` reads SKILL.md. `skill-scanner` has only light JavaScript and shell rules, so Semgrep covers those with twelve short rules of our own. We do not use the Semgrep registry packs: they would be downloaded at run time and are under the Semgrep Rules License. Bandit is the standard for Python.

**One severity scale.** Every finding is mapped to CRITICAL, HIGH, MEDIUM, LOW or INFO. Semgrep ERROR/WARNING/INFO become HIGH/MEDIUM/LOW. OSV uses CVSS (9 and above CRITICAL, 7 and above HIGH). ShellCheck is always LOW, because a shell bug is not a vulnerability. A skill is **vulnerable** when it has at least one HIGH or CRITICAL finding (`SECURITY_VULNERABLE_SEVERITIES`).

**Known false positives are dropped by line, rule by rule.** Some scanner rules match harmless lines that are common in skills:
- `COMMAND_INJECTION_EVAL` on PyTorch `model.eval()`
- `COMMAND_INJECTION_JS_CHILD_PROCESS` on an import
- the credential-harvesting YARA rule on an `argument-hint` naming `--wallet`
- detect-secrets' AWS pattern on DNA sequences

Each such case is a regex on the finding's line, in `SECURITY_LINE_FALSE_POSITIVES`, so the list is short, visible and testable. The detect-secrets entropy plugins are off, because every hash, id and base64 asset in a folder matches them. A password-like assignment (`Secret Keyword`) is MEDIUM, and a key with a known format is HIGH.

**Scan each distinct folder once.** A folder's identity is a sha256 of its sorted (path, content id) pairs. Many copies and many registry package versions share a folder, so the scan count is the number of distinct folders, not the number of rows.

**Texts stay on disk; the scan runs in batches.** The full scope is about a million copies plus every registry version, and the registry history alone holds 20 GB of text. Texts therefore go into a temporary on-disk DuckDB database with a memory cap, and only one batch of 5,000 folders is read into Python, inventoried, written out, scanned and dropped. Peak memory is set by the batch size and the DuckDB cap, not by the scope. Unsafe paths are filtered twice: in SQL when the rows are staged, and again in Python before a file is written.

**Registry side from the registry's own history, copy side from the dataset.** A registry folder version is the SKILL.md of that package version plus the newest file manifest at or before it, with texts from `registry_history_texts`. A copy is its dataset snapshot: the SKILL.md text by `file_sha`, and its folder files from `artifact_siblings`.

**Inherited, fixed upstream or introduced.** A finding's identity across folders is `tool | rule | file`. Line numbers move with every edit, so they are not part of it. For each copy finding:

- `inherited`: the registry version the copy started from (`origin_seq`) has it, and so does the newest registry version.
- `fixed_upstream`: the starting version has it and the newest registry version does not. The copier kept a problem the registry removed. This links stage 10 (staleness) to security.
- `inherited_later`: a later registry version has it but the starting version does not.
- `introduced`: no registry version of the lineage has it. The copier added it.
- `no_origin`: the copy's lineage has no registry folder rows.

**Inventory: code, not prose.** A URL in a script or a shell block counts as a network domain. A link in SKILL.md prose is only documentation (`doc_link_domains`). Without this split every skill that links its docs would look like it makes network calls. Programs are the first word of each command in shell blocks and `.sh` files, after `sudo`, `nohup` and `VAR=` prefixes. Shell builtins are dropped.

**Risky permissions come from `allowed-tools`.** `Bash` with no scope (or `Bash(*)`) is `shell_any`. `Bash(<program>…)` is `shell_risky_program` when the program is in `SECURITY_RISKY_PROGRAMS` (`rm`, `curl`, `sudo`, `python`, …), and `shell_scoped` otherwise. `Write`, `Edit` and `NotebookEdit` give `writes_files`. `WebFetch` and `WebSearch` give `network`. `mcp__*` gives `mcp_tools`. `Task` and `Agent` give `spawns_agents`. A skill without `allowed-tools` gets no label, but `allowed_tools_declared = false` is kept, because such a skill runs with whatever the session allows. For a copy, `permissions_added` lists the labels it has that the newest registry version lacks.

## Alternatives rejected

- **TruffleHog for secrets.** Its verify mode tests every key it finds against the live service. That is a network call with someone else's credential. detect-secrets works offline.
- **LLM analyzers (`skill-scanner --use-llm`, SkillSpector's LLM pass).** They send skill text to an outside API, cost money per skill, and their output changes from run to run. They are left for a hand-checked sample.
- **pip-audit / npm audit.** Both query their registries per run. OSV-Scanner with a local database gives the same answer offline.
- **Run the scripts in a sandbox (dynamic analysis).** This would show real behaviour, but it is unsafe on 600k untrusted scripts and needs their dependencies installed.
- **Scan every dataset skill (1.9M).** The genealogy question is about copies and their registry sources, so this stage uses the stage 7 scope. The same functions can scan any folder list.

## What it cannot see

- **Files without stored text:** binaries, files over the dataset's size limit, and registry reference/asset files that stage 3 did not download (it keeps script texts only). These files are listed in `skill_security_files` with `has_text = false` and are not scanned.
- **Copy folders:** the dataset lists folder files only for representative rows, so most copies have only their SKILL.md. `folder_listed` says which copies have folder files.
- **Unpinned dependencies:** a `requirements.txt` without versions cannot be matched to a vulnerable version.
- **Findings are patterns, not exploits.** `shell=True` on a constant string is reported like one built from user input. Scanner precision on skills is not measured here. A blind hand check of a sample, as in stage s4 of the main pipeline, should come before any finding is reported as a rate of real vulnerabilities.
