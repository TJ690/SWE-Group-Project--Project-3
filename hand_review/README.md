# Hand Review

A Streamlit app for checking by hand the rules behind the RQ1–RQ3 results in the [Sprint 3 report](../report/sprint3_report.md). The code labels thousands of copies and registry updates with fixed rules: similarity cut-offs, regex patterns and a 5% line rule. The hand review shows a person a small sample of those cases and asks whether each rule gave the right answer.

## What is checked

| Case type | Rule in the code | Cases | Question |
|---|---|---:|---|
| `link_near` | Jaccard ≥ 0.80 | 20 | Is the copy the same skill? |
| `link_contained` | Containment ≥ 0.80 | 20 | Does the copy contain the registry skill? |
| `names_source` | Text holds the registry's `owner/repo` | 20 | Does the copy say where it came from? |
| `copy_change` | 5% line rule; command and network patterns | 30 | How much changed? Was a command or network address added? |
| `risky_script` | Regex risk flags | 15 | Does the script do what the flags say? |
| `held_version` | Closest earlier version | 15 | Is the version shown the closest? |
| `registry_update` | Fix words in the subject; 5% rule; patterns | 30 | Is it a fix? Does it change what the agent does? Does it add a command, network address or script? |

## How the cases are chosen

Each case type is split into strata, and each stratum is drawn with a fixed seed:

- **Edge and rest**: for links, the cases with scores closest to 0.80 are kept apart from the rest, so the cut-off itself is tested.
- **Both answers of the rule**: for source names, copy changes and fixes, the sample holds cases where the code said yes and cases where it said no. This shows both wrong yeses and missed cases.
- **One stratum only**: risky scripts and held versions are all cases the code flagged or chose, so their score is the rule's precision.

## How a case is shown

Each case shows the two texts in the same form the code compared them: normalised, with the front matter kept apart and the body lines diffed. You can view the diff side by side or as one column, and as the whole file or only the changed lines with some context. Links open the copy and the registry file on GitHub.

The **Show what the code found** switch shows the code's scores and what its detectors found. It is off by default. For risky scripts the flags are always shown, because the question is about them.

## How to label

1. Type your name. Your answers are saved after every case to `results/skill_genealogy/hand_review/answers_<name>.csv`, and you can stop and come back later.
2. Read the texts and answer every question. Hover over **?** to see the guidance for that question.
3. Answer first, then turn on **Show what the code found** if you want to compare. Do not change an answer just because the code disagrees.
4. Use **unsure** only when the texts do not let you decide. Unsure answers are left out of the scores.
5. Add a one-line note when a case is odd, for example when only the front matter changed.

Guidance for the hardest questions:

- **Names its source**: yes when the text names the registry (`owner/repo`), links to it, or credits it. A plain `source: community` or an author name alone is no.
- **How much changed**: *a little* means typos, formatting or rephrasing, so the agent would act the same. *A lot* means a step, instruction, command or tool changed.
- **Is it a fix**: yes when it corrects something wrong or removes a risk, for example a wrong command or path, a broken step, a removed secret or a narrower `allowed-tools`.
- **Adds a command or network address**: only new ones count. Changed or removed ones do not.

## Run

```bash
.venv/bin/python hand_review/draw_sample.py
```

```bash
cd hand_review && ../.venv/bin/streamlit run app.py
```

Open http://localhost:8501.

## Results

One rater labelled all 150 cases. The full table is in [report Section 6.9](../report/sprint3_report.md#69-a-hand-review-of-the-rules).

| Rule | Agreement |
|---|---:|
| Version held | 15/15 |
| Risk flags on scripts | 14/15 |
| Contained links | 18/20 |
| Near links, away from the cut-off | 9/10 |
| Near links, close to the cut-off | 2/10 |
| Names its source (code says yes) | 4/10 |
| Fix words | 22/28 |
| 5% rule on what the agent does | 14/27 |

The rules held for versions, scripts and contained links. They went wrong in three places:

- near links with scores close to 0.80, which are often different skills built from a shared template;
- naming the source, because `owner/repo` often appears in the text for other reasons, such as an install command;
- the 5% rule, because 5% of the lines is hard to judge by eye. More than 80% is much easier to judge.

## Limits

- With 10–15 cases per stratum, each agreement figure is only accurate to about ±20 points.
- One rater, so there is no agreement between raters (kappa).
- The app marks the code's script patterns and changed lines. This helped with commands and scripts, but it means agreement on those questions is not fully independent of the code.
