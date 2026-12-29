# NVIDIA GPU architectures implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build one pinned Linux `llama-server` with CUDA targets 80, 86, 89, 90, and 120a, and record the build measurement. The real Ada and Ampere trials move to a follow-up issue.

**Architecture:** The Linux derivation sets one explicit CUDA architecture list. The public record schema stays at version 5. The operator guide keeps two separate lists: the compiled CUDA targets and the GPUs that a real trial verified. A research note records the build measurement. This cycle completes no real trial, so the trial-verified GPU list is empty.

**Tech Stack:** Nix, devenv, CUDA 13.5, llama.cpp `b9190`, Nono, Python 3.14, satyrn-evals, Zensical, prek, pytest.

**Spec:** [NVIDIA GPU architectures design](../../specs/2026-12-29-nvidia-gpu-architectures-design.md)

- Status: closed
- Date: 2026-12-29
- Issue: [satyrn-evals#87](https://github.com/satyrn-ai/satyrn-evals/issues/87)

## Global Constraints

- Set the Linux value to `-DCMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real` in `nix/llama-cpp-b9190.nix`.
- Keep `llama-server --version` output with build `9190` and commit prefix `b64739e`.
- Keep the public record schema at version 5. Do not add a structured GPU field.
- Keep the 24 GB VRAM floor. Do not add targets older than 80 and do not add AMD GPUs.
- Do not change the model, case, agent, or inference pins.
- Do not change `src/satyrn_evals/sandbox/hardware.py`. List the stale RTX 3090 check as a proposed issue in the pull request description.
- Do not commit raw trial evidence or large local evidence directories. Follow ADR 0006 and put sanitized excerpts in the research note.
- Use NVIDIA driver branch R580 or later (version 580 or later) for CUDA 13 minor version compatibility. The pinned CUDA 13.5 toolkit matches branch R620, and its new features need R620 or later.
- A comparison must use one GPU model. Different GPU architectures can give different output and different times, also at temperature 0.
- Use ASD-STE100 Simplified Technical English, Issue 9, Strict mode for all project documents.
- Apply the Testing Value Gate. Do not add automated tests for static Nix configuration or documentation. Use direct build, trial, quality-gate, and documentation-build evidence.

## Review Focus

- The new build has device code for every required target and PTX for target 80. Check `cuobjdump --list-elf` and `cuobjdump --list-ptx` in Task 1.
- The Ada trial record does not name the GPU in `sandbox.hardware.offload_evidence`. Stop the deferred trial and do not claim support in Task 2.
- The Ampere regression trial fails the CUDA offload check on the new binary. Stop and do not merge in Task 3.
- The trial stops before inference and has an empty `sandbox.hardware.offload_evidence`. Do not use that record as GPU support in Task 2 or Task 3.
- The guide lists a GPU that has no completed real trial, or the compiled target list and the trial-verified GPU list merge into one list. Keep the two lists separate in Task 4. This cycle lists no trial-verified GPU.

---

### Task 1: Set the Linux CUDA targets and measure the build

**Files:**
- Modify: `nix/llama-cpp-b9190.nix`

**Interfaces:**
- Consumes: the CUDA target value in the design spec and the existing pinned derivation.
- Produces: one `llama-cpp-b9190` package for `x86_64-linux` with CUDA targets 80, 86, 89, 90, and 120a and PTX for 80.
- Produces: the version output, `cuobjdump` target lists, build time, output size, closure size, and `libggml-cuda.so` size for Task 2.
- Ruling: the measurement uses a fresh `nix build --impure --no-link --print-out-paths --expr ...` timed with the shell `time` builtin. The `--rebuild` command fails for a derivation that is not in the store yet. The `cuobjdump` tool is the CUDA 13.2 tool at `/usr/local/cuda/bin/cuobjdump` in the pod image because Nixpkgs CUDA 13.5 has no `cudaPackages.cuobjdump` attribute.

- [x] **Step 1: Record the baseline on a Linux x86_64 host before the edit**

Use the existing derivation in the worktree before the flag change. Use the
same host and local Nix store for the baseline and the changed build.

```bash
cd /path/to/satyrn-evals/.worktrees/nvidia-gpu-architectures-87
/usr/bin/time -p nix build --impure --no-link --rebuild --expr '
let
  pkgs = import (builtins.getFlake "github:NixOS/nixpkgs/5d2b81a7a3be3e2f832879028e4d60abbf58e9a0") {
    system = "x86_64-linux";
    config.allowUnfree = true;
  };
in
pkgs.callPackage ./nix/llama-cpp-b9190.nix {}
'
devenv shell -- llama-server --version
devenv shell -- sh -c '
package="${SATYRN_LLAMA_SERVER%/bin/llama-server}"
printf "package=%s\n" "$package"
du -sb "$package"
nix path-info -S "$package"
stat -c "%s %n" "$package/lib/libggml-cuda.so"
'
```

Record the elapsed time from `/usr/bin/time -p`, the output path, the output
size, the closure size, and the `libggml-cuda.so` size. Keep these values for
Task 2.

- [x] **Step 2: Inspect the baseline CUDA targets**

Use `cuobjdump` from the pinned `cuda_nvcc` package. If it is not on `PATH`,
run it through `nix shell` with `pkgs.cudaPackages.cuda_nvcc`.

```bash
cuobjdump --list-elf "$package/lib/libggml-cuda.so"
cuobjdump --list-ptx "$package/lib/libggml-cuda.so"
```

Expected: only target 86 device code and PTX. Record the output for comparison.

- [x] **Step 3: Set the target list in `nix/llama-cpp-b9190.nix`**

Replace the Linux flag:

```nix
"-DCMAKE_CUDA_ARCHITECTURES=86"
```

with:

```nix
"-DCMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real"
```

Keep the Darwin branch and every other flag unchanged.

- [x] **Step 4: Build the changed package and record the sizes**

Run the same timed build and size commands from Step 1 on the changed file.
Run the same `cuobjdump --list-elf` and `cuobjdump --list-ptx` commands from
Step 2.

Expected:

- `llama-server --version` shows build `9190` and commit prefix `b64739e`.
- `cuobjdump --list-elf` shows device code for targets 80, 86, 89, 90, and
  120a.
- `cuobjdump --list-ptx` shows PTX for target 80.
- No other target appears.

Compute and keep the increase in build time, output size, closure size, and
`libggml-cuda.so` size for Task 2.

- [x] **Step 5: Commit the Nix change**

```bash
git diff --check
git add -- nix/llama-cpp-b9190.nix
git commit -m "build(gpu): add common NVIDIA CUDA targets"
```

### Task 2 (deferred): Operate the real Ada trial

This task is not part of this cycle. The cycle reduced its scope to the build
change and the documentation, so no real trial operated. The follow-up issue
owns this task. The checkbox stays open until the real trial completes. Do not
claim Ada support before then.

**Files:**
- Modify: `docs/research/2026-12-29-nvidia-gpu-architectures-build.md`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: the package, version output, target lists, and size and time values from Task 1.
- Produces: the Ada `qualify` and `run` evidence, the exact Ada GPU model string, and the research note for Task 3 and Task 4.

- [ ] **Step 1: Prepare the Ada host**

Use a Linux `x86_64` host with an NVIDIA L4 or RTX 4090, cgroup v2, the host
driver library at `/run/opengl-driver/lib`, and a valid host and model profile.
Check out the branch and enter the devenv shell. Record:

```bash
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
devenv shell -- llama-server --version
```

Expected: the GPU is an Ada device with 24 GB or more of VRAM, and
`llama-server --version` shows `9190` and `b64739e`.

- [ ] **Step 2: Generate the host and model profiles**

Use an absolute model path. Do not put the weights or profiles in the
repository.

```bash
uv run --frozen satyrn-evals host-profile \
  --output /root/host-profile.json

uv run --frozen satyrn-evals model-profile \
  --model-id qwen3.8-27b \
  --model-path <absolute-model-path> \
  --context-window 32768 \
  --output /root/model-profile.json
```

Expected: the commands write the profiles and return exit code 0.

- [ ] **Step 3: Operate `qualify` and `run` on the Ada host**

```bash
uv run --frozen satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile /root/host-profile.json

uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile /root/host-profile.json \
  --model-profile /root/model-profile.json \
  --run-root /root/runs
```

Expected: `qualify` prints
`{"case": "agentclinic-01-home-page", "passed": true}` and returns exit code
0. `run` prints one absolute `result.json` path and returns exit code 0.

- [ ] **Step 4: Make sure that the Ada record contains the GPU model and model load**

Examine the `result.json` path from Step 3:

```python
import json
from pathlib import Path

record = json.loads(Path("<result-json-path>").read_text())
assert record["mechanical_status"] == "valid"
hardware = record["sandbox"]["hardware"]
assert hardware["qualified"] is True
evidence = hardware["offload_evidence"]
assert "<Ada GPU name from nvidia-smi>" in evidence
assert "CUDA" in evidence
assert "offload" in evidence.lower()
```

Record the exact GPU model string and a sanitized excerpt of
`offload_evidence` that shows both the GPU model and the model load. If the
record does not contain the GPU model, stop and do not claim Ada support.

- [ ] **Step 5: Write the research note**

Create the trial sections in
`docs/research/2026-12-29-nvidia-gpu-architectures-build.md`:

- Status and date.
- Issue link and links to the spec and the design records.
- Purpose.
- Build change and measurement table: baseline value, changed value, and
  increase for build time, output size, closure size, and `libggml-cuda.so`
  size.
- Environment: exact GPU model, VRAM, driver version, harness revision, and
  inference revision.
- Real Ada trial: `qualify` output, `run` exit code, record status,
  `mechanical_status`, `sandbox.hardware.qualified`, sanitized
  `offload_evidence` excerpt, and the raw run-root path outside Git.
- A statement that the raw trial artifacts stay outside Git per ADR 0006.

Do not include credentials, host paths that identify a person, or personal
data. Add the research note to the `Research` list in `zensical.toml`.

```bash
git diff --check
git add -- docs/research/2026-12-29-nvidia-gpu-architectures-build.md zensical.toml
git commit -m "docs(gpu): record Ada trial evidence"
```

### Task 3 (deferred): Operate the Ampere regression trial

This task is not part of this cycle. The cycle reduced its scope to the build
change and the documentation, so no real trial operated. The follow-up issue
owns this task. The checkbox stays open until the real trial completes.

**Files:**
- Modify: `docs/research/2026-12-29-nvidia-gpu-architectures-build.md`

**Interfaces:**
- Consumes: the changed package from Task 1 and the research note from Task 2.
- Produces: the Ampere trial evidence and the exact Ampere GPU model string for Task 4.

- [ ] **Step 1: Prepare the Ampere host**

Use a Linux `x86_64` host with an NVIDIA RTX 3090 or A40. Check out the branch
and enter the devenv shell. Record:

```bash
nvidia-smi --query-gpu=name,driver_version,memory.total --format=csv,noheader
devenv shell -- llama-server --version
```

Expected: the GPU has target 86, and `llama-server --version` shows `9190` and
`b64739e`.

- [ ] **Step 2: Generate the profiles and operate one `run` trial**

Use the same profile commands as Task 2 with the Ampere host. Do not operate
`qualify` for this regression check.

```bash
uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile /root/host-profile.json \
  --model-profile /root/model-profile.json \
  --run-root /root/runs
```

Expected: `run` prints one absolute `result.json` path and returns exit code 0.

- [ ] **Step 3: Make sure that the Ampere record passes the CUDA offload check**

Examine the `result.json` path from Step 2. Make sure that
`sandbox.hardware.qualified` is `true` and that
`sandbox.hardware.offload_evidence` contains `CUDA`, `offload`, and the Ampere
GPU model from `nvidia-smi`. If the check fails, stop and do not merge.

- [ ] **Step 4: Add the Ampere result to the research note**

Add an Ampere trial section to the research note with the environment, command,
result summary, sanitized excerpt, and raw run-root path outside Git. Add the
exact Ampere GPU model string to the trial-verified GPU list data for Task 4.

```bash
git diff --check
git add -- docs/research/2026-12-29-nvidia-gpu-architectures-build.md
git commit -m "docs(gpu): record Ampere regression trial"
```

### Task 4: Record the build measurement and update the specifications and the operator guide

**Files:**
- Create: `docs/research/2026-12-29-nvidia-gpu-architectures-build.md`
- Modify: `docs/specs/2026-12-15-llama-cpp-b9190-nix-design.md`
- Modify: `docs/specs/2026-12-20-devenv-host-profile-design.md`
- Modify: `docs/run-evals.md`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: the package, version output, target lists, and size and time values from Task 1.
- Produces: the build record in `docs/research/` and the operator guide with the compiled target list, the trial-verified GPU list, the driver rule, and the comparison rule.

- [x] **Step 1: Record the build measurement in the research note**

Create `docs/research/2026-12-29-nvidia-gpu-architectures-build.md` with these
sections: status and date, issue link and links to the design and the plan,
purpose, build change, measurement table, device-code check, environment,
deferred trials, and raw evidence. Do not include credentials, host paths
that identify a person, or personal data. Add the note to the `Research` list
in `zensical.toml`.

```bash
git diff --check
git add -- docs/research/2026-12-29-nvidia-gpu-architectures-build.md zensical.toml
git commit -m "docs(gpu): record the build measurement"
```

- [x] **Step 2: Update the two related specifications**

In `docs/specs/2026-12-15-llama-cpp-b9190-nix-design.md`, update the Linux
build goal and the Linux CUDA design step to name the target list:

```text
80-virtual;80-real;86-real;89-real;90-real;120a-real
```

In `docs/specs/2026-12-20-devenv-host-profile-design.md`, update the Linux
branch design to name the same target list. Keep the Darwin branch text
unchanged.

- [x] **Step 3: Update requirement 2 in `docs/run-evals.md`**

Replace the target 86 sentence in Linux container host requirement 2. State
these facts:

- The GPU must have 24 GB or more of VRAM.
- The pinned build includes device code for targets 80, 86, 89, 90, and 120a,
  and PTX for target 80.
- The examples for each target stay in a table or a short list.
- The trial-verified GPU list stays separate from the compiled target list.
  No GPU has a completed real trial yet, so the list is empty. The guide adds a
  GPU model to the list only after a real trial.
- CUDA 13 minor version compatibility requires NVIDIA driver branch R580 or
  later (version 580 or later). The pinned CUDA 13.5 toolkit matches branch
  R620, and its new features need R620 or later.
- The research note records the increase in build time and package size.

- [x] **Step 4: Add the one-GPU-model comparison rule**

In the `Compare arms and repeats` section of `docs/run-evals.md`, state that a
comparison must use one GPU model. State that different GPU architectures can
give different output and different times, also at temperature 0.

- [x] **Step 5: Make sure that stale target text is gone and commit**

Run:

```bash
rg -n "CMAKE_CUDA_ARCHITECTURES=86|must support that CUDA architecture" docs/run-evals.md docs/specs/2026-12-15-llama-cpp-b9190-nix-design.md docs/specs/2026-12-20-devenv-host-profile-design.md
```

Expected: no output. Historical research notes keep their text.

```bash
git diff --check
git add -- docs/run-evals.md docs/specs/2026-12-15-llama-cpp-b9190-nix-design.md docs/specs/2026-12-20-devenv-host-profile-design.md
git commit -m "docs(gpu): document CUDA target list"
```

### Task 5: Verify, close the plan, and prepare the pull request

**Files:**
- Modify: `docs/specs/2026-12-29-nvidia-gpu-architectures-design.md`
- Move: `docs/plans/2026-12-29-nvidia-gpu-architectures.md` to `docs/plans/archive/2026-12-29-nvidia-gpu-architectures.md`
- Modify: `zensical.toml`

**Interfaces:**
- Consumes: all earlier tasks and the trial evidence.
- Produces: the passing quality gate, the strict documentation build, and the closed plan.

- [x] **Step 1: Operate the quality gate and the unit suite**

Run on the Linux x86_64 host inside the devenv shell:

```bash
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
devenv shell -- uv run --frozen pytest
devenv shell -- uv run --frozen zensical build --strict --clean
```

Expected: every hook passes, every test passes, and Zensical reports no issues.
On macOS, `ty check` reports the same 7 `pidfd` diagnostics as `main`. Record
that result and use the Linux run for the passing gate evidence.

Ruling: this host is macOS x86_64. The devenv shell does not evaluate on this
host because the locked `llm-agents` input has no `x86_64-darwin` package. The
host also has no Rust toolchain, and `uv sync --frozen` builds the `nono-py`
fork from source. The strict documentation build operated with `uvx
zensical==0.1.7 --with zensical-glossary==1.2.1` and reports no issues. The
`quality` and `unit` jobs in `.github/workflows/ci.yml` operate the gate and
the unit suite on `ubuntu-latest` in the devenv shell.

- [x] **Step 2: Close the plan and update the design status**

Add a `## Result` section to the plan with the build measurements, the
deferred-trial status, the test count, the quality-gate result, and the
strict-documentation-build result. Set the plan status to `closed`. Set the
design status in `docs/specs/2026-12-29-nvidia-gpu-architectures-design.md` to
`implemented`.

- [x] **Step 3: Move the plan and update its links**

Move the plan with `git mv` to
`docs/plans/archive/2026-12-29-nvidia-gpu-architectures.md`. Update its entry
in `zensical.toml` and every link that points to the active plan path. Run the
link check and the strict documentation build again.

```bash
git diff --check
devenv shell -- uv run --frozen zensical build --strict --clean
```

Expected: the build passes and no link points to the old plan path.

- [x] **Step 4: Commit the closure and prepare the pull request description**

```bash
git add -- docs/plans docs/specs/2026-12-29-nvidia-gpu-architectures-design.md zensical.toml
git commit -m "docs(gpu): close the GPU architecture plan"
```

In the pull request description, use `Part of #87` because the two trial
acceptance criteria stay open. Link the design spec, the closed plan, and the
build record. List two proposed issues: the follow-up issue for the real Ada
and Ampere trials, and the stale RTX 3090 check in
`src/satyrn_evals/sandbox/hardware.py`.

## Result

Task 1 completed the CUDA target change. The Linux build contains device code
for targets 80, 86, 89, 90, and 120a, and PTX for target 80. The measurements
are in the
[build record](../../research/2026-12-29-nvidia-gpu-architectures-build.md):
the build time increases from 16m25.125s to 44m22.702s, the output size
increases from 85,274,929 bytes to 162,333,329 bytes, the closure size
increases from 922,848,064 bytes to 999,906,464 bytes, and the
`libggml-cuda.so` size increases from 64,236,816 bytes to 141,295,208 bytes.

Tasks 2 and 3 (the real Ada trial and the Ampere regression trial) are
deferred to a follow-up issue. No GPU has a completed real trial with this
build, and the trial-verified GPU list is empty. The documentation names a GPU
as trial-verified only after a real trial.

The strict documentation build reports no issues. `git diff --check` reports no
error. The quality gate and the unit suite did not operate on this host because
the development shell does not evaluate on macOS x86_64 and the host has no
Rust toolchain for the `nono-py` fork. The pull request CI jobs `quality` and
`unit` operate both on Linux in the devenv shell.
