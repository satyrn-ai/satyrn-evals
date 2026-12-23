# AgentClinic workshop case prototype plan

- Status: closed
- Date: 2026-12-23

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add one approved prototype case for Phase 2 of the AgentClinic workshop.

**Architecture:** The case uses one instruction and one workspace. The
workspace holds a Phase 1 application that the project authored. The hidden
grader checks Phase 1 regression and Phase 2 acceptance. Two baseline overlays
prove the grader without a model.

**Tech Stack:** Python 3.14, FastAPI, Jinja2, Bootstrap 5, pytest, turbohtml,
uv, Zensical.

**Spec:** [agentclinic workshop case design](../../specs/2026-12-23-agentclinic-workshop-case-design.md)

## Global Constraints

- Use the published workshop commit `a744bcca582747fc33fc0ad4e13de7d7d5048de1`.
- Use the existing case environment from the AgentClinic case `uv.lock`.
- Do not change the harness in this cycle.
- Do not commit raw session files or host paths.
- Use simple-english Strict for documentation.

## Review Focus

- A workspace without `models.py` must collect every hidden check. Each check
  must fail as a check result, not as a collection fault.
- A card must show the complaint date in a common format. The check must fail
  when the date is missing.
- A seeded list with a missing `Scope creep never ends.` entry must fail one
  named check.
- A naive timestamp must fail only the timezone check.
- The workspace must not contain the grader canary or hidden tests.

## Tasks

- [x] **Task 1: Add the case directory and workspace.** Create
  `cases/agentclinic-workshop-01-complaints-board/` with `case.yaml`,
  `instruction.md`, `provenance.json`, and the workspace. The workspace holds
  the workshop specs and a clean Phase 1 application.
- [x] **Task 2: Add the hidden grader.** Add `grader/_contract.py`,
  `grader/test_phase1_home.py`, `grader/test_phase2_complaints.py`,
  `grader/expected.json`, `grader/layout.json`, and `grader/canary`.
- [x] **Task 3: Add the baselines.** Add `baseline/known-good/` with
  `models.py`, `app.py`, and `templates/complaints.html`. Add
  `baseline/known-broken/` with the same files and a naive timestamp.
- [x] **Task 4: Approve the case and add the records.** Add the case hash to
  `cases/manifest.json`. Add the design, plan, and research note. Add the new
  pages to `zensical.toml`.
- [x] **Task 5: Verify.** Run the fixture proof, the test suite, the strict
  site build, and the quality gate. Record the results in this plan.

## Result

- `uv run --frozen pytest -q`: 455 passed, 53 skipped, 26 subtests passed.
- `uv run --frozen zensical build --strict --clean`: passed.
- `uv run --frozen satyrn-evals qualify --case
  agentclinic-workshop-01-complaints-board --host-profile <local-profile>`:
  `{"case": "agentclinic-workshop-01-complaints-board", "passed": true}`.
  The local profile used the local model digest. The command used a temporary
  local pin override, and the repository restored the pinned digest after the
  proof.
- `uv run --frozen satyrn-evals run --case
  agentclinic-workshop-01-complaints-board --provider nono --host-profile
  <local-profile> --runs 1`: one exploratory trial. The trial was mechanically
  valid and passed all 13 checks. It had 12 turns, 16 tool calls, and a duration
  of 335.9 seconds. The command used the temporary local pin override and
  restored the pinned digest after the run.
- `uv run --frozen prek run --all-files`: all hooks passed except `ty check`.
  `ty check` reports Linux-only `os.pidfd_open` and `signal.pidfd_send_signal`
  members on the Darwin host. The failure is outside the new case files.
- The Testing Value Gate found no new harness unit test. The case grader
  checks, the fixture proof, and the exploratory trial are the direct checks.
