# AgentClinic Three-Engine Spike Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

- Status: closed

## Result

- Completed: 2026-12-10
- Verification: 24 AgentClinic tests, four calculator tests, grader
  qualification, Harbor lint, JSON and Python syntax, nested public-schema
  validation, raw-artifact hashes, documentation checks, sensitive-content
  scan, and whitespace checks passed after PR review fixes.
- Custom trial: `custom-20261210T193958Z-2b3d79`, four checks passed.
- Pydantic trial: `pydantic-evals-20261210T212212Z-f4b4ec`, four checks
  passed.
- Harbor trial: `harbor-agentclinic-harbor-final`, four checks passed and no
  out-of-layout files.
- Walkthrough: `docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md`.
- Evidence: `spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json`.
- Limit: one exploratory sample per engine, without Fence or an identical
  Docker security profile. No comparative or adoption claim.

**Goal:** Run the mellum-worker AgentClinic Easy phase 1 task with Pi through custom, Pydantic Evals, and Harbor engines behind one Satyrn public task and trial contract.

**Architecture:** Import the pinned Easy suite without modification. Put workspace preparation, the joined instruction, hidden grading, and public records in shared modules. Keep each engine adapter responsible only for orchestration and conversion into the common record. Use the same Docker image and resource boundary for this exploratory mechanics screen; Fence remains a separate adoption gate.

**Tech Stack:** Python 3.14, Pi 1.6.1, Docker, Pydantic Evals 2.80.0, Harbor 0.28.0, pytest, uv.

**Protocol:** `docs/research/2026-12-10-objective-eval-framework-comparison.md`. This is an exploratory screen, not a product spec or framework decision.

## Global Constraints

- Use Pi for every agent trial. Do not include `satyrn-agent`.
- Use mellum-worker commit `f6e5f48a706b8e98e74d82e526c1934f022e169a` and its MIT license.
- Join `mission.md`, `roadmap.md`, `tech-stack.md`, and `prompts/01.md` in that order.
- Grade all four IDs in `expected.json`. Keep grader files outside the agent workspace.
- Require the known-good fixture to pass and the known-broken fixture to fail before agent trials.
- Use `openrouter/qwen/qwen3.8-27b` with reasoning off, Pi 1.6.1, and the same Docker resource limits in every engine.
- Produce the same public `result.json` fields in every engine. Keep framework-specific records separate.
- Run one trial per engine. Do not make a comparative performance or adoption claim.
- Do not change the protocol gates, weights, or sample counts after seeing results.

## Review Focus

- Hidden grader files must not enter the agent workspace; Task 1 tests workspace copying and Task 2 inspects the prepared workspace.
- A missing expected test ID must produce a failed check rather than a false pass; Task 1 tests this behavior.
- Agent failure must remain distinct from grader failure and stopped status; Task 2 tests public status mapping.
- Pydantic and Harbor types must not leak into the public record; Tasks 3 and 4 test conversion to the shared schema.
- An agent can pass while violating the workspace file policy; Task 1 tests allowlist enforcement separately from test success.

## Task 1: Import and Qualify the Shared AgentClinic Task

