# Architecture decision records

An architecture decision record (ADR) records a decision that affects several
feature cycles. Use an ADR for a decision such as the eval framework, the
run-record schema, or the grading contract. Keep a feature-local decision in
its research document or spec.

## File rules

Store each ADR as `docs/adr/NNNN-short-title.md`. Use four sequential digits
and a short lowercase title with hyphens. Copy [the template](template.md) to
start a new ADR.

Every ADR has a status, a date, and links to related research, roadmap rows,
and ADRs. The permitted statuses are:

- `proposed`: The decision needs review.
- `accepted`: The decision governs current work.
- `superseded`: A later ADR replaced the decision.

Do not create a numbered ADR before a real decision exists. The template is
not an ADR.

## Replace a decision

1. Create a new ADR with the `accepted` status and a link to the old ADR.
2. Change the old ADR to the `superseded` status and add a link to the new ADR.
3. Keep both ADRs as historical records.

The two-way links let a reader move between the old and new decisions. Do not
erase the old decision or its consequences.

## Review

Get human approval before an ADR becomes `accepted`. Record evidence in a
linked research document when the decision depends on eval results. Keep the
ADR short and put detailed evidence in that research document.
