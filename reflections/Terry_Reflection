# Personal Reflection — Terry 

## Overview

Working on this project gave deep insights into concepts software engineering, data mining, and the supply chain security of modern AI agent ecosystems. 
I think one of the biggest takeaways is the difficulty that comes with detecting AI templates can be and that there isn't just a surefire or one way approach can make it even more difficult.

---

## 1\. What I Learned

### Technical &amp; Methodological Insights

* **The Limits of Text-Based Authorship Signals:** I learned firsthand why predicting human vs. AI intent from natural language text is fundamentally difficult. Standardized LLM prompt formatting, short file lengths (\~1,000 tokens), and high exact-text duplication (50.5%) mean statistical text classifiers plateau at an AUC of 0.71\. Text features alone are insufficient for establishing authorship.
* **The Power of Methodological Pivoting:** Shifting our focus from text intent classification (RQ1) to structural lineage tracking (RQ2) was a major learning milestone. Tracing exact text fingerprints and Git commit Directed Acyclic Graphs (DAGs) unlocked deterministic, reproducible insights across 1.44 million copy files and 63,000 repositories.
* **Open-Source Ecosystem Staleness &amp; Security:** I gained a new perspective on supply chain vulnerabilities in AI tools. Discovering that 19% of skills are direct copies, 87% remain static snapshots, and 66% lag behind upstream security updates (with a median delay of 4 months) highlighted how unlinked copy propagation leaves developer environments exposed to outdated `sudo` and unpinned `npx` execution permissions.
* **Rigorous Validation Frameworks:** I learned how to structure formal empirical evaluations—distinguishing between **Evaluation** (measuring label precision and Cohen's kappa inter-rater agreement across spot checks) and **Validation** (testing pipeline stability across cosine similarity sweeps and repository star tiers).

---

## 2\. What I Contributed

### Core Deliverables &amp; Technical Work

* **Subgroup Sensitivity &amp; Threshold Analysis:** Developed and evaluated the subgroup stability pipeline (`subgroups.py`), running cosine similarity sweeps (0.60 to 0.95) and proving that copy propagation metrics remain stable across repository star tiers (0–5, 6–100, 100+ stars) and commit log availability.
* **Threats to Validity Framework:** Authored the project's comprehensive `THREATS_TO_VALIDITY.md` and paper section, bounding our findings across construct validity (proxy label noise), internal validity (75.6% missing commit logs, collector registry loss), external validity (GitHub platform scope), and reliability.
* **LaTeX Paper &amp; Appendix Authoring:** Drafted key sections of the final academic paper for Overleaf, including the *Discussion* , *Threats to Validity* , *Conclusion and Future Work*, *Evaluation and Validation* and the detailed *Artifact &amp; Reproducibility Appendix*.
* **Inter-Rater Agreement Evaluation:** Participated in the 60-skill double-blind human spot check, analyzing label precision across *Highly Templated*, *Agent-Assisted*, *Likely Human*, and *Not Enough Evidence* categories.
* **Presentation &amp; Documentation:** Prepared presentation slides and speaker notes detailing the AUC classifier bottlenecks, copy propagation dynamics, and supply chain security implications.

---

## 3\. Team Dynamics &amp; AI Collaboration

* **Agile Retrospectives &amp; Peer Verification:** Contributed to Sprint 2 and Sprint 3 retrospectives, helping track backlog adjustments, pipeline automation (`pytest`), and reproducibility manifests.
* **AI Tool Transparency:** Adhered to our team's AI usage policy (`ai-use-log.md`), ensuring that every AI-generated query, code snippet, or documentation draft was manually inspected, compiled (`py_compile`), and verified before integration into the main branch.
