# Nix build for pinned llama.cpp

- Status: approved design
- Date: 2026-12-15

## Purpose

This design supplies the pinned `b9190` inference executable for the eval
harness on Linux and macOS. The real trial needs this executable before the
hardware gate can pass.

The build must be reproducible on each host. It must use the locked Nix inputs
and the values in `src/satyrn_evals/SOURCE.json`.

## Current state

The Linux evidence host has two other llama.cpp builds. Their version output
does not match `SOURCE.json`. The hardware gate rejects both builds.

An ad hoc CUDA build of the pinned source compiled the source files. The final
link failed because the linker could not find `libcudart` and `libcublas`.
Manual toolkit paths caused this condition.

On Darwin, the derivation evaluates CUDA packages that do not support the host.
The devenv shell fails before it can supply the server.

The [historical Metal record](../research/2026-12-13-macos-metal-gate.md) used
model weights with a different digest. The selected model profile owns the
model weights path and the measured digest. The historical record keeps its
digest as history and is not an operator recipe.

## Goals and limits

The build must:

1. Use commit `b64739ea393b3c9d07cc9907e0a611f707838051`.
2. Build `llama-server` with CUDA on Linux for the target list
   `80-virtual;80-real;86-real;89-real;90-real;120a-real`.
3. Build `llama-server` with Metal on Darwin.
4. Read the backend flags for each host from `SOURCE.json`.
5. Report version `9190` and commit prefix `b64739e`.
6. Supply the executable through a Nix store path.
7. Support a new real fixture proof, trial, and Nono behavior run on a qualified
   host.

This cycle does not change the model, the case, or the harness pins. It keeps
the Linux CUDA configuration unchanged except the target list in
`nix/llama-cpp-b9190.nix`. The Darwin follow-up proves the package
and the operator path, not a real macOS trial. An operator must qualify the
case with a host profile before a trial. The `qualify` command is model-free.
A selected model profile owns the model weights and digest.

## Approaches

### Standalone pinned derivation

A small derivation names only the required build tools and libraries. It reads
the pin and backend flags from `SOURCE.json`. The host platform selects one
backend. This approach avoids the newer UI and npm steps in the locked
`llama-cpp` package. The package installs the server and upstream tools.

This is the approved approach.

### Override of the locked llama-cpp package

An override can reuse more upstream package logic. The locked package targets a
newer source tree, so its UI and npm steps can conflict with `b9190`.

### Ad hoc nix shell

A shell can supply build tools for a manual CMake command. It does not give the
same control over dependencies, runtime paths, or evidence. The failed build
showed this risk.

## Design

Add `nix/llama-cpp-b9190.nix`. The common derivation rules must:

1. Read the version, commit, source hash, and backend flags from `SOURCE.json`.
2. Fetch `source_tarball` at build time with `fetchurl` and the recorded
   tarball hash. Embed `source_commit` in the binary version.
3. Convert the `linux` or `macos` build flag into a CMake `-D` argument for the
   host platform. Reject other host platforms.
4. Set the llama.cpp build number to `9190` and the build commit to the full
   pinned commit.
5. Set `GGML_NATIVE=OFF`, `LLAMA_BUILD_SERVER=ON`,
   `LLAMA_BUILD_EXAMPLES=OFF`, and `LLAMA_BUILD_TESTS=OFF`.
6. Disable curl and OpenSSL for the localhost server package.
7. Set `LLAMA_BUILD_UI=OFF` and `LLAMA_BUILD_WEBUI=OFF`. The server needs no
   embedded web assets.

The fetched source hash stays unchanged. The build record must name each source
patch.

### Linux CUDA

The Linux path must retain the existing configuration:

1. Use `cudaPackages.backendStdenv` for a compatible host compiler.
2. Use `cmake`, `ninja`, and `cudaPackages.cuda_nvcc` as build tools.
3. Use `cudaPackages.cccl`, `cudaPackages.cuda_cudart`, and
   `cudaPackages.libcublas` as build inputs.
4. Use `autoAddDriverRunpath` for the NVIDIA driver runtime path.
5. Read `GGML_CUDA=ON` from `SOURCE.json` and set
   `CMAKE_CUDA_ARCHITECTURES=80-virtual;80-real;86-real;89-real;90-real;120a-real`.
6. Add `#include <cuda/iterator>` to `ggml/src/ggml-cuda/top-k.cu` with
   `postPatch`. Newer upstream source has the same include. CCCL 3.5.0 does
   not include this header through `<cub/cub.cuh>`.

### Darwin Metal

The Darwin path must:

1. Use the standard Darwin environment without CUDA packages or the CUDA source
   patch.
2. Read `GGML_METAL=ON` from `SOURCE.json`.
3. Use `apple-sdk_27` from the locked nixpkgs. The upstream Metal target finds
   the Foundation, Metal, and MetalKit frameworks in this SDK.
4. Select the same SDK with `apple.sdk` in `devenv.nix`. This follows the
   compile-time SDK pattern in satyrn-agent PR #73 without its Bonsai changes.
5. Retain the upstream default `GGML_METAL_EMBED_LIBRARY=ON`. The executable
   needs no separately installed Metal library.

The locked nixpkgs revision
`5d2b81a7a3be3e2f832879028e4d60abbf58e9a0` supplies Apple SDK 27.0. This
cycle does not update `devenv.lock`.

Import the derivation with `pkgs.callPackage` in `devenv.nix`. Add the package
to the shell package list. Set `allow_unfree: true` in `devenv.yaml` for the
Linux CUDA dependencies.

The derivation is the only source of the executable. Do not download or build a
second executable when the harness operates.

The real Linux trial exposed one harness defect. `uv sync` inherited
`UV_PROJECT_ENVIRONMENT` from devenv and wrote outside the trial build
directory. The harness must set this variable to the temporary
`venv-build/.venv` path for the `uv sync` subprocess. A regression test must
prove this behavior through `run_agent`.

## Verification

The Testing Value Gate does not support a new automated test for static Nix
configuration. Use direct build and behavior evidence instead.

For the Darwin follow-up:

1. Enter the devenv shell and build the package on `aarch64-darwin`.
2. Operate `llama-server --version` and record the output.
3. Make sure that the output contains `9190` and `b64739e`.
4. Make sure that `SATYRN_LLAMA_SERVER` names the same executable in the Nix
   store.
5. Make sure that the executable loads the Metal framework and names a Metal
   device.
6. Compare the Linux-only inputs and flags with the base revision. A Darwin
   host does not prove a Linux build.
7. Operate the complete static gate, the unit tests, and `git diff --check`.
8. Do not operate a qualification or trial without a local host profile. A
   trial also needs a selected model profile.

The operator guide must name the qualification step and the model profile
generation step. The historical Metal record must point to the guide and state
its model mismatch.

The original Linux evidence used these additional steps:

1. Record the Nix store path in the evidence host profile.
2. Set `inference_package_revision` to the full revision from `SOURCE.json`.
3. Set the profile Pi toolchain to the installed Pi 1.6.1 executable.
4. Add the host `uv` executable to `toolchain_paths.python`. The agent uses
   this executable when the workspace has `uv.lock`.
5. Operate the real fixture proof, one mechanically valid trial, and all 12
   Nono behavior rows.

If a real trial fails, record the error. Do not use the Darwin package check as
trial evidence.
