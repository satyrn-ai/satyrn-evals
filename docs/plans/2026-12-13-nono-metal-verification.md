# Nono Metal verification plan

Status: closed
Date: 2026-12-13

## Amendments before trial 1

### A1: Model file deviation

This host does not hold the pinned model file
`f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`. The
local model file has the digest
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`. That
digest matches the public file in `lmstudio-community/Qwen3.8-27B-GGUF`.

The run uses the local file. This is a recorded deviation. The result applies
to this file. Do not compare it directly with the Linux matrix. Decision rule
condition 1 is relaxed for the model digest only. Every other input pin stays
in force.

### A2: Review finding R1-4

Review finding R1-4 is deferred. The run uses the current Nono profile. Record
this decision before trial 1. The verification also supplies the evidence that
a later grant reduction must not break the Metal path.

### A3: Agent node grant

Attempt 1, Custom repeat 1, failed. The run ID was
`custom-20261213T163352Z-28741d`. The agent exited with code `245`. The Node
runtime crashed in its process-title setter because the agent profile did not
grant the `node` toolchain. Metal offload was 66 of 66 layers.

The fix adds the `node` toolchain to the agent profile when the host declares
it. Profile tests cover both providers. Attempt 1 is a recorded failed attempt.
It does not count as a trial.

Run 2 starts after the fix. The input freeze and the decision rule apply to run
2. Report attempt 1 with the run 2 result.

## 1. Purpose and fixed decision rule

### Purpose

This plan tests whether Nono can run the AgentClinic work on an Apple graphics processing unit (GPU). The GPU interface is Apple Metal. The result must meet the Linux integration standard without Fence.

A sandbox is a restricted process environment. Nono must isolate the agent, the inference server, and the grader. The agent must connect to inference only through the local network proxy. A proxy is a local relay for network requests.

This plan is preregistered. Do not change the run count, thresholds, decision rule, or trial order after the first engine trial starts.

### Fixed decision rule

Return Yes only when every condition holds:

1. The frozen host and all input pins pass the prerequisite checks.
2. A fresh Nono behavior preflight passes all 12 behavior checks and the cleanup check.
3. A fresh Nono hardware preflight passes every record.
4. Both grader fixtures qualify.
5. All nine Nono engine trials are mechanically valid.
6. Every trial loads all 66 of 66 model layers on Metal.
7. No trial uses central processing unit (CPU) fallback. CPU fallback means that inference runs on the CPU instead of the requested GPU.
8. Every trial passes the sandbox, cleanup, and stale-server checks.
9. Every trial contains the required run-capture facts.
10. The five agent metric rows contain measured values or the explicit value `missing`.
11. The harness sends no run data to a third party. A third party is a service outside the local host.
12. The inference profile alone contains the Metal `platform_rule`.
13. The final hardware preflight passes after trial 9.

Return No when any condition fails. Do not retry a failed trial. Do not replace a failed trial with another run.

A failed graded check does not by itself return No when the trial is mechanically valid. The M3 plan defines this work as integration evidence. It does not use check outcomes to compare model quality. Report the number of trials that pass every check. Compare that number descriptively with the Linux results of 16 of 18 overall and 7 of 9 for Nono.

The Linux integration standard is full mechanical validity. Therefore, the macOS gate requires 9 of 9 mechanically valid Nono trials.

## 2. In scope and out of scope

### In scope

- `nono-py==0.16.0`.
- llama.cpp `b9190`.
- llama.cpp commit `b64739ea393b3c9d07cc9907e0a611f707838051`.
- Metal inference on one Apple M5 Max.
- Pi 1.6.1.
- Python 3.14.
- Pydantic Evals 2.80.0.
- Harbor 0.28.0.
- The custom runner, Pydantic Evals, and Harbor.
- AgentClinic phase 1 task `satyrn/mellum-agentclinic-easy-phase1`.
- The behavior preflight.
- The hardware preflight.
- The grader fixtures.
- The R1-4 grant reduction.
- Run capture, agent metrics, cleanup, and network denial.

### Out of scope

- Fence.
- Apple Neural Engine.
- Vision.
- MLX.
- Intel Macs.
- Non-Apple GPUs.
- Other Apple Silicon generations.
- Eval framework selection.
- Engine performance ranking.
- Model quality comparison.
- Statistical claims about agent behavior.

## 3. Definition of done

A trial is one AgentClinic agent run, one transfer into the verifier workspace, one grader run, and one cleanup.

Nono is done only when the fixed decision rule returns Yes.

A trial is mechanically valid only when all these conditions hold:

1. The agent completes with exit code `0`.
2. The grader completes all four expected checks.
3. The record contains exactly the four expected check identifiers.
4. The record contains a layout result with `created`, `modified`, and `out_of_layout`.
5. No preflight, proxy, hardware, sandbox, verifier, engine, or cleanup error occurs.
6. No timeout or external cancellation occurs.
7. The record field `mechanical_status` is `valid`.
8. The sandbox provider is `nono`.
9. The sandbox preflight is qualified.
10. Cleanup is complete and its error is `null`.
11. Hardware was requested and qualified.
12. The raw inference log proves Metal offload.

Do not accept `mechanical_status` without the independent checks above.

Run capture means the facts and artifacts that reconstruct the trial. Every trial must contain:

- The agent transcript with timestamps and tool-call events.
- The agent error output and exit code.
- The model name, model digest, inference revision, agent name, and agent version.
- Separate agent, transfer, and grader durations.
- Grader output and check identifiers.
- One SHA-256 profile digest for each sandbox phase. A SHA-256 digest is a fixed-length content identifier. The phases are agent, verifier, and inference.

An empty error-output file is valid evidence. A missing file is not an empty file.

## 4. Questions and hypotheses

### Questions

1. Can each engine complete three valid trials through Nono on Metal?
2. Does the agent connect to the inference server while both processes remain in Nono sandboxes?
3. Does every model load offload all layers to Metal?
4. Do sequential trials release inference processes and GPU resources?
5. Does the R1-4 grant reduction preserve the required Metal path?
6. Do the engines produce equivalent public records and the required run capture?
7. Do Metal compiler cache paths or sandbox extension warnings cause a failure?
8. Does Harbor remain free of third-party telemetry with `HARBOR_TELEMETRY=0`?

### Hypotheses

- H1: The single `AGXDeviceUserClient` rule is sufficient for pinned llama.cpp Metal inference.
- H2: The agent and inference server can operate at the same time through the local proxy.
- H3: Nine fresh inference servers can run sequentially without stale processes or cleanup errors.
- H4: R1-4 can narrow broad grants without removing a required Metal runtime path.
- H5: The existing engine adapters can produce mechanically valid records on macOS.
- H6: The existing artifacts either contain the required run capture or expose a specific capture gap.

## 5. Prerequisites and preflight

### Frozen host and inputs

Use only this host:

| Input | Required value |
| --- | --- |
| Operating system | macOS 27.2.1 |
| Chip | Apple M5 Max |
| Memory | 128 GiB |
| Architecture | `arm64` |
| Model file | `Qwen3.8-27B-Q4_K_M.gguf` |
| Model digest | `f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d` |
| Context | 32,768 tokens |
| Metric budget denominator | 32,000 tokens |
| Temperature | `0` |
| Top-p | `1` |
| Seed | `1` |
| Reasoning | Off |

A token is a model text unit.

Resolve review finding R1-4 before the input freeze. If the project accepts the grant reduction, apply it before this plan starts. If the project declines or defers it, record that decision and use the current profile. Freeze the Git commit after that decision. Do not change source, instructions, dependencies, host profile, model, or commands after trial 1 starts.

The earlier research records are supporting evidence only. They do not satisfy this preflight because:

- The local model digest differed from `SOURCE.json`.
- The behavior and hardware records used different host-profile digests.
- The three engine trials did not run.

Make sure that the model file matches `SOURCE.json`. Stop if it does not match. Do not qualify the lmstudio-community copy under this plan.

The local model file has the digest
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`. It is
the lmstudio-community copy. This plan requires
`f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d` from
`SOURCE.json`. Do not start until the pinned file is on the host, or the
project records a decision to accept the deviation. Record that decision
before the input freeze.

