# Application Sandbox Probe Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: closed

**Goal:** Add an isolated application sandbox probe and use it for behavioral grading in a new AgentClinic Phase 2 case variant.

**Architecture:** An optional case probe operates in the application sandbox and writes raw observations to a separate result directory. Trusted pytest code reads those observations and owns every grading decision. The fixture proof and trial share one tree, request, profile, and lifecycle implementation.

**Tech Stack:** Python 3.14, Pydantic, pytest, Nono, FastAPI, Uvicorn, TurboHTML, Zensical.

**Spec:** `docs/specs/2027-01-02-application-sandbox-probe-design.md`

## Global Constraints

- Preserve the issue 29 boundary. Never import workspace model code into trusted pytest.
- Keep issue 33 outside this cycle.
- Preserve cases without `interface.probe` with unchanged commands, artifacts, and behavior.
- Keep the original Phase 2 case at `f566d26` on the integration branch. Do not import its manifest or provenance schema into `main`.
- Do not import `168c304`, the 13 derived Localpowers variants, or later workshop phases.
- Keep public Phase 2 tests out of this variant. The hidden suite is authoritative.
- Use `agentclinic-workshop-01-complaints-board-behavioral` as the new case id.
- Apply the Testing Value Gate before each new automated test.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for documentation.
- Update the content hash after every change to the new case directory.
- Operate all project commands from this worktree inside `devenv shell`.

## Review Focus

- A symbolic-link probe source or result can escape the trusted path contract. Tasks 1 and 3 pin rejection and stale-result behavior.
- A nonzero probe exit or `os._exit(0)` can leave no result or an old result. Task 3 pins fresh-result behavior, and Task 5 pins grading behavior for absent results.
- A timestamp can have a non-null `tzinfo` but a null `utcoffset()`. Task 5 pins rejection.
- A nested `.card` can inherit complaint text from its parent. Task 6 pins outermost-card matching.
- The HTTP application can receive probe environment or filesystem access by mistake. Task 2 pins environment and profile separation.

---

### Task 1: Declare and Copy the Optional Probe

**Files:**
- Modify: `src/satyrn_evals/cases/model.py`
- Modify: `src/satyrn_evals/cases/case.schema.json`
- Modify: `src/satyrn_evals/runtime/verifier.py`
- Modify: `tests/cases/test_model.py`
- Modify: `tests/test_verifier_trust.py`
- Modify: `docs/specs/2026-12-13-eval-case-format-design.md`

**Interfaces:**
- Consumes: the existing `Interface.command`, `VerifierPaths`, and `verifier_paths()` contracts.
- Produces: `Interface.probe: RelativePosixPath | None` and `verifier_paths(..., probe_source: Path | None = None, probe_profile: Path | None = None) -> VerifierPaths`. `VerifierPaths` gains `probe_script`, `probe_result`, and `probe_profile`, each `Path | None`.

- [ ] **Step 1: Prepare the worktree and establish the baseline**

```bash
devenv shell
uv sync --frozen
uv run --frozen prek install
uv run --frozen pytest
```

Expected: the existing suite passes. Record the pass and skip counts. Investigate any failure before changing code.

- [ ] **Step 2: Write failing schema and probe-tree tests**

Add tests with these assertions:

```python
document["interface"]["probe"] = "application_probe.py"
spec = CaseSpec.model_validate(document)
assert spec.interface.probe == "application_probe.py"
assert paths.probe_script == paths.root / "probe" / "application_probe.py"
assert paths.probe_result == paths.root / "probe-results" / "result.json"
assert paths.probe_script.read_text() == "print('probe')\n"
```

Add parameterized rejection cases for an absolute probe path, `../escape`, a missing file, a directory, and a symbolic link. Assert `ValueError` or `VerifierRequestError` with the probe path in the message.

- [ ] **Step 3: Operate the tests and observe the failure**

```bash
uv run --frozen pytest tests/cases/test_model.py tests/test_verifier_trust.py -q
```

Expected: the new tests fail because `interface.probe` and the probe paths do not exist.

- [ ] **Step 4: Implement the declaration and safe copy**

Add the optional model field and the three path fields. Copy only the declared regular file into `probe/`, create `probe-results/`, and require `probe_profile` when `probe_source` is present. Reject a probe profile without a probe source. Regenerate the schema with:

```bash
uv run --frozen python -c "import json,pathlib; from satyrn_evals.cases.model import CaseSpec; pathlib.Path('src/satyrn_evals/cases/case.schema.json').write_text(json.dumps(CaseSpec.model_json_schema(), indent=2, sort_keys=True) + '\n')"
```

