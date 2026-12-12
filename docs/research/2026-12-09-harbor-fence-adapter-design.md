# Proposed Harbor adapter for Fence

- Status: Superseded design
- Date: 2026-12-09
- Implementation: Superseded by the revised provider-neutral design
- Hardware evidence: Not collected
- Current design: [Provider-neutral sandbox design](../specs/2026-12-10-fence-three-engine-sandbox-design.md)

## Superseded notice

This document proposed a Fence-only adapter and used a Docker image as the starting point. The current design replaces it with one provider-neutral sandbox with Fence and Nono adapters. It runs no Docker container. Read this document as a record of the investigation only.

## Purpose

This document proposes a Harbor environment adapter for Fence on macOS and Linux. The proposed design lets Harbor operate coding-agent evaluations in a host-native Fence sandbox.

Host-native means that the agent process operates directly on macOS or Linux. The process does not operate inside a Linux container. This approach can give the agent direct access to Metal on macOS and CUDA on Linux.

No adapter interface, Fence profile, path mapping, or hardware configuration is final. This document records a design for investigation. It does not claim that Fence works with Harbor, Metal, or CUDA.

## Current evidence

Harbor 0.28.0 supports custom environments through the `BaseEnvironment` interface. A custom class uses the `module.path:ClassName` import syntax with `--env`.

The earlier spike investigated Fence 0.1.68 on NixOS. Fence needed `bubblewrap`, `socat`, and a Nix-specific execution rule. It blocked an outside write after those changes. CUDA and the permitted OpenRouter connection failed inside that sandbox.

The spike stopped Fence debugging and used Docker for the passing trials. That investigation did not assess Fence on macOS. It did not demonstrate a Harbor adapter or native Metal access.

Docker passed a CUDA vector-addition sample with the explicit `nvidia.com/gpu=all` device identifier. That result does not show that Fence supports CUDA.

## Goals and non-goals

The proposed adapter has these goals:

- Operate Pi and `satyrn-agent` inside Fence on macOS and Linux.
- Keep a separate workspace for each Harbor trial.
- Permit direct access to Metal and CUDA when the task requires it.
- Use a separate Fence environment for hidden grading.
- Preserve Harbor artifacts, rewards, logs, and trajectories.
- Reject unsupported task features before the agent starts.

The proposed adapter has these non-goals:

- Replace the built-in Docker environment for every task.
- Interpret Dockerfiles or Docker Compose files in the first design.
- Provide identical isolation on different operating systems.
- Claim a security boundary before escape tests pass.
- Finalize the adapter configuration before the prototype collects evidence.

## Approaches considered

### Custom Harbor environment

A `FenceEnvironment` subclass implements the Harbor environment contract in this design. Every agent and verifier command passes through Fence.

This approach uses the extension point that Harbor provides for sandbox providers. It also keeps environment selection outside the task definition. This is the recommended approach for the prototype.

### Custom agent wrapper

A custom Harbor agent can start Pi or `satyrn-agent` through Fence. Harbor still uses another environment for installation, file transfer, and verification.

This approach does not cover the full lifecycle. It can leave setup commands and graders outside Fence. It is not the preferred sandbox boundary.

### Docker wrapper

An adapter can start Docker and add Fence around the Docker commands. This approach does not provide host-native Metal execution on macOS. It also combines two sandbox models before the Fence model is understood.

This approach is outside the proposed scope.

## Proposed architecture

The proposed adapter sits between Harbor and Fence:

```text
Harbor job
  ├── Agent environment
  │     └── Fence sandbox on the host
  │           └── Pi or satyrn-agent
  ├── Artifact transfer
  │     └── Declared outputs only
  └── Verifier environment
        └── Different Fence sandbox
              └── Hidden tests and reward writer
```

The design gives the agent and verifier different workspaces and Fence profiles. The verifier receives only declared artifacts. The agent does not receive the hidden tests or verifier credentials.

A prototype command can have this shape:

