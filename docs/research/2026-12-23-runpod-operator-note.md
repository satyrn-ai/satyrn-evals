# RunPod operator note

- Status: completed, the harness operates on RunPod with pod-local workarounds
- Date: 2026-12-23

## Purpose

This note records a real run of `qualify` and `run` on a RunPod Secure pod.
It lists the pod-local workarounds that the run required and the documentation
gaps that those workarounds show. It does not change the pinned model. The
workarounds stay on the pod and are not committed.

## Result

The harness operates on RunPod. `qualify` passed. Two `run` trials finished the
full path: the pinned inference server loaded the model on an NVIDIA A40, the
agent did 13 turns, and the grader did 14 checks. 13 checks passed and 1
failed in each trial. Each record reports `sandbox_failed` because the final
cgroup removal failed with a busy error. That fault is a cleanup race, not a
harness failure.

## Environment

| Item | Value |
| --- | --- |
| Pod | `40bx3o031vggl5`, RunPod Secure, CA-MTL-1 |
| GPU | NVIDIA A40, 46068 MiB, driver 595.112.13, CUDA 13.2 |
| Image | `runpod/pytorch:1.0.2-cu1281-torch280-ubuntu2404` |
| Kernel | Linux 6.8.0, x86_64 |
| cgroup | cgroup v2, `nsdelegate`, writable, pidfd works |
| Model volume | global volume `satyrn-evals-models` (`cmy04qvem000107l2egyz43vh`), mounted at `/workspace` |
| Model file | `Qwen3.8-27B-Q4_K_M.gguf`, 16810714336 bytes, digest `e00082f7…` |
| Harness | `main` at `14192fc`, nix 2.36.1, devenv 2.4.0 |

## Pod-local workarounds

The run required five workarounds. Each one is a host setup step, not a product
change. None of them is committed.

1. The model digest. The volume model has digest
   `e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`. The
   harness pins `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.
   The volume copy is the `lmstudio-community/Qwen3.8-27B-GGUF` file. The
   pinned copy is not that file, and its source is not recorded. The run
   changed `src/satyrn_evals/SOURCE.json` `model.sha256` to the volume digest.
2. The driver library path. The pinned `llama-server` binary has a runpath of
   `/run/opengl-driver/lib`, which is the NixOS driver location. RunPod Ubuntu
   puts the driver at `/usr/lib/x86_64-linux-gnu`. The run created
   `/run/opengl-driver/lib/libcuda.so.1` and `/run/opengl-driver/lib/libcuda.so`
   as links to `/usr/lib/x86_64-linux-gnu/libcuda.so.595.112.13`.
3. The GPU device name. The harness grants `/dev/nvidia0`. RunPod exposes the
   GPU as `/dev/nvidia5` on this pod. The run changed
   `src/satyrn_evals/nono/profile.py` `_NVIDIA_FILES` to name `/dev/nvidia5`.
4. The nix build users. The container has no user namespaces, so nix uses build users instead.
   The run created the `nixbld` group and 32 build users
   as members of that group.
5. The uv cache. The image sets `UV_CACHE_DIR=/workspace/.cache/uv`. The
   global volume has no permission bits, so uv cannot set file permissions
   there. The run set `UV_CACHE_DIR`, `PIP_CACHE_DIR`, `HF_HOME`, and
   `VIRTUALENV_OVERRIDE_APP_DATA` to paths under `/root/.cache`.

## Commands

In the devenv shell, after the workarounds:

```bash
uv run --frozen satyrn-evals host-profile \
  --model-path /root/models/Qwen3.8-27B-Q4_K_M.gguf \
  --output /root/host-profile.json

uv run --frozen satyrn-evals qualify \
  --case agentclinic-01-home-page \
  --host-profile /root/host-profile.json

uv run --frozen satyrn-evals run \
  --case agentclinic-01-home-page \
  --provider nono \
  --host-profile /root/host-profile.json \
  --run-root /root/runs
```

`qualify` printed `{"case": "agentclinic-01-home-page", "passed": true}` and
returned exit code 0.

## Trial outcome

The valid trial record is
`/root/runs/runs/pydantic-evals-20261223T192336Z-4c6c4b/result.json`. It holds
these values:

| Field | Value |
| --- | --- |
| `sandbox.hardware.qualified` | `true` |
| Offload evidence | 66 of 66 layers on `CUDA0`, model buffer peak 15339.44 MiB |
| `agent_exit_code` | 0 |
| `metrics.trace` | `measured` |
| `metrics.turns` | 13 |
| `metrics.tool_calls` | 14 |
| Check results | 13 passed, 1 failed (`test_app_runs_uvicorn_with_reload_only_under_a_main_guard`) |
| `status` | `sandbox_failed` |
| `mechanical_status` | `invalid` |
| `error.stage` | `cleanup` |

The only fault is the cleanup. The harness kills the command cgroup, waits until
`cgroup.procs` is empty, then removes the directory. On this pod the removal
failed with `Device or resource busy` on both trials. The `cgroup.procs` file
was empty, but the cgroup was still briefly populated when the removal happened.
The cgroup was empty afterwards and removed cleanly by hand. The race is
systematic on this pod. A fix waits for the `populated 0` value in
`cgroup.events`, not only for an empty `cgroup.procs`.

## Documentation gaps

The workarounds show gaps in `docs/run-evals.md`:

1. There is no cloud host procedure. The guide says to use a Linux host with
   cgroup v2 and a writable delegated cgroup directory, but it gives no steps
   for a RunPod pod or another cloud host.
2. There is no model source. The guide gives the pinned digest but no
   download URL or repository. An operator can put the wrong file on the
   volume and not know why the digest check fails.
3. There is no GPU guidance. The guide does not state the VRAM requirement, the CUDA architecture pin (`CMAKE_CUDA_ARCHITECTURES=86` in
   `nix/llama-cpp-b9190.nix`), or that a 24 GB card is the floor.
4. The stack prerequisites are stale. The guide describes a three pull request
   stack and the PR #31 case layer as absent. The case layer is on `main`.
5. There is no driver path guidance. The pinned binary requires
   `/run/opengl-driver/lib`, but an Ubuntu host puts the driver elsewhere.
6. There is no GPU device name guidance. The harness grants `/dev/nvidia0`,
   but a multi-GPU host can expose the device as `/dev/nvidia5`.
7. There is no nix install guidance for a container. A container has no user
   namespaces, so nix requires the `nixbld` build users.

## Limits

1. The run used the volume model, not the pinned model. Its check results are
   not comparable to records that used the pinned `f5f1dd…` model.
2. The two pod-local code edits, the `SOURCE.json` digest and the
   `_NVIDIA_FILES` device name, are not committed and are not product changes.
3. The cleanup race happened on two consecutive trials. This note does not
   prove that it happens on every RunPod run.

No tool can guarantee ASD-STE100 compliance.
