# Satyrn Agent compaction window design

- Status: implemented
- Date: 2026-12-28
- Cycle: explicit Satyrn Agent compaction window

## Purpose

Let an eval set the recent-context tail that Satyrn Agent automatic compaction
retains, without changing the default policy for existing arms. Automatic
context discovery, skill discovery, extensions, approvals, and MCP stay
disabled for every trial. Pi keeps its fixed settings.

## Command line

`satyrn-evals run` accepts an optional
`--compaction-keep-recent-tokens N` option. `N` is a positive integer. Empty,
non-numeric, and non-positive values are errors. The option is valid only with
`--agent satyrn-agent`, and `N` must be smaller than the selected model
context window.

The harness adds `--compaction-keep-recent-tokens N` to the Satyrn Agent
command. The value stays fixed for the trial. A change to the value is a new
command digest and a new effective configuration identity.

When the option is absent, the harness sends the same Satyrn Agent command as
before. Existing arms keep their command digest, input digest, runtime event
payload, effective configuration hash, and machine policy.

## Evidence

`agent-config.json` records `compaction_keep_recent_tokens` only when the
option is present. The command digest covers the flag and the value.

Satyrn Agent replaces the default `LLMCompaction` owner with a
`RecentContextCompaction` capability when the flag is present. It keeps the
ds4-py trigger, summary, commit, and failure behavior. Only the retained tail
budget changes. Its `configuration_effective` event adds the
`compaction_keep_recent_tokens` integer. The event omits the field when no
window is selected. The harness reads the field into the public record's
`configuration.runtime.compaction_keep_recent_tokens`. The field stays
optional, and the record schema stays version 5.

## Trust boundary

The window changes how many recent tokens survive automatic compaction. It
does not change the context window, model, sandbox, workspace, or network
policy. The operator selects the value and records it in the trial identity.

## Non-goals

- A change to the default ds4-py tail budget or soft trigger.
- Host or project discovery of context files, skills, extensions, approvals,
  themes, prompt templates, or MCP servers.
- A configurable compaction window for Pi.