```sh
harbor run \
  --path tasks/calculator \
  --agent pi \
  --model openrouter/qwen/qwen3.8-27b \
  --env satyrn_harbor.fence:FenceEnvironment \
  --ek profile=coding-agent
```

This command is illustrative. The module path and option names are not final.

## Harbor environment contract

Harbor requires a custom environment to subclass `BaseEnvironment`. The main methods have these proposed responsibilities:

| Method | Proposed responsibility |
| --- | --- |
| `type()` | Return the environment type name. |
| `_validate_definition()` | Reject task features that the adapter does not support. |
| `start(force_build)` | Create the trial workspace and prepare the Fence profile. |
| `stop(delete)` | Stop processes and remove trial data when requested. |
| `exec(...)` | Operate one command inside Fence and return its result. |
| `upload_file(...)` | Copy one file into the trial workspace. |
| `upload_dir(...)` | Copy one directory into the trial workspace. |
| `download_file(...)` | Copy one declared output to Harbor storage. |
| `download_dir(...)` | Copy one declared output directory to Harbor storage. |

The implementation must apply the working directory, environment, user, and timeout to every command. Harbor provides `_merge_env()` and `_resolve_user()` for part of this work.

The adapter must declare only capabilities that Fence enforces. It must reject unsupported Compose tasks, resource requests, users, and network policies.

## Trial lifecycle

### Preparation

The proposed `start()` method creates a unique directory for each trial. It creates separate locations for the agent workspace, verifier material, and Harbor logs.

The adapter materializes the task files in the agent workspace. It prepares a Fence profile for that trial. It does a preflight examination of the Fence executable and required host tools before Harbor queues more trials.

The first prototype supports tasks with a host-installed toolchain. It rejects a task that requires Docker image construction or Docker Compose.

### Command execution

The proposed `exec()` method starts every command through Fence. It does not start a shell command directly on the host.

The method preserves the command result, standard output, standard error, and timeout behavior. It stops the complete process group when the timeout expires. This behavior requires a test with child and grandchild processes.

The adapter passes only declared environment variables into the sandbox. It does not copy the full host environment.

### File transfer

The upload and download methods treat agent-controlled paths as hostile input. They must not follow a symbolic link outside the selected directory.

The methods must also reject path traversal, special files, and unsafe permissions. The design must match Harbor artifact sanitization rather than weaken it.

### Cleanup

The proposed `stop()` method stops remaining processes and closes sandbox resources. It removes the trial directory when Harbor requests deletion.

One trial must not reuse the workspace or profile of another trial. Parallel trials must not share writable state.

## Path mapping

Path mapping is a primary unresolved design problem. Harbor tasks and agents use absolute paths such as `/app`, `/tests`, and `/logs`.

A host-native adapter cannot create those global directories for each concurrent trial. That approach requires elevated privileges and mixes trial state.

The prototype must define a safe mapping between Harbor paths and per-trial host paths. It must not rewrite arbitrary shell command strings. String substitution can change prompt text, quoted data, or agent-generated commands.

The investigation must compare these options:

- Configure Harbor and task scripts to use adapter-provided paths.
- Translate structured path arguments in environment operations.
- Use an operating-system mechanism that provides per-trial path namespaces.

The preferred result preserves Harbor task compatibility without global directories. The prototype must record required task changes.

## Environment provisioning

A Dockerfile describes a container filesystem. Fence does not build that filesystem. The adapter must not silently ignore a Dockerfile or a `docker_image` declaration.

The first prototype supports a narrow task contract:

- The host already contains the required agent and task tools.
- The `environment` directory contains files to copy into the workspace.
- The task does not require Compose services.
- The task declares only capabilities that the adapter supports.

A later design can add host dependency bundles or another provisioning mechanism. That decision needs separate evidence and a public contract review.

## Network and credential controls

The agent requires access to its model provider. The verifier usually requires no network. The design uses different Fence profiles for these phases.

The network investigation must cover these modes:

