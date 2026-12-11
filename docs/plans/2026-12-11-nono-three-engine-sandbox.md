# Shared Nono and Fence Sandboxes Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: active

**Goal:** Add a shared Nono adapter and let each AgentClinic engine select Fence or Nono through explicit engine configuration.

**Architecture:** A provider-neutral `satyrn_sandbox` package owns command, profile, inference, transfer, and Harbor behavior. Provider packages implement preflight, profile construction, and process execution. AgentClinic passes an explicit provider through custom, Pydantic Evals, and Harbor configuration.

**Tech Stack:** Python 3.14, asyncio, `nono-py==0.16.0`, Fence 0.1.68, Harbor 0.28.0, Pydantic Evals 2.80.0, JSON Schema, unittest, uv.

**Spec:** [Nono and Fence sandboxes for the three-engine comparison](../specs/2026-12-11-nono-three-engine-sandbox-design.md)

## Global Constraints

- Require explicit `fence` or `nono` selection. Do not add a provider default or fallback.
- Keep task and public record schema version 2 because the revised contract has not merged.
- Use host profile schema version 2 with a `providers` object.
- Use separate `agent`, `verifier`, and `inference` profiles. Only inference receives GPU and inference-specific host grants.
- Use Pi 1.6.1 and the pinned local Qwen model. Do not use OpenRouter for new trials.
- Use `nono-py==0.16.0` through the Python SDK. Do not require the Nono CLI or `nono_py.limited.run`.
- Use `seccomp` enforcement on Linux and default enforcement on macOS.
- Do not add Docker or unsandboxed execution paths.
- Keep raw trial artifacts outside Git. Store sanitized records and hashes only.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for project documentation.
- Use only models permitted by `docs/adr/0001-use-open-weight-models.md` for development and review.

## Review Focus

- Missing or unknown provider configuration must stop before agent startup. Task 1 and Task 4 contain rejection tests.
- An agent must not change a trusted profile or inherit inference-only grants. Task 2 and Task 6 contain permission and real isolation tests.
- Cancellation during proxy or inference startup must not leave a proxy, worker, child, or grandchild. Task 3 and Task 7 contain real process tests.
- A long-running command must stream logs and preserve its exit code. Task 3 contains a real launcher test, and Task 7 contains an inference offload check.
- Parallel trials must not share a profile, proxy, workspace, or writable state. Task 6 and Task 7 contain parallel-trial tests.

---

### Task 1: Provider-Neutral Contract and Fence Adapter

**Files:**
- Create: `spikes/shared/satyrn_sandbox/{__init__,contract,provider,process,profile,transfer,pi_config}.py`
- Create: `spikes/shared/satyrn_sandbox/task.schema.json`
- Create: `spikes/shared/satyrn_fence/provider.py`
- Create: `spikes/shared/tests/test_provider.py`
- Modify: `spikes/shared/satyrn_fence/{contract,process,profile,transfer,pi_config}.py`
- Modify: `spikes/shared/tests/test_contract.py`
- Modify: `spikes/shared/host-profile.example.json`
- Modify: AgentClinic imports that consume the moved common modules

**Interfaces:**
- Produces `ProviderHost(executable: Path | None, package_revision: str)` and `HostProfile.providers: dict[str, ProviderHost]`.
- Retains Fence compatibility properties on `HostProfile` until Task 4 migrates engine metadata.
- Produces `SandboxDeclaration(hardware, network, artifacts, toolchains)` without `provider`.
- Produces common `CommandRequest`, `CommandResult`, `ProfileRequest`, and `PreflightResult` types. `ProfileRequest.phase` accepts `agent`, `verifier`, or `inference`.
- Produces `get_sandbox_provider(name: str, host: HostProfile) -> SandboxProvider`.
- Produces `SandboxProvider.preflight()`, `.write_profile(request, destination)`, `.create_runner()`, and `.package_revision()`.

- [ ] **Step 1: Create the feature-cycle record**

  Create a GitHub issue for shared Nono integration and provider selection. Link issue #8, the approved spec, and PR 18. Update PR 18 with `Closes #N` for the new issue and a link to this spec.

- [ ] **Step 2: Write failing contract and factory tests**

  Add tests for a version 2 host profile with both providers, a missing selected provider, an unknown provider, and a version 1 host-profile error. Remove `provider` from the task fixture and require rejection when it remains. Require `get_sandbox_provider("fence", host)` to return the Fence adapter.

