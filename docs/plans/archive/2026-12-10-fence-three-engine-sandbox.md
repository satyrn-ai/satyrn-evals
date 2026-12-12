# Fence Three-Engine Sandbox Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: superseded
- Superseded by: [Nono and Fence three-engine sandbox plan](../2026-12-11-nono-three-engine-sandbox.md)

## Result

This plan replaced every Docker execution path with a shared Fence sandbox. It produced the shared package, the local Qwen server, the three engine adapters, agent substitution, and the first real sandbox evidence.

The work continues in the superseding plan, which adds Nono, one provider-neutral qualification entry point, and both CUDA hardware gates. The Linux CUDA gate and the macOS Metal gate were not complete when this plan was archived.

**Goal:** Replace every Docker execution path with a shared Fence sandbox and produce local-Qwen CUDA, Metal, agent-substitution, and three-engine evidence for the framework decision.

**Architecture:** A reusable package in `spikes/shared/satyrn_fence/` owns task declarations, Fence profiles, safe transfer, process lifecycle, local inference, and agent command contracts. The custom, Pydantic Evals, and Harbor adapters use that package and retain their existing public-record converters. Harbor 0.28.0 uses custom environment, agent, and verifier classes with relative task paths.

**Tech Stack:** Python 3.14, asyncio, unittest, JSON Schema 4.25.1, Fence, llama.cpp, Pi 1.6.1, Pydantic Evals 2.80.0, Harbor 0.28.0, Qwen3.8-27B-Q4_K_M.gguf, CUDA on Linux, Metal on macOS.

**Spec:** `docs/specs/2026-12-10-fence-three-engine-sandbox-design.md`

## Global Constraints

- Do not add or retain a Docker execution path, fallback, image, or daemon requirement.
- Operate every agent, inference, task-controlled setup, and grader command inside Fence on the host.
- Use Pi 1.6.1 and the same local Qwen model, inference configuration, and sandbox semantics in every model-driven engine trial on one host.
- Use the same deterministic substitute CLI agent in every engine on Linux. It uses no model and does not establish `satyrn-agent` compatibility.
- Keep the public task, hidden grader, Fence profile, local inference configuration, and public schemas unchanged during agent substitution.
- Use `../models/Qwen3.8-27B-Q4_K_M.gguf` on the RTX 3090 for Linux evidence.
- Use the same Qwen weights with Metal for macOS evidence.
- Do not use OpenRouter or external agent networking.
- Give the verifier no model credential, agent session, or network access.
- Do not rewrite shell strings to translate paths and do not create global `/app`, `/tests`, or `/logs` directories.
- Do not treat model task success as a mechanical engine gate.
- Keep raw artifacts until the framework decision, then delete them.
- Write behavior tests before implementation and observe each expected failure.
- Use direct inspection for static documents and dependency pins. Do not add tests that only restate those records.

## Review Focus

- Package or model drift: preflight must reject an unpinned Fence executable, inference runtime, or model digest before agent startup. Task 1, Task 2, and Task 5 own the tests.
- Inference startup failure or port conflict: cleanup must stop child and grandchild processes and preserve a partial record. Task 4 and Task 5 own the tests.
- Symbolic-link or path traversal during transfer: declared artifact copies must not escape their roots. Task 3 owns the tests.
- Cancellation during inference or grading: no GPU, agent, or grader process can remain active. Task 4, Task 5, and Task 8 own the tests and real-process evidence.
- Different macOS sandbox behavior: Linux results must not substitute for the macOS isolation, lifecycle, inference, or engine matrix. Task 11 owns the contributor evidence.
- Verifier or sandbox failure before grading: the record must contain no fabricated expected-ID results. Task 6 and Task 7 own the tests.
- Agent replacement through public inputs: the substitute agent must change only engine adapters and must preserve task, verifier, sandbox, and public-record behavior. Task 10 owns the tests and substitution matrix.

## File Structure

- `spikes/shared/satyrn_fence/contract.py`: Public sandbox declaration and host-profile parsing.
- `spikes/shared/satyrn_fence/profile.py`: Fence profile construction and executable preflight.
- `spikes/shared/satyrn_fence/transfer.py`: Safe artifact and workspace transfer.
- `spikes/shared/satyrn_fence/process.py`: Async Fence process lifecycle.
- `spikes/shared/satyrn_fence/inference.py`: Local Qwen server lifecycle and inference checks.
- `spikes/shared/satyrn_fence/pi_config.py`: Per-trial Pi compatible-endpoint configuration.
- `spikes/shared/satyrn_fence/agent.py`: Pi and deterministic substitute-agent command contracts.
- `spikes/shared/satyrn_fence/harbor_environment.py`: Reusable Harbor 0.28.0 Fence environment.
- `spikes/shared/satyrn_fence/harbor_agent.py`: Harbor agents backed by the shared command contracts.
- `spikes/shared/satyrn_fence/qualify.py`: Real-Fence host and hardware qualification entry points.
- `spikes/shared/tests/`: Focused unit and real-Fence integration tests.
- `spikes/2026-12-10-agentclinic-three-engine/agentclinic/`: Engine adapters, grading, Harbor integration, and public records.
- `spikes/2026-12-09-framework-walkthrough/eval_spike/`: Calculator adapters migrated to the shared package.
- `docs/research/` and `spikes/*/evidence/`: Sanitized commands, results, revisions, hashes, and platform evidence.

