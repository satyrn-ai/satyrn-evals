# Nono macOS contributor procedure

## Scope

A contributor can do the ten macOS behavior checks with the current harness.
Full Metal qualification requires new code. This spike contains only a CUDA
inference worker.

These instructions use revision
`6c34677d5877cf52fd081103fabe459a80e2b23e` of branch
`m3-eval-framework`.

## Prepare the Mac

Use a Mac with Metal support. Install Homebrew before these steps.

```sh
brew install uv cmake
uv python install 3.14
```

The required operations use `nono-py==0.16.0`. Do not install the Nono CLI.

## Clone the spike

```sh
git clone --branch m3-eval-framework \
  git@github.com:satyrn-ai/satyrn-evals.git
cd satyrn-evals
git switch -c nono-macos-qualification \
  6c34677d5877cf52fd081103fabe459a80e2b23e
cd spikes/2026-12-11-nono-sandbox
```

The new local branch lets the contributor add the Metal worker later.

## Make sure that the network control works

The external-network check requires a connection from the host to
`1.1.1.1:443`. This positive control proves that the host network works.

```sh
nc -vz -w 3 1.1.1.1 443
```

If this command fails, fix the host network before the behavior checks.
Otherwise, the suite cannot distinguish a host network problem from Nono
enforcement.

## Do the ten behavior checks

Enter this command from `spikes/2026-12-11-nono-sandbox`:

```sh
PYTHONPATH=tests:../shared uv run --no-project --python 3.14 \
  --with nono-py==0.16.0 \
  python -m unittest discover -s tests -v
```

This command downloads the pinned Python package into the `uv` environment.
The checks use real Nono enforcement. On macOS, the harness selects the
default enforcement mode and uses `ps` for process inspection.

The result must contain:

```text
Ran 10 tests
OK
```

The checks cover:

1. Ambient credentials.
2. Hidden-grader access.
3. Reads and writes outside declared paths.
4. Loopback inference through the Nono proxy.
5. External network denial for the agent.
6. External network denial for the verifier.
7. Symbolic-link rejection during artifact transfer.
8. Isolation between two parallel trials.
9. Timeout and descendant cleanup.
10. External cancellation and descendant cleanup.

Record every failure. Do another run only to diagnose that failure. Preserve
the original and later results.

## Prepare the Metal runtime

The behavior command does not complete the macOS gate. The gate also requires
local Qwen inference with Metal.

From a separate work directory outside the Satyrn clone, build the pinned
llama.cpp revision:

```sh
git clone --branch b9190 --depth 1 \
  https://github.com/ggml-org/llama.cpp.git
cmake -S llama.cpp -B llama.cpp/build \
  -DGGML_METAL=ON \
  -DCMAKE_BUILD_TYPE=Release
cmake --build llama.cpp/build --target llama-server -j
```

The required source revision is:

```text
b64739ea393b3c9d07cc9907e0a611f707838051
```

Obtain `Qwen3.8-27B-Q4_K_M.gguf` from the project model source. Keep the model
outside the repository. The spike does not specify a download URL.

Make sure that the model has the required digest:

```sh
shasum -a 256 /absolute/path/to/Qwen3.8-27B-Q4_K_M.gguf
```

Expected digest:

```text
f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d
```

Create a profile outside the repository with these fields:

```json
{
  "schema_version": 1,
  "inference_executable": "/absolute/path/to/llama.cpp/build/bin/llama-server",
  "inference_package_revision": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
  "model_path": "/absolute/path/to/Qwen3.8-27B-Q4_K_M.gguf",
  "model_sha256": "f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d"
}
```

## Add and operate the Metal qualification harness

The spike does not contain `metal_worker.py` or `qualify_metal.py`. Do not use
`qualify_cuda.py` on macOS. It forces `seccomp` enforcement and requires CUDA
evidence.

Use `cuda_worker.py` and `qualify_cuda.py` as the starting point. The Metal
implementation must:

1. Use `enforcement_mode="auto"`.
2. Remove the Linux `/proc`, `/sys`, NVIDIA, and `CUDA_VISIBLE_DEVICES`
   settings.
3. Give the inference worker read access to the model.
4. Use `block_network()` and permit only the selected loopback port.
5. Use `proxy_only()` for agent requests.
6. Set `NO_PROXY` and `no_proxy` to empty strings for agent requests.
7. Use `-ngl all`, `--ctx-size 32768`, `--seed 1`, and `-lv 4`.
8. Send two deterministic requests and require identical responses.
9. Require a marker such as `SATYRN_METAL_OK` in both responses.
10. Record Metal tensor placement and model-buffer evidence.
11. Stop the inference worker and all descendants.
12. Record the server exit status and confirm that no processes remain.

After that implementation, enter this command from the spike directory:

```sh
PYTHONPATH=tests:../shared uv run --no-project --python 3.14 \
  --with nono-py==0.16.0 \
  python qualify_metal.py \
  /absolute/path/to/host-profile.local.json \
  evidence/macos-metal.json
```

## Record the evidence

Record the Git revision, macOS version, hardware, package revisions, model
digest, result states, and short observations. These commands collect the host
facts:

```sh
sw_vers
uname -m
system_profiler SPHardwareDataType
/absolute/path/to/llama.cpp/build/bin/llama-server --version
git rev-parse HEAD
```

Store sanitized results in Git. Sanitized evidence excludes secrets and raw
sessions. Keep raw logs and trial files in temporary storage. Do not commit
model weights, credentials, hidden-grader contents, or raw agent sessions.

The current contributor-ready command covers behavior only. The full macOS
gate remains incomplete until the Metal harness exists and passes.
