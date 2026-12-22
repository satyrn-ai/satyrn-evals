# M1 SDD process design

- Status: approved
- Date: 2026-12-06
- Issue: [satyrn-evals#1](https://github.com/satyrn-ai/satyrn-evals/issues/1)

## Intent

Define a small spec-driven development process for Satyrn Evals. The process
must show current work, preserve decisions and evidence, and keep delivery in
reviewable units. This design covers the M1 process records. It does not
implement the eval framework or the documentation site.

## Goals

- Group related feature cycles in undated GitHub milestones.
- Give scheduled work, decisions, and terms clear homes.
- Scale documentation to the size and risk of each change.
- Keep eval observations separate from supported comparative claims.
- Let a contributor see project state on GitHub Milestones.

## Non-goals and anti-goals

- Do not add sprints, estimates, or a project-management service.
- Do not copy Satyrn Pi owners, commands, or repository-specific rules.
- Do not require a spec or plan when it adds no useful decision or guidance.
- Do not track the same state in several places.
- Do not create an ADR for a feature-local decision or a correction under
  review.

## Constraints

Primary records must show cleanly as plain Markdown on GitHub. Each feature
cycle must fit one reviewable pull request. A cycle must include proportionate
brainstorming, human approval before implementation, and review before close.
Specs live under `docs/specs/` and plans live under `docs/plans/`.

The repository has no test or build configuration yet. M1 uses direct document
review and link checks. This design adds the
[Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md) and
does not add automated tests for document text or static configuration.

## Documentation language

All project documentation must use ASD-STE100 Simplified Technical English,
Issue 9, in Strict mode. This rule applies to repository documents, GitHub
issues, and pull requests. See the
[documentation language rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language) for the
operating requirements.

### Skill source

Use the upstream
[`simple-english` skill](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
through your agent skill system. Do not vendor the skill or add it as a
submodule. The user rejected a repository copy because that copy creates an
unwanted maintenance obligation. Each user controls the installed skill
version and its updates.

## Approaches

### Copy the Satyrn Pi documents

This keeps the full source process and its detailed evidence rules. It also
imports fixed names, commands, caps, and contradictory summary wording. A new
project must separate portable rules from local overrides.

### Keep a Markdown roadmap in the repository

This stores phases, cycles, and status in a versioned repository file. It
duplicates GitHub issue and pull request state and requires manual status
edits on every pull request. It also adds a separate "phase" concept beside
GitHub milestones.

### Use GitHub Milestones for the roadmap and Markdown for durable records

This uses undated GitHub milestones as the roadmap for groups of related
feature cycles that share a goal or common brainstorming. Individual feature
cycles are GitHub issues closed by `Closes #N` on pull request merge.
Standalone issues hold unscheduled ideas or one-off work. Versioned Markdown
in `docs/` keeps specs, plans, research, glossary terms, and ADRs in Git.
This is the chosen approach because it preserves durable versioned records
without duplicating live work state in repository files.

## Design decisions

The [SDD rules](../sdd.md) and [ADR guide](../adr/README.md) define the
governing process contract. This design records these decisions:

- Record boundaries and GitHub Milestones roadmap tracking are in
  [SDD rules](../sdd.md#records-and-tracking) and
  [roadmap and feature cycles](../sdd.md#roadmap-and-feature-cycles).
  GitHub milestones group related feature cycles without schedules or custom
  status labels. Standalone issues hold unscheduled ideas or one-off work.
- Cycle workflow, conditional specs and plans, archive behavior, and automatic
  closure via `Closes #N` are in
  [SDD rules](../sdd.md#feature-cycle-workflow).
- Eval evidence rules separate exploratory screens from preregistered
  decision-making runs in [SDD rules](../sdd.md#research-and-eval-evidence).
- Lightweight ADRs cover only durable cross-cycle decisions in
  [the ADR guide](../adr/README.md). Merging the pull request approves an ADR.
  M1 ships [ADR 0001](../adr/0001-use-open-weight-models.md) for the
  open-weight model policy.
- Automated tests and direct verification use the
  [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md).
- Project-specific or potentially ambiguous terms are in
  [the glossary](../glossary.md).

## M1 deliverables

- `README.md` with a short project summary and record links.
- `CONTRIBUTING.md` with skill setup, human AI-use policy, and model policy.
- `AGENTS.md` with the agent record index, operating rules, mandatory
  ASD-STE100 documentation rule, and `simple-english` skill instructions.
- `docs/sdd.md` with the agreed SDD, glossary-maintenance, archive, and
  closure rules.
- `docs/glossary.md` as a reader-facing glossary of project terms.
- `docs/adr/README.md`, `docs/adr/template.md`, and
  `docs/adr/0001-use-open-weight-models.md`.
- `.agents/skills/testing-value-gate/SKILL.md`.
- Initial GitHub milestones and feature-cycle issues on
  `satyrn-ai/satyrn-evals`, including the retrospective issue after the first
  three closed cycles.

## Approval

The user approved this design on 2026-12-06 and approved the M1 refinements
during [PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) review.
Implement this design with the
[M1 implementation plan](../plans/archive/2026-12-06-m1-sdd-process.md).
