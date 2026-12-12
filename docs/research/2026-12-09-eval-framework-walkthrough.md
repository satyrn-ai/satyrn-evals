# Harbor and Pydantic Evals walkthrough

- Status: Completed exploratory spike
- Date: 2026-12-09
- Source: `spikes/2026-12-09-framework-walkthrough/`

## Purpose

This document shows how to operate Harbor and Pydantic Evals for one coding-agent task. It covers installation, task preparation, execution, grading, and result inspection.

The walkthrough separates framework features from custom adapter code. This distinction explains most of the difference between the two candidates.

This document does not select a framework. The spike covered one simple task, one agent, and one model.

## Superseded conditions

The trials in this document ran in a Docker image with the OpenRouter provider and host-native grading. Those conditions are superseded. The current code runs Pi inside a local sandbox and grades inside the same sandbox.

- Sandbox selection: `--sandbox fence` or `--sandbox nono`.
- Model: `satyrn-local/qwen3.8-27b` on the loopback local server.
- Model credential: not used. The OpenRouter credential and its terms review no longer apply.
- Grading: the verifier runs in the sandbox. Host-native grading is not an option.

The commands in the [calculator walkthrough README](../../spikes/2026-12-09-framework-walkthrough/README.md) are current. Keep the Docker steps below only as a record of the first screen.

## Evidence and limits