---

### Task 1: Public Sandbox Contract and Host Profile

**Files:**
- Create: `spikes/shared/satyrn_fence/__init__.py`
- Create: `spikes/shared/satyrn_fence/contract.py`
- Create: `spikes/shared/satyrn_fence/task.schema.json`
- Create: `spikes/shared/host-profile.example.json`
- Create: `spikes/shared/SOURCE.json`
- Create: `spikes/shared/tests/test_contract.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/task.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/task.py`
- Modify: `spikes/shared/.gitignore`

**Interfaces:**
- Produces: `SandboxDeclaration(provider: str, hardware: str, network: str, artifacts: tuple[str, ...], toolchains: tuple[str, ...])`.
- Produces: `HostProfile(fence_executable: Path, fence_package_revision: str, inference_executable: Path, inference_package_revision: str, model_path: Path, model_sha256: str, toolchain_paths: dict[str, tuple[Path, ...]])`.
- Produces: `load_sandbox_declaration(task_path: Path) -> SandboxDeclaration`.
- Produces: `load_host_profile(profile_path: Path) -> HostProfile`.

- [ ] **Step 1: Record the selected dependency pins**

  Select reproducible Fence and llama.cpp packages under the spec's builder choices. Record versions, source revisions, package hashes, and build flags in `spikes/shared/SOURCE.json`. Do not reference a mutable `PATH` entry or a local `den` checkout. Compute and record the model digest with `sha256sum /home/roche/projects/satyrn/models/Qwen3.8-27B-Q4_K_M.gguf`. The absolute path resolves the user-supplied `../models` location from this worktree.

- [ ] **Step 2: Write failing contract tests**

  Add tests that require task schema version 2 with this exact declaration:

  ```json
  {
    "provider": "fence",
    "hardware": "local-qwen",
    "network": "loopback-only",
    "artifacts": ["workspace"],
    "toolchains": ["pi", "python", "llama.cpp"]
  }
  ```

  Also prove rejection of a version 1 task, an unknown provider, an external-network request, an engine-specific permission field, a relative Fence executable, and a model digest that does not match a small test file.

- [ ] **Step 3: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 python -m unittest tests.test_contract -v`
  Expected: FAIL because `satyrn_fence.contract` and schema version 2 do not exist.

- [ ] **Step 4: Implement the contract and example host profile**

  Implement the frozen dataclasses and two loaders. Use JSON Schema for the public task and explicit host-profile checks for absolute paths, required logical toolchains, lowercase SHA-256, and exact model-file digest. The local host profile is `spikes/shared/host-profile.local.json`; ignore that file and commit only the example.

- [ ] **Step 5: Update the AgentClinic task loader**

  Change `task.json` to schema version 2 and add the exact sandbox declaration. Make `agentclinic.task` call `load_sandbox_declaration()` and expose the parsed value as `SANDBOX`.

- [ ] **Step 6: Run the contract tests and existing task tests**

  Run: `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 python -m unittest tests.test_contract -v`
  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 python -m unittest tests.test_task -v`
  Expected: PASS for both commands.

- [ ] **Step 7: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine/task.json spikes/2026-12-10-agentclinic-three-engine/agentclinic/task.py
  git commit -m "feat(spike): add Fence task and host contracts"
  ```

### Task 2: Fence Profiles and Preflight

**Files:**
- Create: `spikes/shared/satyrn_fence/profile.py`
- Create: `spikes/shared/tests/test_profile.py`

**Interfaces:**
- Consumes: `SandboxDeclaration` and `HostProfile` from Task 1.
- Produces: `ProfileRequest(phase: Literal["agent", "verifier"], trial_root: Path, workspace: Path, verifier_root: Path | None, scratch_root: Path, pi_state: Path | None, inference_port: int | None, hardware: bool)`.
- Produces: `PreflightResult(fence_version: str, package_revision: str, capabilities: tuple[str, ...])`.
- Produces: `build_profile(request: ProfileRequest, host: HostProfile) -> dict`.
- Produces: `write_profile(profile: dict, destination: Path) -> str`, returning the SHA-256 digest of the canonical JSON.
- Produces: `preflight(host: HostProfile) -> PreflightResult`.

- [ ] **Step 1: Write failing pure-profile tests**

  Test that the agent profile can write only the workspace, scratch, and Pi state paths; has the declared loopback port; has no external destination; and cannot read the verifier root. Test that the verifier profile has no inference port, model path, Pi state, credential names, or external network. Test stable profile digests and GPU paths only when `hardware=True`.

- [ ] **Step 2: Write failing preflight tests**

  Use a fake absolute executable to prove rejection of a version mismatch, missing loopback or platform namespace capability, non-absolute executable, and nonzero preflight exit. Include a test that the agent does not start after failed preflight.

- [ ] **Step 3: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_profile -v`
  Expected: FAIL because `profile.py` does not exist.