Document the field in the case format design.

- [ ] **Step 5: Operate the focused tests and commit**

```bash
uv run --frozen pytest tests/cases/test_model.py tests/test_verifier_trust.py -q
git add src/satyrn_evals/cases/model.py src/satyrn_evals/cases/case.schema.json src/satyrn_evals/runtime/verifier.py tests/cases/test_model.py tests/test_verifier_trust.py docs/specs/2026-12-13-eval-case-format-design.md
git commit -m "feat(cases): declare application sandbox probes"
```

Expected: the focused tests pass and the commit contains only Task 1 files.

### Task 2: Build Separate Probe Requests and Profiles

**Files:**
- Modify: `src/satyrn_evals/runtime/verifier.py`
- Modify: `src/satyrn_evals/sandbox/profile.py`
- Modify: `src/satyrn_evals/nono/profile.py`
- Modify: `tests/test_nono_profile.py`
- Modify: `tests/test_verifier_trust.py`
- Modify: `docs/specs/2026-12-25-verifier-isolation-design.md`

**Interfaces:**
- Consumes: Task 1 `VerifierPaths.probe_script`, `probe_result`, and `probe_profile`.
- Produces: `PROBE_RESULT_ENV = "SATYRN_PROBE_RESULT"`, `application_probe_request(paths, index, host, python, application_port) -> CommandRequest`, and optional `ProfileRequest.probe_script: Path | None`. The verifier environment includes `PROBE_RESULT_ENV` only when a probe exists.

- [ ] **Step 1: Write failing profile and request tests**

Add tests with these assertions:

```python
assert grants[str(probe_script)] == {
    "path": str(probe_script), "kind": "file", "access": "read"
}
assert grants[str(probe_results)]["access"] == "read_write"
assert str(verifier_root / "grader_tests") not in grants
assert PROBE_RESULT_ENV in probe_request.env
assert PROBE_RESULT_ENV not in http_application.env
assert probe_request.profile_path != http_application.profile_path
assert probe_request.argv == (str(python), "-P", str(probe_script))
```

Assert that the probe profile and HTTP application profile use different scratch roots. Assert that the verifier receives `PROBE_RESULT_ENV` only for a probe case.

- [ ] **Step 2: Operate the tests and observe the failure**

```bash
uv run --frozen pytest tests/test_nono_profile.py tests/test_verifier_trust.py -q
```

Expected: the new profile and request interfaces are missing.

- [ ] **Step 3: Implement the request and profile builders**

Use the application phase for the probe profile. Set its workspace to the application workspace copy, its scratch root to `probe-results/`, and its `probe_script` to the copied read-only source. Give the HTTP application no probe script or result grant. Add the probe result variable to only the probe and verifier environments. Use `probe-{index}.stdout.log` and `probe-{index}.stderr.log`.

Update the isolation design with the separate probe and HTTP application grants.

- [ ] **Step 4: Operate the focused tests and commit**

```bash
uv run --frozen pytest tests/test_nono_profile.py tests/test_verifier_trust.py -q
git add src/satyrn_evals/runtime/verifier.py src/satyrn_evals/sandbox/profile.py src/satyrn_evals/nono/profile.py tests/test_nono_profile.py tests/test_verifier_trust.py docs/specs/2026-12-25-verifier-isolation-design.md
git commit -m "feat(sandbox): build isolated probe requests"
```

Expected: all profile and request tests pass.

### Task 3: Share the Probe Lifecycle Between Proof and Trial

**Files:**
- Modify: `src/satyrn_evals/runtime/verifier.py`
- Modify: `src/satyrn_evals/runtime/sandbox.py`
- Modify: `src/satyrn_evals/cases/fixture.py`
- Modify: `tests/test_verifier_trust.py`
- Modify: `tests/test_sandbox.py`
- Modify: `tests/cases/test_fixture.py`
- Modify: `tests/behavior_matrix.py`
- Modify: `docs/run-evals.md`
- Create: `docs/adr/0010-isolate-application-runtime-probes.md`
- Modify: `docs/adr/README.md`
- Modify: `docs/glossary.md`

**Interfaces:**
- Consumes: Task 2 `application_probe_request()` and optional probe profile.
- Produces: `run_with_application(runner, application, check, *, probe: CommandRequest | None = None, probe_result: Path | None = None) -> CommandResult`. `AttemptSandbox` writes `sandbox-probe.json` only for a probe case.

- [ ] **Step 1: Write failing lifecycle and stale-result tests**

Extend the fake runner to record requests and results. Add assertions for this order:

