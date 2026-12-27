# Multiple Model Runs Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: closed

**Goal:** Let an evaluator operate one unchanged case with independent host and model profiles while retaining the selected model as trial evidence.

**Architecture:** Add a schema version 1 model profile and its generation command first. Thread the typed model profile through the existing engine and provider interfaces with a temporary adapter for schema version 2 host profiles, then remove that adapter when host schema version 3 and the model-free case contract land. Add public record schema version 5 only after model selection works.

**Tech Stack:** Python 3.14, Pydantic 2, Pydantic Evals, pytest, Nono, llama.cpp, Pi, uv, devenv, JSON Schema, Zensical.

**Spec:** [Multiple model profiles for one case](../../specs/2026-12-22-multi-model-runs-design.md)

## Global Constraints

- Keep the case id and case hash unchanged across model-profile selections.
- Keep the pinned Pi `1.10.0`, Nono `0.16.0`, and llama.cpp `b9190+b64739ea393b3c9d07cc9907e0a611f707838051` revisions.
- Keep the default Qwen pin in `SOURCE.json` for generation only. Runtime model selection comes from the typed `ModelProfile`.
- Require absolute weights paths and a matching SHA-256 digest before inference or an agent starts.
- Keep `qualify` model-free. Require `--model-profile` for `run` after Task 3.
- Preserve historical case evidence and version 4 public records byte-for-byte.
- Use test-driven development for production behavior. Do not add tests for documentation or static configuration alone.
- Keep every hand-written module below 1,000 lines and obey the existing Ruff, ty, and basedpyright rules.
- Do not download weights, start real inference, use a GPU, or operate a real second model in this cycle.
- Use only models permitted by the open-weight model ADR for development and review.

## Review Focus

1. A partial model override can mix a new id with the Qwen digest. Task 1 tests every incomplete override and requires the three identity fields together.
2. A model id that contains whitespace or a control character can produce an unsafe or ambiguous server alias. Task 1 tests rejection before a profile is written.
3. A substitute agent has agent model `none`, but its trial must still name the selected model target. Task 2 tests two different targets with the same substitute agent.
4. A second model can have a different context window. Task 2 tests server arguments, Pi configuration, chat payloads, and token budgets with a non-default value.
5. An old host profile or public record can silently lose its meaning during migration. Task 3 tests the schema version 2 migration error, and Task 4 validates historical records against the archived version 4 schema.

---

### Task 1: Model Profile Contract and Generator

**Files:**
- Create: `src/satyrn_evals/sandbox/model_profile.py`
- Create: `tests/test_model_profile.py`
- Create: `tests/test_model_profile_cli.py`
- Modify: `src/satyrn_evals/cli.py`
- Modify: `src/satyrn_evals/sandbox/profile.py` only if shared atomic-write helpers move there
- Modify: `src/satyrn_evals/sandbox/host_profile.py` only to use those shared helpers

**Interfaces:**
- Consumes: `ModelPin` and `model_pin()` from `sandbox.pinned`, plus the existing JSON, digest, and atomic-write helpers.
- Produces: `ModelProfile(pin: ModelPin, path: Path, source_path: Path, profile_sha256: str)`.
- Produces: `load_model_profile(path: Path) -> ModelProfile`.
- Produces: `write_generated_model_profile(model_path: Path, output: Path, *, pin: ModelPin | None = None) -> Path`.
- Produces: the CLI command `satyrn-evals model-profile`, with output `{"model_profile": "<absolute-path>"}`.

- [x] **Step 1: Write failing loader tests**

Cover schema version 1 parsing, all required fields, unknown fields, relative and non-file weights paths, invalid ids, invalid digest and numeric values, profile-byte digest, and measured weights mismatch. Use two small temporary weight files with different contents. Include whitespace and control-character model ids from Review Focus.

Run: `devenv shell -- uv run --frozen pytest tests/test_model_profile.py -q`
Expected: FAIL because `sandbox.model_profile` does not exist.

- [x] **Step 2: Implement the model-profile loader and writer**

Write the exact JSON shape from the spec. `pin=None` uses `model_pin()` for the default Qwen. Compute `profile_sha256` from the exact profile bytes. Validate the expected digest against the weights before writing or returning a profile. Reuse one atomic-write and output-alias implementation with the host generator rather than copying it.

