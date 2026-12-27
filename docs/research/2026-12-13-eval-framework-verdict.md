# Eval framework verdict

- Date: 2026-12-13

## Question

Which eval framework should this project use to run coding-agent evaluations?
The framework must run any coding agent and use a sandbox. It must also make it
easy to turn a real issue, challenge, workflow, or trace into a repeatable eval.

## Inputs

| Item | Value |
| --- | --- |
| Suite | mellum-worker AgentClinic Easy phase 1, revision `f6e5f48`, MIT license |
| Model | Qwen3.8-27B on a local llama.cpp server, `satyrn-local/qwen3.8-27b` |
| Agent | Pi 1.6.1 under a sandbox profile |
| Harness and grader | commit `bb586fe` for the eighteen Linux trials and the macOS preflight |
| Harness and grader, Mac runs | commit `c60822c` for the Nono Metal verification and the Metal screen |
| Linux environment | RTX 3090 host with CUDA |
| Mac environment | Apple M5 Max, macOS 27.2.1, Metal |
| Arms | three engines against two sandboxes, three repeats per cell |
| Baseline | the custom runner |
| Measurements | mechanical validity, check result, run capture metrics |
| Decision rule | hard gates first, then the scored criteria, then the smaller adapter on a tie |

The criteria and the decision rule are preregistered in
[the decision plan](https://github.com/satyrn-ai/satyrn-evals/blob/bb586fe/docs/plans/2026-12-12-m3-eval-framework-decision.md).
Do not change them after the scores exist.

## Method

1. Three engines ran the same task, the same agent, and the same two sandboxes:
   eighteen Linux trials, three repeats per cell.
2. A trial counts only when the mechanical trial rule passes. The rule checks a
   completed agent, a completed grader, the expected check identifiers, a layout
   result, and no sandbox or cleanup error.
3. A contributor ran the provider preflight on macOS with Metal.
4. The preregistered Nono Metal verification ran one trial per engine.
5. A hardware screen later ran five qualification records on an Apple M5 Max. A
   screen is an informal run, so it supports no comparative claim.
6. The six macOS matrix trials did not run.
7. Run capture metrics come from the eighteen Linux trial records, without a
   rerun. Raw trial artifacts are not retained. The metric rows are in
   [`RUN-METRICS.md`](https://github.com/satyrn-ai/satyrn-evals/blob/bb586fe/spikes/2026-12-10-agentclinic-three-engine/RUN-METRICS.md).

The comparison worktree is archived in
[PR #18](https://github.com/satyrn-ai/satyrn-evals/pull/18). This document states
the result. It does not repeat the evidence tables.

## Result: the engines

### What the trials can separate

| | Custom runner | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Linux trials that are mechanically valid | 6 of 6 | 6 of 6 | 6 of 6 |
| Fence cell, trials that pass every check | 3 of 3 | 3 of 3 | 3 of 3 |
| Nono cell, trials that pass every check | 2 of 3 | 3 of 3 | 2 of 3 |
| Mac Nono verification | valid, 4 of 4 checks | valid, 4 of 4 checks | invalid, agent timeout |

The trials do not separate the custom runner from Pydantic Evals. Both are valid
on Linux, and each holds one valid macOS trial in the Metal verification. Both
pass four of four checks there, both write the record directly, and neither
repaired an engine-specific fault. They share one attempt path, so any check
difference between them comes from the model. Two Linux trials failed their
checks, one for the custom runner with Nono and one for Harbor with Nono. Both
wrote `def home(request):` with no type annotation. FastAPI answered 422, and
the grader read that body as HTML. The same failure reproduces outside every
sandbox.

### The four preregistered criteria

The plan scores four criteria and weights contract fidelity and run capture
highest. Engine code is counted in lines here, as the ADR proxy for the
preregistered file-and-type count.

| Criterion | Custom runner | Pydantic Evals | Harbor | Which way it scores |
| --- | --- | --- | --- | --- |
| Contract fidelity: engine code | 51 lines | 93 lines, a wrapper | 861 lines across three files | custom |
| Integration cost: engine faults to a valid trial | 0 | 0 | 10 | custom and Pydantic tie |
| Failure transparency: record path | written directly | written directly | converted from a foreign record | custom and Pydantic tie |
| Run capture: the six required facts | all six | all six | trajectory only | custom and Pydantic tie on the requirement |

On the requirement, run capture ties. Pydantic Evals adds a span tree that no
requirement asks for, so the addition does not score. On these four criteria the
custom runner wins contract fidelity, and the other three criteria tie.

### The case layer, which the four criteria do not score

The [case format design](https://github.com/satyrn-ai/satyrn-evals/blob/83c0468/docs/specs/2026-12-13-eval-case-format-design.md)
sets the work. A case holds an instruction, a pinned workspace, hidden tests,
and two baselines. A manifest lists the approved cases, and it is the only list
that a suite may run.

| | Custom runner | Pydantic Evals |
| --- | --- | --- |
| Case and report layer | not supplied | `Case`, `Dataset`, and a report, inside the wrapper |
| Loader that maps case directories | a case type and a report come first | builds `Case(...)` and a `Dataset` per the design |
| Estimated engine plus loader | 51 plus 250 to 350, so 301 to 401 | 93 plus 100 to 150, so 193 to 243 |

The ranges do not overlap. The estimate therefore holds across its full range.

### Why the decision goes to Pydantic Evals

No engine fails a hard gate, and `satyrn-agent` is a shared gap, so the gates do
not decide. The decision follows from four steps.

1. The four scored criteria cannot separate the two engines. The custom runner
   wins contract fidelity, and the other three tie on their requirements.
2. The case layer is outside those four criteria. Pydantic Evals supplies it.
   The custom runner supplies neither a case type nor a report, so a contributor
   cannot author a second case until we write both.
3. The preregistered contract-fidelity measure counts engine code only. It does
   not count the missing layer, so on that measure the custom runner wins, 51
   lines against 93.
4. The decision overrides that measure, and ADR 0002 records the override. With
   the layer counted, Pydantic Evals is smaller: 193 to 243 lines against 301 to
   401.

Row 2 of the case table is the reason the answer changes. The estimate only
sizes that reason.

Pydantic Evals is the winner because, of the two engines that pass every gate,
it is the only one that supplies the case layer. The record path and the fault
count are equal, and they do not decide.

### What would reverse this

ADR 0002 records three replacement conditions. An engine fails a gate on macOS.
A second coding agent exposes a gap that only one engine handles. The case format
shows that one engine cannot carry a case without a change to the case.

The middle condition has a test: the second agent cannot run behind the Pydantic
Evals command shape without a change to shared types.

Two further conditions would reverse this note, and the ADR does not hold them:

1. The case layer costs under about 140 lines. Then 51 lines plus that layer
   stays below the 193-line floor of the Pydantic Evals estimate.
2. The milestone accepts a one-case suite and no report, and the case format is
   amended to say so.

### Nono faults, shared by both engines

Four faults appeared only under Nono, and every engine shared them. Three
received a recorded grant or rule. The fourth was a refused host read that the
agent explored, and the instruction now names the sandbox limit.

## Result: the sandboxes

| Evidence | Fence | Nono |
| --- | --- | --- |
| Linux behavior, 12 rows | pass | pass |
| Linux CUDA inference, RTX 3090 | pass | pass |
| macOS behavior, 12 rows | fail, external network reachable | pass |
| macOS Metal inference | fail, no Metal device client | pass |

Fence permits an external connection from the agent sandbox on macOS. The cause
is in our own profile, which sets `allowLocalOutbound` to `true`. The Metal fault
is upstream, in [fencesandbox/fence#210](https://github.com/fencesandbox/fence/issues/210).

## Result: the Mac Metal screen

| Record | Result | Observation |
| --- | --- | --- |
| `metal-startup` | passed | offloaded 66 of 66 layers to the GPU |
| `metal-generation` | passed | two identical marker responses |
| `metal-network-denial` | passed | agent exit 1 |
| `metal-outside-write-denial` | passed | agent exit 1, no host file |
| `nono-hardware-cleanup` | passed | loopback port closed |

The pinned llama.cpp Metal path ran under Nono on an Apple M5 Max, as recorded
in [the screen record](https://github.com/satyrn-ai/satyrn-evals/blob/9df887a/docs/research/2026-12-13-m3-metal-screen.md).
One fault appeared first. The server did not start, because the pinned build
links OpenSSL from Homebrew and the host profile granted only the build
directory. One local grant repaired it. The screen says nothing about the task, the agent, or the
engine.

## Result: the Mac verification

| Engine | Result | Checks | Metal offload |
| --- | --- | --- | --- |
| Custom runner | valid | 4 of 4 passed | 66 of 66 layers |
| Pydantic Evals | valid | 4 of 4 passed | 66 of 66 layers |
| Harbor | invalid | 0 of 4 passed | 66 of 66 layers |

Harbor stopped at a fixed 600 second agent limit. It sent 115 model requests
through Metal, at about 15.8 output tokens per second. The workspace held a
correct route, and the four checks still failed because the agent did not
finish. That is a time-limit fault, not a Metal fault.

The run used a local model file that differs from the pinned digest, so it does
not compare directly with the Linux matrix. It holds one trial per engine.

## Result: run capture

| Metric | Range |
| --- | --- |
| Turns | 8 to 258 |
| Failed tool calls | 1 to 3 in a normal trial. 65 of 80 and 243 of 259 in two trials |
| Tokens | 39,541 to 5,049,322 |
| Output tokens per second | 35.9 to 41.7 on Linux |
| Budget peak | 0.089 to 0.095 of the 32,000 window in seventeen trials. 0.315 in one |
| Compactions | 0 in every trial, recorded as unexercised |

The budget peak values divide by the 32,000 window that the spike used. The
current harness reads the window from `SOURCE.json`, which pins 32768, so the
same peak reports a larger fraction now. The table stays as the screen wrote
it.

The failed-call ratio separates a slow trial from a trial that fights the
sandbox policy. A high turn count alone does not.

## Verdict

Use Pydantic Evals as the engine and Nono as the sandbox. Keep the public trial
record as the authority and treat the engine report as derived.

The decision is recorded in
[ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md).

## What this verdict does not claim

1. It does not rank the engines on Linux check results. Those measure the model.
2. It does not measure session-to-eval. No real user session exists from a small
   local model driving Satyrn's agent.
3. It does not prove the compaction capture path.
4. It does not cover the six macOS matrix trials. The three Nono engine cells
   ran as the Metal verification, and the three Fence cells did not run.
5. It does not compare the Mac run with the Linux matrix, because the model file
   differs in both Mac runs.
6. The Metal screen supports no comparative claim. It records one host and one
   run, and the Pi agent did not run in it.
7. It does not cover `satyrn-agent`. Pi is the only agent that ran.
