# 2026-12-13 - Use Pydantic Evals as the eval engine and Nono as the sandbox

## Decision

Use Pydantic Evals as the eval engine and Nono as the default sandbox. Keep the
public trial record as the authority. The engine report is derived from the
record.

This governs the eval suite in this repository and the case format that
contributors author against. The case format design is part of
[issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20).

## Context & Rationale

The criteria were preregistered before any score existed. The
[verdict](../research/2026-12-13-eval-framework-verdict.md) states the method,
the results, and the measurements. The full evidence is in
[PR #18](https://github.com/satyrn-ai/satyrn-evals/pull/18), which stays open as
an archive and does not merge.

Three engines ran the same task in eighteen Linux trials. All eighteen trials
are mechanically valid. The custom runner and Pydantic Evals share one attempt
path. They differ in the Nono cell: the custom runner passed the checks in two
of three trials and Pydantic Evals in three of three. The recorded cause of the
failing trial is a model fault. The agent wrote `def home(request):` with no type
annotation, and FastAPI answered 422. The same failure reproduces outside every
sandbox.

The engine choice therefore rests on the code we would own. A trial result
cannot separate the engines, because a trial result measures the model.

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

Pydantic Evals adds 42 engine-specific lines to the custom runner: 51 lines
against 93. In exchange it supplies the case and report layer that the custom
runner does not have. Neither engine repaired an engine-specific fault to reach
a valid trial. A wrapper of 93 lines is removable, so the shared attempt code
stays the contract. The verdict holds the full comparison, including Harbor's
861 lines and its ten faults.

### The sandbox

Fence failed the macOS external network row. The cause is in our own profile:
the agent profile sets `allowLocalOutbound` to `true`. That is a policy fault we
can change. The Metal fault is upstream, in
[fencesandbox/fence#210](https://github.com/fencesandbox/fence/issues/210).

Nono passed both macOS rows. It uses a strict allowlist and needs explicit
grants. Three faults received a recorded grant or rule. The fourth was a refused
host read that the agent explored, and the instruction now names the sandbox
limit. The verdict holds the four rows.

## Impact & Next Steps

Benefits:

1. A contributor authors cases against the case format. The format stays free of
   engine detail and is part of
   [issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20).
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

1. The six macOS engine trials did not run. An engine that fails there can
   replace this decision.
2. Session-to-eval is untested. No recorded session exists from a small local
   model driving Satyrn's agent.
3. Compactions never fired, so that capture path is unproven.
4. Fence remains unqualified on macOS. This milestone does not ship the Fence
   provider, and
   [issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20) excludes it.

Three conditions replace this decision. An engine fails a gate on macOS. A
second coding agent exposes a gap that only one engine handles. The case format
shows that one engine cannot carry a case without a change to the case.
