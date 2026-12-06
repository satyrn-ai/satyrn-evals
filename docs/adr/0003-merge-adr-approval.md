# 2026-12-06 - Approve ADRs by merging their pull requests

## Decision

An ADR in an open pull request is a proposal. Merging that pull request into
`main` approves the ADR. A closed, unmerged pull request is not an approved
ADR. ADR files carry no status field.

## Context & Rationale

The engineering handbook uses lightweight pull-request decisions. Explicit
statuses duplicate pull-request state and can claim acceptance before merge.

Keep the existing `docs/adr/NNNN-short-title.md` filenames. The
[template](template.md) puts the proposal date in the title and uses Decision,
Context & Rationale, optional Options Considered, and Impact & Next Steps
sections.

### Options Considered

Explicit proposed, accepted, and superseded statuses duplicate pull-request
state. Date-based filenames match the handbook but cause unnecessary path
changes in this repository.

## Impact & Next Steps

- ADR 0001 and the ADRs in unmerged PR #4 are proposals until that pull request
  merges.
- Put a replacement ADR and the old ADR's Superseded by link in the same pull
  request. Merging that pull request approves the replacement.
- Keep the normative rule in the [ADR guide](README.md) and the simplified
  [template](template.md).
- Make sure that ADR files have no status field and local links resolve. Use
  `git diff --check`. Do not add automated tests for document text or static
  process rules.
