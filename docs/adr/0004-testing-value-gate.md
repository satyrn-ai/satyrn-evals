# 2026-12-06 - Apply a Testing Value Gate

## Decision

Use automated tests by default for production behavior, bug fixes, reusable
logic, parsing and validation, API contracts, error handling,
security-sensitive behavior, and regressions. Apply the Testing Value Gate in
[contributor instructions](../../AGENTS.md#testing-value-gate) before adding a
test. Use direct verification for static records.

## Context & Rationale

The PR used the Testing Value Gate phrase before a project record defined it.
The user's global `AGENTS.md` supplies the policy. Its four questions cover
behavioral proof, regression value, maintainer benefit, and maintenance cost.

Do not add tests that only restate static configuration, dependency versions,
workflow YAML, document text, or one-off script structure. Use the appropriate
direct command instead and state the verification performed.

### Options Considered

Removing the Testing Value Gate phrase from the PR avoids defining the policy.
The user chose to add the policy instead. Tests for document text were rejected
because direct document verification gives enough evidence without the
maintenance cost.

## Impact & Next Steps

- Keep the four gate questions, default test policy, and direct-verification
  exclusions in `AGENTS.md`.
- State the direct commands when a change does not need a new test.
- Make sure that local links resolve. Use `git diff --check`. Do not add
  automated tests for this static process change.