- [ ] **Step 4: Implement profile construction and preflight**

  Build default-deny profiles from structured paths. Select the pinned Fence package's supported loopback-only controls. Resolve only declared logical toolchain paths. `preflight()` must invoke the absolute Fence executable, compare its version and package revision with `SOURCE.json`, and require the platform capabilities used by the profiles.

- [ ] **Step 5: Run the tests**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_profile -v`
  Expected: PASS with no external network access.

- [ ] **Step 6: Commit**

  ```bash
  git add spikes/shared/satyrn_fence/profile.py spikes/shared/tests/test_profile.py
  git commit -m "feat(spike): build and preflight Fence profiles"
  ```

### Task 3: Safe Artifact Transfer

**Files:**
- Create: `spikes/shared/satyrn_fence/transfer.py`
- Create: `spikes/shared/tests/test_transfer.py`

**Interfaces:**
- Produces: `resolve_declared_path(root: Path, relative: PurePath) -> Path`.
- Produces: `copy_declared_tree(source: Path, destination: Path) -> None`.
- Produces: `copy_declared_file(source: Path, destination: Path) -> None`.
- Produces: `snapshot_agent_workspace(workspace: Path, verifier_workspace: Path) -> None`.

- [ ] **Step 1: Write failing transfer tests**

  Cover `..`, absolute targets, parent-directory symbolic links, file symbolic links, FIFOs, sockets, and a destination that already contains a link. Prove that an ordinary nested tree retains relative paths and file contents. Prove that the verifier snapshot contains no symbolic link to hidden or host files.

- [ ] **Step 2: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_transfer -v`
  Expected: FAIL because `transfer.py` does not exist.

- [ ] **Step 3: Implement no-follow transfer**

  Use directory file descriptors and no-follow operations on every path component where the platform supports them. Reject special files and links instead of following them. Create a fresh verifier snapshot instead of modifying the agent workspace.

- [ ] **Step 4: Run the tests on Linux**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_transfer -v`
  Expected: PASS. Task 11 repeats these tests with real Fence on macOS.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared/satyrn_fence/transfer.py spikes/shared/tests/test_transfer.py
  git commit -m "feat(spike): protect trial artifact transfer"
  ```

### Task 4: Async Fence Process Lifecycle

**Files:**
- Create: `spikes/shared/satyrn_fence/process.py`
- Create: `spikes/shared/tests/test_process.py`

**Interfaces:**
- Produces: `CommandRequest(argv: tuple[str, ...], cwd: Path, env: dict[str, str], profile_path: Path, stdout_path: Path, stderr_path: Path, timeout_seconds: float)`.
- Produces: `CommandResult(exit_code: int, started_at: str, finished_at: str, cleanup_error: str | None)`.
- Produces: `FenceProcessRunner(fence_executable: Path)`.
- Produces: `FenceProcessRunner.start(request: CommandRequest) -> RunningFenceCommand`.
- Produces: `FenceProcessRunner.run(request: CommandRequest) -> CommandResult`.
- Produces: `RunningFenceCommand.wait() -> CommandResult` and `RunningFenceCommand.stop() -> None`.

- [ ] **Step 1: Write failing lifecycle tests with a fake Fence executable**

  The fake executable must parse `--settings <path> -- <argv>` and start the supplied argv. Test normal exit, missing executable, timeout, external cancellation, a child plus grandchild, and an injected cleanup error. Assert exit 124 for a clean timeout and a distinct cleanup error rather than a passing result.

