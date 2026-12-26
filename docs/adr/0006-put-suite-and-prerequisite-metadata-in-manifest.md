# 2026-12-25 - Put suite and prerequisite metadata in the manifest

## Decision

The case manifest owns the optional `suite` name and the optional `requires`
prerequisite case id of a case. The case record does not hold these fields.
A prerequisite must be an approved case in the manifest and cannot be the case
itself. The single-case commands still run one case alone, and the
`list-cases --suite NAME` command lists the cases of one suite.

This decision governs the case manifest and the case selection commands.

## Context & Rationale

The manifest stored only case ids, content hashes, the approver, and the
publication state. A caller could not select a suite or find task order without
parsing case ids. The workshop suite needed a manual id choice and its phase
relationship existed only in prose.

The manifest is already the approved list of cases. Suite membership and a
prerequisite are approval and selection metadata, not task content. Putting
them in the manifest keeps published case ids and content hashes stable. The
full rule is in the
[case format design](../specs/2026-12-13-eval-case-format-design.md#manifest-and-approval).
[Issue #65](https://github.com/satyrn-ai/satyrn-evals/issues/65) records this
cycle.

### Options Considered

- Put suite and prerequisite fields in `case.yaml`: rejected because every
  existing case edit would change its content hash and require a new approval.
- Use a separate suite file: rejected because it would add another record that
  must agree with the manifest for ordering and approval.

## Impact & Next Steps

- `ManifestEntry` gains optional `suite` and `requires` fields.
- `Registry.suite` returns the entries of one suite in manifest order.
- `satyrn-evals list-cases --suite NAME` prints the case ids of one suite.
- The workshop manifest entries declare the `agentclinic-workshop` suite and
  their ordered prerequisites. Published cases stay unchanged.
- A later change to the grouping contract needs a new ADR that supersedes this
  one.
