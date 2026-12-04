"""Hand Review: check, by reading the texts, the rules behind the RQ1-RQ3 results.

Each case shows two texts (a copy and a registry version, or two registry versions) the
way the code compared them (normalised, front matter apart, body lines diffed with the
pipeline's own diff; see case_view.py) and asks only the questions of its own rule.
Each rater types a name; answers are saved after every case to
results/skill_genealogy/hand_review/answers_<name>.csv. A rater never sees another
rater's answers. What the code found stays hidden until the rater turns on "Show what
the code found", except where the question is about it (the flags of a script).

Draw the sample first:  .venv/bin/python hand_review/draw_sample.py
Run from this folder:   ../.venv/bin/streamlit run app.py
"""

from __future__ import annotations

import re
import sys
from datetime import UTC, datetime
from pathlib import Path

import pandas as pd
import streamlit as st

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

sys.path.insert(0, str(HERE.parent / "src"))

import case_view  # noqa: E402
from diff_view import CSS  # noqa: E402

FOLDER = HERE.parent / "results" / "skill_genealogy" / "hand_review"
SAMPLE = FOLDER / "sample.parquet"

YES_NO_UNSURE = ["yes", "no", "unsure"]
YES_NO = ["yes", "no"]

# column -> (question, answers, help)
Q = {
    "same_skill": (
        "Is the copy the same skill as the registry version?",
        YES_NO_UNSURE,
        "Yes when it is this skill, edited or not. No when it is a different skill that "
        "shares a template or boilerplate.",
    ),
    "contains_skill": (
        "Does the copy file contain this registry skill?",
        YES_NO_UNSURE,
        "Yes when the registry skill is inside the copy, with or without other text around "
        "it. No when they only share some lines or boilerplate.",
    ),
    "names_source": (
        "Does the copy say where it came from?",
        YES_NO,
        "Yes when the text names the source registry (owner/repo), links to it, or credits "
        "it. A generic `source: community` or an author name alone is no.",
    ),
    "change_level": (
        "How much did the copier change?",
        ["none", "a little", "a lot"],
        "None: no change you can see in the body. A little: typos, formatting, rephrasing; "
        "the agent would act the same. A lot: a step, instruction, command or tool changed, "
        "so the agent would act differently.",
    ),
    "adds_command_network": (
        "Did the copy add a new command or network address?",
        YES_NO,
        "Yes when the copy has a shell command, URL or host that the registry version does "
        "not have. Changed or removed ones do not count.",
    ),
    "gains_capability": (
        "Does the script really do what the flags say?",
        YES_NO_UNSURE,
        "Yes when the script really does each flagged thing (network access, reading "
        "secrets, running commands, installing packages, deleting files). No when a flag "
        "comes from a comment, a string, a test mock or a name.",
    ),
    "holds_version": (
        "Is the version shown the closest one to the copy?",
        YES_NO_UNSURE,
        "Yes when the copy is closer to the version shown than to the versions just "
        "before and after it (the extra diffs). No when one of them is clearly closer.",
    ),
    "is_fix": (
        "Is this update a fix?",
        YES_NO_UNSURE,
        "Yes when it corrects something wrong or removes a risk: a wrong command, path or "
        "name; a broken step; `sudo` or a secret removed; `allowed-tools` narrowed.",
    ),
    "changes_behaviour": (
        "Does the update change what the agent does?",
        YES_NO_UNSURE,
        "Yes for a new or removed step, a changed instruction or `allowed-tools`, or a "
        "`description` that changes when the skill is used. No for typos, formatting, "
        "rephrasing, examples and metadata such as `version`.",
    ),
    "adds_command_network_script": (
        "Does the update add a new command, network address or script?",
        YES_NO,
        "Yes when the new text has a shell command, URL or host, or script name that the "
        "old text did not have.",
    ),
}