Run the loader tests and expect PASS.

- [x] **Step 3: Write failing generation CLI tests**

Cover default Qwen generation, a complete custom pin, every incomplete override, custom sampling values, output aliases, existing output mode preservation, and the JSON result line. Require `--model-id`, `--model-sha256`, and `--context-window` together when any override is present. Defaults for the remaining custom values are `max_output_tokens=4096`, `seed=1`, `temperature=0`, and `top_p=1`.

Run: `devenv shell -- uv run --frozen pytest tests/test_model_profile_cli.py -q`
Expected: FAIL because the command is absent.

- [x] **Step 4: Add the `model-profile` command**

Construct a complete replacement `ModelPin` for a custom selection. Do not combine a partial override with `SOURCE.json`. Reuse the same absolute-path, regular-file, digest, and alias rules as the loader. Do not change `host-profile` in this task.

Run the generation tests and the existing CLI tests. Expect PASS.

- [x] **Step 5: Run the task gate and commit**

Run: `devenv shell -- uv run --frozen pytest tests/test_model_profile.py tests/test_model_profile_cli.py tests/test_cli.py -q`
Run: `devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure`
Expected: PASS.

```bash
git add src/satyrn_evals/sandbox/model_profile.py src/satyrn_evals/sandbox/profile.py src/satyrn_evals/sandbox/host_profile.py src/satyrn_evals/cli.py tests/test_model_profile.py tests/test_model_profile_cli.py
git commit -m "feat(sandbox): add model profile generation"
```

### Task 2: Thread the Selected Model Through the Runtime

**Files:**
- Modify: `src/satyrn_evals/runtime/config.py`
- Modify: `src/satyrn_evals/runtime/engine.py`
- Modify: `src/satyrn_evals/runtime/attempt.py`
- Modify: `src/satyrn_evals/runtime/sandbox.py`
- Modify: `src/satyrn_evals/runtime/metrics.py`
- Modify: `src/satyrn_evals/runtime/recorded_session.py`
- Modify: `src/satyrn_evals/sandbox/agent.py`
- Modify: `src/satyrn_evals/sandbox/pi_config.py`
- Modify: `src/satyrn_evals/sandbox/inference.py`
- Modify: `src/satyrn_evals/sandbox/hardware.py`
- Modify: `src/satyrn_evals/sandbox/profile.py`
- Modify: `src/satyrn_evals/nono/profile.py`
- Modify: `src/satyrn_evals/cli.py`
- Modify: `tests/attempt_helpers.py`, `tests/conftest.py`, and the existing runtime, inference, Pi, Nono, metrics, engine, and CLI tests
- Create: `tests/test_model_selection.py`

**Interfaces:**
- Consumes: Task 1 `ModelProfile` and `load_model_profile`.
- Produces: `EngineConfig.model_profile: ModelProfile`.
- Produces: `evaluate(case_ids, run_root, host, provider, runs=1, *, model: ModelProfile)`.
- Produces: `agent_for_model(model: ModelPin, agent: AgentSpec = PI_AGENT) -> AgentSpec`.
- Produces: `pi_model_id(model: ModelPin) -> str`, `render_pi_models(port: int, model: ModelPin)`, and `write_pi_models(destination: Path, port: int, model: ModelPin)`.
- Produces: `LocalModelServer.start(host, model, runner, profile_path, trial_root, port, ...)`, replacing the Qwen-specific server name and global pin reads.
- Produces: `ProfileRequest.model_path: Path | None`, required only for inference profiles.
- Temporary: `model_profile_from_host(host: HostProfile) -> ModelProfile`, used only by the transitional CLI when `--model-profile` is omitted from a schema version 2 host profile.

- [x] **Step 1: Write the failing two-model attempt test**

Build two model profiles with different ids, weights, context windows, and sampling values. Prepare two attempts from one `LoadedCase` and assert identical case hashes, different Pi `--model` arguments, and different selected model targets. Use `SUBSTITUTE_AGENT` for one trial and assert that its agent metadata remains `none` while the public target is the selected provider-prefixed model.

Run: `devenv shell -- uv run --frozen pytest tests/test_model_selection.py -q`
Expected: FAIL because `EngineConfig` has no model profile.