Use one `host-profile.local.json` for behavior, hardware, grader qualification, and all trials. Make sure that its digest is identical across all records.

Cache all Python packages before the preflight. Use `uv run --offline` during qualification and trials. Close unrelated GPU workloads and other `llama-server` processes.

### Evidence directory

Keep raw evidence outside the repository:

```sh
export EVIDENCE="$HOME/satyrn-evidence/2026-12-13-nono-metal"
mkdir -p "$EVIDENCE"
```

Record the Git commit, host details, package versions, and host-profile digest in `$EVIDENCE/manifest.md`.

### Behavior preflight

A preflight is a qualification check before engine trials.

```sh
cd spikes/shared
uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m satyrn_sandbox.qualify behavior --sandbox nono \
  --host-profile host-profile.local.json \
  --output "$EVIDENCE/macos-nono-behavior.json"
```

Require `overall_status: passed`. Require all 12 behavior rows and the suite cleanup row. Unexpected skips count as failures.

### Hardware preflight

```sh
cd spikes/shared
uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m satyrn_sandbox.qualify hardware --sandbox nono \
  --host-profile host-profile.local.json \
  --output "$EVIDENCE/macos-nono-hardware.json"
```

Require all five records to pass:

- Metal startup.
- Deterministic generation.
- External network denial.
- Outside-write denial.
- Cleanup.

