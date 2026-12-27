# Satyrn Agent eval support

- Status: approved design
- Date: 2026-12-25
- Issue: [satyrn-evals#59](https://github.com/satyrn-ai/satyrn-evals/issues/59)
- Related: [satyrn-agent#101](https://github.com/satyrn-ai/satyrn-agent/issues/101),
  [eval harness design](2026-12-13-eval-harness-design.md), and
  [operator guide](../run-evals.md).

## Purpose

The harness can select `satyrn-agent` as the coding agent. `satyrn-agent`
runs its own model process, so the agent sandbox owns the model and GPU grants
and the harness starts no inference server. This design states the selection,
sandbox, version, trace, and hardware contracts for that agent. Pi stays the
default agent.

## Selection and command

`run --agent satyrn-agent` selects the agent. The harness starts the headless
command with the selected model path and context window:

```text
satyrn-agent --non-interactive --prompt <text> --nothink --request-limit 200
  --model <model-path> --ctx <context-window>
```

For a prompt sequence, the command uses `--prompt-sequence-file <path>` in one
process. The agent phase sets `DS4PY_HOME` to the trial's private state
directory, `DS4_LIB` to the first `libds4.*` path in the host profile's
`satyrn-agent` toolchain entry when one exists, and `DS4_LOCK_FILE` to a file
in the trial scratch directory.

## Host profile and version pin

`SOURCE.json` pins the `satyrn-agent` version. The optional
`toolchain_paths.satyrn-agent` entry in the host profile lists the executable
first and its native library paths after it. The toolchain fragment may add an
optional `satyrn-agent` revision, which must equal the `SOURCE.json` pin.

Preflight runs `satyrn-agent --version` and requires one semantic version line
on stdout with empty stderr that equals the pin. The executable digest remains
a later addition until `satyrn-agent` supplies a package digest probe.

## Sandbox grants

The `satyrn-agent` agent phase owns the GPU and model grants. It grants the
selected model weights read-only, the declared `satyrn-agent` toolchain paths
read-only, the workspace and scratch space read-write, and the private state
directory read-write.

On Linux, the hardware grant adds write access to `/proc`, read access to
`/sys/devices/system/cpu/online`, write access to the NVIDIA device files, read
access to `/dev/nvidia-caps`, and read access to `/run/opengl-driver` when that
path exists.

On macOS, the hardware grant adds read access to the Metal directories, read
access to `/bin` and `/private/var/select` for the agent shell, and read and
write access to `/tmp` and `/private/tmp`. The ds4 native code stages the
session payload in `/tmp`, and `DS4_LOCK_FILE` moves only the lock file.

The `/tmp` grant is wider than the other agent grants. The agent phase can read
and write shared temporary paths, so one trial is not isolated from the
temporary files of the host. A narrower staging path needs a configurable
temporary payload directory in ds4. Issue #59 records this limit.

The verifier and application sandboxes keep their restricted grants and do not
receive the model path or the GPU grants.

## Trace contract

`satyrn-agent` writes session events at
`$DS4PY_HOME/sessions/<session>/events.jsonl`. The harness adapts the newest
session to the Pi trace contract:

- `run_start` maps to `agent_start`, and `run_end` maps to `agent_end`.
- `model_step` maps to `turn_end`. A `model_usage` event with `usage` holding
  integer `input`, `output`, and `totalTokens` maps to `message_end` with role
  `assistant` and that usage. A `model_step` payload with the same usage also
  maps to `message_end` for older logs.
- `FunctionToolCallEvent` maps to `tool_execution_start` and
  `FunctionToolResultEvent` maps to `tool_execution_end`, with failure state
  preserved.
- `before_compact` maps to `compaction_start`, and a `compaction_finished`
  event with outcome `compacted` maps to `compaction_end`.
- `offload_evidence` holds string `backend`, `gpu`, `model`, and
  `offload_state`. The harness records the formatted evidence on the trial
  hardware block and marks hardware qualified only when the complete event
  exists.

## Live acceptance limit

The CPU-side contract and fake-provider tests run on this repository. The
version probe, `model_usage` event, and offload evidence event come from
[satyrn-agent#110](https://github.com/satyrn-ai/satyrn-agent/pull/110), so this
pull request must merge after that one. A live trial needs a Linux CUDA host
with the pinned model. That live trial remains pending and must not be
replaced by a fake-provider result.
