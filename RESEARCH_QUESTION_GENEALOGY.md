# Research Question: Skill Genealogy

## Research Questions

How are agent skills copied across repositories, how do the copies change, and how closely do they follow updates from their source registries?

- **RQ1 (Origin).** What share of distinct English skill texts outside the selected registries can be linked to a registry version, and which versions are the likely sources? A registry is a repository that contains a collection of skills.
- **RQ2 (Change).** What changes appear in a copy relative to its likely starting version, and how do those changes compare with updates made in the source registry?
- **RQ3 (Staleness).** How often do copies adopt registry updates, how far do they fall behind, and which missed updates add commands, network references, or scripts?

## Motivation

An agent skill is a set of instructions that helps an AI coding agent carry out a task. Its folder contains a `SKILL.md` file and may include scripts and reference files. Developers often share skills by copying the folder from a popular collection into their own repository. Copied skills often omit where they came from or which version was copied. This makes their provenance, or source history, harder to trace.

Provenance helps developers judge whether to trust shared software. Package ecosystems keep several records of provenance. Manifests and version numbers identify a dependency: the manifest names the package, and the version number names the release in use. Advisory databases then flag known problems in particular versions. A software bill of materials lists the components in a project and can record their sources. These records help users assess a component and credit its authors. They can also help maintainers identify projects that use an affected version. When a copied skill gives no source or version, its owner may have difficulty finding a newer version. The maintainer may also have difficulty finding copies that need an update.

Skill instructions can influence the commands an agent runs, the network services it contacts, and the scripts it executes. A copy that falls behind may retain an instruction that the source has since changed. This study tests whether copies miss updates that add commands, network references, or scripts. Such changes may affect what the agent does when it uses the skill.

Tracing copies also matters for research on skills. Studies have begun to measure the quality, security and authorship of skills in large datasets such as GitSkills. If many skill files are copies of a few sources, a study that treats each file as independent counts one author's work many times and reports one shared problem as many. Linking related copies helps researchers account for reuse.

See the [Sprint 3 report](report/sprint3_report.md) for the study design and results.