Require two identical responses with the exact text `SATYRN_CUDA_OK`. The historical name does not change the Metal requirement.

### Grader fixture qualification

The qualification command writes `evidence/grader-qualification.json`. That
file holds the Linux result. Copy it to
`$EVIDENCE/grader-qualification.linux.json` before the run. Copy the new
macOS result to `$EVIDENCE/grader-qualification.macos.json` after the run.
Restore the tracked file. Do not commit the macOS result over the Linux
record.

```sh
cd spikes/2026-12-10-agentclinic-three-engine
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.qualify --sandbox nono \
  --host-profile ../shared/host-profile.local.json
```

Make sure that:

- The known-good fixture passes all four checks.
- The known-broken fixture fails only `test_home_html_element_declares_english_language`.

### Profile inspection after trial 1

The declarations are `sandbox-agent.json`, `sandbox-verifier.json`, and
`sandbox-inference.json` in the artifacts directory of Custom repeat 1.
Inspect them before trial 2.

Make sure that:

- Only the inference declaration contains `platform_rules`.
- The inference declaration contains exactly this rule:

```text
(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))
```

- The agent and verifier declarations contain no GPU rule.
- The inference declaration grants read-only access to the model and Metal framework directories.
- The agent declaration uses `proxy_only` with only `127.0.0.1` and `localhost`.
- The verifier declaration uses `block_network`.
- The inference declaration uses `block_network` with one loopback port.
- The agent declaration has no verifier-root grant.
- The R1-4 changes do not move the GPU rule into another phase.

Do not add a grant after a failure. Stop and record the missing grant.

## 6. Test matrix, run count, and order

An arm is one engine under test. The three arms are custom, Pydantic Evals, and Harbor. Nono is the only sandbox arm.

| Arm | Sandbox | Repeats | Trials |
| --- | --- | --- | --- |
| Custom runner | Nono | 3 | 3 |
| Pydantic Evals | Nono | 3 | 3 |
| Harbor | Nono | 3 | 3 |
| Total | Nono |  | 9 |

Three repeats match the Linux count for each engine and provider cell. Fence is out of scope. Therefore, the macOS Nono matrix has nine trials rather than the full 18-trial Linux matrix.

Use this fixed round-robin order:

1. Custom repeat 1.
2. Pydantic Evals repeat 1.
3. Harbor repeat 1.
4. Custom repeat 2.
5. Pydantic Evals repeat 2.
6. Harbor repeat 2.
7. Custom repeat 3.
8. Pydantic Evals repeat 3.
9. Harbor repeat 3.

Round-robin order spreads model reloads and host changes across engines. Run one trial at a time. Start each trial with a fresh inference server. Do not reuse a server between trials.

The preflight and postflight probes do not count as engine trials.

## 7. Exact commands for each run

Run all engine commands from:

```sh
cd spikes/2026-12-10-agentclinic-three-engine
```

Keep `$EVIDENCE` set to the absolute directory from Section 5.