- [ ] **Step 3: Operate the tests and observe the expected failure**

  Command: `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 python -m unittest tests.test_contract tests.test_provider -v`
  Expected: FAIL because `satyrn_sandbox` and the Fence provider factory do not exist.

- [ ] **Step 4: Implement the common contract and migrate Fence**

  Move common types and helpers into `satyrn_sandbox`. Keep thin Fence aliases and Fence host-profile compatibility properties for existing engines. Implement the Fence provider with the existing profile builder, preflight, and process runner. Update the example host profile and AgentClinic imports without adding Nono behavior.

- [ ] **Step 5: Operate focused and regression tests**

  Operate the Step 3 command, then:
  `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 --with harbor==0.28.0 python -m unittest discover -s tests -v`
  Expected: PASS, with only the existing opt-in Fence tests skipped.

- [ ] **Step 6: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine docs/specs/2026-12-11-nono-three-engine-sandbox-design.md
  git commit -m "refactor(spike): add provider-neutral sandbox contract"
  ```

### Task 2: Nono Provider and Permission Profiles

**Files:**
- Create: `spikes/shared/satyrn_nono/{__init__,provider,profile}.py`
- Create: `spikes/shared/tests/test_nono_provider.py`
- Create: `spikes/shared/tests/test_nono_profile.py`
- Modify: `spikes/shared/satyrn_sandbox/provider.py`

**Interfaces:**
- Consumes common `HostProfile`, `ProfileRequest`, and provider factory from Task 1.
- Produces `NonoProvider` with the common provider interface.
- Produces a versioned Nono JSON profile with file grants, network mode, loopback ports, and hardware grants.
- Produces `capabilities_from_profile(path: Path, proxy: ProxyHandle | None = None) -> CapabilitySet` for the process runner. The worker passes its active proxy for agent profiles.

- [ ] **Step 1: Write failing Nono provider and profile tests**

  Require `nono-py==0.16.0` through `importlib.metadata`. Require a revision-mismatch error and correct factory selection. Assert that agent profiles lack GPU and `/proc` grants, inference profiles contain the qualified Linux grants, and verifier profiles use `block_network`. Assert that agent proxy environment clears both `NO_PROXY` variants.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 --with nono-py==0.16.0 python -m unittest tests.test_nono_provider tests.test_nono_profile -v`
  Expected: FAIL because `satyrn_nono` does not exist.

- [ ] **Step 3: Implement the Nono provider and profile builder**

  Write trusted JSON profiles outside the workspace. Reconstruct `CapabilitySet` values from those profiles. Use `proxy_only` for agents, `block_network` for verifiers, and `block_network` plus a loopback-port grant for inference. Include the model, toolchain, CUDA, Metal, and platform grants established by the approved design.

- [ ] **Step 4: Operate focused and shared regression tests**

  Operate the Step 2 command, then the shared discovery command from Task 1 with `--with nono-py==0.16.0` added.
  Expected: PASS.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared/satyrn_nono spikes/shared/satyrn_sandbox/provider.py spikes/shared/tests
  git commit -m "feat(spike): add Nono profiles and preflight"
  ```

### Task 3: Nono Streaming Launcher and Process Lifecycle

**Files:**
- Create: `spikes/shared/satyrn_nono/{launcher,worker,process}.py`
- Create: `spikes/shared/tests/test_nono_process.py`
- Create: `spikes/shared/tests/test_nono_lifecycle.py`

**Interfaces:**
- Consumes Nono profiles and common command types from Tasks 1 and 2.
- Produces `NonoProcessRunner` and `RunningNonoCommand` with the common `start`, `run`, `wait`, and `stop` behavior.
- Produces a worker invocation that accepts one structured request file and writes a sanitized result file.
- Produces a launcher that accepts structured command arguments and writes live stdout and stderr files.

- [ ] **Step 1: Write failing launcher and runner tests**

  Require errors for empty arguments and nonpositive timeouts. Start a real child through the launcher, require log text before child exit, and require the child exit code. Add a test for proxy environment construction without external network access. Add opt-in lifecycle tests for internal timeout, external cancellation, and child plus grandchild cleanup.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/shared && uv run --no-project --with nono-py==0.16.0 python -m unittest tests.test_nono_process tests.test_nono_lifecycle -v`
  Expected: FAIL because the Nono launcher, worker, and runner do not exist.

