# 2026-12-28 - Allow an explicit Satyrn Agent compaction window

## Decision

An eval command may set the Satyrn Agent recent-context compaction window with
`satyrn-evals run --compaction-keep-recent-tokens N`. The value is a positive
integer and is valid only for `--agent satyrn-agent`. The default keeps the
ds4-py tail budget of `min(ctx // 10, 50000)` tokens. Pi rejects the option and
keeps its fixed settings.

The window is fixed for the trial and is part of the command and effective
configuration identity. Automatic context discovery, skill discovery,
extensions, approvals, prompt templates, themes, and MCP stay disabled.
Satyrn Agent receives `--no-context-files` and `--no-skills` for every trial,
as [ADR 0012](0012-allow-declared-case-agent-inputs.md) states.

## Context and rationale

The Recent-context compaction lesson needs a matched plain arm and a treatment
arm with a larger retained tail on the same model and case. The pinned ds4-py
exposes no command option for the tail budget. A fixed, default-off option
keeps the difference explicit and leaves every existing arm unchanged.

## Options considered

- Change the default Satyrn Agent tail budget: rejected because it changes
  every existing arm and breaks their configuration identity.
- Add a Pi settings path for the same option: rejected because the harness
  runs Satyrn Agent for this comparison and Pi keeps its fixed settings.
- Add an explicit, default-off Satyrn Agent option: chosen because it tests
  one bounded configuration change and records its identity.

## Impact and next steps

- Satyrn Evals accepts `--compaction-keep-recent-tokens N` and rejects it for
  Pi and for a window that does not fit the model context.
- Satyrn Agent accepts `--compaction-keep-recent-tokens N`, replaces the
  compaction owner with the explicit window, and reports the value.
- `agent-config.json`, `configuration_effective`, the trace, and the public
  record runtime block record the value when it is present.
- Existing arms keep their command digest, runtime event payload, and
  effective configuration hash.