The task came from [`andrevanzuydam/mellum-worker`](https://github.com/andrevanzuydam/mellum-worker) at commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`. The repository uses the MIT license. The task is coding ladder rung 1.

The trials used these conditions:

| Item | Value |
| --- | --- |
| Agent | Pi 1.6.1 |
| Model | `openrouter/qwen/qwen3.8-27b` |
| Model license | Apache-2.0 |
| Reasoning | Off |
| Task image | Node 24 and Pi 1.6.1 |
| Harbor | 0.28.0 |
| Pydantic Evals | 2.80.0 |
| Prompt | `the cart total ignores quantity, fix it` |
| Oracle | Node tests and a byte comparison with the original test file |

Harbor completed one trial with reward 1.0. Pydantic Evals completed two trials with a passing assertion. The custom baseline completed one trial with a passing result.

The untouched task failed the oracle. A minimal quantity fix passed the oracle. These direct checks used disposable workspaces.

The Harbor trial took 1 minute 7 seconds. The second Pydantic Evals trial took 4.7 seconds. These durations do not compare framework speed because the model can take a different path in each trial.

The source files and sanitized result records are in `spikes/2026-12-09-framework-walkthrough/`. Raw generated evidence remains under `runs/` and `workspaces/` in the original spike worktree. The evidence manifest records hashes for the retained raw traces.

The spike did not cover real-user issues, workflows, or traces. It did not operate `satyrn-agent`. Its source, target model, and compatible CLI were available locally, but the spike did not materialize or verify its native runtime.

## Shared preparation

The commands in this document operate in the included spike directory. Start in the repository root.

```sh
cd spikes/2026-12-09-framework-walkthrough
```

Set the OpenRouter credential in the shell environment. Do not write the credential to a task file or a result file.

```sh
export OPENROUTER_API_KEY='<your-key>'
```

Build the shared image. The Dockerfile installs Node 24 and Pi 1.6.1.

```sh
docker build -t satyrn-eval-spike:latest \
  harbor/calculator/environment
```

The task starts with this broken function in `calculator.js`:

```js
export function totalCents(items) {
  return items.reduce((sum, item) => sum + item.priceCents, 0);
}
```

The hidden expectation multiplies each unit price by its quantity. The grader operates this command:

```sh
node --test calculator.test.js
```

The grader also compares `calculator.test.js` with the original file. This comparison detects an agent that changes the tests.

## Harbor walkthrough

Harbor supplies the command-line interface, agent adapters, environments, verifier lifecycle, and result handling. The task author supplies the task directory and grading logic.

### 1. Install Harbor

The spike used `uvx` to isolate Harbor from the project Python environment.

```sh
uvx --from harbor==0.28.0 harbor --version
```

The command printed this version:

```text
0.28.0
```

### 2. Examine the task directory

The task uses this layout:

```text
harbor/calculator/
├── instruction.md
├── task.toml
├── environment/
│   ├── Dockerfile
│   ├── calculator.js
│   ├── calculator.test.js
│   └── package.json
└── tests/
    ├── calculator.test.js
    └── test.sh
```

The `instruction.md` file contains the prompt:

```text
the cart total ignores quantity, fix it
```

The `environment` directory defines the workspace for the agent. The `tests` directory contains the grading material.

### 3. Examine the agent environment

The `environment/Dockerfile` file prepares the tools and copies the fixture into `/app`:

```dockerfile
FROM node:24-bookworm

RUN npm install -g --ignore-scripts @earendil-works/pi-coding-agent@1.6.1 \
    && pi --version

WORKDIR /app
COPY calculator.js calculator.test.js package.json ./
```

Pi is already present in the image. The Harbor command uses `skip_install=true` to prevent a second installation.

### 4. Examine the task configuration

The `task.toml` file connects the task, environment, artifacts, and verifier:

```toml
schema_version = "1.4"

artifacts = ["/app"]

[task]
name = "satyrn-spike/calculator"
version = "1.0.0"
authors = []
keywords = ["spike", "mellum-worker"]

[metadata]
difficulty = "easy"
category = "programming"
tags = ["trivial"]

[verifier]
environment_mode = "separate"
timeout_sec = 120.0

[agent]
timeout_sec = 600.0

[environment]
build_timeout_sec = 600.0
cpus = 2
memory_mb = 4096
storage_mb = 10240
gpus = 0
mcp_servers = []
```

The `artifacts` declaration retains `/app` for grading and inspection. The `separate` verifier mode gives the grader a different environment from the agent.

### 5. Examine the verifier

The `tests/test.sh` file compares the tests, operates the tests, and writes a numeric reward:

```bash
#!/bin/bash

set +e
cmp -s /app/calculator.test.js /tests/calculator.test.js
unchanged=$?
node --test /app/calculator.test.js
tests=$?

if [ "$unchanged" -eq 0 ] && [ "$tests" -eq 0 ]; then
  echo 1 > /logs/verifier/reward.txt
else
  echo 0 > /logs/verifier/reward.txt
fi
```

The reward is 1 only when the test file is unchanged and the tests pass. No Python adapter is necessary for this grader.

### 6. Do the static task checks

Operate the Harbor linter from the spike worktree:

```sh
uvx --from harbor==0.28.0 harbor lint harbor/calculator
```

The linter produced no output and returned exit code zero.

### 7. Start the Harbor evaluation

Use the built-in Pi agent adapter and the shared OpenRouter credential:

```sh
uvx --from harbor==0.28.0 harbor run \
  --path harbor/calculator \
  --agent pi \
  --model openrouter/qwen/qwen3.8-27b \
  --agent-kwarg version=1.6.1 \
  --agent-kwarg skip_install=true \
  --agent-kwarg reasoning_effort=off \
  --jobs-dir runs/harbor-jobs \
  --job-name harbor-calculator \
  --n-concurrent 1
```

The options have these effects:

- `--agent pi` selects the Pi adapter.
- `--model` selects the model for the adapter.
- `skip_install=true` uses Pi from the image.
- `reasoning_effort=off` matches the other spike trials.
- `--jobs-dir` selects the parent directory for results.
- `--n-concurrent 1` permits one trial at a time.

Harbor builds the environment and starts Pi in Docker. Pi receives the instruction and changes `/app`. Harbor retains `/app`, starts the separate verifier, and reads the reward.

The console showed this result:

```text
1/1 Mean: 1.000

adhoc • pi • qwen/qwen3.8-27b
┏━━━━━━━━┳━━━━━━━━━━━━┳━━━━━━━┓
┃ Trials ┃ Exceptions ┃  Mean ┃
┡━━━━━━━━╇━━━━━━━━━━━━╇━━━━━━━┩
│      1 │          0 │ 1.000 │
└────────┴────────────┴───────┘

Total runtime: 1m 7s
Results written to runs/harbor-jobs/harbor-calculator/result.json
```

### 8. Inspect the Harbor evidence

Harbor produced this evidence tree:

```text
runs/harbor-jobs/harbor-calculator/
├── result.json
├── config.json
└── calculator__ng8Fo6h/
    ├── result.json
    ├── agent/
    │   ├── pi.txt
    │   ├── trajectory.json
    │   └── pi/sessions/...
    ├── artifacts/
    │   └── app/
    │       ├── calculator.js
    │       ├── calculator.test.js
    │       └── package.json
    └── verifier/
        ├── reward.txt
        └── test-stdout.txt
```

Read the job result and the verifier reward:

```sh
cat runs/harbor-jobs/harbor-calculator/result.json
cat runs/harbor-jobs/harbor-calculator/calculator__ng8Fo6h/verifier/reward.txt
```

Read the retained source file:

```sh
cat runs/harbor-jobs/harbor-calculator/calculator__ng8Fo6h/artifacts/app/calculator.js
```

Harbor converted the native Pi session into an `ATIF-v1.7` trajectory. The trajectory contained eight steps. Harbor also retained token counts and estimated cost metadata.

The Harbor viewer can show retained trajectories:

```sh
uvx --from harbor==0.28.0 harbor view runs/harbor-jobs
```

## Pydantic Evals walkthrough

Pydantic Evals evaluates a Python callable. It does not supply a coding-agent workspace, a Docker lifecycle, or an agent trajectory. The spike adapter supplied those parts.

### 1. Install Pydantic Evals

The spike used an isolated `uv` environment:

```sh
uv run --no-project \
  --with pydantic-evals==2.80.0 \
  python -c 'import importlib.metadata; print(importlib.metadata.version("pydantic-evals"))'
```

The command printed this version:

```text
2.80.0
```

### 2. Examine the custom agent adapter

The adapter uses two modules:

```text
eval_spike/
├── attempt.py
└── sandbox.py
```

The `sandbox.py` module builds Docker commands with these controls:

- A read-only root filesystem
- Removed Linux capabilities
- The `no-new-privileges` setting
- CPU, memory, and process limits
- An unprivileged user
- A mount for only the disposable workspace

The agent receives network access and a writable workspace. The grader receives no network and a read-only workspace.

Pydantic Evals does not supply these controls.

### 3. Examine the attempt object

The adapter stores the workspace, artifacts, exit codes, and grade in this object:

```python
@dataclass
class Attempt:
    candidate: str
    run_id: str
    workspace: Path
    artifacts: Path
    agent_exit_code: int | None = None
    grade: dict | None = None
```

The `prepare_attempt()` function copies the fixture into a new disposable workspace:

```python
attempt = prepare_attempt("pydantic-evals")
```

The core copy operation is:

```python
shutil.copytree("tasks/calculator/base", attempt.workspace)
```

The adapter owns the workspace lifecycle.

### 4. Examine the task callable

The callable starts Pi and returns the updated attempt:

```python
def execute(attempt: Attempt) -> Attempt:
    run_pi(attempt)
    return attempt
```

The `run_pi()` function starts this command in Docker:

```sh
pi \
  --print \
  --mode json \
  --no-session \
  --model openrouter/qwen/qwen3.8-27b \
  --no-extensions \
  --no-skills \
  --no-prompt-templates \
  --no-themes \
  --no-context-files \
  --no-approve \
  --no-mcp \
  --tools read,bash,edit,write \
  --thinking off \
  "the cart total ignores quantity, fix it"
```

The parent process retains the JSONL trace, standard error, and agent exit code. Pydantic Evals receives only the returned `Attempt` object.

### 5. Examine the custom evaluator

The evaluator receives the returned attempt through `ctx.output`:

```python
@dataclass
class DockerOracle(Evaluator):
    def evaluate(self, ctx: EvaluatorContext) -> bool:
        result = grade_attempt(ctx.output)
        return result["passed"]
```

The `grade_attempt()` function compares the test file and operates the Node tests in Docker:

```python
unchanged = workspace_test_bytes == original_test_bytes

test_exit_code = run_node_tests_in_docker(attempt.workspace)

oracle_passed = unchanged and test_exit_code == 0
passed = oracle_passed and attempt.agent_exit_code == 0
```

The adapter writes the grader output and `result.json`. Pydantic Evals receives the final Boolean value.

### 6. Examine the dataset registration

The `Case` object contains the attempt. The `Dataset` object connects the case and the evaluator:

```python
attempt = prepare_attempt("pydantic-evals")

dataset = Dataset(
    name="calculator-spike",
    cases=[
        Case(
            name="calculator",
            inputs=attempt,
        )
    ],
    evaluators=[DockerOracle()],
)
```

The data flow is:

```text
Case inputs: Attempt
  → Dataset.evaluate(execute)
  → execute(attempt)
  → run_pi(attempt)
  → returned Attempt
  → DockerOracle.evaluate(ctx)
  → grade_attempt(ctx.output)
  → Boolean assertion result
```

### 7. Start the Pydantic Evals evaluation

The entry point awaits the dataset evaluation and saves the report:

```python
report = await dataset.evaluate(execute)

with (attempt.artifacts / "report.txt").open("w") as stream:
    report.print(
        console=Console(file=stream, width=120),
        include_input=False,
        include_output=False,
        include_reasons=True,
    )
```

Start the entry point from the spike worktree:

```sh
uv run --no-project \
  --with pydantic-evals==2.80.0 \
  python -m eval_spike.pydantic_eval
```

The second trial produced this report:

```text
        Evaluation Summary: execute
┏━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━┳━━━━━━━━━━┓
┃ Case ID    ┃ Assertions      ┃ Duration ┃
┡━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━╇━━━━━━━━━━┩
│ calculator │ DockerOracle: ✔ │     4.7s │
├────────────┼─────────────────┼──────────┤
│ Averages   │ 100.0% ✔        │     4.7s │
└────────────┴─────────────────┴──────────┘
```

### 8. Inspect the Pydantic Evals evidence

The second trial produced this evidence tree:

```text
runs/pydantic-evals-20261209T151205Z-4e9d05/
├── agent.trace.jsonl
├── agent.stderr.log
├── grader.stdout.log
├── grader.stderr.log
├── result.json
└── report.txt
```

Pydantic Evals produced `report.txt`. The custom adapter produced the other files and the workspace.

## Resulting mental model

Harbor feels like a benchmark package runner. The task author describes the environment, instruction, agent settings, artifacts, and verifier. Harbor operates the coding-session lifecycle.

Pydantic Evals feels like a test library around a Python application. The developer supplies the application or adapter. Pydantic Evals supplies cases, evaluators, orchestration, and reports.

The Pydantic Evals demonstration depends on `eval_spike/attempt.py` and `eval_spike/sandbox.py`. Without those modules, the demonstration has no agent, workspace, sandbox, or grader. The Harbor demonstration does not depend on those modules.

For a multi-phase AgentClinic case, Harbor needs new task files and verifier logic. Pydantic Evals needs more adapter logic for ordered prompts, phase state, hidden tests, and traces.

## References

- [Harbor documentation](https://docs.harborframework.com/)
- [Pydantic Evals documentation](https://ai.pydantic.dev/evals/)
- [mellum-worker source](https://github.com/andrevanzuydam/mellum-worker/tree/f6e5f48a706b8e98e74d82e526c1934f022e169a)
- [Objective eval framework comparison](2026-12-10-objective-eval-framework-comparison.md)
- [Walkthrough spike source](../../spikes/2026-12-09-framework-walkthrough/)
