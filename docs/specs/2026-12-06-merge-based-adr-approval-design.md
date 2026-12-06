# Merge-based ADR approval design

- Status: approved
- Date: 2026-12-06
- Pull request: [satyrn-evals#4](https://github.com/satyrn-ai/satyrn-evals/pull/4)

## Intent

Use the pull request as the ADR proposal and its merge as approval. Remove
the separate status workflow and simplify the ADR template.

## Decisions

An ADR in an open pull request is a proposal. Merging that pull request into
`main` approves the ADR. A closed, unmerged pull request is not an approved
ADR. The ADR files carry no status field.

Keep the existing `docs/adr/NNNN-short-title.md` filenames. The template puts
the proposal date in the title and uses Decision, Context & Rationale, optional
Options Considered, and Impact & Next Steps sections.

A replacement ADR and the old ADR's Superseded by link change in the same pull
request. Merging that pull request approves the replacement.

Convert ADR 0001 to the new template. Its presence in unmerged PR #4 makes it
a proposal; the merge will approve it.

## Alternatives

Explicit proposed, accepted, and superseded statuses duplicate the pull
request state and can claim acceptance before merge. Date-based filenames
match the handbook but cause unnecessary path changes in this repository.

## Verification

Make sure that the ADR guide defines merge as approval. Make sure that the
template and ADR 0001 have no status field and use the new sections. Make sure
that local links resolve. Use `git diff --check`. Do not add automated tests for
document text or static process rules.
