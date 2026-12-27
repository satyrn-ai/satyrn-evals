# 2026-12-25 - Store raw evidence outside Git with a hash index

## Decision

Raw trial evidence and large local evidence directories stay outside Git. A
local JSON Lines manifest records the `path`, `size`, and `sha256` of every
regular file below a raw evidence root. Keep the raw root while its research
record is open. Then keep the research record and selected sanitized hashed
excerpts, and remove a raw root that no other record names. Localpowers and
Satyrn Evals use the same rule.

This decision governs the retention of raw evidence for all eval trials and
research records.

## Context & Rationale

Raw Pi transcripts, full prompts, and large trial output can hold private data
or host paths, and they are too large for Git. Without a manifest for a raw root
and a retention rule, an operator can lose, duplicate, or commit evidence by
accident. Two records can also state the same rule in different words. The
[operator guide](../run-evals.md#raw-evidence-index-and-retention) is where an
operator reads the rule. The Localpowers raw evidence policy and the AI Dev
Workshop evidence index already use the same `path`, `size`, and `sha256` line
shape. [Issue #73](https://github.com/satyrn-ai/satyrn-evals/issues/73) records
this cycle.

### Options Considered

- Commit manifests to Git: rejected because a manifest can reveal private file
  names and is only useful with the local raw root.
- Add timestamped automatic deletion: rejected because a retention decision
  needs the research record and operator review.

## Impact & Next Steps

- The operator guide states the shared retention rule.
- Localpowers records the same rule in its raw evidence policy.
- A later change adds the command that writes a manifest for a raw root. See
  [issue #73](https://github.com/satyrn-ai/satyrn-evals/issues/73).
- A later change to the policy needs a new ADR that supersedes this one.
