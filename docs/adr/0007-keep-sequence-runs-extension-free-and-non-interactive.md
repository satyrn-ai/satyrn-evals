# 2026-12-25 - Keep sequence runs extension-free and non-interactive

## Decision

All sandboxed trials, including prompt sequence trials, run with skills,
extensions, prompt templates, context files, themes, approvals, and MCP
disabled. A case cannot enable them. Pi uses only `read`, `bash`, `edit`, and
`write` with thinking off, and a case cannot add a tool. Timeouts stay in
`AgentSpec`: each Pi prompt command has 600 seconds, and the single
`satyrn-agent` sequence command has 1200 seconds.

This decision governs the agent command contract and the sandbox policy for
all eval trials.

## Context & Rationale

A prompt sequence case needs several prompts in one persistent agent session.
A permission to add skills or extensions to a case can also widen what a case
executes inside the sandbox, and it can make trial evidence harder to compare.
The current sandbox has a fixed tool list and no approval channel. It is
non-interactive, so a tool that waits for approval cannot run. The full design
is the
[prompt sequence policy](../specs/2026-12-25-prompt-sequence-policy-design.md).
[Issue #60](https://github.com/satyrn-ai/satyrn-evals/issues/60) records this
cycle.

### Options Considered

- Permit case-supplied skills and extensions: rejected because a case could
  widen the sandbox and the evidence contract without a separate review.
- Enable interactive approvals: rejected because eval trials run without a
  human operator and the sandbox has no approval channel.

## Impact & Next Steps

- Sequence and single-prompt cases use the same fixed Pi flags and tool list.
- A later cycle that adds skills or extensions needs a new ADR and sandbox
  review.
- The timeout rule stays with `AgentSpec`. A case cannot declare a timeout.
- The operator guide describes sequence authoring and the retained per-prompt
  artifacts.

## Superseded by

[ADR 0012](0012-allow-declared-case-agent-inputs.md) replaces the blanket extension-free rule with declared case agent inputs and keeps the timeout rule.
