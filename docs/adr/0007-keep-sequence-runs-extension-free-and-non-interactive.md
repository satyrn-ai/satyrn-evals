# 2026-12-25 - Keep sequence runs extension-free and non-interactive

## Decision

All sandboxed trials, including prompt sequence trials, run with skills,
extensions, prompt templates, context files, themes, approvals, and MCP
disabled. A case cannot enable them. Pi uses only `read`, `bash`, `edit`, and
`write` with thinking off, and a case cannot add another tool to either
agent. Timeouts stay in `AgentSpec`: 600 seconds for each
Pi prompt command and 1200 seconds for the single `satyrn-agent` sequence
command.

This decision governs the agent command contract and the sandbox policy for
all eval trials.

## Context & Rationale

The workshop sequence cases need several prompts in one persistent agent
session. Allowing an author to add skills or extensions would also widen what
a case can execute inside the sandbox and would make trial evidence harder to
compare. The current sandbox has a fixed tool list and no approval channel.
It is non-interactive, so a tool that waits for approval cannot run. The full
design is the [prompt sequence policy](../specs/2026-12-25-prompt-sequence-policy-design.md).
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
- The timeout rule stays with `AgentSpec`; a case cannot declare a timeout.
- The operator guide describes sequence authoring and the retained per-prompt
  artifacts.
