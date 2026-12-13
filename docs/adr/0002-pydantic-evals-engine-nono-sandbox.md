# 2026-12-13 - Use Pydantic Evals as the eval engine and Nono as the sandbox

## Decision

Use Pydantic Evals as the eval engine and Nono as the default sandbox. Keep
the shared attempt code and the public trial record as the authority: the
engine wraps them, and the engine report is derived from them. Fence stays
available on Linux and is unqualified on macOS.

This governs the eval suite in this repository and the case format that
contributors author against.

## Context & Rationale

Three engines ran the same task, the same agent, and the same two sandboxes in
eighteen Linux trials. All eighteen trials are mechanically valid, and sixteen
pass every check. The engine choice cannot come from those check results,
because custom and Pydantic Evals drive the same attempt code and produce the
same behaviour.

The criteria were preregistered before any score existed:
[the decision plan](../plans/2026-12-12-m3-eval-framework-decision.md).

### Hard gates

| Gate | Custom | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Public record without a second set of shared types | pass | pass | pass, through a 247-line conversion |
| Any coding agent behind the same command shape | pass for Pi; `satyrn-agent` untested | pass for Pi | pass for Pi |
| Sandbox chosen by configuration | pass, both providers | pass, both providers | pass, both providers |
| Agent cannot read the hidden tests or the credentials | pass, 12 behavior rows on Linux | pass | pass |
| Model and license policy from ADR 0001 | pass, local Qwen | pass | pass |

No candidate fails a gate. The `satyrn-agent` row is a shared gap, not a
difference between candidates.

### Scored criteria

| Criterion | Custom | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Contract fidelity, engine-specific code | 51 lines | 93 lines, a wrapper | 861 lines across three files |
| Integration cost, faults to a valid trial | 0 | 0 | 10 |
| Failure transparency | record written directly | record written directly | record converted from a foreign document |
| Run capture | trace plus inference log | trace, inference log, span tree | trajectory plus inference log |

Evidence: [the eighteen-trial matrix and faults](../../spikes/2026-12-10-agentclinic-three-engine/README.md),
[the measured run capture rows](../../spikes/2026-12-10-agentclinic-three-engine/RUN-METRICS.md),
and [the design comparison](../research/2026-12-13-three-engine-design-comparison.md).

Pydantic Evals wins on contract fidelity and integration cost while matching
the custom runner on behaviour. Its 93 lines are a wrapper, so the shared
attempt code stays the contract and the engine can be removed without a
rewrite. Harbor's ten faults came from splitting argv ownership and from
filling a verifier workspace after the snapshot call.

### The sandbox

| Evidence | Fence | Nono |
| --- | --- | --- |
| Linux behavior, 12 rows | pass | pass |
| Linux CUDA inference on the RTX 3090 | pass | pass |
| macOS behavior, 12 rows | fail, external network reachable | pass |
| macOS Metal inference | fail, no Metal device client | pass |

Evidence: [the macOS gate record](../research/2026-12-13-macos-metal-gate.md) and
[the Nono qualification note](../research/2026-12-11-nono-sandbox-qualification.md).

Fence fails the macOS external network row, which is a network policy defect,
not a missing feature. Nono is a strict allowlist and needs explicit grants; the
four faults that appeared under Nono are recorded, and each has a grant or a
rule.

### Options considered

- **The custom runner.** Smallest adapter, but it supplies no case or report
  layer. A contributor would need a case registry and a report before authoring
  a case, which is the work the engine choice is meant to avoid.
- **Harbor.** Strong at orchestration across many jobs and many environments.
  It also owns the trial, the exec request, and the record, which cost ten
  faults and 861 lines for a comparison we do not need yet.
- **Fence as the default sandbox.** Qualified on Linux and unqualified on
  macOS. Keep it for Linux evidence and revisit when the network policy and the
  Metal device client are repaired upstream.

## Impact & Next Steps

Benefits:

1. A contributor authors cases against
   [the case format](../specs/2026-12-13-eval-case-format-design.md) without
   reading engine code.
2. The public trial record stays the single authority, so run capture and
   failure transparency do not depend on the engine.
3. The engine is removable: the wrapper is 93 lines over shared code.

Costs and risks:

1. A dependency on `pydantic-evals`. The custom runner stays in the suite as the
   reference path, because it has no evaluator dependency.
2. Two artifacts exist: our record and the Pydantic report. The record stays
   authoritative and the report stays derived.
3. The engine report assumes pydantic-ai agents for its online path. Our agent
   is Pi, so only the batch path applies.

Open gaps, named rather than hidden:

1. The six macOS engine cells with Nono are not run. An engine that fails there
   can replace this decision.
2. Session-to-eval is untested. No recorded session exists from a small local
   model driving Satyrn's agent, so the requirement in issue 8 has no
   measurement.
3. Compactions were never exercised, so that capture path is unproven.
4. Fence remains unqualified on macOS until the upstream network and GPU
   faults are repaired.

This decision is replaced when an engine fails a gate on macOS, when a second
coding agent exposes a gap that only one engine handles, or when the case
format shows that one engine cannot carry a case without a change to the case.
