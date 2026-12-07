# Architecture decision records

An architecture decision record (ADR) records a decision that affects several
feature cycles. Use an ADR for a decision such as the eval framework, the
run-record schema, or the grading contract. Keep a feature-local decision in
its research document or spec. Do not create an ADR for a correction to a
proposal that is still under review. Update the existing record instead.

## File rules

Store each ADR as `docs/adr/NNNN-short-title.md`. Use four sequential digits
and a short lowercase title with hyphens. Copy [the template](template.md) to
start a new ADR.

Put the proposal date in the document title. Link related research, roadmap
rows, and ADRs when they exist. Do not create a numbered ADR before a real
decision exists. The template is not an ADR.

## Propose and approve

An ADR in an open pull request is a proposal. Review the decision and its
evidence in that pull request. Merging the pull request into `main` approves
the ADR. Do not add a status field or a separate acceptance step.

A closed, unmerged pull request is not an approved ADR. Keep rejected proposals
in the pull request history.

## Replace a decision

1. Open a pull request with a new ADR that links to the old ADR.
2. In the same pull request, add a `## Superseded by` section to the old ADR
   with a link to the new ADR.
3. Merge the pull request to approve the replacement. Keep both ADRs as
   historical records.

Do not erase the old decision or its consequences.

## Evidence

Link a research document when the decision depends on eval results. Keep the
ADR short and put detailed evidence in that research document.
