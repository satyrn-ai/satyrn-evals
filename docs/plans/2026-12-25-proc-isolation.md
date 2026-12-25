# Same-UID proc isolation implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Narrow the `/proc` read grants so a same-UID sandboxed process cannot
read the harness environment through `/proc/<pid>/environ`.

**Architecture:** Replace the `/proc` directory grant with the named Linux
runtime proc entries from the Nono system policy. Keep the Linux GPU driver
entries under `/proc/driver`. Prove the limit with a profile unit test and an
opt-in real Nono behavior row.

**Tech Stack:** Python 3.14, Nono, pytest, Ruff, ty, prek, Zensical.

**Spec:** [Same-UID proc isolation](../specs/2026-12-25-proc-isolation-design.md)

- Status: active
- Date: 2026-12-25
- Issue: [satyrn-evals#33](https://github.com/satyrn-ai/satyrn-evals/issues/33)

## Global Constraints

- Keep the existing runtime process operations.
- Do not grant the `/proc` directory to any phase.
- Keep the Linux GPU driver paths under `/proc/driver`.
- A real Nono skip is not a pass.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for project
  documents.

## Tasks

### Task 1: Narrow the profile grants

**Files:** `src/satyrn_evals/nono/profile.py`

- [x] Step 1: Replace the `/proc` directory grant with the named runtime proc
  entries.
- [x] Step 2: Replace the hardware `/proc` grant with `/proc/driver` when the
  path exists.

### Task 2: Add the regression tests

**Files:** `tests/test_nono_profile.py`, `tests/behavior_matrix.py`

- [x] Step 1: Add a unit test for the runtime proc grants.
- [x] Step 2: Add a real Nono behavior row for `/proc/<harness-pid>/environ`.

### Task 3: Update the documentation and verify

**Files:** `docs/run-evals.md`, `zensical.toml`

- [x] Step 1: Update the isolated path list and the current limits.
- [x] Step 2: Add the spec and plan to `nav`.
- [x] Step 3: Run the tests and quality checks.
