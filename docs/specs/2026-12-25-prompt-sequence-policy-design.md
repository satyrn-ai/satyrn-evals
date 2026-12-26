# Prompt sequence policy

- Status: implemented
- Date: 2026-12-25
- Issue: [satyrn-evals#60](https://github.com/satyrn-ai/satyrn-evals/issues/60)
- Related: [case format design](2026-12-13-eval-case-format-design.md),
  [harness design](2026-12-13-eval-harness-design.md), and
  [ADR 0007](../adr/0007-keep-sequence-runs-extension-free-and-non-interactive.md).

## Purpose

A case can state one instruction or an ordered prompt sequence. A sequence
case must run each prompt in order in one agent session, keep the state
between prompts, and retain evidence for each prompt. The sandbox contract
disables skills, extensions, prompt templates, context files, approvals, and
MCP. This design states that policy and the timeout rule for a sequence.

## Current behavior

`inputs.prompts` names a directory of Markdown files. The loader sorts the
files by name and keeps their text in order. A trial writes the joined text to
`instruction.md` and keeps each prompt at `prompts/NN.md`.

Pi runs one command for each prompt. The commands share one session directory
and the session id `eval`, and no command passes `--no-session`. Each prompt
command writes its own response trace at `agent.trace.NN.jsonl`. The trial
combines these files into `agent.trace.jsonl`. The first prompt that fails
stops the sequence.

The Pi command always uses the frozen flags `--no-extensions`, `--no-skills`,
`--no-prompt-templates`, `--no-themes`, `--no-context-files`, `--no-approve`,
and `--no-mcp`. It uses only the tools `read`, `bash`, `edit`, and `write` and
turns thinking off. A case has no field for skills, extensions, or approvals.

The deterministic substitute agent runs one command for each prompt. The
model-free tests use it to prove the sequence command contract without a model.

## Policy

### Skills, extensions, and approvals

1. Every sandboxed sequence run disables skills, extensions, prompt templates,
   context files, themes, approvals, and MCP. A case cannot enable them.
2. Pi uses the fixed tool list `read`, `bash`, `edit`, and `write`. The
   sandbox limits file access to the copied workspace, scratch space, and
   declared tool paths. A case cannot add a tool.
3. A run is non-interactive. A tool or action that needs approval is not
   available. A future cycle can add an explicit selection policy and sandbox
   review after it records the evidence for that change.
4. The same policy applies to a single-prompt case. A sequence does not widen
   the agent grants.

### Timeouts

1. A case holds no timeout field. The timeout is part of `AgentSpec`.
2. Pi runs each prompt as one command with the agent timeout, 600 seconds. A
   prompt that times out or exits non-zero stops the sequence. Later prompts do
   not run.
3. The public record reports the merged agent result and the exit code of the
   failing prompt for a failed sequence.

### Evidence

A sequence trial retains these files below `<run-root>/runs/<run-id>/`:

- `instruction.md`: the joined prompt text.
- `prompts/NN.md`: each ordered prompt.
- `agent.trace.NN.jsonl`: the Pi response trace for each prompt.
- `agent.trace.jsonl`: the combined trace used by the metrics reader.
- `agent.stderr.log` and `agent-config.json`: the agent error output and the
  frozen agent configuration. The `session` value of `agent-config.json` is
  `sequence` for a sequence case and `disabled` for a single-prompt case.

The raw session logs stay in the local trial artifacts. Do not commit them.
A trial that uses a prompt sequence writes no comparative claim without a
preregistered run.

## Compatibility

An `instruction` case keeps the single-command behavior, the same artifacts,
and the same content hash rule. The case schema still accepts exactly one of
`inputs.instruction` or `inputs.prompts`. A case author does not edit a grader
to use a sequence.

## Out of scope

This cycle covers the Pi agent and the deterministic substitute. The eval
harness has no Satyrn Agent adapter on `main`. A Satyrn Agent adapter needs its
own cycle with its own agent command contract. The integration branch carries a
Satyrn Agent spike adapter that sends the sequence through one prompt sequence
file. That adapter is local and is not part of this cycle.

## Acceptance

1. One case can declare an ordered prompt sequence without a grader change.
2. A trial records each prompt and the response state for each prompt.
3. Existing single-prompt cases keep their behavior and hashes.
4. This design states the skill, extension, approval, and timeout rules.
5. The operator guide shows how to author and operate a sequence case.
