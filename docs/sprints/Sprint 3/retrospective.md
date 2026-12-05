\# Sprint 3 Retrospective 
## What went well 
- We completed the pivot from guessing author intent (RQ1) to tracing copy lineages and update propagation (RQ2) across 1.44 million copy files and 63,000 repositories.
- Data acquisition and subgroup analysis were turned into standalone Python scripts (\`db/acquire\_data.py\` and \`subgroups.py\`) with automated testing in \`pytest\` and full build manifests.
- Similarity threshold sweeps (0.60 to 0.95) and subgroup stability checks across repo star tiers (0–5, 6–100, 100+) confirmed that our metrics are not driven by repository popularity. - We measured ecosystem staleness directly, finding that 19% of skills are copies, 87% remain static, and 66% lag behind upstream security fixes by a median of 4 months.
- We delivered all paper sections for Overleaf (\`discussion.tex\`, \`threats.tex\`, \`conclusion.tex\`, \`appendix.tex\`), presentation slides with speaker notes, and an AI usage log.
- ## What was Challenging
- Accepting that text-only authorship classification hit a hard ceiling (AUC 0.71) meant letting go of earlier RQ1 goals and redirecting our efforts toward lineage tracking.
- Missing commit histories in 75.6% of skills forced us to rely on fallback text-fingerprinting, and resolving collector registry nodes (Issue #62) required accounting for broken commit DAGs.
- Low unguided reader agreement (kappa 0.18 in the pilot) required iterating through decision rules (Rules v2.1) to get inter-rater agreement up to kappa 0.288–0.465\.
- Coordinating LaTeX paper writing, repository scripts, slide deck updates, and team reviews across three people under tight deadlines took significant effort.
## What we learned about the data/problem
- Text features cannot reliably establish authorship. Standardized LLM formatting, short token limits, and high duplication (50.5%) obscure stylistic differences between human and AI writing.
- Ecosystem staleness is a larger vulnerability than author identity. Skills execute terminal commands, so static unpatched copies leave repos exposed to old security risks like \`sudo\` instructions.
- Collector registries act as major points of attribution loss, hosting over 385,000 skill folders while stripping original commit histories.
- Metrics are stable across repository star tiers. Copy rates and update lag remain nearly identical (within 2.1% variance) whether a repo has 0 stars or over 100 stars.
## What changed in our backlog/plan as a result 
- We shifted RQ2 from a stretch goal to the main focus of the project, replacing probabilistic intent estimation with structural copy provenance.
- We added automated compilation checks (\`py\_compile\`) and \`pytest\` runs to the codebase to prevent pipeline regressions.
- We instituted a formal member AI-use log (\`ai-use-log.md\`), requiring all AI-generated code and documentation to be compiled and verified by hand before merging.
- We updated \`THREATS\_TO\_VALIDITY.md\` to directly bound all final report claims against known data limitations like sparse commit logs and collector registry loss.
