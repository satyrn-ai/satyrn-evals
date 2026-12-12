# Nono and Fence Three-Engine Sandbox Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: active

**Goal:** Add explicit Fence and Nono selection to the existing AgentClinic engines and complete the approved sandbox, hardware, and comparison evidence.

**Architecture:** Move common code from `spikes/shared/satyrn_fence/` into `spikes/shared/satyrn_sandbox/`. Keep provider-specific profiles and process execution in thin Fence and Nono packages. The existing custom, Pydantic Evals, and Harbor adapters select a provider through engine configuration. The pinned AgentClinic suite remains unchanged.

**Tech Stack:** Python 3.14, asyncio, unittest, JSON Schema 4.25.1, Fence 0.1.68, `nono-py==0.16.0`, llama.cpp b9190, Pi 1.6.1, Pydantic Evals 2.80.0, Harbor 0.28.0, Qwen3.8-27B-Q4_K_M.gguf, CUDA on Linux, Metal on macOS.

**Spec:** [Nono and Fence sandboxes for the three-engine comparison](../specs/2026-12-11-nono-three-engine-sandbox-design.md)

**Retained requirements:** [Fence sandbox for the three-engine comparison](../specs/2026-12-10-fence-three-engine-sandbox-design.md)

**Task source:** `andrevanzuydam/mellum-worker`, `learn/code/suites/easy`, commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`, MIT license. The imported suite is in `spikes/2026-12-10-agentclinic-three-engine/suite/`.

## Global Constraints

- Require an explicit `fence` or `nono` selection in every engine configuration.
- Do not supply a provider default, provider fallback, unsandboxed fallback, or Docker execution path.
- Keep provider selection out of the task. The task declares only `hardware`, `network`, `artifacts`, and `toolchains`.
- Preserve the imported AgentClinic suite and its source pin. Do not edit files under `suite/` to implement this design.
- Operate every agent, verifier, inference, and task-controlled setup command inside the selected sandbox.
- Give the agent, verifier, and inference process separate profiles and record all three profile digests.
- Give only the inference process GPU devices, model access, and inference-specific host grants.
- Give the verifier no network access, model credential, or agent session data.
- Use Pi 1.6.1 and the same local Qwen model, prompt, sampling configuration, and agent for model-driven comparisons on one host.
- Use `nono-py==0.16.0` through the Python SDK. Do not require the Nono CLI or `nono_py.limited.run`.
- Use `seccomp` enforcement for Nono on Linux and the default enforcement mode on macOS.
- Clear `NO_PROXY` and `no_proxy` for the Nono agent. Permit only `127.0.0.1` and `localhost` through its filtering proxy.
- Do not use OpenRouter or external agent networking.
- Do not rewrite shell strings to translate paths and do not create global `/app`, `/tests`, or `/logs` directories.
- Record package revisions, profile digests, host-profile digest, platform, architecture, preflight, hardware, and cleanup.
- Build Fence from its pinned source with the recorded `/proc/self` write patch. CUDA uses this path to name worker threads. Do not disable Landlock or seccomp.
- Retain raw artifacts outside Git until the framework decision, then delete them. Commit only sanitized records and source hashes.
- Preserve failed results. Do another run only for diagnosis and retain both results.
- Preserve the preregistered run counts in the approved Fence plan. Do not add comparison runs without a protocol amendment.
- Treat model task success as separate from the mechanical engine gate.
- Write behavior tests before implementation and observe each expected failure.
- Use direct inspection for static documents and dependency pins. Do not add tests that only restate those records.
- Do not claim macOS or Metal support from Linux evidence.
- Use only models permitted by `docs/adr/0001-use-open-weight-models.md` for development and review.
- Do not close issue #8 or select an eval framework in this cycle.

## Review Focus

- Unknown provider or missing provider section: preflight must stop the trial before agent startup. Tasks 2, 5, 7, and 8 own the tests.
- Proxy startup, timeout, cancellation, or cleanup error: no worker or descendant can remain, and the record must retain the error. Tasks 5, 6, and 9 own the tests and real-process evidence.
- Malicious paths, symbolic links, credentials, or task permissions: the agent must not reach host files or verifier material. Tasks 2, 4, 8, and 9 own the tests.
- Healthy HTTP response without GPU offload: inference startup must fail before the agent starts. Tasks 6 and 9 own the tests.
- Package, model, platform, or evidence drift: the affected gate must fail rather than borrow another host or provider result. Tasks 3, 4, 6, 9, and 13 own the tests and evidence.
- Verifier-only grader qualification: no agent or inference process can start. Task 7 owns the interface test and Task 9 owns the real-provider evidence.

## File Structure

- `spikes/shared/satyrn_sandbox/contract.py`: Task capabilities and provider-specific host-profile parsing.
- `spikes/shared/satyrn_sandbox/provider.py`: Provider protocol, preflight result, and explicit two-provider factory.
- `spikes/shared/satyrn_sandbox/process.py`: Command values and running-command protocols.
- `spikes/shared/satyrn_sandbox/profile.py`: Logical agent, verifier, and inference profile inputs and canonical profile writing.
- `spikes/shared/satyrn_sandbox/transfer.py`: Safe declared-file transfer and workspace snapshots.
- `spikes/shared/satyrn_sandbox/inference.py`: Local Qwen lifecycle, health, generation, and offload checks.
- `spikes/shared/satyrn_sandbox/pi_config.py`: Per-trial Pi endpoint configuration.
- `spikes/shared/satyrn_sandbox/harbor_environment.py`: Common Harbor lifecycle and provider delegation.
- `spikes/shared/satyrn_sandbox/harbor_paths.py`: Structured Harbor path mapping and declaration checks.
- `spikes/shared/satyrn_sandbox/harbor_agent.py`: Shared Pi agent for Harbor.
- `spikes/shared/satyrn_sandbox/agent.py`: Pi and deterministic substitute-agent command contracts.
- `spikes/shared/satyrn_sandbox/qualify.py`: Provider-neutral behavior qualification entry point.
- `spikes/shared/satyrn_sandbox/hardware.py`: CUDA and Metal qualification records.
- `spikes/shared/satyrn_fence/provider.py`: Fence implementation of the common provider protocol.
- `spikes/shared/satyrn_fence/profile.py`: Fence profiles and executable preflight.
- `spikes/shared/satyrn_fence/process.py`: Fence process execution and compatibility aliases.
- `spikes/shared/satyrn_fence/harbor_environment.py`: Thin Harbor provider selector.
- `spikes/shared/satyrn_nono/profile.py`: Versioned Nono declarations and SDK preflight.
- `spikes/shared/satyrn_nono/provider.py`: Nono implementation of the common provider protocol.
- `spikes/shared/satyrn_nono/process.py`: Async worker, proxy, timeout, and cancellation lifecycle.
- `spikes/shared/satyrn_nono/process_groups.py`: Descendant process-group discovery and signalling.
- `spikes/shared/satyrn_nono/worker.py`: Trusted Nono SDK worker.
- `spikes/shared/satyrn_nono/launcher.py`: Structured command launcher with live file output.
- `spikes/shared/satyrn_nono/harbor_environment.py`: Thin Harbor provider selector.
- `spikes/shared/tests/`: Unit, contract, real-process, and opt-in real-sandbox tests.
- `spikes/2026-12-10-agentclinic-three-engine/agentclinic/`: Explicit engine configuration, attempt lifecycle, public records, and evidence conversion.
- `spikes/2026-12-09-framework-walkthrough/eval_spike/`: Calculator adapters using the common package.
- `docs/research/` and `spikes/*/evidence/`: Sanitized commands, results, revisions, hashes, and platform evidence.

---

### Task 1: Extract the Provider-Neutral Core

**Files:**
- Create: `spikes/shared/satyrn_sandbox/__init__.py`
- Create: `spikes/shared/satyrn_sandbox/process.py`
- Create: `spikes/shared/satyrn_sandbox/profile.py`
- Create: `spikes/shared/satyrn_sandbox/transfer.py`
- Create: `spikes/shared/satyrn_sandbox/pi_config.py`
- Modify: `spikes/shared/satyrn_fence/process.py`
- Modify: `spikes/shared/satyrn_fence/profile.py`
- Modify: `spikes/shared/satyrn_fence/transfer.py`
- Modify: `spikes/shared/satyrn_fence/pi_config.py`

**Interfaces:**
- Produces: the existing `CommandRequest` and `CommandResult` values without field changes.
- Produces: `RunningCommand` with async `wait() -> CommandResult` and `stop() -> None`.
- Produces: `ProcessRunner` with async `start(request: CommandRequest) -> RunningCommand` and `run(request: CommandRequest) -> CommandResult`.
- Produces: `write_profile(profile: dict, destination: Path) -> str` for canonical JSON and its SHA-256 digest.
- Retains: the current `ProfileRequest`, transfer functions, and Pi configuration functions through thin Fence aliases. Task 3 changes the profile phases.

- [ ] **Step 1: Create the feature-cycle record**

  Create a GitHub issue for shared Nono integration and provider selection. Link issue #8, the approved spec, and PR 18. Update PR 18 with `Closes #N` for the new issue and a link to the spec.

- [ ] **Step 2: Record the behavior baseline**

  This task moves code without changing behavior. The Testing Value Gate requires the existing suites instead of new tests that restate moved code.

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: 65 tests complete with 55 passes and 10 expected real-Fence skips.

  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: 32 tests pass with no skip.

- [ ] **Step 3: Move the common values and protocols**

  Move the dataclasses, protocols, canonical profile writer, transfer functions, and Pi configuration functions to their new modules. Keep Fence imports as thin aliases. Do not change profile permissions, process timing, transfer rules, or Pi configuration values.

- [ ] **Step 4: Prove behavior preservation**

  Operate both commands from Step 2.
  Expected: the same 55 shared passes, 10 expected skips, and 32 AgentClinic passes occur with no new skip.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared/satyrn_sandbox spikes/shared/satyrn_fence
  git commit -m "refactor(spike): extract provider-neutral sandbox core"
  ```

### Task 2: Revise the Task and Host Contracts

**Files:**
- Create: `spikes/shared/satyrn_sandbox/contract.py`
- Create: `spikes/shared/satyrn_sandbox/task.schema.json`
- Modify: `spikes/shared/satyrn_fence/contract.py`
- Modify: `spikes/shared/satyrn_fence/profile.py`
- Modify: `spikes/shared/satyrn_fence/inference.py`
- Modify: `spikes/shared/satyrn_fence/qualify.py`
- Modify: `spikes/shared/satyrn_fence/harbor_environment.py`
- Modify: `spikes/shared/host-profile.example.json`
- Modify: `spikes/shared/SOURCE.json`
- Modify: `spikes/shared/tests/test_contract.py`
- Modify: `spikes/shared/tests/test_profile.py`
- Modify: `spikes/shared/tests/test_inference.py`
- Modify: `spikes/shared/tests/test_fence_integration.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/task.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/task.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_task.py`

**Interfaces:**
- Produces: `ProviderName = Literal["fence", "nono"]`.
- Produces: `SandboxDeclaration(hardware: str, network: str, artifacts: tuple[str, ...], toolchains: tuple[str, ...])`.
- Produces: `FenceProviderConfig(executable: Path, package_revision: str)` and `NonoProviderConfig(package_revision: str)`.
- Produces: `HostProfile(providers: dict[str, FenceProviderConfig | NonoProviderConfig], inference_executable: Path, inference_package_revision: str, model_path: Path, model_sha256: str, toolchain_paths: dict[str, tuple[Path, ...]])`.
- Produces: `HostProfile.provider_config(name: ProviderName) -> FenceProviderConfig | NonoProviderConfig`.
- Produces: `ProviderConfigError(ValueError)` for an absent selected provider section.
- Retains: `load_sandbox_declaration(task_path: Path)` and `load_host_profile(profile_path: Path)`.

- [ ] **Step 1: Record the Nono dependency pin**

  Add `nono-py` version `0.16.0` to `spikes/shared/SOURCE.json`. Use direct JSON parsing for this static record. Do not add a version-assertion test.

- [ ] **Step 2: Write failing task-contract tests**

  Add `test_task_capabilities_do_not_select_a_provider`. Require this exact capability object:

  ```json
  {
    "hardware": "local-qwen",
    "network": "loopback-only",
    "artifacts": ["workspace"],
    "toolchains": ["pi", "python", "llama.cpp"]
  }
  ```

  Prove rejection of `sandbox.provider`, schema version 1, external networking, missing toolchains, and engine-specific permission fields. Prove that `SOURCE.json` still names the pinned AgentClinic revision by direct inspection, not a new test.

- [ ] **Step 3: Write failing host-contract tests**

  Prove acceptance of a Fence-only, Nono-only, and two-provider version 2 profile. Prove rejection of version 1, an unknown provider section, a relative Fence executable, an empty Nono revision, and a model-digest mismatch. Prove that `provider_config("nono")` raises `ProviderConfigError` when that section is absent.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with jsonschema==4.25.1 python -m unittest tests.test_contract -v`
  Expected: FAIL because the common contract and host schema version 2 do not exist.

- [ ] **Step 5: Implement both loaders and update the public task**

  Use JSON Schema for the task and explicit checks for the trusted host profile. Keep the existing absolute-path, toolchain, and model-digest checks. Return typed provider configurations. Update `task.json` and the example host profile to the exact structures in the spec. Do not change the imported suite.

- [ ] **Step 6: Adapt current Fence callers and operate the regression suites**

  Replace direct `fence_executable` and `fence_package_revision` fields with the typed Fence provider configuration. Keep the current Fence behavior unchanged.

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: PASS for both commands. Only opt-in real-Fence tests skip.

- [ ] **Step 7: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine/task.json spikes/2026-12-10-agentclinic-three-engine/agentclinic spikes/2026-12-10-agentclinic-three-engine/tests
  git commit -m "feat(spike): separate task capabilities from host providers"
  ```

### Task 3: Implement Fence and Three Phase Profiles

**Files:**
- Create: `spikes/shared/satyrn_sandbox/provider.py`
- Create: `spikes/shared/satyrn_fence/provider.py`
- Create: `spikes/shared/tests/test_fence_provider.py`
- Modify: `spikes/shared/satyrn_fence/profile.py`
- Modify: `spikes/shared/satyrn_fence/process.py`
- Modify: `spikes/shared/satyrn_fence/qualify.py`
- Modify: `spikes/shared/satyrn_fence/harbor_environment.py`
- Modify: `spikes/shared/tests/test_profile.py`
- Modify: `spikes/shared/tests/test_fence_integration.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_sandbox.py`

**Interfaces:**
- Consumes: `HostProfile`, `FenceProviderConfig`, and the common process protocols.
- Produces: `PreflightResult(version: str, package_revision: str, capabilities: tuple[str, ...])`.
- Produces: `SandboxProvider` with `preflight()`, `write_profile(request, destination)`, `create_runner()`, and `package_revision()`.
- Produces: `FenceProvider(host: HostProfile)`.
- Produces: `ProfileRequest(phase: Literal["agent", "verifier", "inference"], trial_root: Path, workspace: Path, verifier_root: Path | None, scratch_root: Path, pi_state: Path | None, inference_port: int | None, hardware: bool)`.
- Retains: `build_profile()`, `preflight()`, `write_profile()`, and `FenceProcessRunner` as compatibility entry points.

- [ ] **Step 1: Write failing provider tests**

  Prove that `FenceProvider.package_revision()` returns `0.1.68+3e0a1b871bc4187731f55b92de039751214a0032`. Prove that `create_runner()` uses the configured absolute executable. Prove that `write_profile()` returns the same digest as the canonical writer.

- [ ] **Step 2: Write failing three-phase permission tests**

  Prove that the agent profile has no GPU devices, model access, or inference-specific host grants. Prove that the verifier profile has no model, Pi state, credentials, or network permission. Prove that the inference phase has the model, inference runtime, log, scratch, loopback, and required GPU grants. The provider rejects `hardware=True` for agent and verifier requests. Only an inference request can receive GPU grants.

- [ ] **Step 3: Extend preflight regression tests**

  Prove rejection of package drift, an unpinned executable, missing Linux capabilities, and failed macOS Seatbelt preflight. Return the common `PreflightResult.version` from the existing Fence preflight behavior.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with jsonschema==4.25.1 python -m unittest tests.test_fence_provider tests.test_profile -v`
  Expected: FAIL because `FenceProvider` and inference profiles do not exist.

- [ ] **Step 5: Implement the provider and three-phase Fence policy**

  Extract the typed Fence configuration during construction. Implement the common protocol with the existing builder, runner, and preflight logic. Derive hardware grants only when `phase == "inference"` and `hardware` is true. Reject `hardware=True` for every other phase. Require Pi state and a loopback port for the agent, a verifier root for the verifier, and a loopback port for inference.

- [ ] **Step 6: Give current Fence inference callers a dedicated profile**

  Update `AttemptSandbox`, `FenceEnvironment`, and hardware qualification to create an inference profile and pass it to `LocalQwenServer`. Keep agent and verifier profiles unchanged. Public metadata changes wait for Tasks 7 and 8, so retained schema version 2 records keep their current fields in this task.

- [ ] **Step 7: Operate the provider and regression tests**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: PASS with no new skip.

- [ ] **Step 8: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py spikes/2026-12-10-agentclinic-three-engine/tests/test_sandbox.py
  git commit -m "feat(spike): adapt Fence to three sandbox profiles"
  ```

### Task 4: Build Nono Profiles and Preflight

**Files:**
- Create: `spikes/shared/satyrn_nono/__init__.py`
- Create: `spikes/shared/satyrn_nono/profile.py`
- Create: `spikes/shared/tests/test_nono_profile.py`

**Interfaces:**
- Consumes: `HostProfile`, `NonoProviderConfig`, and the final `ProfileRequest` from Task 3.
- Produces: `build_profile(request: ProfileRequest, host: HostProfile) -> dict` using declaration schema version 1.
- Produces: `preflight(host: HostProfile) -> PreflightResult` using `importlib.metadata.version("nono-py")`.
- Produces: declarations that Task 5 can convert into `CapabilitySet` values.
- Produces: `capabilities_from_profile(path: Path, proxy: ProxyHandle | None = None) -> CapabilitySet`. The worker passes the active proxy only for an agent profile.

- [ ] **Step 1: Write failing agent and verifier declaration tests**

  Require `proxy_only` for the agent, allowed hosts `127.0.0.1` and `localhost`, and empty `NO_PROXY` values supplied by the runner contract. Require `block_network` for the verifier. Prove that the agent has no model, GPU, `/proc`, hidden-grader, or ambient-credential grant. Prove that the verifier has no agent session, model, or network grant.

- [ ] **Step 2: Write failing inference declaration tests**

  Require read-only model access, inference-runtime access, trial-log writes, scratch writes, and the declared loopback port. On Linux, require `/proc` read-write access, `/sys/devices/system/cpu/online` read access, `/run/opengl-driver` read access when present, and only the established NVIDIA grants. On macOS, require the default enforcement mode and Metal runtime access without Linux grants.

- [ ] **Step 3: Write failing preflight tests**

  Use patched distribution metadata to prove acceptance of `0.16.0` and rejection of `0.15.0`. Prove that preflight does not invoke the Nono CLI or `nono_py.limited.run`. Prove rejection of an unsupported platform before agent startup.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with nono-py==0.16.0 python -m unittest tests.test_nono_profile -v`
  Expected: FAIL because `satyrn_nono.profile` does not exist.

- [ ] **Step 5: Implement declarations and SDK preflight**

  Use canonical JSON with a `schema_version` field and explicit file, device, network, and loopback grants. Reuse the trusted paths established by the Nono spike. Compare installed and declared revisions before any agent command. Do not add a CLI dependency.

- [ ] **Step 6: Operate the tests**

  Operate the command from Step 4.
  Expected: PASS without real sandbox execution.

- [ ] **Step 7: Commit**

  ```bash
  git add spikes/shared/satyrn_nono spikes/shared/tests/test_nono_profile.py
  git commit -m "feat(spike): build least-privilege Nono profiles"
  ```

### Task 5: Implement Nono Execution and Provider Selection

**Files:**
- Create: `spikes/shared/satyrn_nono/provider.py`
- Create: `spikes/shared/satyrn_nono/process.py`
- Create: `spikes/shared/satyrn_nono/process_groups.py`
- Create: `spikes/shared/satyrn_nono/worker.py`
- Create: `spikes/shared/satyrn_nono/launcher.py`
- Create: `spikes/shared/tests/test_nono_process.py`
- Create: `spikes/shared/tests/test_provider.py`
- Modify: `spikes/shared/satyrn_sandbox/provider.py`

**Interfaces:**
- Produces: `create_provider(name: ProviderName, host: HostProfile) -> SandboxProvider`.
- Produces: `NonoProvider(host: HostProfile)` implementing the common provider protocol.
- Produces: `NonoProcessRunner.start(request: CommandRequest) -> RunningNonoCommand` and `run(request) -> CommandResult`.
- Produces: `RunningNonoCommand.wait() -> CommandResult` and `stop() -> None`.
- Produces: a worker JSON request and result contract owned by `worker.py`.
- Produces: `python -m satyrn_nono.launcher <request.json>` for structured argv, cwd, environment, stdout, and stderr values.

- [ ] **Step 1: Write failing factory tests**

  Prove that `create_provider("fence", host)` and `create_provider("nono", host)` return the matching adapter. Prove rejection of `"docker"`, an empty value, and a missing selected host-provider section. Prove that the factory has no default.

- [ ] **Step 2: Write failing launcher streaming tests**

  Start a real child that writes stdout and stderr, sleeps, and then exits. While the child remains active, require both files to contain the output. Prove preservation of argument boundaries, exit status, and file cleanup after failure. Prove that no shell command string is used.

- [ ] **Step 3: Write failing runner lifecycle tests**

  Use fake subprocess boundaries for unit-only cases. Cover normal exit, missing executable, startup failure, timeout exit 124, external cancellation, proxy startup failure, and injected cleanup failure exit 125. Include a child and grandchild in process-group cases. Prove proxy shutdown on every exit path and propagation of `asyncio.CancelledError` after cleanup.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with nono-py==0.16.0 python -m unittest tests.test_provider tests.test_nono_process -v`
  Expected: FAIL because the factory and Nono process modules do not exist.

- [ ] **Step 5: Implement the worker and streaming launcher**

  Reconstruct `CapabilitySet` from the trusted declaration. Start the launcher through `sandboxed_exec()` with structured arguments. Connect requested command output directly to trial files so readers see logs during execution. Write a structured worker result for the runner. Use `seccomp` on Linux and `auto` on macOS.

- [ ] **Step 6: Implement the async runner and provider factory**

  Start each worker in a new process session. Track the worker and its descendant process groups. Start one filtering proxy per agent command, clear both `NO_PROXY` variables, and stop the proxy in `finally` paths. Use `block_network()` for verifier and inference profiles. Stop descendants and await worker exit during timeout and cancellation.

- [ ] **Step 7: Operate unit and real-launcher checks**

  Operate the command from Step 4.
  Expected: PASS with no surviving test process and no real-sandbox test included in this unit suite.

- [ ] **Step 8: Commit**

  ```bash
  git add spikes/shared/satyrn_sandbox/provider.py spikes/shared/satyrn_nono spikes/shared/tests/test_nono_process.py spikes/shared/tests/test_provider.py
  git commit -m "feat(spike): execute streamed commands through Nono"
  ```

### Task 6: Share Inference Across Providers

**Files:**
- Create: `spikes/shared/satyrn_sandbox/inference.py`
- Modify: `spikes/shared/satyrn_fence/inference.py`
- Modify: `spikes/shared/tests/test_inference.py`
- Modify: `spikes/shared/tests/test_pi_config.py`

**Interfaces:**
- Consumes: `HostProfile`, `CommandRequest`, `ProcessRunner`, and `RunningCommand`.
- Produces: `LocalQwenServer.start(host: HostProfile, runner: ProcessRunner, profile_path: Path, trial_root: Path, port: int, ready_timeout_seconds: float = 300.0) -> LocalQwenServer`.
- Retains: `generate(prompt: str, timeout_seconds: float) -> InferenceResult` and `close() -> None`.
- Requires: callers supply the dedicated inference profile from Task 3 rather than the agent profile.

- [ ] **Step 1: Write failing provider-neutral inference tests**

  Use a fake common runner and fake OpenAI-compatible server. Cover readiness timeout, occupied port, non-200 response, malformed response, missing CUDA or Metal offload evidence, and cancellation during model loading. Assert that `close()` stops the server and descendants.

- [ ] **Step 2: Add live-log and command-contract assertions**

  Require `-lv 4` in the inference argv. Prove that readiness reads the live runtime log and rejects a healthy server without backend and offload lines. Prove that the request uses an inference profile path and `expose_ports=(port,)`.

- [ ] **Step 3: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 python -m unittest tests.test_inference tests.test_pi_config -v`
  Expected: FAIL because the common inference module and debug logging flag do not exist.

- [ ] **Step 4: Move and generalize the inference server**

  Depend only on common process protocols. Preserve pinned package checks, loopback allocation, model digest, context `32768`, seed `1`, deterministic sampling, and response parsing. Keep platform-specific CUDA and Metal offload gates.

- [ ] **Step 5: Operate inference and Pi configuration tests**

  Operate the command from Step 3.
  Expected: PASS with no surviving fake server.

- [ ] **Step 6: Commit**

  ```bash
  git add spikes/shared/satyrn_sandbox/inference.py spikes/shared/satyrn_fence/inference.py spikes/shared/tests/test_inference.py spikes/shared/tests/test_pi_config.py
  git commit -m "refactor(spike): share local Qwen inference across providers"
  ```

### Task 7: Add Explicit Custom and Pydantic Provider Selection

**Files:**
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/config.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_config.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/custom_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/pydantic_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/public-record.schema.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_async_pydantic.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_pydantic_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_public_schema.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_sandbox.py`

**Interfaces:**
- Produces: `EngineConfig(sandbox_provider: ProviderName, host_profile_path: Path)` as a frozen dataclass.
- Produces: `parse_engine_args(argv: Sequence[str] | None = None) -> EngineConfig` with required `--sandbox fence|nono` and optional `--host-profile`.
- Produces: `prepare_attempt(engine: str, config: EngineConfig) -> Attempt` and stores the configuration with the attempt.
- Produces: `AttemptSandbox` over `create_provider()`, with separate agent, verifier, and inference profiles.
- Produces: `AttemptSandbox.start()` for a model trial and `start_verifier()` for grader qualification without agent or inference startup.
- Produces: public metadata fields `provider`, `package_revision`, and `inference_profile_sha256`.
- Adds: error stage `proxy` and maps it to `sandbox_failed`.

- [ ] **Step 1: Write failing command-configuration tests**

  Prove that omitting `--sandbox` exits with a parser error. Prove acceptance of both exact provider values and rejection of `"docker"`. Prove that the host-profile path defaults to `spikes/shared/host-profile.local.json` and that `--host-profile` overrides it.

- [ ] **Step 2: Write failing attempt-sandbox tests for both providers**

  Patch only the public provider factory boundary. Prove that `AttemptSandbox` passes the configured provider to the factory. Prove separate agent, verifier, and inference profiles. Prove that preflight and proxy errors prevent agent startup. Prove that `start_verifier()` starts neither the agent nor inference.

- [ ] **Step 3: Write failing public-record tests**

  Require schema version 2 with provider values `fence` and `nono`, `package_revision`, all three profile digests, host-profile digest, platform, architecture, hardware, preflight, and cleanup. Reject version 1 records, an unknown provider, and retained `fence_package_revision`. Require no expected-check results when the grader never started. Require `sandbox_failed` for preflight, proxy, hardware, and cleanup errors.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with nono-py==0.16.0 python -m unittest tests.test_config tests.test_sandbox tests.test_attempt tests.test_async_pydantic tests.test_pydantic_engine tests.test_public_schema -v`
  Expected: FAIL because explicit configuration and provider-neutral metadata do not exist.

- [ ] **Step 5: Implement configuration and provider selection**

  Add the frozen configuration and shared parser. Pass it through `prepare_attempt()` and both engine entry points. Rename `FenceOracle` to `SandboxOracle`. Construct the provider only from engine configuration. Do not read a provider from the task or select a fallback after an error.

- [ ] **Step 6: Separate lifecycle entry points and update metadata**

  Write trusted profiles outside the agent workspace. Let `start_verifier()` do preflight and profile preparation without inference. Let `start()` add local inference for a model trial. Record the inference profile digest beside the agent and verifier digests. Preserve partial records and cleanup errors. Rename Fence-specific local variables and paths where they enter common behavior.

- [ ] **Step 7: Operate all custom and Pydantic tests**

  Operate the command from Step 4 and then the complete AgentClinic unit suite with Harbor 0.28.0 included.
  Expected: PASS with no skipped existing unit test.

- [ ] **Step 8: Commit**

  ```bash
  git add spikes/2026-12-10-agentclinic-three-engine/agentclinic spikes/2026-12-10-agentclinic-three-engine/tests
  git commit -m "feat(spike): select sandbox providers in custom and Pydantic"
  ```

### Task 8: Share Harbor Behavior and Add Both Environment Classes

**Files:**
- Create: `spikes/shared/satyrn_sandbox/harbor_environment.py`
- Create: `spikes/shared/satyrn_sandbox/harbor_paths.py`
- Create: `spikes/shared/satyrn_sandbox/harbor_agent.py`
- Create: `spikes/shared/satyrn_nono/harbor_environment.py`
- Modify: `spikes/shared/satyrn_fence/harbor_environment.py`
- Modify: `spikes/shared/satyrn_fence/harbor_agent.py`
- Modify: `spikes/shared/tests/test_harbor_environment.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_record.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_verifier.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_record.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_verifier.py`

**Interfaces:**
- Produces: a common Harbor environment that accepts a `SandboxProvider` instance during construction.
- Produces: `satyrn_fence.harbor_environment:FenceEnvironment` and `satyrn_nono.harbor_environment:NonoEnvironment` with `type()` values `fence` and `nono`.
- Retains: Harbor 0.28.0 `start()`, `stop()`, `exec()`, upload, and download signatures.
- Retains: `set_phase()`, `start_local_inference()`, and `prepare_verifier_snapshot()` on the common environment.
- Produces: `satyrn_sandbox.harbor_agent:LocalQwenPiAgent` without provider-specific lifecycle code.

- [ ] **Step 1: Write failing two-provider environment tests**

  Instantiate both thin classes with Harbor 0.28.0 configuration objects. Prove that each class loads the configured host profile, constructs its declared provider, and returns the matching environment type. Prove that the common environment owns profile selection, inference startup, snapshots, transfer, metadata, and cleanup.

- [ ] **Step 2: Extend shared Harbor rejection and permission tests**

  For both providers, prove rejection of Docker declarations, Compose files, resources, credentials, interpolation, unsafe paths, unsupported users, and public networking. Prove separate agent, verifier, and inference profiles. Prove that `/app`, `/tests`, and `/logs` mapping occurs only in structured path parameters.

- [ ] **Step 3: Write failing Harbor record tests**

  Convert equivalent Fence and Nono native trials. Require all three profile digests, combined verifier and cleanup metadata, and no Harbor configuration object or host path in the public record. Preserve distinct setup, proxy, agent, verifier, hardware, and cleanup errors.

- [ ] **Step 4: Operate the tests and observe the expected failure**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest tests.test_harbor_environment -v`
  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest tests.test_harbor_record tests.test_harbor_verifier -v`
  Expected: FAIL because the common environment and Nono selector do not exist.

- [ ] **Step 5: Move the common Harbor implementation**

  Accept the provider during construction. Keep only provider name and environment type in the thin subclasses. Move structured path mapping into `harbor_paths.py`. Reuse common inference, transfer, process, and Pi configuration interfaces. Use provider-specific metadata directories rather than the hard-coded `fence-metadata` directory.

- [ ] **Step 6: Update Harbor conversion and operate all Harbor tests**

  Discover persisted metadata by provider rather than a Fence-only directory. Combine agent and verifier records without losing cleanup or preflight errors. Operate the commands from Step 4 and the complete AgentClinic unit suite.
  Expected: PASS with no duplicated provider lifecycle.

- [ ] **Step 7: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine/agentclinic spikes/2026-12-10-agentclinic-three-engine/tests
  git commit -m "feat(spike): support both sandbox providers in Harbor"
  ```

### Task 9: Qualify Real Sandbox Behavior and Hardware

**Files:**
- Create: `spikes/shared/tests/sandbox_integration.py`
- Create: `spikes/shared/tests/test_nono_integration.py`
- Modify: `spikes/shared/tests/test_fence_integration.py`
- Create: `spikes/shared/satyrn_sandbox/qualify.py`
- Create: `spikes/shared/satyrn_sandbox/hardware.py`
- Create: `spikes/shared/build_fence.py`
- Create: `spikes/shared/patches/fence-proc-self-write.patch`
- Modify: `spikes/shared/SOURCE.json`
- Modify: `spikes/shared/satyrn_fence/profile.py`
- Modify: `spikes/shared/satyrn_fence/qualify.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/qualify.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_qualify.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/nono-qualification-linux.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/fence-cuda-qwen-linux.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/nono-cuda-qwen-linux.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/evidence/fence-qualification-linux.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/evidence/grader-qualification.json`

**Interfaces:**
- Produces: `python -m satyrn_sandbox.qualify behavior --sandbox fence|nono --host-profile <path> --output <path>`.
- Produces: `python -m satyrn_sandbox.qualify hardware --sandbox fence|nono --host-profile <path> --output <path>`.
- Produces: provider-parameterized real tests through the public factory, profile writer, and process runner.
- Produces: grader qualification through `AttemptSandbox.start_verifier()` with no agent or inference process.
- Retains: `satyrn_fence.qualify` as a thin compatibility entry point.

- [ ] **Step 1: Write failing shared behavior and grader-qualification tests**

  Move the Nono behavior matrix into shared tests. Cover outside reads and writes, hidden-grader denial, parallel-trial isolation, loopback inference, direct and proxied external-network denial, verifier network denial, verifier session denial, credential absence, symbolic-link rejection, timeout, cancellation, and cleanup. Use real child and grandchild processes. Require a positive host connection to `1.1.1.1:443` for the external-network check.

  Add `test_qualify.py`. Require `--sandbox`. Assert that both fixtures use `run_grader` through the selected provider and never call host subprocess grading. Preserve the four expected IDs and the language-only known-broken failure.

- [ ] **Step 2: Extend the Fence matrix without duplicating test logic**

  Use the same behavior mixin and expected values through each public provider adapter. Keep provider-specific setup in the two opt-in test modules. Do not copy assertions between provider suites.

- [ ] **Step 3: Observe the expected real-Nono failures**

  Operate: `cd spikes/shared && SATYRN_REAL_NONO=1 SATYRN_HOST_PROFILE=$PWD/host-profile.local.json uv run --no-project --python 3.14 --with nono-py==0.16.0 python -m unittest tests.test_nono_integration -v`
  Expected: FAIL before qualification if adapter permissions or lifecycle behavior are incomplete. Record each exact error. Do not change an expected isolation result to obtain a pass.

  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with nono-py==0.16.0 python -m unittest tests.test_qualify -v`
  Expected: FAIL because qualification still grades on the host.

- [ ] **Step 4: Implement the provider-neutral evidence entry point**

  Record provider, package revisions, host-profile digest, all profile digests, platform, architecture, behavior status, short observations, and raw-artifact hashes. Keep raw logs in temporary storage. Treat an unexpected skip as a failed qualification.

- [ ] **Step 5: Pass both Linux behavior matrices**

  From `spikes/shared`, operate:

  ```bash
  uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with nono-py==0.16.0 \
    python -m satyrn_sandbox.qualify behavior --sandbox fence \
    --host-profile host-profile.local.json \
    --output ../2026-12-10-agentclinic-three-engine/evidence/fence-qualification-linux.json
  uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with nono-py==0.16.0 \
    python -m satyrn_sandbox.qualify behavior --sandbox nono \
    --host-profile host-profile.local.json \
    --output ../2026-12-10-agentclinic-three-engine/evidence/nono-qualification-linux.json
  ```

  Expected: every behavior passes and no trial worker remains.

- [ ] **Step 6: Pass both Linux CUDA hardware gates**

  Operate the same entry point with `hardware` for each provider. Write `fence-cuda-qwen-linux.json` and `nono-cuda-qwen-linux.json`. Issue both generation requests through the agent runner and its profile, not through a host HTTP client. Require the RTX 3090, CUDA offload, two identical marker responses, blocked external access, blocked outside writes, and complete inference cleanup.

- [ ] **Step 7: Qualify the known-good and known-broken grader fixtures**

  Add required `--sandbox fence|nono` and optional `--host-profile` to `agentclinic.qualify`. Use `AttemptSandbox.start_verifier()` for each fixture. Require the known-good fixture to pass. Require the known-broken fixture to fail only `test_home_html_element_declares_english_language`. Record both provider results without host paths and without adding model comparison runs. Operate `tests.test_qualify` again before the real fixture commands.

- [ ] **Step 8: Operate the complete unit suites after real qualification**

  Operate the shared and AgentClinic discovery commands from Tasks 7 and 8 with `nono-py==0.16.0` included.
  Expected: all unit tests pass. Opt-in real tests skip only when their qualification environment variable is absent.

- [ ] **Step 9: Commit sanitized qualification evidence**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine/agentclinic/qualify.py spikes/2026-12-10-agentclinic-three-engine/evidence
  git commit -m "test(spike): qualify both sandbox providers on Linux"
  ```

### Task 10: Complete the Six-Trial Linux AgentClinic Matrix

**Files:**
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/provider-matrix-linux.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json`
- Create: sanitized per-trial records under `spikes/2026-12-10-agentclinic-three-engine/evidence/linux/`

**Interfaces:**
- Consumes: explicit engine configuration, both Harbor environment classes, and the qualified local Qwen server.
- Produces: six public records, one for each engine and provider pair.
- Produces: a manifest with commands, revisions, run count `6`, results, raw hashes, and retention.

- [ ] **Step 1: Operate custom and Pydantic Evals with both providers**

  From `spikes/2026-12-10-agentclinic-three-engine`, operate each engine once with `--sandbox fence` and once with `--sandbox nono`. Include `nono-py==0.16.0` and the engine's pinned dependencies in each `uv run` command. Use fresh workspaces and the same host profile.

  Custom command pattern:

  ```bash
  PYTHONPATH=../shared uv run --no-project --python 3.14 \
    --with jsonschema==4.25.1 --with nono-py==0.16.0 \
    python -m agentclinic.custom_engine --sandbox <provider>
  ```

  Pydantic command pattern:

  ```bash
  PYTHONPATH=../shared uv run --no-project --python 3.14 \
    --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with nono-py==0.16.0 \
    python -m agentclinic.pydantic_engine --sandbox <provider>
  ```

- [ ] **Step 2: Operate Harbor with both environment classes**

  Use Harbor 0.28.0 with `satyrn_sandbox.harbor_agent:LocalQwenPiAgent` and `AgentClinicVerifier`. Set these values for the Fence trial:

  ```bash
  PROVIDER=fence
  ENVIRONMENT=satyrn_fence.harbor_environment:FenceEnvironment
  ```

  For the Nono trial, set `PROVIDER=nono` and `ENVIRONMENT=satyrn_nono.harbor_environment:NonoEnvironment`. Then operate:

  ```bash
  PYTHONPATH=../shared uv run --no-project --python 3.14 \
    --with harbor==0.28.0 --with nono-py==0.16.0 harbor run \
    --path harbor/agentclinic \
    --env "$ENVIRONMENT" \
    --ek host_profile_path=../shared/host-profile.local.json \
    --agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent \
    --model satyrn-local/qwen3.8-27b \
    --verifier agentclinic.harbor_verifier:AgentClinicVerifier \
    --job-name "agentclinic-harbor-$PROVIDER" \
    --jobs-dir runs/harbor-jobs \
    --n-samples 1 \
    --n-concurrent 1
  ```

  Record each command in the walkthrough and manifest.

- [ ] **Step 3: Convert and validate all six public records**

  Convert both native Harbor records with `agentclinic.harbor_record`. Validate all six records against `public-record.schema.json`. Require a completed agent, completed grader, four expected-ID results, layout result, and no sandbox or cleanup error. Both `passed` and `failed` task outcomes can satisfy this rule.

- [ ] **Step 4: Preserve the evidence without performance claims**

  Record the six commands, provider, engine, revisions, profile digests, status, raw hashes, and retention in `provider-matrix-linux.json`. Do not calculate comparative performance scores. If a trial fails the mechanical rule, preserve it and stop this gate.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/2026-12-10-agentclinic-three-engine/evidence
  git commit -m "test(spike): record six-trial Linux provider matrix"
  ```

### Task 11: Migrate the Calculator Walkthrough

**Files:**
- Modify: `spikes/2026-12-09-framework-walkthrough/eval_spike/sandbox.py`
- Modify: `spikes/2026-12-09-framework-walkthrough/eval_spike/attempt.py`
- Modify: `spikes/2026-12-09-framework-walkthrough/eval_spike/custom.py`
- Modify: `spikes/2026-12-09-framework-walkthrough/eval_spike/pydantic_eval.py`
- Create: `spikes/2026-12-09-framework-walkthrough/eval_spike/harbor_verifier.py`
- Replace: `spikes/2026-12-09-framework-walkthrough/tests/test_sandbox.py`
- Modify: `spikes/2026-12-09-framework-walkthrough/harbor/`
- Create: `spikes/2026-12-09-framework-walkthrough/evidence/fence-calculator-manifest.json`

**Interfaces:**
- Consumes: the common package, the explicit provider-selection pattern from Task 7, and both Harbor integration classes.
- Produces: calculator custom, Pydantic, and Harbor trials with the retained Fence arm and local Qwen endpoint.
- Retains: the preregistered calculator run count and grading behavior.

- [ ] **Step 1: Write failing calculator adapter tests**

  Replace Docker assertions with explicit provider configuration, shared-profile, credential-absence, verifier-separation, timeout, and cleanup assertions. Keep known-good and untouched-fixture grading behavior unchanged.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Operate: `cd spikes/2026-12-09-framework-walkthrough && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest discover -s tests -v`
  Expected: FAIL because the calculator adapters still use Docker or Fence-specific imports.

- [ ] **Step 3: Migrate calculator execution and Harbor inputs**

  Reuse `AttemptSandbox` semantics through a small calculator-specific facade. Require `--sandbox fence` for the retained Fence arm. Do not copy profile, process, inference, or transfer implementations. Use the common Harbor environment and agent with a calculator-specific verifier.

- [ ] **Step 4: Qualify and operate the retained calculator trials**

  Prove that the known-good fixture passes, the untouched fixture fails, and changed tests are detected. Operate one mechanically valid trial per engine with Fence and local Qwen on Linux. Record sanitized results and raw hashes in `fence-calculator-manifest.json`.

- [ ] **Step 5: Operate the tests and commit**

  Operate the command from Step 2. Expected: PASS.

  ```bash
  git add spikes/2026-12-09-framework-walkthrough
  git commit -m "feat(spike): migrate calculator walkthrough to shared sandbox"
  ```

### Task 12: Complete the Linux Vertical Slice and Agent Substitution

**Files:**
- Create: `spikes/shared/satyrn_sandbox/agent.py`
- Create: `spikes/shared/tests/test_agent.py`
- Create: `spikes/shared/tests/test_harbor_agent.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/trajectory.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/recorded_session.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_trajectory.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_recorded_session.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/recorded-session/`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/agent-substitution.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/fence-manifest.json`
- Modify: `spikes/shared/satyrn_sandbox/harbor_agent.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/custom_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/pydantic_engine.py`
- Modify: the related AgentClinic tests

**Interfaces:**
- Produces: frozen `AgentSpec` with `name`, `version`, `model`, `reasoning`, `toolchain`, `timeout_seconds`, and `command_factory: Callable[[Path, str], tuple[str, ...]]` fields.
- Produces: `PI_AGENT` and `SUBSTITUTE_AGENT` constants. The substitute emits JSONL start and end events without a model request or workspace write.
- Produces: `prepare_attempt(engine: str, config: EngineConfig, agent: AgentSpec = PI_AGENT) -> Attempt` and `run_agent_async(attempt: Attempt) -> int`.
- Produces: `SandboxCommandAgent` with `LocalQwenPiAgent` and `DeterministicSubstituteAgent` subclasses.
- Produces: `evaluate_trajectory(trajectory_path: Path, layout: dict) -> dict` with a separate `trajectory.no_unapproved_writes` verdict.
- Produces: `convert_recorded_session(source: Path, destination: Path) -> dict` with source hash, prompt order, fixture, and provenance.
- Retains: public record schema version 2 and the preregistered substitution run count.

- [ ] **Step 1: Write failing trajectory-check tests**

  Prove that unapproved workspace writes fail only the separate trajectory verdict, an approved write passes, and a missing trajectory is an explicit error. Functional expected IDs must remain unchanged.

- [ ] **Step 2: Write failing recorded-session conversion tests**

  Use a small sanitized fixture. Prove repeatable generation, source-hash mismatch rejection, prompt-order preservation, fixture-hash preservation, and no consent or real-user claim in generated metadata.

- [ ] **Step 3: Write failing agent-substitution tests**

  Prove that `PI_AGENT` preserves the Pi command and metadata. Prove that custom and Pydantic attempts select the declared toolchain and command without changing the public schema. Prove that the substitute emits its instruction digest and workspace-available event without a model request or workspace write. Prove that both Harbor subclasses share environment execution, trace handling, timeout, and cleanup paths.

- [ ] **Step 4: Operate the tests and observe the expected failures**

  Operate: `cd spikes/shared && uv run --no-project --python 3.14 --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest tests.test_agent tests.test_harbor_agent -v`
  Operate: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest tests.test_trajectory tests.test_recorded_session tests.test_attempt tests.test_sandbox tests.test_async_pydantic -v`
  Expected: FAIL because the converter and agent-contract modules do not exist.

- [ ] **Step 5: Implement both converters and the agent contracts**

  Keep trajectory grading separate from functional grading. Preserve source provenance without secrets or raw user data. Route custom and Pydantic attempts through the selected `AgentSpec`. Add `--agent pi|deterministic-substitute` with `pi` as the agent default while retaining the required sandbox selection.

- [ ] **Step 6: Operate the adapter and converter tests**

  Operate the commands from Step 4 and the complete AgentClinic unit suite.
  Expected: PASS with no public schema change.

- [ ] **Step 7: Operate the retained AgentClinic single-trial gates**

  Use `--sandbox fence` for the retained Fence arm. Operate one mechanically valid Pi trial and one mechanically valid substitute-agent trial per engine on Linux. Use fresh workspaces and unchanged task, verifier, inference configuration, and public schemas. Record adapter work, profile parity, exit status, cleanup, trace conversion, and grader results in `agent-substitution.json`.

- [ ] **Step 8: Operate the retained exploratory and vertical-slice trials**

  Operate three Pi exploratory samples per engine after all single-trial gates pass. Preserve every result. Then operate the targeted-trajectory and converted recorded-session tasks through every engine with Fence. Do not change the approved run counts or make a model-performance claim.

- [ ] **Step 9: Validate and commit the Linux evidence**

  Validate all new records against public schema version 2. Record commands, revisions, run counts, results, raw hashes, and retention in `fence-manifest.json`. Link the substitution matrix from the manifest.

  ```bash
  git add spikes/shared/satyrn_sandbox/agent.py spikes/shared/satyrn_sandbox/harbor_agent.py spikes/shared/tests/test_agent.py spikes/shared/tests/test_harbor_agent.py spikes/2026-12-10-agentclinic-three-engine
  git commit -m "test(spike): complete Linux vertical slice and agent substitution"
  ```

### Task 13: Collect macOS Metal and Six-Trial Evidence

**Files:**
- Modify: `spikes/2026-12-11-nono-sandbox/MACOS.md`
- Create: `docs/research/2026-12-11-macos-sandbox-qualification.md`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/macos/`

**Interfaces:**
- Consumes: the same host-profile schema, provider adapters, qualification commands, and engine commands used on Linux.
- Produces: contributor-supplied macOS behavior, Metal, grader, and six-trial evidence for both providers.

- [ ] **Step 1: Update the contributor procedure**

  Document host provisioning, model digest, provider revisions, loopback configuration, raw-artifact handling, and every command. Require a clean worktree and an exact Git commit. Remove instructions that call for a separate Metal worker after the shared adapter provides that path.

- [ ] **Step 2: Collect the complete macOS behavior matrices**

  Require both real-provider behavior suites, safe-transfer checks, cancellation, parallel trials, proxy cleanup, known-good and known-broken grading, nested public-record validation, and no surviving processes. Preserve every failed result.

- [ ] **Step 3: Collect local Qwen Metal evidence for both providers**

  Require deterministic local generation with the same model digest, Metal offload, blocked external access, blocked outside writes, and complete inference cleanup. Record macOS version, hardware, runtime, provider revisions, all profile digests, and raw hashes.

- [ ] **Step 4: Collect the six-trial macOS matrix**

  Require custom, Pydantic Evals, and Harbor with each provider. Every record must satisfy the mechanical trial rule. Linux evidence cannot substitute for this matrix.

- [ ] **Step 5: Review and commit sanitized macOS evidence**

  Compare recorded hashes with the contributor's raw artifacts before retention expires. Record unresolved errors as failed gates. Do not mark this task complete with Linux evidence or a Metal-only probe.

  ```bash
  git add docs/research/2026-12-11-macos-sandbox-qualification.md spikes/2026-12-11-nono-sandbox/MACOS.md spikes/2026-12-10-agentclinic-three-engine/evidence/macos
  git commit -m "test(spike): record macOS Metal provider qualification"
  ```

### Task 14: Documentation, Full Validation, and Review

**Files:**
- Modify: `docs/specs/2026-12-10-fence-three-engine-sandbox-design.md`
- Move: `docs/plans/2026-12-10-fence-three-engine-sandbox.md` to `docs/plans/archive/2026-12-10-fence-three-engine-sandbox.md`
- Modify: `docs/research/2026-12-10-objective-eval-framework-comparison.md`
- Modify: `docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md`
- Modify: `docs/research/2026-12-09-eval-framework-walkthrough.md`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/README.md`
- Modify: `spikes/2026-12-09-framework-walkthrough/README.md`
- Modify: `spikes/2026-12-11-nono-sandbox/README.md`
- Modify: the affected evidence manifests
- Modify: `docs/plans/2026-12-11-nono-three-engine-sandbox.md` only when closing or superseding it

**Interfaces:**
- Consumes: all unit, real-sandbox, hardware, engine-matrix, and retained vertical-slice evidence.
- Produces: provider-neutral operating instructions, an archived Fence plan, updated evidence manifests, and a PR review record.
- Produces: plan closure only after every required gate passes. Otherwise, produces an active plan with named owners for open gates.

- [ ] **Step 1: Replace current Docker and provider-specific instructions**

  Document explicit `--sandbox fence` and `--sandbox nono` commands for custom and Pydantic Evals. Document both Harbor environment classes and host-profile keywords. Mark old Docker trials as superseded exploration. Do not retain Docker as an operating option.

- [ ] **Step 2: Reconcile the approved Fence records**

  Link the revised provider-selection design from the approved Fence design. Mark the old Fence plan `superseded`, add a short `## Result`, link this plan, and move it to the archive. Update every affected link.

- [ ] **Step 3: Update protocols and evidence manifests**

  Describe provider-neutral task capabilities and engine responsibilities. Record provider, package revisions, profile digests, hosts, results, raw hashes, and retention. Keep unresolved macOS or hardware gates explicit.

- [ ] **Step 4: Operate static verification**

  Operate `git diff --check`, Python compile checks, JSON parsing, nested public-record validation, generated-input parity checks, and local-link checks. Inspect current operating instructions for Docker execution paths. Historical references must remain marked as superseded.

- [ ] **Step 5: Operate every available automated suite**

  Operate the shared, AgentClinic, and calculator suites with their pinned dependencies. Operate both real-provider Linux behavior and hardware qualifications after the final code change. Expected: all applicable checks pass and no process remains.

- [ ] **Step 6: Record missing gates honestly**

  If macOS evidence is absent or any required gate fails, leave the framework decision at `no-choice`. Do not describe the cycle as accepted or complete. Record the exact remaining gate and owner. Keep this plan active.

- [ ] **Step 7: Commit the documentation and validation records**

  ```bash
  git add docs spikes/2026-12-09-framework-walkthrough spikes/2026-12-10-agentclinic-three-engine spikes/2026-12-11-nono-sandbox
  git commit -m "docs(spike): document provider-neutral sandbox qualification"
  ```

- [ ] **Step 8: Operate the PR review loop**

  Push the branch and update PR 18 with the spec, plan, evidence, and remaining gates. Keep PR 18 linked to #8 and #3 without closing the research verdict. Operate the required fresh-reviewer loop before human review and after later code changes. Record every finding and its outcome in the PR description.

- [ ] **Step 9: Close this plan only after every required gate passes**

  Resolve all review findings first. Change the status to `closed`, add a `## Result` section, move this plan to `docs/plans/archive/`, and update links. Commit that closure separately. Do not close issue #8 or write a framework-selection ADR in this cycle.

## Completion Evidence

The implementation can support the retained comparison work only after all required tasks pass. This includes both providers, the six-trial matrices, the retained Linux vertical slice, and contributor-supplied macOS evidence. A Linux-only result is an incomplete gate, not a framework recommendation.