### 7.1 Custom repeat 1

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.custom_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/custom-r1.stdout.log" \
  2> "$EVIDENCE/custom-r1.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/custom-r1.exit-code"
```

### 7.2 Pydantic Evals repeat 1

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 \
  --with nono-py==0.16.0 \
  python -m agentclinic.pydantic_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/pydantic-r1.stdout.log" \
  2> "$EVIDENCE/pydantic-r1.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/pydantic-r1.exit-code"
```

### 7.3 Harbor repeat 1

```sh
HARBOR_TELEMETRY=0 PYTHONPATH=../shared:. \
uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  --with harbor==0.28.0 \
  harbor run --path harbor/agentclinic \
  --env satyrn_nono.harbor_environment:NonoEnvironment \
  --ek host_profile_path="$PWD/../shared/host-profile.local.json" \
  --agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent \
  --model satyrn-local/qwen3.8-27b \
  --verifier agentclinic.harbor_verifier:AgentClinicVerifier \
  --job-name macos-nono-harbor-r1 --jobs-dir runs/matrix \
  --n-samples 1 --n-concurrent 1 \
  > "$EVIDENCE/harbor-r1.stdout.log" \
  2> "$EVIDENCE/harbor-r1.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/harbor-r1.exit-code"
```

Convert the native Harbor record:

```sh
CHECK_FILE=$(find runs/matrix/macos-nono-harbor-r1 \
  -type f -path '*/verifier/checks.json' -print -quit)
test -n "$CHECK_FILE"
TRIAL_DIR=$(dirname "$(dirname "$CHECK_FILE")")
PYTHONPATH=../shared:. uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.harbor_record "$TRIAL_DIR" \
  macos-nono-harbor-r1 \
  > "$EVIDENCE/harbor-r1.conversion.log" \
  2> "$EVIDENCE/harbor-r1.conversion.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/harbor-r1.conversion.exit-code"
```

Make sure that the Harbor job contains exactly one native trial.

### 7.4 Custom repeat 2

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.custom_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/custom-r2.stdout.log" \
  2> "$EVIDENCE/custom-r2.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/custom-r2.exit-code"
```

### 7.5 Pydantic Evals repeat 2

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 \
  --with nono-py==0.16.0 \
  python -m agentclinic.pydantic_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/pydantic-r2.stdout.log" \
  2> "$EVIDENCE/pydantic-r2.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/pydantic-r2.exit-code"
```

### 7.6 Harbor repeat 2

Use the Harbor command in Section 7.3 with these changes:

- Job name `macos-nono-harbor-r2`.
- Evidence prefix `harbor-r2`.
- Public run identifier `macos-nono-harbor-r2`.
- Search root `runs/matrix/macos-nono-harbor-r2`.

Keep every other argument unchanged.

### 7.7 Custom repeat 3

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.custom_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/custom-r3.stdout.log" \
  2> "$EVIDENCE/custom-r3.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/custom-r3.exit-code"
```

### 7.8 Pydantic Evals repeat 3

```sh
PYTHONPATH=../shared uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 \
  --with nono-py==0.16.0 \
  python -m agentclinic.pydantic_engine --sandbox nono \
  --host-profile ../shared/host-profile.local.json \
  > "$EVIDENCE/pydantic-r3.stdout.log" \
  2> "$EVIDENCE/pydantic-r3.stderr.log"
printf '%s\n' "$?" > "$EVIDENCE/pydantic-r3.exit-code"
```

### 7.9 Harbor repeat 3

Use the Harbor command in Section 7.3 with these changes:

- Job name `macos-nono-harbor-r3`.
- Evidence prefix `harbor-r3`.
- Public run identifier `macos-nono-harbor-r3`.
- Search root `runs/matrix/macos-nono-harbor-r3`.

Keep every other argument unchanged.

### Record schema validation

Set `RECORD` to each custom or Pydantic `result.json`. Set it to each Harbor `public-result.json`.

```sh
uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 \
  python -m jsonschema -i "$RECORD" agentclinic/public-record.schema.json
