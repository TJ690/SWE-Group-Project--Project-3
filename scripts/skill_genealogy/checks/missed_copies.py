"""Missed copies check: how many unlinked texts are still copies of a registry skill.

Draws a random sample of English texts that stage 7a left without a source
(``no_source`` and ``copier_seen``, registry-only texts left out), looks each
one up among every registry version on full-body MinHash signatures with a
looser search than stage 5c (32 bands of 4 values, best estimated Jaccard at
least 0.5), and applies stage 5c's own line rule to the best candidate (share
of the registry version's body lines kept at least ``MIN_VERIFIED_LINE_SHARE``).
A text that passes is a copy stage 5c should have linked. Read-only: writes
only ``--out``.

Before the full-body rerun (stripped signatures, no retry) 1.6% of a 30,000
sample passed. The target after it is below 0.2%.

Run (no network, about 2 minutes):
    python scripts/skill_genealogy/checks/missed_copies.py --sample 30000 --seed 11
"""

from __future__ import annotations

import argparse
import math
import time
from pathlib import Path

import numpy as np
import pandas as pd

BANDS, ROWS = 32, 4
MIN_JACCARD = 0.5
MAX_PER_BAND = 2000
MIX = np.array(
    [0x9E3779B97F4A7C15, 0xC2B2AE3D27D4EB4F, 0x165667B19E3779F9, 0xD6E8FEB86659FD93],
    dtype=np.uint64,
)


def band_keys(sig: np.ndarray) -> np.ndarray:
    """One uint64 key per (row, band): the band's 4 values mixed. Shape ``[n, BANDS]``."""
    values = sig.astype(np.uint64).reshape(len(sig), BANDS, ROWS)
    with np.errstate(over="ignore"):
        return np.bitwise_xor.reduce(values * MIX, axis=2)


