# NVIDIA GPU architectures for the pinned Linux build

- Status: implemented
- Date: 2026-12-29
- Issue: [satyrn-evals#87](https://github.com/satyrn-ai/satyrn-evals/issues/87)
- Related: [pinned llama.cpp Nix design](2026-12-15-llama-cpp-b9190-nix-design.md),
  [devenv host profile design](2026-12-20-devenv-host-profile-design.md),
  [harness design](2026-12-13-eval-harness-design.md),
  [operator guide](../run-evals.md), [ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md),
  and [ADR 0006](../adr/0008-store-raw-evidence-outside-git-with-a-hash-index.md).

## Purpose

The pinned Linux `llama-server` builds device code only for target 86 in
`nix/llama-cpp-b9190.nix`. Target 86 matches the Ampere RTX 3090 test host.
An operator can wait for a host with that architecture. The build also cannot
operate on an A100 because target 80 is older than target 86.

This design adds device code for the common NVIDIA GPU architectures with
24 GB or more of VRAM, from Ampere to Blackwell. The documentation keeps two
lists: the targets that the build includes, and the GPUs that a real trial
showed to operate correctly. The trial evidence supports only the GPUs in the
second list.

This cycle completes the build change and the documentation. The cycle
reduced its scope to those changes, so the real GPU trials move to a follow-up
issue. This cycle lists no GPU as trial-verified.

## Goals

1. The pinned Linux build includes device code for targets 80, 86, 89, 90, and
   120a, and PTX for target 80.
2. `llama-server --version` continues to show build `9190` and commit prefix
   `b64739e`.
3. `docs/run-evals.md` lists the included targets, the GPUs with a completed
   real trial, the minimum driver version for CUDA 13, and the rule that a
   comparison must use one GPU model.
4. The research record holds the increase in build time and package size.

## Deferred goals

The follow-up issue owns these goals. The documentation names a GPU as
trial-verified only after the trial completes:

1. A real `qualify` and `run` sequence on an Ada device, such as an NVIDIA L4
   or RTX 4090, completes and records the result.
2. A real `run` trial on an Ampere device with target 86 continues to pass the
   CUDA offload check.

## Non-goals

1. This design does not lower the 24 GB VRAM floor.
2. This design does not include a device trial on a device with less than 24 GB
   of VRAM.
3. This design does not add targets older than 80 and does not add AMD GPUs.
4. This design does not change the public record schema version 5. It does not
   add a structured GPU model field.
5. This design does not change the RTX 3090 check in
   `src/satyrn_evals/sandbox/hardware.py`. The CLI does not call that function.
   A separate issue can remove the stale check.
6. This design does not change the model, case, agent, or inference pins.
7. This cycle does not complete a real GPU trial. The follow-up issue completes
   the Ada and Ampere trials. The A100 and Blackwell trials can occur after
   this cycle when the devices are available.

## Approaches

### One build with an explicit target list

Set `CMAKE_CUDA_ARCHITECTURES` to the target list in `nix/llama-cpp-b9190.nix`.
Keep one pinned build for all supported NVIDIA GPU architectures. The build
time and package size increase. This is the approved approach.

### Keep target 86 only

The target 86 build contains PTX for target 86. The driver can compile that
PTX for a newer GPU at startup. This does not cover an A100 because target 80
is older than target 86. No trial shows that the slow startup path is correct.
The current Ampere-only build also makes an operator wait for a host with
target 86.

### Build one package for each architecture

A separate package for each architecture prevents the package size increase.
It also adds several store paths, host profile revisions, and choices for the
operator. The issue asks for one pinned Linux build that operates on the common
GPUs.

## Design

### Pinned Linux build

In `nix/llama-cpp-b9190.nix`, set the Linux CUDA architecture value to:

```text
-DCMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real
```

The Darwin branch does not change. `SOURCE.json` does not change. The version
and commit output from `llama-server --version` does not change.

| Target | Example GPUs |
| --- | --- |
| `80-real` | A100 |
| `86-real` | RTX 3090, RTX A5000, A40 |
| `89-real` | RTX 4090, L4, L40S, RTX 6000 Ada |
| `90-real` | H100, H200 |
| `120a-real` | RTX 5090, RTX PRO 6000 Blackwell |
| `80-virtual` | PTX for GPUs newer than target 80 |

### GPU model in the trial record

This section applies to the deferred trials. The public record stays at schema
version 5. `sandbox.hardware.offload_evidence` holds the GPU model in a
qualified trial. For a Pi trial, the pinned `llama-server` log includes a line
such as `CUDA0 : NVIDIA GeForce RTX 3090 (24369 MiB, 20162 MiB free)`. For a
`satyrn-agent` trial, the formatted evidence includes the `gpu` field from the
offload event.

The deferred real Ada trial must show the GPU model and the model load in
`sandbox.hardware.offload_evidence`. If the record does not contain the GPU
model, the trial does not support the GPU and the follow-up cycle stops for a
design change. A record that stops before inference has an empty
`offload_evidence` and does not support a GPU.

### User-facing behavior

The `qualify` and `run` commands keep their options, output, and errors. The
`llama-server --version` output does not change.

`docs/run-evals.md` shows the included CUDA target list and a separate list of
GPUs with a completed real trial. This cycle completes no real trial, so the
trial-verified GPU list is empty. The guide states the minimum driver version
for CUDA 13 and that a comparison must use one GPU model. Different GPU
architectures can give different output and different times, also at
temperature 0.

### Documentation updates

1. Update the Linux CUDA design in
   `docs/specs/2026-12-15-llama-cpp-b9190-nix-design.md` to name the target
   list.
2. Update the Linux branch design in
   `docs/specs/2026-12-20-devenv-host-profile-design.md` to name the target
   list.
3. Update `docs/run-evals.md` requirement 2 for Linux container hosts. Name the
   included targets, the trial-verified GPUs, and the minimum driver version.
   Add the one-GPU-model comparison rule to the comparison section.
4. Add a [build record](../research/2026-12-29-nvidia-gpu-architectures-build.md)
   in `docs/research/` that records the build environment, the device-code
   check, and the build time and package size increase. The deferred trials add
   their environment and results to the record.
5. Add the new spec and research note to `nav` in `zensical.toml`.

## Driver version

NVIDIA CUDA release notes state that CUDA 13.x minor version compatibility
requires driver branch R580 or later (version 580 or later). The pinned CUDA
13.5 toolkit corresponds to driver branch R620. New features in CUDA 13.5 need
an R620 or later driver. `docs/run-evals.md` states both conditions.

## Verification

Static Nix configuration and documentation need direct evidence. Do not add an
automated test for the static flag.

1. Build the pinned package for `x86_64-linux` with the locked inputs. Record
   the build time before and after the change.
2. Examine the built `libggml-cuda.so` with `cuobjdump --list-elf` and
   `cuobjdump --list-ptx`. Make sure that device code exists for targets 80,
   86, 89, 90, and 120a and that PTX exists for target 80.
3. Record the package size before and after the change.
4. Operate `llama-server --version` on Linux and make sure that it shows `9190`
   and `b64739e`.
5. Update the trial-verified GPU list in `docs/run-evals.md` only after a real
   trial. Do not list a GPU before its trial. This cycle lists no GPU.
6. Operate the quality gate with
   `uv run --frozen prek run --all-files --show-diff-on-failure`.
7. Operate the unit suite with `uv run --frozen pytest`.
8. Operate the strict documentation build with
   `uv run --frozen zensical build --strict --clean`.

The follow-up issue operates the deferred trials:

1. Generate the host and model profiles on an Ada host. Operate `qualify` and
   `run`. Make sure that `result.json` holds model load evidence and the GPU
   model in `sandbox.hardware.offload_evidence`.
2. Operate a real `run` trial on an Ampere host with target 86. Make sure that
   the CUDA offload check passes.
3. Update the trial-verified GPU list in `docs/run-evals.md` and the research
   record with each completed trial.

## Limits

1. This cycle proves the build content only. The real Ada trial, the Ampere
   regression trial, and the A100 and Blackwell trials can come later.
2. The GPU model in the trial record is free text from the inference log. A
   future cycle can add a structured field with a new record schema version.
3. The build time and package size increase with five device targets. The
   research note records the measured values.
