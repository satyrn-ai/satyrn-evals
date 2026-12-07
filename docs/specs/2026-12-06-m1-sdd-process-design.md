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

- Group work into phases and small feature cycles.
- Give scheduled work, decisions, and terms clear homes.
- Scale documentation to the size and risk of each change.
- Keep eval observations separate from supported comparative claims.
- Let a contributor understand the project state from the roadmap.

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
[Testing Value Gate](../../.agents/skills/testing-value-gate/SKILL.md) and
does not add automated tests for document text or static configuration.

## Documentation language

All project documentation must use ASD-STE100 Simplified Technical English,
Issue 9, in Strict mode. This rule applies to repository documents, GitHub
issues, and pull requests. See the
[documentation language rules](../../AGENTS.md#documentation-language) for the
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

### Adapt a small rule set

This keeps phases, cycles, research, evidence, and closure records. It states
the archive and optional-document rules directly. It adds ADRs only for
durable decisions that affect several cycles. This is the chosen approach
because it preserves the useful controls with less process.

### Use GitHub as the only record

This reduces repository files. Issues, pull requests, and milestones can show
work state. They are less suitable for versioned research, glossary terms, and
decision records. This approach removes the versioned roadmap and makes work
state available only in GitHub.

## Design decisions

The [SDD rules](../sdd.md) and [ADR guide](../adr/README.md) define the
governing process contract. This design records these decisions:

- Record boundaries and roadmap tracking are in
  [SDD rules](../sdd.md#records-and-tracking). Roadmap rows separate cycle
  status from record links. GitHub milestones mark only user-visible releases
  or delivery boundaries.
- Cycle workflow, conditional specs and plans, archive behavior, and pre-merge
  closure are in [SDD rules](../sdd.md#feature-cycle-workflow).
- Eval evidence rules separate exploratory screens from preregistered
  decision-making runs in [SDD rules](../sdd.md#research-and-eval-evidence).
- Lightweight ADRs cover only durable cross-cycle decisions in
  [the ADR guide](../adr/README.md). Merging the pull request approves an ADR.
  M1 ships [ADR 0001](../adr/0001-use-open-weight-models.md) for the
  open-weight model policy.
- Automated tests and direct verification use the
  [Testing Value Gate](../../.agents/skills/testing-value-gate/SKILL.md).
- Project-specific or potentially ambiguous terms are in
  [the glossary](../glossary.md).

## M1 deliverables

- `README.md` with a short project summary and record links.
- `CONTRIBUTING.md` with skill setup, human AI-use policy, and model policy.
- `AGENTS.md` with the agent record index, operating rules, mandatory
  ASD-STE100 documentation rule, and `simple-english` skill instructions.
- `docs/sdd.md` with the agreed SDD, glossary-maintenance, archive, and
  closure rules.
- `docs/roadmap.md` with current state, initial bounded cycles, and the M6.1
  retrospective cycle after the first three closed cycles.
- `docs/glossary.md` as a reader-facing glossary of project terms.
- `docs/adr/README.md`, `docs/adr/template.md`, and
  `docs/adr/0001-use-open-weight-models.md`.
- `.agents/skills/testing-value-gate/SKILL.md`.

## Approval

The user approved this design on 2026-12-06 and approved the M1 refinements
during [PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) review.
Implement this design with the
[M1 implementation plan](../plans/archive/2026-12-06-m1-sdd-process.md).
