# AgentClinic three-engine spike

This directory runs the mellum-worker AgentClinic Easy phase 1 task with Pi
through three engine adapters. Every engine runs the agent inside a local
sandbox. The engine configuration selects the sandbox provider. This spike is
an exploratory screen. It does not select an eval framework.

Read the [full walkthrough](../../docs/research/2026-12-10-agentclinic-three-engine-walkthrough.md)
and the [comparison protocol](../../docs/research/2026-12-10-objective-eval-framework-comparison.md).

## Fixed inputs

| Input | Value |
| --- | --- |
| Upstream source | `andrevanzuydam/mellum-worker` |
| Upstream revision | `f6e5f48a706b8e98e74d82e526c1934f022e169a` |
| Suite | `learn/code/suites/easy` |
| Agent | Pi 1.6.1 |
| Model | `satyrn-local/qwen3.8-27b` |
| Inference | Local `llama-server`, loopback only |
| Reasoning | Off |
| Pydantic Evals | 2.80.0 |
| Harbor | 0.28.0 |
| Sandbox providers | Fence 0.1.68, Nono 0.16.0 |
| Samples per engine | 1 |

`SOURCE.json` records the source. `SUITE-LICENSE` contains the MIT license.
`task.json` defines the shared task inputs.

## Bootstrap

Install uv. Then select one or both sandbox providers:

- Fence: build the pinned source. `spikes/shared/build_fence.py` applies the
  `/proc/self` write patch. The host must supply Bubblewrap, Socat, and
  Landlock.
- Nono: install the Python package only. The `uv run` commands below pass
  `--with nono-py==0.16.0`. No separate binary is necessary.

Copy `spikes/shared/host-profile.example.json` to
`spikes/shared/host-profile.local.json`. Set the path of the inference
executable, the path of the model, and the toolchain paths on your host. The
engine checks each value before it starts a trial.

Prepare the host profile and the tests:

```bash
cd spikes/2026-12-10-agentclinic-three-engine
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  --with harbor==0.28.0 --with pydantic-evals==2.80.0 \
  python -m unittest discover -s tests -v
```

Qualify the grader fixtures with the selected provider:

```bash
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.qualify --sandbox fence
```

The qualification command grades both fixtures inside the sandbox. The
known-good fixture passes all four hidden checks. The known-broken fixture
fails only `test_home_html_element_declares_english_language`.

## Run the engines

Custom Python orchestration:

```bash
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m agentclinic.custom_engine --sandbox fence
```

Pydantic Evals:

```bash
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 \
  --with nono-py==0.16.0 \
  python -m agentclinic.pydantic_engine --sandbox nono
```

Harbor. Set the provider and its environment class first:

```bash
PROVIDER=fence
ENVIRONMENT=satyrn_fence.harbor_environment:FenceEnvironment
# Nono: PROVIDER=nono, ENVIRONMENT=satyrn_nono.harbor_environment:NonoEnvironment

HARBOR_TELEMETRY=0 PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with harbor==0.28.0 --with nono-py==0.16.0 harbor run \
  --path harbor/agentclinic \
  --env "$ENVIRONMENT" \
  --ek host_profile_path=../shared/host-profile.local.json \
  --agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent \
  --model satyrn-local/qwen3.8-27b \
  --verifier agentclinic.harbor_verifier:AgentClinicVerifier \
  --job-name "agentclinic-harbor-$PROVIDER" \
  --jobs-dir runs/harbor-jobs \
  --n-samples 1 \
  --n-concurrent 1
```

Add `--agent deterministic-substitute` to the custom or Pydantic command to run
the task without inference.

After the Harbor run, replace `<trial-dir>` and convert the native result:

```bash
python3 -m agentclinic.harbor_record \
  "runs/harbor-jobs/agentclinic-harbor-fence/<trial-dir>" \
  harbor-agentclinic
```

## Directory map

