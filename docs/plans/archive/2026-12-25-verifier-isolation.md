# Verifier isolation implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Run the agent application and hidden tests in separate sandboxes so
trusted grading cannot be subverted by application code.

**Architecture:** Add a required HTTP test interface to the case record. Add an
application sandbox phase with only a workspace copy, a temporary directory, the
Python toolchain, and one loopback port. Start the application per check in its
own sandbox and stop it after the verifier pytest check. Move the case grader
from in-process imports and template rendering to HTTP and static source
parsing.

**Tech Stack:** Python 3.14, Pydantic, Nono, pytest, FastAPI, httpx, Ruff, ty,
prek, Zensical.

**Spec:** [Verifier isolation for trusted grading](../../specs/2026-12-25-verifier-isolation-design.md)

- Status: closed
- Date: 2026-12-25
- Issue: [satyrn-evals#29](https://github.com/satyrn-ai/satyrn-evals/issues/29)

## Global Constraints

- Keep the public record schema at version 5.
- Keep the proof and trial verifier construction shared.
- Do not grant the application sandbox the verifier root or the hidden grader
  directory.
- Do not execute agent templates in the verifier process.
- Keep the existing exit-code taxonomy for check pass, check failure, timeout,
  and sandbox fault.
- Keep the case manifest and case hash consistent after the case change.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for project
  documents.

## Tasks

### Task 1: Add the case test interface model

**Files:** `src/satyrn_evals/cases/model.py`,
`src/satyrn_evals/cases/case.schema.json`, `tests/cases/conftest.py`,
`tests/cases/test_model.py`, and `cases/agentclinic-01-home-page/case.yaml`.

- [x] Step 1: Add an `Interface` model with a nonempty `command` tuple. Require
  a `{port}` placeholder. Add the required `interface` field to `CaseSpec`.
- [x] Step 2: Add model tests for a missing command, an empty token, and a
  missing `{port}` placeholder.
- [x] Step 3: Regenerate `case.schema.json` and add the interface to the test
  case and the AgentClinic case. Update the manifest hash.

### Task 2: Add the application sandbox phase

**Files:** `src/satyrn_evals/sandbox/profile.py`,
`src/satyrn_evals/nono/profile.py`, and `tests/test_nono_profile.py`.

- [x] Step 1: Add the `application` phase and an `application_port` input to
  `ProfileRequest`.
- [x] Step 2: Build the application profile with the workspace copy, application
  temporary directory, Python toolchain, and one loopback port. Add the same
  loopback port to the verifier profile.
- [x] Step 3: Add profile tests that prove the application grants exclude the
  verifier root and the hidden grader path.

### Task 3: Extend the shared verifier trees and requests

**Files:** `src/satyrn_evals/runtime/verifier.py`,
`src/satyrn_evals/runtime/sandbox.py`,
`src/satyrn_evals/cases/fixture.py`, and `tests/test_verifier_trust.py`.

- [x] Step 1: Extend `VerifierPaths` and `verifier_paths()` with the
  application workspace copy, temporary directory, and profile path.
- [x] Step 2: Add the application command substitution, environment, and request
  builder. Add `SATYRN_APPLICATION_URL` to the verifier environment.
- [x] Step 3: Start the application per check, run the verifier check, and stop
  the application in a `finally` block. Apply the same path to the proof.
- [x] Step 4: Update the proof and trial equality tests for the application
  request, profile, and tree.

### Task 4: Migrate the AgentClinic grader

**Files:** `cases/agentclinic-01-home-page/grader/_contract.py` and
`cases/agentclinic-01-home-page/grader/test_phase1_home.py`.

- [x] Step 1: Replace the in-process `TestClient` with an HTTP client that uses
  `SATYRN_APPLICATION_URL` and waits for a bounded time.
- [x] Step 2: Replace the app import check with the FastAPI OpenAPI document.
- [x] Step 3: Replace template rendering with static source parsing. Remove the
  Jinja2 template execution and the in-process template hook.
- [x] Step 4: Run the offline real-case tests for the known-good baseline, the
  known-broken baseline, and the inline and minimal submissions.

### Task 5: Add hostile application regressions and update the suite

**Files:** `tests/test_verifier_trust.py`, `tests/behavior_matrix.py`,
`tests/attempt_helpers.py`, `tests/cases/test_agentclinic_case.py`, and the
affected tests.

- [x] Step 1: Update the fake runner and test helpers for application start and
  stop.
- [x] Step 2: Add the profile isolation, hidden grader read, early exit, and
  request-order regressions.
- [x] Step 3: Update the affected request counts, profile assertions, and
  offline case helpers.

### Task 6: Update the project documentation

**Files:** `docs/run-evals.md`, `zensical.toml`, and the eval case format
design.

- [x] Step 1: Describe the application sandbox, the HTTP test interface, and the
  new case field in the operator guide.
- [x] Step 2: Remove the `#29` current limit. Keep the `#33` limit.
- [x] Step 3: Add the spec and plan to `nav` in `zensical.toml`.
- [x] Step 4: Run the Satyrn Evals tests, quality gate, and strict site build.

## Result

Closed on 2026-12-26. Each expected check starts the application in its own
application sandbox, starts the hidden tests in the verifier sandbox, and
stops the application through the shared `run_with_application()` helper.
The application profile grants only the application workspace copy, the
application temporary directory, the Python toolchain, and one loopback port.
The hidden grader tree stays outside the application grants. The AgentClinic
grader uses the HTTP test interface and static source parsing, and it does
not import application code or render agent templates. The case manifest
holds the updated case hash.

Direct evidence:

- `uv run --frozen pytest -q` passed 622 tests, 20 skipped, and 34 subtests after the merge with `main` at `0ba3714`.
- `uv run --frozen zensical build --strict --clean` reported no issues.
- `uv run --frozen prek run --all-files --show-diff-on-failure` passed every hook
  except `ty check`, which reports 7 diagnostics for `os.pidfd_open` and
  `signal.pidfd_send_signal`. The base `598c1b0` reports the same 7
  diagnostics in the same call sites. Issue #79 owns that correction.
- The manifest holds the case hash
  `f26d8d990ac09d10d343eab3623d63d9b37cd31808e014e0e2c3625518cf1809` after
  Roche review fixes and the merge with `main` that includes the pytest 9.0.3 case lock bump (#48). A human reviewer must still approve this hash before merge.
