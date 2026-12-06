# PR review loop integration design

- Status: approved
- Date: 2026-12-06
- Pull request: [satyrn-evals#4](https://github.com/satyrn-ai/satyrn-evals/pull/4)

## Intent

Give compatible agents a local review-loop skill. Require fresh review
evidence before human review and after changes to a reviewed pull request.

## Decisions

Copy the complete `pr-review-loop` skill to
`.agents/skills/pr-review-loop/`. Keep the seven source files unchanged. The
source is the user's skill configuration at
`/home/roche/.pi/agent/skills/pr-review-loop`. The import date is 2026-12-06.

Link the skill from `AGENTS.md` and the feature-cycle workflow in
`docs/sdd.md`. Agents use it before human review on an open pull request.
They use it again after pushing changes to a reviewed pull request. The pull
request description records every finding and its outcome.

Add only new or potentially ambiguous terms to `docs/GLOSSARY.md`. Keep the
PR review loop definition because the term has a specific project workflow.

## Alternatives

An external repository reference reduces local maintenance. The user
selected a vendored copy instead. A `.pi/skills/` location serves Pi only,
so the cross-client `.agents/skills/` location is preferred.

## Verification

Compare the vendored files with the source directory. Make sure that the new
local links resolve and the required workflow text exists. Use
`git diff --check`. Do not add automated tests for static skill files or
document text.
