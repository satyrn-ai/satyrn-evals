# 2026-12-27 - Allow declared case agent inputs

## Decision

A case may declare a bounded list of agent inputs in its `inputs` block:

- `extensions`: workspace-relative files to load as explicit agent
  extensions;
- `skills`: workspace-relative directories to load as explicit skills.

The case loader requires every path to be inside the case workspace and to
exist. The harness passes only the declared paths to the agent. Discovery of
other extensions, skills, prompt templates, context files, themes, approvals,
and MCP servers stays disabled. Pi keeps its fixed `read`, `bash`, `edit`, and
`write` tool list. Satyrn Agent receives explicit no-context-files and
no-skills flags for every trial. Declared skills and extensions remain
available when discovery is disabled.

This ADR replaces ADR 0007 for case-declared agent inputs. The timeout rule in
ADR 0007 stays in `AgentSpec`.

## Context and rationale

The fixed extension-free contract blocked testing Pi extension arms such as
the AgentClinic prior art. It also left a policy gap: Satyrn Agent loaded
workspace `AGENTS.md` and workspace skills while Pi disabled them.

Executable extensions run with the agent inside the existing sandbox. They
can hook tools or add capabilities. They can change behavior, but they cannot
leave the sandbox or reach outside the case workspace through the harness
path. The case content hash and the manifest approval cover the declared
files. A reviewer must inspect executable extension code before approval.

## Options considered

- Keep the extension-free rule: rejected because it blocks extension and skill
  arms and cannot test declared inputs.
- Enable host or project discovery: rejected because discovery makes a trial
  depend on files outside the approved case and weakens comparison.
- Permit only declared workspace paths with discovery disabled and explicit
  policy flags: chosen because the evidence stays tied to the case hash and
  the user can state the policy.

## Impact and next steps

- Case schema and loader accept `inputs.extensions` and `inputs.skills`.
- Pi keeps the fixed disable flags and adds explicit extension and skill
  flags.
- Satyrn Agent adds explicit context-file, skill, and extension policy flags.
- `agent-config.json` records the selected input paths and their content
  hashes.
- A later cycle adds extension and guard telemetry to the public record and
  trace metrics.
