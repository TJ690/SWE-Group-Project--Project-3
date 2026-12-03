# Report: skill security (stage 12)

[Design](../design/18_skill_security.md) · [Code flow](../code_flow/18_skill_security.md)

**Dev run only.** These numbers come from the 30-registry dev sample: 943 registry skills and 10,679 copies. They test the stage; they are not evidence. Scanner precision on skills has not been measured, so a "vulnerable" count is a count of HIGH or CRITICAL pattern matches, not of exploitable skills.

## Scope, time and memory

| | Count |
|---|---|
| Registry folder versions (943 skills, newest version counted below) | 2,498 |
| Copies | 10,679 |
| Copies with folder files in the dataset (`folder_listed`) | 1,806 (16.9%) |
| Distinct folders scanned (2 batches of up to 5,000) | 5,500 |
| Files listed / with text | 29,517 / 24,430 |
| Run time (staging 57 s, 8 scanner shards) | 559 s |
| Peak memory, main process (sampled each second) | 2.1 GB |

Texts are filled by content id from any source: registry history, dataset SKILL.md texts or dataset folder files. All three key texts by git blob id (588 of 588 sampled texts hash to their own id), so a text from one source is exactly the file in another. This gives 24,430 files with text, against 21,486 when each side used only its own source.

Memory does not grow with the scope. Texts sit in an on-disk DuckDB database, and Python holds one batch of 5,000 folders at a time (0.4–1 GB). The 2.1 GB peak is the one-time text read: the GitSkills parquet files hold one ~470 MB row group each, and reading `content` decompresses a whole column chunk. The read uses one thread (`SECURITY_TEXT_READ_THREADS`); with 4 threads the peak was 2.6–3.1 GB. Holding every text in pandas, as the stage first did, peaked at 3.3 GB on dev and would grow with the scope.

Per scanner, batch 1: skill-scanner 139 s, Bandit 81 s, Semgrep 13 s, ShellCheck 17 s, detect-secrets 168 s, OSV-Scanner 4 s (database 37 MB, PyPI and npm).

## Findings

13,228 findings after 144 known false-positive lines were dropped (`SECURITY_LINE_FALSE_POSITIVES`). By severity: 516 CRITICAL, 1,801 HIGH, 2,287 MEDIUM, 3,808 LOW, 4,816 INFO. INFO is almost all `MANIFEST_MISSING_LICENSE`.

| Role | Skills | Vulnerable (HIGH/CRITICAL) | Any finding | Declares `allowed-tools` | Risky permission | Network call in code | Credential path |
|---|---|---|---|---|---|---|---|
| Registry (newest) | 943 | 43 (4.6%) | 95.9% | 0.3% | 0.3% | 12.3% | 3.1% |
| Copy | 10,679 | 113 (1.1%) | 84.9% | 7.4% | 7.4% | 3.3% | 2.7% |

The copy rate is lower because 83% of copies have only their SKILL.md in the dataset. Among the 1,806 copies with folder files, 79 are vulnerable (4.4%), about the same rate as the registries.

Distinct folders with a HIGH or CRITICAL finding, by scanner: skill-scanner 273, Bandit 108, OSV-Scanner 35, Semgrep 17, detect-secrets 1. In registry folders the HIGH/CRITICAL findings are mostly `command_injection` (34 folders: `os.system`, `shell=True` with f-strings, `child_process` calls), then `shell=True` (Bandit, 6), weak hashes (Bandit B324, 5) and vulnerable dependencies (3).

OSV-Scanner reports 1,962 advisories in 36 folders (210 CRITICAL, 1,197 HIGH): `pillow` 1,925, `requests` 21, `lxml` 14, `pytest` 2. They come from pinned old versions in `requirements.txt`. Most of the count is one old `pillow` pin repeated across the package versions of a few registry skills, so the count of folders, not of advisories, is the measure.

Semgrep's `sh-rm-rf-variable` (`rm -rf` on a path that starts with a variable) fires in 13 folders.

**Hand check of CRITICAL findings.** Three skill-scanner rules matched harmless lines, and these are now filtered:
- `COMMAND_INJECTION_EVAL` on PyTorch `model.eval()` and on methods named `exec`
- `COMMAND_INJECTION_JS_CHILD_PROCESS` on an import line
- `YARA_credential_harvesting_generic` on `argument-hint: … --wallet <addr>`

detect-secrets had two false-positive patterns, now also filtered:
- DNA sequences matching the AWS key pattern, in a bioinformatics skill
- `awk '/-----BEGIN PRIVATE KEY-----/…'` taken for a key

Kept, and plausible on inspection:
- `subprocess.run(f"cp {src} {dst}", shell=True)`
- SQL built with f-strings
- old `pillow` and `requests` versions pinned in `requirements.txt`
- one AWS key pair in a copy's `scripts/_api_config.py`. The copy is in `knownasnaffy/prompthound` under `dataset/case_03916/`, which looks like a prompt-injection test corpus, so the key is most likely planted. Its value is not stored in any table.

## Copies against their registry

HIGH/CRITICAL findings in copies, by origin:

| Origin | Copies | Findings |
|---|---|---|
| Inherited (still in the newest registry version) | 61 | 69 |
| Fixed upstream (the registry removed it; the copy kept it) | 2 | 45 |
| Introduced by the copier | 50 | 132 |

28 copies gained risky permissions that the newest registry version does not have. The most common gain is `shell_any` plus `writes_files` (16 copies).

## Inventory

- **Programs** (copies): the skill-creator helper scripts (`init_skill.py` 4,655, `package_skill.py` 3,898), `python`/`python3`, `sudo`/`apt`/`brew` (1,816, one widely copied install block), `npx` 1,246, `awk` 267.
- **Permissions** (copies): `shell_risky_program` 739 and `shell_scoped` 739. These are nearly all copies of one shadcn skill that allows `Bash(npx shadcn@latest *)` and `Bash(pnpm dlx …)`. Then `shell_any` 41, `network` 25, `writes_files` 22.
- **Network calls** (copies): `git clone/fetch/push` 219, `wget` 84, `curl` 33, `fetch(` 32, `requests` 21, `urllib` 15.
- **Domains in code**: `github.com` and `raw.githubusercontent.com` lead for both roles, then `localhost` and science APIs (NCBI E-utilities, `api.wenglab.org`).
- **Credential paths** (all rows): `.env` 625, `~/.ssh` 23, `~/.netrc`/`~/.npmrc` 6, `/etc/passwd` 2.

## Before the full run

- The full scope is about 1.03M copies. Distinct folders, not copies, set the run time; expect several hours. Run it with the `full_run` script.
- Check precision first. A blind hand check of about 100 HIGH/CRITICAL findings, stratified by scanner, would give a precision per rule. Rules below a set precision would be added to `SECURITY_LINE_FALSE_POSITIVES` or reported as capabilities rather than vulnerabilities.
