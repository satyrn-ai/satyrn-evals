# M3 provider acceptance plan

Goal: show that each engine completes one mechanically valid trial with each
provider, on Linux, and record the result.

The scope is the acceptance matrix. It does not score the engines against each
other. The trials are integration evidence.

## Acceptance matrix

Three engines: custom runner, Pydantic Evals, Harbor.
Two providers: Fence and Nono.
One task: the AgentClinic phase 1 home page.

This gives six trials on Linux. A contributor must repeat the same six trials
on macOS with Metal. Linux evidence does not satisfy the macOS gate.

## Trial validity

A trial counts only when all of these hold:

1. The agent completes.
2. The grader completes.
3. The result holds the four expected check identifiers.
4. The result holds a layout result.
5. No sandbox error and no cleanup error.

A trial that fails any item is a failed trial, not evidence for the engine.

## Grader fixtures

These checks are independent of the provider choice:

- The known-good fixture must pass.
- The known-broken fixture must fail only the expected language check.

## State on Linux

| Engine | Fence | Nono |
| --- | --- | --- |
| Custom | passes 3/3 | fails: the agent aborts |
| Pydantic Evals | passes 3/3 | fails: the agent aborts |
| Harbor | passes 3/3, reward 1.0 | fails: the agent does not start |

The Fence column satisfies the matrix. The Nono column does not, so two of the
six Linux trials are outstanding.

## Steps

1. Record the Fence trials against the validity list above. Done for three
   runs per engine; one recorded trial per engine is required.
2. Make the Nono trials valid, or record why they cannot be. The blocker is a
   seccomp policy that aborts the Bun runtime that the Pi binary uses.
3. Run the known-good and known-broken grader fixtures.
4. Hand the six-trial macOS matrix to a contributor with commands, expected
   results, and failure signatures.
5. Record the outcome, then clean up and squash merge.

## Limits

The matrix shows integration. It does not compare performance or agent quality.