- [ ] **Step 3: Implement the launcher, worker, and runner**

  Start each worker with `asyncio.create_subprocess_exec(..., start_new_session=True)`. Let the worker own the Nono proxy and call `sandboxed_exec`. Let the launcher start the requested command without a shell and stream output to trial files. Discover descendant process groups with `/proc` on Linux and `ps` on macOS. Stop descendants and the worker on cancellation. Shut down proxies on every exit path.

- [ ] **Step 4: Operate unit and real lifecycle tests**

  Operate the Step 2 command. Then operate:
  `cd spikes/shared && SATYRN_REAL_NONO=1 uv run --no-project --with nono-py==0.16.0 python -m unittest tests.test_nono_lifecycle -v`
  Expected: PASS, exit 124 on internal timeout, propagated cancellation, and no remaining descendants.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared/satyrn_nono spikes/shared/tests/test_nono_process.py spikes/shared/tests/test_nono_lifecycle.py
  git commit -m "feat(spike): add Nono process lifecycle"
  ```

### Task 4: Shared Inference and Python Engine Selection

**Files:**
- Create: `spikes/shared/satyrn_sandbox/inference.py`
- Modify: `spikes/shared/satyrn_fence/inference.py` into a compatibility alias
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/config.py`
- Modify: `agentclinic/{attempt,sandbox,custom_engine,pydantic_engine}.py`
- Modify: `agentclinic/public-record.schema.json`
- Create: `tests/test_engine_config.py`
- Modify: `tests/{schema_helpers,test_attempt,test_sandbox,test_public_schema,test_pydantic_engine}.py`
- Modify: shared inference and Fence profile tests

**Interfaces:**
- Produces `EngineConfig(sandbox_provider: Literal["fence", "nono"], host_profile_path: Path)`.
- Produces `parse_engine_config(argv: Sequence[str] | None = None) -> EngineConfig` with required `--sandbox` and optional `--host-profile`.
- Changes `prepare_attempt(engine: str, config: EngineConfig)` and stores the configuration on the attempt.
- Changes `AttemptSandbox.start(*, start_inference: bool = True)` for grader-only qualification.
- Produces sandbox metadata with `package_revision`, `agent_profile_sha256`, `verifier_profile_sha256`, and `inference_profile_sha256`.

- [ ] **Step 1: Write failing configuration, inference, and record tests**

  Require both Python engines to reject an omitted provider. Parameterize attempt tests for `fence` and `nono`. Assert that inference uses its own profile, the agent uses the agent profile, and `-lv 4` is present. Require public schema acceptance for both providers, the new digest, and `proxy` errors mapped to `sandbox_failed`. Require `start_inference=False` to skip inference for grader-only use.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 --with nono-py==0.16.0 python -m unittest tests.test_engine_config tests.test_attempt tests.test_sandbox tests.test_public_schema tests.test_pydantic_engine -v`
  Expected: FAIL because engine configuration and provider-neutral metadata do not exist.

- [ ] **Step 3: Implement shared inference and engine selection**

  Make `LocalQwenServer` consume the common runner interface. Build three profiles in `AttemptSandbox`. Start Qwen with the inference profile and Pi with the agent profile. Add the shared CLI parser and pass `EngineConfig` through both engines. Generalize metadata and public status handling without a provider default.

- [ ] **Step 4: Operate engine and shared regression tests**

  Operate the Step 2 command, the full AgentClinic discovery command, and the shared discovery command with Harbor and Nono dependencies.
  Expected: PASS, with only declared opt-in tests skipped.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine
  git commit -m "feat(spike): select sandbox in Python engines"
  ```

### Task 5: Provider-Neutral Harbor Environment

**Files:**
- Create: `spikes/shared/satyrn_sandbox/{harbor_environment,harbor_agent}.py`
- Modify: `spikes/shared/satyrn_fence/{harbor_environment,harbor_agent}.py` into thin Fence aliases
- Create: `spikes/shared/satyrn_nono/harbor_environment.py`
- Modify: `spikes/shared/tests/test_harbor_environment.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/harbor_record.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/tests/test_harbor_record.py`

**Interfaces:**
- Produces common `HostSandboxEnvironment` and `LocalQwenPiAgent` implementations.
- Produces `FenceEnvironment` and `NonoEnvironment` with provider names and Harbor types `fence` and `nono`.
- Produces persistent provider-neutral metadata that `harbor_record` accepts for both providers.