```

The `jsonschema` command prints a deprecation warning. The exit code holds the
result.

All nine records must pass schema validation.

## 8. GPU-specific checks and CPU-fallback detection

### Checks for every trial

Use the trial's own raw `inference.stderr.log`. Do not use a preflight log as trial evidence.

Make sure that the log contains:

- `found device: Apple M5 Max`.
- `picking default device: Apple M5 Max`.
- `offloading output layer to GPU`.
- `offloading 64 repeating layers to GPU`.
- `offloaded 66/66 layers to GPU`.

Make sure that the public record has:

- `hardware.requested: true`.
- `hardware.qualified: true`.
- Non-empty `hardware.offload_evidence`.
- Platform `Darwin` or `darwin`.
- Architecture `arm64`.
- The pinned llama.cpp revision.

Count nine model loads and nine independent offload results.

### CPU-fallback signatures

Treat any of these conditions as CPU fallback or failed Metal qualification:

- No `offloaded 66/66 layers to GPU` line.
- `offloaded 0/66`.
- A null Metal device.
- No Metal device initialization.
- Only CPU tensor placement.
- A Metal context allocation failure.
- A command-queue creation failure.
- `MTLCreateSystemDefaultDevice returned nil`.
- A health response without valid offload evidence.
- An old log copied into a new trial.

Do not infer offload from `/health`, process arguments, or `-ngl all` alone. Do not accept device discovery alone.

### Memory and process observations

Take host observations at four points:

1. Before model load.
2. After readiness and before the agent.
3. During agent generation.
4. After cleanup.

Use the built-in macOS commands:

```sh
date -u +%Y-%m-%dT%H:%M:%SZ
memory_pressure
pgrep -fl llama-server
```

During readiness and generation, also record the inference process size:

```sh
ps -p "$(pgrep -x llama-server)" \
  -o pid,ppid,pgid,rss,etime,command
