# 2026-12-13 - Use Pydantic Evals as the eval engine and Nono as the sandbox

## Decision

Use Pydantic Evals as the eval engine and Nono as the default sandbox. Keep the
public trial record as the authority: the engine wraps the record, and the
engine report is derived from it. Fence stays available on Linux and is
unqualified on macOS.

This governs the eval suite in this repository and the case format that
contributors author against.

## Context & Rationale

Three engines ran the same task, the same agent, and the same two sandboxes in
eighteen Linux trials. All eighteen trials are mechanically valid, and sixteen
pass every check. The engine choice cannot come from those check results,
because the custom runner and Pydantic Evals drive the same attempt code and
produce the same behaviour.

The criteria were preregistered before any score existed. The verdict and the
full evidence are in
[the eval framework verdict](../research/2026-12-13-eval-framework-verdict.md).
The comparison worktree is archived in
[PR #18](https://github.com/satyrn-ai/satyrn-evals/pull/18) and does not merge.

### Hard gates

| Gate | Custom runner | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Public record without a second set of shared types | pass | pass | pass, through a 247-line conversion |
| Any coding agent behind the same command shape | pass for Pi; `satyrn-agent` untested | pass for Pi | pass for Pi |
| Sandbox chosen by configuration | pass, both providers | pass, both providers | pass, both providers |
| Agent cannot read the hidden tests or the credentials | pass, 12 behavior rows | pass | pass |
| Model and license policy from ADR 0001 | pass, local Qwen | pass | pass |

No candidate fails a gate. The `satyrn-agent` row is a shared gap, not a
difference between candidates.

### Scored criteria

| Criterion | Custom runner | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Contract fidelity, engine-specific code | 51 lines | 93 lines, a wrapper | 861 lines across three files |
| Integration cost, faults to a valid trial | 0 | 0 | 10 |
| Failure transparency | record written directly | record written directly | record converted from a foreign document |
| Run capture | trace and inference log | trace, inference log, span tree | trajectory and inference log |

Pydantic Evals wins on contract fidelity and integration cost while matching the
custom runner on behaviour. Its 93 lines are a wrapper, so the shared attempt
code stays the contract and the engine can be removed without a rewrite.

Harbor's ten faults came from splitting argv ownership and from filling a
verifier workspace after the snapshot call. It is strong at orchestration across
many jobs and many environments, which this project does not need yet.

### The sandbox

| Evidence | Fence | Nono |
| --- | --- | --- |
| Linux behavior, 12 rows | pass | pass |
| Linux CUDA inference on the RTX 3090 | pass | pass |
| macOS behavior, 12 rows | fail, external network reachable | pass |
| macOS Metal inference | fail, no Metal device client | pass |

Fence fails the macOS external network row. That is a network policy defect, not
a missing feature. Nono is a strict allowlist and needs explicit grants; each of
the four faults that appeared under Nono has a recorded grant or rule.

## Impact & Next Steps

Benefits:

1. A contributor authors cases against the case format design, which stays
   free of engine detail. The design is part of
   [issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20).
2. The public trial record is the single authority, so run capture and failure
   transparency do not depend on the engine.
3. The engine is removable: the wrapper is 93 lines over shared code.

Costs and risks:

1. A dependency on `pydantic-evals`.
2. Two artifacts exist: the record and the Pydantic report. The record stays
   authoritative and the report stays derived.
3. The online evaluation path assumes pydantic-ai agents. The agent here is Pi,
   so only the batch path applies.

Open gaps, named rather than hidden:

1. The six macOS engine cells with Nono are not run. An engine that fails there
   can replace this decision.
2. Session-to-eval is untested. No recorded session exists from a small local
   model driving Satyrn's agent.
3. Compactions were never exercised, so that capture path is unproven.
4. Fence remains unqualified on macOS until the upstream network and GPU faults
   are repaired.

[Issue 20](https://github.com/satyrn-ai/satyrn-evals/issues/20) carries the
implementation. This decision is replaced when an engine fails a gate on macOS,
when a second coding agent exposes a gap that only one engine handles, or when
the case format shows that one engine cannot carry a case without a change to
the case.
