# Nix build for pinned llama.cpp

- Status: approved design
- Date: 2026-12-15

## Purpose

This design supplies the pinned `b9190` inference executable for the eval
harness. The real trial needs this executable before the hardware gate can pass.

The build must be reproducible. It must use the locked Nix inputs and the values
in `src/satyrn_evals/SOURCE.json`.

## Current state

The host has two other llama.cpp builds. Their version output does not match
`SOURCE.json`. The hardware gate rejects both builds.

An ad hoc CUDA build of the pinned source compiled the source files. The final
link failed because the linker could not find `libcudart` and `libcublas`.
Manual toolkit paths caused this condition.

## Goals and limits

The build must:

1. Use commit `b64739ea393b3c9d07cc9907e0a611f707838051`.
2. Build `llama-server` with CUDA for the RTX 3090.
3. Report version `9190` and commit prefix `b64739e`.
4. Supply the executable through a Nix store path.
5. Support a new real fixture proof, trial, and Nono behavior run.

This cycle does not change the model, the case, or the harness pins. It does not
close the eval-harness plan without a mechanically valid trial.

## Approaches

### Standalone pinned derivation

A small derivation names only the required build tools and libraries. It reads
the pin from `SOURCE.json`. This approach avoids the newer UI and npm steps in
the locked `llama-cpp` package. The package installs the server and upstream
tools.

This is the approved approach.

### Override of the locked llama-cpp package

An override can reuse more upstream package logic. The locked package targets a
newer source tree, so its UI and npm steps can conflict with `b9190`.

### Ad hoc nix shell

A shell can supply build tools for a manual CMake command. It does not give the
same control over dependencies, runtime paths, or evidence. The failed build
showed this risk.

## Design

Add `nix/llama-cpp-b9190.nix`. The derivation must:

1. Read the version, commit, and source hash from `SOURCE.json`.
2. Fetch `source_tarball` at build time with `fetchurl` and the recorded
   tarball hash. Embed `source_commit` in the binary version.
3. Use `cudaPackages.backendStdenv` for a compatible host compiler.
4. Use `cmake`, `ninja`, and `cudaPackages.cuda_nvcc` as build tools.
5. Use `cudaPackages.cccl`, `cudaPackages.cuda_cudart`, and
   `cudaPackages.libcublas` as build inputs.
6. Use `autoAddDriverRunpath` for the NVIDIA driver runtime path.
7. Set `GGML_CUDA=ON`, `GGML_NATIVE=OFF`, and
   `CMAKE_CUDA_ARCHITECTURES=86`.
8. Set the llama.cpp build number to `9190` and the build commit to the full
   pinned commit.
9. Disable curl, examples, and upstream tests for this server package.
10. Add `#include <cuda/iterator>` to `ggml/src/ggml-cuda/top-k.cu` with
    `postPatch`. Newer upstream source has the same include. CCCL 3.5.0 does
    not include this header through `<cub/cub.cuh>`.
11. Set `LLAMA_BUILD_UI=OFF` and `LLAMA_BUILD_WEBUI=OFF`. The server needs no
    embedded web assets.

The fetched source hash stays unchanged. The build record must name the
compatibility include.

Import the derivation with `pkgs.callPackage` in `devenv.nix`. Add the package
to the shell package list. Set `allow_unfree: true` in `devenv.yaml` for the
CUDA dependencies.

The derivation is the only source of the executable. Do not download or build a
second executable when the harness operates.

The real trial exposed one harness defect. `uv sync` inherited
`UV_PROJECT_ENVIRONMENT` from devenv and wrote outside the trial build
directory. The harness must set this variable to the temporary
`venv-build/.venv` path for the `uv sync` subprocess. A regression test must
prove this behavior through `run_agent`.

## Verification

The Testing Value Gate does not support a new automated test for static Nix
configuration. Use direct build and behavior evidence instead.

1. Enter the devenv shell and build the package.
2. Operate `llama-server --version` and record the output.
3. Make sure that the output contains `9190` and `b64739e`.
4. Record the Nix store path in the evidence host profile.
5. Set `inference_package_revision` to the full revision from `SOURCE.json`.
6. Set the profile Pi toolchain to the installed Pi 1.6.1 executable.
7. Add the host `uv` executable to `toolchain_paths.python`. The agent uses
   this executable when the workspace has `uv.lock`.
8. Operate the real fixture proof, one mechanically valid trial, and all 12
   Nono behavior rows.

If the trial is mechanically valid, update the evidence record and close the
eval-harness plan. If the build or trial fails, record the error and leave the
plan active.