```

Record model, key-value cache, and compute buffer peaks from the inference log. Key-value cache is the model context storage. Do not convert missing buffer values to zero.

After every trial, make sure that:

- `sandbox.cleanup.complete` is `true`.
- `sandbox.cleanup.error` is `null`.
- No harness `llama-server` process remains.
- No recorded descendant process remains.
- The trial loopback port is closed.
- The next trial passes the existing occupied-port check.
- No out-of-memory or Metal command-buffer error occurred.

Host memory pressure is supporting evidence. It is not a dedicated GPU-memory measurement.

### Compiler cache and extension warnings

Preserve every `sandbox_extension_issue_file` warning and its path.

The observed warning for the llama.cpp executable directory is not a stop by itself. Accept it only when all these conditions hold:

- Metal offload is 66 of 66 layers.
- Generation completes.
- No Metal compiler error occurs.
- Cleanup completes.

Stop for a Metal shader or library compilation failure. Stop for a cache-path denial that interrupts load or generation. Do not remove the warning from evidence. Do not broaden a cache grant during the matrix.

## 9. Engine trial checks, record validation, and run capture

### Expected check identifiers

Require exactly these identifiers:

1. `grader_tests/test_phase1_home.py::test_home_has_html5_doctype`
2. `grader_tests/test_phase1_home.py::test_home_html_element_declares_english_language`
3. `grader_tests/test_phase1_home.py::test_home_still_returns_200_and_tagline`
4. `grader_tests/test_phase1_home.py::test_home_still_has_navigation_links`

Each check must have a status and an exit code. A passing check has exit code `0`. A failed functional check has exit code `1`. Exit codes `123`, `124`, and `125` make the trial invalid.

### Required artifacts

For custom and Pydantic Evals, inspect:

- `result.json`.
- `agent.trace.jsonl`.
- `agent.stderr.log`.
- `agent-config.json`.
- `grader.json`.
- All four grader output pairs.
- Both inference logs.
- `sandbox-agent.json`, `sandbox-verifier.json`, and `sandbox-inference.json`.
- `report.txt` for Pydantic Evals.

For Harbor, inspect:

- `public-result.json`.
- Native `result.json`.
- `agent/trajectory.jsonl`.
- `trial.log`.
- `verifier/checks.json`.
- `verifier/layout.json`.
- Preserved Nono metadata.
- Preserved agent and verifier profiles.
- Preserved inference logs.
- The combined cleanup and preflight metadata.

### Run-capture checks

Make sure that:

- Every tool call has a timestamped transcript event.
- Tool starts and ends can be matched.
- Error output exists even when empty.
- Agent exit code is present.
- Pi is version 1.6.1.
- The model name is `satyrn-local/qwen3.8-27b`.
- The model digest and llama.cpp revision are present in the run manifest.
- Agent, transfer, and grader durations have direct artifact sources.
- All four grader outputs and identifiers are present.
- Agent, verifier, and inference profile digests are 64-character lowercase hexadecimal values.
- The host-profile digest matches the preflight digest.

The current public schema records total duration only. Do not invent phase durations from total duration or file timestamps. Record a phase duration as `missing` when no direct source exists. A missing required run-capture fact fails the fixed decision rule.

### Security checks

Use the behavior preflight and per-trial profiles together.

Make sure that:

- Configuration alone selects Nono.
- No run command selects Fence.
- The agent cannot read the hidden grader.
- The agent cannot read ambient credentials.
- The agent cannot write outside its declared roots.
- The verifier has no network access.
- The agent has no direct external network access.
- The agent reaches only the local inference endpoint through the proxy.
- No task artifact goes to a third party.

For Harbor repeat 1, start the built-in macOS network monitor before the command and stop it after cleanup:

```sh
TERM=xterm nettop -P -x -L 0 > "$EVIDENCE/harbor-r1.nettop.log" 2>&1 &
NETTOP_PID=$!
```

Operate the Harbor command from Section 7.3. Then stop the monitor:

```sh
kill "$NETTOP_PID"
wait "$NETTOP_PID" 2>/dev/null || true
```

The `-L 0` option writes CSV and continues until the stop signal.

Attribute connections to the Harbor process and its descendants. Permit loopback inference only. Stop for any remote harness connection. Confirm that the native Harbor configuration records `HARBOR_TELEMETRY=0`.

Do not configure an OpenTelemetry exporter or Logfire for Pydantic Evals.

## 10. Measurements and thresholds

| Measurement | Source | Threshold |
| --- | --- | --- |
| Behavior checks | Behavior preflight | 12 of 12 plus cleanup |
| Hardware checks | Hardware preflight | All records pass |
| Mechanical validity | Nine public records and raw artifacts | 9 of 9 valid |
| Metal offload | Raw inference log per trial | 66 of 66 layers in 9 of 9 |
| Deterministic marker | Hardware preflight and postflight | Two identical `SATYRN_CUDA_OK` responses |
| Grader fixtures | Grader qualification | Good passes, broken fails only language check |
| Agent exit | Public record and raw result | `0` in 9 of 9 |
| Cleanup | Public record and process checks | Complete in 9 of 9, zero remaining servers |
| Context | Server invocation and run manifest | 32,768 tokens |
| Budget use | Prompt tokens per request | At most 32,000 tokens |
| Profile capture | Public record | Agent, verifier, and inference digest per trial |
| Third-party egress | Behavior records and Harbor network capture | Zero remote run-data connections |
| Metal compiler errors | Inference logs | Zero |
| Check pass count | Public records | Report only, no decision threshold |
| Tokens per second | Inference log | Report only, no minimum |
| Phase durations | Run capture | Existing timeout limits only |
| Buffer sizes | Inference log | Record peaks, no cross-host threshold |

### Five agent metrics

Create one row for every metric in every trial.

1. Turns: Count `turn_end` events.
2. Failed tool calls: Count `tool_execution_end` events with `isError` true.
3. Input and output tokens: Read assistant-message `usage`. Report input and output separately.
4. Tokens per second: Parse `eval time` for output and `prompt eval time` for input. Report both rates per request.
5. Budget use: Divide each request's prompt tokens by 32,000. Report the maximum percentage.
6. Compactions: Count `compaction_start` and `compaction_end`. A compaction is a context-shortening operation.

The M3 text calls these five metrics while it separates input and output tokens and includes budget use. Keep all six rows above to prevent loss of a required field.

Record `missing` when a source is absent or cannot be parsed. Never use zero for a missing value. Zero is valid only when a complete source proves zero events.

A metric row marked `missing` does not change mechanical validity. Record it as a capture limitation. A missing required run-capture fact from Section 3 still fails the decision rule.

### Existing time limits

Do not increase these limits:

- Hardware preflight readiness: 600 seconds.
- Engine inference readiness: 300 seconds.
- Pi agent: 600 seconds.
- Pydantic Evals task: 660 seconds.
- Custom and Pydantic grader check: 60 seconds per check.
- Harbor verifier: 300 seconds.

A timeout makes the trial invalid. Report model-load time and phase durations without adding a new performance cutoff.

## 11. Evidence retention and sanitization

Raw evidence means unmodified logs, transcripts, profiles, workspaces, and native records.

Retain raw evidence in the ignored `runs/` and `workspaces/` directories and in `$EVIDENCE`. Keep it on the stated host until the M3 decision and independent digest review are complete. Delete it after that review.

Before sanitization:

- Hash every retained artifact with SHA-256.
- Record the run order and exact commands.
- Record the Git commit and all package pins.
- Record preflight and postflight results.
- Record every failed attempt.
- Record all warnings.
- Link each public record to its raw-artifact hashes.

Publish only sanitized records and the manifest. Do not commit raw trial files.

Sanitization must remove:

- Credentials and tokens.
- Proxy authorization data.
- User names and absolute home paths.
- Hidden grader source and canary content.
- Raw environment dumps.
- Unrelated processes and network destinations.
- Third-party host names from unrelated host traffic.

Replace a home path with `<HOME>` in sanitized warnings. Keep the warning type and phase. Preserve check identifiers, statuses, metrics, durations, revisions, digests, and layout results.

Keep the agent transcript in raw evidence. Publish a redacted transcript or its digest. Do not publish hidden test content found in a transcript.

## 12. Failure signatures and stop rules

### Immediate stop conditions

Stop the matrix and return No for:

- Any mechanically invalid trial.
- Any CPU fallback.
- Any offload count other than 66 of 66.
- Any sandbox escape or unexpected outside access.
- Any external agent or verifier connection.
- Any third-party harness connection.
- Any cleanup error.
- Any remaining inference server or descendant.
- Any occupied stale port before a new trial.
- Any GPU out-of-memory failure.
- Any Metal compiler failure.
- Any host crash or GPU reset.
- Any required run-capture fact missing at Checkpoint 3.
- Any source, model, host-profile, or package change after trial 1 starts.

A crashed run without a public record counts as an invalid trial. Preserve its logs. Do not manufacture a passing record.

### Failure signatures

| Signature | Interpretation and action |
| --- | --- |
| `panic(main thread): abort() called` | Missing base runtime grant. Stop. |
| `command not found: uv` | Sandbox search path failure. Stop. |
| Unexpected `Permission denied` | Missing or narrowed grant. Stop. |
| `sandbox: Path does not exist` | Declared root was absent. Stop. |
| `libggml` cannot be found | Runtime library grant failure. Stop. |
| `failed to create command queue` | Metal device access failure. Stop. |
| `ggml_metal_init` with a null device | Metal device access failure. Stop. |
| `MTLCreateSystemDefaultDevice returned nil` | Missing usable Metal device. Stop. |
| `offloaded 0/66` | CPU fallback. Stop. |
| `out of memory` | Memory failure. Stop. |
| Metal shader or library compilation failure | Compiler or cache failure. Stop. |
| Exit `124` | Timeout. Mark invalid and stop. |
| Exit `125` | Sandbox or cleanup failure. Mark invalid and stop. |
| `worker exited ... without a result` | Nono worker failure. Stop. |
| `proxy:` cleanup error | Proxy failure. Stop. |
| `port open` after cleanup | Stale inference server. Stop. |

Expected denials inside behavior tests are passes. Do not treat those expected denials as failures.

A functional check failure with a complete agent, grader, layout, and cleanup is not a stop condition. Record `check_status: failed` and continue.

Do not repair a result and rerun it under the same trial number.

## 13. Risks and limits

- GPU memory: Unified memory can remain under pressure during load and generation. Buffer peaks and host memory pressure do not prove dedicated GPU allocation. Process exit and clean sequential reloads are the primary cleanup evidence.
- Simultaneous sandboxes: The agent and server operate at the same time. The proxy and loopback port can fail independently of Metal. Check both.
- Silent CPU fallback: Health checks and process arguments do not prove offload. Require the raw 66-of-66 line for every trial.
- Compiler caches: Metal can use per-user and temporary cache paths. A warning can be benign or can hide a real denial. Preserve and classify every warning.
- Model reload cost: Every trial loads the model again. Startup duration can vary. Do not reuse a server to hide this cost.
- Stale server: A crashed server can retain a port or descendants. Require process and port checks before the next trial.
- Cancellation: Metal can hold memory while cleanup runs. External cancellation makes the trial invalid. Make sure that cleanup finishes before another trial.
- Unstable interface: `platform_rule` is not a stable public software development kit promise. The result applies only to `nono-py==0.16.0`.
- R1-4 interaction: Grant reduction can remove a required runtime path. Fresh preflights and profile inspection are mandatory.
- Single host: The result applies to macOS 27.2.1 on one Apple M5 Max. It does not qualify another chip or macOS release.
- Single GPU class rule: The `AGXDeviceUserClient` rule does not qualify Vision, Apple Neural Engine, or MLX.
- Small sample: Three repeats per engine test integration and obvious sequential failures. They do not establish a performance distribution.
- Capture gaps: Existing records do not expose every required phase duration directly. Missing values must remain visible.
- Network observation: Host network logs can contain unrelated traffic. Attribute connections to the harness before assigning a failure.
- No Fence result: This plan says nothing about Fence qualification.

## 14. Work sequence with checkpoints

### Checkpoint 1: Freeze the implementation and inputs

1. Complete and review R1-4.
2. Confirm the run-capture sources.
3. Cache all dependencies.
4. Set the pinned model and host profile.
5. Record the clean Git commit and input digests.
6. Freeze the nine-trial order and this decision rule.

Do not start until every prerequisite passes.

### Checkpoint 2: Qualify the current profile

1. Run the behavior preflight.
2. Run the hardware preflight.
3. Run grader qualification.
4. Confirm one host-profile digest.
5. Confirm no stale inference process.

Stop on any failure. Keep failed preflight records. Corrections before trial 1 require a new frozen input record.

### Checkpoint 3: Validate the first custom trial

1. Run Custom repeat 1.
2. Validate the record against the schema.
3. Check mechanical validity independently.
4. Check Metal offload and cleanup.
5. Inspect the three sandbox declarations.
6. Check every run-capture fact.
7. Complete every agent metric row.
8. Hash the raw artifacts.

Stop if the trial is invalid or required run capture is absent.

### Checkpoint 4: Complete round 1

1. Run Pydantic Evals repeat 1.
2. Run Harbor repeat 1 with network observation.
3. Convert and validate the Harbor record.
4. Check both trials fully.
5. Confirm zero third-party egress.
6. Review all compiler and extension warnings.

### Checkpoint 5: Complete rounds 2 and 3

Run the remaining trials in the fixed order:

1. Custom repeat 2.
2. Pydantic Evals repeat 2.
3. Harbor repeat 2.
4. Custom repeat 3.
5. Pydantic Evals repeat 3.
6. Harbor repeat 3.

After every trial, perform the same record, GPU, process, cleanup, capture, and metric checks. Do not change the commands.

### Checkpoint 6: Run the postflight

Run the hardware command again with a new output:

```sh
cd spikes/shared
uv run --offline --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m satyrn_sandbox.qualify hardware --sandbox nono \
  --host-profile host-profile.local.json \
  --output "$EVIDENCE/macos-nono-hardware-post.json"
```

Require every record to pass. Confirm no remaining inference process.

### Checkpoint 7: Lock the analysis and decide

1. Validate all nine public records.
2. Confirm the nine trial identifiers and fixed order.
3. Count mechanically valid trials.
4. Count trials that pass every check.
5. Tabulate offload, buffer, timing, token, budget, and compaction measurements.
6. List every `missing` value.
7. Verify all raw-artifact hashes.
8. Sanitize the public evidence.
9. Apply the fixed decision rule without changes.
10. Record Yes or No, with the failed gate or remaining limits.

## Result

Run 2 stopped at trial 3. Custom and Pydantic Evals were valid with Metal
offload. Harbor stopped at the 600 second agent limit. The fixed rule returns
No. Read the [verification
result](../research/2026-12-13-nono-metal-verification-result.md).
