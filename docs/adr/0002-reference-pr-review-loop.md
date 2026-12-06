# 2026-12-06 - Reference the public PR review loop

## Decision

Use the public
[`pr-review-loop` skill](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop)
without a local copy. Agents use it before human review on an open pull request
and after pushing changes to a reviewed pull request.

## Context & Rationale

The project needs fresh review evidence without maintaining a vendored skill.
[PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4) contains the proposal
and review.

The public skill links from [contributor instructions](../../AGENTS.md) and the
[feature-cycle workflow](../sdd.md#feature-cycle-workflow). The pull request
description records every finding and its outcome.

### Options Considered

A vendored copy works without network access but requires manual re-imports
and provenance updates. The public source removes that maintenance, so the
user replaced the earlier vendored copy with a direct reference.

## Impact & Next Steps

- Keep `.agents/skills/pr-review-loop` absent and the public reference in the
  contributor instructions and SDD.
- Keep the PR review loop definition in the [root glossary](../../GLOSSARY.md).
- Make sure that the public skill URL resolves and local links resolve. Use
  `git diff --check`. Do not add automated tests for skill references or
  document text.