- `agentclinic/task.py`: instruction, expected IDs, and workspace fixtures.
- `agentclinic/grading.py`: hidden checks and layout reports.
- `agentclinic/attempt.py`: shared Pi execution and public trial records.
- `agentclinic/sandbox.py`: sandbox attempt stages and cleanup.
- `agentclinic/config.py`: explicit engine and sandbox selection.
- `agentclinic/custom_engine.py`: custom orchestration.
- `agentclinic/pydantic_engine.py`: Pydantic `Case` and evaluator adapter.
- `agentclinic/harbor_record.py`: native Harbor result conversion.
- `agentclinic/harbor_task.py`: Harbor input generator and canonical parity source.
- `agentclinic/harbor_verifier.py`: Harbor verifier for the hidden checks.
- `agentclinic/verifier_common.py`: pure grading rules shared by all engines.
- `agentclinic/public-record.schema.json`: complete public record schema.
- `harbor/agentclinic/`: generated Harbor inputs and hidden verifier.
- `evidence/`: sanitized records and raw-artifact hashes.
- `runs/`: ignored local raw artifacts.
- `workspaces/`: ignored local agent workspaces.

The public records use the same top-level schema. Native Pydantic reports and
Harbor job records stay outside that schema.

## Run metrics

`python -m agentclinic.metrics <trial-dir>` prints the run capture metrics for
one trial: turns, tool calls, failed tool calls, tokens, tokens per second,
budget peak, and compactions. A source that is absent is reported as `missing`,
never as zero.

The measured rows for the eighteen trials are in
[`RUN-METRICS.md`](RUN-METRICS.md).

## How the three designs differ

[Three engine design comparison](../../docs/research/2026-12-13-three-engine-design-comparison.md)
draws the five boundaries where the engines differ, the lifecycle of each one,
and the snapshot rule that caused a fault.

## Run plan

[The run plan](../../docs/plans/2026-12-13-m3-evaluation-run.md) states what
remains: extract the metrics from the stored trials, run the six macOS cells
with Nono, then decide.

## Trial matrix results on Linux

Run on the RTX 3090 host with the local Qwen3.8-27B server. Three engines, two
providers, one task, three repeats per cell: eighteen trials, one instruction
for all of them.

| Engine | Provider | Mechanically valid | Checks passed |
| --- | --- | --- | --- |
| Custom | Fence | 3 of 3 | 3 of 3 |
| Custom | Nono | 3 of 3 | 2 of 3 |
| Pydantic Evals | Fence | 3 of 3 | 3 of 3 |
| Pydantic Evals | Nono | 3 of 3 | 3 of 3 |
| Harbor | Fence | 3 of 3 | 3 of 3 |
| Harbor | Nono | 3 of 3 | 2 of 3 |

All eighteen trials meet the mechanical rule. Sixteen of eighteen pass every
check. The two that do not both wrote the route without a type annotation:

```python
def home(request):              # FastAPI answers 422 with a JSON body
def home(request: Request):     # the form that passes
```

### One instruction line changed the Harbor and Nono result

The first eighteen-trial run, before the instruction named the sandbox limit,
passed no Harbor and Nono checks: all three samples wrote the unannotated
route. The Nono trajectories also held attempts to list the trial directory,
the repository root, and `/`, each answered with `Permission denied`.

The instruction now says to work only inside the project directory and to
expect a refusal for every other path. In the second run the trials stopped
exploring, and Harbor and Nono passed two of three.

That is consistent with the denial messages driving the exploration, and it is
still an inference from six samples. The honest statement is: the sandbox
refuses host reads, the agent reacts to the refusal, and the instruction now
tells it what to expect.

### Both providers refuse, but a missing grant appears in Nono first

Fence and Nono both refuse a path outside the declared roots, with the same
message: `ls: cannot open directory ...`. No trial tried to write outside the
workspace.