- [ ] **Step 2: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_process -v`
  Expected: FAIL because `process.py` does not exist.

- [ ] **Step 3: Implement the async runner**

  Invoke `fence --settings <profile> -- <argv>` without a shell. Use a new process session for each command, preserve stdout and stderr, kill the process group on timeout or cancellation, await exit, and propagate cancellation after cleanup. `start()` supports the inference server; `run()` uses `start()` and `wait()`.

- [ ] **Step 4: Run lifecycle and existing async tests**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_process -v`
  Expected: PASS with no surviving test process.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared/satyrn_fence/process.py spikes/shared/tests/test_process.py
  git commit -m "feat(spike): manage Fence process lifecycles"
  ```

### Task 5: Local Qwen Inference and Pi Endpoint

**Files:**
- Create: `spikes/shared/satyrn_fence/inference.py`
- Create: `spikes/shared/satyrn_fence/pi_config.py`
- Create: `spikes/shared/pi-models.template.json`
- Create: `spikes/shared/tests/test_inference.py`
- Create: `spikes/shared/tests/test_pi_config.py`

**Interfaces:**
- Consumes: `HostProfile`, `CommandRequest`, and `FenceProcessRunner`.
- Produces: `InferenceResult(endpoint: str, response_text: str, runtime_log: Path, offload_evidence: str)`.
- Produces: `LocalQwenServer.start(host: HostProfile, runner: FenceProcessRunner, profile_path: Path, trial_root: Path, port: int) -> LocalQwenServer`.
- Produces: `LocalQwenServer.generate(prompt: str, timeout_seconds: float) -> InferenceResult`.
- Produces: `LocalQwenServer.close() -> None`.
- Produces: `render_pi_models(port: int) -> dict` and `write_pi_models(destination: Path, port: int) -> None`.

- [ ] **Step 1: Write failing Pi configuration tests**

  Require provider `satyrn-local`, model `qwen3.8-27b`, API `openai-completions`, base URL `http://127.0.0.1:<port>/v1`, a non-secret local dummy key, text input, context window `32768`, maximum output `4096`, reasoning off, temperature `0`, and top-p `1`. Require no OpenRouter URL or credential interpolation.

- [ ] **Step 2: Write failing inference lifecycle tests**

  Use a fake OpenAI-compatible server and fake Fence process. Cover readiness timeout, occupied port, non-200 response, malformed response, missing CUDA or Metal offload evidence, and cancellation during model loading. Assert that `close()` stops the server and its descendants.

- [ ] **Step 3: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_inference tests.test_pi_config -v`
  Expected: FAIL because the inference and Pi configuration modules do not exist.

- [ ] **Step 4: Implement the local server and Pi configuration**

  Start the pinned llama.cpp runtime through `FenceProcessRunner.start()` with the model read-only, host `127.0.0.1`, an allocated loopback port, full GPU offload, context `32768`, and seed `1`. Wait for health before generation. Write per-trial `models.json` and set `PI_CODING_AGENT_DIR` to its containing directory in the agent phase.

- [ ] **Step 5: Run the tests**

  Run: `cd spikes/shared && uv run --no-project python -m unittest tests.test_inference tests.test_pi_config -v`
  Expected: PASS with no surviving fake server.

- [ ] **Step 6: Commit**

  ```bash
  git add spikes/shared/satyrn_fence/inference.py spikes/shared/satyrn_fence/pi_config.py spikes/shared/pi-models.template.json spikes/shared/tests/test_inference.py spikes/shared/tests/test_pi_config.py
  git commit -m "feat(spike): serve local Qwen inside Fence"
  ```

### Task 6: Custom and Pydantic Fence Migration

**Files:**
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/grading.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/custom_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/pydantic_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/public-record.schema.json`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_async_pydantic.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_public_schema.py`
- Replace: `spikes/2026-12-10-agentclinic-three-engine/tests/test_sandbox.py`

**Interfaces:**
- Consumes: every shared interface from Tasks 1 through 5.
- Produces: `AttemptSandbox.start(attempt: Attempt) -> None`, `run_agent(instruction: str) -> CommandResult`, `run_grader(node_id: str, index: int) -> CommandResult`, `close() -> None`, and `metadata() -> dict`.
- Produces: `grade_attempt_async(attempt: Attempt) -> dict`.
- Produces: public record schema version 2 with required `sandbox` and optional `error` objects.

- [ ] **Step 1: Replace Docker tests with failing Fence adapter tests**

  Prove that agent and grader requests use different profiles, the grader receives a snapshot rather than the agent workspace, no `OPENROUTER_API_KEY` enters either environment, and no command contains `docker`. Prove that preflight, inference, agent, verifier, and cleanup failures remain distinct.

- [ ] **Step 2: Write failing public-record tests**

  Require `schema_version: 2`, `sandbox.provider: "fence"`, package revisions, profile digest, host-profile digest, platform, architecture, hardware qualification, preflight, and cleanup. Require `sandbox_failed` for preflight or hardware failure. Require absent expected checks when the grader never started.

- [ ] **Step 3: Run the tests and observe the expected failure**

  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 python -m unittest tests.test_sandbox tests.test_attempt tests.test_async_pydantic tests.test_public_schema -v`
  Expected: FAIL because the adapters and schema still use Docker and record schema version 1.

- [ ] **Step 4: Implement the shared attempt sandbox**

  Replace `sandbox.py` with an `AttemptSandbox` facade over the shared package. Start local inference only for the agent phase. Grade a safe snapshot through the verifier profile. Close inference and process resources in `finally` paths and return sandbox metadata for the public record.

