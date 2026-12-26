# 2026-12-26 - Write user documentation between spec and plan

## Decision

Every feature cycle writes or drafts user documentation between the spec and
the plan, then updates it after implementation. User documentation is the
public material in `docs/` that explains how to use Satyrn Evals.

## Context and rationale

The feature-cycle workflow wrote specs and plans before it wrote user
documentation. The implementation step then updated documentation after the
fact. This delayed the reader view of the change and let the plan divide work
without a user-facing description of the result.

Writing the user documentation from the spec makes the proposed behavior
concrete before the plan. The plan can then include the documentation work. The
update after implementation makes sure that the public page matches the
shipped behavior.

Related records: [development process](../sdd.md),
[ADR 0004](0004-publish-project-records.md).

### Options considered

- Keep the current process: rejected because user documentation comes after the
  plan and the implementation.
- Write user documentation only after implementation: rejected because the plan
  and the review cannot see the user-facing change early.
- Write or draft user documentation between the spec and the plan, then update
  it after implementation. This option is chosen because the draft informs the
  plan and the update keeps the page accurate.

## Impact and next steps

- Each feature cycle includes the user documentation step in
  [the feature-cycle workflow](../sdd.md#feature-cycle-workflow).
- The plan includes the user documentation tasks and the update after
  implementation.
- When a cycle changes no user-facing behavior, the spec, plan, or local report
  records that fact instead of a placeholder page.
- Add each public page to `nav` in `zensical.toml`. Run the strict site build
  before review.
- Replace this decision through a new ADR that supersedes it.