- [x] **Step 2: Thread `ModelProfile` into attempts and records**

Add `EngineConfig.model_profile` and the keyword-only `evaluate(..., model=...)` argument. Replace `agent_for_case` with `agent_for_model`. Keep the selected profile on the attempt configuration. `write_public_record` reads the target from the selected profile, not from case metadata or the substitute agent.

Add the temporary CLI adapter so existing schema version 2 invocations still work. Add optional `--model-profile` to `run`; a supplied profile takes precedence over the adapter. `qualify` remains unchanged.

Run the two-model test and existing attempt, engine, and CLI tests. Expect PASS.

- [x] **Step 3: Write failing provider and budget selection tests**

Use a non-default context window and sampling values. Assert the selected values in inference server arguments, chat payloads, Pi JSON, the Nono inference weights grant, and token-budget metrics. Assert that a verifier profile does not need a weights path and an inference profile requires one.

Run: `devenv shell -- uv run --frozen pytest tests/test_inference.py tests/test_pi_config.py tests/test_nono_profile.py tests/test_metrics.py -q`
Expected: FAIL where the runtime still reads the packaged Qwen pin.

- [x] **Step 4: Replace global runtime reads with the selected pin**

Rename `LocalQwenServer` to `LocalModelServer`. Pass `ModelProfile` or its `ModelPin` through sandbox, inference, hardware qualification, recorded-session playback, Pi rendering, and metrics interfaces. Pi rendering writes the selected id, context, output limit, temperature, and top-p into the template instead of requiring the static Qwen values. Keep the package revision and hardware checks unchanged.

Run the provider and budget tests plus the sandbox, hardware, and recorded-session tests. Expect PASS.

- [x] **Step 5: Run the full task gate and commit**

Run: `devenv shell -- uv run --frozen pytest -q`
Run: `devenv shell -- uv run --frozen basedpyright`
Expected: all existing and new tests PASS; no type errors.

```bash
git add src tests
git commit -m "feat(runtime): select models per trial"
```

### Task 3: Split Host Profiles and Remove the Case Model

**Files:**
- Modify: `src/satyrn_evals/sandbox/contract.py`
- Modify: `src/satyrn_evals/sandbox/host_profile.py`
- Modify: `src/satyrn_evals/sandbox/profile.py`
- Modify: `src/satyrn_evals/sandbox/agent.py`
- Modify: `src/satyrn_evals/sandbox/pinned.py`
- Modify: `src/satyrn_evals/nono/profile.py`
- Modify: `src/satyrn_evals/cases/fixture.py`
- Modify: `src/satyrn_evals/cli.py`
- Modify: `src/satyrn_evals/cases/model.py`
- Modify: `src/satyrn_evals/cases/case.schema.json`
- Modify: `cases/agentclinic-01-home-page/case.yaml`
- Modify: `cases/manifest.json`
- Modify: `tests/host_profile_helpers.py` and affected host, case, CLI, qualification, and fixture tests
- Delete: the temporary `model_profile_from_host` adapter from Task 2

**Interfaces:**
- Consumes: Task 1 model profiles and Task 2 selected-model runtime.
- Produces: `HOST_PROFILE_SCHEMA_VERSION = 3` and `HostProfile` without `model_path` or `model_sha256`.
- Produces: `write_generated_host_profile(fragment_path: Path, output: Path) -> Path`.
- Produces: case `Metadata(tags: tuple[str, ...], source: RelativePosixPath)` with no model field.
- Requires: `run --model-profile` with no legacy fallback.
- Permits: `ProfileRequest.model_path=None` for the model-free fixture profile. Real attempts still pass the selected weights path, and real inference still requires the typed `ModelProfile`.
- Produces: an unselected Pi agent template that cannot run until `agent_for_model` supplies a pin, with no import-time default model read.
- Produces: `SATYRN_MODEL_PROFILE` alongside `SATYRN_HOST_PROFILE` for the opt-in real case proof.

- [x] **Step 1: Write failing host schema and migration tests**

Assert that schema version 3 has no model fields, the generator takes no model path, and `qualify` needs no weights. Assert that schema version 2 produces the migration message from the spec. Assert that `run` requires `--model-profile` and no longer accepts the legacy adapter.

