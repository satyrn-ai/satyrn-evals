# Explicit Model Profile Generation Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove the default model pin and generate every model profile from explicit operator inputs and the measured weights bytes.

**Architecture:** The `model-profile` command collects the model id, weights path, context window, and sampling values. Its writer measures the weights digest, optionally checks an expected digest, and writes the existing schema 1 profile. Runtime code continues to read only that profile. A separate mechanical rename replaces the obsolete pin vocabulary without changing behavior.

**Tech Stack:** Python 3.14, argparse, dataclasses, pathlib, hashlib, pytest, Ruff, ty, basedpyright, Zensical.

**Spec:** [docs/specs/2026-12-24-explicit-model-profile-design.md](../../specs/2026-12-24-explicit-model-profile-design.md)

- Status: closed
- Issue: [#47](https://github.com/satyrn-ai/satyrn-evals/issues/47)
- Related design: [Multiple model profiles for one case](../../specs/2026-12-22-multi-model-runs-design.md)

## Global Constraints

- Model profile schema 1 and public record schema 5 do not change.
- Existing schema 1 model profiles must load and run without migration.
- `SOURCE.json` keeps its tool revision pins but loses its `model` block.
- No production path may supply a default model id, weights digest, or context window.
- Generic generation defaults are exactly 4096 output tokens, seed 1, temperature 0, and top-p 1.
- Optional `--model-sha256` checks the measured digest. A mismatch writes no output.
- Keep per-attempt weights checks and exact profile-byte retention unchanged.
- Keep every hand-written Python module below 1,000 lines.
- Use the Testing Value Gate. Documentation and mechanical rename checks use direct verification where a new test has no behavioral value.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for documentation.
- No GPU, inference server, or model download is permitted.
- Keep the case id, case hash, sandbox grants, and public record fields unchanged.

## Review Focus

- Missing required command inputs must stop before a profile is written.
- An expected-digest mismatch must preserve an existing output file.
- A second model must not inherit Qwen identity, digest, or context-window values.
- An existing schema 1 profile must retain its runtime meaning after the generator changes.
- The mechanical rename must leave no `ModelPin`, `model_pin`, or `.pin` model-settings access behind.

---

### Task 1: Generate Profiles from Explicit Inputs

**Files:**
- Modify: `src/satyrn_evals/SOURCE.json`
- Modify: `src/satyrn_evals/cli.py`
- Modify: `src/satyrn_evals/sandbox/model_profile.py`
- Modify: `src/satyrn_evals/sandbox/pinned.py`
- Modify: `tests/test_model_profile.py`
- Modify: `tests/test_model_profile_cli.py`
- Modify: `tests/test_model_selection.py`
- Modify: `tests/attempt_helpers.py`
- Modify: other test fixtures that currently call `model_pin()`

**Interfaces:**
- Consumes: the existing schema 1 `ModelProfile`, `ModelPin`, `file_sha256`, atomic writer, and output-alias guard.
- Produces: `write_generated_model_profile(model_path: Path, output: Path, *, model_id: str, context_window: int, max_output_tokens: int = 4096, seed: int = 1, temperature: float = 0.0, top_p: float = 1.0, expected_sha256: str | None = None) -> Path`.
- Produces: required CLI options `--model-id`, `--model-path`, `--context-window`, and `--output`; optional `--model-sha256` and the four sampling overrides.
- Removes: `model_pin()` and every implicit `pin=None` fallback.

- [x] **Step 1: Write the failing generator and CLI tests**

Add tests with these names and assertions:

- `test_generation_requires_the_model_id_and_context_window`: each omitted required option exits through argparse and writes no profile.
- `test_generation_measures_the_weights_digest`: generate from known bytes and assert that `model.sha256` equals their standard-library SHA-256.
- `test_generation_uses_documented_sampling_defaults`: assert 4096, 1, 0.0, and 1.0 when no sampling override is present.
- `test_an_expected_digest_mismatch_preserves_the_output`: write sentinel output bytes, request a different expected digest, assert a `model.sha256 mismatch` error, and assert that the sentinel bytes remain.
- `test_generation_supports_a_non_qwen_model`: use id `llama-3.3-70b`, context window 65536, and custom sampling; assert that no Qwen value enters the profile.
- Keep one existing schema 1 fixture unchanged and assert that `load_model_profile` returns the same settings and digest.

Run the new tests against the current CLI and writer. Expect failures that show the current `SOURCE.json` fallback and required-digest override behavior.

- [x] **Step 2: Implement the explicit writer**

In `model_profile.py`, use the exact public signature above. Measure the digest with `file_sha256(model_path)`. When `expected_sha256` is present, require equality before writing. Construct the internal model settings from the measured digest and supplied values, validate every field, retain the output-alias guard, and use the existing atomic writer.

Remove the default argument and `model_pin()` call. In `pinned.py`, remove `model_pin()` and any pinned numeric helpers that become unused. Keep `ModelPin` temporarily for the runtime; Task 2 owns its rename. Remove the `model` object from `SOURCE.json`.

- [x] **Step 3: Make the CLI explicit**

Mark `--model-id` and `--context-window` as required argparse options, alongside the existing required paths. Replace `_model_pin` with direct argument collection for the writer. `--model-sha256` maps to `expected_sha256`. Sampling options use the four generic defaults from the interface. Delete partial-override combination errors because the required options now define the contract.

Update test fixtures to construct explicit model settings. Test-only defaults are allowed, but no fixture may call production `model_pin()`.

- [x] **Step 4: Run focused tests and fallback checks**

Run:

```bash
devenv shell -- uv run --frozen pytest tests/test_model_profile.py tests/test_model_profile_cli.py tests/test_model_selection.py tests/test_cli.py -q
```

Expect all tests to pass. Also run `rg 'model_pin\(' src tests` and expect no matches. Check that `SOURCE.json` parses and has no `model` key.

- [x] **Step 5: Commit**

```bash
git add src tests
git commit -m "feat(harness): generate profiles from explicit model settings"
```

### Task 2: Replace Pin Vocabulary with Model Settings

**Files:**
- Modify: `src/satyrn_evals/sandbox/model_profile.py`
- Modify: `src/satyrn_evals/sandbox/pinned.py`
- Modify: `src/satyrn_evals/sandbox/agent.py`
- Modify: `src/satyrn_evals/sandbox/inference.py`
- Modify: `src/satyrn_evals/sandbox/hardware.py`
- Modify: `src/satyrn_evals/runtime/attempt.py`
- Modify: `src/satyrn_evals/runtime/metrics.py`
- Modify: `src/satyrn_evals/runtime/sandbox.py`
- Modify: all affected tests

**Interfaces:**
- Consumes: the explicit writer and runtime behavior from Task 1.
- Produces: `ModelSettings` in `sandbox/model_profile.py` with the existing `chat_payload` and `server_arguments` methods.
- Produces: `ModelProfile.settings: ModelSettings`.
- Removes: `ModelPin`, `ModelProfile.pin`, and model-settings variables named `pin` where the rename is mechanical.
- Keeps: JSON keys, CLI options, runtime values, and record fields unchanged.

- [x] **Step 1: Rename the type and fields without changing behavior**

Move the settings dataclass to `model_profile.py` and rename it `ModelSettings`. Rename `ModelProfile.pin` to `ModelProfile.settings`. Update construction, imports, and call sites across runtime, sandbox, and tests. Keep `pinned.py` for tool revisions only. Do not change function behavior or public JSON.

This is a mechanical refactor covered by the existing behavior tests. Do not add tests that only restate the new symbol names.

- [x] **Step 2: Run behavior and vocabulary checks**

Run:

```bash
devenv shell -- uv run --frozen pytest tests/test_model_profile.py tests/test_model_selection.py tests/test_inference.py tests/test_agent.py tests/test_attempt.py tests/test_metrics.py -q
devenv shell -- uv run --frozen basedpyright
```

Expect all tests and the type check to pass. Run `rg 'ModelPin|model_pin|\.pin\b' src tests` and expect no model-settings matches. Use `git diff --check` for whitespace verification.

- [x] **Step 3: Commit**

```bash
git add src tests
git commit -m "refactor(harness): name explicit model settings"
```

### Task 3: Update Documentation and Close the Evidence

**Files:**
- Modify: `docs/run-evals.md`
- Modify: `docs/model-profile.example.json` only if its explanation needs a matching example change
- Modify: `docs/specs/2026-12-22-multi-model-runs-design.md`
- Modify: `docs/specs/2026-12-13-eval-harness-design.md`
- Modify: `docs/specs/2026-12-20-devenv-host-profile-design.md`
- Modify: `docs/glossary.md` if it names the default pin
- Modify: `docs/plans/archive/2026-12-22-multi-model-runs.md`
- Modify: `docs/plans/archive/2026-12-24-explicit-model-profile.md`
- Modify: `zensical.toml`
- Modify: `README.md` only if it names default model generation

**Interfaces:**
- Consumes: the final explicit CLI and `ModelSettings` implementation.
- Produces: one consistent operator procedure with no default-model authority.
- Produces: closed plans in `docs/plans/archive/` and links that resolve after the moves.

- [x] **Step 1: Update current documentation**

Use the required command from the spec. Present Qwen as an example only. State that the command measures the digest, that `--model-sha256` is an optional expected-digest check, and list the four generic sampling defaults. Remove default-pin and partial-override guidance from current documents and troubleshooting text. Link the original multi-model design to the new design and update sections that the new behavior supersedes. Do not change historical research bytes or transcripts.

- [x] **Step 2: Verify examples, links, and the site**

Parse both JSON examples and compare their fields with the production contracts. Run the local Markdown link checker and strict site build. Expect no unresolved current links and no site errors. Keep absolute GitHub URLs for links from public pages to source files outside `docs/`.

- [x] **Step 3: Regenerate the local profile and rerun the real model-free proof**

Generate a schema 3 host profile and an explicit schema 1 model profile under `/tmp/satyrn-explicit-model-proof/`. Use the local Qwen weights as the example input, with no default model settings and no expected-digest option. Assert that the measured digest equals `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`. Run:

```bash
SATYRN_HOST_PROFILE=/tmp/satyrn-explicit-model-proof/host-profile.json \
SATYRN_MODEL_PROFILE=/tmp/satyrn-explicit-model-proof/model-profile.json \
devenv shell -- uv run --frozen pytest tests/cases/test_agentclinic_sandbox.py -v
```

Expect one real proof to pass. No GPU or inference is permitted.

- [x] **Step 4: Run the complete local gate**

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

Expect every command to pass. Record the test counts and opt-in skips.

- [x] **Step 5: Close both implementation plans**

Mark every completed step in both active plans. Change their statuses to `closed`, add short `## Result` sections with the final behavior and evidence, and move them to `docs/plans/archive/`. Update `zensical.toml` and every current link that points to either moved plan. Keep the new spec approved. Rerun the strict site build and link checker after the moves.

- [x] **Step 6: Commit**

```bash
git add docs zensical.toml README.md
git commit -m "docs(harness): explain explicit model generation"
```

## Execution Notes

Implement tasks in order. Task 1 intentionally keeps the internal `ModelPin` name until its behavior is gone; Task 2 removes that vocabulary in a separate mechanical commit. Push the resulting commits to PR #57 and run the PR review loop again because the PR was already reviewed. Record every new finding and its outcome in the existing evidence section. Do not create a second pull request for this correction.

## Result

Closed on 2026-12-24. The `model-profile` command requires `--model-id`,
`--model-path`, `--context-window`, and `--output`. It measures the weights
digest, checks an optional `--model-sha256` expected value, and writes schema
version 1. The four generic sampling defaults are 4096 output tokens, seed 1,
temperature 0, and top-p 1. `SOURCE.json` keeps its tool revision pins and
holds no model block. `ModelSettings` replaces `ModelPin`, and
`ModelProfile.settings` replaces `ModelProfile.pin`.

Direct evidence:

- The operator guide, specifications, glossary, and model profile example
  explain explicit generation with Qwen as one example model.
- `/tmp/satyrn-explicit-model-proof/` holds a generated schema version 3 host
  profile and a generated schema version 1 model profile. The measured digest
  is `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.
- `SATYRN_HOST_PROFILE` and `SATYRN_MODEL_PROFILE` with
  `uv run --frozen pytest tests/cases/test_agentclinic_sandbox.py -v` passed
  one real model-free proof.
- `uv run --frozen pytest -q` passed 535 tests, 14 skipped, and 32 subtests.
  `uv run --frozen pytest --collect-only -q` collected 549 tests.
- `uv run --frozen prek run --all-files --show-diff-on-failure`,
  `uv run --frozen basedpyright`, both `uv lock --check` commands, and
  `uv run --frozen zensical build --strict --clean` passed.

Pull request: [satyrn-evals#57](https://github.com/satyrn-ai/satyrn-evals/pull/57).
