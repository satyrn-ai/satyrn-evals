# Prompt sequence plan

**Goal:** Let one case run an ordered prompt sequence in one agent session and
keep the evidence for each prompt.

**Architecture:** The case format gains one prompt input. The loader reads the
ordered prompt files, the trial writes each prompt to the artifacts, and the
agent spec owns the sequence command contract. The runtime sandbox runs one
command for each prompt, keeps one Pi session, and combines the response
traces. The sandbox policy and the operator guide state the rules.

**Tech Stack:** Python 3.14, Pydantic, Pydantic Evals, unittest, pytest, Nono,
Ruff, ty, prek, Zensical, GitHub CLI.

**Spec:** [Prompt sequence policy](../../specs/2026-12-25-prompt-sequence-policy-design.md)
and [ADR 0005](../../adr/0005-keep-sequence-runs-extension-free-and-non-interactive.md).

- Status: closed
- Date: 2026-12-25
- Issues: #60

## Global Constraints

- Keep the host profile, the model profile, the public record schema, and the
  existing case files unchanged.
- A single-prompt case keeps its command, its artifacts, and its content hash.
- Do not add a timeout field or a permission field to the case record.
- Use simple-english Strict for all documentation.
- Use the Testing Value Gate. Prove the loader order, the session reuse, the
  trace combination, and the stop rule with model-free tests only.

## Review Focus

- `inputs` accepts exactly one of `instruction` or `prompts`.
- The Pi commands of one sequence share one session directory and session id.
- The trial keeps each prompt and each response trace, and the combined trace
  is the file that the metrics reader reads.
- The sandbox disables skills, extensions, prompt templates, context files,
  themes, approvals, and MCP for every trial.
- The operator guide shows how to author a sequence case.

## Tasks

- [x] **Task 1: Add the prompt input.** Extend `Inputs`, the case schema, and
      the loader with the ordered prompt directory and its empty-file rules.
- [x] **Task 2: Add the sequence command contract.** Extend `AgentSpec` with
      the sequence commands, the shared Pi session, and the combined digest.
- [x] **Task 3: Run the sequence in the trial.** Write the prompt artifacts,
      run one command for each prompt, stop at the first fault, and combine the
      traces.
- [x] **Task 4: Prove the behavior.** Add the model-free sequence tests.
- [x] **Task 5: Record the policy.** Add the specification, ADR 0005, the
      glossary term, and the operator-guide section.
- [x] **Task 6: Verify.** Run the unit tests, the quality gate, and the strict
      site build.

## Result

- `uv run --frozen pytest -q`: 575 passed, 19 skipped, 32 subtests passed.
- `uv run --frozen zensical build --strict --clean`: passed.
- `uv run --frozen prek run --all-files --show-diff-on-failure`: every hook
  passed except `ty check`. `ty check` reports 7 diagnostics on the macOS host
  for the Linux-only `os.pidfd_open` and `signal.pidfd_send_signal` calls in
  `src/satyrn_evals/nono/cgroup.py`, `src/satyrn_evals/nono/process.py`, and
  `tests/test_nono_cgroup.py`. The same 7 diagnostics occur on `main` without
  this change.
- Direct check on a real Pi: two Pi 1.12.0 invocations in one workspace with
  `--session-dir`, `--session-id eval`, and the local `deepseek/deepseek-flash`
  model. The first prompt gave the number `4173`. The second prompt answered
  `4173`, and one session file held both turns. The pinned Pi 1.10.0 source
  opens an existing session with the exact id, the session directory, and the
  workspace. This cycle proves the sequence command contract with model-free
  tests, so it holds no opt-in real-Pi test.
- The plan closed with the cycle pull request for issue #60.
