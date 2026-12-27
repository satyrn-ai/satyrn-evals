# Case agent inputs design

- Status: implemented
- Date: 2026-12-27
- Cycle: case agent inputs

## Purpose

Let a case declare a bounded set of explicit extensions and skills, and make
the Satyrn Agent context and skill policy explicit for eval trials.

## Case contract

`inputs` accepts two optional lists in both the instruction and prompt forms:

```yaml
inputs:
  instruction: instruction.md
  workspace: workspace
  extensions: [extensions/guard.py]
  skills: [skills/alpha]
```

- Paths are relative to the case workspace.
- Each extension path must be a file inside the workspace.
- Each skill path must be a directory inside the workspace.
- Missing paths, symlinks that leave the workspace, and type mismatches are
  case load errors.
- The case content hash covers every declared file.

## Agent commands

### Pi

The fixed `--no-extensions`, `--no-skills`, `--no-prompt-templates`,
`--no-context-files`, `--no-approve`, and `--no-mcp` flags stay. The harness
adds one `--extension PATH` and one `--skill PATH` for each declared path.
Explicit paths work while discovery is disabled. The tool allowlist stays
`read,bash,edit,write`.

### Satyrn Agent

The harness always passes `--no-context-files` and `--no-skills` to disable
`AGENTS.md`, `CLAUDE.md`, and automatic skill discovery. It adds one
`--skill PATH` and one `--extension PATH` for each declared path. Satyrn Agent
loads explicit paths below the project directory. Extension files are Python
files that export `capabilities(project_dir) -> Sequence[AbstractCapability]`.

## Evidence

`agent-config.json` records each declared input path and its SHA-256 content
digest. `command_sha256` hashes the effective command with the selected input
paths, so two arms with different inputs have different command digests. The
public trial record continues to link the case hash and the artifacts.

## Trust boundary

Extension and skill code executes inside the trial sandbox with the same
limits as the agent. The case author and reviewer must inspect executable
files. Host discovery, approvals, MCP, and prompt templates stay disabled.
There is no interactive approval channel.

## Non-goals

- Host or project extension discovery.
- Pi prompt templates, themes, MCP servers, or approvals.
- A new tool allowlist.
- A public-record schema change in this slice.