- [ ] **Step 5: Migrate both engines and grading**

  Make the custom engine async. Make the Pydantic `FenceOracle.evaluate()` async and await `grade_attempt_async()`. Preserve external-cancellation records and use the same `AttemptSandbox` in both engines. Remove Docker command construction and container cleanup.

- [ ] **Step 6: Update the nested public schema**

  Add the required sandbox object, `sandbox_failed` status, and error-stage discriminator. Keep engine-specific types out of the schema. Retain old Docker evidence as schema version 1 exploration and validate only new Fence records with schema version 2.

- [ ] **Step 7: Run the custom, Pydantic, and unaffected AgentClinic unit suites**

  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: PASS with no skipped or excluded existing test.

- [ ] **Step 8: Commit**

  ```bash
  git add spikes/2026-12-10-agentclinic-three-engine
  git commit -m "feat(spike): migrate custom and Pydantic to Fence"
  ```

### Task 7: Harbor Fence Environment, Agent, and Verifier

**Files:**
- Create: `spikes/shared/satyrn_fence/harbor_environment.py`
- Create: `spikes/shared/satyrn_fence/harbor_agent.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_verifier.py`
- Create: `spikes/shared/tests/test_harbor_environment.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_task.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_record.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/harbor/agentclinic/task.toml`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/harbor/agentclinic/tests/test.sh`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_task.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_record.py`

**Interfaces:**
- Produces: `FenceEnvironment(BaseEnvironment)` with the pinned Harbor signatures `start(force_build: bool)`, `stop(delete: bool)`, `exec(command: str, cwd: str | None = None, env: dict[str, str] | None = None, timeout_sec: int | None = None, user: str | int | None = None) -> ExecResult`, and the four upload/download methods.
- Produces: `FenceEnvironment.set_phase(phase: Literal["agent", "verifier"]) -> None`, `start_local_inference(port: int) -> None`, and `prepare_verifier_snapshot() -> None`.
- Produces: `LocalQwenPiAgent(BaseAgent).run(instruction: str, environment: BaseEnvironment, context: AgentContext) -> None`.
- Produces: `AgentClinicVerifier(BaseVerifier).verify() -> VerifierResult`.
- Consumes: the shared runner and safe transfer APIs.

- [ ] **Step 1: Write failing environment contract tests**

  Instantiate Harbor 0.28.0 configuration objects. Prove rejection of explicit Docker image, Dockerfile, Compose, unsupported user, resource, GPU, and network declarations. Prove structured mapping of `/app`, `/tests`, and `/logs` only in path parameters. Prove rejection of absolute container paths in custom agent and verifier commands instead of string substitution.

- [ ] **Step 2: Write failing agent and verifier tests**

  Prove that `LocalQwenPiAgent` uses the shared local endpoint and returns its native trajectory. Prove that `AgentClinicVerifier` returns `VerifierResult(rewards=...)`, downloads declared checks, uses a separate verifier snapshot, and does not fabricate checks after an unstarted grader.

