# Nono sandbox spike

## Result

`nono-py==0.16.0` passed the preregistered Linux gate on 2026-12-11.
The required operations need no Nono CLI. Nono can proceed to macOS and Metal
qualification. The Linux result does not select the final sandbox or an eval
framework. Keep Fence until the macOS gate passes.

The protocol is in
`docs/research/2026-12-11-nono-sandbox-qualification.md`.

## Current integration

This directory keeps the original qualification probe and its evidence. The
maintained adapter is `spikes/shared/satyrn_nono`. The engines select it with
`--sandbox nono`. The shared package applies the same grants and the same
sandbox behavior as this probe. Use the probe only to repeat a qualification.

The shared adapter resolves the CUDA runtime without a workaround. Nono already
grants `/run/opengl-driver`, so a plain start of the inference executable finds
`libcuda.so.1`.

## Linux evidence

- All ten real SDK behavior checks pass.
- Two parallel trials cannot read or write each other's private paths.
- The agent can reach local HTTP inference through the Nono proxy. Direct
  external TCP, UDP, and proxied external HTTP requests fail.
- Timeout and external cancellation stop descendants.
- Qwen3.8 27B runs on the RTX 3090 inside Nono. llama.cpp offloaded 66 of 66
  layers to CUDA0 and allocated a 15339.44 MiB CUDA model buffer.
- Two sandboxed requests returned identical responses with the expected marker.
- No trial worker or inference process remained after the runs.

`evidence/linux-behavior.json` contains the behavior records and diagnostic
attempts. `evidence/linux-cuda.json` contains the final hardware result.
`evidence/linux-cuda-attempts.json` preserves the earlier failed CUDA results.
Raw logs and trial files are not stored in the repository.

## Required integration boundaries

- Use `seccomp` enforcement on Linux. Use the default enforcement mode on
  macOS.
- Use `proxy_only()` for the agent and allow only the local inference host.
  Set `NO_PROXY` and `no_proxy` to empty strings. Nono otherwise bypasses the
  proxy for loopback, and the kernel denies the direct connection.
- Use `block_network()` for the verifier.
- Track the Nono child process group for external cancellation. It is separate
  from the wrapper process group.
- Grant the trusted Linux inference server read-write access to `/proc`. CUDA
  writes thread names under `/proc/self/task`. Do not give this grant to the
  agent.
- Grant the inference server read access to
  `/sys/devices/system/cpu/online`, the NVIDIA devices, and the model.
- Enable llama.cpp debug logging with `-lv 4` for tensor-placement evidence.
- Do not use `nono_py.limited.run` without installing the Nono CLI. The spike
  does not require that helper.

## Reproduce the behavior checks

Enter this command from this directory:

```sh
PYTHONPATH=tests:../shared uv run --no-project --with nono-py==0.16.0 \
  python -m unittest discover -s tests -v
```

The checks use real Nono enforcement. The external-network check requires a
positive control connection to `1.1.1.1:443` from the host.

## Reproduce the CUDA check

Prepare a local profile with the fields in
`../shared/host-profile.example.json`. The profile must name the pinned
llama.cpp executable, model, revisions, and model digest. Keep the local profile
outside the repository.

```sh
PYTHONPATH=tests:../shared uv run --no-project --with nono-py==0.16.0 \
  python qualify_cuda.py /path/to/host-profile.local.json evidence/linux-cuda.json
```

The command removes raw trial files. Set `SATYRN_NONO_DEBUG_LOG` to a path in
temporary storage only when a diagnostic needs the raw runtime log.

## Metal qualification

The behavior harness selects the default enforcement mode and uses `ps` for
process inspection on macOS. A macOS contributor must do the same ten checks.
The contributor must also add the equivalent Metal inference worker and record
tensor placement, two identical responses, and process cleanup. These macOS
paths are unverified on the Linux host.

See the [macOS contributor procedure](MACOS.md) for host preparation, behavior
checks, Metal requirements, and evidence handling.
