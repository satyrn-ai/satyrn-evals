# NVIDIA GPU architectures build record

- Status: complete for the build change. The real GPU trials are deferred.
- Date: 2026-12-29
- Issue: [satyrn-evals#87](https://github.com/satyrn-ai/satyrn-evals/issues/87)
- Design: [NVIDIA GPU architectures design](../specs/2026-12-29-nvidia-gpu-architectures-design.md)
- Plan: [NVIDIA GPU architectures plan](../plans/archive/2026-12-29-nvidia-gpu-architectures.md)

## Purpose

This record gives the build measurement and the device-code check for the
pinned Linux `llama-server` with the CUDA target list
`80-virtual;80-real;86-real;89-real;90-real;120a-real`. The record does not
show that a GPU operates with this build. A real trial gives that evidence.
This cycle completes no real trial, so the trial-verified GPU list is empty.

## Build change

`nix/llama-cpp-b9190.nix` sets `CMAKE_CUDA_ARCHITECTURES` on Linux to `86`
before the change and to the target list after the change. The Darwin branch
and the other build flags do not change.

## Measurement

| Item | Baseline (`86`) | Changed (target list) | Increase |
| --- | --- | --- | --- |
| Build time | 16m25.125s | 44m22.702s | +27m57.577s (+170.3%) |
| Output size (`du -sb`) | 85,274,929 bytes | 162,333,329 bytes | +77,058,400 bytes |
| Closure size (`nix path-info -S`) | 922,848,064 bytes | 999,906,464 bytes | +77,058,400 bytes |
| `libggml-cuda.so` | 64,236,816 bytes | 141,295,208 bytes | +77,058,392 bytes |

The baseline package is
`/nix/store/vywr0h9vjg5ysxby3bd3ilik2mbmr458-llama-cpp-b9190`. The changed
package is `/nix/store/31n97wp7vih20ibxvfnkfi013r7ws6qn-llama-cpp-b9190`.

Both builds use the same pod, the same Nix store, and the same locked nixpkgs
revision. Each build uses `nix build --impure --no-link --print-out-paths
--expr ...` and the shell `time` builtin. The plan names a `--rebuild` command.
That command fails for a derivation that is not in the store yet, so the
measurement uses a fresh build.

## Device code

`cuobjdump --list-elf` and `cuobjdump --list-ptx` read
`lib/libggml-cuda.so` from each package.

| Check | Baseline (`86`) | Changed (target list) |
| --- | --- | --- |
| `cuobjdump --list-elf` | 137 files, all `sm_86` | 685 files: `sm_80`, `sm_86`, `sm_89`, `sm_90`, `sm_120a` |
| `cuobjdump --list-ptx` | 137 files, all `sm_86` | 137 files, all for target 80 |
| `llama-server --version` | `9190 (b64739ea393b3c9d07cc9907e0a611f707838051)` | `9190 (b64739ea393b3c9d07cc9907e0a611f707838051)` |

The changed build contains no other target. The PTX files for target 80 use the
name `sm_80` in the file name.

The tool is the CUDA 13.2 `cuobjdump` at `/usr/local/cuda/bin/cuobjdump` in the
pod image. Nixpkgs CUDA 13.5 has no `cudaPackages.cuobjdump` attribute.

## Environment

| Item | Value |
| --- | --- |
| Build host | RunPod Secure pod `1c2vueow1evzw0`, EUR-IS-2 |
| GPU | NVIDIA GeForce RTX 4090, 24 GB |
| Driver | 595.112.13, host CUDA 13.2 |
| Image | `runpod/base:3.1.1-cuda1320-ubuntu2404` |
| Kernel | Linux x86_64 |
| Nix | 2.36.1 |
| nixpkgs | locked revision `5d2b81a7a3be3e2f832879028e4d60abbf58e9a0`, CUDA 13.5 toolkit |
| Inference revision | `9190` (`b64739ea393b3c9d07cc9907e0a611f707838051`) |
| Harness revision | `6ec5e85`, with the target list applied to `nix/llama-cpp-b9190.nix` |

The Task 1 build used `main` at `6ec5e85` with the target list applied. The
branch later rebased onto `main` at `d41d763`. The commits between those
revisions do not change `nix/llama-cpp-b9190.nix`.

## Real GPU trials

No real `qualify` or `run` trial operated for this build. The Task 1 build
used an Ada GPU with 24 GB of VRAM. The build pod could not restart after Task
1 because its host had no free GPU. The cycle then reduced its scope to the
build change and the documentation. The follow-up issue operates one Ada
trial and one Ampere regression trial, then updates the trial-verified GPU
list in `docs/run-evals.md`. This record does not claim that a GPU operates
with this build.

## Raw evidence

The raw build logs and the pod stay outside Git, per
[ADR 0006](../adr/0008-store-raw-evidence-outside-git-with-a-hash-index.md).

No tool can guarantee ASD-STE100 compliance.
