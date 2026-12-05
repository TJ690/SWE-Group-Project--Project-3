# Individual Reflection: Venkat Repaka

## What I contributed

| Sprint | Work |
|---|---|
| 1 | Research question; coded the entire Sprint 1 pipeline: data setup, DuckDB tables, every Sprint 1 notebook and first labels; Sprint 1 report |
| 2 | Coded the entire `skillsig` pipeline package: registry mining, features, near-duplicates, label rules, baselines, annotation scoring, figures and tests; Sprint 2 report |
| 3 | New research question; coded the entire genealogy pipeline: copies, origins, changes, staleness, validation and security scan |
| 3 | Coding of the hand review app, Lineage Explorer and report figures; Sprint 3 report |
| 3 | Created the complete presentation slides and led the presentation work; drafted the first speaker notes for the whole team |
| 1, 2, 3 | Wrote the entire documentation for every sprint: READMEs, runbook, design notes, code-flow note and stage reports |

## How the plan changed

- In Sprint 1 and 2 we tried to tell whether a person or an agent wrote a skill, and each sprint added new signals. I underestimated how hard it would be to validate the labels. When we compared the reviewers' answers, they often disagreed, mostly on the skills labelled as written by a person.
- The clearest thing the Sprint 2 data showed was copying: many skills were copies of skills from public collections. In a sprint meeting we brainstormed questions about copying, and each of us looked for existing research on similar problems.
- What moved up: finding where each copy came from, what the copier changed, and whether the copy kept up with later updates. Studying updates had been an optional extra in Sprint 2; it became one of the main questions.
- What we stopped: the unfinished authorship labelling and the search for more authorship signals. Because the team agreed this together, no one kept working on the old plan.
- As Sprint 3 Product Owner, I proposed the staleness question, whether copies keep up with later updates of their source, because git histories could show which updates each copy took or missed. I also took the security check of all the downloaded data off the board and kept it on a small sample, so the main questions could be finished in time.

## How the deadlines shaped decisions

- The short sprint made us drop another round of authorship labelling. We chose a question we could check against the repositories' git history, but the rules still needed a hand review at the end.
- Because the downloads were slow, we ran them first and tested each stage on a small sample, so the rest of the sprint was not blocked.
- Writing the last week's work as issues showed what could still fit, and made it easier to cut the rest.

## What I learned

- My idea of "done" changed. At first a stage was done when its code ran; later I saw that a change also meant updating the stage reports, tables, figures, slides and report text, so a change is done only when every place that uses its result is updated.
- Brainstorming together helped us find external research and check whether we were going in the right direction.
- A deadline forces a decision about scope. Writing down what we cut made the report honest about its limits.
- Running a small sample first turned slow, risky runs into something we could plan around.
- In Sprint 1 I wrote the base code for the data download and the local database tables, which the whole team used to set up the project and get the data on their own machines.
- Writing documentation for others is part of the work. A teammate followed the README on a fresh clone on Windows and ran the test suite. This showed that the setup worked, but also found Windows-only problems in the tests and Mac-only commands in the runbook.
- The documentation also helped me. The design notes and stage reports kept a record of why each rule was chosen and how each run went, so when numbers changed I could explain why without relying on memory.
- Writing READMEs became a habit. I also wrote a code-flow note and a design note with the architecture decisions for each stage, which made it quicker to change a stage later.

## What I would do differently

- I often wrote an issue after I’d built the stage, so it didn’t help me decide what to do first. Next time, I’d start by writing down one thing I want the stage to produce and how I’ll know it works on a small sample.
- I would be more realistic about how much I can finish in one sprint, including the time to check the results and update the documentation. When time starts to run out, I would cut a lower-priority task earlier, so the most important work gets finished.
- I put several stages into one large pull request. Next time, I’d open a separate pull request for each stage and include the checks I ran so it’s easier to review.