# case type -> (title, what the case shows, questions)
TYPES = {
    "link_near": ("RQ1 · near link", "The copy (new) against the registry version it "
                  "was linked to (old).", ["same_skill"]),
    "link_contained": ("RQ1 · contained link", "The copy (new) against the registry "
                       "version found inside it (old).", ["contains_skill"]),
    "names_source": ("RQ1 · names its source", "The copy's text. Its source registry is "
                     "named above.", ["names_source"]),
    "copy_change": ("RQ2 · copy against origin", "The registry version the copy started "
                    "from (old) against the copy today (new).",
                    ["change_level", "adds_command_network"]),
    "risky_script": ("RQ2 · risky script", "A script the copy has and its origin "
                     "registry folder does not.", ["gains_capability"]),
    "held_version": ("RQ3 · version held", "The copy (new) against the version the code "
                     "says it holds (old). The extra diffs compare it with the versions "
                     "just before and after.", ["holds_version"]),
    "registry_update": ("RQ3 · registry update", "One registry release: the version "
                        "before (old) against the release (new).",
                        ["is_fix", "changes_behaviour", "adds_command_network_script"]),
}  # fmt: skip
ANSWER_COLUMNS = list(Q)
COLUMNS = ["case_id", "case_type", *ANSWER_COLUMNS, "note", "rater", "labelled_at"]


@st.cache_data
def load_sample(mtime: float) -> pd.DataFrame:  # mtime: reload when the sample is redrawn
    df = pd.read_parquet(SAMPLE)
    for col in ["left_text", "right_text", "prev_text", "next_text", "subject", "script_path"]:
        df[col] = df[col].fillna("")
    return df


def answers_path(rater: str) -> Path:
    return FOLDER / f"answers_{rater}.csv"


def load_answers(rater: str) -> dict[str, dict]:
    path = answers_path(rater)
    if not path.exists():
        return {}
    df = pd.read_csv(path, dtype=str, keep_default_na=False)
    return {r["case_id"]: r for r in df.to_dict("records")}


def save_answers(rater: str, answers: dict[str, dict], order: list[str]) -> None:
    rows = [answers[c] for c in order if c in answers]
    tmp = answers_path(rater).with_suffix(".tmp")
    pd.DataFrame(rows, columns=COLUMNS).to_csv(tmp, index=False)
    tmp.replace(answers_path(rater))


def go_to(i: int, n: int) -> None:
    st.session_state.idx = max(0, min(i, n - 1))


def gh_file(repo: str, commit: str, path: str) -> str:
    return f"https://github.com/{repo}/blob/{commit}/{path}"


def registry_file(lineage_id: str, commit: str) -> str:
    repo, _, folder = lineage_id.partition("::")
    return gh_file(repo, commit, f"{folder}/SKILL.md" if folder else "SKILL.md")


st.set_page_config(page_title="Hand Review", page_icon="🔍", layout="wide")
st.markdown(CSS, unsafe_allow_html=True)

if not SAMPLE.exists():
    st.error("No sample yet. Draw it first: `.venv/bin/python hand_review/draw_sample.py`")
    st.stop()

sample = load_sample(SAMPLE.stat().st_mtime)
ids = sample.case_id.tolist()
n = len(ids)

with st.sidebar:
    st.title("Hand Review")
    raw = st.text_input(
        "Your name", value=st.query_params.get("rater", ""), placeholder="e.g. jayden"
    )
    rater = re.sub(r"[^a-z0-9_]", "", raw.strip().lower().replace(" ", "_"))
    if not rater:
        st.info("Type your name to start. Your answers are saved to your own file.")
        st.stop()
    st.query_params["rater"] = rater  # keeps the name after a page reload
    answers = load_answers(rater)
    st.caption(f"Saving to `{answers_path(rater).relative_to(HERE.parent)}`")
    st.progress(len(answers) / n, text=f"{len(answers)} of {n} answered")

    if "idx" not in st.session_state:
        st.session_state.idx = next((i for i, c in enumerate(ids) if c not in answers), 0)

    jump_key = f"jump_{st.session_state.idx}"  # a new widget per case, so buttons can move it

    def _jump() -> None:
        go_to(ids.index(st.session_state[jump_key].split(" ")[0]), n)

    options = [
        f"{c} {'✓' if c in answers else '·'} {TYPES[t][0]}"
        for c, t in zip(ids, sample.case_type, strict=True)
    ]
    st.selectbox("Go to case", options, index=st.session_state.idx, key=jump_key, on_change=_jump)

    st.subheader("Diff view")
    side = st.toggle("Side by side", value=True)
    whole = st.toggle("Whole file", value=False)
    context = None if whole else st.slider("Context lines", 0, 15, 3)
    show_code = st.toggle(
        "Show what the code found",
        value=False,
        help="The code's measures and what its detectors found. Answer first, then turn it "
        "on to compare, so it does not lead your answer.",
    )

    st.subheader("Answered by case type")
    done_types = sample[sample.case_id.isin(answers)].case_type.value_counts()
    for t, (title, _, _) in TYPES.items():
        total = int((sample.case_type == t).sum())
        st.caption(f"{title}: {int(done_types.get(t, 0))} of {total}")

