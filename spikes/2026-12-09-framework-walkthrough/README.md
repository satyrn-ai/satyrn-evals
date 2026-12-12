# Eval framework walkthrough spike

- Status: Completed exploratory screen
- Date: 2026-12-09
- Agent: Pi 1.6.1
- Model: `satyrn-local/qwen3.8-27b`
- Inference: Local `llama-server`, loopback only
- Sandbox providers: Fence 0.1.68, Nono 0.16.0

## Purpose

This spike compares the operating steps for Harbor, Pydantic Evals, and a custom Python baseline on one coding task. It does not select a framework.

The task came from `andrevanzuydam/mellum-worker` at commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`. The source uses the MIT license. See `LICENSE.mellum-worker`.

The first screen on 2026-12-09 used a Docker image, the OpenRouter provider, and the `openrouter/qwen/qwen3.8-27b` model. Those steps are superseded. The current commands run Pi inside a local sandbox with the local model. Do not use Docker for this spike.

The open-weight model ADR restricts the model choice. The local model file must keep a license that permits eval, harness, and review use. Review the current license and service terms before every model or provider change.

## Contents

- `harbor/calculator/`: Harbor task and hidden verifier.
- `tasks/calculator/`: Shared fixture for the custom and Pydantic Evals adapters.
- `eval_spike/`: Custom agent, sandbox, grading, and Harbor adapters.
- `evidence/`: Sanitized result records and hashes for retained raw traces.

The raw workspaces and traces remain outside Git on the original research host. The evidence manifest records their retention location and hashes. The sanitized result records replace the local worktree prefix with `<spike-worktree>`.

## Prepare

Install uv. Select one sandbox provider:

- Fence: build the pinned source with `spikes/shared/build_fence.py`. The host must supply Bubblewrap, Socat, and Landlock.
- Nono: pass `--with nono-py==0.16.0` to each command below. No separate binary is necessary.

Copy `spikes/shared/host-profile.example.json` to
`spikes/shared/host-profile.local.json` and set the inference, model, and toolchain paths for your host. The engine checks each value before it starts a trial.

Do the unit checks:

```sh
cd spikes/2026-12-09-framework-walkthrough
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  --with harbor==0.28.0 --with pydantic-evals==2.80.0 \
  python -m unittest discover -s tests -v
```

## Operate the custom baseline

```sh
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with nono-py==0.16.0 \
  python -m eval_spike.custom --sandbox fence
```

Use `--sandbox nono` for the Nono provider. Add `--host-profile <path>` to
override the local profile.

## Operate Pydantic Evals

```sh
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with jsonschema==4.25.1 --with pydantic-evals==2.80.0 \
  --with nono-py==0.16.0 \
  python -m eval_spike.pydantic_eval --sandbox nono
```

## Operate Harbor

Do the static task checks:

```sh
uvx --from harbor==0.28.0 harbor lint harbor/calculator
```

Set the environment class for the selected provider:

```sh
# Fence
ENVIRONMENT=eval_spike.harbor_environment:FenceCalculatorEnvironment
# Nono: ENVIRONMENT=eval_spike.harbor_environment:NonoCalculatorEnvironment
```

Start one trial:

```sh
PYTHONPATH=../shared uv run --no-project --python 3.14 \
  --with harbor==0.28.0 --with nono-py==0.16.0 harbor run \
  --path harbor/calculator \
  --env "$ENVIRONMENT" \
  --ek host_profile_path=../shared/host-profile.local.json \
  --agent satyrn_sandbox.harbor_agent:LocalQwenPiAgent \
  --model satyrn-local/qwen3.8-27b \
  --verifier eval_spike.harbor_verifier:CalculatorVerifier \
  --jobs-dir runs/harbor-jobs \
  --job-name "harbor-calculator" \
  --n-samples 1 \
  --n-concurrent 1
```

## Evidence and limits

Harbor completed one trial with reward 1.0. Pydantic Evals completed two passing trials. The custom baseline completed one passing trial. The untouched fixture failed the grader. A minimal quantity fix passed it.

The first screen ran Docker, the OpenRouter provider, and host-native grading. The current code runs no Docker container and grades inside the sandbox.

The spike did not cover real-user issues, workflows, or traces. It did not operate `satyrn-agent`. The Linux hardware gate and the macOS Metal gate remain open. A Linux result alone does not complete the comparison.

See [the full walkthrough](../../docs/research/2026-12-09-eval-framework-walkthrough.md) and [the proposed objective comparison](../../docs/research/2026-12-10-objective-eval-framework-comparison.md).
