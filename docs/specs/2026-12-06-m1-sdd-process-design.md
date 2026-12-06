# M1 SDD process design

- Status: proposed
- Date: 2026-12-06
- Issue: [satyrn-evals#1](https://github.com/satyrn-ai/satyrn-evals/issues/1)

## Intent

Define a small spec-driven development process for satyrn-evals. The process
must show current work, preserve decisions and evidence, and keep delivery in
reviewable units. This design covers the M1 process records. It does not
implement the eval framework or the documentation site.

## Goals

- Group work into phases and small feature cycles.
- Give scheduled work, deferred work, decisions, and terms clear homes.
- Scale documentation to the size and risk of each change.
- Keep eval observations separate from supported comparative claims.
- Let a contributor understand the project state from the roadmap.

## Non-goals and anti-goals

- Do not add sprints, estimates, or a project-management service.
- Do not copy Satyrn Pi's owners, commands, or repository-specific rules.
- Do not require a spec or plan when it adds no useful decision or guidance.
- Do not track the same state in several places.
- Do not create an ADR for every feature-local decision.

## Constraints

Primary records must render as plain Markdown on GitHub. Each feature cycle
must fit one reviewable pull request. A cycle must include proportionate
brainstorming, human approval before implementation, and review before close.
The project instructions place specs under `docs/specs/` and plans under
`docs/plans/`.

The repository has no test or build configuration yet. M1 will use direct
document review and link checks. This design does not add tests for document
text or static configuration.

## Documentation language

All project documentation must use ASD-STE100 Simplified Technical English,
Issue 9. This rule applies to every project document, including the README,
roadmap, backlog, specs, plans, research, ADRs, glossary, and contributor
guides.

### Skill source

An external link alone needs no repository storage. It depends on network
access and an unchanged upstream file. It also lets different agents use
different skill revisions.

A Git submodule pins a revision. It adds clone and update steps for a small
set of documentation files.

A vendored skill gives every agent the same local instructions. It works
without network access and changes only through a reviewed commit. The user
selected this approach. It needs an explicit upstream update when we want a
new skill version.

M1 will add the complete skill under `skills/simple-english/`. Include
`SKILL.md`, its reference files, and the upstream MIT license. Do not copy the
upstream plugin hooks, prompts, or output styles. Add `UPSTREAM.md` with the
source URL, upstream version, commit SHA, and import date. Keep project rules
in `AGENTS.md`, not in the vendored skill.

Before an agent writes or edits documentation, it must read and obey the
local [`simple-english` skill](../../skills/simple-english/SKILL.md) in Strict
mode. The [official ASD-STE100 standard](https://www.asd-ste100.org/) supplies
the approved dictionary. No tool can guarantee compliance or certification.
The [upstream SimpleEnglish repository](https://github.com/AminBlg/SimpleEnglish)
is a provenance reference, not the operative source.

The language rules must not change code, identifiers, commands, file paths,
quoted errors, or verbatim evidence. `AGENTS.md` must state this requirement
and link to the skill and the official standard.

## Approaches

### Copy the Satyrn Pi documents

This keeps the full source process and its detailed evidence rules. It also
imports fixed names, commands, caps, and contradictory summary wording. A new
project would need to separate the portable rules from the local overrides.

### Adapt a small rule set

This keeps phases, cycles, research, backlog reopen conditions, evidence, and
closure records. It states the archive and optional-document rules directly.
It adds ADRs only for decisions that affect several cycles. This is the
proposed approach because it preserves the useful controls with less process.

### Use GitHub as the only record

This reduces repository files. Issues, pull requests, and milestones can show
work state. They are less suitable for versioned research, glossary terms, and
decision records. This approach also makes the roadmap depend on GitHub.

## Proposed tracking contract

| Record | Purpose |
| --- | --- |
| `ROADMAP.md` | Current phases, cycle state, and links to evidence |
| `BACKLOG.md` | Deferred work with a meaningful reopen condition |
| GitHub issue | Discussion, request, or problem report |
| GitHub pull request | Implementation and review for one cycle |
| GitHub milestone | A user-visible release or delivery boundary |
| `docs/research/` | Investigations, eval screens, and verdicts |
| `docs/adr/` | Decisions that affect several cycles |
| `docs/glossary.md` | Canonical project terms |

A scheduled issue links to its roadmap cycle. A cycle links to its pull
request and supporting records. An issue does not need a duplicate backlog
entry. GitHub milestones do not duplicate individual feature cycles.

## Proposed archive behavior

Keep each closed cycle row in `ROADMAP.md`. Record its close date and links.
Do not archive rows one at a time. If a complete phase is closed and the main
roadmap becomes too long, move that phase to a linked historical roadmap file.

Write the result in a completed plan. Mark the plan `closed` or `superseded`,
then move it to `docs/plans/archive/`. Keep research and ADRs in their normal
locations. Remove a resolved backlog entry after another record preserves its
outcome. Also remove retired or superseded backlog entries.

## Proposed spec and plan rules

Every cycle starts with proportionate brainstorming and ends with review. Get
human approval before implementation. A short discussion is enough for a small
change.

Write a spec when product behavior or a public contract changes. Write a plan
when the work has several dependent steps, substantial risk, external effects,
or an uncertain implementation path. Other work can use the roadmap row and
pull request without separate spec and plan documents.

An exploratory eval screen needs a short research note. It does not need a
spec, plan, or preregistration. A run that decides a product change or a
comparative claim needs preregistration. Record the arms, run count,
measurements, and decision rule before that run.

## ADR policy

The user approved lightweight ADRs for cross-cycle decisions. Store them as
`docs/adr/NNNN-short-title.md`. Start each ADR with a status, date, and links
to related research or roadmap rows.

Use these sections: Context, Decision, Alternatives, and Consequences. Use the
statuses `proposed`, `accepted`, and `superseded`. When a new ADR replaces an
old one, link both records and update the old status. Keep the old ADR as a
historical record.

Use an ADR for decisions such as the eval framework, run-record schema, or
grading contract. Keep feature-local decisions in research documents and
specs. M1 will add an ADR guide and template. It will not invent an ADR before
a real decision exists.

## Closure and eval evidence

Each cycle updates its roadmap state and documentation. Add a glossary entry
when a cycle introduces a term. Link claims to their evidence.

For each applicable eval record, capture the dataset version and license,
model and worker revisions, harness and grader revisions, settings, run count,
baseline, metrics, and run artifacts. Include cost and latency when they affect
the decision. Keep exploratory observations distinct from decision-making runs.

## Proposed M1 deliverables

- `README.md` with a short process summary and links.
- `docs/sdd.md` with the agreed rules.
- `ROADMAP.md` with current state and initial bounded cycles.
- `BACKLOG.md` with reopen conditions.
- `docs/glossary.md` with the initial process terms.
- `docs/adr/README.md` and an ADR template.
- `skills/simple-english/` with the complete vendored skill, its license, and
  its upstream provenance.
- `AGENTS.md` with links, repository-specific contributor instructions, and
  the mandatory ASD-STE100 documentation rule.
- A short retrospective task after the first two or three cycles.

## Approval requested

Approve the small adapted rule set, the archive behavior, and the conditional
spec and plan rules. ADR inclusion, mandatory ASD-STE100 documentation, and
the vendored skill source are already decided. After approval, turn this
design into an implementation plan and create the M1 records, including
`AGENTS.md` and the local skill, in this worktree.
