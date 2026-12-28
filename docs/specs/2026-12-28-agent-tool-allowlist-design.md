# Satyrn Agent tool allowlist design

- Status: implemented
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent tool allowlist

## Purpose

Let an eval command expose only a fixed set of Satyrn Agent tools without
changing the default policy for existing arms. Automatic context discovery,
skill discovery, extensions, approvals, and MCP stay disabled for every trial.
Pi keeps its fixed `read`, `bash`, `edit`, and `write` tool list.

## Command line

`satyrn-evals run` accepts an optional `--tool-allowlist NAMES` option. The
value is a comma-separated list of tool names. Empty names and repeated names
are errors. The option is valid only with `--agent satyrn-agent`.

The harness adds `--tool-allowlist NAMES` to the Satyrn Agent command. The
tool list stays fixed for the trial. A change to the list is a new command
digest and a new effective configuration identity.

When the option is absent, the harness sends the same Satyrn Agent command as
before. Existing arms keep their command digest, input digest, runtime event
payload, effective configuration hash, and machine policy.

## Evidence

`agent-config.json` records the selected `tool_allowlist` list only when the
option is present. The command digest covers the flag and the list.

Satyrn Agent adds a `ToolAllowlist` capability with the capability id
`tool_allowlist` when the flag is present. Its `configuration_effective` event
adds the `tool_allowlist` list. The event omits the field when no allowlist is
selected. The harness reads the field into the public record's
`configuration.runtime.tool_allowlist`. The field stays optional, and the
record schema stays version 5.

## Trust boundary

The allowlist limits the tool names that reach the model. It does not change
the sandbox, workspace, or network policy. A tool name that matches no tool
leaves the model with fewer tools. The operator selects the list and records
it in the trial identity.

## Non-goals

- Host or project discovery of context files, skills, extensions, approvals,
  themes, prompt templates, or MCP servers.
- A configurable tool list for Pi.
- Tool arguments, command allowlists, or guardrails.
