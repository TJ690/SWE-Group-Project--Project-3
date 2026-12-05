"""Write the report table of the hand review: how often a person's answer matches the code.

The hand review (``hand_review/``) shows 150 cases, each with the texts the code compared,
and asks the question behind one rule. This script scores each rater's answers against
the code's decisions with ``hand_review/score.py`` and writes one row per rule, stratum
and question, in plain words. ``unsure`` answers are left out of the agreement.

For links, risky scripts and the version held, every case is one the code linked,
flagged or chose, so the agreement is the rule's precision. For the other rules both of
the code's answers have a stratum, so the two rows show precision and misses.

A second table, ``s6_9_hand_review_summary.csv``, adds the strata of each rule and question
into the rows of the final report's rule review table (agree, disagree and unsure counts).

Read-only. Writes ``results/skill_genealogy/report_tables/s6_9_hand_review.csv`` and
``s6_9_hand_review_summary.csv``.

Run: ``.venv/bin/python scripts/skill_genealogy/analysis/27_hand_review.py``
"""

from __future__ import annotations

import importlib.util
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "results" / "skill_genealogy" / "report_tables" / "s6_9_hand_review.csv"
SUMMARY_OUT = OUT.with_name("s6_9_hand_review_summary.csv")


def _load_score():
    spec = importlib.util.spec_from_file_location("score", ROOT / "hand_review" / "score.py")
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


# case type -> (research question, rule in the code, result it checks)
RULES = {
    "link_near": ("RQ1", "near link: MinHash Jaccard >= 0.80", "16.7% of copies are near links"),
    "link_contained": ("RQ1", "contained link: containment >= 0.80",
                       "2.6% are contained links"),
    "names_source": ("RQ1", "text holds the registry's owner/repo", "2.5% name their source"),
    "copy_change": ("RQ2", "5% of body lines; command and network patterns",
                    "4.9% cosmetic, 7.6% substantive; 2.0% add a command, 1.2% a network "
                    "reference"),
    "risky_script": ("RQ2", "regex risk flags on a script",
                     "5,554 copies gained a risky capability"),
    "held_version": ("RQ3", "closest earlier version by Jaccard", "stale and behind copies"),
    "registry_update": ("RQ3", "fix words in the commit subject; 5% rule; patterns",
                        "15.2% missed a targeted fix; 39.1% of updates substantive; 37.3% "
                        "missed a command, network reference or script"),
}  # fmt: skip

STRATA = {
    "edge": "500 lowest scores",
    "random": "rest",
    "rule_yes": "code says yes",
    "rule_no": "code says no",
    "cosmetic": "code says cosmetic",
    "substantive": "code says substantive",
    "adds_command_or_network": "code finds a command or network reference added",
    "added": "all",
    "similar_before_date": "all",
    "rule_targeted_fix": "code says targeted fix",
    "rule_no_fix": "code says not a fix",
}

QUESTIONS = {
    "same_skill": "Is the copy the same skill?",
    "contains_skill": "Does the copy contain the registry skill?",
    "names_source": "Does the copy say where it came from?",
    "change_level": "Did the copier change a lot? (code: substantive)",
    "adds_command_network": "Did the copy add a command or network address?",
    "gains_capability": "Does the script do what the flags say?",
    "holds_version": "Is the version held the closest one?",
    "is_fix": "Is the update a fix?",
    "changes_behaviour": "Does the update change what the agent does? (code: substantive)",
    "adds_command_network_script": "Does the update add a command, network address or script?",
}


def hand_review_table() -> pd.DataFrame:
    score = _load_score()
    sample, raters = score.load()
    scores = pd.concat([score.score_rater(sample, a, r) for r, a in raters.items()])
    rows = []
    for r in scores.itertuples():
        rq, rule, result = RULES[r.case_type]
        rows.append({
            "rq": rq, "rule": rule, "result_checked": result,
            "cases": STRATA[r.stratum], "question": QUESTIONS[r.question], "rater": r.rater,
            "n": r.cases, "unsure": r.rater_unsure,
            "agree": f"{r.agree}/{r.compared}", "agree_pct": r.agree_pct,
        })  # fmt: skip
    return pd.DataFrame(rows)


# Rows of the final report table: (label, case type, question, strata or None for all).
SUMMARY_ROWS = [
    ("Near link, close to the 0.80 cutoff", "link_near", "same_skill", ["edge"]),
    ("Near link, away from the cutoff", "link_near", "same_skill", ["random"]),
    ("Contained link", "link_contained", "contains_skill", None),
    ("Names its source, code says yes", "names_source", "names_source", ["rule_yes"]),
    ("Names its source, code says no", "names_source", "names_source", ["rule_no"]),
    ("Copy change, 5% rule", "copy_change", "change_level", None),
    ("Copy change, command or network added", "copy_change", "adds_command_network", None),
    ("Risk flags on a script", "risky_script", "gains_capability", None),
    ("Version held is the closest earlier one", "held_version", "holds_version", None),
    ("Registry update, fix rule", "registry_update", "is_fix", None),
    ("Registry update, 5% rule", "registry_update", "changes_behaviour", None),
    ("Registry update, command, network or script added", "registry_update",
     "adds_command_network_script", None),
]  # fmt: skip


def summary_table() -> pd.DataFrame:
    """One row per rule and question, strata added up: cases, agree, disagree, unsure."""
    score = _load_score()
    sample, raters = score.load()
    scores = pd.concat([score.score_rater(sample, a, r) for r, a in raters.items()])
    rows = []
    for label, case_type, question, strata in SUMMARY_ROWS:
        part = scores[(scores.case_type == case_type) & (scores.question == question)]
        if strata is not None:
            part = part[part.stratum.isin(strata)]
        rows.append({
            "rule": label, "cases": int(part.cases.sum()), "agree": int(part.agree.sum()),
            "disagree": int(part.compared.sum() - part.agree.sum()),
            "unsure": int(part.rater_unsure.sum()),
        })  # fmt: skip
    return pd.DataFrame(rows)


def main() -> None:
    table = hand_review_table()
    OUT.parent.mkdir(parents=True, exist_ok=True)
    table.to_csv(OUT, index=False)
    pd.set_option("display.width", 220)
    print(table.drop(columns=["rule", "result_checked"]).to_string(index=False))
    print(f"\nWrote {OUT.relative_to(ROOT)}")
    summary = summary_table()
    summary.to_csv(SUMMARY_OUT, index=False)
    print(summary.to_string(index=False))
    print(f"\nWrote {SUMMARY_OUT.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
