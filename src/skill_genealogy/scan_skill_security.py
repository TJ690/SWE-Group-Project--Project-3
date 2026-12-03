"""Stage 12: security findings and a capability inventory for every skill folder.

What: for each registry folder version (stage 4b) and each copy (stage 5c), it
lists what the skill can do and runs open-source scanners on its stored files.

- Inventory, read from the texts with regexes: allowed tools, risky
  permissions, external programs, shell command lines, network calls and the
  domains they reach, credential paths, declared packages, and the folder's files.
- Findings, from six scanners run on a temporary copy of the texts:
  Cisco skill-scanner (SKILL.md and scripts: prompt injection, exfiltration,
  command injection), Bandit (Python), Semgrep with ``rules/skill_security.yml``
  (JavaScript/TypeScript, shell), ShellCheck (shell bugs), detect-secrets
  (keys and tokens; the secret itself is never stored) and, when its local
  database exists, OSV-Scanner (known vulnerable package versions).
- For each copy finding, whether the copier inherited it from the registry
  version it started from, kept it after the registry removed it
  (``fixed_upstream``), or added it (``introduced``).

Every finding is a pattern match, not a verdict: scanners report what code
can do, and the texts are never run. Distinct folders are scanned once.

Inputs (dev or full data folder): ``lineages``, ``lineage_versions``
(stage 4a), ``lineage_package_versions``, ``lineage_folder_manifests``
(4b), ``copy_files`` (7a). Shared: ``registry_history_texts`` (stage 3) and
the GitSkills ``artifacts`` and ``artifact_siblings`` tables.

Outputs: ``skill_security.parquet`` (one row per registry folder version or
copy), ``skill_security_findings.parquet`` (one row per finding per distinct
folder), ``skill_security_files.parquet`` (one row per file per distinct
folder); small CSVs ``security_*.csv`` in ``results_dir(dev)``.

Network: none, except ``--download-osv-db``, which fetches the public OSV
database into ``settings.OSV_DB_DIR`` before the scan.

Run: ``python -m skill_genealogy.scan_skill_security [--dev] [--force]``.
Design note: docs/skill_genealogy/design/18_skill_security.md.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from collections.abc import Iterable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from urllib.parse import urlparse

import pandas as pd

from skill_genealogy import settings
from skill_genealogy.compare_texts import file_category
from skill_genealogy.file_helpers import (
    build_arg_parser,
    check_inputs_exist,
    outputs_exist,
    print_summary,
    read_parquet,
    write_parquet,
)
from skill_genealogy.text_helpers import parse_front_matter, split_front_matter

SKILL_FILE = "SKILL.md"
VENV_BIN = Path(sys.executable).parent
SEVERITY_RANK = {name: rank for rank, name in enumerate(settings.SECURITY_SEVERITIES)}

# ``` fences whose language is a shell.
SHELL_FENCE_RE = re.compile(
    r"^```[ \t]*(?:bash|sh|shell|zsh|console|terminal|shell-session)[^\n]*\n(.*?)^```",
    re.M | re.S | re.I,
)
ANY_FENCE_RE = re.compile(r"^```[^\n]*\n.*?^```", re.M | re.S)
URL_RE = re.compile(r"https?://[^\s'\"<>()\[\]{}`|\\]+")
TOOL_SPLIT_RE = re.compile(r"[,\s]+(?![^()]*\))")
COMMAND_SPLIT_RE = re.compile(r"\s*(?:&&|\|\||;|\|)\s*")
PROGRAM_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9_.+-]*$")
ENV_ASSIGN_RE = re.compile(r"^[A-Za-z_][A-Za-z0-9_]*=")
PY_FROM_RE = re.compile(r"^\s*from\s+([A-Za-z_]\w*)[\w.]*\s+import\b", re.M)
PY_IMPORT_RE = re.compile(r"^\s*import\s+([\w., \t]+)", re.M)
JS_IMPORT_RE = re.compile(r"""(?:require\(\s*|from\s+|import\s+)['"]([^'".][^'"]*)['"]""")
REQUIREMENT_RE = re.compile(r"^\s*([A-Za-z0-9][A-Za-z0-9._-]*)")
SHELL_EXTENSIONS = (".sh", ".bash", ".zsh")
TEXT_EXTENSIONS = (
    ".md",
    ".txt",
    ".py",
    ".sh",
    ".bash",
    ".zsh",
    ".js",
    ".mjs",
    ".cjs",
    ".ts",
    ".tsx",
    ".jsx",
    ".json",
    ".yaml",
    ".yml",
    ".toml",
    ".ini",
    ".cfg",
    ".ps1",
    ".rb",
    ".go",
    ".html",
    ".env",
    ".mdx",
    ".rst",
    ".xml",
    ".csv",
    "",
)
PYTHON_STDLIB = frozenset(sys.stdlib_module_names)


# --------------------------------------------------------------------------- paths


def output_paths(dev: bool) -> dict[str, Path]:
    """The three stage 12 tables of this mode."""
    folder = settings.data_dir(dev)
    return {
        "skills": folder / "skill_security.parquet",
        "findings": folder / "skill_security_findings.parquet",
        "files": folder / "skill_security_files.parquet",
    }


def input_paths(dev: bool) -> dict[str, Path | str]:
    folder = settings.data_dir(dev)
    return {
        "lineages": folder / "lineages.parquet",
        "lineage_versions": folder / "lineage_versions.parquet",
        "package_versions": folder / "lineage_package_versions.parquet",
        "manifests": folder / "lineage_folder_manifests.parquet",
        "copy_files": folder / "copy_files.parquet",
        "registry_texts": settings.data_dir(False)
        / "registry_history"
        / "registry_history_texts.parquet",
        "artifacts": settings.ARTIFACTS_GLOB,
        "siblings": settings.SIBLINGS_GLOB,
    }


def _builders(dev: bool) -> dict[str, str]:
    flag = " --dev" if dev else ""
    return {
        "lineages": f"python -m skill_genealogy.build_registry_lineages{flag}",
        "lineage_versions": f"python -m skill_genealogy.build_registry_lineages{flag}",
        "package_versions": f"python -m skill_genealogy.compare_texts --packages{flag}",
        "manifests": f"python -m skill_genealogy.compare_texts --packages{flag}",
        "copy_files": f"python -m skill_genealogy.assign_families{flag}",
        "registry_texts": "python -m skill_genealogy.download_registry_history",
        "artifacts": "python src/data/download_data.py",
        "siblings": "python src/data/download_data.py",
    }


# --------------------------------------------------------------------------- inventory


def safe_relpath(name: str | None) -> str | None:
    """A folder-relative POSIX path, or None when it would leave the folder.

    >>> safe_relpath("scripts/run.sh")
    'scripts/run.sh'
    >>> safe_relpath("../../etc/passwd") is None
    True
    >>> safe_relpath("/abs") is None
    True
    """
    if not name:
        return None
    name = name.replace("\\", "/")
    if "//" in name or name.endswith("/"):
        return None
    path = PurePosixPath(name)
    if path.is_absolute() or any(part in ("..", "") for part in path.parts):
        return None
    if any(f"{part}/" in settings.SKIPPED_FOLDERS for part in path.parts[:-1]):
        return None
    return path.as_posix()


def tool_list(value: object) -> list[str]:
    """Tool names from an ``allowed-tools`` string or YAML list.

    Commas and spaces split names, except inside parentheses.

    >>> tool_list("Read, Bash(git log:*), WebFetch")
    ['Read', 'Bash(git log:*)', 'WebFetch']
    >>> tool_list(["Read", "Write"])
    ['Read', 'Write']
    """
    if value is None:
        return []
    if isinstance(value, (list, tuple)):
        return [str(item).strip() for item in value if str(item).strip()]
    return [part for part in TOOL_SPLIT_RE.split(str(value).strip()) if part]


def risky_permissions(tools: list[str]) -> list[str]:
    """Permission labels that the allowed tools give, sorted.

    >>> risky_permissions(["Bash", "Read"])
    ['shell_any']
    >>> risky_permissions(["Bash(ls:*)", "WebFetch", "mcp__github__create_issue"])
    ['mcp_tools', 'network', 'shell_scoped']
    >>> risky_permissions(["Bash(rm:*)"])
    ['shell_risky_program']
    """
    labels: set[str] = set()
    for tool in tools:
        name, _, scope = tool.partition("(")
        name = name.strip()
        scope = scope.rstrip(")").strip()
        if name == "Bash":
            if not scope or scope in ("*", ":*"):
                labels.add("shell_any")
            else:
                program = scope.split(":")[0].split()[0] if scope.split() else ""
                labels.add(
                    "shell_risky_program"
                    if program in settings.SECURITY_RISKY_PROGRAMS
                    else "shell_scoped"
                )
        elif name.startswith("mcp__"):
            labels.add("mcp_tools")
        elif name in settings.SECURITY_TOOL_PERMISSIONS:
            labels.add(settings.SECURITY_TOOL_PERMISSIONS[name])
    return sorted(labels)


def mcp_servers(tools: list[str]) -> list[str]:
    """MCP server names from ``mcp__<server>__<tool>`` entries.

    >>> mcp_servers(["mcp__github__create_issue", "mcp__github__x", "Read"])
    ['github']
    """
    return sorted(
        {
            t.split("__")[1]
            for t in tools
            if t.startswith("mcp__") and t.count("__") >= 1 and t.split("__")[1]
        }
    )


def command_lines(shell_text: str) -> list[str]:
    """Command lines of a shell block or script: no comments, no blank lines.

    A leading ``$ `` prompt is removed and ``\\`` continuations are joined.

    >>> command_lines("# setup\\n$ pip install x \\\\\\n  --user\\necho hi")
    ['pip install x --user', 'echo hi']
    """
    joined = re.sub(r"\\\n\s*", " ", shell_text)
    lines = []
    for raw in joined.splitlines():
        line = raw.strip()
        if line.startswith(("$ ", "> ", "% ")):
            line = line[2:].strip()
        if not line or line.startswith("#"):
            continue
        lines.append(re.sub(r"\s+", " ", line))
    return lines


def programs_in(line: str) -> list[str]:
    """External program names a command line runs (shell builtins left out).

    >>> programs_in("FOO=1 sudo apt-get install -y jq && cd x | grep y")
    ['sudo', 'apt-get', 'grep']
    """
    found = []
    for part in COMMAND_SPLIT_RE.split(line):
        words = part.strip().split()
        while words and ENV_ASSIGN_RE.match(words[0]):
            words = words[1:]
        if not words:
            continue
        first = words[0].lstrip("(").split("/")[-1]
        names = [first]
        if first in ("sudo", "exec", "time", "nohup") and len(words) > 1:
            names.append(words[1].split("/")[-1])
        for name in names:
            if PROGRAM_RE.match(name) and name not in settings.SECURITY_SHELL_BUILTINS:
                found.append(name)
    return found


def network_calls(text: str) -> list[str]:
    """Network call labels present in a code text.

    >>> network_calls("r = requests.get(url)\\ncurl -s x")
    ['curl', 'python_requests']
    """
    return sorted(
        label
        for label, pattern in settings.SECURITY_NETWORK_CALLS.items()
        if re.search(pattern, text)
    )


def sensitive_paths(text: str) -> list[str]:
    """Credential-path labels present in a text.

    >>> sensitive_paths("cat ~/.ssh/id_rsa")
    ['ssh_keys']
    """
    return sorted(
        label
        for label, pattern in settings.SECURITY_SENSITIVE_PATHS.items()
        if re.search(pattern, text)
    )


def domains(text: str) -> list[str]:
    """Distinct host names of the URLs in a text, lower case.

    >>> domains("see https://API.example.com/v1 and http://localhost:8000/x")
    ['api.example.com', 'localhost']
    """
    hosts = set()
    for url in URL_RE.findall(text):
        host = (urlparse(url.rstrip(".,;:")).hostname or "").lower()
        if host and "." in host or host == "localhost":
            hosts.add(host)
    return sorted(hosts)


def declared_packages(relpath: str, text: str) -> list[str]:
    """Packages a dependency file or script names: ``pypi:x`` or ``npm:x``.

    Python imports of the standard library and relative JS imports are left out.

    >>> declared_packages("requirements.txt", "requests==2.0\\n# c\\n-r other.txt")
    ['pypi:requests']
    >>> declared_packages("a.py", "import os, numpy as np\\nfrom yaml import load")
    ['pypi:numpy', 'pypi:yaml']
    >>> declared_packages("a.mjs", "import x from 'node:fs'; import y from 'axios'")
    ['npm:axios']
    """
    name = PurePosixPath(relpath).name.lower()
    found: set[str] = set()
    if name.startswith("requirements") and name.endswith(".txt"):
        for line in text.splitlines():
            if line.strip().startswith(("#", "-")):
                continue
            match = REQUIREMENT_RE.match(line)
            if match:
                found.add(f"pypi:{match.group(1).lower()}")
    elif name == "package.json":
        try:
            data = json.loads(text)
        except (ValueError, TypeError):
            data = {}
        if isinstance(data, dict):
            for key in ("dependencies", "devDependencies", "peerDependencies"):
                if isinstance(data.get(key), dict):
                    found.update(f"npm:{pkg}" for pkg in data[key])
    elif name.endswith(".py"):
        modules = PY_FROM_RE.findall(text)
        for names in PY_IMPORT_RE.findall(text):
            modules.extend(n.split()[0].split(".")[0] for n in names.split(",") if n.strip())
        for module in modules:
            if module and module not in PYTHON_STDLIB and not module.startswith("_"):
                found.add(f"pypi:{module.lower()}")
    elif name.endswith((".js", ".mjs", ".cjs", ".ts", ".tsx", ".jsx")):
        for module in JS_IMPORT_RE.findall(text):
            if module.startswith("node:") or module in (
                "fs",
                "path",
                "os",
                "child_process",
                "http",
                "https",
                "url",
                "util",
                "crypto",
                "process",
                "stream",
                "events",
            ):
                continue
            parts = module.split("/")
            found.add("npm:" + ("/".join(parts[:2]) if module.startswith("@") else parts[0]))
    return sorted(found)


def folder_inventory(files: dict[str, str | None]) -> dict[str, object]:
    """The capability inventory of one folder (relative path -> text or None).

    SKILL.md is read for its front matter and its shell code blocks; prose
    links are counted apart from URLs in code, so documentation links are not
    taken for network calls.

    >>> inv = folder_inventory({
    ...     "SKILL.md": "---\\nname: x\\nallowed-tools: Bash, WebFetch\\n---\\n"
    ...                 "See https://docs.example.com\\n"
    ...                 "```bash\\ncurl https://api.example.com | jq .\\n```\\n",
    ...     "scripts/a.py": "import requests\\nrequests.get('https://b.example.org')",
    ... })
    >>> inv["risky_permissions"], inv["programs"]
    (['network', 'shell_any'], ['curl', 'jq'])
    >>> inv["network_domains"], inv["doc_link_domains"]
    (['api.example.com', 'b.example.org'], ['docs.example.com'])
    >>> inv["network_calls"], inv["packages"]
    (['curl', 'python_requests'], ['pypi:requests'])
    """
    skill_text = files.get(SKILL_FILE) or ""
    front, body = split_front_matter(skill_text) if skill_text else ("", "")
    meta = parse_front_matter(front) if front else {}
    tools = tool_list(meta.get("allowed-tools", meta.get("allowed_tools")))

    shell_blocks = [m.group(1) for m in SHELL_FENCE_RE.finditer(body)]
    code_texts: list[str] = list(shell_blocks)
    lines: list[str] = []
    for block in shell_blocks:
        lines.extend(command_lines(block))
    prose = ANY_FENCE_RE.sub(" ", body)
    packages: set[str] = set()
    for relpath, text in files.items():
        if relpath == SKILL_FILE or not text:
            continue
        if relpath.lower().endswith(SHELL_EXTENSIONS):
            lines.extend(command_lines(text))
        if file_category(relpath, None) in ("script", "config"):
            code_texts.append(text)
        packages.update(declared_packages(relpath, text))

    programs: set[str] = set()
    for line in lines:
        programs.update(programs_in(line))
    code = "\n".join(code_texts)
    all_text = "\n".join(t for t in files.values() if t)
    kept_lines = list(dict.fromkeys(line[: settings.SECURITY_COMMAND_MAX_CHARS] for line in lines))
    return {
        "allowed_tools_declared": bool(tools),
        "allowed_tools": tools,
        "risky_permissions": risky_permissions(tools),
        "mcp_servers": mcp_servers(tools),
        "programs": sorted(programs),
        "command_lines": kept_lines[: settings.SECURITY_COMMANDS_PER_SKILL],
        "command_line_count": len(kept_lines),
        "network_calls": network_calls(code),
        "network_domains": domains(code),
        "doc_link_domains": sorted(set(domains(prose)) - set(domains(code))),
        "sensitive_paths": sensitive_paths(all_text),
        "packages": sorted(packages),
    }


def folder_key(files: dict[str, str]) -> str:
    """Stable id of a folder: sha256 of its ``path\\0content-id`` lines, sorted by path.

    The same definition as ``FOLDER_KEY_SQL``, so Python and DuckDB agree.

    >>> folder_key({"SKILL.md": "a", "x.py": "b"}) == folder_key({"x.py": "b", "SKILL.md": "a"})
    True
    """
    joined = "\n".join(f"{path}\0{files[path]}" for path in sorted(files))
    return hashlib.sha256(joined.encode()).hexdigest()


# --------------------------------------------------------------------------- scope


# DuckDB twin of ``folder_key``.
FOLDER_KEY_SQL = "sha256(string_agg(relpath || chr(0) || sha, chr(10) ORDER BY relpath))"


def safe_relpath_sql(column: str = "relpath") -> str:
    """SQL condition with the same rule as ``safe_relpath``: no ``..``, no absolute
    path, no empty segment, no vendored folder (``SKIPPED_FOLDERS``)."""
    vendored = "|".join(re.escape(f.rstrip("/")) for f in settings.SKIPPED_FOLDERS)
    return (
        f"({column} <> '' AND NOT starts_with({column}, '/')"
        f" AND NOT contains({column}, '//') AND NOT ends_with({column}, '/')"
        rf" AND NOT regexp_matches({column}, '(^|/)\.\.(/|$)')"
        f" AND NOT regexp_matches({column}, '(^|/)({vendored})/'))"
    )


def open_work_db(folder: Path):
    """An on-disk DuckDB database with a memory cap; it spills to ``folder``."""
    import duckdb

    con = duckdb.connect(str(folder / "work.duckdb"))
    con.execute(f"SET memory_limit = '{settings.SECURITY_DUCKDB_MEMORY_LIMIT}'")
    con.execute(f"SET threads = {settings.SECURITY_DUCKDB_THREADS}")
    con.execute(f"SET temp_directory = '{folder / 'spill'}'")
    con.execute("SET preserve_insertion_order = false")
    return con


def stage_file_rows(con, paths: dict[str, Path | str]) -> None:
    """Create ``reg_files`` and ``copy_rows``: one row per (folder, file) with its
    content id (``sha``) but no text. Paths are normalised (``\\`` to ``/``) and
    unsafe ones dropped.

    Registry: SKILL.md is the lineage version of the package version; the other
    files are the newest manifest at or before it. Copies: SKILL.md by
    ``file_sha``, folder files from ``artifact_siblings`` (listed only for
    representatives).
    """
    con.execute(
        f"""
        CREATE OR REPLACE TABLE reg_files AS
        WITH pv AS (
            SELECT lineage_id, package_version_seq, version_seq
            FROM read_parquet('{paths["package_versions"]}')
        ),
        newest AS (SELECT lineage_id, max(package_version_seq) AS newest_seq FROM pv GROUP BY 1),
        skill AS (
            SELECT pv.lineage_id, pv.package_version_seq, '{SKILL_FILE}' AS relpath, v.blob AS sha
            FROM pv JOIN read_parquet('{paths["lineage_versions"]}') v
              ON v.lineage_id = pv.lineage_id AND v.version_seq = pv.version_seq
        ),
        manifest_seq AS (
            SELECT pv.lineage_id, pv.package_version_seq, max(m.package_version_seq) AS manifest_seq
            FROM pv JOIN (SELECT DISTINCT lineage_id, package_version_seq
                          FROM read_parquet('{paths["manifests"]}')) m
              ON m.lineage_id = pv.lineage_id AND m.package_version_seq <= pv.package_version_seq
            GROUP BY 1, 2
        ),
        other AS (
            SELECT s.lineage_id, s.package_version_seq, replace(m.path, '\\', '/') AS relpath, m.sha
            FROM manifest_seq s JOIN read_parquet('{paths["manifests"]}') m
              ON m.lineage_id = s.lineage_id AND m.package_version_seq = s.manifest_seq
            WHERE m.path <> '{SKILL_FILE}'
        ),
        files AS (SELECT * FROM skill UNION ALL SELECT * FROM other)
        SELECT DISTINCT f.lineage_id, f.package_version_seq, pv.version_seq,
               pv.package_version_seq = n.newest_seq AS is_newest, f.relpath, f.sha
        FROM files f
        JOIN pv USING (lineage_id, package_version_seq)
        JOIN newest n USING (lineage_id)
        WHERE {safe_relpath_sql("f.relpath")}
        """
    )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE copy_rows AS
        WITH c AS (
            SELECT repo, path, file_sha, lineage_id, origin_seq, arrival_group
            FROM read_parquet('{paths["copy_files"]}')
        ),
        sib AS (
            SELECT repo_full_name AS repo, artifact_path AS path,
                   replace(entry_name, '\\', '/') AS relpath, entry_sha AS sha
            FROM read_parquet('{paths["siblings"]}') s
            SEMI JOIN c ON c.repo = s.repo_full_name AND c.path = s.artifact_path
            WHERE entry_type = 'file'
        ),
        files AS (
            SELECT repo, path, lineage_id, origin_seq, arrival_group,
                   '{SKILL_FILE}' AS relpath, file_sha AS sha
            FROM c
            UNION ALL
            SELECT c.repo, c.path, c.lineage_id, c.origin_seq, c.arrival_group, sib.relpath, sib.sha
            FROM c JOIN sib USING (repo, path)
            WHERE sib.relpath <> '{SKILL_FILE}'
        )
        SELECT DISTINCT * FROM files WHERE {safe_relpath_sql()}
        """
    )


def stage_texts(con, paths: dict[str, Path | str]) -> None:
    """Create ``texts(sha, text)`` on disk for every content id in scope, and the
    small ``text_sizes(sha, bytes)``.

    A content id is a git blob id, so a text from any source fills every file
    with that id: registry history, dataset SKILL.md texts, dataset folder files.
    """
    con.execute(
        """
        CREATE OR REPLACE TABLE needed AS
        SELECT DISTINCT sha FROM (SELECT sha FROM reg_files UNION ALL SELECT sha FROM copy_rows)
        """
    )
    # One source at a time and with few threads: each thread decompresses a
    # whole content column chunk (~470 MB in the GitSkills files).
    sources = [
        f"""SELECT t.sha, t.text FROM read_parquet('{paths["registry_texts"]}') t
            SEMI JOIN needed n ON n.sha = t.sha WHERE t.text IS NOT NULL""",
        f"""SELECT a.file_sha AS sha, a.content AS text FROM read_parquet('{paths["artifacts"]}') a
            SEMI JOIN needed n ON n.sha = a.file_sha WHERE a.content IS NOT NULL""",
        f"""SELECT s.entry_sha AS sha, s.content AS text FROM read_parquet('{paths["siblings"]}') s
            SEMI JOIN needed n ON n.sha = s.entry_sha
            WHERE s.entry_type = 'file' AND s.content_fetched = 1 AND s.content IS NOT NULL""",
    ]
    con.execute(f"SET threads = {settings.SECURITY_TEXT_READ_THREADS}")
    con.execute("CREATE OR REPLACE TABLE texts (sha VARCHAR PRIMARY KEY, text VARCHAR)")
    for source in sources:
        con.execute(
            f"INSERT OR IGNORE INTO texts SELECT DISTINCT ON (sha) sha, text FROM ({source})"
        )
    con.execute(f"SET threads = {settings.SECURITY_DUCKDB_THREADS}")
    con.execute(
        "CREATE OR REPLACE TABLE text_sizes AS "
        "SELECT sha, octet_length(encode(text)) AS bytes FROM texts"
    )


def build_folder_tables(con, batch_folders: int) -> tuple[pd.DataFrame, pd.DataFrame, int]:
    """Folder keys and counts per registry version and per copy (no texts), and
    the batch of every distinct folder.

    Creates ``folder_map(batch_no, folder_key, relpath, sha)``. Returns the
    registry rows, the copy rows and the number of batches.
    """
    for table, keys in (
        ("reg_folders", "lineage_id, package_version_seq, version_seq, is_newest"),
        ("cop_folders", "repo, path, lineage_id, origin_seq, arrival_group"),
    ):
        source = "reg_files" if table == "reg_folders" else "copy_rows"
        con.execute(
            f"""
            CREATE OR REPLACE TABLE {table} AS
            SELECT {keys}, {FOLDER_KEY_SQL} AS folder_key,
                   count(*) AS file_count,
                   count(ts.sha) AS text_file_count,
                   bool_or(relpath <> '{SKILL_FILE}') AS folder_listed
            FROM {source} f LEFT JOIN text_sizes ts USING (sha)
            GROUP BY {keys}
            """
        )
    con.execute(
        f"""
        CREATE OR REPLACE TABLE folder_map AS
        WITH files AS (
            SELECT DISTINCT k.folder_key, f.relpath, f.sha
            FROM reg_files f JOIN reg_folders k
              USING (lineage_id, package_version_seq, version_seq, is_newest)
            UNION
            SELECT DISTINCT k.folder_key, f.relpath, f.sha
            FROM copy_rows f JOIN cop_folders k
              ON k.repo = f.repo AND k.path = f.path
             AND k.lineage_id IS NOT DISTINCT FROM f.lineage_id
             AND k.origin_seq IS NOT DISTINCT FROM f.origin_seq
             AND k.arrival_group IS NOT DISTINCT FROM f.arrival_group
        ),
        batches AS (
            SELECT folder_key,
                   (dense_rank() OVER (ORDER BY folder_key) - 1) // {int(batch_folders)} AS batch_no
            FROM (SELECT DISTINCT folder_key FROM files)
        )
        SELECT b.batch_no, f.* FROM files f JOIN batches b USING (folder_key)
        ORDER BY b.batch_no
        """
    )
    reg = con.execute("SELECT * FROM reg_folders").df()
    cop = con.execute("SELECT * FROM cop_folders").df()
    batches = con.execute("SELECT coalesce(max(batch_no) + 1, 0) FROM folder_map").fetchone()[0]
    return reg, cop, int(batches)


def batch_texts(con, batch_no: int) -> dict[str, dict[str, str | None]]:
    """folder_key -> relative path -> text (None without text), for one batch."""
    rows = con.execute(
        """
        SELECT m.folder_key, m.relpath, t.text
        FROM (SELECT * FROM folder_map WHERE batch_no = ?) m
        LEFT JOIN texts t ON t.sha = m.sha
        """,
        [batch_no],
    ).fetchall()
    folders: dict[str, dict[str, str | None]] = {}
    for key, relpath, text in rows:
        folders.setdefault(key, {})[relpath] = text
    return folders


def file_table(con) -> pd.DataFrame:
    """One row per file per distinct folder, with its category and size."""
    files = con.execute(
        """
        SELECT DISTINCT m.folder_key, m.relpath AS file, ts.sha IS NOT NULL AS has_text, ts.bytes
        FROM folder_map m LEFT JOIN text_sizes ts USING (sha)
        """
    ).df()
    files["category"] = [
        "skill" if f == SKILL_FILE else file_category(f, None) for f in files["file"]
    ]
    return files[["folder_key", "file", "category", "has_text", "bytes"]]


# --------------------------------------------------------------------------- scanners


def _run(
    cmd: list[str], *, env: dict | None = None, timeout: int = 3600
) -> subprocess.CompletedProcess:
    return subprocess.run(
        cmd,
        capture_output=True,
        text=True,
        timeout=timeout,
        env=(
            os.environ
            | {"SEMGREP_ENABLE_VERSION_CHECK": "0", "SEMGREP_SEND_METRICS": "off"}
            | (env or {})
        ),
    )


def _tool(name: str) -> str | None:
    local = VENV_BIN / name
    return str(local) if local.exists() else shutil.which(name)


def _split_path(path: str, root: Path) -> tuple[str, str] | None:
    """(folder_key, relative path) of a scanned file under ``root/shard_<n>/<folder_key>/``.

    >>> _split_path("/t/shard_0/abc/scripts/a.py", Path("/t"))
    ('abc', 'scripts/a.py')
    """
    try:
        rel = Path(path).resolve().relative_to(root.resolve())
    except ValueError:
        return None
    parts = rel.parts
    if parts and parts[0].startswith("shard_"):
        parts = parts[1:]
    if len(parts) < 2:
        return None
    return parts[0], PurePosixPath(*parts[1:]).as_posix()


def _finding(fkey, relpath, line, tool, rule_id, category, severity, title) -> dict:
    return {
        "folder_key": fkey,
        "file": relpath,
        "line": int(line) if line else None,
        "tool": tool,
        "rule_id": str(rule_id),
        "category": category or "",
        "severity": severity,
        "title": (title or "")[:200],
    }


def _skill_scanner_shard(exe: str, shard: Path) -> tuple[list[dict], list[str]]:
    out = shard.parent / f"{shard.name}_skill_scanner.json"
    done = _run(
        [
            exe,
            "scan-all",
            str(shard),
            "--recursive",
            "--format",
            "json",
            "--compact",
            "--output",
            str(out),
        ]
    )
    if not out.exists():
        return [], [f"skill-scanner failed on {shard.name}: {done.stderr.strip()[-300:]}"]
    report = json.loads(out.read_text())
    findings = []
    for result in report.get("results", []):
        try:
            fkey = (
                Path(result.get("skill_path", "")).resolve().relative_to(shard.resolve()).parts[0]
            )
        except (ValueError, IndexError):
            continue
        for f in result.get("findings", []):
            findings.append(
                _finding(
                    fkey,
                    f.get("file_path") or SKILL_FILE,
                    f.get("line_number"),
                    "skill-scanner",
                    f.get("rule_id"),
                    f.get("category"),
                    str(f.get("severity", "INFO")).upper(),
                    f.get("title"),
                )
            )
    return findings, []


def run_skill_scanner(root: Path) -> tuple[list[dict], list[str]]:
    """Cisco skill-scanner, static and pipeline analyzers only (no LLM, no cloud).

    It runs on one core, so each shard folder gets its own process.
    """
    exe = _tool("skill-scanner")
    if not exe:
        return [], ["skill-scanner not installed"]
    shards = sorted(p for p in root.iterdir() if p.is_dir() and p.name.startswith("shard_"))
    findings: list[dict] = []
    notes: list[str] = []
    with ThreadPoolExecutor(max_workers=max(1, len(shards))) as pool:
        for found, errors in pool.map(lambda shard: _skill_scanner_shard(exe, shard), shards):
            findings.extend(found)
            notes.extend(errors)
    return findings, notes


def run_bandit(root: Path) -> tuple[list[dict], list[str]]:
    exe = _tool("bandit")
    if not exe:
        return [], ["bandit not installed"]
    done = _run([exe, "-r", str(root), "-f", "json", "-q"])
    try:
        report = json.loads(done.stdout or "{}")
    except ValueError:
        return [], [f"bandit failed: {done.stderr.strip()[-300:]}"]
    findings = []
    for r in report.get("results", []):
        where = _split_path(r["filename"], root)
        if where:
            findings.append(
                _finding(
                    *where,
                    r.get("line_number"),
                    "bandit",
                    r.get("test_id"),
                    r.get("test_name"),
                    r.get("issue_severity", "LOW").upper(),
                    r.get("issue_text"),
                )
            )
    return findings, []


SEMGREP_SEVERITY = {"ERROR": "HIGH", "WARNING": "MEDIUM", "INFO": "LOW"}


def run_semgrep(root: Path) -> tuple[list[dict], list[str]]:
    exe = _tool("semgrep")
    if not exe:
        return [], ["semgrep not installed"]
    done = _run(
        [
            exe,
            "scan",
            "--config",
            str(settings.SECURITY_SEMGREP_RULES),
            "--metrics=off",
            "--disable-version-check",
            "--json",
            "--quiet",
            "--no-git-ignore",
            str(root),
        ]
    )
    try:
        report = json.loads(done.stdout or "{}")
    except ValueError:
        return [], [f"semgrep failed: {done.stderr.strip()[-300:]}"]
    findings = []
    for r in report.get("results", []):
        where = _split_path(r["path"], root)
        if where:
            extra = r.get("extra", {})
            findings.append(
                _finding(
                    *where,
                    r.get("start", {}).get("line"),
                    "semgrep",
                    r["check_id"].split(".")[-1],
                    extra.get("metadata", {}).get("category"),
                    SEMGREP_SEVERITY.get(extra.get("severity", "INFO"), "LOW"),
                    extra.get("message"),
                )
            )
    return findings, []


def _batches(items: list, size: int) -> Iterable[list]:
    for start in range(0, len(items), size):
        yield items[start : start + size]


def run_shellcheck(root: Path, files: list[Path]) -> tuple[list[dict], list[str]]:
    """ShellCheck warnings and errors; shell bugs, so severity is LOW."""
    exe = _tool("shellcheck")
    if not exe:
        return [], ["shellcheck not installed"]
    findings = []
    for batch in _batches(files, settings.SECURITY_FILE_BATCH):
        done = _run([exe, "-f", "json1", "-S", "warning", *map(str, batch)])
        try:
            report = json.loads(done.stdout or "{}")
        except ValueError:
            continue
        for c in report.get("comments", []):
            where = _split_path(c["file"], root)
            if where:
                findings.append(
                    _finding(
                        *where,
                        c.get("line"),
                        "shellcheck",
                        f"SC{c.get('code')}",
                        "shell_bug",
                        "LOW",
                        c.get("message"),
                    )
                )
    return findings, []


# detect-secrets plugins left out: entropy detectors flag every hash, id and
# base64 asset in skill folders, which would bury the real keys.
SECRET_PLUGINS_SKIPPED = ("Base64HighEntropyString", "HexHighEntropyString")
# A password-like assignment is weaker evidence than a key with a known format.
SECRET_TYPES_MEDIUM = ("Secret Keyword",)
# DNA/RNA letters: the AWS key pattern (prefix ACCA + 16 capitals) matches sequences.
NUCLEOTIDES_RE = re.compile(r"^[ACGTUN]+$")
# A private key header that starts the line (not one inside an awk/grep/sed pattern).
KEY_HEADER_RE = re.compile(r"^\s*['\"]?-----BEGIN [A-Z ]*PRIVATE KEY-----")


def is_secret_false_positive(secret_type: str, value: str | None, line: str) -> bool:
    """Known false positives of detect-secrets in skill folders.

    >>> is_secret_false_positive("AWS Access Key", "ACCAGTTGACGTAAGCTTGA", "seq = '...'")
    True
    >>> is_secret_false_positive("Private Key", None, "awk '/-----BEGIN PRIVATE KEY-----/{p=1}'")
    True
    >>> is_secret_false_positive("Private Key", None, "-----BEGIN RSA PRIVATE KEY-----")
    False
    """
    if secret_type == "AWS Access Key" and value and NUCLEOTIDES_RE.match(value):
        return True
    if secret_type == "Private Key" and not KEY_HEADER_RE.match(line):
        return True
    return False


def run_detect_secrets(root: Path, files: list[Path]) -> tuple[list[dict], list[str]]:
    """Secret-like strings. Only the secret's type and line are kept, never its value."""
    try:
        from detect_secrets import SecretsCollection
        from detect_secrets.core.plugins.util import get_mapping_from_secret_type_to_class
        from detect_secrets.settings import transient_settings
    except ImportError:
        return [], ["detect-secrets not installed"]
    plugins = [
        {"name": cls.__name__}
        for cls in get_mapping_from_secret_type_to_class().values()
        if cls.__name__ not in SECRET_PLUGINS_SKIPPED
    ]
    secrets = SecretsCollection()
    with transient_settings({"plugins_used": plugins}):
        secrets.scan_files(*map(str, files), num_processors=settings.SECURITY_SCANNER_WORKERS)
    findings = []
    lines_of: dict[str, list[str]] = {}
    for filename, secret in secrets:
        where = _split_path(filename, root)
        if not where:
            continue
        if filename not in lines_of:
            lines_of[filename] = Path(filename).read_text(errors="replace").splitlines()
        lines = lines_of[filename]
        line = lines[secret.line_number - 1] if 0 < (secret.line_number or 0) <= len(lines) else ""
        if is_secret_false_positive(secret.type, secret.secret_value, line):
            continue
        findings.append(
            _finding(
                *where,
                secret.line_number,
                "detect-secrets",
                secret.type.replace(" ", "_"),
                "hardcoded_secret",
                "MEDIUM" if secret.type in SECRET_TYPES_MEDIUM else "HIGH",
                f"Possible {secret.type}",
            )
        )
    return findings, []


OSV_SEVERITY = [(9.0, "CRITICAL"), (7.0, "HIGH"), (4.0, "MEDIUM"), (0.1, "LOW")]


def run_osv(root: Path, download: bool) -> tuple[list[dict], list[str]]:
    """Known-vulnerable package versions from the local OSV database."""
    exe = _tool("osv-scanner")
    if not exe:
        return [], ["osv-scanner not installed"]
    if not download and not settings.OSV_DB_DIR.exists():
        return [], ["osv database missing; run with --download-osv-db once"]
    settings.OSV_DB_DIR.mkdir(parents=True, exist_ok=True)
    cmd = [
        exe,
        "scan",
        "source",
        "-r",
        str(root),
        "--format",
        "json",
        "--offline-vulnerabilities",
        "--allow-no-lockfiles",
        "--verbosity",
        "error",
    ]
    if download:
        cmd.append("--download-offline-databases")
    else:
        cmd.append("--offline")
    done = _run(cmd, env={"OSV_SCANNER_LOCAL_DB_CACHE_DIRECTORY": str(settings.OSV_DB_DIR)})
    try:
        report = json.loads(done.stdout or "{}")
    except ValueError:
        return [], [f"osv-scanner failed: {done.stderr.strip()[-300:]}"]
    findings = []
    for result in report.get("results") or []:
        where = _split_path(result.get("source", {}).get("path", ""), root)
        if not where:
            continue
        for pkg in result.get("packages") or []:
            info = pkg.get("package", {})
            for group in pkg.get("groups") or []:
                try:
                    score = float(group.get("max_severity") or 0)
                except ValueError:
                    score = 0.0
                severity = next((name for cut, name in OSV_SEVERITY if score >= cut), "MEDIUM")
                ids = group.get("ids") or []
                findings.append(
                    _finding(
                        *where,
                        None,
                        "osv-scanner",
                        ids[0] if ids else "OSV",
                        "vulnerable_dependency",
                        severity,
                        f"{info.get('name')} {info.get('version')}: {', '.join(ids[:3])}",
                    )
                )
    return findings, []


def write_tree(
    root: Path, folders: dict[str, dict[str, str | None]], shards: int = 1
) -> list[Path]:
    """Write every folder's texts under ``root/shard_<n>/<folder_key>/``; return the files.

    Folders are spread over ``shards`` subfolders so a one-core scanner can run
    once per shard. Files without text are not written. Nothing written is run.
    """
    written = []
    for index, (fkey, texts) in enumerate(sorted(folders.items())):
        base = root / f"shard_{index % max(1, shards)}" / fkey
        for relpath, text in texts.items():
            safe = safe_relpath(relpath)
            if text is None or safe is None:
                continue
            target = base / safe
            target.parent.mkdir(parents=True, exist_ok=True)
            target.write_text(text, encoding="utf-8", errors="replace")
            written.append(target)
    return written


def drop_line_false_positives(
    findings: pd.DataFrame, folders: dict[str, dict[str, str | None]]
) -> pd.DataFrame:
    """Drop findings whose line matches ``SECURITY_LINE_FALSE_POSITIVES`` for their rule.

    >>> f = pd.DataFrame({"folder_key": ["k", "k"], "file": ["m.py", "m.py"], "line": [1, 2],
    ...                   "rule_id": ["COMMAND_INJECTION_EVAL"] * 2})
    >>> drop_line_false_positives(f, {"k": {"m.py": "model.eval()\\neval(user)"}})["line"].tolist()
    [2]
    """
    patterns = {r: re.compile(p) for r, p in settings.SECURITY_LINE_FALSE_POSITIVES.items()}
    keep = []
    for row in findings.itertuples():
        pattern = patterns.get(row.rule_id)
        if pattern is None or pd.isna(row.line):
            keep.append(True)
            continue
        lines = (folders.get(row.folder_key, {}).get(row.file) or "").splitlines()
        index = int(row.line) - 1
        keep.append(not (0 <= index < len(lines) and pattern.search(lines[index])))
    return findings[keep].reset_index(drop=True)


def scan_folders(
    folders: dict[str, dict[str, str | None]], download_osv: bool
) -> tuple[pd.DataFrame, list[str]]:
    """Run every scanner over all folders at once; one row per finding."""
    findings: list[dict] = []
    notes: list[str] = []
    with tempfile.TemporaryDirectory(prefix="skill_security_") as tmp:
        root = Path(tmp) / "folders"
        written = write_tree(root, folders, settings.SECURITY_SCANNER_WORKERS)
        shells = [p for p in written if p.suffix.lower() in SHELL_EXTENSIONS]
        texts = [p for p in written if p.suffix.lower() in TEXT_EXTENSIONS]
        steps = [
            ("skill-scanner", lambda: run_skill_scanner(root)),
            ("bandit", lambda: run_bandit(root)),
            ("semgrep", lambda: run_semgrep(root)),
            ("shellcheck", lambda: run_shellcheck(root, shells)),
            ("detect-secrets", lambda: run_detect_secrets(root, texts)),
            ("osv-scanner", lambda: run_osv(root, download_osv)),
        ]
        for name, step in steps:
            started = time.perf_counter()
            found, errors = step()
            findings.extend(found)
            notes.extend(errors)
            print(
                f"  {name}: {len(found)} findings in {time.perf_counter() - started:.0f}s"
                + (f" ({'; '.join(errors)})" if errors else ""),
                flush=True,
            )
    frame = pd.DataFrame(findings, columns=list(_finding(*[None] * 8)))
    frame = frame.drop_duplicates(["folder_key", "file", "line", "tool", "rule_id"])
    before = len(frame)
    frame = drop_line_false_positives(frame, folders)
    print(f"  dropped {before - len(frame)} known false-positive lines", flush=True)
    return frame, notes


# --------------------------------------------------------------------------- origin


def finding_keys(findings: pd.DataFrame) -> pd.Series:
    """``tool|rule_id|file``: a finding's identity across folders (lines move)."""
    return findings["tool"] + "|" + findings["rule_id"] + "|" + findings["file"]


def origin_of_copy_findings(
    copies: pd.DataFrame, registry: pd.DataFrame, findings: pd.DataFrame
) -> pd.DataFrame:
    """Per copy finding: ``inherited``, ``fixed_upstream``, ``introduced`` or ``no_origin``.

    ``inherited``: the registry version the copy started from (``origin_seq``,
    or any version when unknown) has the same finding key. ``fixed_upstream``:
    inherited, and the newest registry version no longer has it.
    ``introduced``: no registry version of the lineage has it.

    >>> f = pd.DataFrame({"folder_key": ["r1", "c1", "c1"], "file": ["SKILL.md"] * 3,
    ...                   "tool": ["t"] * 3, "rule_id": ["A", "A", "B"], "severity": ["HIGH"] * 3})
    >>> reg = pd.DataFrame({"lineage_id": ["L", "L"], "version_seq": [1, 2],
    ...                     "is_newest": [False, True], "folder_key": ["r1", "r2"]})
    >>> cop = pd.DataFrame({"repo": ["x"], "path": ["p"], "lineage_id": ["L"],
    ...                     "origin_seq": [1], "folder_key": ["c1"]})
    >>> origin_of_copy_findings(cop, reg, f)["origin"].tolist()
    ['fixed_upstream', 'introduced']
    """
    keyed = findings.assign(key=finding_keys(findings))[["folder_key", "key"]]
    reg = registry[["lineage_id", "version_seq", "is_newest", "folder_key"]].merge(
        keyed, on="folder_key"
    )
    any_version = set(zip(reg["lineage_id"], reg["key"], strict=False))
    by_version = set(zip(reg["lineage_id"], reg["version_seq"], reg["key"], strict=False))
    newest = set(
        zip(reg.loc[reg["is_newest"], "lineage_id"], reg.loc[reg["is_newest"], "key"], strict=False)
    )
    known = set(registry["lineage_id"])

    rows = copies[["repo", "path", "lineage_id", "origin_seq", "folder_key"]].merge(
        findings.assign(key=finding_keys(findings)), on="folder_key"
    )

    def label(r) -> str:
        if r.lineage_id not in known:
            return "no_origin"
        start = (
            (r.lineage_id, r.origin_seq, r.key) in by_version if pd.notna(r.origin_seq) else False
        )
        if start or (pd.isna(r.origin_seq) and (r.lineage_id, r.key) in any_version):
            return "inherited" if (r.lineage_id, r.key) in newest else "fixed_upstream"
        if (r.lineage_id, r.key) in any_version:
            return "inherited_later"
        return "introduced"

    rows["origin"] = [label(r) for r in rows.itertuples()] if len(rows) else []
    return rows


# --------------------------------------------------------------------------- build


def _max_severity(values: Iterable[str]) -> str | None:
    ranked = sorted((SEVERITY_RANK.get(v, 9), v) for v in values)
    return ranked[0][1] if ranked else None


def summarise_findings(frame: pd.DataFrame, findings: pd.DataFrame) -> pd.DataFrame:
    """Add finding counts, ``max_severity`` and ``vulnerable`` per folder row."""
    if findings.empty:
        counts = pd.DataFrame(
            columns=["folder_key", "finding_count", "high_count", "max_severity", "finding_tools"]
        )
    else:
        counts = (
            findings.groupby("folder_key")
            .agg(
                finding_count=("rule_id", "size"),
                high_count=(
                    "severity",
                    lambda s: int(s.isin(settings.SECURITY_VULNERABLE_SEVERITIES).sum()),
                ),
                max_severity=("severity", _max_severity),
                finding_tools=("tool", lambda s: sorted(set(s))),
            )
            .reset_index()
        )
    out = frame.merge(counts, on="folder_key", how="left")
    out["finding_count"] = out["finding_count"].fillna(0).astype(int)
    out["high_count"] = out["high_count"].fillna(0).astype(int)
    out["vulnerable"] = out["high_count"] > 0
    return out


def build(dev: bool, download_osv: bool) -> tuple[pd.DataFrame, pd.DataFrame, pd.DataFrame]:
    """Stage the file rows and texts in an on-disk DuckDB database, then scan
    ``SECURITY_SCAN_BATCH_FOLDERS`` folders at a time, so only one batch of
    texts is ever held in Python."""
    paths = input_paths(dev)
    check_inputs_exist(paths, _builders(dev))
    with tempfile.TemporaryDirectory(
        prefix="skill_security_db_", dir=settings.data_dir(dev)
    ) as tmp:
        con = open_work_db(Path(tmp))
        started = time.perf_counter()
        stage_file_rows(con, paths)
        stage_texts(con, paths)
        reg, cop, batches = build_folder_tables(con, settings.SECURITY_SCAN_BATCH_FOLDERS)
        folder_count = con.execute("SELECT count(DISTINCT folder_key) FROM folder_map").fetchone()[
            0
        ]
        print(
            f"staged {len(reg):,} registry folder versions and {len(cop):,} copies "
            f"({folder_count:,} distinct folders, {batches} batches) "
            f"in {time.perf_counter() - started:.0f}s",
            flush=True,
        )

        inventories: list[pd.DataFrame] = []
        finding_parts: list[pd.DataFrame] = []
        for batch_no in range(batches):
            batch_started = time.perf_counter()
            folders = batch_texts(con, batch_no)
            print(f"batch {batch_no + 1}/{batches}: {len(folders):,} folders", flush=True)
            inventories.append(
                pd.DataFrame(
                    [{"folder_key": key, **folder_inventory(t)} for key, t in folders.items()]
                )
            )
            found, notes = scan_folders(folders, download_osv and batch_no == 0)
            finding_parts.append(found)
            for note in dict.fromkeys(notes):
                print(f"note: {note}")
            del folders
            print(
                f"batch {batch_no + 1} done in {time.perf_counter() - batch_started:.0f}s",
                flush=True,
            )
        files = file_table(con)
        con.close()

    inventory = pd.concat(inventories, ignore_index=True)
    findings = pd.concat(finding_parts, ignore_index=True)

    # The registry version the copy started from is a lineage version; map it
    # to the first package version holding it.
    reg_first = reg.sort_values("package_version_seq").drop_duplicates(
        ["lineage_id", "version_seq"]
    )
    origins = origin_of_copy_findings(cop, reg_first, findings)
    origin_counts = (
        origins.assign(high=origins["severity"].isin(settings.SECURITY_VULNERABLE_SEVERITIES))
        .pivot_table(
            index=["repo", "path"], columns="origin", values="high", aggfunc="sum", fill_value=0
        )
        .add_prefix("high_")
        .reset_index()
        if len(origins)
        else pd.DataFrame(columns=["repo", "path"])
    )
    newest_perms = (
        reg[reg["is_newest"]]
        .merge(inventory[["folder_key", "risky_permissions"]], on="folder_key")
        .set_index("lineage_id")["risky_permissions"]
        .to_dict()
    )

    reg_out = summarise_findings(reg.merge(inventory, on="folder_key"), findings).assign(
        role="registry"
    )
    cop_out = summarise_findings(cop.merge(inventory, on="folder_key"), findings).assign(
        role="copy"
    )
    cop_out = cop_out.merge(origin_counts, on=["repo", "path"], how="left")
    for column in (
        "high_inherited",
        "high_fixed_upstream",
        "high_inherited_later",
        "high_introduced",
        "high_no_origin",
    ):
        cop_out[column] = cop_out.get(column, 0)
        cop_out[column] = cop_out[column].fillna(0).astype(int)
    cop_out["permissions_added"] = [
        sorted(set(perms) - set(newest_perms.get(lid, []))) if lid in newest_perms else None
        for lid, perms in zip(cop_out["lineage_id"], cop_out["risky_permissions"], strict=False)
    ]
    skills = pd.concat([reg_out, cop_out], ignore_index=True)
    return skills, findings, files


# --------------------------------------------------------------------------- results


def write_results(dev: bool, skills: pd.DataFrame, findings: pd.DataFrame) -> None:
    """Small CSVs: overview, permissions, rules, copy origins, programs, domains."""
    out = settings.results_dir(dev)
    newest = skills[(skills["role"] == "copy") | skills["is_newest"].fillna(False).astype(bool)]

    def share(n, d):
        return round(n / d, 3) if d else None

    rows = []
    for role, g in newest.groupby("role"):
        n = len(g)
        rows.append(
            {
                "role": role,
                "skills": n,
                "with_folder_files": int(g["folder_listed"].sum()),
                "vulnerable": int(g["vulnerable"].sum()),
                "vulnerable_share": share(g["vulnerable"].sum(), n),
                "any_finding_share": share((g["finding_count"] > 0).sum(), n),
                "allowed_tools_declared_share": share(g["allowed_tools_declared"].sum(), n),
                "risky_permission_share": share(g["risky_permissions"].map(len).gt(0).sum(), n),
                "network_call_share": share(g["network_calls"].map(len).gt(0).sum(), n),
                "sensitive_path_share": share(g["sensitive_paths"].map(len).gt(0).sum(), n),
            }
        )
    pd.DataFrame(rows).to_csv(out / "security_overview.csv", index=False)

    perm = newest.explode("risky_permissions").dropna(subset=["risky_permissions"])
    perm.groupby(["role", "risky_permissions"]).size().rename("skills").reset_index().sort_values(
        ["role", "skills"], ascending=[True, False]
    ).to_csv(out / "security_permissions.csv", index=False)

    folder_role = newest[["folder_key", "role"]].drop_duplicates()
    rules = findings.merge(folder_role, on="folder_key")
    rules.groupby(["role", "tool", "rule_id", "category", "severity"]).agg(
        folders=("folder_key", "nunique")
    ).reset_index().sort_values("folders", ascending=False).groupby("role").head(25).to_csv(
        out / "security_top_rules.csv", index=False
    )

    copies = skills[skills["role"] == "copy"]
    origin_cols = [c for c in copies.columns if c.startswith("high_") and c != "high_count"]
    pd.DataFrame(
        [
            {
                "origin": c.removeprefix("high_"),
                "copies": int((copies[c] > 0).sum()),
                "findings": int(copies[c].sum()),
            }
            for c in origin_cols
        ]
    ).to_csv(out / "security_copy_origin.csv", index=False)

    for column, name in (
        ("programs", "security_programs.csv"),
        ("network_domains", "security_domains.csv"),
    ):
        e = newest.explode(column).dropna(subset=[column])
        e.groupby(["role", column]).size().rename("skills").reset_index().sort_values(
            "skills", ascending=False
        ).groupby("role").head(40).to_csv(out / name, index=False)


def summary_numbers(skills: pd.DataFrame, findings: pd.DataFrame) -> dict[str, object]:
    copies = skills[skills["role"] == "copy"]
    newest_reg = skills[
        (skills["role"] == "registry") & skills["is_newest"].fillna(False).astype(bool)
    ]
    return {
        "registry skills (newest version)": len(newest_reg),
        "registry skills vulnerable": int(newest_reg["vulnerable"].sum()),
        "copies": len(copies),
        "copies vulnerable": int(copies["vulnerable"].sum()),
        "copies with an introduced high finding": int((copies.get("high_introduced", 0) > 0).sum()),
        "copies keeping a finding the registry fixed": int(
            (copies.get("high_fixed_upstream", 0) > 0).sum()
        ),
        "findings": len(findings),
        "findings by tool": findings["tool"].value_counts().to_dict(),
        "findings by severity": findings["severity"].value_counts().to_dict(),
    }


def main() -> None:
    parser = build_arg_parser(
        "Scan skill folders for security findings and list their capabilities (stage 12)."
    )
    parser.add_argument(
        "--download-osv-db",
        action="store_true",
        help=f"download the public OSV database into {settings.OSV_DB_DIR} (network) first",
    )
    args = parser.parse_args()
    paths = output_paths(args.dev)
    if outputs_exist(list(paths.values())) and not args.force:
        print("stage 12 outputs exist; pass --force to rebuild")
        print_summary(
            "skill security (saved)",
            summary_numbers(read_parquet(paths["skills"]), read_parquet(paths["findings"])),
        )
        return
    started = time.perf_counter()
    skills, findings, files = build(args.dev, args.download_osv_db)
    write_parquet(skills, paths["skills"], sort_by=["role", "lineage_id"])
    write_parquet(findings, paths["findings"], sort_by=["folder_key", "file", "tool", "rule_id"])
    write_parquet(files, paths["files"], sort_by=["folder_key", "file"])
    write_results(args.dev, skills, findings)
    print_summary(
        "skill security",
        {**summary_numbers(skills, findings), "seconds": round(time.perf_counter() - started, 1)},
    )


if __name__ == "__main__":
    main()