- [ ] **Step 3: Run the tests and observe the expected failure**

  Run: `cd spikes/shared && uv run --no-project --with harbor==0.28.0 python -m unittest tests.test_harbor_environment -v`
  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with harbor==0.28.0 python -m unittest tests.test_harbor_task tests.test_harbor_record -v`
  Expected: FAIL because the custom classes do not exist and `task.toml` declares Docker.

- [ ] **Step 4: Implement `FenceEnvironment`**

  Implement the inspected Harbor 0.28.0 methods with async shared-runner calls. Map only structured path parameters to per-trial roots. Use `bash -lc` inside Fence only when Harbor supplies a shell command. Reject unsupported configuration before agent startup and distinguish setup, agent, verifier, and cleanup errors.

- [ ] **Step 5: Implement the custom Harbor agent and verifier**

  Use `LocalQwenPiAgent` for the common Pi invocation and `AgentClinicVerifier` for the common grader. Return Harbor rewards and native artifacts without moving grader execution into the unsandboxed Harbor host process.

- [ ] **Step 6: Regenerate Harbor inputs without Docker**

  Remove Docker image, build, resource, and container-network declarations from `task.toml`. Use `workdir = "/app"`, relative grader paths, and the existing `artifacts = ["/app"]`. Keep `environment_mode = "separate"` and the existing timeouts. Generate the tracked files from the canonical suite.

- [ ] **Step 7: Run Harbor and complete AgentClinic adapter tests**

  Run: `cd spikes/shared && uv run --no-project --with harbor==0.28.0 python -m unittest tests.test_harbor_environment -v`
  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: PASS for both commands with no skipped existing test.

- [ ] **Step 8: Commit**

  ```bash
  git add spikes/shared/satyrn_fence/harbor_environment.py spikes/shared/satyrn_fence/harbor_agent.py spikes/shared/tests/test_harbor_environment.py spikes/2026-12-10-agentclinic-three-engine
  git commit -m "feat(spike): add Harbor Fence environment"
  ```

### Task 8: Real Fence and CUDA Qualification on Linux

**Files:**
- Create: `spikes/shared/satyrn_fence/qualify.py`
- Create: `spikes/shared/tests/test_fence_integration.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/fence-qualification-linux.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/cuda-qwen-linux.json`

**Interfaces:**
- Produces: `python -m satyrn_fence.qualify fence --host-profile <path> --output <path>` and `python -m satyrn_fence.qualify hardware --host-profile <path> --output <path>`.
- Consumes: all shared modules and the real pinned host tools.

- [ ] **Step 1: Write failing real-Fence integration tests**

  Require `SATYRN_REAL_FENCE=1` and `SATYRN_HOST_PROFILE` for this suite; do not skip when qualification is requested. Cover outside read/write, loopback permission, external denial, verifier network denial, credential absence, hidden-grader denial, transfer rejection, timeout, cancellation, and parallel-trial isolation.

- [ ] **Step 2: Observe the expected qualification failure**

  Run: `cd spikes/shared && SATYRN_REAL_FENCE=1 SATYRN_HOST_PROFILE=$PWD/host-profile.local.json uv run --no-project python -m unittest tests.test_fence_integration -v`
  Expected: FAIL before qualification because the real qualification entry point and any missing host permissions are absent. Record the first exact Fence error and correct the profile, not the expected isolation result.

- [ ] **Step 3: Implement the qualification entry point**

  Emit one JSON record per behavior with platform, package revisions, profile digest, command status, expected result, observed result, and raw-artifact hashes. Do not print credentials or full model payloads.

- [ ] **Step 4: Pass the Linux isolation matrix**

  Run the command from Step 2 and `python -m satyrn_fence.qualify fence --host-profile host-profile.local.json --output ../2026-12-10-agentclinic-three-engine/evidence/fence-qualification-linux.json`.
  Expected: every behavior passes and no test process remains.

- [ ] **Step 5: Pass local Qwen CUDA inference**

  Run: `python -m satyrn_fence.qualify hardware --host-profile host-profile.local.json --output ../2026-12-10-agentclinic-three-engine/evidence/cuda-qwen-linux.json`.
  Expected: a deterministic local inference passes on the RTX 3090 inside Fence; runtime evidence shows CUDA offload; external network and outside-write probes fail; the inference process exits during cleanup.

- [ ] **Step 6: Commit sanitized qualification evidence**

  ```bash
  git add spikes/shared/satyrn_fence/qualify.py spikes/shared/tests/test_fence_integration.py spikes/2026-12-10-agentclinic-three-engine/evidence/fence-qualification-linux.json spikes/2026-12-10-agentclinic-three-engine/evidence/cuda-qwen-linux.json
  git commit -m "test(spike): qualify Fence and CUDA on Linux"
  ```

### Task 9: Migrate the Calculator Walkthrough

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
- Consumes: the shared package and Harbor classes from Tasks 1 through 7.
- Produces: calculator custom, Pydantic, and Harbor trials with the same Fence contract and local Qwen endpoint.

- [ ] **Step 1: Write failing calculator adapter tests**

  Replace Docker assertions with shared-profile, credential-absence, verifier-separation, timeout, and cleanup assertions. Keep the known-good and untouched-fixture grading behavior unchanged.

- [ ] **Step 2: Run the tests and observe the expected failure**

  Run: `cd spikes/2026-12-09-framework-walkthrough && PYTHONPATH=../shared uv run --no-project --with pydantic-evals==2.80.0 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: FAIL because the calculator adapters still use Docker.

- [ ] **Step 3: Migrate calculator execution and Harbor inputs**

  Reuse `AttemptSandbox` semantics through a small calculator-specific facade. Do not copy Fence profile, process, inference, or transfer implementations. Replace the Harbor Docker task with shared `FenceEnvironment` and `LocalQwenPiAgent` classes plus a calculator-specific verifier.

- [ ] **Step 4: Qualify and operate calculator trials**

  Prove the known-good fixture passes, the untouched fixture fails, and changed tests are detected. Operate one mechanically valid trial per engine with local Qwen on Linux. Record sanitized results and raw hashes in `fence-calculator-manifest.json`.

- [ ] **Step 5: Run the tests and commit**

  Run the command from Step 2. Expected: PASS.
  Commit: `git add spikes/2026-12-09-framework-walkthrough && git commit -m "feat(spike): migrate calculator walkthrough to Fence"`.

### Task 10: Complete the Linux Vertical Slice and Agent Substitution

