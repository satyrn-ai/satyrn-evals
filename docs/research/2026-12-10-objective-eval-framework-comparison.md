# Objective eval framework comparison

- Status: Proposed evaluation protocol
- Date: 2026-12-10
- Related: [#8](https://github.com/satyrn-ai/satyrn-evals/issues/8) and [#15](https://github.com/satyrn-ai/satyrn-evals/pull/15)
- Decision: None

## Purpose

This document defines a candidate-neutral method for comparing Harbor, Pydantic Evals, and custom code as implementation engines beneath a Satyrn-owned public eval system. It treats the Pydantic Evals proposal in PR 15 as one candidate input.

The Purpose requirements in PR 15 are agreed inputs. Contributions from real sessions on real code bases and local operation without containers are first-class requirements. They are not optional scoring preferences.

Satyrn owns the public eval contract, including its contributor workflow, vocabulary, schemas, and records. The comparison does not reopen that ownership decision. It determines which implementation engine can satisfy the agreed requirements with the least Satyrn-owned machinery.

Owning the public system does not require owning the orchestration engine. Pydantic Evals can be a replaceable internal implementation. Harbor can also be an implementation engine, but it is not a substitute for the required Satyrn contributor workflow.

The working hypotheses have three parts. Harbor can remove coding-agent infrastructure behind the public contract. Pydantic Evals can remove orchestration behind the same contract. A custom engine can be simpler after the public adapters receive equal measurement.

This protocol does not claim that any engine satisfies the collection-to-eval requirement. Real-user issues, workflows, and traces are not available in the current evidence.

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

A blank framework feature does not prove that the desired result is impossible. An extension point does not prove that the desired result works. An extension point alone cannot pass a Purpose requirement gate.

## Current evidence

The walkthrough spike operated Harbor 0.28.0, Pydantic Evals 2.80.0, and the custom baseline on one calculator task. It used Pi 1.6.1 and `openrouter/qwen/qwen3.8-27b`. The sanitized records are in `spikes/2026-12-09-framework-walkthrough/evidence/`.

PR 15 inspected Pydantic Evals at commit `971331e62e91fa75b4111652b5042691df94ca00`. Its macOS stub spike established async cancellation, process-group cleanup, lifecycle teardown, evaluator assertions, and report serialization. It did not operate a real coding agent.

The Harbor assessment also uses source inspection of the installed 0.28.0 package. The inspected interfaces include `BaseEnvironment`, `BaseVerifier`, `JobConfig`, `TrialConfig`, `TrialResult`, the `oracle` agent, and the Harbor CLI.

The current evidence is asymmetric. The protocol corrects that asymmetry through common tasks and measurements. It does not hide the difference in the existing evidence.

## Agreed Purpose requirements

The Purpose requirements define the public system. Every implementation engine must satisfy them.

| Requirement | Agreed design implication | Evidence required |
| --- | --- | --- |
| Contributions from real sessions on real code bases | A contributor can turn a session into a reviewed, versioned task with little manual rework. | Session import, redaction, provenance, repeatable replay, and contribution review. |
| Specific pathologies and remedies supported by evidence | Every trial has a trajectory. Each comparison has a baseline and one changed behavior. | Native trajectory, baseline identity, one-change record, and preregistered decision rule. |
| Harness changes on a fixed small model | The public record preserves the full agent configuration and repetitions. | Immutable configuration manifest, loaded-file digests, and repeated trials. |
| Local operation without containers | The agent and grader operate directly on macOS or Linux in the selected host-native sandbox. | Real Pi and grader trials on macOS and Linux, plus the required Metal or CUDA evidence. |
| Tool-calling training data for Satyrn models | Trajectories remain available for a later training-data design. | No current design or adoption claim. |

Harbor task directories and registries alone do not satisfy real-session contribution. `BaseEnvironment` alone does not satisfy container-free operation. The Pydantic async stub alone does not satisfy either requirement. The custom baseline also needs explicit evidence.

The public contract and its Purpose gates remain constant across every arm.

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

## Satyrn-owned public contract and engine boundary

The confirmed hybrid proposal gives Satyrn ownership of the public system while allowing different implementation engines:

```text
Satyrn CLI
Suite and task definitions
Baseline, arm, pathology, remedy, and preset metadata
Grader qualification rules
Versioned trial and job records
                  │
                  ▼
        Internal evaluation engine adapter
                  │
        ┌─────────┼──────────┐
        ▼         ▼          ▼
     Harbor   Pydantic    Custom engine
```

Pydantic Evals can supply repetitions, concurrency, async cancellation, lifecycle hooks, evaluator results, and report serialization. It does not own the public task schema, experiment metadata, CLI, trajectory format, or versioned run record.

“Underneath” means encapsulation, not concealment. Maintainers must have an explicit dependency, adapter module, and architecture record. Contributors must not need Pydantic knowledge to author a suite or interpret a result.

Use Harbor-derived terms only where their semantics match. `Task`, `Trial`, `Job`, `Trajectory`, and `Verifier` are candidates. Keep Satyrn-owned names for baselines, arms, pathologies, remedies, presets, expected checks, grader qualification, and stopped status.

Call this vocabulary Harbor-derived, not Harbor-compatible. Compatibility needs behavioral evidence.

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

The hybrid proposal changes the level of the question. The Satyrn port is the agreed public base. Pydantic Evals is a candidate implementation engine, not the presumed public base. Harbor is also a candidate implementation engine.

Neither engine has established the agreed collection-to-eval workflow. The custom engine remains necessary because it shows how much machinery Harbor or Pydantic Evals removes behind the same public contract.

### 2. Does the adapter boundary fit Pi and substitute agents?

Pi fits the subprocess-first contract in the walkthrough spike. Agent substitution is not established for any engine:

```text
instruction + workspace + declared environment
  → agent process
  → exit status + workspace + native trace
```

Pi is the only model-driven coding agent for this framework comparison. `satyrn-agent` is available at `../satyrn-agent`, but it is not production ready. It is outside the scope of this comparison. Its CLI compatibility remains future adapter work and must not affect candidate scores.

A deterministic substitute CLI agent is a required mechanical fixture. It uses no model, so model readiness cannot affect the result. Each engine must give it the same instruction and workspace contract. It must return an exit status and a native trace. A correct task solution is not necessary.

The substitution trial must leave the public task, hidden grader, Fence profile, and public schemas unchanged. Record the changed files, adapter work, lifecycle behavior, and trace conversion for each engine. In-process operation and OpenTelemetry conversion remain optional later work.

### 3. Is the stub spike enough for timeout and record design?

No. A real Pi child is the next required spike for every engine. The spike must cover descendant cleanup, external cancellation, grader deadlines, concurrent trials, partial records, macOS, and Linux.

### 4. Does a trajectory check affect the task grade?

Keep a separate verdict by default. Hidden tests determine functional task success. The trajectory check supplies evidence about the pathology and remedy.

Harbor can store separate numeric keys such as `reward` and `trajectory.no_unapproved_writes`. Pydantic Evals can use separate assertions. A missing trajectory or a check that did not start is an explicit check error. It is not an implicit functional failure.

## Evaluation arms

Freeze the exact Harbor, Pydantic Evals, Pi, substitute-agent fixture, and task revisions before the comparison. If the Pydantic arm requires commit `971331e62e91fa75b4111652b5042691df94ca00`, use that exact commit in every Pydantic trial.

Every arm uses the same Satyrn public suite definition, agent configuration, and public trial record. Engine-specific formats remain behind the internal adapter.

The arms are:

| Arm | Public interface | Implementation engine |
| --- | --- | --- |
| Harbor engine | Satyrn-owned public contract | Native Harbor tasks, jobs, agents, verifiers, and records behind an adapter |
| Pydantic engine | The same Satyrn-owned public contract | Pydantic Evals behind an async subprocess and lifecycle adapter |
| Custom engine | The same Satyrn-owned public contract | Custom Python and asyncio orchestration |

The direct Harbor and Pydantic Evals walkthroughs remain implementation evidence. They are not alternative contributor-facing product designs.

Hold the fixture, instruction, Pi version, model, sampling settings, hidden grader, expected IDs, and resource limits constant. Use a narrow spike adapter rather than a production plugin system.

Do not compare different sandbox boundaries. Put the same Fence profile under all three arms for the host-native requirement.

## Common vertical slice

Use these cases in each arm:

1. The calculator task in `spikes/2026-12-09-framework-walkthrough/`.
2. The AgentClinic Easy phase 1 task in `learn/code/suites/easy/` at mellum-worker commit `f6e5f48a706b8e98e74d82e526c1934f022e169a`. Join `mission.md`, `roadmap.md`, and `tech-stack.md` in order. Grade all four expected IDs in `expected.json`. Qualify the grader with the included known-good and known-broken fixtures.
3. One targeted task with a separate trajectory check.
4. One externally supplied recorded session converted into a task.

Use Pi for every model-driven AgentClinic walkthrough trial because that is the agent used by mellum-worker. Do not include `satyrn-agent` in this comparison.

Operate one more AgentClinic trial per engine with the same deterministic substitute CLI agent on Linux. This fixture measures agent substitution without a second model or a production agent dependency. Its task grade does not affect the mechanical result.

The recorded session is a mechanical proxy for collection-to-eval. It does not establish consent, redaction, provenance review, or contributor experience for real users.

Use three samples per candidate for the exploratory screen. Do not use those samples for a comparative model-performance claim. If adoption depends on completion rates, preregister the full-suite sample count and decision rule separately.

## Measurements

Record these measurements before the scoring review:

| Measurement | Purpose |
| --- | --- |
| Responsibilities remaining in Satyrn code | Measure infrastructure removed by the framework. |
| Files and adapter code changed for agent substitution | Measure agent coupling and replacement cost. |
| Public contract changes for agent substitution | Measure whether tasks and verifiers remain agent-independent. |
| Substitute-agent exit, cleanup, and trace behavior | Measure agent-independent session behavior. |
| Minutes to register the same external case | Measure collection-to-eval mechanics. |
| Manual edits required for conversion | Measure suitability for contributed sessions. |
| Minutes to diagnose a deliberately broken trial | Measure trace and record quality. |
| Expected IDs and missing IDs recovered | Measure grading fidelity. |
| Known-good and known-broken qualification | Measure grader validity. |
| Timeout and crash behavior | Measure lifecycle safety. |
| Partial record completeness | Measure operational diagnosis. |
| Dependency and host preparation requirements | Measure maintenance cost. |
| Engine imports outside the adapter | Measure engine leakage. |
| Engine types in public schemas and records | Measure violation of the public contract. |
| Public schema differences between engines | Measure whether contributors receive a stable system. |
| Work required to replace an engine | Measure adapter independence. |
| Semantic mismatches in Harbor-derived terms | Measure vocabulary accuracy. |

Do not use lines of code as the primary metric. It can support the ownership measurement, but it does not measure clarity or reliability.

## Required gates

Require every finalist to pass these gates:

- Real Pi timeout cleanup succeeds.
- The deterministic substitute CLI agent completes a mechanically valid AgentClinic trial through every engine without public-contract changes.
- Hidden expected IDs and missing IDs receive the correct result.
- Known-good and known-broken qualification succeeds.
- Separate verifier operation succeeds.
- Complete trial and trace records survive ordinary errors.
- The external-session conversion proxy produces a repeatable task.
- The required host-native sandbox and hardware path works.
- The same public suite and agent configuration work with every engine without contributor-visible schema changes.
- Engine-specific types are absent from the public task schema, experiment metadata, CLI, trajectory format, and versioned run record.
- Timeout, stopped status, expected checks, grader errors, repetitions, and trajectory references have equivalent public behavior across engines.

Record a failed gate as a failed gate. Do not replace it with a weighted score. A high score cannot compensate for a failed Purpose requirement or public-contract gate.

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
| Coding-agent session semantics | 15% |
| Coding-agent substitution | 10% |
| Collection-to-eval workflow | 20% |
| Grading and grader qualification | 15% |
| Trajectories and diagnosis | 15% |
| Host-native sandbox and hardware | 10% |
| Reproducibility and records | 10% |
| Maintenance cost | 5% |

Use two independent reviewers who did not author either proposal. Each reviewer
scores every criterion from the retained evidence. Record both scores and the
evidence for each difference.

For each criterion, calculate the mean of the two reviewer scores. Calculate
the candidate's total as `sum(weight × mean criterion score)`. Express each
weight as a fraction. The possible total range is 0 to 3.

Select a mechanical winner only when it passes every gate and leads the next
candidate by at least 0.25 points. If no candidate passes every gate, if the
margin is smaller than 0.25, or if the top totals tie, record `no-choice`. Do
not add a tie-break rule after the trials. Reviewer score differences remain
visible in the research record and do not change the formula.

A mechanical winner advances to the real-user adoption gate. It is not the
final decision authorized by issue 8. If the real-user adoption gate fails,
record `no-choice` for adoption. Do not change the gates, scale, weights,
aggregation, or margin after the trial results are known.

## Evidence retention

Include the framework revision, agent revision, model, task revision, sandbox
revision, command, timing, result, native trace, verifier output, and artifact
hashes in each trial record.

Retain raw artifacts outside Git when they contain sensitive content or bulky session data. Include sanitized result records and hashes in the research PR. Record the retention location and retention period.

Real-user collection is an agreed requirement and a final adoption gate. A mechanical proxy can support engine selection, but it cannot establish adoption for real contributors. Real-user adoption needs consent, redaction, provenance, and contribution-review evidence.

## References

- [Eval framework walkthrough](2026-12-09-eval-framework-walkthrough.md)
- [Harbor documentation](https://docs.harborframework.com/)
- [Harbor custom sandboxes](https://docs.harborframework.com/sandboxes/custom-sandboxes)
- [Harbor separate verifier](https://docs.harborframework.com/tasks/separate-verifier)
- [Pydantic Evals documentation](https://ai.pydantic.dev/evals/)
- [PR 15 candidate proposal](https://github.com/satyrn-ai/satyrn-evals/pull/15)
