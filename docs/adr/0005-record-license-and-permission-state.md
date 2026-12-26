# 2026-12-25 - Record license and permission state

## Decision

Every case records its source license state in `provenance.json` and its
publication state in `cases/manifest.json`. The loader refuses a published
case that lacks license text or an explicit permission record. A local
prototype stays in the manifest with `publication: local-only` and a pending
permission state.

This decision governs every case in this repository.

## Context & Rationale

The case loader accepted any string in the `license` field, including
`Unlicensed`. The manifest recorded only the approver and the content hash. A
local prototype could pass the proof and look approved without a
redistribution right. The review checklist required the reviewer to check the
license, but the case files did not show the result.

The workshop cases have no source license. They must stay usable for local
prototype work and must not look published. The full rule is in the
[case format design](../specs/2026-12-13-eval-case-format-design.md#provenance-and-redaction).
[Issue #63](https://github.com/satyrn-ai/satyrn-evals/issues/63) records this
cycle.

### Options Considered

- Keep the license string and add a review note only: rejected because the
  manifest does not show the checked evidence and the loader cannot enforce it.
- Remove every local prototype from the manifest: rejected because the
  prototype must stay runnable on a local host while its permission is
  pending.

## Impact & Next Steps

- `provenance.license` is an object with a `status`, `identifier`, `text`, and
  `reference` as the status requires.
- `ManifestEntry.publication` is `published` or `local-only` and defaults to
  `published`.
- The loader checks the license text file and refuses a published case that is
  not `licensed` or `permission-granted`.
- Existing cases record the new fields. The workshop cases are `local-only`
  with `permission-pending`.
- A later change to these states needs a new ADR that supersedes this one.