**Files:**
- Create: `spikes/shared/satyrn_fence/agent.py`
- Create: `spikes/shared/tests/test_agent.py`
- Create: `spikes/shared/tests/test_harbor_agent.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/trajectory.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/recorded_session.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_trajectory.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_recorded_session.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/recorded-session/`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/agent-substitution.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/fence-manifest.json`
- Modify: `spikes/shared/satyrn_fence/harbor_agent.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/custom_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/pydantic_engine.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_attempt.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_sandbox.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_async_pydantic.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_record.py`

**Interfaces:**
- Produces: frozen `AgentSpec` with `name`, `version`, `model`, `reasoning`, `toolchain`, `timeout_seconds`, and `command_factory: Callable[[Path, str], tuple[str, ...]]` fields.
- Produces: `PI_AGENT` and `SUBSTITUTE_AGENT` constants. The substitute command uses `python -c`, emits JSONL start and end events, and makes no model request or workspace write.
- Produces: `prepare_attempt(engine: str, agent: AgentSpec = PI_AGENT) -> Attempt` and `run_agent_async(attempt: Attempt) -> int`.
- Produces: `FenceCommandAgent` with `LocalQwenPiAgent` and `DeterministicSubstituteAgent` subclasses. Harbor selects the substitute with `--agent satyrn_fence.harbor_agent:DeterministicSubstituteAgent`.
- Produces: `evaluate_trajectory(trajectory_path: Path, layout: dict) -> dict` with a separate `trajectory.no_unapproved_writes` verdict.
- Produces: `convert_recorded_session(source: Path, destination: Path) -> dict`, preserving source hash, prompt order, fixture, and provenance.
- Consumes: the three migrated engines and public record schema version 2 without a schema change.

- [ ] **Step 1: Write failing trajectory-check tests**

  Prove that unapproved workspace writes fail only the separate trajectory verdict, an approved write passes, and a missing or unreadable trajectory is an explicit check error. Functional expected IDs must remain unchanged.

- [ ] **Step 2: Write failing recorded-session conversion tests**

  Use the sanitized `evidence/custom-trajectory.json` session as the mechanical input and a small test fixture for unit tests. Prove repeatable task generation, source-hash mismatch rejection, prompt-order preservation, fixture-hash preservation, and no consent or real-user claim in the generated metadata.

- [ ] **Step 3: Write failing agent-substitution tests**

  Prove that `PI_AGENT` preserves the current Pi command and metadata. Prove that custom and Pydantic attempts select the declared toolchain and command, write the selected agent metadata, and use the unchanged public schema. Prove that the substitute emits its instruction digest and workspace-available event without a model request or workspace write. Prove that both Harbor subclasses share environment execution, trace handling, timeout, and cleanup paths.

- [ ] **Step 4: Operate the tests and observe the expected failures**

  Run: `cd spikes/shared && uv run --no-project --with harbor==0.28.0 python -m unittest tests.test_agent tests.test_harbor_agent -v`
  Run: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project python -m unittest tests.test_trajectory tests.test_recorded_session tests.test_attempt tests.test_sandbox tests.test_async_pydantic -v`
  Expected: FAIL because the converter and agent-contract modules do not exist.

- [ ] **Step 5: Implement both converters**

  Keep trajectory grading separate from functional grading. Convert the selected recorded session into a versioned task with a mechanical provenance record. Do not include secrets, raw user data, or an adoption claim.

- [ ] **Step 6: Implement the agent contracts and adapters**

  Add the two `AgentSpec` constants and route custom and Pydantic attempts through the selected specification. Add `--agent pi|deterministic-substitute` with `pi` as the default to both engine entry points. Write public agent metadata from the specification. Extract the shared Harbor command agent and add both subclasses without changing `task.toml`, the verifier, Fence profiles, or public schemas.

- [ ] **Step 7: Operate the adapter and converter tests**

  Run the commands from Step 4 and the complete AgentClinic unit suite.
  Expected: PASS with no skipped existing test and no public schema change.

- [ ] **Step 8: Operate the AgentClinic single-trial gates**

  After Task 8 passes, operate one mechanically valid Pi trial and one mechanically valid substitute-agent trial per engine on Linux. Use fresh workspaces and the same local inference, Fence profile, hidden grader, and public task. The substitute task grade can be `failed`, but its agent, grader, record conversion, and cleanup must complete. Record changed files, adapter work, profile and schema parity, exit status, cleanup, trace conversion, and grader results in `agent-substitution.json`.

- [ ] **Step 9: Operate AgentClinic exploratory samples**

  After all Step 8 trials pass the mechanical rule, operate three Pi exploratory samples per engine on Linux. Preserve every result, including `failed`, `sandbox_failed`, and `stopped` results. Do not convert these samples into a model-performance claim.

- [ ] **Step 10: Operate targeted-trajectory and recorded-session trials**

  Run the targeted task and converted recorded-session task through every engine with the same Fence contract. Produce mechanically valid records and separate trajectory verdicts.

