# Eval framework spike

## Result

Harbor is the leading candidate for the next spike. Its built-in Pi adapter, separate verifier, trajectory conversion, and run metadata removed the most custom machinery. This is not a final framework decision. The spike covered one simple coding task and one agent.

Pydantic Evals supplied a clear task and evaluator API with a useful report. The adapter still owned the Docker lifecycle, workspace, agent trace, and grading. The custom baseline needed more code for those parts, but it had no framework dependency and made every behavior explicit.

## Shared conditions

The task came from `andrevanzuydam/mellum-worker` at commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`.

- Task: coding ladder rung 1.
- Prompt: `the cart total ignores quantity, fix it`.
- Agent: Pi 1.6.1.
- Model: `openrouter/qwen/qwen3.8-27b`.
- Thinking: off.
- Image: Node 24 and Pi 1.6.1 in `satyrn-eval-spike:latest`.
- Oracle: `node --test calculator.test.js`, plus a byte comparison with the original test file.

The model metadata declares the Apache-2.0 license. OpenRouter identifies the model as open-weight. The OpenRouter terms require compliance with model-specific restrictions. The model page did not list a restricted-model notice. Review these terms again before a model or provider change.

The custom and Pydantic runs used a read-only container root filesystem, dropped Linux capabilities, `no-new-privileges`, an unprivileged user, resource limits, and a mount for only the disposable workspace. The grader used no network and a read-only workspace. Harbor used its Docker environment and a separate verifier. The sandbox hardening was therefore equivalent in purpose, but not identical in every setting.

## Live results

| Candidate | Run | Result | Retained evidence |
| --- | --- | --- | --- |
| Custom | `custom-20261209T150743Z-e54d22` | Pass | Pi JSONL trace, stderr, grader output, result JSON |
| Pydantic Evals 2.80.0 | `pydantic-evals-20261209T150757Z-3a1786` | Pass | Pi JSONL trace, grader output, result JSON |
| Pydantic Evals 2.80.0 | `pydantic-evals-20261209T151205Z-4e9d05` | Pass | The same evidence, plus `report.txt` |
| Harbor 0.28.0 | `harbor-calculator` | Reward 1.0 | ATIF trajectory, native Pi session, artifacts, verifier result, job metadata |

The two Pydantic runs are separate samples. Their durations do not compare framework speed. Model work dominates the runtime, and the model can take a different path on each run.

The untouched task failed the oracle. A minimal quantity fix passed it. These direct checks used disposable workspaces, not new permanent fixtures.

Harbor recorded these additional facts:

- Pi version 1.6.1 and the expected OpenRouter model.
- No trial exception.
- A separate verifier with reward 1.0.
- An unchanged test file in the retained `/app` artifact.
- An `ATIF-v1.7` trajectory with eight steps.
- Input, cache, output token counts, and estimated cost.

Generated runs and workspaces are under `runs/` and `workspaces/`. Git ignores these directories.

## Candidate observations

### Harbor

The task used a portable directory with an instruction, environment, task definition, and verifier. Harbor installed no extra agent code because the shared image already contained Pi. Its agent authentication handled OpenRouter without a custom adapter.

The main advantages are existing coding-agent concepts, many built-in agents, custom agents and sandboxes, separate verification, trajectory conversion, and structured run results. The main costs are a larger dependency surface and more framework-specific task and run concepts.

### Pydantic Evals

The task was a Python function, and `DockerOracle` was a small custom evaluator. `Dataset.evaluate` produced a readable report with assertions and durations.

The main advantage is a small and typed Python API. The main limitation for this use case is that the framework does not own coding-agent workspaces, sandboxing, agent trajectories, or task packaging. Those parts remained in the shared adapter.

### Custom baseline

The custom entry point called the same prepare, run, and grade functions directly. This gave complete control and required no framework package.

The main advantage is the small conceptual surface. The main cost is that reports, retries, comparisons, task registration, metadata, and concurrency need custom code as the suite grows.

## Sandbox and GPU findings

Docker 29.9.3 ran the official CUDA vector-addition sample successfully with:

```sh
docker run --rm \
  --device nvidia.com/gpu=all \
  --cap-drop ALL \
  --security-opt no-new-privileges \
  --read-only \
  --tmpfs /tmp:rw,nosuid,nodev \
  nvcr.io/nvidia/k8s/cuda-sample:vectoradd-cuda12.5.0
```

The sample launched a CUDA kernel and printed `Test PASSED`. On this host, `--gpus all` failed with `AMD CDI spec not found`. The explicit NVIDIA Container Device Interface identifier worked. Harbor's own GPU reservation path remains untested.

Fence 0.1.68 was also investigated as a host-native sandbox. It needed `bubblewrap`, `socat`, and a Nix-specific execution rule. It then blocked an outside write, but CUDA and the allowed OpenRouter connection failed inside its sandbox. The spike stopped Fence debugging and used Docker. This result does not assess Fence on macOS.

Docker does not provide direct Metal access on macOS. A host-native sandbox and a corresponding Harbor environment adapter still need validation.

## Agent coverage

Pi ran through all three candidates. The `satyrn-agent` CLI exposes `--non-interactive`, `--prompt`, and `--trace`, which fit the same subprocess seam. It did not run because the configured model directory was empty and the documented native library paths were absent. This spike makes no claim that `satyrn-agent` passed.

Harbor also supports custom agents through `BaseAgent`. The custom and Pydantic adapters can invoke another executable through the existing Docker command seam. These are integration paths, not tested agent results.

## Collection-to-eval scope

The spike treated the `mellum-worker` task as an externally supplied case. Harbor's task directory was the most direct portable registration format. Pydantic Evals registered the case in Python. The custom runner used its own task paths.

Real-user issues, workflows, and traces were not available. Their collection, redaction, provenance links, and conversion into evals remain unvalidated.

## Reproduce

Run these commands from this worktree. Set `OPENROUTER_API_KEY` first.

```sh
docker build -t satyrn-eval-spike:latest harbor/calculator/environment

python3 -m eval_spike.custom

uv run --no-project --with pydantic-evals==2.80.0 \
  python -m eval_spike.pydantic_eval

uvx --from harbor==0.28.0 harbor lint harbor/calculator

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

## Next step

Port one multi-phase AgentClinic case to Harbor and the custom baseline. Include `satyrn-agent` after its native engine and model are available. Test Harbor's GPU path with the explicit CDI setting. Validate a host-native macOS sandbox before selecting the final sandbox design.
