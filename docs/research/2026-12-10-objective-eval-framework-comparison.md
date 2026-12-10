# Objective eval framework comparison

- Status: Proposed evaluation protocol
- Date: 2026-12-10
- Related: [#8](https://github.com/satyrn-ai/satyrn-evals/issues/8) and [#15](https://github.com/satyrn-ai/satyrn-evals/pull/15)
- Decision: None

## Purpose

This document defines a candidate-neutral method for comparing Harbor, Pydantic Evals, and a no-framework baseline. It treats the Pydantic Evals proposal in PR 15 as one candidate input.

The working hypothesis has two parts. Harbor can remove more coding-agent infrastructure. Pydantic Evals can offer a smaller Python evaluation API. The comparison must test both parts before the project selects a base.

This protocol does not claim that either framework satisfies the collection-to-eval requirement. Real-user issues, workflows, and traces are not available in the current evidence.

## Evidence labels

Every comparison table must distinguish framework behavior from proposed Satyrn code.

| Label | Meaning |
| --- | --- |
| Built-in and observed | A retained trial demonstrated the behavior. |
| Built-in and inspected | Pinned source or documentation establishes the interface. |
| Extension point | Custom code can implement the behavior, but no implementation exists. |
| Task-owned | The suite or grader must implement the behavior. |
| Satyrn-owned | Experiment policy or domain metadata must implement it. |
| Unproven | The required behavior has no adequate evidence. |

A blank framework feature does not prove that the desired result is impossible. An extension point does not prove that the desired result works.

## Current evidence

The walkthrough spike operated Harbor 0.28.0, Pydantic Evals 2.80.0, and the custom baseline on one calculator task. It used Pi 1.6.1 and `openrouter/qwen/qwen3.8-27b`. The sanitized records are in `spikes/2026-12-09-framework-walkthrough/evidence/`.

PR 15 inspected Pydantic Evals at commit `971331e62e91fa75b4111652b5042691df94ca00`. Its macOS stub spike established async cancellation, process-group cleanup, lifecycle teardown, evaluator assertions, and report serialization. It did not operate a real coding agent.

The Harbor assessment also uses source inspection of the installed 0.28.0 package. The inspected interfaces include `BaseEnvironment`, `BaseVerifier`, `JobConfig`, `TrialConfig`, `TrialResult`, the `oracle` agent, and the Harbor CLI.

The current evidence is asymmetric. The protocol corrects that asymmetry through common tasks and measurements. It does not hide the difference in the existing evidence.

## Purpose assessment

Harbor is a candidate for the ablation-workload requirements. It does not satisfy the complete purpose in the current evidence.

| Requirement | Harbor assessment | Pydantic Evals assessment |
| --- | --- | --- |
| Contributions from real sessions on real code bases | Partial. Task directories, datasets, registries, artifacts, and trajectories help packaging and review. Session capture, redaction, extraction, and provenance remain open. | Partial. Cases and datasets can hold converted tasks. Session capture, workspace construction, redaction, extraction, and provenance remain open. |
| Specific pathologies and remedies supported by evidence | Good architectural fit. Harbor retains trajectories and supports repetitions and agent configurations. Baseline identity, one-change rules, and remedy credit remain Satyrn-owned. | Possible through custom cases, evaluators, metrics, and metadata. The Pi trajectory converter and experiment records remain open. |
| Harness changes on a fixed small model | Good architectural fit. Harbor records model and agent settings and supports repetitions. A complete snapshot of loaded Pi files remains Satyrn-owned. | Possible through custom experiment metadata and task functions. The adapter and full configuration record remain Satyrn-owned. |
| Local operation without containers | Unproven extension point. `BaseEnvironment` permits a host-native implementation. A Fence environment needs a real macOS and Linux prototype. | Unproven for the real workload. The async stub operated host subprocesses. A real Pi adapter and equivalent Fence integration remain necessary. |
| Tool-calling training data | Unproven. ATIF trajectories are possible source material. Conversion, filtering, licensing, and dataset design are absent. | Unproven. OpenTelemetry spans require a Pi converter. Conversion, filtering, licensing, and dataset design are absent. |

Harbor can answer the pathology and fixed-model requirements with Satyrn experiment tooling. Neither candidate has established session collection or training-data production.

## Corrected concept mapping

These entries replace the thirteen Harbor “Not established” responses in PR 15. The Pydantic column also distinguishes built-in features from proposed code.

| Term | Harbor | Pydantic Evals | Satyrn-owned remainder |
| --- | --- | --- | --- |
| Agent configuration | Built-in and observed. `JobConfig`, `TrialConfig`, `config.json`, agent kwargs, model name, and `agent_info` record settings. | Task-owned experiment metadata. The task function alone is not the configuration record. | Record immutable revisions and digests for each loaded Pi file, extension, skill, prompt, and local task. |
| Baseline | Representable as a named `AgentConfig` or separate job. No ablation-specific baseline abstraction was established. | Baseline report comparison exists. The experiment must designate the baseline. | Define the baseline, comparison, and decision rule. |
| Arm | Representable through `agents[]`, model settings, agent kwargs, and `JobConfig`. | Representable as a separate experiment and dataset evaluation. | Enforce one changed behavior per arm and record the reason. |
| Pathology | Satyrn domain concept. | No framework concept. | Define the pathology and link it to source trajectories and task metadata. |
| Targeted task | Direct fit. Use a `Task`, optionally in a dataset containing one task. No intermediate group is necessary. | Direct fit. Use a `Case` with case evaluators. | Add pathology metadata and the comparison policy. |
| Trajectory check | Extension point. ATIF trajectories, custom `BaseVerifier`, and RewardKit can produce separate named metrics. | Extension point. A second `Evaluator` can return a separate assertion if the adapter supplies a usable trajectory. | Define the metric, converter, missing-data behavior, and verdict rule. |
| Remedy | Satyrn domain concept. A versioned agent configuration can identify the remedy. | No framework concept. | Own the changed Pi file, revision, and pathology link. |
| Preset | Satyrn domain concept. | No framework concept. | Define named, ordered, versioned configuration manifests. |
| Expected checks | Task-owned verifier logic. A script can parse pytest IDs and write numeric metrics to `reward.json`. | Task-owned evaluator logic. A custom evaluator can map pytest IDs to assertions. | Implement the expected-ID parser and missing-ID rule. |
| Grader qualification | Partial built-in support. The `oracle` agent can execute `solution/solve.sh` for a known-good solution. | Task-owned procedure. The proposal uses known-good and known-broken fixture overlays. | Add known-broken fixtures and require the expected failure. |
| Record | Built-in and observed. Job and trial configuration, results, logs, artifacts, and trajectories have defined locations. | Built-in report serialization. `EvaluationReportAdapter` does not own the workspace, native trace, resolution, or partial record. | Define the Satyrn record schema and crash-consistency requirements. |
| Model requests | No established metric under the Satyrn definition. Token usage and cost metadata exist. | Custom metric. The adapter must count the requests. | Count `provider_request` rows or establish an equivalent trajectory rule. |
| Elapsed seconds | Built-in and observed. Job and trial results contain `started_at` and `finished_at`. Phase timing also exists. | Built-in `task_duration` for a trial. | Define reporting rules and prevent summing concurrent trial durations. |

A targeted task does not need a group between a Harbor task and a dataset. Its ordinary task boundary is sufficient.

## Division of responsibility

| Need | Harbor | Pydantic Evals | Satyrn-owned remainder |
| --- | --- | --- | --- |
| Repetitions, grouping, averages | `--n-samples` and aggregated job results | `repeat` and `case_groups()` | Experiment groups and decision rules |
| Concurrency | `--n-concurrent` and per-agent controls | `max_concurrency` | Local resource limits |
| Per-trial preparation and cleanup | Built-in environment lifecycle through `BaseEnvironment` | `CaseLifecycle` hooks | Workspace steps and custom Fence lifecycle where required |
| Deadline | Agent, setup, verifier, and environment timeouts. `AgentTimeoutError` and `VerifierTimeoutError` exist. | `task_timeout` cancels an async task | Process-group cleanup and real-agent deadline tests |
| Grading interface | Script verifier, separate verifier, custom `BaseVerifier`, and named numeric rewards | `Evaluator` with assertions, scores, and labels | Pytest expected-ID parser and missing-ID behavior |
| Grader error apart from task error | Separate agent and verifier results with recorded exception information | `evaluator_failures` on each case | Rules for checks that never started and arbitrary grader errors |
| Cost measures | Timing, token usage, cache tokens, output tokens, and cost metadata | `task_duration` and custom metrics | Model-request counting and metric definitions |
| Comparison | Agent configurations and aggregated results. No baseline-report workflow was established. | Baseline report in `print()` and `render()` | Baseline designation, arm comparison, and decision rule |
| Records on disk | Job and trial configuration, results, logs, artifacts, and trajectories | `EvaluationReportAdapter` for report serialization | File layout, resolution, native traces, and partial records |
| Stopped apart from failed | Distinct timeout exception types support a stopped status | The stub used `ReportCaseFailure` for timeout and ordinary failure | Public stopped status and framework-specific mappings |

This matrix does not select a winner. It shows which responsibilities need implementation and evidence in each arm.

## Answers to the PR 15 review questions

### 1. Is Pydantic Evals the right base?

Not established. Harbor currently removes more coding-agent infrastructure in the inspected evidence. Pydantic Evals offers a smaller Python evaluation API and rich evaluator results. Neither candidate has established the collection-to-eval workflow. The no-framework baseline remains necessary.

### 2. Does the adapter boundary fit satyrn-agent and Pi?

Not established for either framework. Use a subprocess-first contract for both agents:

```text
instruction + workspace + declared environment
  → agent process
  → exit status + workspace + native trace
```

Pi fits this contract in the walkthrough spike. `satyrn-agent` exposes a compatible CLI shape, but its native runtime and model files were unavailable. In-process operation and OpenTelemetry conversion are optional later work.

### 3. Is the stub spike enough for timeout and record design?

No. A real Pi child is the next required spike for both candidates. The spike must cover descendant cleanup, external cancellation, grader deadlines, concurrent trials, partial records, macOS, and Linux.

### 4. Does a trajectory check affect the task grade?

Keep a separate verdict by default. Hidden tests determine functional task success. The trajectory check supplies evidence about the pathology and remedy.

Harbor can store separate numeric keys such as `reward` and `trajectory.no_unapproved_writes`. Pydantic Evals can use separate assertions. A missing trajectory or a check that did not start is an explicit check error. It is not an implicit functional failure.

## Evaluation arms

Freeze the exact Harbor, Pydantic Evals, Pi, `satyrn-agent`, and task revisions before the comparison. If the Pydantic arm requires commit `971331e62e91fa75b4111652b5042691df94ca00`, use that exact commit in every Pydantic trial.

The arms are:

1. Harbor with the built-in Pi agent and the selected environment.
2. Pydantic Evals with an async subprocess adapter.
3. The no-framework baseline with the same subprocess and grading code.

Hold the fixture, instruction, Pi version, model, sampling settings, hidden grader, expected IDs, and resource limits constant.

Do not compare different sandbox boundaries. When the host-native requirement is under evaluation, put the same Fence profile under all three arms.

## Common vertical slice

Use these cases in each arm:

1. The calculator task in `spikes/2026-12-09-framework-walkthrough/`.
2. One existing Easy suite task with joined prompts.
3. One targeted task with a separate trajectory check.
4. One externally supplied recorded session converted into a task.

The recorded session is a mechanical proxy for collection-to-eval. It does not establish consent, redaction, provenance review, or contributor experience for real users.

Use three samples per candidate for the exploratory screen. Do not use those samples for a comparative model-performance claim. If adoption depends on completion rates, preregister the full-suite sample count and decision rule separately.

## Measurements

Record these measurements before the scoring review:

| Measurement | Purpose |
| --- | --- |
| Responsibilities remaining in Satyrn code | Measure infrastructure removed by the framework. |
| Minutes to register the same external case | Measure collection-to-eval mechanics. |
| Manual edits required for conversion | Measure suitability for contributed sessions. |
| Minutes to diagnose a deliberately broken trial | Measure trace and record quality. |
| Expected IDs and missing IDs recovered | Measure grading fidelity. |
| Known-good and known-broken qualification | Measure grader validity. |
| Timeout and crash behavior | Measure lifecycle safety. |
| Partial record completeness | Measure operational diagnosis. |
| Dependency and host preparation requirements | Measure maintenance cost. |

Do not use lines of code as the primary metric. It can support the ownership measurement, but it does not measure clarity or reliability.

## Required gates

Require every finalist to pass these gates:

- Real Pi timeout cleanup succeeds.
- Hidden expected IDs and missing IDs receive the correct result.
- Known-good and known-broken qualification succeeds.
- Separate verifier operation succeeds.
- Complete trial and trace records survive ordinary errors.
- The external-session conversion proxy produces a repeatable task.
- The required host-native sandbox and hardware path works.

Record a failed gate as a failed gate. Do not replace it with a weighted score.

## Scoring rule

Score each surviving candidate with this fixed scale:

| Score | Evidence |
| --- | --- |
| 0 | Absent or failed |
| 1 | Extension point only |
| 2 | Works with a demonstrated Satyrn adapter |
| 3 | Built-in and observed on the common vertical slice |

Use these weights:

| Criterion | Weight |
| --- | ---: |
| Coding-agent session semantics | 25% |
| Collection-to-eval workflow | 20% |
| Grading and grader qualification | 15% |
| Trajectories and diagnosis | 15% |
| Host-native sandbox and hardware | 10% |
| Reproducibility and records | 10% |
| Maintenance cost | 5% |

A reviewer who did not author either proposal must score the retained evidence. Record disagreements. Do not change the gates, scale, or weights after the trial results are known.

## Evidence retention

Each trial record must include the framework revision, agent revision, model, task revision, sandbox revision, command, timing, result, native trace, verifier output, and artifact hashes.

Retain raw artifacts outside Git when they contain sensitive content or bulky session data. Include sanitized result records and hashes in the research PR. Record the retention location and retention period.

Real-user collection remains an adoption gate after the mechanical comparison. It needs its own consent, redaction, provenance, and contribution-review evidence.

## References

- [Eval framework walkthrough](2026-12-09-eval-framework-walkthrough.md)
- [Harbor documentation](https://docs.harborframework.com/)
- [Harbor custom sandboxes](https://docs.harborframework.com/sandboxes/custom-sandboxes)
- [Harbor separate verifier](https://docs.harborframework.com/tasks/separate-verifier)
- [Pydantic Evals documentation](https://ai.pydantic.dev/evals/)
- [PR 15 candidate proposal](https://github.com/satyrn-ai/satyrn-evals/pull/15)
