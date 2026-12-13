# Metal under Nono on the M3 host

- Status: exploratory screen, passed
- Date: 2026-12-13

## Purpose

This screen answers one question. Can this host operate the pinned llama.cpp
Metal path inside Nono? The answer is a prerequisite for the M3.3 harness
work. It is not a product decision and not a comparison.

A screen is an informal eval run. It needs no preregistration. It cannot
support a comparative claim. The [SDD rules](../sdd.md) define the record
requirements.

## Inputs

| Input | Value |
| --- | --- |
| Host | macOS 27.2.1, build 26B131, Apple M5 Max, arm64 |
| Nono | `nono-py==0.16.0` |
| llama.cpp | `b9190`, commit `b64739ea393b3c9d07cc9907e0a611f707838051` |
| llama.cpp source | Tarball from `SOURCE.json`, SHA-256 `cdaeccf71b2af64847eb0b06dd0e852c0a2330c0983b7327cd257d3d1cd03694` |
| llama.cpp build | Metal enabled, AppleClang 21.0.0.21000401 |
| Model | `Qwen3.8-27B-Q4_K_M.gguf` |
| Model digest | `e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520` |
| Python | 3.14 from `uv` |
| Harness | `spikes/shared` from `m3-eval-framework` at `c60822c` |

The harness on `m3-eval-framework` is part of pull request 18. The branch
`m3.3-pydantic-nono` has no `spikes` directory at this time. Thus this screen
operated the harness in the
[`m3-eval-framework`](https://github.com/satyrn-ai/satyrn-evals/tree/m3-eval-framework/spikes/shared)
worktree.

The build used the pinned source tarball. The build passes the version pin in
`SOURCE.json`. The local Homebrew `llama.cpp` build `1.1.1` does not pass that
pin, so it cannot run this command.

## Deviations

The model file is not the pinned file. The pinned digest is
`f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`. The host
holds the lmstudio-community copy. The [Nono Metal verification
plan](https://github.com/satyrn-ai/satyrn-evals/blob/m3-eval-framework/docs/plans/2026-12-13-nono-metal-verification.md)
records the same deviation in amendment A1. The result applies to the local
file only.

## Run 1: the OpenSSL grant

The first run failed. The inference server did not become ready in 600
seconds. The health request returned "connection refused".

The runtime log showed the cause:

```text
dyld[...]: Library not loaded: /opt/homebrew/opt/openssl@4/lib/libssl.4.dylib
  Referenced from: .../llama.cpp-b9190/build/bin/llama-server
  Reason: tried: '/opt/homebrew/opt/openssl@4/lib/libssl.4.dylib' (blocked by sandbox)
```

The host profile granted the llama.cpp build directory only. The pinned build
links OpenSSL from Homebrew. The [macOS gate
record](https://github.com/satyrn-ai/satyrn-evals/blob/m3-eval-framework/docs/research/2026-12-13-macos-metal-gate.md)
names this grant as required.

The fix added `/opt/homebrew/opt/openssl@4/lib` to the `llama.cpp` toolchain
paths in the local host profile.

## Run 2: the hardware qualification

The command:

```sh
cd spikes/shared
PYTHONPATH=. uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m satyrn_sandbox.qualify hardware --sandbox nono \
  --host-profile host-profile.local.json \
  --output macos-nono-hardware.json
```

The qualification returned `overall_status: passed`. All five records passed.

| Record | Result | Observation |
| --- | --- | --- |
| `metal-startup` | passed | `offloaded 66/66 layers to GPU` |
| `metal-generation` | passed | Two identical marker responses |
| `metal-network-denial` | passed | Agent exit `1` |
| `metal-outside-write-denial` | passed | Agent exit `1`, no host file |
| `nono-hardware-cleanup` | passed | Loopback port closed |

The runtime log showed `found device: Apple M5 Max` and `picking default
device: Apple M5 Max`. The model buffer was `16021.46 MiB` on `MTL0`. The KV
cache buffer was `2048.00 MiB`. There was no CPU fallback and no Metal
compiler error.

The inference profile contained one platform rule:

```text
(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))
```

The agent profile contained no GPU rule. The inference profile blocked the
network and allowed one loopback port.

## What the screen shows

Nono can operate the pinned llama.cpp Metal path on this host. The existing
profile code needs one local grant for the Homebrew OpenSSL library. The
documented `AGXDeviceUserClient` rule is sufficient for this build.

The result applies to the inference phase. It says nothing about the task, the
agent, or the engine.

## Limits

- The screen has one run on one host.
- The model file is not the pinned file.
- The generation probe used Python. The Pi agent, the Node runtime, and the
  agent profile path did not run.
- The behavior preflight of 12 rows did not run.
- No engine trial ran. The screen makes no claim about task success, latency,
  or quality.
- The hardware preflight keeps only a SHA-256 digest of the runtime log. The
  retained log in this record comes from a separate attempt with a preserved
  trial root. M3.3 must decide whether the run capture needs the log itself.

## Evidence

The raw evidence is outside the repository at
`$HOME/satyrn-evidence/2026-12-13-m3-metal-screen`.

| File | SHA-256 |
| --- | --- |
| `host-profile.local.json` | `2f53f9246cfcd57fbf24bbc267af7f3fa37e1a823e0f980e9100a525221e63f7` |
| `macos-nono-hardware.json` | `55a9f8024341507200b91d33118e4b79f73b34affb9f7b10d05746226ca89bb7` |
| `debug-run/inference.stderr.log` | `7d90da4d34b2fe52050b4e1b78e7a50b0155d1c972f7227feefd5d7b68f638dc` |

The host profile digest that the qualification record names is
`2f53f9246cfcd57f`.

## Next steps

1. Add `/opt/homebrew/opt/openssl@4/lib` to the `llama.cpp` toolchain paths in
   the M3.3 host profile.
2. Use the pinned `b9190` build for trials. The Homebrew build `1.1.1` fails
   the revision preflight.
3. Run the behavior preflight and one trial before the M3.3 plan closes.
4. Decide whether the run capture keeps the inference runtime log.

No tool can guarantee ASD-STE100 compliance.