Run: `devenv shell -- uv run --frozen pytest tests/test_contract.py tests/test_host_profile_output.py tests/test_host_profile_cli.py tests/test_cli.py tests/test_qualification.py -q`
Expected: FAIL on the old schema and arguments.

- [x] **Step 2: Implement host schema version 3 and CLI migration**

Remove model loading and global-pin comparisons from the host contract and generator. Keep provider, inference revision, toolchain, and path validation. Remove the temporary legacy adapter and require the model profile for `run`.

Keep fixture proof model-free: permit its inference-engine profile to omit the weights grant, while every real attempt supplies the selected weights path. Remove the import-time `LOCAL_MODEL` default. Make the unselected Pi template refuse direct use until `agent_for_model` supplies a pin. Remove the unused global `model_context_window` helper; retain `model_pin()` for generation.

Run the host and CLI tests. Expect PASS.

- [x] **Step 3: Write failing case-schema tests**

Assert that `metadata.model` is rejected, `tags` and `source` remain required, and `local-gpu` is a valid hardware declaration. Update the expected AgentClinic hash only after computing it with production `content_hash`.

Run: `devenv shell -- uv run --frozen pytest tests/cases/test_model.py tests/cases/test_loader.py tests/cases/test_registry.py -q`
Expected: FAIL while the case metadata still requires a model.

- [x] **Step 4: Migrate the case and manifest**

Remove `metadata.model`, set `sandbox.hardware: local-gpu`, regenerate the case schema, compute the new content hash, and update `cases/manifest.json`. Do not change the instruction, workspace, grader, baselines, or checks.

Run the case tests and production registry load. Expect PASS and the new manifest hash.

- [x] **Step 5: Run the full task gate and commit**

Run: `devenv shell -- uv run --frozen pytest -q`
Run: `devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure`
Expected: PASS.

```bash
git add src cases tests
git commit -m "feat(harness): separate host and model profiles"
```

### Task 4: Retain Model Evidence in Public Record Schema 5

**Files:**
- Modify: `src/satyrn_evals/runtime/record.py`
- Modify: `src/satyrn_evals/runtime/attempt.py`
- Modify: `src/satyrn_evals/runtime/sandbox.py`
- Modify: `src/satyrn_evals/runtime/record.schema.json`
- Create: `src/satyrn_evals/runtime/record.v4.schema.json`
- Modify: `tests/schema_helpers.py`
- Modify: `tests/test_record.py`, `tests/test_public_schema.py`, `tests/test_attempt_record.py`, and `tests/test_model_selection.py`

**Interfaces:**
- Consumes: the selected `ModelProfile` from `EngineConfig`.
- Produces: `PublicRecord.schema_version: Literal[5]` and `PublicRecord.model_sha256: Sha256Hex`.
- Produces: `SandboxMetadata.model_profile_sha256: ProfileDigest`.
- Produces: `ArtifactsBlock.model_profile: str` with value `model-profile.json`.
- Produces: the exact trial artifact `model-profile.json` and the archived version 4 schema.

- [x] **Step 1: Preserve the version 4 schema and write failing version 5 tests**

Copy the current generated schema to `record.v4.schema.json` before changing the model. Assert that the historical full record validates against version 4 and does not validate against version 5. Assert that two selected models produce different `model`, `model_sha256`, and `model_profile_sha256` values but the same case hash. Assert that the artifact bytes equal the input profile bytes.

Run: `devenv shell -- uv run --frozen pytest tests/test_record.py tests/test_public_schema.py tests/test_attempt_record.py tests/test_model_selection.py -q`
Expected: FAIL because the version 5 fields and artifact are absent.

- [x] **Step 2: Implement the record and artifact changes**

Copy the selected profile during `prepare_attempt`. Populate the weights and profile digests from the typed profile. Initialize sandbox metadata with the known model-profile digest. Keep existing agent, inference, host, and verifier evidence unchanged. Set `artifacts.model_profile` to `model-profile.json`.

- [x] **Step 3: Regenerate the current schema and run schema tests**

Generate `record.schema.json` from `record_json_schema()` without hand-editing generated output. Run the record, schema, attempt, model-selection, and full CPU tests. Expect PASS.

- [x] **Step 4: Run static checks and commit**

