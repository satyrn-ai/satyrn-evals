# satyrn-evals: cases, sandbox and evidence

## Authoring a case

Cases follow the case format from ADR 0002. The format carries no engine detail,
so a contributor writes a case without knowing which engine will run it. Pydantic
Evals builds `Case(...)` and a `Dataset` from the case directories.

The public trial record is the authority. The engine report is derived from it. Do
not write a claim into a report only; the record holds it.

## Sandbox flags, from ADR 0005

Every sandboxed trial, sequence trials included, runs with skills, extensions,
prompt templates, context files, themes, approvals and MCP disabled. A case cannot
enable them and cannot add a tool. Pi uses only `read`, `bash`, `edit` and `write`,
with thinking off. Timeouts live in `AgentSpec`: 600 seconds for each Pi prompt
command, and a case cannot declare a timeout.

A cycle that wants skills or extensions in a trial needs a new ADR and a sandbox
review. Do not widen the sandbox from inside a case.

Sequence cases run several prompts in one persistent agent session and use the same
fixed flags and tool list as single-prompt cases. The operator guide covers sequence
authoring and the retained per-prompt artifacts.

## Evidence, from ADR 0006

- Raw Pi transcripts, full prompts and large trial output stay out of Git. They can
  hold private data and host paths, and they are too large.
- Put the results and the sanitized excerpts that support a conclusion in the
  research record itself.
- Do not write a record that depends on raw local files still being there.

## Inference servers, from ADR 0007

`SOURCE.json` pins upstream llama.cpp `b9190` and the PrismML fork
`prism-b12335-2a9effa`. Upstream is the default. PQ2_0 weights, such as Ternary
Bonsai 2 9B, need the PrismML server, which `host-profile --inference-executable
<path>` selects; that records the matching revision and toolchain directory grants.
Server startup and sandbox preflight accept either pinned revision.

## Model choice, from ADR 0001

Open-weight models only, with a license and service-terms review recorded beside the
model choice. Open weights alone do not prove a use is permitted. Specific review
providers are operational choices and can change without a new ADR when the
replacement obeys the policy. Review the current terms before every model or
provider change.
