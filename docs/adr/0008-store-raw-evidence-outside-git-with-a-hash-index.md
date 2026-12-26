# 2026-12-25 - Store raw evidence outside Git with a hash index

## Decision

Raw trial evidence and large local evidence directories stay outside Git. Use
`satyrn-evals evidence-index` to write a local JSON Lines manifest with the
relative path, size, and SHA-256 of every regular file below the evidence root.
Keep the raw root while its research record is open, then retain the research
record and selected hashed excerpts and remove a raw root that no record names.
Localpowers and Satyrn Evals use the same rule.

## Context & Rationale

Raw Pi transcripts, full prompts, and large trial output can contain private
data or host paths and are too large for Git. Without an index or retention
rule, evidence can be lost, duplicated, or committed by accident. The AI Dev
Workshop evidence index and local manifest already use the same `path`, `size`,
and `sha256` line shape. The full rule is the
[raw evidence index design](../specs/2026-12-25-raw-evidence-index-design.md)
and issue [#73](https://github.com/satyrn-ai/satyrn-evals/issues/73).

### Options Considered

- Commit manifests to Git: rejected because a manifest can reveal private file
  names and is only useful with the local raw root.
- Add timestamped automatic deletion: rejected because a retention decision
  needs the research record and operator review.

## Impact & Next Steps

- `satyrn-evals evidence-index` writes local manifests and refuses output inside
  the indexed root.
- The operator guide states the shared retention rule.
- Localpowers records the same policy in its raw evidence rules.
- A later change to the policy needs a new ADR that supersedes this one.
