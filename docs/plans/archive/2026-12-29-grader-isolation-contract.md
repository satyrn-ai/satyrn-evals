# Grader isolation and contract corrections implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Remove workspace code execution from trusted pytest for the
complaints-board cases and Medium r2, and correct the Medium r2 grader contract.

**Architecture:** Read workspace source files as data with `ast` and use the
shared HTTP test interface for runtime page and route checks. Keep the
application code in the application sandbox. Extend the shared verifier and
fixture tests for hostile model code and contract cases. Correct the Medium r2
date matcher, redirect behavior, and seed and ID checks.

**Tech Stack:** Python 3.14, Pydantic, Nono, pytest, FastAPI, httpx, Ruff, ty,
prek, Zensical.

**Spec:** [Grader isolation and contract corrections](../../specs/2026-12-29-grader-isolation-contract-design.md)

- Status: closed
- Date: 2026-12-29

## Global Constraints

- Do not import or execute workspace modules in trusted pytest.
- Do not execute Jinja2 templates in the trusted verifier.
- Keep the verifier and application sandbox grants unchanged.
- Keep the original Medium r2 prompts and the known-good and known-broken
  baselines unchanged.
- Keep the public record and case schemas unchanged.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for project
  documents.
- Keep raw evidence outside Git.

## Tasks

### Task 1: Add focused failing tests for isolation and contract behavior

**Files:** `tests/cases/test_agentclinic_phase2_grader.py`,
`tests/cases/test_agentclinic_medium_grader.py`, and
`tests/test_verifier_trust.py`

- [x] Step 1: Add an isolation regression where a hostile `models.py` tries to
  write a marker in the verifier workspace and stop pytest with exit code 0.
- [x] Step 2: Add a Medium r2 fixture matrix with named ID factories, keyword
  seeds, appended seeds, unique stable IDs, route loss, later regressions, and
  negative fixtures.
- [x] Step 3: Add correct and incorrect ISO date fixtures and a redirect status
  fixture.
- [x] Step 4: Run the focused tests and record the expected failures.

### Task 2: Migrate the complaints-board grader to data reads and HTTP

**Files:** `cases/agentclinic-workshop-01-complaints-board/grader/_contract.py`,
`cases/agentclinic-workshop-01-complaints-board/grader/test_phase2_complaints.py`,
and all derived complaints-board grader copies.

- [x] Step 1: Replace `load_models` with AST helpers for the model class,
  positional construction, fresh timezone-aware timestamp, and seeds.
- [x] Step 2: Replace runtime model assertions in the phase 2 checks with the
  helpers and HTTP checks.
- [x] Step 3: Copy the corrected grader to every derived complaints-board case.
- [x] Step 4: Run the complaints-board and derived case tests.

### Task 3: Correct the Medium r2 grader contract

**Files:** `cases/agentclinic-medium-r2/grader/_contract.py`,
`cases/agentclinic-medium-r2/grader/test_phase2_board.py`,
`cases/agentclinic-medium-r2/grader/test_phase4_resolve_reopen.py`, and
`tests/cases/test_agentclinic_medium_grader.py`

- [x] Step 1: Remove model imports and replace the runtime model checks with
  dataclass, field, timestamp, ID, status, and seed data checks plus HTTP
  checks.
- [x] Step 2: Fix the ISO date matcher and disable redirect following by
  default.
- [x] Step 3: Add the broader fixture matrix and keep the known-good and
  known-broken proof tests separate.
- [x] Step 4: Run the Medium r2 tests.

### Task 4: Update hashes and prove qualification

**Files:** `cases/manifest.json`

- [x] Step 1: Recompute and update the content hash of every changed case.
- [x] Step 2: Run `satyrn-evals qualify` for each affected case on a qualified
  host.
- [x] Step 3: Run the full pytest suite, the quality gate, and the strict
  Zensical build.
- [x] Step 4: Update the plan result and move the plan to the archive.

## Result

The complaints-board grader and every derived complaints-board case now read
workspace files as data and use the HTTP interface. The Medium r2 grader uses
the same isolation and applies the documented dataclass, `__post_init__`, UTC
timestamp, ID, status, seed, ISO date, and redirect rules. The original Medium
r2 prompts and baselines stay unchanged.

All 15 affected cases passed `qualify` on a generated host profile. The full
pytest suite passed with 828 tests and 22 skips. The quality gate and the strict
Zensical build passed. This branch did not run model inference or a regrade.
