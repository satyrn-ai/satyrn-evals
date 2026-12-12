# Nono and Fence sandboxes for the three-engine comparison

- Status: Approved design
- Date: 2026-12-11
- Related: [#8](https://github.com/satyrn-ai/satyrn-evals/issues/8), [#3](https://github.com/satyrn-ai/satyrn-evals/issues/3), and [PR 18](https://github.com/satyrn-ai/satyrn-evals/pull/18)

## Purpose

This design adds a shared Nono adapter and makes the sandbox provider an engine configuration input. The custom, Pydantic Evals, and Harbor engines must support Fence and Nono through one provider-neutral contract.

The task declares the capabilities that an eval needs. The engine selects the provider that supplies those capabilities. No engine can add permissions that the task does not declare.

This design changes the provider-selection parts of the approved Fence design before that design merges. The other isolation, lifecycle, hardware, and evidence requirements remain in force.

## Current state

The `satyrn_fence` package owns the host contract, process runner, inference server, artifact transfer, Pi configuration, and Harbor environment. The AgentClinic task fixes `sandbox.provider` to `fence`. Custom and Pydantic Evals create an `AttemptSandbox` without a provider input. Harbor selects `FenceEnvironment` directly.

The Nono spike proves the required Linux behavior and CUDA inference. Its implementation lives in test helpers and qualification scripts. It does not provide a shared adapter that the three engines can use.

Nono returns captured command output when a command exits. The shared inference server needs log output while the server is active. The Nono adapter therefore needs a provider-owned launcher that writes command output to trial files during execution.

## Goals

- Provide one provider-neutral sandbox contract for all three engines.
- Keep Fence-specific and Nono-specific behavior in separate provider packages.
- Select `fence` or `nono` through each engine's configuration.
- Require an explicit provider selection. Do not supply a default provider.
- Use the same task capabilities, public record schema, and inference contract with both providers.
- Give the agent, verifier, and inference processes different profiles.
- Give only the inference process GPU and inference-specific host grants.
- Preserve isolation, timeout, cancellation, cleanup, and partial-record behavior.
- Support local Qwen inference with CUDA on Linux and Metal on macOS.
- Keep all agent, verifier, and inference commands inside the selected sandbox.

## Non-goals

- A production plugin system for sandbox providers.
- Support for providers other than Fence and Nono.
- Docker or another container execution path.
- A final eval-framework decision.
- Comparative model-performance claims.
- Real-user consent, redaction, or contribution review.
- `satyrn-agent` compatibility.
- Resource limits that require the Nono CLI or `nono_py.limited.run`.

## Anti-goals

- Do not fall back to another provider or unsandboxed execution after an error.
- Do not select a provider silently.
- Do not duplicate the common inference, transfer, or Harbor lifecycle in each engine.
- Do not give the agent GPU devices, inference-specific `/proc` access, or model-provider credentials.
- Do not give the verifier network access, agent session data, or model credentials.
- Do not rewrite command strings to translate container paths.
- Do not claim macOS or Metal support from Linux evidence.
- Do not hide a preflight, proxy, hardware, or cleanup error behind a task score.

## Constraints

The spike uses Pi 1.6.1 and the pinned local Qwen model. The model, prompt, sampling configuration, and agent are not comparison variables. OpenRouter is not an inference provider for these trials.

The implementation must pin Fence and `nono-py`. It must record the selected provider, package revision, profile digests, host-profile digest, operating system, and architecture. The Nono integration uses the Python SDK and does not require the Nono CLI.

Linux uses `seccomp` enforcement for Nono. macOS uses the default enforcement mode. The agent uses a Nono filtering proxy for loopback inference. The verifier and inference server deny external network access.

Raw trial artifacts remain outside Git. The repository contains sanitized records and source hashes. A later dependency change requires new preflight and hardware evidence.

## Approaches

### Provider-neutral module with two adapters

A `satyrn_sandbox` package owns the common contract and shared behavior. The `satyrn_fence` and `satyrn_nono` packages implement provider-specific profiles and process execution. Engine configuration selects one adapter.

This approach gives all engines one seam. It also keeps provider differences out of the public task and trial contracts. This is the selected approach.

### Parallel provider packages with matching interfaces

A new `satyrn_nono` package can copy the `satyrn_fence` interface without moving common code. A factory in AgentClinic can select either package.

This approach changes less Fence code. It leaves common behavior under a provider-specific namespace and increases the chance of drift. This approach is rejected.

### Provider selection inside each engine

Each engine can construct its own Nono or Fence commands. This approach fits each native interface directly, but it duplicates isolation and cleanup behavior. This approach is rejected.

## Architecture

```text
Satyrn task capabilities
  |
  +-- Custom engine configuration -----+
  |                                    |
  +-- Pydantic Evals configuration ----+--> satyrn_sandbox
  |                                    |     - Provider-neutral host contract
  +-- Harbor environment configuration +     - Command and result types
                                         |     - Inference lifecycle
                                         |     - Artifact transfer
                                         |     - Harbor environment
                                         |
                                         +-- satyrn_fence
                                         |     - Fence profiles
                                         |     - Fence process runner
                                         |
                                         +-- satyrn_nono
                                               - Nono capability profiles
                                               - Proxy and process runner
                                               - Streaming command launcher
```

The common contract does not import Harbor or Pydantic Evals types. The provider packages do not import engine adapters. Each engine converts native results into the existing public trial record.

## Common contract

The `satyrn_sandbox` package contains these modules:

- `contract.py`: host profile and task-capability parsing.
- `provider.py`: the provider interface and the explicit two-provider factory.
- `process.py`: command requests, command results, and running-command interfaces.
- `profile.py`: logical agent, verifier, and inference profile inputs.
- `inference.py`: the pinned local Qwen server and health and offload checks.
- `pi_config.py`: the per-trial Pi endpoint configuration.
- `transfer.py`: declared file transfer and workspace snapshots.
- `harbor_environment.py`: provider-neutral Harbor environment behavior.
- `harbor_agent.py`: the shared Pi agent for Harbor.

A `SandboxProvider` supplies these operations:

```python
preflight() -> PreflightResult
write_profile(request: ProfileRequest, destination: Path) -> str
create_runner() -> ProcessRunner
package_revision() -> str
```

A `ProcessRunner` starts and operates a `CommandRequest`. A running command supports `wait()` and `stop()`. The existing `CommandRequest` fields remain provider-neutral. Its `profile_path` names the trusted provider profile for that command.

The provider factory accepts only `fence` and `nono`. An unknown provider or a missing host-provider section causes a preflight error before the agent starts.

The existing Fence modules move common code to `satyrn_sandbox`. Fence retains its profile builder and process runner. Public imports that the engines use can remain as thin aliases during this cycle.

## Engine configuration

Custom and Pydantic Evals use an explicit configuration object:

```python
@dataclass(frozen=True)
class EngineConfig:
    sandbox_provider: Literal["fence", "nono"]
    host_profile_path: Path
```

Their command-line interfaces require `--sandbox fence` or `--sandbox nono`. The existing local host-profile path remains the default host-profile location. An explicit `--host-profile` option can select another local profile.

`prepare_attempt()` receives the configuration and stores the provider with the attempt. `AttemptSandbox` uses the provider factory. It does not read a provider from the task.

Harbor selects the provider through its environment configuration:

- `satyrn_fence.harbor_environment:FenceEnvironment`
- `satyrn_nono.harbor_environment:NonoEnvironment`

Both classes delegate to the common Harbor environment. The existing `host_profile_path` environment keyword selects the local host profile.

The task schema removes `sandbox.provider`. It retains `hardware`, `network`, `artifacts`, and `toolchains`. Task schema version 2 remains in use because the contract is still under review and has not merged.

## Host profile

Host profile schema version 2 contains provider-specific sections:

```json
{
  "schema_version": 2,
  "providers": {
    "fence": {
      "executable": "/absolute/path/to/fence",
      "package_revision": "0.1.68+<source-revision>+patch.<digest>"
    },
    "nono": {
      "package_revision": "0.16.0"
    }
  },
  "inference_executable": "/absolute/path/to/llama-server",
  "inference_package_revision": "b9190+<source-revision>",
  "model_path": "/absolute/path/to/Qwen3.8-27B-Q4_K_M.gguf",
  "model_sha256": "<64-lowercase-hex-digits>",
  "toolchain_paths": {
    "pi": ["/absolute/path/to/pi"],
    "python": ["/absolute/path/to/python"],
    "llama.cpp": ["/absolute/path/to/llama.cpp/runtime"],
    "node": ["/absolute/path/to/node", "/nix/store/<node-runtime-closure>"]
  }
}
```

`pi`, `python`, and `llama.cpp` are required. `node` is optional and carries the Node runtime closure. A task that needs another runtime must declare it in `toolchain_paths` first. The loader rejects an unknown toolchain name.

A host profile can contain one or both providers. The selected provider section is required. The Nono preflight uses `importlib.metadata` to compare the installed `nono-py` distribution with the declared revision. The Fence preflight uses the pinned executable and package revision.

Fence 0.1.68 denies the `/proc/self/task/<tid>/comm` write that CUDA uses to name a worker thread. The pinned Fence source build adds a Landlock rule for writes in the `/proc/self` subtree of the current process. The build does not change the bwrap mount plan or disable Landlock or seccomp. `SOURCE.json` records the patch and its digest. The package revision and the binary build marker contain the digest. Preflight rejects a build-marker mismatch.

The host profile remains a trusted local input. It cannot add task permissions. The public record contains its digest rather than its local paths.

## Profiles and permissions

`ProfileRequest` supports three phases: `agent`, `verifier`, and `inference`. It also accepts a `toolchains` tuple. When the tuple is empty, each phase uses its default toolchain names. When the tuple is present, the selected toolchains replace the defaults for that phase.

The agent profile permits the trial workspace, scratch directory, Pi state, and required toolchains. It permits loopback inference access. It does not permit GPU devices or inference-specific host grants.

The inference profile permits the model, inference runtime, trial log files, scratch directory, and required loopback port. It permits the required CUDA or Metal devices. On Linux with Nono, it also permits the `/proc` and CPU-topology paths established by the Nono CUDA qualification.

The verifier profile permits the artifact snapshot, hidden grader, result directory, and required toolchains. It denies network access and contains no model credential or agent session location. The calculator task declares `python` and `node` because its grader runs Node and Fence starts its helper shell from the Python runtime tree.

Each provider writes a trusted profile outside the agent workspace. `write_profile()` returns the profile SHA-256 digest. The public record contains agent, verifier, and inference profile digests.

## Nono process execution

The `satyrn_nono` profile builder converts logical profile inputs into a versioned JSON declaration. The declaration contains file grants, device grants, network mode, and loopback-port values. The process runner reconstructs a `CapabilitySet` from that trusted declaration.

For each command, the runner starts a provider-owned worker in a new process session. The worker calls `sandboxed_exec()`. The runner tracks the worker and its descendant process groups.

A provider-owned launcher starts the requested command with structured arguments. It connects command stdout and stderr to the requested trial files. This arrangement streams inference logs while `sandboxed_exec()` waits for the command to exit. The launcher does not use shell command strings.

The agent profile uses `proxy_only()`. The runner starts one filtering proxy for that command and allows only `127.0.0.1` and `localhost`. It sets `NO_PROXY` and `no_proxy` to empty strings. It shuts down the proxy after normal exit, timeout, cancellation, or startup failure.

The verifier profile uses `block_network()`. The inference profile uses `block_network()` with the declared loopback-port grant. Linux commands use `enforcement_mode="seccomp"`.

On internal timeout, Nono returns exit code 124 after stopping descendants. On external cancellation, the runner discovers descendant process groups, stops them, waits for the worker, and propagates cancellation. A cleanup error produces exit code 125 where a command result is available. The public record also retains the cleanup error.

The runner does not use `nono_py.limited.run`. Resource-limit support remains outside this cycle.

## Shared inference

`LocalQwenServer` accepts the common runner interface. It starts the pinned inference executable with the inference profile and checks the package revision before startup.

The command enables `-lv 4` so the runtime records tensor placement. Readiness requires a successful health response and CUDA or Metal offload evidence in the live runtime log. Startup failure closes the server and proxy before the agent can start.

Pi uses the loopback endpoint through the agent sandbox. The agent does not start the inference executable and does not receive the inference profile.

The provider-neutral server keeps the existing deterministic generation checks. CUDA and Metal evidence remain platform-specific acceptance gates.

The CUDA runtime must resolve `libcuda.so.1` inside the sandbox. A plain start of the inference executable fails under Fence. The loader reports `libcuda.so.1: cannot open shared object file`. The cause is the runpath. The executable names `/run/opengl-driver/lib`, and the Fence hardware profile grants devices but not that directory.

A read grant for `/run/opengl-driver` alone does not correct the failure. A read grant for the parent `/run` does correct it, but `/run` also holds unrelated state, so the shared code does not use that grant.

The server therefore starts through the ELF interpreter of the inference executable and passes `--library-path` with the driver directories in the host-profile closure. Nono needs no such workaround because it already grants `/run/opengl-driver`. The shared code applies one start command to both providers.

A dependency listing is the cheap check before an exclusive GPU window. Run the interpreter with `--library-path <driver dirs> --list <inference executable>` through the inference profile. On Linux, both providers resolve `libcuda.so.1`, `libcudart.so.12`, `libcublas.so.12`, and `libggml-cuda.so.0` with exit status 0. This check proves loader resolution only. It does not prove device use, offload, or generation, so both CUDA gates stay required.

## Harbor integration

The common Harbor environment owns trial paths, profile selection, inference startup, verifier snapshots, path mapping, file transfer, and metadata persistence. It accepts a provider instance during construction.

`FenceEnvironment` and `NonoEnvironment` supply the provider name and Harbor environment type. They contain no separate lifecycle implementation.

The Harbor agent and verifier use the common environment interface. Environment setup, agent, verifier, proxy, hardware, and cleanup errors remain distinct. Harbor configuration objects remain outside the public record.

The existing rejection of Docker declarations, resource declarations, credentials, unsafe paths, and unsupported user overrides applies to both providers.

## Public records

The sandbox metadata uses `provider` with values `fence` or `nono`. It replaces `fence_package_revision` with `package_revision`. It adds `inference_profile_sha256` beside the agent and verifier profile digests.

The public record retains the inference package revision, host-profile digest, platform, architecture, hardware qualification, preflight result, and cleanup result. It contains no host paths or proxy credentials.

Public record schema version 2 remains in use because the revised contract has not merged. The schema accepts both providers and rejects an unknown provider. Retained version 1 records remain invalid.

The error schema adds the `proxy` stage. Preflight, proxy, hardware, and cleanup errors produce `sandbox_failed`. An unstarted grader does not produce fabricated expected-check results.

## Behavioral tests

The Testing Value Gate requires automated tests for provider selection, parsing, public contracts, process behavior, and security-sensitive behavior.

Unit and contract tests must cover:

- Required provider selection for custom and Pydantic Evals.
- Harbor provider selection through the two environment classes.
- Rejection of an unknown provider or a missing provider section.
- Task parsing without a provider field.
- Host profile parsing and Nono package-revision mismatch.
- Provider-specific profile permissions for all three phases.
- Public records for Fence and Nono, including all three profile digests.
- No credential interpolation or host-path leakage.
- Nono launcher log streaming with a real child process.
- Common Harbor behavior with both providers.

Real sandbox tests must cover both providers:

- Outside reads and writes fail.
- The agent cannot read hidden grader material.
- Parallel trials cannot access each other's private paths.
- The agent can use local inference but cannot use external network destinations.
- The verifier cannot use the network or read agent session data.
- Ambient credentials are absent.
- Artifact transfer rejects symbolic links and unsafe paths.
- Timeout and external cancellation stop children and grandchildren.
- Proxy and process cleanup leave no worker or inference process.
- CUDA inference uses the RTX 3090 on Linux.
- Metal inference uses the supported Mac GPU on macOS.

The existing real Nono behavior matrix moves to the shared adapter tests. The existing real Fence matrix remains as regression coverage. Unit-only test suites exclude opt-in hardware tests.

Static configuration and documentation changes use direct schema parsing, generated-input parity checks, link checks, and source inspection rather than new tests that restate file contents.

## Engine acceptance matrix

Each engine must complete one mechanically valid AgentClinic trial with each provider on Linux. This produces six trials. Each trial must have a completed agent, a completed grader, four expected-ID results, a layout result, and no sandbox or cleanup error.

A macOS contributor must complete the same six-trial matrix with Metal. Linux evidence cannot satisfy the macOS gate.

The known-good grader fixture must pass. The known-broken fixture must fail only the expected language check. These grader checks remain independent of provider selection.

The six trials are integration evidence. They do not provide comparative performance scores.

## Documentation changes

The implementation must update:

- The AgentClinic README and walkthrough with explicit provider-selection commands.
- The comparison protocol with the provider-neutral task and engine responsibilities.
- The shared host-profile example.
- The Fence and Nono spike instructions to use the shared adapters.
- The evidence manifests with provider and profile information.
- The approved Fence design with a link to this revised provider-selection design.
- The Fence implementation plan with `superseded` status, a result summary, and a link to the new implementation plan. Move it to the plan archive.

No current operating instruction can select Docker. Historical Docker evidence must remain identified as superseded exploration.

## Builder decisions

The builder can decide these implementation details within the design constraints:

- The Nono worker and launcher argument serialization.
- The precise Nono JSON profile schema and process-group discovery helpers.
- The compatibility aliases that limit churn in existing Fence imports.
- The detailed Harbor method signatures required by Harbor 0.28.0.
- The command-line parser structure shared by custom and Pydantic Evals.
- The concrete qualification entry points and sanitized evidence file names.

The builder must record these choices and their evidence. The builder cannot add a provider default, an unsandboxed fallback, a Docker path, or a new task permission.

## Acceptance criteria

- All three engines select Fence or Nono through explicit engine configuration.
- No agent, verifier, or inference command operates outside the selected sandbox.
- The task contains capabilities rather than a provider selection.
- The agent, verifier, and inference profiles have separate permissions and recorded digests.
- The common public schema accepts every Fence and Nono trial record.
- All shared, engine, and real sandbox behavior tests pass.
- Both providers pass local Qwen CUDA inference on the RTX 3090.
- Six mechanically valid Linux AgentClinic trials pass the mechanical trial rule.
- A macOS contributor supplies the equivalent Metal and six-trial evidence.
- Timeout, cancellation, proxy cleanup, and partial-record behavior have real-process evidence.
- The known-good and known-broken grader cases retain their expected results.
- The documentation and manifests identify revisions, profiles, hosts, results, and retention.
- The PR review loop records every finding and its outcome.
