# 2026-12-06 - Track deferred work in GitHub issues

## Decision

Use unscheduled open GitHub issues as the backlog. Give each backlog issue a
Deferred outcome section and a Reopen condition section. When work is
scheduled, link the same issue from its roadmap cycle.

Record cycle status only in the roadmap row. Do not duplicate status in
frontmatter or generate the roadmap from another record. When a complete phase
closes, move its rows into `docs/roadmap/archive.md` and link that archive from
the roadmap.

## Context & Rationale

A repository backlog duplicates GitHub issues and creates another record to
maintain. Existing unscheduled issues already represent deferred work. Paul
Everitt recommended GitHub issues during the review of
[PR #4](https://github.com/satyrn-ai/satyrn-evals/pull/4).

Research that reveals promising work creates or updates a backlog issue. The
issue links to the research and states the reopen condition. Scheduling the
work adds the issue link to the roadmap instead of creating another backlog
record.

### Options Considered

A backlog table with linked research documents separates data from process but
still duplicates GitHub issues. Frontmatter with a generated roadmap was
rejected because the approach was brittle in earlier use. Separate historical
roadmaps for each phase were rejected in favor of one linked archive.

## Impact & Next Steps

- Remove `BACKLOG.md` and update contributor and process links.
- Track AgentClinic migration in
  [issue #5](https://github.com/satyrn-ai/satyrn-evals/issues/5).
- Keep cycle status in `ROADMAP.md` and closed phases in
  `docs/roadmap/archive.md` when archiving becomes necessary.
- Make sure that issue #5 retains its deferred outcome and reopen condition.
  Make sure that local links resolve. Use `git diff --check`. Do not add
  automated tests for this static process change.
