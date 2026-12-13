# macOS with Metal: the six-trial matrix

You need an Apple Silicon Mac and permission to use its GPU. This page lists
the steps, the expected result, and the failure signatures to report.

Linux evidence cannot satisfy this gate. The same six trials must run here.

## What the six trials are

Three engines, two sandbox providers, one task.

| Engine | Provider |
| --- | --- |
| Custom runner | Fence |
| Custom runner | Nono |
| Pydantic Evals | Fence |
| Pydantic Evals | Nono |
| Harbor | Fence |
| Harbor | Nono |

## Before you start

1. Install the Fence binary and the Nono Python package. The pins are in
   `spikes/shared/host-profile.example.json`.
2. Put the model file at the path in that profile. Use a Metal-capable pinned
   llama.cpp runtime.
3. Copy `host-profile.example.json` to `host-profile.local.json` and set the
   executable paths, the model path, and its SHA-256.
4. Run the preflight:

```sh
cd spikes/shared
uv run --no-project --python 3.14 --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m satyrn_sandbox.qualify behavior --sandbox fence \
  --host-profile host-profile.local.json --output evidence/macos-fence-behavior.json
```

Replace `behavior` with `hardware` to check the Metal inference path.

Change `--sandbox fence` to `--sandbox nono` for the second run. The preflight
must report `qualified: true`. If it does not, stop and report the failed row.

## Run the three engines

```sh
cd spikes/2026-12-10-agentclinic-three-engine
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.custom_engine --sandbox fence
```

Repeat with `--sandbox nono`, then with `python -m agentclinic.pydantic_engine`,
and add `--with pydantic-evals==2.80.0` to the command. Each run writes a
record under `runs/`.

## Run Harbor

```sh
HARBOR_TELEMETRY=0 PYTHONPATH=../shared:. uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 --with harbor==0.28.0 \
  harbor run --path harbor/agentclinic \
  --env satyrn_fence.harbor_environment:FenceEnvironment \
  --ek host_profile_path="$PWD/../shared/host-profile.local.json" \
  --agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent \
  --model satyrn-local/qwen3.8-27b \
  --verifier agentclinic.harbor_verifier:AgentClinicVerifier \
  --job-name matrix-harbor-fence --jobs-dir runs/matrix \
  --n-samples 1 --n-concurrent 1
```

Change the environment class to
`satyrn_nono.harbor_environment:NonoEnvironment` for the Nono trial.

## What each trial must show

A trial counts only when all of these hold:

1. The agent completes.
2. The grader completes.
3. The record holds the four expected check identifiers.
4. The record holds a layout result.
5. No sandbox error and no cleanup error.

The record field `mechanical_status` must be `valid`. The field `check_status`
records the result of the checks and does not decide validity.

## Failure signatures to report

Report the record and the log line. Do not repair the result.

| Signature | Meaning |
| --- | --- |
| `panic(main thread): abort() called` from Bun | A base grant is missing, most likely `/dev`, `/proc`, `/sys`, or `/run` |
| `command not found: uv` | The sandbox replaced the search path |
| `Permission denied` on the workspace | The verifier grant is missing |
| `sandbox: Path does not exist` | A granted path is not created before the sandbox starts |
| `libcuda` or `libggml` cannot be found | The inference profile does not reach the Metal or CUDA library path |
| macOS `--env` selector reports no Seatbelt support | Record the message and stop |

## Results to send

Send the six records, the preflight output for both providers, and the macOS
version, the chip name, and the pinned llama.cpp revision. Keep the raw trial
files out of the repository.
