"""Planted-copies check: make copies whose true source and start version are known,
run the real stage 5c, 7a and 10 functions on them, and score how often each stage
gets it right.

Why: hand-checking thousands of copy links is not possible. A planted copy has a
known answer by construction, so every row is checked, and accuracy is measured
per kind of edit (exact, old version, renamed, lines deleted, local lines added,
sections reordered) and for texts that are not copies (negative controls).

What it covers, and with which real code (nothing is copied or rewritten):
- stage 5c, linking (``find_copies``): full-body signatures
  (``signature_for_text``), exact links (``find_exact_links``), near and
  contained candidates on the full registry band index
  (``search_copy_candidates``, ``rank_near_candidates``,
  ``rank_contained_candidates``), line check with retry
  (``check_ranked_candidates``, ``split_checked_links``);
- family (rule 1 of stage 7a): the linked lineage's ``root_lineage``;
- stage 7a, start version (``assign_families.choose_origin_version``);
- stage 10, staleness (``measure_staleness.choose_held_version``,
  ``measure_copy``).
Not covered: stage 6 downloads (planted copies have no git history: each gets
one made-up first-commit date just after the version it copies), stages 8
(trees) and 9 (copy changes), package versions and scripts.

Read-only for the pipeline: it reads the full-run tables in
``src/data/skill_genealogy/`` and writes only to ``--out-dir``. The line check
reads planted texts from a temporary file, not the GitSkills artifacts. Before
and after the run it records the size and modified time of every file in the
pipeline folders and fails if any changed.

Run (no network; about 5-10 minutes, most of it loading the registry
signatures and building the band index):
    .venv/bin/python scripts/skill_genealogy/checks/planted_copies.py \
        --registries 100 --per-registry 2 --seed 7
Outputs in ``--out-dir`` (default ``results/skill_genealogy_validation``):
``planted_copies.csv`` (one row per edit kind) and
``planted_copies_rows.parquet`` (one row per planted text).
"""

from __future__ import annotations

import argparse
import hashlib
import math
import random
import shutil
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path

import numpy as np
import pandas as pd

REPO_ROOT = Path(__file__).resolve().parents[3]
if str(REPO_ROOT / "src") not in sys.path:
    sys.path.insert(0, str(REPO_ROOT / "src"))

from skill_genealogy import assign_families, find_copies, measure_staleness, settings  # noqa: E402
from skill_genealogy.build_registry_lineages import normalized_sha, read_texts  # noqa: E402
from skill_genealogy.file_helpers import connect_duckdb, read_parquet  # noqa: E402
from skill_genealogy.text_helpers import normalize_text, split_front_matter  # noqa: E402

DEFAULT_OUT = REPO_ROOT / "results" / "skill_genealogy_validation"
GUARDED_DIRS = (
    REPO_ROOT / "src" / "data" / "skill_genealogy",
    REPO_ROOT / "results" / "skill_genealogy",
)
# A planted copy needs enough body to edit: short texts fall under the
# shingle minimum of stage 5c and say nothing about edits.
MIN_BODY_CHARS = 1000
MIN_BODY_LINES = 15
LOCAL_WORDS = (
    "acme", "billing", "staging", "monorepo", "payments", "ledger", "orbit", "harbor",
    "invoice", "tenant", "gateway", "lambda", "pipeline", "kiosk", "warehouse", "atlas",
)  # fmt: skip


# --------------------------------------------------------------------------- edits


def git_blob_sha(text: str) -> str:
    """The git blob id of ``text`` (UTF-8): the id the dataset uses as ``file_sha``.

    >>> git_blob_sha("hello\\n")
    'ce013625030ba8dba906f756967f9e9ca394464a'
    """
    data = text.encode("utf-8")
    return hashlib.sha1(b"blob %d\0" % len(data) + data).hexdigest()


def _join(front: str, lines: list[str]) -> str:
    body = "\n".join(lines) + "\n"
    return f"---\n{front}\n---\n{body}" if front else body


def _parts(text: str) -> tuple[str, list[str]]:
    front, body = split_front_matter(normalize_text(text))
    return front, body.split("\n")


