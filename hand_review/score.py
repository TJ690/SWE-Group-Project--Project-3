"""Score the hand review: each rater's answers against the code's rules, and raters against
each other.

For every case type, stratum and question it counts how often the rater's answer matches
what the code decided (``rule_*`` columns of the sample). ``unsure`` answers are left out
of the agreement. With two or more raters it also gives Cohen's kappa for each question.

What "the code says yes" means for each question:

- ``same_skill``, ``contains_skill``, ``gains_capability``, ``holds_version``: always
  yes, since every case is one the code linked, flagged or chose.
- ``names_source``: ``rule_names_source`` (the text holds the registry's ``owner/repo``).
- ``change_level``: the code's state is ``substantive``, against the answer ``a lot``.
- ``adds_command_network``: a command or network reference was found added.
- ``is_fix``: ``rule_targeted_fix`` (fix words in the subject, under 20 skills touched).
- ``changes_behaviour``: the code's state is ``substantive``.
- ``adds_command_network_script``: a command, network reference or script name added.

Writes results/skill_genealogy/hand_review/scores.csv (and kappa.csv with two raters).

Run: ``.venv/bin/python hand_review/score.py``
"""

from __future__ import annotations

from collections.abc import Callable
from itertools import combinations
from pathlib import Path

import pandas as pd

ROOT = Path(__file__).resolve().parents[1]
FOLDER = ROOT / "results" / "skill_genealogy" / "hand_review"
TEXT_COLUMNS = ["left_text", "right_text", "prev_text", "next_text"]


def _added(*columns: str) -> Callable[[pd.Series], bool]:
    return lambda r: any(r[c] is not None and len(r[c]) > 0 for c in columns)


def _always(_r: pd.Series) -> bool:
    return True


# question -> (case type, the code's yes, the answer that means yes)
CHECKS: list[tuple[str, str, Callable[[pd.Series], bool], str]] = [
    ("link_near", "same_skill", _always, "yes"),
    ("link_contained", "contains_skill", _always, "yes"),
    ("names_source", "names_source", lambda r: bool(r.rule_names_source), "yes"),
    ("copy_change", "change_level", lambda r: r.rule_state == "substantive", "a lot"),
    ("copy_change", "adds_command_network",
     _added("rule_commands_added", "rule_network_refs_added"), "yes"),
    ("risky_script", "gains_capability", _always, "yes"),
    ("held_version", "holds_version", _always, "yes"),
    ("registry_update", "is_fix", lambda r: bool(r.rule_targeted_fix), "yes"),
    ("registry_update", "changes_behaviour", lambda r: r.rule_state == "substantive", "yes"),
    ("registry_update", "adds_command_network_script",
     _added("rule_commands_added", "rule_network_refs_added",
            "rule_scripts_mentioned_added"), "yes"),
]  # fmt: skip


def load() -> tuple[pd.DataFrame, dict[str, pd.DataFrame]]:
    sample = pd.read_parquet(FOLDER / "sample.parquet").drop(columns=TEXT_COLUMNS)
    raters = {}
    for path in sorted(FOLDER.glob("answers_*.csv")):
        answers = pd.read_csv(path, dtype=str, keep_default_na=False)
        raters[path.stem.removeprefix("answers_")] = answers.drop(columns="case_type")
    return sample, raters


def score_rater(sample: pd.DataFrame, answers: pd.DataFrame, rater: str) -> pd.DataFrame:
    cases = sample.merge(answers, on="case_id")
    rows = []
    for case_type, question, code_yes, yes in CHECKS:
        for stratum, group in cases[cases.case_type == case_type].groupby("stratum"):
            code = group.apply(code_yes, axis=1)
            given = group[question]
            sure = given != "unsure"
            agree = (code == (given == yes))[sure]
            rows.append({
                "rater": rater, "case_type": case_type, "stratum": stratum,
                "question": question, "cases": len(group),
                "code_yes": int(code.sum()), "rater_yes": int((given == yes).sum()),
                "rater_unsure": int((~sure).sum()),
                "agree": int(agree.sum()), "compared": int(sure.sum()),
                "agree_pct": round(100 * agree.mean(), 1) if sure.any() else None,
            })  # fmt: skip
    return pd.DataFrame(rows)


def cohen_kappa(a: pd.Series, b: pd.Series) -> float | None:
    """Cohen's kappa of two raters' answers on the same cases (``unsure`` is a category)."""
    if len(a) == 0:
        return None
    observed = (a.to_numpy() == b.to_numpy()).mean()
    labels = set(a) | set(b)
    expected = sum((a == lab).mean() * (b == lab).mean() for lab in labels)
    return 1.0 if expected == 1 else round((observed - expected) / (1 - expected), 3)


def kappa_table(sample: pd.DataFrame, raters: dict[str, pd.DataFrame]) -> pd.DataFrame:
    rows = []
    for (name_a, a), (name_b, b) in combinations(raters.items(), 2):
        both = a.merge(b, on="case_id", suffixes=("_a", "_b")).merge(
            sample[["case_id", "case_type"]], on="case_id")  # fmt: skip
        for case_type, question, _code, _yes in CHECKS:
            pair = both[both.case_type == case_type]
            rows.append({
                "raters": f"{name_a}+{name_b}", "case_type": case_type, "question": question,
                "cases": len(pair),
                "same_answer": int((pair[f"{question}_a"] == pair[f"{question}_b"]).sum()),
                "kappa": cohen_kappa(pair[f"{question}_a"], pair[f"{question}_b"]),
            })  # fmt: skip
    return pd.DataFrame(rows)


def main() -> None:
    sample, raters = load()
    if not raters:
        print(f"No answers_*.csv in {FOLDER}")
        return
    scores = pd.concat([score_rater(sample, a, r) for r, a in raters.items()])
    scores.to_csv(FOLDER / "scores.csv", index=False)
    pd.set_option("display.width", 200)
    print(scores.drop(columns="agree_pct").to_string(index=False))
    print(f"\nWrote {(FOLDER / 'scores.csv').relative_to(ROOT)}")
    if len(raters) > 1:
        kappa = kappa_table(sample, raters)
        kappa.to_csv(FOLDER / "kappa.csv", index=False)
        print("\n" + kappa.to_string(index=False))
        print(f"\nWrote {(FOLDER / 'kappa.csv').relative_to(ROOT)}")


if __name__ == "__main__":
    main()
