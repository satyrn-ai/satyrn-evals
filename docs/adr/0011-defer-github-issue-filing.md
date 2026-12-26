# 2026-12-26 - Defer GitHub issue filing until the user asks

## Decision

Do not create GitHub issues until the user asks. Record proposed cycles,
findings, and follow-ups in the local report or research record. File the
issues later when the user requests it.

## Context and rationale

The local integration work does not have a remote review or issue cycle. An
issue filed during local work can make the tracker look current while the
branch and report hold the real evidence. It can also split one record across
two places before the cycle is ready to publish.

The local report keeps the proposed title, problem, required result, tests, and
related commit together. The user can decide when the issue set is ready for
GitHub.

Related records: [development process](../sdd.md). The local integration
report stays outside this repository.

### Options considered

- File an issue for each local cycle: rejected because it splits the record and
  creates tracker state before the user wants it.
- Keep no record until filing: rejected because the required result and
  evidence are lost.
- Record the proposed issue in the local report and file it later when the
  user asks. This option is chosen because it preserves the record without
  creating tracker state early.

## Impact and next steps

- Follow [deferred issue filing](../sdd.md#deferred-issue-filing).
- Record each proposed issue with its title, problem, required result, tests,
  and related commits.
- File the issues later when the user asks.
- Replace this decision through a new ADR that supersedes it.