```python
assert runner.events == ["probe", "application", "verifier", "stop"]
assert not probe_result.exists() or json.loads(probe_result.read_text())["fresh"] is True
assert not (attempt.artifacts / "sandbox-probe.json").exists()  # no declared probe
```

For a declared probe, prewrite `result.json` as `{"fresh": false}`, make the new probe exit `1` without writing, and assert that the verifier sees no result. Add a symbolic-link result case and assert that lifecycle removal leaves the link target unchanged. Assert that a probe `error_stage` becomes an `ApplicationFault` of kind `sandbox`. Assert that existing no-probe lifecycle tests retain their current order. Add a real Nono row in `tests/behavior_matrix.py` that executes hostile probe code, denies reads of `grader_tests/secret.py`, and leaves no marker in the hidden grader tree.

- [ ] **Step 2: Operate the lifecycle tests and observe the failure**

```bash
uv run --frozen pytest tests/test_verifier_trust.py tests/test_sandbox.py tests/cases/test_fixture.py -q
```

Expected: no probe request or optional profile exists.

- [ ] **Step 3: Implement the shared lifecycle**

Remove an old file or symbolic-link result with `unlink(missing_ok=True)` without following the link. Refuse an old directory or another special path. Operate the probe before starting the HTTP application. Continue to pytest after a normal nonzero probe exit. Raise `ApplicationFault("sandbox", ...)` for a provider fault. Pass the same optional probe request through `AttemptSandbox.run_grader()` and `_prove_fixture_async()`.

Write the optional profile in `AttemptSandbox.start_verifier()` and `_write_profiles()`. Update the proof and trial request-shape tests to normalize and compare all three requests. Document the artifact, add the `application probe` glossary term, and propose ADR 0010.

- [ ] **Step 4: Operate the lifecycle tests and commit**

```bash
uv run --frozen pytest tests/test_verifier_trust.py tests/test_sandbox.py tests/cases/test_fixture.py -q
SATYRN_REAL_NONO=1 SATYRN_HOST_PROFILE=<host-profile.json> uv run --frozen pytest tests/test_nono_integration.py -q
git add src/satyrn_evals/runtime/verifier.py src/satyrn_evals/runtime/sandbox.py src/satyrn_evals/cases/fixture.py tests/test_verifier_trust.py tests/test_sandbox.py tests/cases/test_fixture.py tests/behavior_matrix.py docs/run-evals.md docs/adr/0010-isolate-application-runtime-probes.md docs/adr/README.md docs/glossary.md
git commit -m "feat(harness): share the application probe lifecycle"
```

Expected: proof and trial use the same lifecycle, and no-probe behavior stays unchanged.

### Task 4: Import the Behavioral Case and Pin the Regressions

**Files:**
- Create: `cases/agentclinic-workshop-01-complaints-board-behavioral/**`
- Modify: `cases/manifest.json`
- Create: `docs/research/2026-12-26-ai-dev-workshop-permission.md`
- Create: `tests/cases/agentclinic_phase2_helpers.py`
- Create: `tests/cases/agentclinic_phase2_fixtures.py`
- Create: `tests/cases/test_agentclinic_phase2_grader.py`
- Create: `tests/cases/test_agentclinic_phase2_board.py`

**Interfaces:**
- Consumes: the original case at `f566d26` and fixture inputs at `d92eb36`.
- Produces: `CASE_ID = "agentclinic-workshop-01-complaints-board-behavioral"`, `_loaded() -> LoadedCase`, `_good(case) -> dict[str, str]`, `_models(files, models) -> dict[str, str]`, and `_grader_failures(directory, python, files) -> tuple[str, ...]` for the later grader tasks.

- [ ] **Step 1: Import the original case without the interim repair**

Use `git restore --source=f566d26 -- cases/agentclinic-workshop-01-complaints-board` and rename the imported directory to the behavioral id. Adapt only `id`, the `main` provenance string license, and required manifest fields at this step. Do not copy `interface.probe` yet. Import the permission record and the fixture inputs from `d92eb36`. Do not import the derived cases.

Add the preliminary case hash with:

```bash
uv run --frozen python -c "from pathlib import Path; from satyrn_evals.cases.model import content_hash; print(content_hash(Path('cases/agentclinic-workshop-01-complaints-board-behavioral')))"
```

- [ ] **Step 2: Write the regression tests against the imported static grader**

Port the fixture matrix from `d92eb36` into the focused fixture and test modules. Include the exact assertions for known-good, known-broken, `d52c72`, keyword seeds, module-qualified dataclasses, a plain class, Pydantic behavior, `kw_only`, extra required arguments, fixed/shared/naive timestamps, and too few seeds.