def best_candidates(
    q_ids: list[str], q_sig: np.ndarray, r_ids: np.ndarray, r_sig: np.ndarray
) -> pd.DataFrame:
    """For each query text, the registry version with the highest estimated Jaccard (>= 0.5)."""
    r_keys = band_keys(r_sig)
    order = np.argsort(r_keys, axis=0, kind="stable")
    sorted_keys = np.take_along_axis(r_keys, order, axis=0)
    del r_keys
    q_keys = band_keys(q_sig)
    found = []
    for qi in range(len(q_ids)):
        cands = []
        for band in range(BANDS):
            col = sorted_keys[:, band]
            lo = np.searchsorted(col, q_keys[qi, band], "left")
            hi = np.searchsorted(col, q_keys[qi, band], "right")
            if hi > lo:
                cands.append(order[lo : min(hi, lo + MAX_PER_BAND), band])
        if not cands:
            continue
        rows = np.unique(np.concatenate(cands))
        est = (r_sig[rows] == q_sig[qi]).mean(axis=1)
        best = int(np.argmax(est))
        if est[best] >= MIN_JACCARD:
            found.append((q_ids[qi], r_ids[rows[best]], float(est[best])))
    return pd.DataFrame(found, columns=["file_sha", "version_id", "full_jaccard"])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--sample", type=int, default=30_000)
    parser.add_argument("--seed", type=int, default=11)
    parser.add_argument("--out", type=Path, default=Path("logs/missed_copies.parquet"))
    args = parser.parse_args()

    import duckdb

    from skill_genealogy import settings
    from skill_genealogy.build_registry_lineages import read_texts
    from skill_genealogy.compare_texts import share_of_registry_lines_kept
    from skill_genealogy.find_copies import (
        _load_one,
        _signature_files,
        _texts_path,
        full_dataset_signatures_dir,
        full_registry_signatures_path,
        load_signatures,
    )

    started = time.time()

    def log(*parts: object) -> None:
        print(f"[{time.time() - started:6.0f}s]", *parts, flush=True)

    data = settings.data_dir(False)
    fam = pd.read_parquet(
        data / "families.parquet", columns=["file_sha", "family_kind", "registry_self"]
    )
    # independent and singleton are the kinds before the full-body rerun;
    # together they are no_source.
    kinds = ["no_source", "copier_seen", "independent", "singleton"]
    unlinked = fam.loc[fam["family_kind"].isin(kinds) & ~fam["registry_self"]]
    log("unlinked texts", len(unlinked), unlinked["family_kind"].value_counts().to_dict())
    sample = unlinked.sample(min(args.sample, len(unlinked)), random_state=args.seed)
    sample = sample.reset_index(drop=True)
    del fam

    wanted = pd.Index(sample["file_sha"])
    q_ids: list[str] = []
    blocks = []
    for path in _signature_files(full_dataset_signatures_dir()):
        ids, sigs, _sizes = _load_one(path)
        keep = np.flatnonzero(pd.Index(ids).isin(wanted))
        q_ids.extend(ids[i] for i in keep)
        blocks.append(sigs[keep].astype(np.uint32))
    q_sig = np.vstack(blocks)
    log("sample", len(sample), "with a signature", len(q_ids))

    versions = pd.read_parquet(
        data / "lineage_versions.parquet", columns=["lineage_id", "version_seq", "blob"]
    )
    versions["version_id"] = versions["lineage_id"] + "#" + versions["version_seq"].astype(str)
    r_ids, r_sig, _ = load_signatures(full_registry_signatures_path(False))
    r_ids = np.asarray(r_ids, dtype=object)
    log("registry versions", len(r_ids))
    cand = best_candidates(q_ids, q_sig, r_ids, r_sig.astype(np.uint32))
    log("candidates with full-body Jaccard >= 0.5:", len(cand))

    cand = cand.merge(versions, on="version_id", how="left")
    reg_text = read_texts(_texts_path(), sorted(set(cand["blob"].dropna())))
    con = duckdb.connect()
    con.execute("SET memory_limit='4GB'")
    con.execute("SET threads=4")
    con.register("wanted", cand[["file_sha"]].drop_duplicates())
    copy_text = dict(
        con.execute(
            f"SELECT file_sha, any_value(content) FROM read_parquet('{settings.ARTIFACTS_GLOB}') "
            "SEMI JOIN wanted USING (file_sha) GROUP BY 1"
        ).fetchall()
    )
    files = con.execute(
        f"SELECT file_sha, count(*) files, count(DISTINCT repo_full_name) repos "
        f"FROM read_parquet('{settings.ARTIFACTS_GLOB}') SEMI JOIN wanted USING (file_sha) "
        "GROUP BY 1"
    ).df()
    con.close()
    cand["line_share"] = [
        share_of_registry_lines_kept(reg_text.get(b, ""), copy_text.get(f, ""))
        for f, b in zip(cand["file_sha"], cand["blob"], strict=True)
    ]
    cand = cand.merge(sample, on="file_sha").merge(files, on="file_sha", how="left")
    cand["passes"] = cand["line_share"] >= settings.MIN_VERIFIED_LINE_SHARE
    args.out.parent.mkdir(parents=True, exist_ok=True)
    cand.to_parquet(args.out)

    passed = cand.loc[cand["passes"]]
    n, k = len(sample), len(passed)
    rate = k / n
    half = 1.96 * math.sqrt(rate * (1 - rate) / n)
    interval = f"95% CI {rate - half:.3%}-{rate + half:.3%}"
    log(f"passing the line check: {k} of {n} = {rate:.3%} ({interval})")
    log(f"projected over {len(unlinked)} unlinked texts: about {rate * len(unlinked):,.0f}")
    log("by family kind:", passed["family_kind"].value_counts().to_dict())
    log(
        "median line share of passing:",
        round(float(passed["line_share"].median()), 3) if k else None,
    )
    log("top linked lineages:", passed["lineage_id"].value_counts().head(5).to_dict())
    log("wrote", args.out)


if __name__ == "__main__":
    main()
