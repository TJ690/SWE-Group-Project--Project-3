# Individual contribution and reflection: Jayden
## 1. Contribution record

| Area | What I did |
|---|---|
| Backlog and planning | Opened the project's backlog issues (#11, #12, #35 to #41). |
| Hand-labeling pilot | Labeled a 12-skill pilot independently, recorded the visible features behind each label, compared with a teammate, and recorded the final labels. Cleaned my label file so it holds no skill text. |
| Pilot protocol | Turned the pilot's disagreements into written decision rules for the four labels, and recorded the group's decisions (agent threshold, prose threshold, role of front matter). |
| Spot check (rater C) | Labeled 60 skills on a copy of the blind spot-check sheet, following the annotation guidelines. |
| Repository hygiene | Found that generated `egg-info` files were tracked and opened a PR to stop tracking them. Reported that five annotation workbooks were tracked in the repository. |
| Reproducibility check | Ran the genealogy test suite on a fresh Windows 11 clone: 319 passed, 15 failed in 3 min 54 s. Traced the failures to Windows line endings (11) and undeleted temporary clones (4), and recorded them. |
| Report | Drafted and edited sections 1 to 5: introduction, research questions, dataset, method and implementation, evaluation and validation. |
| Presentation | Wrote and delivered the script for slides 1 to 5 and checked it against the slides. |
| Process documents | Contributed to the AI-use log, the Sprint 2 retrospective, and a pilot item in the threats to validity. |

## 2. Reflection

**What I learned about the research.** Our first question was whether we could tell human-written, agent-assisted, and templated skills apart from their text. The hand-labeling taught me how hard that is. In the 12-skill pilot, two of us agreed on 5 skills (Cohen's kappa 0.18), and most of our disagreements came from one label, `insufficient_evidence`, which one of us used four times and the other never used. We had no written rules, so each of us was applying our own idea of the labels. Writing the rules afterwards made the disagreement concrete. The spot check showed the same pattern at a larger scale: raters agreed mostly on explicit AI disclosures in commit messages, and the pipeline's templated label could not be judged from the sheets because they did not show copy evidence. This is what moved the project toward measuring copying directly. I learned to treat labels as signals of visible evidence and not as proof of who wrote something. I also learned how important following a process and documentation is for projects like this. For us to trace our work back to the beginning sprint, we needed to keep detailed documentation of everything we had done up to the latest work, which also made it easier to pivot when we had to re-evaluate our research question.

**Something I got wrong and fixed.** I first read skills in an editor that hid emoji. That changed how I labeled one skill, and my notes contradicted each other until my teammate saw the emoji on his screen. After that I added a check to the protocol that labelers confirm their viewer shows everything.

**Working as a team.** Work in our group often happened in parallel without a shared plan. The pilot protocol and the spot-check guidelines were written at the same time and used different evidence, and we ended up with three Sprint 2 branches. I found out about much of this by reading the repository and asking specific questions, which worked better than asking what someone had done. I learned to read other people's commit history and issues, to check for related work before starting something, and to say what I was about to do in the issue. 

**Technical skills.** I learned to work with branches and PRs on a shared repository, to untrack files that were committed by mistake, to read a large pipeline through its documentation and issue numbers, and to run and interpret a test suite on a different operating system from the one it was written for. 

**What I would do differently.** I would write the labeling rules before labeling, agree on one integration branch and one rulebook at the start of a sprint, and keep an issue board that matches the real state of the work. I would also be more proactive in splitting work within the group so everyone had a clear understanding of what they wanted/could do for the project and made sure we were not doing the same work in different branches.

---

## 3. How I used AI

I used Claude (Anthropic) throughout the labeling and documentation work. It explained how agreement and kappa work, wrote the script that drew the pilot sample, drafted the first version of the pilot protocol, computed the pilot agreement figures from our two sheets, explained the repository and pipeline documents, helped with Git commands, and drafted text for the report, the retrospective, and this record. It did not label any skills: every pilot label and all 60 of my spot-check labels, with their notes, were my own. The protocol's decisions were made by the group. I read and edited the generated text, ran the script and checked its output on my machine. I pasted the text of one skill and the unlabeled spot-check workbooks into the chat so it could help with sampling and overlap, and the AI-use log records this.