Include these primary red proofs:

```python
assert _grader_failures(tmp_path, case_python, d52c72_files) == ()
assert POSITIONAL_CHECK in _grader_failures(tmp_path, case_python, kw_only_files)
```

- [ ] **Step 3: Operate the regression proofs and record the static errors**

```bash
uv run --frozen pytest tests/cases/test_agentclinic_phase2_grader.py -q
```

Expected: `d52c72` fails under the static grader, and the `kw_only` proof does not report the required positional failure. Record the failure ids as the issue 100 reproduction.

- [ ] **Step 4: Commit the imported case and regression matrix**

```bash
git add cases/agentclinic-workshop-01-complaints-board-behavioral cases/manifest.json docs/research/2026-12-26-ai-dev-workshop-permission.md tests/cases/agentclinic_phase2_helpers.py tests/cases/agentclinic_phase2_fixtures.py tests/cases/test_agentclinic_phase2_grader.py tests/cases/test_agentclinic_phase2_board.py
git commit -m "test(cases): reproduce Phase 2 grader errors"
```

Expected: the commit preserves the red reproduction for review. Do not claim that the case is qualified at this step.

### Task 5: Observe Runtime Model and Seed Behavior

**Files:**
- Create: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/application_probe.py`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/_contract.py`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/test_phase2_complaints.py`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/case.yaml`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/expected.json`
- Modify: `cases/manifest.json`
- Modify: `tests/cases/agentclinic_phase2_helpers.py`
- Modify: `tests/cases/test_agentclinic_phase2_grader.py`

**Interfaces:**
- Consumes: Task 3 probe lifecycle and Task 4 regression fixtures.
- Produces: `interface.probe: application_probe.py` and result schema version `1` with `positional`, `timestamp`, `seeds`, and optional `import_error` observations. Trusted grader helpers load only raw JSON observations.

- [ ] **Step 1: Add absent-result and timestamp edge tests before implementation**

Add tests with these assertions:

```python
assert failures == (POSITIONAL_CHECK,)  # kw_only still gets an independent timestamp result
assert failures == (TIMEZONE_CHECK,)    # non-null tzinfo with null utcoffset()
assert set(failures) <= {SEED_COUNT_CHECK, SCOPE_CHECK}  # two readable seeds do not fail card checks
```

For a missing, malformed, or early-exit probe result, assert failed dependent checks with `application probe` in the message and no pytest collection error.

- [ ] **Step 2: Implement the observation probe and trusted assertions**

Import `models.py` only in `application_probe.py`. Record raw positional and keyword construction observations, datetime ISO values, UTC offsets, list length, seed attributes, and operation errors. Use keyword construction for the timestamp observations when positional construction fails. Never write pass decisions.

Read the result in trusted pytest and own every assertion. Compare two timestamp values and require a non-null `utcoffset()`. Keep readable seed records independent from list-size and exact-text errors. Update the offline helper to operate the same probe and verifier commands without Nono.

Update `case.yaml`, `expected.json`, and the case content hash.

- [ ] **Step 3: Operate all model and seed regressions**

```bash
uv run --frozen pytest tests/cases/test_agentclinic_phase2_grader.py -q
```

Expected: all model and seed tests pass. `d52c72` passes, `kw_only` fails only positional construction, and known-broken fails only `TIMEZONE_CHECK`.

- [ ] **Step 4: Commit the runtime grader**

```bash
git add cases/agentclinic-workshop-01-complaints-board-behavioral cases/manifest.json tests/cases/agentclinic_phase2_helpers.py tests/cases/test_agentclinic_phase2_grader.py
git commit -m "fix(cases): grade Phase 2 models at runtime"
```

Expected: the case directory and manifest contain the same new hash.

### Task 6: Correct Board, Task, and Layout Behavior

**Files:**
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/_contract.py`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/test_phase2_complaints.py`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/grader/layout.json`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/instruction.md`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/workspace/AGENTS.md`
- Modify: `cases/agentclinic-workshop-01-complaints-board-behavioral/workspace/specs/roadmap.md`
- Modify: `cases/manifest.json`
- Modify: `tests/cases/test_agentclinic_phase2_board.py`
- Modify: `tests/cases/test_agentclinic_phase2_grader.py`

**Interfaces:**
- Consumes: Task 5 raw seed observations and the existing HTTP client.
- Produces: outermost complaint-card matching and exact timestamp-date matching with `follow_redirects=False`.

- [ ] **Step 1: Write failing board and layout regressions**

Add fixtures with these assertions:

