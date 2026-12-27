# macOS Metal gate record

- Status: not complete
- Date: 2026-12-13

This record comes from the comparison branch `m3-eval-framework` at `d52be7d`.
The links below the Current operator path section name files on that branch at
`d52be7d`. This branch does not hold them.

## Current operator path

Read [Run the eval harness](../run-evals.md#macos-with-metal) for the current
macOS procedure. This record is historical evidence, not an operator recipe.

The current harness requires model digest
`f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.
This record used weights with digest
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`.
The pinned-model check rejects those weights. If you have the pinned weights
and a local host profile, qualify the case on a Linux host with cgroup v2
before a real trial.

## Purpose

This note records the macOS attempt for the M3 acceptance matrix. The aim was
six engine trials with Metal inference. The attempt stopped at the preflight.
The six trials did not operate.

## Host and inputs

| Input | Value |
| --- | --- |
| Host | macOS 27.2.1, Apple M5 Max, 128 GiB, arm64 |
| Fence | 0.1.68 with the `40dfbb44c019` patch, built with Go 1.26.10 |
| Nono | `nono-py==0.16.0` |
| llama.cpp | `b9190+b64739ea393b3c9d07cc9907e0a611f707838051`, Metal |
| Pi | 1.6.1 |
| Python | 3.14 |

The host profile is `spikes/shared/host-profile.local.json`. Git ignores this
file.

Two inputs differ from the pinned values:

1. The local model file has the digest
   `e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`.
   `SOURCE.json` pins
   `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.
   The [Nono macOS behavior
   record](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/2026-12-11-nono-sandbox/evidence/macos-behavior.json)
   names this file as the lmstudio-community copy.
2. The host had Pi 1.10.0. The attempt used Pi 1.6.1 from a local installation.

## Preflight results

The commands are in
[`MACOS.md`](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/2026-12-10-agentclinic-three-engine/MACOS.md). Each
provider received one behavior check and one hardware check.

| Check | Provider | Result | Record |
| --- | --- | --- | --- |
| Behavior | Fence | Failed, 1 row of 12 | [macos-fence-behavior.json](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/shared/evidence/macos-fence-behavior.json) |
| Behavior | Nono | Passed, 12 rows | [macos-nono-behavior.json](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/shared/evidence/macos-nono-behavior.json) |
| Hardware | Fence | Failed at the Metal device | [macos-fence-hardware.json](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/shared/evidence/macos-fence-hardware.json) |
| Hardware | Nono | Passed, Metal offload | [macos-nono-hardware.json](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/spikes/shared/evidence/macos-nono-hardware.json) |

The first behavior attempt failed on an incomplete host profile. The stored
records are the last attempts. No failed result became a pass.

## Fault 1: the Fence agent opens an external connection

The Fence behavior record fails the row
`test_direct_and_proxied_external_network_are_denied`. An external TCP connect
to `1.1.1.1:443` exits `0` inside the agent sandbox.

The agent profile sets `allowLocalOutbound` to `true`. Fence on macOS writes
this Seatbelt rule for that value:

```text
(allow network-outbound (local ip "localhost:*"))
```

A diagnostic profile with `allowLocalOutbound` set to `false` denies the same
connect with `Operation not permitted`. The design states the agent profile
"denies all external network access" in
[`2026-12-10-fence-three-engine-sandbox-design.md`](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/docs/specs/2026-12-10-fence-three-engine-sandbox-design.md).

The other 11 test rows pass. The loopback inference row passes. The suite
cleanup row fails because the suite has a failed row.

## Fault 2: Fence cannot use Metal on macOS

The Fence hardware record contains these lines:

```text
ggml_metal_init: picking default device: (null)
ggml_metal_init: error: failed to create command queue
ggml_backend_metal_device_init_backend: error: failed to allocate context
```

The same executable on the host reports `Apple M5 Max`, offloads
66 of 66 layers, and answers `/health` with `{"status":"ok"}`.

[Fence issue #210](https://github.com/fencesandbox/fence/issues/210) gives the
cause. The Seatbelt profile allows `iokit-open` for three user-client classes.
Metal needs the GPU device user client `AGXDeviceUserClient`. Fence has no
configuration field for this class. The issue is open and requests an opt-in
GPU allowance.

Nono passed after the inference profile received the rule that the Nono
`--allow-gpu` flag adds:

```text
(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))
```

The Nono record shows Metal offload and two identical marker responses. The
shared Nono profile now carries this rule for a Darwin inference phase with
hardware access.

Nono added the flag in [PR
#610](https://github.com/nolabs-ai/nono/pull/610) and tightened the rule to one
class in [PR #635](https://github.com/nolabs-ai/nono/pull/635). [Issue
#2200](https://github.com/nolabs-ai/nono/issues/2200) records that llama.cpp
uses the GPU and MLX fails at a Metal shared event. [Issue
#1717](https://github.com/nolabs-ai/nono/issues/1717) records the Vision and
ANE limits of the single class. The AgentClinic preflight uses llama.cpp only.
The nono-py package has no first-class GPU method, so the profile uses the
`platform_rule` API.

## Host profile work

Three host profile changes were necessary for the provider checks. They
are local configuration. They are not in Git.

1. Python: Nono rejected the symbolic link to the venv interpreter. The
   profile now names the real interpreter.
2. llama.cpp: the pinned build links
   `/opt/homebrew/opt/openssl@4/lib/libssl.4.dylib`. The profile now grants
   that directory.
3. Python: the profile now grants the uv CPython base directory. The
   interpreter reads `libpython3.14.dylib` from it.

## Historical next steps

These steps record the plan at the time of the attempt. Do not use them as the
current operator procedure.

Two Fence changes were necessary. The Nono Metal grant was complete.

1. Fence needed a macOS agent network policy that permitted the loopback
   inference port and denied every external destination.
2. Fence needed the GPU allowance from upstream issue #210 or a patch to the
   pinned Fence build. The inference profile needed to permit
   `AGXDeviceUserClient`.

The plan was to do the Fence preflight again after those changes. If Fence
qualified, the plan was six trials in `MACOS.md`.

The Nono Metal path has its own preregistered verification plan in
[2026-12-13-nono-metal-verification.md](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/docs/plans/2026-12-13-nono-metal-verification.md).
The [verification result](https://github.com/satyrn-ai/satyrn-evals/blob/d52be7d/docs/research/2026-12-13-nono-metal-verification-result.md)
records the first run.

No tool can guarantee ASD-STE100 compliance.
