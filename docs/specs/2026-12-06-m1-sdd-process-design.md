# M1 SDD process design

- Status: approved
- Date: 2026-12-06
- Issue: [satyrn-evals#1](https://github.com/satyrn-ai/satyrn-evals/issues/1)

## Intent

Define a small spec-driven development process for satyrn-evals. The process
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
Issue 9, in Strict mode. This rule applies to every project document,
including repository documents, GitHub issues, and pull requests.

### Skill source

Use the upstream
[`simple-english` skill](https://github.com/AminBlg/SimpleEnglish/tree/main/skills/simple-english)
through your agent skill system. Do not vendor the skill or add it as a
submodule. The user rejected a repository copy because that copy creates an
unwanted maintenance obligation. Each user controls the installed skill
version and its updates.

Before an agent writes or edits documentation, it must make sure that the
skill is installed and available. If the skill is unavailable, the agent must
ask the user to install it from the upstream repository. The agent must not
install or copy the skill without user consent.

After the skill becomes available, the agent must read and obey it in Strict
mode. The [official ASD-STE100 standard](https://www.asd-ste100.org/) supplies
the approved dictionary. No tool guarantees compliance or certification.

The language rules must not change code, identifiers, commands, file paths,
quoted errors, or verbatim evidence. `AGENTS.md` must state this requirement
and give the skill installation instruction.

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

## Tracking contract

| Record | Purpose |
| --- | --- |
| `docs/roadmap.md` | Current phases, cycle state, and evidence links |
| `docs/roadmap/archive.md` | Closed phases and their evidence links |
| GitHub issue | Discussion, request, problem report, or unscheduled idea |
| GitHub pull request | Implementation and review for one feature cycle |
| GitHub milestone | A user-visible release or delivery boundary |
| `docs/specs/` | Designs for product behavior and public contracts |
| `docs/plans/` | Implementation plans for work that needs them |
| `docs/research/` | Investigations, eval screens, and verdicts |
| `docs/adr/` | Durable cross-cycle decisions |
| `docs/glossary.md` | Project-specific or potentially ambiguous terms |

A scheduled issue links from its roadmap cycle. A cycle links to its pull
request and supporting records. GitHub milestones do not duplicate individual
feature cycles.

## Archive and closure behavior

Keep each closed cycle row in `docs/roadmap.md` with its close date and evidence
links. Do not archive rows one at a time. If a completed phase is closed and
the main roadmap becomes too long, move that phase into
`docs/roadmap/archive.md` and link the archive from `docs/roadmap.md`. Record cycle
status only in `docs/roadmap.md`.

Keep each plan in `docs/plans/` during implementation. When implementation is
completed for the cycle pull request, mark the plan `closed` or `superseded`,
write a short `## Result` section, and move it to `docs/plans/archive/`. If
review changes the cycle before merge, update `## Result` in place. Keep
research and ADRs in their normal locations.

Do cycle closure edits in the final pre-merge commit of the cycle pull
request. That closes the cycle in one pull request without a second post-merge
commit.

## Spec, plan, and review rules

Every cycle uses the Superpowers brainstorm, spec, plan, and implement
workflow, with human approval before implementation and review before closure.
Use the external `pr-review-loop` skill before human review and after pushing
changes to a reviewed pull request. Record every finding and its outcome in
the pull request description.

Write a spec when product behavior or a public contract changes. Write a plan
when the work has several dependent steps, substantial risk, external effects,
or an uncertain implementation path. Small housekeeping work can use the
roadmap row and pull request without separate spec and plan documents.

An exploratory screen needs a short research note. It does not need a spec,
plan, or preregistration. A run that decides a product change or a comparative
claim needs preregistration before the run starts. Record the arms, run count,
measurements, and decision rule before that run.

## ADR policy

Use lightweight ADRs for durable cross-cycle decisions such as the eval
framework, run-record schema, grading contract, or model policy. Store them as
`docs/adr/NNNN-short-title.md` with the proposal date in the title.

Use these sections from [the ADR template](../adr/template.md): Decision,
Context & Rationale, Options Considered (Optional), and Impact & Next Steps.
Merging the pull request into `main` approves the ADR, with no status field.
When a new ADR replaces an old one, link both records and add a
`## Superseded by` section to the old ADR. Keep both ADRs as historical
records.

Do not create an ADR for a feature-local decision or for a correction to a
proposal under review. M1 ships the ADR guide, template, and
[ADR 0001](../adr/0001-use-open-weight-models.md) for the open-weight model
policy.

## Closure and eval evidence

Each cycle updates its roadmap state, documentation, and glossary terms. Link
claims to their evidence. Apply the Testing Value Gate to decide between
automated tests and direct verification.

For each applicable eval record, include the dataset version, license, model
and worker revisions, and harness and grader revisions. Also include the
configuration, run count, baseline, metrics, and run artifacts. Include cost
and latency when they affect the decision.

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
