# Spec-driven development

This file defines how satyrn-evals plans, tracks, documents, and reviews work.
Use the [glossary](glossary.md) for new or potentially ambiguous terms. Obey the
[documentation language rules](../AGENTS.md#documentation-language) for every
project document.

## Records and tracking

Each record has one purpose:

| Record | Purpose |
| --- | --- |
| `ROADMAP.md` | Current phases, cycle state, and evidence links |
| `docs/roadmap/archive.md` | Closed phases and their evidence links |
| GitHub issue | Discussion, request, problem report, or unscheduled backlog item |
| GitHub pull request | Implementation and review for one feature cycle |
| GitHub milestone | A user-visible release or delivery boundary |
| `docs/specs/` | Designs for product behavior and public contracts |
| `docs/plans/` | Implementation plans for work that needs them |
| `docs/research/` | Investigations, eval screens, and verdicts |
| [Architecture decision records](adr/README.md) | Cross-cycle and development process decisions |
| [Glossary](glossary.md) | New or potentially ambiguous project terms |

An unscheduled open issue is a backlog item. Give it Deferred outcome and
Reopen condition sections. A scheduled issue links from its roadmap cycle. A
cycle links to its pull request and supporting records. Do not duplicate an
issue in another backlog record. Do not create a GitHub milestone for an
individual feature cycle.

## Phases and feature cycles

A phase contains related feature cycles. A feature cycle delivers one bounded
result. The result can be a product change, research verdict, infrastructure
change, or housekeeping outcome. One cycle must fit one reviewable pull
request.

Use these cycle statuses:

- `proposed`: The cycle is an initial outcome proposal.
- `in flight`: The cycle is open and under active work.
- `held`: The cycle cannot proceed until its named condition changes.
- `closed`: The cycle has a reviewed outcome, including a negative outcome.

The roadmap `Now` section names work in flight, held work, parked work, and
the next work. Link each statement to its cycle or backlog issue. Keep the
statements short. Record cycle status only in its roadmap row. Do not duplicate
status in frontmatter or generate the roadmap from another record.

## Feature-cycle workflow

Every feature cycle uses the
[Superpowers](https://github.com/obra/superpowers) brainstorm, spec, plan, and
implement workflow:

1. Brainstorm at a level that matches the work. Retrieve existing decisions
   and evidence. Get human approval before implementation.
2. Write a spec when product behavior or a public contract changes. Put it in
   `docs/specs/YYYY-MM-DD-<topic>-design.md`. Write an ADR for a durable
   decision that affects several cycles. Put it in
   `docs/adr/NNNN-short-title.md`. Do not create an ADR for a correction to a
   proposal that is still under review.
3. Write a plan when the work has dependent steps, substantial risk, external
   effects, or an uncertain implementation path. Put it in
   `docs/plans/YYYY-MM-DD-<topic>.md`.
4. Implement one bounded cycle and update its documentation.
5. Review the result and evidence before cycle closure. Before human review,
   use the [PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop). Use it
   again after pushing changes to a reviewed pull request. Record every
   finding and its outcome in the pull request description.

Small housekeeping work needs no spec or plan. It still needs proportionate
brainstorming, human approval before implementation, and review. The roadmap
row and pull request can carry its record.

## Research and eval evidence

Store research notes and verdicts in
`docs/research/YYYY-MM-DD-<topic>.md`. Link them from the relevant roadmap
row, spec, plan, or ADR. When research reveals promising work outside the
current cycle, create or update a backlog issue. Link the research from that
issue and state the reopen condition.

An exploratory screen needs a short research note. Record what ran, what it
showed, and the run count. It needs no spec, plan, or preregistration. Do not
use an exploratory screen for a comparative claim or product decision.

A run that decides a product change or comparative claim needs
preregistration before the run. Record the arms, run count, measurements, and
decision rule. Do not change these values afterward to obtain a preferred
result.

For each applicable eval record, capture:

- Dataset or suite name, version, source, and license.
- Model, provider, worker revision, prompts, and relevant settings.
- Harness and grader revisions.
- Run count, seeds when applicable, and environment.
- Baseline, comparison arms, metrics, and decision rule.
- Links to raw run artifacts and their retention location.
- Cost and latency when they affect the decision.

Keep exploratory observations separate from supported comparative claims.
Before adding suites or transcripts, make sure that the dataset license
permits redistribution. Review the sensitive-content requirements too.

## Decisions and terms

Use an [architecture decision record](adr/README.md) for a decision that
affects several cycles. Keep feature-local decisions in research documents
and specs. Link ADRs to their supporting research and roadmap rows.

Add or update a [glossary](glossary.md) entry when a cycle introduces a new
or potentially ambiguous term. Use the project-specific meaning in every
project document.

## Archive and backlog behavior

Keep each closed cycle row in `ROADMAP.md` with its evidence links. Record the
close date in the cycle Status cell. Do not archive rows one at a time. If a
complete phase is closed and the main roadmap becomes too long, move that
phase into `docs/roadmap/archive.md`. Link the archive from `ROADMAP.md`.

Give each plan a `- Status: active` line at creation. At closure, change the
status to `closed` or `superseded` and add a `## Result` section. Move the
completed plan to `docs/plans/archive/`. Keep research and ADRs in their
normal locations.

If an in-flight cycle adds approved work after its plan closes, record the
addition and its approval in the archived plan Result. Keep the cycle in
flight until its pull request merges.

Update every link that points to a moved file. Make sure that the relative
links inside it still resolve.

Close a backlog issue after a roadmap row or research document records its
outcome. Close retired and superseded issues too. Do not keep a backlog issue
without a meaningful reopen condition.

## Close a feature cycle

Before cycle closure:

1. Update the cycle status and the roadmap `Now` section.
2. Link the merged pull request and evidence.
3. Update the documentation and glossary terms introduced by the cycle.
4. Write the plan result and archive the plan when a plan exists.
5. Close backlog issues that the cycle resolved.
6. Make sure that every claim has supporting evidence.
7. Run the project checks that apply to the change.

Cycle closure does not publish a package or prove release readiness. A
release cycle must define and complete its own publication checks.

## Process retrospective

Hold a process retrospective after the first three closed cycles. Review
roadmap accuracy, cycle size, document usefulness, evidence links, and process
overhead. Record decisions and adjust the process through a reviewed change.