| Harbor mode | Proposed Fence behavior |
| --- | --- |
| `public` | Permit outbound network access. |
| `no-network` | Deny outbound network access. |
| `allowlist` | Permit only declared destinations. |

The adapter must reject a mode that its Fence profile cannot enforce. It must not report support for an allowlist that only blocks known addresses.

The agent environment receives only the credential names required by the selected agent. The verifier environment does not receive model credentials. Logs must not record credential values.

## Separate verification

The standard Harbor verifier is sufficient for the first prototype. The verifier operates `tests/test.sh` in a different Fence environment.

The proposed verifier profile has these properties:

- No model credentials
- No agent session data
- No network when the grader does not need it
- Read-only artifact inputs where the host permits them
- A separate writable directory for verifier logs

The verifier writes `reward.txt` or `reward.json`. Harbor retains the reward and verifier logs in the normal result locations.

A custom `BaseVerifier` is not part of the first design. It operates in the Harbor host process and increases the amount of trusted custom code.

## Metal and CUDA access

### macOS Metal

The macOS prototype operates a small Metal program inside Fence before it starts a Harbor trial. The program must demonstrate compute access rather than only device discovery.

The investigation must record the macOS version, hardware, Fence revision, profile, and result. A Linux container result is not evidence for Metal access.

### Linux CUDA

The Linux prototype operates a small CUDA program inside Fence. The profile must permit the required devices, libraries, and driver interfaces.

The investigation must record the Linux distribution, GPU, driver, CUDA version, Fence revision, profile, and result. The earlier Docker CUDA pass is only a baseline.

Hardware access increases the authority of the sandbox. The design must not expose GPU devices to tasks that do not request them.

## Qualification requirements

The prototype needs behavioral evidence before it can become an operating guide. The qualification suite must include these cases:

| Area | Required result |
| --- | --- |
| Known-good solution | The standard calculator grader passes. |
| Untouched fixture | The standard calculator grader fails. |
| Changed tests | The grader detects test modification. |
| File isolation | Reads and writes outside permitted paths fail. |
| Process isolation | A timeout stops child and grandchild processes. |
| Network isolation | `no-network` and `allowlist` enforce their declared behavior. |
| Credential isolation | Undeclared host credentials are absent. |
| Artifact safety | Symbolic links and path traversal cannot escape transfer directories. |
| Verifier isolation | The agent cannot read hidden tests or change verifier files. |
| Parallel trials | Trials cannot read or change each other's workspaces. |
| Metal | A compute program passes on the selected macOS host. |
| CUDA | A compute program passes on the selected Linux host. |

Each result must include the Harbor revision, adapter revision, Fence revision, operating system, hardware, task revision, and profile. A result from one host does not prove support on another host.

## Open decisions

The prototype must supply evidence for these decisions:

- The Fence profile format for agents and verifiers.
- The mapping for `/app`, `/tests`, and `/logs`.
- The supported task environment contract.
- The method for per-command environment and user handling.
- The network modes that Fence can enforce.
- The Metal and CUDA profile rules.
- The safe file-transfer implementation.
- The adapter option schema and defaults.
- The cleanup behavior after errors and timeouts.

These decisions are not resolved by this document. A later spec can define the public contract after the prototype produces evidence.

## Proposed evidence sequence

The first investigation can use one small Harbor task and a fake agent. This sequence isolates environment behavior before model execution.

The next investigation can use the calculator task with Pi on macOS and Linux. It can then add the separate verifier, parallel trials, and hardware programs.

If those investigations succeed, the project can write an adapter spec and implementation plan. If path mapping or network enforcement fails, the project can retain Docker and consider another host-native sandbox.

## References

- [Harbor custom sandboxes](https://docs.harborframework.com/sandboxes/custom-sandboxes)
- [Harbor separate verifier](https://docs.harborframework.com/tasks/separate-verifier)
- [Harbor task configuration](https://docs.harborframework.com/tasks/configuration)
- [Harbor and Pydantic Evals walkthrough](2026-12-09-eval-framework-walkthrough.md)