The difference is in the policy model, not in the outcome. Nono is a strict
allowlist: a path that no grant names does not exist. Fence removes access with
deny rules, so a missing read grant shows up as a denial only where a rule is
present. That is why every missing grant surfaced under Nono first.

Measured refusals: before the instruction named the sandbox limit, the Nono
trials held fourteen and the Fence trials two. After it did, Fence four and
Nono none. The count follows the agent's probing, not the policy.

### Why Harbor and Nono interact differently

The engines keep one trial directory. The verifier workspace is copied inside
the verifier root, so one read grant covers the code under test.

Harbor runs two environments per trial with their own trial roots, and its
verifier workspace sits beside the tests root instead of inside it. Harbor
also fills that workspace after the verifier snapshot call, and it names
container paths that the environment must rewrite.

In the verifier phase the two models differ. Nono is a strict allowlist, so a
path that no grant names does not exist and the record shows `Permission
denied`. The Fence verifier profile denies writes to the workspace and still
permits the read, so the grader imported the code under test without a grant.
That is why the same missing grant produced an unreadable workspace under Nono
and no symptom under Fence.

The Harbor and Nono trial that failed its checks is not a sandbox fault. The
generated route was `def home(request):` with no type annotation, so FastAPI
answered 422 with a JSON body and the grader read that body as HTML. The same
failure reproduces outside every sandbox with the recorded artifacts.

### Nono needs four grants and one path

Nono replaces the environment it receives, so the profile carries the search
path itself. Without it the agent cannot find `uv` and spends every turn
searching the store.

The base grants must include `/dev`, `/proc`, `/sys`, and `/run`. The Bun
runtime that carries the agent reads them before any user code runs, and
aborts within a millisecond without them. `/proc` was previously forbidden by
a test guard; that guard now records the reason for the exception.

The verifier profile must grant read access to the workspace, because the
grader imports the code under test from the working directory.

### The instruction must match the sandbox

The task instruction told the agent to run `uv sync --frozen`. The sandbox has
no network and an empty package cache, so that command fails, and the agent
then spends its turns looking for a cache instead of writing code. Two Fence
trials failed this way after three earlier Fence trials passed. The
instruction now states that the dependencies are installed and that the
network is unavailable.

### Harbor needed ten fixes

Each fault hid the next one, so the order matters:

1. Harbor supplies a relative trial directory and then changes directory.
2. Cleanup deletes the trial root, which held the runtime log that explains a
   failed start.
3. `bash` was used although only `sh` is granted.
4. The agent toolchain list omitted `shell`.
5. The agent and verifier phases shared one profile file.
6. `verifier_root` was the whole trial root, so its deny rule also covered the
   workspace and the Pi state directory.
7. The sandbox starts commands at its own root, so relative paths broke; the
   environment now changes directory explicitly and rewrites `/app`, `/tests`,
   and `/logs` to host paths.
8. Pytest searched for a root directory above the granted tree. Pinning
   `--rootdir` and `--confcutdir` to the tests tree fixes it.
9. Harbor supplies `.` rather than a path for the agent executable, which the
   shell reads as the `.` builtin.
10. Harbor fills a separate verifier workspace after the snapshot call, so the
    snapshot must not be taken while that workspace is empty.

## Limits

This spike uses one sample per engine. It does not measure variance or compare
agent performance. It runs no Docker container. The Docker image and the
OpenRouter model from the exploration phase are superseded. Do not use them.

The trial matrix is an engine and provider pair: custom, Pydantic Evals, and
Harbor, each with Fence and with Nono. A Linux result alone does not complete
the matrix. The macOS Metal gate needs a contributor on Apple hardware.

## macOS result

The macOS preflight did not qualify Fence. The Fence agent profile permits an
external connection. The Fence inference profile hides the Metal device. Nono
passes the behavior and Metal preflights. The [macOS Metal gate
record](../../docs/research/2026-12-13-macos-metal-gate.md) holds the result and
the evidence. The six trials did not operate.
