# Testing Value Gate design

- Status: approved
- Date: 2026-12-06
- Pull request: [satyrn-evals#4](https://github.com/satyrn-ai/satyrn-evals/pull/4)

## Intent

Define the Testing Value Gate used by the project's verification rules. Use
automated tests where they prove valuable behavior and direct verification for
static records.

## Decisions

Add the Testing Value Gate from the user's global `AGENTS.md` to the project
`AGENTS.md`. Keep its four questions about behavioral proof, regression value,
maintainer benefit, and maintenance cost.

Use automated tests by default for production behavior, bug fixes, reusable
logic, parsing and validation, API contracts, error handling,
security-sensitive behavior, and regressions.

Do not add tests that only restate static configuration, dependency versions,
workflow YAML, document text, or one-off script structure. Use the appropriate
direct command instead and state the verification used.

## Alternatives

Removing the Testing Value Gate phrase from the PR avoids defining the policy.
The user chose to add the policy instead. Tests for document text were rejected
because direct document checks give enough evidence without the maintenance
cost.

## Verification

Make sure that `AGENTS.md` contains the four gate questions, the default test
policy, and the direct-verification exclusions. Make sure that local links
resolve. Use `git diff --check`. Do not add automated tests for this static
process change; state the direct commands used.