def _content_positions(lines: list[str]) -> list[int]:
    return [i for i, line in enumerate(lines) if line.strip()]


def delete_lines(text: str, share: float, rng: random.Random) -> str:
    """Drop ``share`` of the non-blank body lines, chosen at random; front matter kept.

    >>> text = "---\\nname: a\\n---\\n" + "\\n".join(f"line {i}" for i in range(10))
    >>> out = delete_lines(text, 0.3, random.Random(1))
    >>> out.startswith("---\\nname: a\\n---\\n"), len(out.strip().split("\\n")) - 3
    (True, 7)
    """
    front, lines = _parts(text)
    positions = _content_positions(lines)
    drop = set(rng.sample(positions, round(share * len(positions))))
    return _join(front, [line for i, line in enumerate(lines) if i not in drop])


def rename_skill(text: str, rng: random.Random) -> str:
    """Rename the skill: front matter ``name`` and ``description``, and the first ``#`` title.

    >>> out = rename_skill("---\\nname: pdf\\ndescription: Read PDFs\\n---\\n# PDF\\nUse it.",
    ...     random.Random(1))
    >>> "name: pdf" in out, "Read PDFs" in out, "Use it." in out
    (False, True, True)
    """
    front, lines = _parts(text)
    word = rng.choice(LOCAL_WORDS)
    new_front = []
    for line in front.split("\n") if front else []:
        if line.startswith("name:"):
            line = f"name: {word}-{line[5:].strip().strip(chr(34)).strip(chr(39))}"
        elif line.startswith("description:"):
            line = f"description: ({word} team) {line[12:].strip()}"
        new_front.append(line)
    for i, line in enumerate(lines):
        if line.startswith("# "):
            lines[i] = f"# {word.title()} {line[2:]}"
            break
    return _join("\n".join(new_front), lines)


def _local_line(rng: random.Random) -> str:
    a, b, c = rng.sample(LOCAL_WORDS, 3)
    templates = (
        f"- In the {a} repo, run `make {b}-check` before you open a pull request.",
        f"- Our {a} service reads settings from `config/{b}.yaml`; never edit `{c}.lock`.",
        f"- Ask the {a} on-call in #{b}-{c} when the {c} job fails twice.",
        f"- Use the `{a}_{b}` helper instead of calling the {c} API directly.",
        f"- Deploy {a} to {b} first, then wait for the {c} dashboard to go green.",
    )
    return rng.choice(templates)