- [ ] **Step 1: Write failing Harbor provider tests**

  Parameterize environment behavior for both provider classes. Assert provider selection, three profile paths, inference startup with the inference profile, metadata persistence, and public record conversion. Retain tests for Docker, credential, path, resource, and user-override rejection.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/shared && uv run --no-project --with harbor==0.28.0 --with nono-py==0.16.0 python -m unittest tests.test_harbor_environment -v`
  Expected: FAIL because `NonoEnvironment` and the common Harbor environment do not exist.

- [ ] **Step 3: Implement the common Harbor environment and thin providers**

  Move common lifecycle and transfer behavior into `HostSandboxEnvironment`. Inject the provider through each thin subclass. Reuse the common inference, Pi agent, and artifact-transfer modules. Generalize Harbor record errors and metadata conversion.

- [ ] **Step 4: Operate Harbor and AgentClinic regression tests**

  Operate the Step 2 command and the full AgentClinic discovery command with Harbor, Pydantic Evals, JSON Schema, and Nono dependencies.
  Expected: PASS.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/shared spikes/2026-12-10-agentclinic-three-engine
  git commit -m "feat(spike): select sandbox in Harbor"
  ```

### Task 6: Sandbox-Qualified Grader Fixtures

**Files:**
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/qualify.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_qualify.py`
- Modify: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/grading.py` only if needed to remove host subprocess use

**Interfaces:**
- Consumes `EngineConfig` and `AttemptSandbox.start(start_inference=False)` from Task 4.
- Produces grader qualification through the selected verifier sandbox without starting Pi or local inference.

