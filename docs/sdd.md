# Spec-driven development

This file defines how Satyrn Evals plans, tracks, documents, and reviews work.
If this file disagrees with a spec or plan, this file governs.
Use the [glossary](glossary.md) for project-specific or potentially ambiguous
terms. Obey the [documentation language rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language)
for every project document.

## Records and tracking

Each record has one purpose:

| Record | Purpose |
| --- | --- |
| [GitHub Milestones](https://github.com/satyrn-ai/satyrn-evals/milestones) | Roadmap of undated groups of related feature cycles and closed milestone archive |
| [GitHub Issues](https://github.com/satyrn-ai/satyrn-evals/issues) | Individual feature cycles, discussions, problem reports, or unscheduled ideas, when the user asks to file them |
| GitHub pull request | Implementation and review for one feature cycle |
| `docs/specs/` | Designs for product behavior and public contracts |
| User documentation in `docs/` | Public pages that explain how to use Satyrn Evals |
| `docs/plans/` | Implementation plans for work that needs them |
| `docs/research/` | Investigations, eval screens, and verdicts |
| [Architecture decision records](adr/README.md) | Durable cross-cycle decisions |
| [Glossary](glossary.md) | Project-specific or potentially ambiguous terms |

Link each feature-cycle pull request to its GitHub issue with `Closes #N`.
Link supporting specs, plans, research, and ADRs from the issue or pull
request.

## Roadmap and feature cycles

The [GitHub Milestones page](https://github.com/satyrn-ai/satyrn-evals/milestones)
is the project roadmap. A GitHub milestone is an undated group of related
feature cycles that share a goal or common brainstorming. Do not treat a
milestone as a schedule or add a due date unless a release needs one.

A feature cycle is one GitHub issue that delivers one bounded result. The
result can be a product change, research verdict, infrastructure change, or
housekeeping outcome. One cycle must fit one reviewable pull request.

Standalone GitHub issues without a milestone are permitted for unscheduled
ideas or one-off work that does not need a group, when the user asks to file
them.

Use native GitHub state instead of custom status labels:

- An open issue without a linked pull request is proposed work.
- An open issue with a linked pull request is work in flight.
- Merging a pull request with `Closes #N` closes the issue and the cycle.
- Close a GitHub milestone when all its issues close.

Do not duplicate GitHub issue or milestone state in repository files.

## Deferred issue filing

Do not create GitHub issues until the user asks. Record proposed cycles,
findings, and follow-ups in the local report or research record. Keep the
proposed title, problem, required result, and related records there. File the
issues later when the user requests it.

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
3. Write or draft the user documentation from the spec. Put it in `docs/` and
   add it to `nav` in `zensical.toml`. When the cycle changes no user-facing
   behavior, record that fact in the spec, plan, or local report.
4. Write a plan when the work has dependent steps, substantial risk, external
   effects, or an uncertain implementation path. Put it in
   `docs/plans/YYYY-MM-DD-<topic>.md`. The plan includes the user documentation
   work.
5. Implement one bounded cycle, apply the
   [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md), and
   update its documentation.
6. Review the result, user documentation, and evidence before cycle closure.
   Before human review, use the
   [PR review loop](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop).
   Use it again after pushing changes to a reviewed pull request. Record every
   finding and its outcome in the pull request description.

Small housekeeping work needs no spec or plan. It still needs proportionate
brainstorming, human approval before implementation, and review. The GitHub
issue and pull request can carry its record. If the work changes user-facing
behavior, it also needs the user documentation step.

## User documentation

User documentation is the public material in `docs/` that explains how to use
Satyrn Evals. It is not a spec, plan, research note, or ADR.

Write or draft the user documentation after the spec and before the plan. Use
the spec to state the behavior the user will see. The draft makes the proposed
behavior concrete before the plan divides it into tasks.

After implementation, update the user documentation to match the result. Make
sure that every new public page is in `nav` in `zensical.toml` and that the
strict site build passes.

When a cycle changes no user-facing behavior, record that fact in the spec,
plan, or local report. Do not write a placeholder page.

Related: [user documentation between spec and plan](adr/0008-write-user-documentation-between-spec-and-plan.md).

## Research and eval evidence

Store research notes and verdicts in
`docs/research/YYYY-MM-DD-<topic>.md`. Link them from the relevant GitHub
issue, pull request, spec, plan, or ADR. If research finds promising
unscheduled work, record it in the research note. File a GitHub issue later
when the user asks.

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
or two sentences. Link other glossary terms inside a definition, and list
forbidden aliases when that prevents confusion. Surface conflicts with
existing definitions, compare terms against current code and records, and
update the glossary as soon as a term is resolved. Do not put specs, plans, or
implementation details in the glossary.

## Archive behavior

Closed GitHub milestones and closed GitHub issues form the roadmap archive.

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
skill. Link the cycle pull request to its GitHub issue with `Closes #N` so
merge closes the cycle automatically.

Before you merge the pull request:

1. Include `Closes #N` and links to supporting evidence in the pull request
   description.
2. Update the documentation and glossary terms introduced by the cycle.
3. Write or update the plan `## Result` and move the completed plan to
   `docs/plans/archive/` when a plan exists.
4. Make sure that every claim has supporting evidence.
5. Apply the [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
   and do the project checks that apply to the change.

Close the GitHub milestone when all its issues close. Cycle closure does not
publish a package or prove release readiness. A release cycle must define and
finish its own publication checks.

## Process retrospective

Hold a process retrospective after the first three closed cycles. Review
milestone accuracy, cycle size, document usefulness, evidence links, and
process overhead. Record decisions and adjust the process through a reviewed
change.
