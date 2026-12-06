# PR review loop integration design

- Status: approved
- Date: 2026-12-06
- Pull request: [satyrn-evals#4](https://github.com/satyrn-ai/satyrn-evals/pull/4)

## Intent

Give agents access to the review-loop skill without maintaining a local copy.
Require fresh review evidence before human review and after changes to a
reviewed pull request.

## Decisions

Reference the public
[`pr-review-loop` skill](https://github.com/rochecompaan/pi-config/tree/main/skills/pr-review-loop)
in `rochecompaan/pi-config`. Do not keep a copy in this repository. Agents use
the upstream skill before human review on an open pull request and after
pushing changes to a reviewed pull request.

Link the public skill from `AGENTS.md` and the feature-cycle workflow in
`docs/sdd.md`. The pull request description records every finding and its
outcome.

The glossary defines PR review loop because the term has a specific project
workflow.

## Alternatives

A vendored copy works without network access but requires manual re-imports
and provenance updates. The public source removes that maintenance, so the
user replaced the earlier vendored copy with a direct reference.

## Verification

Make sure that the public skill URL resolves. Make sure that
`.agents/skills/pr-review-loop` does not exist and that no project file links
to it. Make sure that local links resolve and the required workflow text
exists. Use `git diff --check`. Do not add automated tests for skill references or
document text.
