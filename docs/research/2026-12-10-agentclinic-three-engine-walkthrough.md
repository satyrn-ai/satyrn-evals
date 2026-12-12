# AgentClinic three-engine walkthrough

- Date: 2026-12-10
- Status: completed exploratory screen
- Protocol: [Objective eval framework comparison](2026-12-10-objective-eval-framework-comparison.md)
- Spike source: [AgentClinic spike](../../spikes/2026-12-10-agentclinic-three-engine/README.md)
- Evidence: [Manifest](../../spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json)

## Purpose

This walkthrough shows each engine from bootstrap to a graded Pi run. It uses
the familiar AgentClinic Easy phase 1 task from mellum-worker. It replaces the
synthetic calculator fixture for the next framework comparison step. Each
[engine adapter](../glossary.md#engine-adapter) produces a
[public trial record](../glossary.md#public-trial-record).

This is an [exploratory screen](../glossary.md#exploratory-screen). One passing
sample per engine does not support a framework choice, a performance ranking,
or a variance estimate.

## Superseded conditions

The trials in this document used a Docker image, the OpenRouter provider, and host-native grading for the custom and Pydantic Evals engines. Those conditions are superseded.

- Sandbox selection: `--sandbox fence` or `--sandbox nono`. The engine configuration selects the provider.
- Model: `satyrn-local/qwen3.8-27b` on the loopback local server.
- Model credential: not used.
- Grading: every engine starts the verifier in the sandbox.

The commands in the [spike README](../../spikes/2026-12-10-agentclinic-three-engine/README.md) are current. Keep the Docker steps below only as a record of the screen.

## Fixed inputs

| Input | Value |
| --- | --- |
| Upstream repository | `andrevanzuydam/mellum-worker` |
| Upstream revision | `f6e5f48a706b8e98e74d82e526c1934f022e169a` |
| Suite path | `learn/code/suites/easy` |
| License | MIT |
| Agent | Pi 1.6.1 |
| Model | `openrouter/qwen/qwen3.8-27b` |
| Reasoning | Off |
| Custom engine | Python subprocess orchestration |
| Pydantic Evals | 2.80.0 |
| Harbor | 0.28.0 |
| Docker image | `satyrn-agentclinic-spike:latest` |
| Image ID | `sha256:f6d29e3992ba902c4a4ba4555b51155efd33776832ce45318c6832055ca97dd5` |
| Samples per engine | 1 |

The spike imports the upstream suite without changing its files. It joins these
instruction parts in order:

1. `suite/base/specs/mission.md`
2. `suite/base/specs/roadmap.md`
3. `suite/base/specs/tech-stack.md`
4. `suite/prompts/01.md`

The agent sees the base project and this joined instruction. It does not see
`expected.json`, the hidden grader, or the qualification fixtures.

## 1. Bootstrap the shared environment

Install Docker and uv. Set `OPENROUTER_API_KEY` in the shell environment. Then
run:

```bash
cd spikes/2026-12-10-agentclinic-three-engine
docker build -t satyrn-agentclinic-spike:latest .
```

The image contains:

- Python 3.14 and the locked AgentClinic dependencies;
- uv 0.12.19;
- Node 24 and Pi 1.6.1;
- the base AgentClinic project in `/app`;
- the prebuilt Python environment in `/opt/venv`.

Run the contract tests:

```bash
uv run --no-project --with jsonschema==4.25.1 \
  python -m unittest discover -s tests -v
```

Final result after review fixes: 24 AgentClinic tests and four calculator
tests passed. The tests cover instruction order, expected IDs, fixture
overlays, hidden-grader exclusion, layout reports, missing checks, credential
isolation, timeout cleanup, async cancellation, public status mapping, nested
JSON Schema validation, Harbor input generation, Pydantic conversion, and
Harbor conversion.

## 2. Qualify the grader without an agent

Run:

```bash
python3 -m agentclinic.qualify
```

The command applies each qualification fixture as an overlay on the base
project. It then runs every expected test ID in a separate process with the
workspace and grader mounted read-only.

| Fixture | Expected result | Observed result |
| --- | --- | --- |
| Known good | All four checks pass | All four checks passed |
| Known broken | Language check fails | Only `test_home_html_element_declares_english_language` failed |

The known-broken fixture differs from known-good only in
`templates/base.html`: it has `<html>` instead of `<html lang="en">`.
Neither qualification fixture produced an out-of-layout file.

The first qualification attempt failed all checks because the adapter treated
the overlays as complete projects. They lacked `pyproject.toml`, so the grader
could not find its Python environment. A regression test now requires each
overlay to include the base project files.

## 3. Run the custom engine

Run:

```bash
python3 -m agentclinic.custom_engine
```

The custom adapter performs these steps:

1. Create a unique run ID.
2. Copy the base fixture into `workspaces/<run-id>`.
3. Save the joined instruction and base-file hashes.
4. Start Pi with `--print --mode json --no-session` and reasoning off.
5. Save Pi stdout as JSONL and save stderr separately.
6. Apply the agent timeout and remove the container on timeout.
7. Run the four hidden checks.
8. Compare created and modified files with `layout.json`.
9. Write the public `result.json`.

Retained run:

```text
custom-20261210T193958Z-2b3d79
```

Observed result:

- Status: `passed`
- Agent exit code: 0
- Checks: four passed
- Out-of-layout files: none
- Trace: 1,034 JSONL events and 22 tool executions
- Duration: 128.8 seconds, including grading

The agent created `app.py`, two templates, and `tests/test_app.py`. Its final
message reported two passing project tests. The hidden grader supplied the
independent acceptance result.

The custom adapter owns run identity, process lifecycle, grading, and record
creation. This gives the other two adapters a reference contract.

## 4. Run the Pydantic Evals engine

Run:

```bash
uv run --no-project --with pydantic-evals==2.80.0 \
  python -m agentclinic.pydantic_engine
```

The Pydantic adapter defines one `Case`. The case input is the same `Attempt`
object used by the custom engine. The async task function calls `run_pi_async`.
External cancellation kills the process group, removes the container, and
writes a partial public record before cancellation continues. The evaluator
calls the same grading and public-record functions.

Pydantic Evals owns dataset execution and its native report. The shared adapter
still owns Pi, Docker, hidden grading, and public records.

Retained run:

```text
pydantic-evals-20261210T212212Z-f4b4ec
```

Observed result:

- Status: `passed`
- Agent exit code: 0
- Checks: four passed
- Out-of-layout files: none
- Trace: 203 JSONL events and eight tool executions
- Pydantic assertion: `DockerOracle: ✔`
- Duration: 16.4 seconds, including grading

The Pydantic report remains in `report.txt`. It does not enter the public JSON.
The public record has the same top-level field set as the custom record.

Pi has an inner 600-second deadline. Pydantic has an outer 660-second deadline,
so the adapter can perform cleanup and conversion before the framework
deadline. Tests cover real child-process cancellation and partial-record
creation with all four expected IDs.

The duration difference from the custom run is an observation from one sample.
It is not an engine performance result.

## 5. Run the Harbor engine

Harbor uses the same prebuilt image through `environment.docker_image`. Its
task package contains the joined instruction, expected IDs, hidden grader, and
verifier wrapper. The verifier writes `checks.json`, `layout.json`, and
Harbor's native `reward.txt`.

Generate the canonical inputs and lint the task:

```bash
python3 -m agentclinic.harbor_task
```

The generator copies the shared pure grading module and reproduces the
instruction, expected IDs, layout inputs, pristine hashes, and hidden grader.
A parity test compares the generated files with the tracked Harbor inputs.

Lint the task:

```bash
uv run --no-project --with harbor==0.28.0 harbor lint harbor/agentclinic
```

Run one Pi trial:

```bash
uv run --no-project --with harbor==0.28.0 harbor run \
  --path harbor/agentclinic \
  --agent pi \
  --model openrouter/qwen/qwen3.8-27b \
  --agent-kwarg version=1.6.1 \
  --agent-kwarg skip_install=true \
  --agent-kwarg reasoning_effort=off \
  --job-name agentclinic-harbor-final \
  --jobs-dir runs/harbor-jobs \
  --n-samples 1 \
  --n-concurrent 1
```

Convert the native trial into the public schema:

```bash
python3 -m agentclinic.harbor_record \
  runs/harbor-jobs/agentclinic-harbor-final/agentclinic__HoHcKb6 \
  harbor-agentclinic-harbor-final
```

Harbor owns the agent lifecycle, environment lifecycle, verifier execution, and
native trial record. The converter keeps Harbor configuration objects out of
the public JSON.

Retained run:

```text
harbor-agentclinic-harbor-final
```

Observed result:

- Native reward: 1.0
- Public status: `passed`
- Checks: four passed
- Out-of-layout files: none
- Native trajectory: ATIF v1.7 with ten steps
- Duration: 47.3 seconds, including environment and verifier work
- Native artifacts: 36 files and 453,878 bytes

Two adapter trials informed the final configuration:

1. An empty environment directory contained `.gitkeep`. Harbor placed that
   file in `/app`, so the layout report marked it out of layout. Removing the
   placeholder fixed the adapter-owned violation.
2. Harbor created `.venv` in the workspace because the task did not set
   `UV_PROJECT_ENVIRONMENT`. Setting `/opt/venv` in `task.toml` removed 2,612
   environment files from the retained artifacts.

The retained evidence uses the final configuration only. Earlier trials remain
local diagnostic artifacts.

## 6. Compare the public records

The evidence directory contains one public record per engine:

- `custom-result.json`
- `pydantic-result.json`
- `harbor-result.json`

All three records validate against `agentclinic/public-record.schema.json`.
The schema covers these top-level fields and their nested structures:

```text
schema_version
task
engine
run_id
status
agent
model
agent_exit_code
checks
layout
artifacts
timing
```

| Engine | Status | Passed checks | Out-of-layout files | Native trajectory |
| --- | --- | ---: | ---: | --- |
| Custom | Passed | 4 of 4 | 0 | Pi JSONL |
| Pydantic Evals | Passed | 4 of 4 | 0 | Pi JSONL plus native report |
| Harbor | Passed | 4 of 4 | 0 | ATIF v1.7 |

The shared schema contains no Pydantic report objects or Harbor configuration
objects. Every engine supplies the common artifact fields `root`, `trace`,
`stderr`, and `grader`. Harbor maps `trial.log` to `stderr` and uses the defined
optional `native_trial` reference. Engine names and native trajectory formats
stay distinct.

The manifest stores SHA-256 hashes for 14 raw artifacts. Raw artifacts and agent
workspaces remain in ignored local `runs/` and `workspaces/` directories. The
PR contains sanitized summaries, not full model trajectories.

## 7. Sandbox comparison limits

The engines used the same image, model, Pi version, CPU count, memory limit,
and agent timeout. They did not use identical sandbox profiles:

- Custom and Pydantic set a process limit, dropped capabilities, enabled
  `no-new-privileges`, and used a read-only root filesystem.
- Custom and Pydantic disabled network access during grading.
- The Harbor task reproduced the image, CPU, memory, and timeout settings. Its
  task configuration did not reproduce all security flags or grader network
  isolation.

Therefore, these runs demonstrate engine mechanics and record conversion. They
do not satisfy the protocol's identical-sandbox gate for scored comparison.
Fence and host-native execution also remain outside this spike.

## Findings for the next protocol round

1. Exercise cancellation, grader-infrastructure failure, and partial-record
   cases during repeated trials after sandbox alignment.
2. Align the full sandbox profile before repeated scored trials. A Fence
   adapter is one candidate; an exact shared Docker profile is another test
   boundary.
3. Keep engine-native reports for diagnosis. Convert their results into the
   public contract for comparison.
4. Measure adapter-owned files and environment artifacts. The `.gitkeep` and
   `.venv` cases show why layout and artifact checks matter.
5. Preregister repeated samples before any performance, variance, or adoption
   claim. Keep the protocol weights and gates fixed.

## Verification record

The final verification covered:

- 24 AgentClinic tests and four calculator tests;
- known-good and known-broken grader qualification;
- Harbor task lint;
- JSON and Python syntax;
- generated Harbor input parity and nested JSON Schema validation;
- real Docker timeout cleanup and real child-process async cancellation;
- the [model and provider terms review](2026-12-10-qwen-openrouter-terms-review.md);
- documentation structure and links;
- sensitive-content scans;
- whitespace checks.

The [manifest](../../spikes/2026-12-10-agentclinic-three-engine/evidence/manifest.json)
links each retained trial to its public evidence and raw-artifact hashes.
