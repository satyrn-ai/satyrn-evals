# Spec-driven development

This file defines how Satyrn Evals plans, tracks, documents, and reviews work.
If this file disagrees with a spec or plan, this file governs.
Use the [glossary](glossary.md) for project-specific or potentially ambiguous
terms. Obey the [documentation language rules](../AGENTS.md#documentation-language)
for every project document.

## Records and tracking

Each record has one purpose:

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
| [Architecture decision records](adr/README.md) | Durable cross-cycle decisions |
| [Glossary](glossary.md) | Project-specific or potentially ambiguous terms |

A scheduled issue links from its roadmap cycle. A cycle links to its pull
request and supporting records. Do not create a GitHub milestone for an
individual feature cycle.

## Phases and feature cycles

A phase contains related feature cycles. A feature cycle delivers one bounded
result. The result can be a product change, research verdict, infrastructure
change, or housekeeping outcome. One cycle must fit one reviewable pull
request.

Use these cycle statuses:

- `proposed`: The cycle is an initial outcome proposal.
- `in flight`: The cycle is open, and implementation, review, or merge is not
  completed.
- `held`: The cycle cannot proceed until its named condition changes.
- `closed`: The cycle has a reviewed outcome, including a negative outcome.

The roadmap `Now` section names work in flight, held work, and the next work.
Link each statement to its cycle. Keep the statements short. Record cycle
status only in `docs/roadmap.md`. Do not duplicate cycle status in another
record or generate the roadmap from another file.

Put only the status value in the `Status` cell. Add the close date when
`closed` or the wait condition when `held`. Put links to the issue, pull
request, spec, plan, ADR, and evidence in the `Records` cell.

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
   proposal that is under review.
3. Write a plan when the work has dependent steps, substantial risk, external
   effects, or an uncertain implementation path. Put it in
   `docs/plans/YYYY-MM-DD-<topic>.md`.
4. Implement one bounded cycle, apply the
   [Testing Value Gate](../.agents/skills/testing-value-gate/SKILL.md), and
   update its documentation.
5. Review the result and evidence before cycle closure. Before human review,
   use the [PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop).
   Use it again after pushing changes to a reviewed pull request. Record every
   finding and its outcome in the pull request description.

Small housekeeping work needs no spec or plan. It still needs proportionate
brainstorming, human approval before implementation, and review. The roadmap
row and pull request can carry its record.

## Research and eval evidence

Store research notes and verdicts in
`docs/research/YYYY-MM-DD-<topic>.md`. Link them from the relevant roadmap
row, spec, plan, or ADR. If research finds promising unscheduled work, open a
GitHub issue with a link to the research document.

An exploratory screen needs a short research note. Record the inputs, what the
run showed, and the run count. It needs no spec, plan, or preregistration. Do
not use an exploratory screen for a comparative claim or product decision.

A run that decides a product change or comparative claim needs
preregistration before the run starts. Record the arms, run count,
measurements, and decision rule. Do not change these values afterward to get a
preferred result.

Include these items in each applicable eval record:

- Dataset or suite name, version, source, and license.
- Model, provider, worker revision, prompts, and relevant configuration.
- Harness and grader revisions.
- Run count, seeds when applicable, and environment.
- Baseline, comparison arms, metrics, and decision rule.
- Links to raw run artifacts and their retention location.
- Cost and latency when they affect the decision.

Before you add suites or transcripts, make sure that the dataset license
permits redistribution. Review the sensitive-content requirements too.

## Glossary maintenance

Keep [the glossary](glossary.md) as the single reader-facing glossary for
project-specific or potentially ambiguous terms. Keep each definition to one
or two sentences, link other glossary terms inside a definition, and list
forbidden aliases when that prevents confusion. Surface conflicts with
existing definitions, compare terms against current code and records, and
update the glossary as soon as a term is resolved. Do not put specs, plans, or
implementation details in the glossary.

## Archive behavior

Keep each closed cycle row in `docs/roadmap.md` with its evidence links. Record the
close date in the cycle Status cell. Do not archive rows one at a time. If a
completed phase is closed and the main roadmap becomes too long, move that
phase into `docs/roadmap/archive.md`. Link the archive from `docs/roadmap.md`.

Give each plan a `- Status: active` line at creation. Keep the plan in
`docs/plans/` during implementation. When implementation is completed for the
cycle pull request, change the plan status to `closed` or `superseded`. Add a
short `## Result` section and move the plan to `docs/plans/archive/`. If review
changes the cycle before merge, update the `## Result` section in place
instead of appending a commit log. Keep research and ADRs in their normal
locations.

Update every link that points to a moved file. Make sure that the relative
links inside it still resolve.

## Close a feature cycle

At branch completion, use the Superpowers `finishing-a-development-branch`
skill. Do the closure edits in the final pre-merge commit of the cycle pull
request. That closes the cycle in one pull request without a second post-merge
commit.

Before you merge the pull request:

1. Set the cycle status to `closed` with the close date in `docs/roadmap.md`,
   and update the `Now` section.
2. Link the pull request URL and supporting evidence in the `Records` cell.
3. Update the documentation and glossary terms introduced by the cycle.
4. Write or update the plan `## Result` and move the completed plan to
   `docs/plans/archive/` when a plan exists.
5. Make sure that every claim has supporting evidence.
6. Apply the [Testing Value Gate](../.agents/skills/testing-value-gate/SKILL.md)
   and do the project checks that apply to the change.

Cycle closure does not publish a package or prove release readiness. A
release cycle must define and complete its own publication checks.

## Process retrospective

Hold a process retrospective after the first three closed cycles. Review
roadmap accuracy, cycle size, document usefulness, evidence links, and process
overhead. Record decisions and adjust the process through a reviewed change.
