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
The public trial record states this in `mechanical_status`. The field
`check_status` holds the outcome of the graded checks and does not decide
validity.

## Grader fixtures

These checks are independent of the provider choice:

- The known-good fixture must pass.
- The known-broken fixture must fail only the expected language check.

## Linux result

Three repeats per cell. Eighteen trials, one instruction for all of them.

| Engine | Provider | Mechanically valid | Checks passed |
| --- | --- | --- | --- |
| Custom | Fence | 3 of 3 | 3 of 3 |
| Custom | Nono | 3 of 3 | 2 of 3 |
| Pydantic Evals | Fence | 3 of 3 | 3 of 3 |
| Pydantic Evals | Nono | 3 of 3 | 3 of 3 |
| Harbor | Fence | 3 of 3 | 3 of 3 |
| Harbor | Nono | 3 of 3 | 2 of 3 |

The Linux gate is complete. Both providers qualify the grader fixtures.

## What remains

1. The macOS preflight stopped at two provider faults. The Fence agent
   profile permits an external connection, and both inference profiles hide
   the Metal device. Read the [macOS Metal gate
   record](../research/2026-12-13-macos-metal-gate.md). The six trials must
   wait for the two changes.
2. The review loop records every finding and its outcome.
3. The decision record states the provider choice after the Metal result.

## Limits

The matrix shows integration. It does not compare performance or agent quality.
Two of the eighteen trials fail their checks because the model wrote the route
without a type annotation.
