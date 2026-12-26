# Satyrn Agent eval support plan

**Goal:** Let one eval trial run the `satyrn-agent` coding agent, and keep the
trace, the token usage, and the offload evidence that the harness metrics read.

**Architecture:** `AgentSpec` gains the satyrn-agent command and an
agent-hardware flag. The runtime sandbox starts no inference server for this
agent, sends the model path and the context window on the command line, and
maps the satyrn-agent session events to the Pi trace contract. The host
profile gains an optional `satyrn-agent` toolchain entry.

**Tech Stack:** Python 3.14, unittest, pytest, Nono, Ruff, ty, prek, Zensical,
GitHub CLI.

**Spec:** [Satyrn Agent eval support](../../specs/2026-12-25-satyrn-agent-eval-support-design.md).

- Status: closed
- Date: 2026-12-25
- Issues: #59

## Global Constraints

- Keep Pi as the default agent. A trial without `--agent` runs as it runs now.
- Keep the event names and the payload shapes that the Satyrn Evals harness
  reads. A `model_usage` event holds a `usage` object with `input`, `output`,
  and `totalTokens`. An `offload_evidence` event holds `backend`, `gpu`,
  `model`, and `offload_state` at the top of the payload.
- Change no file below `cases/`. This cycle needs no case-hash approval.
- Use simple-english Strict for all documentation.
- Use the Testing Value Gate. Prove the selection, the sandbox wiring, the
  version probe, and the trace mapping with model-free tests only.

## Review Focus

- The agent phase owns the model and the GPU grants, and the verifier keeps
  its restricted grants.
- Preflight runs `satyrn-agent --version` and stops on another version.
- The trace adapter maps one session event log to the Pi trace contract, and
  it marks the failure state of a tool result.
- Hardware qualifies only when a complete `offload_evidence` event exists.
- The operator guide states the toolchain entry, the version pin, and the
  event location.

## Tasks

- [x] **Task 1: Select the agent.** Add the `--agent` argument, the
      satyrn-agent spec, and the agent-hardware flag.
- [x] **Task 2: Wire the sandbox.** Start no inference server for this agent,
      set `DS4PY_HOME`, `DS4_LIB`, and `DS4_LOCK_FILE`, and pass the model path
      and the context window.
- [x] **Task 3: Pin and probe the version.** Add the `SOURCE.json` pin, the
      optional host-profile toolchain entry, and the version preflight.
- [x] **Task 4: Map the events.** Write the trace from the newest session
      event log, and map the usage event and the offload evidence event.
- [x] **Task 5: Prove the behavior.** Add the model-free tests.
- [x] **Task 6: Record the contract.** Add the specification and the operator
      guide section.
- [x] **Task 7: Verify.** Run the unit tests, the quality gate, and the strict
      site build.

## Result

- `uv run --frozen pytest -q`: 584 passed, 19 skipped, 30 subtests passed.
- `uv run --frozen zensical build --strict --clean`: passed.
- `uv run --frozen prek run --all-files --show-diff-on-failure`: every hook
  passed except `ty check`. `ty check` reports 7 diagnostics on the macOS host
  for the Linux-only `os.pidfd_open` and `signal.pidfd_send_signal` calls. The
  same 7 diagnostics occur on `main` at `e2b7eb7`.
- No live trial ran. A live trial needs a Linux CUDA host with the pinned
  model. The version probe, the `model_usage` event, and the `offload_evidence`
  event come from satyrn-agent pull request 110.
- The plan closed with the cycle pull request for issue #59.
