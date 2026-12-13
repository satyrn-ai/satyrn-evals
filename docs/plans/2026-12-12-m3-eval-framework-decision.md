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

## Case format

[The case format design](../specs/2026-12-13-eval-case-format-design.md) states
the authored artifact and the review path. The artifact stays free of engine
detail, so the engine choice stays reversible.

## Run plan

[The run plan](2026-12-13-m3-evaluation-run.md) states how the remaining
evidence is collected. It does not repeat the Linux trials.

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

## Framework selection criteria

This section is a preregistration. It is written before the scores and before
the Metal result. Do not change it to fit a preferred answer.

### Hard gates

A candidate that fails one gate is out. Do not score it.

| Gate | Settled by |
| --- | --- |
| Produces the public trial record without a second set of shared types | the record from one trial |
| Runs any coding agent behind the same command shape | Pi now, `../satyrn-agent` later |
| Selects the sandbox by configuration | one valid trial for each provider |
| Keeps the agent away from the hidden tests and the credentials | the behavior check output |
| Keeps the model and license policy from ADR 0001 | the manifest |

### Scored criteria

| Criterion | Measurement | Why it decides |
| --- | --- | --- |
| Contract fidelity | count of engine-specific files and types outside the adapter | the maintenance cost follows this count |
| Integration cost | number of faults repaired to reach a mechanically valid trial | the spike record supplies the number |
| Failure transparency | does the record separate a sandbox failure from a failed check | a reader must not read a failed check as a failed provider |
| Run capture | which facts a trial records | the evidence base for the requirement in issue 8 |

Weight contract fidelity and run capture highest. They carry the maintenance
cost and the requirement.

The session-to-eval rate is not scored. It is untested. No recorded session
exists from a real user who drove Satyrn's agent with a small local model, so
any number would come from a synthetic case that measures our own test data.
Record it as untested and state that the requirement in issue 8 has no
measurement in this milestone.

### Run capture, stated as a requirement

A candidate must record these facts for every trial, without a second tool:

1. The agent transcript, one event per tool call, with a timestamp.
2. The agent error output and its exit code.
3. The model name and the agent name and version.
4. The duration of each phase: agent, transfer, grader.
5. The grader output and the check identifiers.
6. The sandbox profile digest for each phase.

A real session must enter the same path when these hold:

1. A recorded session converts to a case with a scripted step, not manual
   transcription.
2. Redaction runs on that path.
3. The case runs again and produces the same check identifiers.

These three conditions are a requirement for a later milestone. They are not
measured here, because no real user session exists. Do not score them.

### Agent run metrics

Run capture also carries the agent cost and behaviour. These five metrics come
from the agent stream and the inference log, so a candidate must not need a
second tool for them.

| Metric | Source | State |
| --- | --- | --- |
| Turns | count of `turn_end` events | measured: 9 to 12 turns in a normal trial, 141 in one Harbor trial |
| Failed tool calls | `tool_execution_end` with `isError` | measured: 0 to 2 in a normal trial, 6 in the 141-turn trial |
| Tokens, input and output | `usage` on the assistant message | measured: 43,408 to 62,509 tokens in a normal trial, 2,458,543 in the 141-turn trial |
| Tokens per second | the inference log, `eval time` and `prompt eval time` per request | measured: 40.1 output tokens per second, 1,114 prompt tokens per second |
| Budget use | prompt tokens per request against the 32,000 token window | available from the same two sources |
| Compactions | `compaction_start` and `compaction_end` events | not observed: 0 in 18 trials, so the capture path is untested |

A report that omits any row is incomplete. Record the row as missing rather
than as zero, because zero is a measured value.

### Third-party egress is a gate

Run capture must not send data to a third party. A candidate that reports usage
data by default fails this gate unless one documented switch turns it off and a
run with the switch shows no outgoing connection from the harness process.

Harbor reports usage to PostHog by default. The Python package holds a project
key, records the command and the job event, and reads agent environment markers.
The switch is `HARBOR_TELEMETRY=0`. The run commands in this repository now set
it. Verify the switch with a run, not with the documentation.

Pydantic Evals records spans through OpenTelemetry and holds the span tree in
the evaluator context. Its online path evaluates stored traces, and the
documentation names Logfire as the store. It needs no network unless that
export is configured.

### Decision rule

1. Remove every candidate that fails a gate.
2. Score the remaining candidates on the four criteria.
3. On a tie, prefer the smaller adapter. The order is custom runner first,
   then Pydantic Evals, then Harbor.
4. Record the evidence that would reverse the decision.

### Excluded comparisons

Do not compare trial outcomes. The 18 trials show that the engines produce the
same checks under the same agent, so an outcome difference measures the model.
Do not score session-to-eval. There is no real user session to measure.
Do not judge ergonomics from documentation. This spike contradicted the
documentation twice: Harbor needed ten repairs, and the Nono SDK hid a strict
allowlist behind a friendly interface.