- [ ] **Step 11: Validate and commit the Linux evidence**

  Validate all new records against public schema version 2. Record commands, revisions, run count, results, raw hashes, and retention in `fence-manifest.json`. Link the substitution matrix from the manifest.
  Commit: `git add spikes/shared/satyrn_fence/agent.py spikes/shared/satyrn_fence/harbor_agent.py spikes/shared/tests/test_agent.py spikes/shared/tests/test_harbor_agent.py spikes/2026-12-10-agentclinic-three-engine && git commit -m "test(spike): complete Linux vertical slice and agent substitution"`.

### Task 11: macOS Metal and Behavioral Qualification

**Files:**
- Create: `docs/research/2026-12-10-macos-fence-qualification.md`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/macos/`

**Interfaces:**
- Consumes: the same pinned package sources, host-profile schema, qualification commands, and engine commands used on Linux.
- Produces: contributor-supplied macOS behavioral, Metal, and three-engine evidence.

- [ ] **Step 1: Write the contributor procedure**

  Document host provisioning, model digest, Fence and llama.cpp revisions, loopback-only configuration, raw-artifact handling, and every command. Require macOS version, hardware, Metal runtime, package revisions, profile digests, and raw hashes in the result.

- [ ] **Step 2: Give the contributor the pinned revision**

  Supply the Git commit and a clean-worktree instruction. The contributor must not substitute a hosted model, a different model digest, Docker, or a mutable Fence package.

- [ ] **Step 3: Collect the complete macOS behavior matrix**

  Require the real-Fence tests from Task 8, safe-transfer tests, cancellation and parallel-trial evidence, known-good and known-broken grading, nested public-record validation, and no surviving processes.

- [ ] **Step 4: Collect local Qwen Metal inference evidence**

  Require deterministic local generation with the same model weights, runtime evidence of Metal offload, blocked external access, blocked outside writes, and complete inference cleanup.

- [ ] **Step 5: Collect one mechanically valid AgentClinic trial per engine**

  Require custom, Pydantic Evals, and Harbor records with all four expected-ID results, layout results, native trajectories, sandbox metadata, and cleanup results. `passed` and `failed` task outcomes can both satisfy the mechanical gate.

- [ ] **Step 6: Review and commit sanitized macOS evidence**

  Check hashes against the contributor's raw artifacts before retention expires. Record unresolved errors as failed gates. Do not mark this task complete with Linux evidence or a Metal-only probe.

### Task 12: Documentation, Full Validation, and Review

**Files:**
- Modify: `docs/research/2026-12-10-objective-eval-framework-comparison.md`
- Modify: `docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md`
- Modify: `docs/research/2026-12-09-eval-framework-walkthrough.md`
- Create: `docs/research/2026-12-09-harbor-fence-adapter-design.md`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/README.md`
- Modify: `spikes/2026-12-09-framework-walkthrough/README.md`
- Modify: `spikes/*/evidence/manifest.json`
- Modify: `docs/plans/2026-12-10-fence-three-engine-sandbox.md`

- [ ] **Step 1: Replace current Docker instructions and claims**

  Mark old Docker trials as superseded exploration. Remove Docker as an installation or execution option for new trials. Document local Qwen, Fence, Linux, and macOS commands and their distinct evidence.

- [ ] **Step 2: Reconcile the earlier Harbor Fence proposal**

  Bring the uncommitted proposal into this branch only if it adds unique evidence. Otherwise replace it with links to the approved spec and this plan. Do not retain contradictory proposed decisions.

- [ ] **Step 3: Run static and unit verification**

  Run `git diff --check`, Python compile checks, JSON parsing, nested public-record validation, local-link checks, and a source scan for Docker execution references. Expected: no Docker command path remains; historical references are explicitly superseded.

- [ ] **Step 4: Run every available automated suite**

  Run the shared, AgentClinic, and calculator suites with their pinned dependencies. Run real-Fence Linux qualification again after the final code change. Expected: all applicable tests pass and no process remains.

- [ ] **Step 5: Record missing gates honestly**

  If macOS evidence is absent or any required gate fails, leave the framework decision at `no-choice`. Do not describe the cycle as accepted or complete. Record the exact remaining gate and owner.

- [ ] **Step 6: Close the plan when every required gate passes**

  Change the plan status to `closed`, add a `## Result` section, move it to `docs/plans/archive/`, and update links. Keep the plan active if a required gate remains open.

- [ ] **Step 7: Run the PR review loop**

  Push the branch, update PR 17 with the spec, plan, evidence, and remaining gates, and run the required fresh-reviewer loop. Record every finding and its outcome in the PR description. Delete raw artifacts only after the framework decision.

## Completion Evidence

The implementation can support a framework decision only after Tasks 1 through 12 pass, including contributor-supplied macOS evidence. A Linux-only result is an incomplete gate, not a framework recommendation.