i = st.session_state.idx
row = sample.iloc[i]
case = row.case_id
title, shows, questions = TYPES[row.case_type]
done = answers.get(case)


def _next_open(after: int) -> int | None:
    order = list(range(after + 1, n)) + list(range(after))
    return next((k for k in order if ids[k] not in answers), None)


nav = st.columns([1.2, 1, 1.6, 3])
nav[0].button("◀ Previous", on_click=go_to, args=(i - 1, n), disabled=i == 0,
              use_container_width=True)  # fmt: skip
nav[1].button("Next ▶", on_click=go_to, args=(i + 1, n), disabled=i == n - 1,
              use_container_width=True)  # fmt: skip
nxt = _next_open(i)
nav[2].button("Next unanswered", on_click=go_to, args=(nxt if nxt is not None else i, n),
              disabled=nxt is None, use_container_width=True)  # fmt: skip

st.markdown(f"### {case} · {title}")
st.caption(shows)
reg_repo = row.lineage_id.split("::")[0] if row.lineage_id else ""
links = [f"Copy: [`{row.repo}` · `{row.path}`]({gh_file(row.repo, 'HEAD', row.path)})"]
if row.case_type == "registry_update":
    links = [
        f"Registry skill: `{row.lineage_id}`",
        f"[release commit](https://github.com/{row.repo}/commit/{row.left_commit})",
        f"[old file]({registry_file(row.lineage_id, row.right_commit)})",
        f"[new file]({registry_file(row.lineage_id, row.left_commit)})",
    ]
elif row.case_type == "names_source":
    links.append(f"Source registry: **`{reg_repo}`**")
elif row.case_type == "risky_script":
    links.append(f"Script: `{row.script_path}`")
    links.append(f"Source registry skill: `{row.lineage_id}`")
else:
    links.append(f"Registry: [`{row.lineage_id}` v{int(row.right_seq)}]"
                 f"({registry_file(row.lineage_id, row.right_commit)})")  # fmt: skip
st.markdown("  \n".join(links))

case_view.render(row, side, context, show_code)

st.divider()
with st.form(f"answer_{case}", border=True):
    given = {}
    for col in questions:
        question, opts, text = Q[col]
        old = done.get(col) if done else None
        given[col] = st.radio(question, opts, index=opts.index(old) if old in opts else None,
                              horizontal=True, help=text)  # fmt: skip
    note = st.text_input("Note (one line, optional)", value=done["note"] if done else "")
    save = st.form_submit_button("Save and go to next unanswered", type="primary")

if save:
    if any(v is None for v in given.values()):
        st.warning("Answer every question first.")
    else:
        answers[case] = {
            "case_id": case,
            "case_type": row.case_type,
            **{c: "" for c in ANSWER_COLUMNS},
            **given,
            "note": note.strip(),
            "rater": rater,
            "labelled_at": datetime.now(UTC).isoformat(timespec="seconds"),
        }
        save_answers(rater, answers, ids)
        after = _next_open(i)
        if after is not None:
            go_to(after, n)
        else:
            st.balloons()
        st.rerun()

if done:
    saved = " · ".join(f"{c}: **{done[c]}**" for c in questions)
    st.caption(f"Saved ({saved}) at {done['labelled_at']}. Saving again replaces it.")