Run: `devenv shell -- uv run --frozen basedpyright`
Run: `devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure`
Expected: PASS.

```bash
git add src tests
git commit -m "feat(runtime): retain selected model evidence"
```

### Task 5: Operator Documentation and Final Evidence

**Files:**
- Modify: `docs/run-evals.md`
- Modify: `docs/host-profile.example.json`
- Create: `docs/model-profile.example.json`
- Modify: `docs/specs/2026-12-13-eval-case-format-design.md`
- Modify: `docs/specs/2026-12-13-eval-harness-design.md`
- Modify: `docs/specs/2026-12-20-devenv-host-profile-design.md` only where current behavior differs
- Modify: `docs/research/2026-12-13-m3.3-harness-verification.md` only to point historical version 4 records at the archived schema
- Modify: `README.md` if its current commands or profile descriptions need the new argument
- Modify: `docs/plans/2026-12-22-multi-model-runs.md` checkboxes as tasks complete

**Interfaces:**
- Consumes: all final public contracts from Tasks 1 to 4.
- Produces: one documented workflow that reuses one host profile with two model profiles.

- [x] **Step 1: Update the operator and contract documentation**

Document host generation without weights, default and custom model generation, model-free `qualify`, and `run` with both profiles. Explain the schema version 2 migration error and show the same case with two model profiles. Keep historical values and transcripts unchanged. Link historical version 4 validation to `record.v4.schema.json`.

Use direct verification for documentation. Do not add documentation-only tests.

- [x] **Step 2: Validate schemas, examples, and links**

Parse all JSON examples and compare their fields with the production contracts. Use the Task 1 temporary-weight tests for loader validation. Run the local Markdown link checker and the strict site build. Expect no unresolved current links and no site errors. Use absolute GitHub URLs for links from public pages to source files outside `docs/`.

- [x] **Step 3: Run the complete local gate**

```bash
devenv shell -- uv sync --frozen
devenv shell -- uv lock --check
(cd cases/agentclinic-01-home-page/workspace && devenv shell -- uv lock --check)
devenv shell -- uv run --frozen pytest -q
devenv shell -- uv run --frozen pytest --collect-only -q
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
devenv shell -- uv run --frozen basedpyright
devenv shell -- uv run --frozen zensical build --strict --clean
```

Expect all commands to pass. Record the collected test count and the fourteen opt-in skips when no real profile is supplied.

- [x] **Step 4: Generate both profiles and operate the real model-free fixture proof**

Generate a schema version 3 host profile without weights. Generate the default Qwen model profile from the pinned local weights. Set both `SATYRN_HOST_PROFILE` and `SATYRN_MODEL_PROFILE` and run the AgentClinic real case tests. Expect all fourteen known-good checks to pass and only the named language check to fail on known-broken. No GPU or inference is permitted.

- [x] **Step 5: Record evidence and commit**

Write the new case hash, commands, counts, profile schemas, and explicit no-GPU statement in the pull request evidence. Keep the plan active until the review loop is complete.

```bash
git add docs README.md
git commit -m "docs(harness): explain multiple model runs"
```

## Execution Notes

Implement tasks in order. Tasks 2 and 3 intentionally use a temporary schema version 2 adapter to keep each commit testable. Remove that adapter in Task 3 rather than leaving a second runtime model authority. Do not archive this plan until implementation, the PR review loop, and final evidence are complete.

## Result

Closed on 2026-12-24. One unchanged case operates with separate host and model
profiles. The public record schema is version 5 and retains the selected model
profile as evidence. The follow-up [explicit model profile design](../../specs/2026-12-24-explicit-model-profile-design.md)
supersedes the default Qwen pin and the partial-override rule.

Direct evidence:

- The full local gate passed: `uv run --frozen pytest -q` ran 535 tests with
  14 skipped and 32 subtests, `pytest --collect-only -q` collected 549 tests,
  and `prek`, `basedpyright`, both lock checks, and the strict site build
  passed.
- The real model-free AgentClinic proof passed with the generated host and
  model profiles under `/tmp/satyrn-explicit-model-proof/`.
- The strict site build and the Markdown link check pass after this plan moved
  to `docs/plans/archive/`.

Pull request: [satyrn-evals#57](https://github.com/satyrn-ai/satyrn-evals/pull/57).
