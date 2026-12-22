# 2026-12-13 - Use Pydantic Evals as the eval engine and Nono as the sandbox

## Decision

Use Pydantic Evals as the eval engine and Nono as the default sandbox. Keep the
public trial record as the authority. The engine report is derived from the
record.

This governs the eval suite in this repository and the case format that
contributors author against. The case format design is part of
[issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20).

## Context & Rationale

The decision plan fixed the criteria and the decision rule before any score
existed. The [verdict](../research/2026-12-13-eval-framework-verdict.md) states
the inputs, the method, the results, and the measurements. Related records:
[Issue #8](https://github.com/satyrn-ai/satyrn-evals/issues/8),
[PR #21](https://github.com/satyrn-ai/satyrn-evals/pull/21), and
[the eval harness design](../specs/2026-12-13-eval-harness-design.md). The
comparison worktree stays in
[PR #18](https://github.com/satyrn-ai/satyrn-evals/pull/18) and is not part of
this repository.

Three engines ran the same task in eighteen Linux trials. All eighteen trials
are mechanically valid. The custom runner and Pydantic Evals share one attempt
path, so any check difference between them comes from the model. They differ in
the Nono cell: the custom runner passed the checks in two of three trials and
Pydantic Evals in three of three. The recorded cause of the failing trial is a
model fault. The agent wrote `def home(request):` with no type annotation, and
FastAPI answered 422. The same failure reproduces outside every sandbox.

The preregistered Nono Metal verification ran one trial per engine on an Apple
M5 Max. The custom runner and Pydantic Evals were valid with four of four
checks. Harbor was
invalid: the agent reached the fixed 600 second limit, and its four checks
failed. The local model file was not the pinned file, so that run does not
compare directly with the Linux matrix.

### Hard gates

| Gate | Custom runner | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Public record without a second set of shared types | pass | pass | pass, through a 247-line conversion |
| Any coding agent behind the same command shape | pass for Pi. `satyrn-agent` untested | pass for Pi | pass for Pi |
| Sandbox chosen by configuration | pass, both providers | pass, both providers | pass, both providers |
| Agent cannot read the hidden tests or the credentials | pass, 12 behavior rows | pass | pass |
| Model and license policy from [ADR 0001](0001-use-open-weight-models.md) | pass, local Qwen | pass | pass |

No candidate fails a gate. The `satyrn-agent` row is a shared gap. It does not
separate the candidates.

### The engine trade

The preregistered contract-fidelity measure counts engine-specific code. The
separate tie-break prefers the smaller adapter. On that measure the custom
runner wins: 51 lines against 93.

This decision overrides that measure, and it records the override here. The
measure covers engine code only. It excludes the case and report layer that the
[case format](https://github.com/satyrn-ai/satyrn-evals/blob/83c0468/docs/specs/2026-12-13-eval-case-format-design.md)
requires before a contributor can author a case.

Both engines need some new code for that layer:

| Work | Custom runner | Pydantic Evals |
| --- | --- | --- |
| Case and report objects | write a case type and a report | supplied by the package |
| Loader from case directories | included above | builds `Case(...)` and a `Dataset`, an estimated 100 to 150 lines |
| Estimated total | 301 to 401 lines | 193 to 243 lines |

The ranges do not overlap. Both figures are estimates, not measurements. Measure
them when the loader exists.

Neither engine repaired an engine-specific fault to reach a valid trial. The
wrapper is removable, so the shared attempt code stays the contract.

The verdict holds the comparison table. PR #18 lists the ten Harbor faults and
the four Nono faults.

### The sandbox

Fence failed the macOS external network row. The cause is in our own profile:
the agent profile sets `allowLocalOutbound` to `true`. That is a policy fault we
can change. The Metal fault is upstream, in
[fencesandbox/fence#210](https://github.com/fencesandbox/fence/issues/210).

Nono passed both macOS rows. It uses a strict allowlist and needs explicit
grants.

An [exploratory screen](../glossary.md#exploratory-screen) later ran five
qualification records on an Apple M5 Max, and all five passed. The startup record
offloaded 66 of 66 layers to Metal. That screen needed one local grant for the
Homebrew OpenSSL library. The documented `AGXDeviceUserClient` rule was
sufficient for this build.
A screen supports no comparative claim, and no engine trial ran in it. It is
prerequisite evidence for the M3.3 harness work only.

In the Linux matrix, four faults appeared only under Nono. Three received a
recorded grant or rule. The fourth was a refused host read that the agent
explored, and the instruction now names the sandbox limit. The verdict holds the
four sandbox rows. The macOS work added two grant-only faults of its own: the
node toolchain in the verification, and the Homebrew OpenSSL library in the
screen.

## Impact & Next Steps

Benefits:

1. A contributor authors cases against the case format. The format stays free of
   engine detail.
2. The public trial record is the single authority. Run capture and failure
   transparency do not depend on the engine.
3. The engine is removable. The wrapper is 93 lines over shared code.

Costs and risks:

1. The project takes a dependency on `pydantic-evals`.
2. Two artifacts exist: the record and the Pydantic report. The record stays
   authoritative. The report stays derived.
3. The online evaluation path assumes pydantic-ai agents. The agent here is Pi,
   so only the batch path applies.

Open gaps, named rather than hidden:

1. The six macOS matrix trials did not complete. The three Nono cells ran as
   the Metal verification. The custom runner and Pydantic Evals each hold one
   valid trial, and Harbor holds one invalid trial. The three Fence cells did
   not run.
2. The Mac Harbor trial stopped at a fixed 600 second agent limit. A new
   preregistered run must decide that limit before the macOS matrix finishes.
3. Both Mac runs used a local model file that differs from the pinned digest,
   so they do not compare directly with the Linux matrix.
4. Session-to-eval is untested. No recorded session exists from a small local
   model driving Satyrn's agent.
5. Compactions never fired, so that capture path is unproven.
6. Fence remains unqualified on macOS. This milestone does not ship the Fence
   provider, and
   [issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20) excludes it.

Three conditions replace this decision. An engine fails a gate on macOS. A
second coding agent exposes a gap that only one engine handles. That condition is
measured when the agent cannot run behind the engine command shape without a
change to shared types. The case format shows that one engine cannot carry a case
without a change to the case.
