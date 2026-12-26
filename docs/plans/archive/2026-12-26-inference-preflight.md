# Inference preflight implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fail fast when the inference server exits before readiness and add a
`check-inference` command that proves the selected server loads the selected
model before a long trial batch.

**Architecture:** Track the command process exit state on `RunningCommand` so
the readiness loop can detect an early exit without cancelling cleanup. Add a
lightweight `check-inference` command that prepares an inference profile,
starts and stops the server, and reports the load result. Keep `qualify`
model-free.

**Tech Stack:** Python 3.14, Nono, pytest, Ruff, ty, prek, Zensical.

**Spec:** [Inference preflight qualification](../../specs/2026-12-26-inference-preflight-design.md)

- Status: closed
- Date: 2026-12-26
- Issue: [satyrn-evals#77](https://github.com/satyrn-ai/satyrn-evals/issues/77)

## Global Constraints

- Keep `qualify` model-free.
- Keep the upstream and PrismML pins unchanged.
- Preserve server cleanup on early exit, timeout, and cancellation.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for project
  documents.

## Tasks

### Task 1: Fail fast on an early inference server exit

**Files:** `src/satyrn_evals/sandbox/inference.py`,
`src/satyrn_evals/sandbox/process.py`, `src/satyrn_evals/nono/process.py`,
`tests/test_inference.py`

- [x] Step 1: Add a regression test with an immediate runtime error and a
  long readiness timeout. It must fail quickly and include the runtime error.
- [x] Step 2: Track the command process exit state and report an early exit
  from the readiness loop.
- [x] Step 3: Keep timeout, cancellation, and cleanup behavior green.

### Task 2: Add the inference qualification command

**Files:** `src/satyrn_evals/sandbox/inference_check.py`,
`src/satyrn_evals/cli.py`, `tests/test_cli.py`

- [x] Step 1: Add command tests for a successful model load, an unsupported
  model failure, and cleanup.
- [x] Step 2: Add the `check-inference` command with host and model profiles.
- [x] Step 3: Print one JSON result on success and return exit code 1 on a
  load fault.

### Task 3: Update the operator guide and verify

**Files:** `docs/run-evals.md`, `docs/glossary.md`, `zensical.toml`

- [x] Step 1: Document `check-inference` and the early-exit diagnostic.
- [x] Step 2: Add the spec and plan to `nav`.
- [x] Step 3: Run the tests, quality gate, type checks, and strict site build.

## Result

Added `satyrn-evals check-inference` and early inference exit detection. The
selected server load failure now fails at once with its runtime diagnostic.
`qualify` remains model-free. Tests cover early exit, successful model load,
load fault handling, and bad model profile rejection.

Verification on the integration base:

- `pytest -q`: 655 passed, 21 skipped, 34 subtests passed.
- `prek run --all-files --show-diff-on-failure`: passed.
- `ty check --python-platform linux`: passed.
- `zensical build --strict --clean`: passed.