- [ ] **Step 1: Write failing grader-qualification tests**

  Require `--sandbox`. Assert that known-good and known-broken fixtures use `run_grader` through the selected provider and never call host `subprocess` grading. Preserve the four expected IDs and the language-only known-broken failure.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with nono-py==0.16.0 python -m unittest tests.test_qualify -v`
  Expected: FAIL because the qualification command still grades on the host.

- [ ] **Step 3: Implement provider-qualified fixture grading**

  Prepare each fixture in a fresh workspace. Start only the verifier side of `AttemptSandbox`, call `run_grader` for every expected ID, close the provider, and write sanitized qualification records. Do not start Pi or Qwen.

- [ ] **Step 4: Operate unit and real fixture qualification for both providers**

  Operate the Step 2 command. Then operate this provider command:
  `cd spikes/2026-12-10-agentclinic-three-engine && PYTHONPATH=../shared uv run --no-project --with jsonschema==4.25.1 --with nono-py==0.16.0 python -m agentclinic.qualify --sandbox fence`
  Repeat with `--sandbox nono` and the local host profile.
  Expected: known-good passes all four checks. Known-broken fails only the language check for each provider.

- [ ] **Step 5: Commit**

  ```bash
  git add spikes/2026-12-10-agentclinic-three-engine
  git commit -m "test(spike): qualify grader through both sandboxes"
  ```

### Task 7: Real Provider and Six-Trial Linux Evidence

**Files:**
- Create: `spikes/shared/satyrn_sandbox/qualify.py`
- Create: `spikes/shared/tests/test_nono_integration.py`
- Modify: `spikes/shared/satyrn_fence/qualify.py` to reuse common hardware qualification
- Replace: `spikes/2026-12-11-nono-sandbox/qualify_cuda.py` with a shared-qualification entry point
- Remove: duplicated Nono test helpers and lifecycle implementations superseded by `satyrn_nono`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/{fence,nono}-cuda-shared-linux.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/{custom,pydantic-evals,harbor}-{fence,nono}-result.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/sandbox-providers-linux.json`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/sandbox-matrix-manifest.json`

**Interfaces:**
- Produces `qualify_hardware(provider: str, host_profile: Path, output: Path) -> int` through the common provider and inference contracts.
- Produces real behavior evidence for both providers and six mechanically valid AgentClinic records.

- [ ] **Step 1: Write failing shared-qualification and Nono integration tests**

  Require sanitized provider, package revision, three profile digests, hardware, generation, network-denial, outside-write-denial, and cleanup records. Port the ten existing Nono behavior checks to the shared adapter. Require opt-in selection through `SATYRN_REAL_NONO=1` and the local host profile.

- [ ] **Step 2: Operate the tests and observe the expected failure**

  Command: `cd spikes/shared && uv run --no-project --with jsonschema==4.25.1 --with nono-py==0.16.0 python -m unittest tests.test_nono_integration -v`
  Expected: FAIL or declared skip before the shared integration and evidence entry point exist. If the suite skips, enable `SATYRN_REAL_NONO=1` and observe the missing implementation failure.

- [ ] **Step 3: Implement common hardware qualification and port the Nono matrix**

  Reuse `LocalQwenServer` for CUDA startup and deterministic generation. Keep raw logs outside Git. Replace duplicated Nono helpers with shared adapter calls. Preserve the existing Fence behavior entry point.

- [ ] **Step 4: Operate both real behavior matrices**

  Operate the existing real Fence integration command and the new real Nono integration command.
  Expected: 10 passed behavior checks for each provider, no unexpected skip, and no remaining worker or inference process.

- [ ] **Step 5: Operate shared CUDA qualification for both providers**

  Use the RTX 3090 and the pinned local host profile. Record sanitized evidence for Fence and Nono. Issue both generation requests through the agent runner rather than the host network.
  Expected: CUDA offload, two identical sandboxed marker responses, denied external access and outside writes, and successful cleanup for each provider.

- [ ] **Step 6: Operate the six AgentClinic trials**

  For each provider, operate one custom, one Pydantic Evals, and one Harbor trial. Select Harbor with `satyrn_fence.harbor_environment:FenceEnvironment` or `satyrn_nono.harbor_environment:NonoEnvironment`. Use `PYTHONPATH=../shared`, `--agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent`, and `--model satyrn-local/qwen3.8-27b` for Harbor. Convert Harbor results with `agentclinic.harbor_record`.
  Expected: six records satisfy the mechanical trial rule and public schema version 2.

- [ ] **Step 7: Validate evidence and commit**

  Parse every evidence JSON file, validate public records, compare raw-artifact hashes, and inspect process cleanup. Commit sanitized evidence and the shared qualification implementation with `test(spike): qualify both sandboxes on Linux`.

### Task 8: Documentation, Plan Closure, and Review

**Files:**
- Modify: `spikes/2026-12-10-agentclinic-three-engine/README.md`
- Modify: `spikes/2026-12-11-nono-sandbox/README.md`
- Modify: `docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md`
- Modify: `docs/research/2026-12-10-objective-eval-framework-comparison.md`
- Modify: `docs/specs/2026-12-10-fence-three-engine-sandbox-design.md`
- Move: `docs/plans/2026-12-10-fence-three-engine-sandbox.md` to `docs/plans/archive/`
- Move this plan to `docs/plans/archive/` at completion
- Modify: evidence manifests and links affected by the moves

- [ ] **Step 1: Update operating and comparison documentation**

  Document required provider selection for all engines, host profile schema version 2, three profiles, real qualification commands, and sanitized evidence. Identify Docker trials as superseded exploration. State that macOS and Metal evidence remains a contributor gate.

- [ ] **Step 2: Close superseded and current plans**

  Mark the Fence plan `superseded`, add its result and a link to this cycle, and move it to the archive. After all acceptance evidence exists, mark this plan `closed`, add its result, and move it to the archive. Update every affected link.

- [ ] **Step 3: Do direct documentation and configuration checks**

  Resolve local links, parse JSON and TOML files, compare generated Harbor inputs, inspect source for Docker execution paths, and inspect whitespace and code fences. Use direct checks rather than tests that restate documentation or static configuration.

- [ ] **Step 4: Do fresh verification**

  Operate the shared, AgentClinic, calculator, and real Nono behavior suites. Record opt-in Fence and Metal checks separately. Confirm that the six retained Linux records pass schema validation and the mechanical trial rule.

- [ ] **Step 5: Commit, push, and review**

  Commit documentation and evidence with `docs(spike): record shared sandbox results`. Push `m3-eval-framework`. Use the project PR review loop before human review and record every finding and outcome in PR 18.

## Execution Notes

Tasks 1 through 5 change tightly connected interfaces. Do them in order and keep one writer in the worktree. Do not start real GPU trials until the shared and engine suites pass. The macOS matrix remains a separate contributor-supplied acceptance gate and must not be inferred from Linux results.
