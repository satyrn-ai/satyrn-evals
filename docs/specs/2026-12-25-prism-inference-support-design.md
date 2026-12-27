# PrismML inference server support

- Status: implemented
- Date: 2026-12-25
- Issue: [satyrn-evals#76](https://github.com/satyrn-ai/satyrn-evals/issues/76)
- Related: [harness design](2026-12-13-eval-harness-design.md),
  [host profile design](2026-12-20-devenv-host-profile-design.md),
  [ADR 0007](../adr/0007-accept-the-prismml-llama-cpp-server.md), and the
  [operator guide](../run-evals.md).

## Purpose

Some small models use PQ2_0 weights that do not load in the upstream llama.cpp
server pinned by `SOURCE.json`. The harness now accepts the pinned PrismML
llama.cpp fork as an alternative inference server while it keeps upstream
llama.cpp as the default.

## Pinned engines

`SOURCE.json` holds two inference pins:

| Engine | Revision | Version output match |
| --- | --- | --- |
| `llama_cpp` | `b9190+b64739ea393b3c9d07cc9907e0a611f707838051` | `9190` and `b64739e` |
| `prism_llama_cpp` | `prism-b12335-2a9effa+2a9effa08` | `12335` and `2a9effa` |

Both rules match the `build` field and the first 7 characters of `source_commit`
from `SOURCE.json`.

The PrismML pin records the release URL
`https://github.com/PrismML-Eng/llama.cpp/releases/download/prism-b12335-2a9effa/llama-prism-b12335-2a9effa-bin-macos-arm64.tar.gz`.
The pinned binary reports `build 12335, commit 2a9effa08`.

## Host profile

`host-profile` keeps its default behavior and uses the fragment inference
server and revision. It gains an optional `--inference-executable <path>`
argument. When the operator supplies it:

1. The executable must be an absolute executable file.
2. The command runs `<path> --version` and requires a match for one pinned
   engine.
3. The profile records that executable and the matching pinned revision.
4. The `llama.cpp` toolchain grants include the executable and its parent
   directory, so the inference sandbox can run it and read its libraries.

The inference server startup and the sandbox preflight accept either pinned
revision. A revision or version mismatch still fails before the trial starts.
The server arguments and HTTP test interface do not change.

## Tests

The tests cover the PrismML version probe, a PrismML server startup and
generation path, host profile generation with the override, and rejection of
an executable whose version matches no pinned engine. Upstream llama.cpp
remains covered as the default.
