# Case agent inputs implementation plan

**Goal:** Let cases declare explicit extensions and skills, and make Satyrn
Agent context and skill policy explicit.

**Design:** [Case agent inputs design](../../specs/2026-12-27-case-agent-inputs-design.md)

- Status: closed
- Date: 2026-12-27
- Cycle: case agent inputs

## Tasks

- [x] Add `extensions` and `skills` fields to both case input forms.
- [x] Validate declared paths in the case loader and expose them on loaded
  cases.
- [x] Extend Pi and Satyrn Agent commands with explicit inputs while keeping
  discovery disabled.
- [x] Record input paths and SHA-256 digests in `agent-config.json` and include
  inputs in the command digest.
- [x] Update user documentation, glossary, and the strict site navigation.
- [x] Add deterministic tests and run the quality gate, unit suite, and strict
  site build.


## Result

Case inputs accept workspace-relative `extensions` and `skills`. The loader
validates each path and rejects missing or wrong-type inputs. Pi keeps its
fixed disable flags and adds explicit `--extension` and `--skill` paths.
Satyrn Agent receives `--no-context-files` and `--no-skills` for every trial
and loads only declared paths. `agent-config.json` records input paths and
SHA-256 digests, and `command_sha256` includes the selected input paths.
