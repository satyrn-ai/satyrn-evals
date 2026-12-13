# M3 eval framework decision plan

Goal: choose the eval framework with evidence, and record the decision.

The comparison uses one shared coding task, three engines, and two sandboxes.
The task is the AgentClinic phase 1 home page from the mellum-worker cases.
The engines are the custom runner, Pydantic Evals, and Harbor. The sandboxes
are Fence and Nono.

## Step 1: repeat the passing cells (done)

Run each Fence cell three times, because one sample cannot separate a working
harness from a lucky run.

Result:

| Engine | Fence | Nono |
| --- | --- | --- |
| Custom | passed 3/3 | agent fails |
| Pydantic Evals | passed 3/3 | agent fails |
| Harbor | passed 3/3, reward 1.0 | agent does not start |

Evidence: `spikes/2026-12-10-agentclinic-three-engine/README.md` and the run
directories under `spikes/2026-12-10-agentclinic-three-engine/runs`.

The repeats found a silent failure. Harbor supplies `.` as the agent
executable, which the shell reads as its dot builtin. The trial then scored
zero without raising an exception.

## Step 2: score the requirement from issue 8 (next)

Issue 8 asks for a framework that makes it easy to collect issues, challenges,
workflows, and traces from real users, and to turn them into evals.

Measure it the same way for each engine:

1. Take one trajectory from a real case in the mellum-worker repository.
2. Turn it into a repeatable eval with one custom grader.
3. Record the time taken, the number of files touched, and the way the grader
   is written: hidden test, script, or Python function only.
4. Record what the engine keeps from the run: trajectory, tool calls, stdout,
   artifact tree, and scores.

Acceptance: each engine has a filled row, measured on the same case.

## Step 3: hand the macOS gate to a contributor

Fence must pass the same cell on Apple hardware with Metal. Provide the
commands, the expected result, and the failure signatures to look for.

Acceptance: one Metal result recorded, or a dated note that it is outstanding.

## Step 4: write the decision record

Write an ADR under `docs/adr/` with the evidence from steps 1 to 3, then update
issue 8 and the pull request that carries this branch.

Acceptance: the ADR states the chosen framework, the rejected options, and the
evidence for each.

## Step 5: park Nono

Record the blocker as a provider limit: the seccomp policy aborts the Bun
runtime that the Pi binary uses. Set a date to recheck a later Nono release.

Acceptance: a dated recheck entry in the ADR.

## Step 6: clean up and merge

Remove spike scaffolding that the decision does not need, delete the raw trial
artifacts, and fix the latent `download_file` error seen at
`artifacts/logs/artifacts`. Then squash merge the branch into `main`.

Acceptance: a green check run on `main` and no leftover trial directories.

## Limits

The matrix holds one task and one model. It shows that each engine runs the
target agent in a sandbox. It does not rank agent quality, and it does not
measure variance in model output.