def add_local_lines(text: str, share: float, rng: random.Random) -> str:
    """Add ``share`` (of the body's non-blank line count) local lines: half in the middle,
    half in a new ``## Project notes`` section at the end."""
    front, lines = _parts(text)
    count = max(3, round(share * len(_content_positions(lines))))
    middle = [_local_line(rng) for _ in range(count // 2)]
    end = ["", "## Project notes", ""] + [_local_line(rng) for _ in range(count - count // 2)]
    cut = len(lines) // 2
    return _join(front, lines[:cut] + middle + lines[cut:] + end)


def reorder_sections(text: str, rng: random.Random) -> str:
    """Shuffle the ``## `` sections of the body (the part before the first one stays first).

    A body with fewer than two ``## `` sections gets its paragraphs shuffled instead.
    """
    front, lines = _parts(text)
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if len(starts) >= 2:
        head = lines[: starts[0]]
        blocks = [lines[s:e] for s, e in zip(starts, starts[1:] + [len(lines)], strict=True)]
    else:
        head, blocks, current = [], [], []
        for line in lines:
            current.append(line)
            if not line.strip():
                blocks.append(current)
                current = []
        if current:
            blocks.append(current)
    order = list(range(len(blocks)))
    rng.shuffle(order)
    if order == sorted(order):
        order.reverse()
    return _join(front, head + [line for i in order for line in blocks[i]])


def drop_sections(text: str, share: float, rng: random.Random) -> str:
    """Drop whole ``## `` sections (chosen at random) until about ``share`` of the
    non-blank body lines are gone: how copiers usually cut a skill.

    >>> text = "# T\\nintro\\n## A\\na1\\na2\\n## B\\nb1\\nb2\\n## C\\nc1\\nc2"
    >>> out = drop_sections(text, 0.3, random.Random(3))
    >>> out.count("## "), out.startswith("# T")
    (2, True)
    """
    front, lines = _parts(text)
    starts = [i for i, line in enumerate(lines) if line.startswith("## ")]
    if len(starts) < 2:
        return delete_lines(text, share, rng)
    spans = list(zip(starts, starts[1:] + [len(lines)], strict=True))
    total = len(_content_positions(lines))
    rng.shuffle(spans)
    drop: set[int] = set()
    for start, end in spans:
        if len(drop) >= share * total:
            break
        size = sum(1 for i in range(start, end) if lines[i].strip())
        if len(drop) + size > (share + 0.15) * total:
            continue
        drop.update(i for i in range(start, end) if lines[i].strip())
    if not drop:
        return delete_lines(text, share, rng)
    return _join(front, [line for i, line in enumerate(lines) if i not in drop])


def reword_lines(text: str, rng: random.Random) -> str:
    """Negative control: same front matter, headings and words, but each body line's
    words shuffled. Not a copy: no line and few 5-word shingles survive."""
    front, lines = _parts(text)
    out = []
    for line in lines:
        words = line.split()
        if line.startswith("#") or len(words) < 3:
            out.append(line)
            continue
        rng.shuffle(words)
        out.append(" ".join(words))
    return _join(front, out)


def template_only(text: str, boilerplate: list[str], rng: random.Random) -> str:
    """Negative control: the skill's front matter and the most common template lines
    across GitHub owners (stage 5a), each followed by a shuffled line of this skill."""
    front, lines = _parts(text)
    filler = [line.split() for line in lines if len(line.split()) >= 3 and not line.startswith("#")]
    out = []
    for line in boilerplate:
        out.append(line)
        if filler:
            words = list(rng.choice(filler))
            rng.shuffle(words)
            out.append(" ".join(words))
    return _join(front, out)


@dataclass(frozen=True)
class Kind:
    name: str
    start: str  # "newest" or "old": which registry version the copy is made from
    expect_link: bool
    edit: Callable[[str, random.Random, list[str]], str]


KINDS: tuple[Kind, ...] = (
    Kind("exact_newest", "newest", True, lambda t, r, b: t),
    Kind("exact_old", "old", True, lambda t, r, b: t),
    Kind("renamed_old", "old", True, lambda t, r, b: rename_skill(t, r)),
    Kind("delete10_old", "old", True, lambda t, r, b: delete_lines(t, 0.10, r)),
    Kind("delete30_old", "old", True, lambda t, r, b: delete_lines(t, 0.30, r)),
    # 50% sits on the line-check bar (MIN_VERIFIED_LINE_SHARE = 0.50, kept).
    Kind("delete50_old", "old", True, lambda t, r, b: delete_lines(t, 0.50, r)),
    Kind("drop_sections30_old", "old", True, lambda t, r, b: drop_sections(t, 0.30, r)),
    Kind("add_local30_old", "old", True, lambda t, r, b: add_local_lines(t, 0.30, r)),
    Kind("reorder_old", "old", True, lambda t, r, b: reorder_sections(t, r)),
    # Below the stage 5c line rule by design: a miss here is the rule, not a bug.
    Kind("delete70_old", "old", False, lambda t, r, b: delete_lines(t, 0.70, r)),
    Kind("neg_reworded", "old", False, lambda t, r, b: reword_lines(t, r)),
    Kind("neg_template_only", "old", False, lambda t, r, b: template_only(t, b, r)),
)


# --------------------------------------------------------------------------- guard


def snapshot_files(folders: tuple[Path, ...]) -> dict[str, tuple[int, int]]:
    """``path -> (size, mtime_ns)`` of every file under ``folders``."""
    seen: dict[str, tuple[int, int]] = {}
    for folder in folders:
        if not folder.exists():
            continue
        for path in folder.rglob("*"):
            if path.is_file() and "duckdb_temp" not in path.parts:
                stat = path.stat()
                seen[str(path)] = (stat.st_size, stat.st_mtime_ns)
    return seen


def changed_files(before: dict[str, tuple[int, int]], after: dict[str, tuple[int, int]]) -> list[str]:
    return sorted(
        path for path in set(before) | set(after) if before.get(path) != after.get(path)
    )


# --------------------------------------------------------------------------- sample


def sample_lineages(
    lineages: pd.DataFrame,
    versions: pd.DataFrame,
    roots: pd.DataFrame,
    registries: int,
    per_registry: int,
    seed: int,
) -> pd.DataFrame:
    """Pick lineages to plant from: original (not re-hosted), English, not removed,
    3+ versions with increasing release dates and a long enough body.

    Registries are split into four size groups (by eligible lineage count) and
    drawn evenly from each, so large registries do not fill the sample.
    """
    original = set(roots.loc[roots["is_original"].astype(bool), "lineage_id"])
    eligible = lineages.loc[
        lineages["is_english"].astype(bool)
        & ~lineages["registry_removed"].astype(bool)
        & (lineages["version_count"] >= 3)
        & lineages["lineage_id"].isin(original)
    ]
    long_enough = versions.groupby("lineage_id")["body_chars"].min() >= MIN_BODY_CHARS
    eligible = eligible.loc[eligible["lineage_id"].map(long_enough).fillna(False).astype(bool)]
    sizes = eligible.groupby("repo")["lineage_id"].count()
    groups = pd.qcut(sizes.rank(method="first"), 4, labels=False)
    rng = np.random.default_rng(seed)
    chosen_repos: list[str] = []
    for group in range(4):
        repos = sorted(groups.index[groups == group])
        take = min(len(repos), math.ceil(registries / 4))
        chosen_repos += list(rng.choice(repos, size=take, replace=False))
    chosen_repos = chosen_repos[:registries]
    picked = []
    for repo in chosen_repos:
        ids = sorted(eligible.loc[eligible["repo"] == repo, "lineage_id"])
        picked += list(rng.choice(ids, size=min(per_registry, len(ids)), replace=False))
    return eligible.loc[eligible["lineage_id"].isin(picked)].reset_index(drop=True)


# --------------------------------------------------------------------------- plant


def plant(
    sample: pd.DataFrame,
    versions: pd.DataFrame,
    texts: dict[str, str],
    boilerplate: list[str],
    seed: int,
) -> pd.DataFrame:
    """One planted text per (lineage, kind), with its known answer.

    ``true_seq``: the version the copy was made from. ``first_commit_date``: just
    after that version's release and before the next one. ``as_of_date``: one
    day after the lineage's newest release.
    """
    rows = []
    for lineage_id in sample["lineage_id"]:
        lv = versions.loc[versions["lineage_id"] == lineage_id].sort_values("version_seq")
        seqs = lv["version_seq"].tolist()
        dates = pd.to_datetime(lv["release_date"], utc=True).tolist()
        shas = lv["normalized_sha"].tolist()
        blobs = lv["blob"].tolist()
        rng = random.Random(f"{seed}:{lineage_id}")
        # An old version: not the newest two, a later release strictly after it,
        # and a text different from the newest.
        olds = [
            i for i in range(len(seqs) - 2)
            if dates[i + 1] > dates[i] and shas[i] != shas[-1] and blobs[i] in texts
        ]  # fmt: skip
        olds = [i for i in olds if len(_content_positions(_parts(texts[blobs[i]])[1])) >= MIN_BODY_LINES]
        if not olds or blobs[-1] not in texts:
            continue
        old = rng.choice(olds)
        as_of = dates[-1] + pd.Timedelta(days=1)
        for kind in KINDS:
            i = len(seqs) - 1 if kind.start == "newest" else old
            gap = (dates[i + 1] - dates[i]) / 2 if i + 1 < len(seqs) else pd.Timedelta(days=2)
            first_commit = dates[i] + min(pd.Timedelta(days=1), gap)
            text = kind.edit(texts[blobs[i]], random.Random(f"{seed}:{lineage_id}:{kind.name}"),
                             boilerplate)  # fmt: skip
            rows.append(
                {
                    "kind": kind.name,
                    "expect_link": kind.expect_link,
                    "true_lineage": lineage_id,
                    "true_seq": int(seqs[i]),
                    "true_normalized_sha": shas[i],
                    "file_sha": git_blob_sha(text),
                    "text": text,
                    "first_commit_date": first_commit,
                    "as_of_date": max(as_of, first_commit + pd.Timedelta(days=1)),
                }
            )
    planted = pd.DataFrame(rows)
    # Two kinds can give the same text (an edit that changed nothing); keep one.
    return planted.drop_duplicates("file_sha").reset_index(drop=True)


# --------------------------------------------------------------------------- stage 5c


def run_linking(
    planted: pd.DataFrame,
    version_table: pd.DataFrame,
    registry_sigs: dict[str, object],
    work_dir: Path,
) -> pd.DataFrame:
    """Stage 5c steps 11-15 on the planted texts: one kept link per text, or none."""
    con = connect_duckdb()
    try:
        con.register("copy_texts_frame", planted.loc[:, ["file_sha"]])
        con.execute("CREATE TABLE copy_texts AS SELECT * FROM copy_texts_frame")
        exact = find_copies.find_exact_links(con, version_table)
    finally:
        con.close()
    search = planted.loc[~planted["file_sha"].isin(exact["file_sha"])]
    signed = [find_copies.signature_for_text(text, set()) for text in search["text"]]
    keep = [i for i, (_sig, size) in enumerate(signed) if size > 0]
    ids = [search["file_sha"].iloc[i] for i in keep]
    signatures = (
        np.vstack([signed[i][0] for i in keep]).astype(np.uint32)
        if keep else np.zeros((0, settings.MINHASH_NUM_PERM), dtype=np.uint32)
    )  # fmt: skip
    sizes = np.asarray([signed[i][1] for i in keep], dtype=np.int64)
    index = find_copies.build_copy_band_index(registry_sigs["signatures"])
    candidates = find_copies.search_copy_candidates((ids, signatures, sizes), index, registry_sigs)
    per_text = settings.NEAR_RETRY_CANDIDATES
    near = find_copies.rank_near_candidates(candidates, per_text)
    contained = find_copies.rank_contained_candidates(candidates, per_text)

    # The real line check reads dataset texts from a staged file built from the
    # GitSkills artifacts; here the staged file holds the planted texts.
    staged = work_dir / "planted_texts.parquet"
    planted.loc[:, ["file_sha", "text"]].rename(columns={"text": "content"}).to_parquet(staged)
    original = find_copies._stage_for_line_check
    find_copies._stage_for_line_check = lambda _con, _fuzzy, _work: staged
    try:
        checked = find_copies.check_ranked_candidates(
            None, exact, [near, contained], version_table, work_dir
        )
    finally:
        find_copies._stage_for_line_check = original
    kept, _dropped = find_copies.split_checked_links(checked)
    return kept


# --------------------------------------------------------------------------- stage 7a


def run_origin(
    linked: pd.DataFrame,
    version_table: pd.DataFrame,
    sig_ids: dict[str, int],
    all_signatures: np.ndarray,
    all_sizes: np.ndarray,
) -> pd.DataFrame:
    """Stage 7a start version (``choose_origin_version``) for each linked planted text."""
    if linked.empty:
        return linked.assign(origin_seq=pd.Series(dtype="Int64"), origin_basis=None)
    files = linked.assign(repo="planted/" + linked["kind"], path=linked["file_sha"] + "/SKILL.md")
    files = files.assign(origin_text=files["file_sha"])
    copy_sigs = [find_copies.signature_for_text(t, set()) for t in files["text"]]
    copy_book = assign_families.signature_book(
        files["file_sha"].tolist(),
        np.vstack([s for s, _n in copy_sigs]).astype(np.uint32),
        np.asarray([n for _s, n in copy_sigs]),
    )
    lineage_versions = version_table.loc[version_table["lineage_id"].isin(files["lineage_id"])]
    vids = [v for v in lineage_versions["version_id"] if v in sig_ids]
    rows = [sig_ids[v] for v in vids]
    registry_book = assign_families.signature_book(
        vids, all_signatures[rows].astype(np.uint32), all_sizes[rows]
    )
    origin = assign_families.choose_origin_version(
        files.loc[:, ["repo", "path", "link", "lineage_id", "version_seq",
                      "first_commit_date", "origin_text"]].reset_index(drop=True),
        lineage_versions,
        {"copy": copy_book, "registry": registry_book},
    )  # fmt: skip
    return pd.concat(
        [files.reset_index(drop=True), origin[["origin_seq", "origin_basis",
                                               "copied_before_release"]]], axis=1)  # fmt: skip


# --------------------------------------------------------------------------- stage 10


def independent_behind(held_seq: int, as_of: pd.Timestamp, versions: list[dict]) -> int:
    """Versions after ``held_seq`` released on or before ``as_of``: a plain count,
    written apart from ``count_versions_behind`` to check it."""
    return sum(1 for v in versions if v["version_seq"] > held_seq and v["release_date"] <= as_of)


def run_staleness(
    linked: pd.DataFrame, lineage_versions: pd.DataFrame, texts: dict[str, str]
) -> pd.DataFrame:
    """Stage 10 held version, versions behind and state for each linked planted text."""
    index = measure_staleness.index_lineage_versions(
        lineage_versions.loc[lineage_versions["lineage_id"].isin(linked["lineage_id"])]
    )
    out = []
    for row in linked.itertuples(index=False):
        versions = index.get(str(row.lineage_id), [])
        copy = {
            "current_blob": row.file_sha,
            "current_date": row.first_commit_date,
            "as_of_date": row.as_of_date,
        }
        lookup = {row.file_sha: row.text, **{v["blob"]: texts[v["blob"]]
                                             for v in versions if v["blob"] in texts}}  # fmt: skip
        held_seq, basis, similarity = measure_staleness.choose_held_version(copy, versions, lookup)
        measured = measure_staleness.measure_copy(
            {**copy, "held_seq": held_seq, "held_basis": basis, "removed": False,
             "registry_removed": False, "removed_at": None, "package_basis": None,
             "lineage_id": row.lineage_id},
            versions, {}, [], {}, settings.STALE_AFTER_DAYS,
        )  # fmt: skip
        held_sha = next(
            (v["normalized_sha"] for v in versions if v["version_seq"] == held_seq), None
        )
        true_behind = independent_behind(row.true_seq, row.as_of_date, versions)
        newest = versions[-1]["release_date"] if versions else None
        true_release = next(
            (v["release_date"] for v in versions if v["version_seq"] == row.true_seq), None
        )
        lag = (newest - true_release).days if newest is not None and true_release is not None else None
        if true_behind == 0:
            true_state = "up_to_date"
        else:
            true_state = "stale" if lag is not None and lag > settings.STALE_AFTER_DAYS else "behind"
        out.append(
            {
                "file_sha": row.file_sha,
                "held_seq": held_seq,
                "held_basis": basis,
                "held_similarity": similarity,
                "held_text_correct": held_sha == row.true_normalized_sha,
                "versions_behind": measured["skill_md_versions_behind"],
                "expected_behind": true_behind,
                "behind_consistent": (
                    held_seq is not None
                    and measured["skill_md_versions_behind"]
                    == independent_behind(held_seq, row.as_of_date, versions)
                ),
                "copy_state": measured["copy_state"],
                "expected_state": true_state,
            }
        )
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- score


def wilson(successes: int, total: int, z: float = 1.96) -> tuple[float, float]:
    """95% Wilson interval of a share.

    >>> [round(x, 3) for x in wilson(0, 150)]
    [0.0, 0.025]
    """
    if total == 0:
        return (float("nan"), float("nan"))
    p = successes / total
    centre = (p + z * z / (2 * total)) / (1 + z * z / total)
    half = z * math.sqrt(p * (1 - p) / total + z * z / (4 * total * total)) / (1 + z * z / total)
    return (max(0.0, centre - half), min(1.0, centre + half))


def score(rows: pd.DataFrame) -> pd.DataFrame:
    """One row per kind: link, family, start version and staleness accuracy."""
    out = []
    for kind in KINDS:
        part = rows.loc[rows["kind"] == kind.name]
        n = len(part)
        linked = part["linked"]
        row: dict[str, object] = {"kind": kind.name, "expect_link": kind.expect_link, "planted": n,
                                  "linked": int(linked.sum())}  # fmt: skip
        if kind.expect_link:
            good = int(part["family_correct"].sum())
            low, high = wilson(good, n)
            on = part.loc[part["family_correct"]]
            row.update(
                {
                    "link_correct": good,
                    "link_correct_share": round(good / n, 4) if n else None,
                    "link_ci_low": round(low, 4),
                    "link_ci_high": round(high, 4),
                    "same_lineage": int(part["same_lineage"].sum()),
                    "same_text_other_family": int((part["link_outcome"] == "same_text_other_family").sum()),
                    "other_family": int((part["link_outcome"] == "other_family").sum()),
                    "start_version_correct": int(on["origin_correct"].sum()),
                    "start_version_share": round(on["origin_correct"].mean(), 4) if len(on) else None,
                    "held_version_correct": int(on["held_text_correct"].sum()),
                    "versions_behind_correct": int((on["versions_behind"] == on["expected_behind"]).sum()),
                    "behind_count_consistent": int(on["behind_consistent"].sum()),
                    "state_correct": int((on["copy_state"] == on["expected_state"]).sum()),
                    "mean_abs_behind_error": round(
                        (on["versions_behind"] - on["expected_behind"]).abs().mean(), 3
                    ) if len(on) else None,
                }
            )  # fmt: skip
        else:
            low, high = wilson(int(linked.sum()), n)
            row.update(
                {
                    "false_link_share": round(linked.mean(), 4) if n else None,
                    "link_ci_low": round(low, 4),
                    "link_ci_high": round(high, 4),
                }
            )
        out.append(row)
    return pd.DataFrame(out)


# --------------------------------------------------------------------------- main


def run(registries: int, per_registry: int, seed: int, out_dir: Path) -> pd.DataFrame:
    started = time.perf_counter()
    data = settings.data_dir(False)
    before = snapshot_files(GUARDED_DIRS)
    work_dir = Path(tempfile.mkdtemp(prefix="planted_copies_"))
    try:
        print("reading lineages, versions and roots", flush=True)
        lineages = read_parquet(data / "lineages.parquet")
        lineage_versions = read_parquet(data / "lineage_versions.parquet")
        lineage_versions["release_date"] = pd.to_datetime(lineage_versions["release_date"], utc=True)
        roots = read_parquet(data / "lineage_roots.parquet")
        boilerplate = (
            read_parquet(data / "boilerplate_lines.parquet")
            .sort_values("owners", ascending=False)["line"].head(20).tolist()
        )  # fmt: skip
        sample = sample_lineages(lineages, lineage_versions, roots, registries, per_registry, seed)
        print(f"sample: {len(sample)} lineages from {sample['repo'].nunique()} registries", flush=True)

        sample_versions = lineage_versions.loc[lineage_versions["lineage_id"].isin(sample["lineage_id"])]
        texts = read_texts(find_copies._texts_path(), sorted(set(sample_versions["blob"])))
        planted = plant(sample, lineage_versions, texts, boilerplate, seed)
        print(f"planted texts: {len(planted)}", flush=True)

        print("loading full registry signatures", flush=True)
        version_table = find_copies.version_table(lineage_versions, lineages)
        sig_ids, sigs, sizes = find_copies.load_signatures(find_copies.full_registry_signatures_path(False))
        registry_sigs = find_copies.registry_signature_table(version_table, sig_ids, sigs, sizes)
        sig_row = {v: i for i, v in enumerate(sig_ids)}

        print("stage 5c: linking", flush=True)
        kept = run_linking(planted, version_table, registry_sigs, work_dir)
        del registry_sigs
        links = kept.loc[:, ["file_sha", "lineage_id", "version_seq", "link",
                             "similarity_verified"]]  # fmt: skip
        rows = planted.merge(links, on="file_sha", how="left")
        rows["linked"] = rows["lineage_id"].notna()
        root_of = roots.set_index("lineage_id")["root_lineage"]
        rows["same_lineage"] = rows["lineage_id"] == rows["true_lineage"]
        rows["family_correct"] = rows["linked"] & (
            rows["lineage_id"].map(root_of).fillna(rows["lineage_id"])
            == rows["true_lineage"].map(root_of).fillna(rows["true_lineage"])
        )

        # A wrong family whose linked version has the planted text's exact text is a
        # duplicate skill kept as two families (e.g. two folders of one registry).
        sha_by_key = lineage_versions.set_index(["lineage_id", "version_seq"])["normalized_sha"]
        linked_sha = [
            sha_by_key.get((lid, int(seq))) if isinstance(lid, str) else None
            for lid, seq in zip(rows["lineage_id"], rows["version_seq"].fillna(-1), strict=True)
        ]
        same_text = pd.Series(
            [a is not None and a == b for a, b in zip(linked_sha, rows["true_normalized_sha"],
                                                      strict=True)], index=rows.index)  # fmt: skip
        rows["link_outcome"] = np.select(
            [~rows["linked"], rows["family_correct"], same_text],
            ["missed", "correct_family", "same_text_other_family"],
            default="other_family",
        )

        print("stage 7a: start version", flush=True)
        linked = rows.loc[rows["linked"]].copy()
        linked["version_seq"] = linked["version_seq"].astype("int64")
        origin = run_origin(linked, version_table, sig_row, sigs, sizes)
        del sigs
        sha_of = lineage_versions.set_index(["lineage_id", "version_seq"])["normalized_sha"]
        origin_sha = [
            sha_of.get((lid, int(seq))) if pd.notna(seq) else None
            for lid, seq in zip(origin["lineage_id"], origin["origin_seq"], strict=True)
        ]
        origin["origin_correct"] = [
            sha is not None and sha == true
            for sha, true in zip(origin_sha, origin["true_normalized_sha"], strict=True)
        ]
        rows = rows.merge(
            origin.loc[:, ["file_sha", "origin_seq", "origin_basis", "origin_correct"]],
            on="file_sha", how="left",
        )  # fmt: skip

        print("stage 10: staleness", flush=True)
        linked_versions = lineage_versions.loc[lineage_versions["lineage_id"].isin(linked["lineage_id"])]
        extra = sorted(set(linked_versions["blob"]) - set(texts))
        texts.update(read_texts(find_copies._texts_path(), extra))
        stale = run_staleness(linked, lineage_versions, texts)
        rows = rows.merge(stale, on="file_sha", how="left")
        for column in ("origin_correct", "held_text_correct", "behind_consistent"):
            rows[column] = rows[column].fillna(False).astype(bool)

        summary = score(rows)
        out_dir.mkdir(parents=True, exist_ok=True)
        summary.to_csv(out_dir / "planted_copies.csv", index=False)
        rows.drop(columns=["text"]).to_parquet(out_dir / "planted_copies_rows.parquet", index=False)
    finally:
        shutil.rmtree(work_dir, ignore_errors=True)
    changed = changed_files(before, snapshot_files(GUARDED_DIRS))
    if changed:
        raise RuntimeError(f"pipeline files changed during the check: {changed[:10]}")
    print(f"pipeline folders unchanged ({len(before)} files checked)", flush=True)
    print(summary.to_string(index=False), flush=True)
    print(f"done in {time.perf_counter() - started:.0f}s; wrote {out_dir}", flush=True)
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--registries", type=int, default=100)
    parser.add_argument("--per-registry", type=int, default=2)
    parser.add_argument("--seed", type=int, default=7)
    parser.add_argument("--out-dir", type=Path, default=DEFAULT_OUT)
    args = parser.parse_args()
    run(args.registries, args.per_registry, args.seed, args.out_dir)


if __name__ == "__main__":
    main()
