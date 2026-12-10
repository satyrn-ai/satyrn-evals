# Eval system proposal: the port design on Pydantic Evals

Date: 2026-12-09. Feeds: [#8](https://github.com/satyrn-ai/satyrn-evals/issues/8).
Status: proposal and exploratory screen. This note supports no comparative claim or product decision.

## Summary

We propose the eval design from the `satyrn-pi` port, with [Pydantic Evals][pe-concepts] as its base. Pydantic Evals supplies repetitions, concurrency, reports, baseline comparison, and the evaluator interface. We supply the eval suites, agent adapters, workspaces, and hidden graders. We also supply the records on disk.

A local spike supports the main technical part of this proposal. An async task received cancellation, killed its process group, reaped its child, and removed both descendants. Lifecycle cleanup followed the timeout. A custom pytest evaluator produced assertions, and `EvaluationReportAdapter` wrote `run.json`.

The spike also showed the main limit. A sync task continued after its timeout, and its child and grandchild survived. The Pi adapter must be async.

## Evidence and open claims

Read in source at pinned commits:

- mellum-worker at `0e4a9b68`: the harness, [Easy suite][mw-easy], and [eval guide][mw-eval-guide].
- satyrn-pi at `6b19ba5c`: the [brief][sp-brief], [glossary][sp-glossary], and [phase 5 eval CLI spec][sp-p50].
- satyrn-pi branches `p5.1/eval-resolution` through `p6.5/qualification`: the later suite and grading decisions.
- Pydantic Evals in pydantic-ai at `971331e6`: [`dataset.py`][pe-dataset], [`lifecycle.py`][pe-lifecycle], [`reporting/__init__.py`][pe-reporting], and `docs/evals/`.
- satyrn-agent at [`cca5958`][sa-current]: `pyproject.toml`, `README.md`, and imports in `src/` and `tests/`.

Observed in the spike on macOS with `pydantic-evals==2.79.1.dev6+971331e62e`:

- Async cancellation, process-group cleanup, lifecycle teardown, and failure records.
- Sync thread abandonment and surviving descendants.
- Two successful repetitions after one timeout with `repeat=3` and `max_concurrency=1`.
- Pytest assertions, including a missing expected ID, and report serialization.

Open claims and limits:

- Harbor was read only on its task overview and core concepts pages on 2026-12-09. Those pages were not pinned. A Harbor environment without a container was not tried.
- The current satyrn-agent checkout depends on Pydantic AI and imports its message types. It does not show a Pax dependency or import. In-process operation and OpenTelemetry span emission remain unproven.
- The Pi trace converter for OpenTelemetry spans does not exist.
- The statements about fixed agent benchmarks are general knowledge. This note reviews no named benchmark.
- The spike used stub tasks, not Pi, satyrn-agent, a model, or a network. It did not cover Windows or external cancellation of the whole evaluation.

## Purpose

| Reason for our own system | Demand on the design |
| --- | --- |
| Contributions from real sessions on real code bases | A task format that a contributor can author from a session, plus a review path |
| Specific pathologies and remedies supported by evidence | A trajectory for every trial, a baseline, and one change per comparison |
| Harness changes on a fixed small model | The full agent configuration for each job, repetitions, and preregistered decision rules |
| Local operation without containers | A plain workspace directory and a local model server |
| Tool-calling training data for Satyrn models ([#2][evals-2]) | A goal only. This note gives no design for it |

The research question is an ablation study, not a leaderboard. The model stays fixed. Each comparison measures one added behavior against a baseline.

## Concepts

The primary names come from the port [glossary][sp-glossary] and [vocabulary decision][sp-vocab]. The Pydantic Evals column names the proposed interface, not an exact equivalence. The Harbor column describes only the two reviewed pages.

| Term | Definition | Pydantic Evals | Harbor pages read |
| --- | --- | --- | --- |
| Agent under test | A harness, model, and configuration taken together | Task function | Agent |
| Agent adapter | Code that operates one harness for one trial and returns its workspace and trajectory | Task function body | Agent |
| Agent configuration | Everything loaded into the agent, in order, recorded in full | Experiment metadata | Not established |
| Baseline | The agent with nothing added. Other results are compared with it | Baseline report | Not established |
| Arm | One agent configuration in a comparison, with its job configuration | One experiment | Not established |
| Pathology | A failure shape seen in trajectories, with evidence | None | Not established |
| Targeted task | An ordinary task built to provoke one pathology, not a suite or difficulty step | `Case` with case evaluators | Not established |
| Trajectory check | An assertion on a recorded trajectory metric, reported apart from the test grade | A second `Evaluator` and its assertion | Not established |
| Remedy | One added Pi behavior for one pathology, in one file, with no suite answer | None | Not established |
| Preset | A named, ordered list of Pi remedies, filled only by measurement | None | Not established |
| Suite | The tasks and grading expectations | `Dataset` | Dataset |
| Task | One starting project, joined instruction, and grading expectations | `Case` | Task |
| Starting project | The files at the start of a trial, including project specs | Case inputs | Environment |
| Grader | Hidden tests that decide the result after the agent exits | `Evaluator` | Verifier |
| Expected checks | Test IDs that must all report as passed | Assertions | Not established |
| Grader qualification | Proof that a grader passes known-good and fails known-broken | None | Not established |
| Job | One eval command invocation, including resolution and trials | Experiment | Job |
| Trial | One agent attempt at one task, from workspace to verdict | One case result | Trial |
| Trajectory | The ordered conversation and actions of one trial | Span tree | Trajectory |
| Record | The files a job leaves: resolution, trials, and summary | `EvaluationReport` | Not established |
| Model requests | The number of requests the model received in a trial | A metric | Not established |
| Elapsed seconds | Wall-clock time for a trial or job, never summed across trials | `task_duration` for a trial | Not established |

The satyrn-evals glossary terms exploratory screen and preregistration apply unchanged. The eval system owns baselines, arms, and recorded configurations. Each harness owns the contents of its configuration.

## How an eval run operates

What happens when we do a run? Here is the sequence.

```sh
uvx satyrn-pi eval --suite easy
```

This is the proposed command form from the port, not a shipped command. `--worker <path>` and `--base-url <url>` are optional, and the base URL defaults to `http://127.0.0.1:8001/v1`.

The command calls `Dataset.evaluate()` in Pydantic Evals. pytest is not the entry point. The grader operates pytest at step 5, after the agent exits.

1. Resolve the agent, its version, the suite, and the model server. Print each value. Stop on a missing or ambiguous input, before a record exists.
2. Copy the starting project into a new workspace outside the repository.
3. Send the joined instruction through the agent adapter and wait for the agent.
4. Apply a deadline. Record a stopped trial apart from a failed trial.
5. After the agent exits, start the hidden grader from outside the workspace. Record every expected check and whether the checks started.
6. Write the trial record, then the job summary.
7. Do the trials again, aggregate the results, and compare an arm with its baseline.

## Walkthrough: the Easy suite

At the pin, the Easy suite has this layout:

```text
easy/
  base/
    .gitignore
    specs/mission.md
    specs/tech-stack.md
    specs/roadmap.md
    AGENTS.md
    pyproject.toml
    uv.lock
  prompts/01.md
  grader/
    __init__.py
    test_phase1_home.py
    _contract.py
    canary
  expected.json
  layout.json
  fixtures/known-good/
  fixtures/known-broken/
```

The roadmap has four phases. The one-line prompt asks for phase 1. The requirement lives in the project documents. An agent that does not read those documents can fail for that reason.

`expected.json` contains four test IDs. `layout.json` declares the allowed write paths. The canary shows later whether the agent touched the grader. Medium has four prompts and 18 expected IDs. Hard has 11 prompts and 34 expected IDs.

| Step | Proposed action | Pydantic Evals piece |
| --- | --- | --- |
| Load | Turn the suite directory into one case | `Dataset`, `Case` |
| Prepare | Copy `base/` into a fresh workspace | `CaseLifecycle.setup()` |
| Operate | Give the joined instruction to the agent adapter | Async task function |
| Bound | Cancel the task and kill the adapter process group | `task_timeout` plus adapter code |
| Count | Read Model requests from the trajectory | `increment_eval_metric()` in the adapter |
| Grade | Start the external pytest grader and map each expected ID to an assertion | Custom `Evaluator` |
| Record | Write the trial record and retain or remove the workspace | `CaseLifecycle.teardown()` |
| Repetitions | Operate the case n times and group the results | `repeat=n` |
| Compare | Show the arm report against the baseline report | `report.print(baseline=...)` |

Qualification needs no agent. Copy `base/`, overlay `fixtures/known-good`, and grade it. Do the same with `known-broken`. The first must pass and the second must fail. The spike did not qualify a grader.

## An eval for one pathology

Not every eval needs a full suite. A targeted task is an ordinary task. It provokes one pathology. It is not a suite and not a difficulty step.

A targeted comparison keeps one pathology and one remedy:

- The comparison has one baseline and one remedy.
- The decision rule is preregistered before the run.
- The trajectory check asserts on a recorded trajectory metric. It reports apart from the test grade.

Pydantic Evals holds the pieces. A `Case` holds the targeted task. A second `Evaluator` holds the trajectory check, and each evaluator returns its own assertion.

This note does not decide whether a trajectory check changes the task grade or keeps a separate verdict. Question 4 asks for that decision.

## Author a suite

A contributor can author a suite as plain files. This section covers manual authoring only. It does not turn a recorded session into a suite.

1. Create `base/` with the starting project, its mission, tech stack, roadmap, and test instructions.
2. Add ordered prompt files under `prompts/`. The loader joins their sorted contents with a blank line.
3. Put the hidden pytest grader under `grader/`, outside `base/`. The agent must not see it before grading.
4. List every required pytest node ID in `expected.json`. A missing ID fails the trial.
5. Declare the allowed write paths in `layout.json`. Treat this declaration as evidence, not confinement.
6. Add known-good and known-broken fixtures under `fixtures/`.
7. Qualify the grader before you use the suite for comparison. The known-good fixture must pass, and the known-broken fixture must fail.
8. Record each source, revision, license, and provenance decision with the suite. Review sensitive content before redistribution.

Session capture and prompt extraction remain open. The review path for contributed suites also remains open.

## Division of responsibility

| Need | Pydantic Evals | Our code |
| --- | --- | --- |
| Repetitions, grouping, averages | `repeat`, `case_groups()` | Nothing |
| Concurrency | `max_concurrency` | Nothing |
| Per-trial preparation and cleanup | `CaseLifecycle` | Workspace steps |
| Deadline | `task_timeout` cancels an async task | Process-group kill and stopped status |
| Grading interface | `Evaluator`, with assertions, scores, and labels kept apart | Pytest grader evaluator |
| Grader error apart from task error | `evaluator_failures` on each case | Rule for checks that never started |
| Cost measures | `task_duration`, custom metrics | Counting rules for Model requests |
| Comparison | Baseline report in `print()` and `render()` | Decision rule |
| Records on disk | `EvaluationReportAdapter` | File layout, resolution, and partial records |
| Stopped apart from failed | Both use `ReportCaseFailure` | Explicit stopped status in our record |

Two adapters need different evidence:

- Pi operates as a child process and writes a JSONL trace. Its adapter owns the process group. Built-in [trajectory evaluators][pe-agentic] read OpenTelemetry spans, so Pi needs a trace converter.
- satyrn-agent imports Pydantic AI message types in the current checkout. That fact does not prove in-process operation or usable spans. The adapter boundary and telemetry remain open questions.

A Pi adapter must be async. The source and spike both show that a sync task survives its deadline in an abandoned worker thread.

## Spike: timeout, cleanup, grading, and records

### Question and inputs

The question was whether Pydantic Evals can stop a child-process agent and do the cleanup after it. It also asked whether a trial can still be graded and recorded. The spike used four local stub datasets in `spike.py`, version 1. It used no external dataset, model, provider, seed, or network. Dataset redistribution and sensitive content were not applicable.

The harness was `pydantic-evals==2.79.1.dev6+971331e62e`, built from pydantic-ai commit `971331e62e91fa75b4111652b5042691df94ca00`. The grader was the local `grader_test.py` beside `spike.py`. The environment was macOS 27.2.1 on arm64, Python 3.14.2, and pytest 9.0.3.

The final screen made seven task calls across four scenarios. It had no baseline, comparison arm, metric decision rule, or model cost. The timeout was 0.7 seconds. Raw output stayed outside Git at `.superpowers/sdd/eval-system-proposal/artifacts/final/`. The spike code is in [`spikes/2026-12-09-pydantic-evals-lifecycle/`][spike-code].

### Commands

These commands created the environment and made the final screen. Dependency installation used offline mode. The `.pth` file reused dependencies already installed in the local pydantic-ai checkout.

```bash
cd $HOME/projects/satyrn/satyrn-evals
uv venv --offline --python 3.14 .superpowers/sdd/eval-system-proposal/venv
uv pip install --offline --no-deps \
  --python .superpowers/sdd/eval-system-proposal/venv/bin/python \
  $HOME/PycharmProjects/pydantic-ai/pydantic_ai_slim \
  $HOME/PycharmProjects/pydantic-ai/pydantic_evals \
  pytest==9.0.3
SITE=$(.superpowers/sdd/eval-system-proposal/venv/bin/python -c \
  'import sysconfig; print(sysconfig.get_paths()["purelib"])')
printf '%s\n' \
  "$HOME/PycharmProjects/pydantic-ai/.venv/lib/python3.14/site-packages" \
  > "$SITE/satyrn_spike_dependencies.pth"
uv pip install --offline --no-deps \
  --python .superpowers/sdd/eval-system-proposal/venv/bin/python \
  $HOME/PycharmProjects/pydantic-ai/pydantic_graph
PYTHONDONTWRITEBYTECODE=1 NO_COLOR=1 \
  .superpowers/sdd/eval-system-proposal/venv/bin/python \
  spikes/2026-12-09-pydantic-evals-lifecycle/spike.py all \
  --output-dir .superpowers/sdd/eval-system-proposal/artifacts/final \
  > .superpowers/sdd/eval-system-proposal/artifacts/final.stdout.json
```

### Observed results

| Question | Answer from the final screen |
| --- | --- |
| Did the async task receive cancellation? | Yes. It caught `asyncio.CancelledError`. |
| Did the task kill the group before its return? | Yes. A shielded cleanup sent `SIGKILL` and reaped the child with return code -9. Neither descendant appeared in `ps` afterward. |
| Did `teardown()` follow the timeout? | Yes. It received a `ReportCaseFailure` whose message was `TimeoutError: Task timed out after 0.7s`. Cleanup removed the workspace. |
| How did the timeout appear in the report? | Under `Case Failures`, with the same `TimeoutError` message. An ordinary task error appeared in the same table with `RuntimeError: ordinary failure`. |
| Can a stopped trial be told apart from a failed one? | Only by the error details in this spike. Both used `ReportCaseFailure`. Pydantic Evals supplied no separate stopped status. |
| What happened to the sync task? | The report arrived after about 0.7 seconds while the worker continued. Its child and grandchild were still present. Manual cleanup killed them, and the worker later finished. |
| Did one timeout damage other repetitions? | No. Run 1 was a timeout. Runs 2 and 3 returned `ok-2` and `ok-3`. The group contained two successes and one failure, and teardown occurred three times. |
| Did the custom grader produce assertions? | Yes. Two expected IDs passed. The intentionally missing ID produced a false assertion with reason `missing from pytest output`. |
| Did report serialization succeed? | Yes. `EvaluationReportAdapter` wrote `run.json`. A read-back contained one case, no task failure, and all three assertions. |

The async cleanup uses `anyio.CancelScope(shield=True)`. The shield let the task finish its cleanup before its return.

### What the spike does not show

- Windows process-group behavior, macOS versions other than 27.2.1, and Linux behavior.
- A real Pi child, its JSONL trace, or a child that creates another session or process group.
- External cancellation of `Dataset.evaluate`. The `None` teardown result for that case remains untried.
- satyrn-agent operation, OpenTelemetry conversion, and built-in trajectory evaluators.
- More than one concurrent trial, grader deadlines, kill errors, and evaluator errors.
- Grader qualification against known-good and known-broken fixtures.
- A partial record after the whole eval process dies.
- A full Easy, Medium, or Hard trial, baseline comparison, model requests, and model cost.
- A targeted task, a trajectory check, and the choice between a grade and a separate verdict.

## Alternatives

Harbor has a close task shape. Its [task overview][harbor-tasks] describes an instruction, an environment, a test script, and a verifier that produces a reward. The [core concepts page][harbor-concepts] was the only other Harbor source. The reviewed pages name `Dockerfile`, `docker-compose.yaml`, and `Apptainer.def` for environments. [Issue #3][evals-3] says that we do not want to move to containers. Harbor operation without a container remains untried, so this note makes no stronger claim.

The two reviewed Harbor pages did not establish baseline, arm, or recorded agent configuration concepts. Other Harbor material was not reviewed. These absences are not evidence that Harbor lacks those concepts everywhere.

Fixed agent benchmarks in the SWE-bench and Terminal-Bench style rank agents on a shared task set. That statement is general knowledge, not a review in this note. Our primary need is different: tasks from our users, two configurations of one agent, and one fixed small model.

No framework is the port approach. It is viable, and the [P5.4 plan][sp-p54] records a stopped status apart from failure. Its cost is local ownership of repetitions, aggregation, comparison, and reporting.

## Open gaps

- Collection to eval. Issue #8 requires an easy path from real user issues, workflows, and traces to repeatable evals. The port did not design that path. Plain task files, retained trajectories, and qualified graders help, but session capture, prompt extraction, and contribution review remain missing. Each candidate needs comparison on this requirement.
- Partial records. Pydantic Evals builds its report at the end. A readable record after a job dies remains our responsibility.
- Isolation beyond a fresh directory. [Issue #3][evals-3] names Fence as a possible middle ground, without an approved requirement.
- License and provenance for the mellum-worker suites. [Issue #9][evals-9] owns that review.
- The satyrn-agent adapter and its telemetry.

## Questions for review

1. Is Pydantic Evals the right base, measured against Harbor and no framework on the collection-to-eval requirement in #8?
2. Does the agent adapter boundary fit satyrn-agent as well as a Pi child process, given the unproven telemetry boundary?
3. Is this spike enough evidence for the timeout and record design, or is a real Pi child the next required spike?
4. Does a trajectory check contribute to the task grade, or does it keep a separate verdict as the [port grading record][sp-grading] suggests?

## Lessons from mellum-worker and the port

### What the source contains

One script, [`learn/code/harness.py`][mw-harness], has 1,389 lines at the pin. It loads suites, prepares workspaces, starts Pi, kills process trees on Unix and Windows, detects stalls, copies hidden graders, starts pytest, and sends corrective prompts. The repository also has flow and loop programs, a scoreboard, and 52 dated experiment directories under `evals/`.

The source practices that this proposal keeps are:

- Suites contain real projects with a mission, tech stack, and roadmap.
- Hidden pytest graders enter only after the agent exits.
- Every expected test ID must report `PASSED`. A missing ID is a failure.
- Grader qualification requires a pass on a known-good build and a failure on a known-broken build.
- Model requests count `provider_request` trace rows.
- Two or three sessions are a lead. A decision needs a preregistered run.

The trace summary has 13 fields. Its `requests` and `turns` fields contain the same expression at lines 996 and 997. Both count `provider_request` rows.

The [source inspection][sp-inspection] counted 2,245 tracked files under `runs/`. Of those files, 2,226 were inside a workspace `.venv`. These counts describe revision contents, not the value of the experiments.

### Interpretation and port decisions

The [satyrn-pi brief][sp-brief] calls the wider pattern "the trap". It describes prior attempts as engineering about orchestration. The brief explicitly calls this inherited judgment, not a new measurement. The statement that one large script became a burden is also an interpretation, not a measured result.

The source presets contained remedies. Source records include incremental screens at n=6, and those records remain leads rather than settled rates. The port chose empty initial presets on its new stack. Andre refused empty presets for the source repository. The brief and [remedy-credit note][sp-remedy] preserve that disagreement.

The port specifies `uvx satyrn-pi eval --suite <name>` in small [phase 5 slices][sp-p50]. It resolves and prints each input before a model request. It defines Model requests and Elapsed seconds with written counting rules. It starts each preset empty and requires evidence for each addition. It preserves suite fixtures and expectations, and gives a corrected grade a new name and version.

These are branch decisions and implementations, not a claim that the eval CLI is on satyrn-pi `main`.

### Targeted pathology checks

The [section on one pathology](#an-eval-for-one-pathology) defines a targeted task and its comparison. The two Harbor pages that we read give no group between a task and a dataset. This proposal does not adopt the source challenge format.

### Task boundaries are settled in the port

The [P6.0 design][sp-p60] and [P6.1 implementation][sp-p61] define one task per AgentClinic suite. The task instruction joins the sorted prompts with a blank line, and `promptMode` is `joined`. The branch `p6.5/qualification` contains these `suite.json` files for Easy, Medium, and Hard.

This removes the open question in the draft about multi-prompt task boundaries. This proposal keeps the port decision. A suite can contain other tasks, but each preserved AgentClinic suite is one task with joined prompts.

[pe-concepts]: https://github.com/pydantic/pydantic-ai/blob/971331e62e91fa75b4111652b5042691df94ca00/docs/evals/core-concepts.md
[pe-dataset]: https://github.com/pydantic/pydantic-ai/blob/971331e62e91fa75b4111652b5042691df94ca00/pydantic_evals/pydantic_evals/dataset.py
[pe-lifecycle]: https://github.com/pydantic/pydantic-ai/blob/971331e62e91fa75b4111652b5042691df94ca00/pydantic_evals/pydantic_evals/lifecycle.py
[pe-reporting]: https://github.com/pydantic/pydantic-ai/blob/971331e62e91fa75b4111652b5042691df94ca00/pydantic_evals/pydantic_evals/reporting/__init__.py
[pe-agentic]: https://github.com/pydantic/pydantic-ai/blob/971331e62e91fa75b4111652b5042691df94ca00/docs/evals/evaluators/agentic.md
[mw-harness]: https://github.com/andrevanzuydam/mellum-worker/blob/0e4a9b6859cbe447adbca537c5738f24a862d214/learn/code/harness.py
[mw-easy]: https://github.com/andrevanzuydam/mellum-worker/tree/0e4a9b6859cbe447adbca537c5738f24a862d214/learn/code/suites/easy
[mw-eval-guide]: https://github.com/andrevanzuydam/mellum-worker/blob/0e4a9b6859cbe447adbca537c5738f24a862d214/learn/getting-started/eval-suites.md
[sp-brief]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/BRIEF.md
[sp-glossary]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/glossary.md
[sp-p50]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/superpowers/specs/2026-11-24-p5.0-eval-cli-design.md
[sp-inspection]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/superpowers/research/2026-11-16-source-inspection.md
[sp-remedy]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/superpowers/research/2026-11-16-remedy-credit.md
[sp-vocab]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/superpowers/plans/2026-11-16-vocabulary.md
[sp-grading]: https://github.com/satyrn-ai/satyrn-pi/blob/6b19ba5c8bc10bff7fc5aea8e248d4fbf4213f46/docs/superpowers/research/2026-11-16-grading-compatibility.md
[sp-p54]: https://github.com/satyrn-ai/satyrn-pi/blob/0349de803ec5f94aff3b52cad9bfc5dbba734a2d/docs/superpowers/plans/2026-11-24-p5.4-deadline.md
[sp-p60]: https://github.com/satyrn-ai/satyrn-pi/blob/cc2a3fbedee176fdbb770a054d053df8a47527a0/docs/superpowers/specs/2026-11-26-p6.0-suites-and-grading-design.md
[sp-p61]: https://github.com/satyrn-ai/satyrn-pi/blob/cc2a3fbedee176fdbb770a054d053df8a47527a0/docs/superpowers/plans/2026-11-26-p6.1-suite-data.md
[sa-current]: https://github.com/satyrn-ai/satyrn-agent/commit/cca5958a6cd0af7a085ed14f0226191d6671531e
[harbor-tasks]: https://docs.harborframework.com/tasks/overview
[harbor-concepts]: https://docs.harborframework.com/core-concepts
[spike-code]: ../../spikes/2026-12-09-pydantic-evals-lifecycle/
[evals-2]: https://github.com/satyrn-ai/satyrn-evals/issues/2
[evals-3]: https://github.com/satyrn-ai/satyrn-evals/issues/3
[evals-9]: https://github.com/satyrn-ai/satyrn-evals/issues/9
