# Fence sandbox for the three-engine comparison

- Status: Approved design
- Date: 2026-12-10
- Related: [#8](https://github.com/satyrn-ai/satyrn-evals/issues/8), [#3](https://github.com/satyrn-ai/satyrn-evals/issues/3), and [PR 17](https://github.com/satyrn-ai/satyrn-evals/pull/17)
- Revised by: [Provider-neutral sandbox design](2026-12-11-nono-three-engine-sandbox-design.md)

## Revision notice

The revised design adds Nono beside Fence and moves provider selection into each engine configuration. It keeps the Fence requirements in this document. Read this document for the Fence statements and the revised design for the shared contract.

## Purpose

This design replaces Docker with Fence in the three-engine eval spike. Fence is a host sandbox for file, network, and command access. The spike uses Pi through the custom, Pydantic Evals, and Harbor engines.

The public eval contract stays independent of the engine. Each engine must use the same sandbox policy and produce the same public trial record.

Local operation without containers is a required Purpose gate. Local Qwen inference with CUDA on Linux and Metal on macOS is a required acceptance gate. A failure of either gate prevents a framework adoption decision.

## Current state

The current spike uses Docker for agent and grader commands. The Harbor task also declares a Docker image. These trials demonstrated engine mechanics, but they do not satisfy the sandbox requirement.

An earlier Fence 0.1.68 investigation blocked an outside write on NixOS. The permitted OpenRouter connection and CUDA access failed inside that sandbox. The investigation did not test Metal or implement a Harbor Fence environment.

The `m3-fence-adapter-design` worktree contains an uncommitted Harbor adapter proposal. This design supersedes that proposal where their contents differ.

The Docker evidence will remain identified as superseded exploration. It will not support candidate scores or an adoption decision. The implementation and operating instructions will not provide a Docker path.

## Goals

The implementation must meet these goals:

- Operate every agent and grader command inside Fence on the host.
- Use one shared Fence runner in all three engines.
- Use separate agent and verifier profiles.
- Keep each trial in a separate workspace.
- Give the agent no access to hidden grader files.
- Give the verifier no model credentials or agent session data.
- Operate local Qwen inference with direct CUDA access on Linux.
- Operate local Qwen inference with direct Metal access on macOS.
- Preserve partial public records after errors and timeouts.
- Stop child and grandchild processes during cancellation and timeout cleanup.
- Keep engine-specific types outside the public contract.
- Produce equivalent public behavior across all three engines.

## Non-goals

This cycle does not cover these items:

- `satyrn-agent` compatibility.
- Real-user consent, redaction, or contribution review.
- Comparative model-performance claims.
- A production plugin system for sandbox providers.
- General support for existing Harbor tasks that require containers.
- Dockerfiles, Docker Compose files, or container image provisioning.
- Automatic deletion of raw artifacts before the framework decision.

## Anti-goals

The implementation must not do these things:

- Fall back to unsandboxed execution or Docker after a Fence error.
- Treat device discovery or hosted inference as proof of local GPU inference.
- Hide a cleanup, preflight, or hardware error behind a task score.
- Give model credentials to the verifier.
- Rewrite shell command strings to translate paths.
- Create global `/app`, `/tests`, or `/logs` directories for trials.
- Give every task access to GPU devices.
- Copy the full host environment into a sandbox.
- Claim macOS support from Linux evidence.
- Claim a security boundary without behavioral isolation evidence.

## Constraints

The spike uses Pi 1.6.1 for every agent trial. Linux trials use `../models/Qwen3.8-27B-Q4_K_M.gguf` on the RTX 3090. macOS trials use the same model weights with Metal. Each platform uses one pinned model file digest, inference runtime, prompt configuration, and sampling configuration across all three engines. The model and agent are not comparison variables. OpenRouter is not an inference provider for these trials.

The implementation must pin the Fence release and package source. It must record the Fence version, package revision, profile digest, operating system, and hardware in the evidence manifest. It must not depend on a mutable executable found only on `PATH` or on a local `den` checkout.

The host must provide the Python, Pi, local inference runtime, and task toolchains. Trusted host provisioning can prepare these dependencies before a trial. Task-controlled commands must not install or operate tools outside Fence.

The current Linux host supplies local Qwen CUDA evidence. A contributor must supply local Qwen Metal evidence with the same recorded contract. The contributor must also operate one AgentClinic trial through each engine on macOS.

Raw artifacts remain on the research host during the spike. The spike operator deletes them after the framework decision. Sanitized public evidence remains in Git.

## Approaches

### Shared runner with thin adapters

One module owns Fence profiles, host preflight, process execution, cancellation, cleanup, and sandbox evidence. The custom and Pydantic adapters use this module directly. Harbor uses a `BaseEnvironment` implementation backed by the same module.

This approach gives all engines one sandbox boundary and one implementation of security-sensitive behavior. This is the selected approach.

### Separate implementation for each engine

Each engine owns its Fence invocation and lifecycle in this approach. This approach fits engine interfaces directly, but it duplicates security behavior. Profile and cleanup differences can distort the comparison.

This approach is rejected.

### Fence around the complete engine process

One outer Fence process contains the engine, agent, and verifier in this approach. This approach cannot provide clean separation between agent and grader permissions. It also gives the agent access to trusted orchestration state.

This approach is rejected.

## Architecture

```text
Satyrn public task and trial contract
  |
  +-- Custom adapter ----------------+
  |                                 |
  +-- Pydantic Evals adapter -------+--> Shared Fence runner
  |                                 |     - Preflight
  +-- Harbor environment adapter ---+     - Profile construction
                                      - Process lifecycle
                                      - Sandbox evidence
                                        |
                                        +-- Agent Fence profile
                                        |     - Pi
                                        |     - Trial workspace
                                        |     - Provider allowlist
                                        |
                                        +-- Verifier Fence profile
                                              - Declared artifacts
                                              - Hidden grader
                                              - No model credentials
```

The shared runner accepts structured values. These values include the executable argument list, working directory, environment allowlist, phase, trial root, timeout, and requested hardware. It returns exit status, timing, sandbox metadata, and cleanup errors.

The runner does not import Harbor or Pydantic Evals types. Each adapter converts its native result into the existing public trial record.

## Task declaration

The versioned Satyrn `task.json` schema is the authoritative sandbox declaration. This cycle increases the `task.json` schema version from 1 to 2 and adds a `sandbox` object. Every engine reads the same object. Engine-specific configuration cannot add permissions.

The object declares these logical capabilities:

- Sandbox provider.
- Local-Qwen hardware request.
- Loopback-only network access.
- Declared artifacts.
- Required logical toolchains.

A host profile maps logical toolchains and the model to local paths and package revisions. The host profile is not an engine input and cannot grant extra task permissions. The public schema records the host-profile digest in trial evidence.

This cycle supports only the declared AgentClinic capabilities. The adapters reject arbitrary extra file, network, and hardware requests. A later public-schema change can add capabilities after a separate design review.

## Fence profiles

### Common policy

The common profile uses default-deny file access. It permits only declared reads, writes, and executable paths. Each trial has separate writable workspace and scratch directories.

The profile denies access to hidden grader material, other trial roots, host credentials, and unrelated user files. It permits only the host toolchain paths required by the task.

The agent and verifier profiles share the same policy builder. Their permission differences come from explicit phase inputs, not separate policy implementations.

### Agent profile

The agent profile permits writes to its workspace, trial scratch directory, and declared Pi state directory. It permits loopback access to the local inference server. It denies all external network access in this cycle.

The local inference runtime and Pi operate inside Fence. The model file is read-only. The agent profile needs no model-provider credential. The adapter must not write a credential value to a profile, command record, or log.

GPU access is off by default. A hardware-qualified task can request the CUDA or Metal profile for its platform.

### Agent substitution

The comparison must use Pi and one deterministic substitute CLI agent in each engine on Linux. The substitute agent must accept the instruction and workspace through the same subprocess contract. It must emit a native trace and return an exit status without a model call. A correct task solution is not necessary, but the trial must satisfy the mechanical trial rule.

The task, hidden grader, Fence profile, local inference configuration, and public schemas must remain unchanged. Agent selection must remain behind each engine adapter. Record the changed files, adapter work, lifecycle behavior, and trace conversion for each engine.

The substitute agent is a mechanical fixture. It does not establish `satyrn-agent` compatibility or production support for another coding agent.

### Verifier profile

The verifier receives a separate artifact snapshot and the hidden grader. The agent workspace is not a verifier input. The verifier artifact inputs are read-only where Fence supports that control.

The verifier can write only its result and log directories. Its profile denies network access. Its environment contains no model credentials or agent session location.

The verifier must produce the four expected AgentClinic check results and the layout result. A missing expected ID is an explicit failure. The adapter must not invent checks after a verifier or sandbox error.

## Paths and file transfer

Each trial uses unique host paths for the workspace, verifier material, scratch data, and public artifacts. No trial shares writable state with another trial.

The adapters pass structured path values to the shared runner. They can map a structured Harbor working-directory argument to the trial workspace. They must not replace path text inside shell commands.

The tracked task scripts must use adapter-provided paths or relative paths. A task that requires global container paths is unsupported. The adapter must reject that task before the agent starts.

Upload and download operations must reject path traversal, symbolic-link escapes, special files, and unsafe permissions. Harbor artifact downloads must include declared outputs only.

## Harbor integration

A `FenceEnvironment` subclass implements the Harbor `BaseEnvironment` contract. Its methods prepare trial paths, transfer declared files, and pass structured commands to the shared runner. Its methods also clean up trial resources.

The environment must reject unsupported Dockerfile, Docker image, Compose, user, resource, and network declarations. It must not silently ignore these declarations.

The implementation must use the thinnest Harbor agent and verifier integration that obeys the path and profile contract. If built-in components require global container paths, the adapter must use custom components backed by the shared runner. The comparison must record this Satyrn-owned adapter work.

Harbor setup, agent, verifier, and cleanup errors must remain distinct. Native Harbor logs, trajectories, rewards, and result files remain attached to the public evidence.

## Process lifecycle

The runner starts each command in a separate process group. It applies the declared timeout to agent and verifier phases.

On timeout or external cancellation, the runner stops the complete process group and waits for process exit. It records cleanup errors and writes a partial public record.

A preflight error prevents the agent from starting. A cleanup error prevents a passing trial result. No engine can convert these errors into an ordinary task failure.

Parallel trials must use different process groups, profiles, workspaces, and artifact roots. Tests must include a child and a grandchild process.

## Host dependencies

The operator provisions the pinned host toolchains before model execution. The evidence manifest records dependency revisions and package digests.

The grader uses a pre-provisioned Python environment. The verifier cannot download packages. The agent cannot reach package registries or other external destinations. A task that needs another network destination is unsupported in this cycle.

The implementation must not require Docker, a Docker daemon, a Dockerfile, or a container image.

## Hardware gates

### Linux CUDA

The pinned local inference runtime must load `Qwen3.8-27B-Q4_K_M.gguf` on the RTX 3090 inside Fence. A deterministic inference request must return the expected response properties. Runtime evidence must show CUDA offload. Device enumeration or a small CUDA program alone is insufficient.

The Linux evidence must record the distribution, GPU, driver, CUDA runtime, inference runtime, model digest, Fence package, profile digest, command exit status, and inference result.

The GPU profile must expose only the required CUDA devices, libraries, and driver interfaces. The profile must still block outside writes and external network access. Pi must use the loopback inference endpoint for every Linux AgentClinic trial.

### macOS Metal

The pinned local inference runtime must load the same Qwen model weights with Metal inside Fence. A deterministic inference request must return the expected response properties. Runtime evidence must show Metal offload. Device enumeration or a small Metal program alone is insufficient.

The macOS contributor must record the macOS version, hardware, Metal runtime, inference runtime, model digest, Fence package, profile digest, command exit status, and inference result.

The contributor must operate one AgentClinic trial through each engine with Pi, local Qwen inference, and the shared Fence policy. The contributor must retain sanitized results and raw-artifact hashes for review.

A Linux result cannot satisfy the Metal gate. Metal inference without the three-engine trials cannot satisfy the local-operation gate.

## Public record changes

Each public trial record gains a `sandbox` object. The object contains:

- Provider name and Fence version.
- Package source or revision.
- Profile digest.
- Operating system and architecture.
- Hardware request and qualification result.
- Preflight result.
- Cleanup result.

The record schema adds an explicit `sandbox_failed` status. Hardware qualification errors use this status with an error stage. The schema does not treat an unstarted grader as a set of failed expected IDs.

All three engines must pass nested schema validation. Their public records must have equivalent fields and status behavior.

## Qualification evidence

The implementation needs these behavioral tests:

| Area | Required result |
| --- | --- |
| Fence preflight | Missing capabilities stop the trial before the agent starts. |
| Outside file access | Undeclared reads and writes fail inside Fence. |
| Network policy | The agent profile permits the loopback inference endpoint and blocks external destinations. |
| Verifier network | The verifier cannot make an outbound connection. |
| Credential policy | The verifier receives no model credential. |
| Hidden grader | The agent cannot read or change verifier material. |
| Artifact transfer | Symbolic links and path traversal cannot escape their roots. |
| Timeout | Child and grandchild processes stop. |
| Cancellation | A partial public record survives external cancellation. |
| Parallel trials | Trials cannot read or change each other's workspaces. |
| Grader qualification | The known-good fixture passes and the known-broken fixture fails. |
| Expected IDs | All four IDs appear, and a missing ID is an explicit failure. |
| Public records | Every engine record passes the nested schema. |
| CUDA | Local Qwen inference uses the RTX 3090 inside Fence on Linux. |
| Metal | Local Qwen inference uses Metal inside Fence on macOS. |
| Three-engine operation | Pi and the grader complete with mechanically valid records through every engine on both operating systems. |

The test suite must use real Fence behavior for isolation and lifecycle qualification. Unit tests can cover pure profile construction, path rejection, and record conversion.

A direct source scan and command review must show that the spike has no Docker execution path. Static documentation and configuration checks use direct inspection rather than new behavior tests.

## Evidence sequence

1. Write failing behavior tests for the shared runner and adapters.
2. Implement the shared runner and profile builder.
3. Qualify file, network, credential, artifact, timeout, and cancellation behavior.
4. Pass the local Qwen CUDA inference gate on Linux.
5. Qualify the AgentClinic grader without an agent.
6. Operate one Pi AgentClinic trial through each engine on Linux.
7. Operate one AgentClinic trial with the deterministic substitute CLI agent through each engine on Linux.
8. Operate three exploratory samples per engine on Linux after all single-trial gates pass.
9. Repeat the calculator, targeted-trajectory, and recorded-session proxy tasks through every engine on Linux.
10. Give the macOS contributor the pinned package, profiles, commands, and evidence schema.
11. Collect the complete behavioral qualification matrix, local Qwen Metal inference, and one mechanically valid AgentClinic trial per engine from macOS.
12. Compare adapter ownership, agent substitution, records, failures, and engine leakage.
13. Start the framework decision only after every required gate passes.

A failed hardware or sandbox gate blocks scored comparison. The result is `no-choice` until the required evidence exists.

## Documentation changes

The implementation must update the comparison protocol, both walkthroughs, spike instructions, and evidence manifests. It must mark the Docker trials as superseded exploration.

The Harbor Fence proposal must move from its uncommitted worktree into the reviewed records or be replaced by links to this design. No document can retain instructions that select Docker for new comparison trials.

The walkthroughs must give reproducible host-native commands for Linux and macOS. They must identify the contributor-supplied Metal evidence separately from Linux evidence.

The framework decision requires the complete common vertical slice. This slice contains the calculator, AgentClinic, targeted-trajectory, and recorded-session proxy tasks in every engine. The real-user adoption gate remains outside this cycle. The recorded-session proxy does not establish real-user consent or contributor experience.

## Builder decisions

The builder can make these implementation choices within the design constraints:

- The pinned Fence release and reproducible package mechanism that pass preflight on both platforms.
- The host toolchain closure or path list required by each profile.
- The pinned local inference runtime and its CUDA and Metal build configuration.
- The inference-server lifecycle and loopback endpoint configuration.
- The detailed Harbor method signatures and native result conversion.
- Whether Harbor built-in agents and verifiers meet the path contract or custom components are necessary.
- The concrete command-line entry points for preflight, hardware probes, and trials.

The builder must record these choices and their evidence. A later dependency change requires a new preflight and hardware qualification.

## Mechanical trial rule

A mechanically valid AgentClinic trial has a completed agent process, a completed grader, four expected-ID results, a layout result, and no sandbox or cleanup error. Public status `passed` and `failed` can both satisfy this rule. Status `passed` is not an adoption gate because model task performance is not a comparison variable in this cycle.

A mechanical trial must use a fresh workspace. The three exploratory samples follow the preregistered protocol and cannot support a model-performance claim.

## Cross-platform qualification

Every behavioral qualification row applies to Linux and macOS, except the platform-named CUDA and Metal rows. Each platform uses its hardware row. The macOS contributor must supply file, network, credential, artifact, timeout, cancellation, parallel-trial, grader, public-record, local-inference, and three-engine evidence. Linux evidence cannot substitute for a macOS behavior row.

## Acceptance criteria

The cycle is ready for a framework decision only when:

- No agent or verifier command operates outside Fence.
- No Docker execution path remains.
- All behavioral qualification tests pass.
- Local Qwen inference with CUDA passes on the RTX 3090 inside Fence.
- Local Qwen inference with Metal passes inside Fence on macOS.
- One mechanically valid AgentClinic trial per engine exists on each operating system.
- The complete common vertical slice has mechanically valid records in every engine on Linux.
- The common public schema accepts every trial record.
- The grader passes the known-good fixture and fails the known-broken fixture.
- Timeout, cancellation, cleanup, and partial-record behavior have real-process evidence.
- The documents and manifests identify revisions, profiles, hosts, results, and retention.
- The PR review loop records every finding and its outcome.

## References

- [Objective eval framework comparison](../research/2026-12-10-objective-eval-framework-comparison.md)
- [Harbor custom sandboxes](https://docs.harborframework.com/sandboxes/custom-sandboxes)
- [Harbor separate verifier](https://docs.harborframework.com/tasks/separate-verifier)
- [Fence configuration](https://github.com/fencesandbox/fence/blob/main/docs/configuration.md)
