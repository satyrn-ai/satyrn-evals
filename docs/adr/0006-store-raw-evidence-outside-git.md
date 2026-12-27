# 2026-12-25 - Store raw evidence outside Git

## Decision

Do not commit raw trial evidence or large local evidence directories to Git.

There is no permanent retention strategy yet. Until there is one, operators
keep raw evidence on a best-effort basis, and a research record must not
depend on raw evidence staying available. Put the results and sanitized
excerpts that support a conclusion in the record itself.

This decision governs raw evidence for all eval trials and research records.

## Context & Rationale

Raw Pi transcripts, full prompts, and large trial output can hold private data
or host paths. They are also too large for Git. Operators use different
machines and disks, and no shared storage exists for raw evidence yet. A rule
that depends on local raw files can lose its evidence when a disk fails. This
decision states only the rule that operators can obey at this time. The
[operator guide](../run-evals.md#raw-evidence-retention) is where an operator
reads the rule. [Issue #73](https://github.com/satyrn-ai/satyrn-evals/issues/73)
records this cycle.

### Options Considered

- Commit raw evidence to Git: rejected because raw files can hold private data
  and are too large.
- Require a permanent local retention rule now: rejected because no shared
  storage decision exists yet.

## Impact & Next Steps

- Raw trial evidence and large local evidence directories stay outside Git.
- A research record holds the results and sanitized excerpts that support a
  conclusion.
- The operator guide states the same rule.
- A later decision on shared storage can set a permanent retention policy.
  [Issue #73](https://github.com/satyrn-ai/satyrn-evals/issues/73) keeps the
  related index work.
- A later change to this policy needs a new ADR that supersedes this one.