```python
assert failures == ()  # ISO timestamp with T, plus extra and nested unrelated cards
assert RETURNS_200_CHECK in failures  # 302 to a page that returns 200
assert failures == ()  # .pydantic-ai-harness/spill.json only
assert CARD_DETAIL_CHECK in failures  # two-digit year
```

Assert that a board missing the complaint context fails only the two card checks. Assert that two readable seeds fail only `SEED_COUNT_CHECK`.

- [ ] **Step 2: Implement board and task corrections**

Match one outermost complaint card per readable seed by agent name and text. Ignore nested and unrelated cards. Match the rendered date against the seed timestamp with a four-digit year. Keep redirect following disabled.

Apply the instruction corrections from `b538f21`, remove future-phase scope and the test-writer note, add the layout and `AGENTS.md` pointer, and state that public pytest covers Phase 1 only. Add `.pydantic-ai-harness/**` to layout ignores. Update the case content hash.

- [ ] **Step 3: Operate all Phase 2 case regressions**

```bash
uv run --frozen pytest tests/cases/test_agentclinic_phase2_grader.py tests/cases/test_agentclinic_phase2_board.py -q
```

Expected: all model, seed, board, and layout tests pass.

- [ ] **Step 4: Commit the board and task corrections**

```bash
git add cases/agentclinic-workshop-01-complaints-board-behavioral cases/manifest.json tests/cases/test_agentclinic_phase2_grader.py tests/cases/test_agentclinic_phase2_board.py
git commit -m "fix(cases): correct the Phase 2 board contract"
```

Expected: all known issue 100 false-positive and false-negative fixtures have a passing regression test.

### Task 7: Qualify, Document, and Review the Feature Cycle

**Files:**
- Modify: `docs/specs/2027-01-02-application-sandbox-probe-design.md`
- Modify: `docs/plans/2027-01-02-application-sandbox-probe.md` before closure
- Create: `docs/plans/archive/2027-01-02-application-sandbox-probe.md` at closure
- Modify: `zensical.toml`
- Modify: `docs/research/2026-12-26-ai-dev-workshop-permission.md` only if its qualification record needs a scope correction

**Interfaces:**
- Consumes: all earlier task interfaces and the final case hash.
- Produces: qualification evidence, completed public records, and review evidence for the pull request.

- [ ] **Step 1: Operate the complete automated gate**

```bash
uv run --frozen pytest
uv run --frozen prek run --all-files --show-diff-on-failure
uv run --frozen zensical build --strict --clean
```

Expected: the full unit suite, all hooks, and the strict site build pass. Operate the opt-in real Nono rows with `SATYRN_REAL_NONO=1` and the qualified host profile. Do not treat a skipped row as a pass.

- [ ] **Step 2: Qualify the real baselines**

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-workshop-01-complaints-board-behavioral \
  --host-profile <host-profile.json>
```

Expected: JSON reports `"passed": true`. Known-good passes all checks. Known-broken fails only `test_complaint_gets_own_timezone_aware_timestamp`. Save the command, final case hash, host-profile identity, and output for the pull request. If no qualified host is available, report this as a blocking item rather than claim qualification.

- [ ] **Step 3: Close the records**

Change the spec status to `implemented`. Add every new public page to `zensical.toml`. Change the plan status to `closed`, add a short `## Result` with the evidence and hash, and move the plan to `docs/plans/archive/`. Update every link that points to the old plan path. Rebuild the site after the moves.

- [ ] **Step 4: Commit and start the review loop**

```bash
git add docs zensical.toml
git commit -m "docs(cases): close the application probe cycle"
```

Open a pull request with `Closes #100`, the design and ADR links, the final case hash, qualification evidence, and the red-to-green regression evidence. Use the `pr-review-loop` skill before requesting human review. Record every finding and outcome in the pull request description.

Expected: all findings have an outcome, the required evidence is present, and no success claim exceeds the commands that passed.

## Result

Implementation and review finished on 2027-01-02. The final case hash is `e8f3fd06f46407c20ccdc63e9f70cb3d19f8ac8812e7c1293c50d214ad9f7f27`.

The final full unit suite reported 785 passes and 24 opt-in skips. The separate real Nono run reported 16 passes. The final Phase 2 regression run reported 38 passes. Real qualification returned `"passed": true`, with known-good passing all 13 checks and known-broken failing only the timezone-awareness check. The complete hook gate and strict documentation build passed.

Seven task reviews, one whole-branch review, and the scoped fix re-review completed. The final review findings for distinct outer cards, incomplete seed observations, and operator documentation were fixed and requalified.

Push, pull-request creation, and the PR review loop remain pending human approval. The implementation plan is closed; publication is a separate outward step.