**Files:**
- Create: `spikes/2026-12-10-agentclinic-three-engine/suite/` from the pinned upstream Easy suite
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/task.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/agentclinic/grading.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/tests/test_task.py`
- Create: `spikes/2026-12-10-agentclinic-three-engine/Dockerfile`

**Interfaces:**
- Produces: `load_instruction() -> str`, `expected_ids() -> list[str]`, `prepare_workspace(destination: Path, fixture: str = "base") -> None`, and `grade_workspace(workspace: Path, artifacts: Path) -> dict`.

- [ ] Write failing tests for exact prompt order, four expected IDs, hidden-grader exclusion, the single known-broken template difference, missing-ID failure, and workspace allowlist enforcement.
- [ ] Run `python3 -m unittest discover -s tests -v`; confirm import or assertion failures because the package does not exist.
- [ ] Copy the pinned suite and license, then implement the smallest task and grading modules. Mount the hidden grader read-only at `/grader_tests`; run each expected ID independently with network disabled.
- [ ] Run the unit tests and build `satyrn-agentclinic-spike:latest`.
- [ ] Run `python3 -m agentclinic.qualify`; record all four known-good checks passing and `test_home_html_element_declares_english_language` failing for known-broken.
- [ ] Commit `test(spike): qualify AgentClinic task contract` with the fixture, tests, implementation, and qualification evidence.

## Task 2: Establish the Custom Pi Trial and Public Record

**Files:**
- Create: `agentclinic/attempt.py`
- Create: `agentclinic/sandbox.py`
- Create: `agentclinic/custom_engine.py`
- Modify: `tests/test_task.py` or create `tests/test_attempt.py`
- Create: `runs/` outside Git for raw artifacts

**Interfaces:**
- Consumes: Task 1 workspace and grading functions.
- Produces: `prepare_attempt(engine: str) -> Attempt`, `run_pi(attempt: Attempt) -> int`, and `write_public_record(attempt: Attempt) -> dict` with `schema_version`, `engine`, `task`, `status`, `agent`, `model`, `checks`, `artifacts`, and `timing`.

- [ ] Write failing tests for agent-exit, grader-exit, timeout, and check-failure status mapping and for the absence of engine-specific types in serialized public records.
- [ ] Run the focused tests and confirm failure before implementation.
- [ ] Implement the Pi subprocess command and custom orchestration. Preserve stdout JSONL, stderr, native session data, grader logs, timing, and workspace artifacts.
- [ ] Run unit tests, then `python3 -m agentclinic.custom_engine` for one Pi trial.
- [ ] Inspect the trace, workspace, four check results, and public record. Commit `feat(spike): run AgentClinic through custom engine` with source and sanitized evidence.

## Task 3: Run the Same Public Task Through Pydantic Evals

**Files:**
- Create: `agentclinic/pydantic_engine.py`
- Create: `tests/test_pydantic_engine.py`

**Interfaces:**
- Consumes: `Attempt`, `prepare_attempt`, `run_pi`, `grade_workspace`, and `write_public_record`.
- Produces: one Pydantic report and the same public `result.json` schema as the custom engine.

- [ ] Write a failing test showing that the Pydantic evaluator converts its result into shared check fields without Pydantic objects in the public JSON.
- [ ] Run the test and confirm failure before implementation.
- [ ] Implement the `Case`, task function, and evaluator around the shared attempt functions. Use `task_timeout=600` and preserve partial artifacts on errors.
- [ ] Run unit tests, then `uv run --no-project --with pydantic-evals==2.80.0 python -m agentclinic.pydantic_engine` for one Pi trial.
- [ ] Compare the public record with the custom schema and inspect the Pydantic report. Commit `feat(spike): add Pydantic AgentClinic engine`.

## Task 4: Run the Same Public Task Through Harbor

**Files:**
- Create: `harbor/agentclinic/task.toml`, `harbor/agentclinic/environment/`, and `harbor/agentclinic/tests/`
- Create: `agentclinic/harbor_record.py`
- Create: `tests/test_harbor_record.py`

**Interfaces:**
- Consumes: the same suite, instruction, expected IDs, Docker image, and public record schema.
- Produces: native Harbor job records and a converted public `result.json`.

- [ ] Write a failing converter test using a small native Harbor result fixture. Assert check mapping, timing, status, and removal of Harbor configuration objects from the public record.
- [ ] Run the converter test and confirm failure before implementation.
- [ ] Generate the Harbor instruction and hidden verifier from the shared suite. Use `environment_mode = "separate"`, the same expected-ID grading script, and matching timeouts.
- [ ] Run `harbor lint`, then one `harbor run` trial with Pi 1.6.1 and the pinned model.
- [ ] Convert and inspect the public record. Commit `feat(spike): add Harbor AgentClinic engine`.

## Task 5: Publish the Walkthrough and Close the Exploratory Screen

**Files:**
- Create: `docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md`
- Create: `spikes/2026-12-10-agentclinic-three-engine/README.md`
- Create: `spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json`
- Modify: PR 17 body
- Move: this plan to `docs/plans/archive/` with status `closed` and a Result section

**Interfaces:**
- Consumes: all retained unit-test, qualification, and one-trial evidence.

- [ ] Compare the three public records and record failures without changing the protocol.
- [ ] Document bootstrap, fixture, grader qualification, one trial per engine, record inspection, limits, and raw artifact retention.
- [ ] Run the complete unit suite, grader qualification, Harbor lint, JSON and Python syntax checks, documentation checks, sensitive-content scan, and `git diff --check`.
- [ ] Commit `docs(research): record AgentClinic three-engine walkthrough`, update PR 17, and request protocol-focused review.
