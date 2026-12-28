# 2026-12-28 - Allow an explicit Satyrn Agent tool allowlist

## Decision

An eval command may select an explicit Satyrn Agent tool allowlist with
`satyrn-evals run --tool-allowlist NAMES`. The list is a comma-separated set of
tool names and is valid only for `--agent satyrn-agent`. The default keeps
every tool that the selected profile exposes. Pi keeps its fixed `read`,
`bash`, `edit`, and `write` tool list.

The tool list is fixed for the trial and is part of the command and effective
configuration identity. Automatic context discovery, skill discovery,
extensions, approvals, prompt templates, themes, and MCP stay disabled.
Satyrn Agent receives `--no-context-files` and `--no-skills` for every trial,
as [ADR 0012](0012-allow-declared-case-agent-inputs.md) states.

## Context and rationale

ADR 0012 disabled discovery but did not let a trial select the Satyrn Agent
tool set. The Lean discovery and tools experiment needs a matched plain arm
and a lean arm with only the simple file and shell tools. A fixed CLI option
keeps the difference explicit and leaves every existing arm unchanged.

## Options considered

- Change the default Satyrn Agent tool set: rejected because it changes every
  existing arm and breaks their configuration identity.
- Re-enable automatic discovery for a control arm: rejected because ADR 0012
  rejects host and project discovery for approved cases.
- Add an explicit, default-off allowlist option for Satyrn Agent: chosen
  because it tests a bounded configuration change and records its identity.

## Impact and next steps

- Satyrn Evals accepts `--tool-allowlist NAMES` and rejects it for Pi.
- Satyrn Agent accepts `--tool-allowlist NAMES` and filters tool discovery
  through a `ToolAllowlist` capability.
- `agent-config.json`, `configuration_effective`, the trace, and the public
  record runtime block record the selected list when it is present.
- Existing arms keep their command digest, runtime event payload, and
  effective configuration hash.
