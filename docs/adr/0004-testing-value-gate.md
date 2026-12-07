# 2026-12-06 - Apply a Testing Value Gate

## Decision

Use automated tests by default for production behavior, bug fixes, reusable
logic, parsing and validation, API contracts, error handling,
security-sensitive behavior, and regressions. Apply the project-local
[Testing Value Gate](../../.agents/skills/testing-value-gate/SKILL.md) before
adding a test. Use direct verification for static records.

## Context & Rationale

The PR used the Testing Value Gate phrase before a project record defined it.
The user's global `AGENTS.md` supplies the policy. Its four questions cover
behavioral proof, regression value, maintainer benefit, and maintenance cost.

Paul Everitt recommended a project-local skill to keep `AGENTS.md` concise.
The contributor instructions link to the skill instead of duplicating it.

Do not add tests that only restate static configuration, dependency versions,
workflow YAML, document text, or one-off script structure. Use the appropriate
direct command instead and state the verification performed.

### Options Considered

Keeping the full policy in `AGENTS.md` makes the instruction index verbose.
Removing the Testing Value Gate phrase avoids defining the policy but loses a
useful maintenance rule. Tests for document text were rejected because direct
document verification gives enough evidence without the maintenance cost.

## Impact & Next Steps

- Keep the four gate questions, default test policy, and direct-verification
  exclusions in `.agents/skills/testing-value-gate/SKILL.md`.
- Keep a link to that skill in `AGENTS.md`.
- State the direct commands when a change does not need a new test.
- Make sure that local links resolve. Use `git diff --check`. Do not add
  automated tests for this static process change.
