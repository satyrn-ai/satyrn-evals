# Darwin Metal build for pinned llama.cpp

- Status: closed
- Issue: [#38](https://github.com/satyrn-ai/satyrn-evals/issues/38)
- Spec: [Nix build for pinned llama.cpp](../../specs/2026-12-15-llama-cpp-b9190-nix-design.md)

## Goal

Build and expose the pinned llama.cpp server with Metal on Darwin. Keep the
Linux CUDA path unchanged. Give a macOS operator accurate qualification and
trial instructions.

## Constraints

- Read the source pin and backend flags from `src/satyrn_evals/SOURCE.json`.
- Use the locked nixpkgs input and Apple SDK 27.0.
- Do not download or build a second server executable.
- Do not change the model, case, harness pins, or Bonsai code.
- Use direct build evidence instead of a test for static Nix configuration.
- Do not claim a real qualification or trial without running one.

## Task 1: Select the host backend

Modify `nix/llama-cpp-b9190.nix` and `devenv.nix`.

1. Select the CUDA standard environment and dependencies only on Linux.
2. Select the standard Darwin environment and Apple SDK 27.0 only on Darwin.
3. Convert the host backend flag from `SOURCE.json` into a CMake argument.
4. Keep the existing CUDA architecture, compatibility patch, and common build
   options.
5. Expose the same package through `PATH` and `SATYRN_LLAMA_SERVER`.
6. Build the shell on `aarch64-darwin` and record the version, store path, and
   Metal device evidence.

## Task 2: Update the operator records

Modify `docs/run-evals.md` and
`docs/research/2026-12-13-macos-metal-gate.md`.

1. Add macOS prerequisites and server identity commands to the operator guide.
2. Name the pinned model digest and the host profile values.
3. Tell the operator to qualify the case before a trial.
4. Point the historical Metal record to the operator guide.
5. State that the historical weights fail the current pinned-model check.

## Task 3: Close the cycle

1. Run the complete static gate, the unit tests, and `git diff --check`.
2. If the base inference fixture fails on Darwin, make its fake server emit
   Metal evidence on Darwin and retain CUDA evidence on Linux. Keep the
   production readiness checks unchanged.
3. Compare the Linux-only derivation configuration with the base revision.
4. Commit behavior separately from documentation and mechanical formatting.
5. Push the branch and open a pull request with base `eval-harness-docs`.
6. Run the PR review loop and record its evidence.
7. Close and archive this plan with the verified result and open limits.

## Result

Closed on 2026-12-19. The branch resolved conflicts with `main` on 2026-12-22.
Commit `9dea848` added the Darwin Metal package path and retained the Linux CUDA
path. The locked nixpkgs supplied Apple SDK 27.0 without a lock update.

On `aarch64-darwin`, `devenv shell -- llama-server --version` printed:

```text
version: 9190 (b64739ea393b3c9d07cc9907e0a611f707838051)
built with Clang 21.1.8 for Darwin arm64
```

`PATH` and `SATYRN_LLAMA_SERVER` named
`/nix/store/5aiw960s91kdabpq2fwd12f490fnz0sp-llama-cpp-b9190/bin/llama-server`.
The shell used the Apple SDK 27.0 store path. `llama-server --list-devices`
reported `MTL0: Apple M5 Max`. The Metal library linked Foundation, Metal, and
MetalKit.

A Linux attribute evaluation retained `GGML_CUDA=ON`, CUDA architecture 86, the
three CUDA build inputs, the CUDA compiler, and the driver runtime hook. No
Linux build ran on the Darwin host.

The first full suite exposed seven inference fixture failures on the PR #32
base and on this branch. The fake server now emits Metal evidence on Darwin and
retains CUDA evidence on Linux. The focused module then passed 16 tests. On the
rebased branch, the final suite passed 463 tests with 18 skips.

The complete prek gate passed all hooks on the Linux CI target. On this Darwin
host, `ty` reports the existing Linux-only `pidfd` attributes in
`nono/cgroup.py` and `nono/process.py`; `ty check --python-platform linux`
passed. `git diff --check` passed. The operator guide names the pinned model
digest and the qualification step. The historical Metal record identifies its
different weights.

No real qualification or trial ran. The pinned model digest is absent on this
host, and the Nono command-cgroup preflight currently requires Linux. This
cycle verified the package, the unit tests, and the operator documentation. It
did not prove a real macOS trial.
