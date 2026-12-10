# Eval framework walkthrough spike

- Status: Completed exploratory screen
- Date: 2026-12-09
- Agent: Pi 1.6.1
- Model: `openrouter/qwen/qwen3.8-27b`

## Purpose

This spike compares the operating steps for Harbor, Pydantic Evals, and a custom Python baseline on one coding task. It does not select a framework.

The task came from `andrevanzuydam/mellum-worker` at commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`. The source uses the MIT license. See `LICENSE.mellum-worker`.

The model metadata declares the Apache-2.0 license. The earlier source review found no restricted-model notice on the OpenRouter model page. Review the model and provider terms again before a model or provider change.

## Contents

- `harbor/calculator/`: Harbor task, environment, and verifier.
- `tasks/calculator/`: Shared fixture for the custom and Pydantic Evals adapters.
- `eval_spike/`: Custom agent, sandbox, and grading adapters.
- `evidence/`: Sanitized result records and hashes for retained raw traces.

The raw workspaces and traces remain outside Git on the original research host. The evidence manifest records their retention location and hashes. The sanitized result records replace the local worktree prefix with `<spike-worktree>`.

## Prepare

Operate the commands in this directory. Set the OpenRouter credential in the shell environment. Do not write the credential to a file.

```sh
export OPENROUTER_API_KEY='<your-key>'
```

Build the shared image:

```sh
docker build -t satyrn-eval-spike:latest \
  harbor/calculator/environment
```

## Operate the custom baseline

```sh
python3 -m eval_spike.custom
```

## Operate Pydantic Evals

```sh
uv run --no-project --with pydantic-evals==2.80.0 \
  python -m eval_spike.pydantic_eval
```

## Operate Harbor

Do the static task checks:

```sh
uvx --from harbor==0.28.0 harbor lint harbor/calculator
```

Start one trial:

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

## Evidence and limits

Harbor completed one trial with reward 1.0. Pydantic Evals completed two passing trials. The custom baseline completed one passing trial. The untouched fixture failed the grader. A minimal quantity fix passed it.

The spike did not cover real-user issues, workflows, or traces. It did not operate `satyrn-agent`. It did not establish a host-native Harbor environment, Metal access, or CUDA access through Fence.

See [the full walkthrough](../../docs/research/2026-12-09-eval-framework-walkthrough.md) and [the proposed objective comparison](../../docs/research/2026-12-10-objective-eval-framework-comparison.md).
