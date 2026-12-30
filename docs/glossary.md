# Glossary

This file defines project-specific or potentially ambiguous terms used across
Satyrn Evals documentation.

## Application sandbox

The Nono sandbox that runs the agent application behind its HTTP test
interface. It receives only the application workspace copy, a temporary
directory, the Python toolchain, and one loopback port. It receives no verifier
root and no hidden grader.

Related: [verifier isolation design](specs/2026-12-25-verifier-isolation-design.md) and [test interface](#test-interface).

## Arm

One exact configuration that the trials of a case are compared in: the model,
the model weights digest, the model profile digest, the host profile digest, and
the agent metadata. A report groups the trials of one case into arms.

Related: [public record](#public-record) and the
[arm comparison report](specs/2026-12-25-arm-comparison-report-design.md).

## Case

One directory that holds the instruction, the workspace, the grader, the
baselines, and the provenance of one eval task. Each engine operates the same
directory, and only the loader changes.

Related: [case format](specs/2026-12-13-eval-case-format-design.md),
[fixture proof](#fixture-proof), and [public record](#public-record).

## Case id

The name of the [case](#case) directory, in lower case, digits, and hyphens. It
identifies the case in the [manifest](#manifest) and the
[public record](#public-record), and a published id does not change.

Related: [case format](specs/2026-12-13-eval-case-format-design.md), which
states the naming rule.

## Contributors

People in `satyrn-evals`, `satyrn-agent`, and `satyrn-models` who build the
eval system and use its work to build their own project.

## Developers

Python users who do not do evals but want to see the results. They benefit
from the work of [Evaluators](#evaluators).

## Engine adapter

Code that connects an eval engine to the shared Satyrn task and trial contract.
The adapter converts engine-native inputs and results. It does not put
engine-specific types in the public contract.

## Evaluators

Python developers who build agent work such as skills with Pi, Pax, or Satyrn
Agent and who want to capture and measure their workflow reliably.

## Evidence index

A local JSON Lines file that lists each regular file below one raw evidence
root with relative path, byte size, and SHA-256 digest.
`satyrn-evals evidence-index` writes it. It is not the case
[manifest](#manifest) of the eval suite.

Related: [operator guide](run-evals.md#index-local-raw-evidence) and
[retained evidence](#retained-evidence).

## Exploratory screen

An informal eval run that explores an idea or direction. It needs a short
research note, needs no [preregistration](#preregistration), and cannot
support a comparative claim or product decision.

## Fixture proof

A model-free check that applies the known-good and known-broken baselines to a
copy of the workspace and operates the grader in the sandbox. It passes only
when every expected check passes on the known-good copy, and the known-broken
copy fails exactly one check.

Related: [case](#case), [public record](#public-record), and the
[case schema](https://github.com/satyrn-ai/satyrn-evals/blob/main/src/satyrn_evals/cases/case.schema.json).

## Host profile

The absolute paths and revisions for the host toolchain, sandbox provider, and
inference executable used for an eval. It does not select a model.

Related: [model profile](#model-profile).

## Inference preflight

The `check-inference` command. It starts the selected server and model in the
inference sandbox, waits for health and offload evidence, then stops them.
It proves model load before a trial batch.

Related: [host profile](#host-profile), [model profile](#model-profile), and
the [operator guide](run-evals.md#check-the-inference-server).

## Manifest

The approved list of [case](#case) ids, content hashes, and approver names in
`cases/manifest.json`. A case that is not in the manifest does not run.

## Model profile

The run input that fixes the model id, weights digest, context window, output
limit, sampling values, top-k value, and thinking level for a trial. It is
separate from a [case](#case) and a [host profile](#host-profile).

Related: [public record](#public-record).

## Outcome reason

An explicit cause in the [public record](#public-record) for an agent
timeout or a model stop: `timeout`, `parser_error`, or `request_limit`. The
value is `null` when none of these causes applies.

Related: [harness design](specs/2026-12-13-eval-harness-design.md#outcome-reasons-and-command-diagnostics)
and [public record](#public-record).

## Pathology

A failure shape in which the agent and the model get stuck, do the wrong
thing, or take too long.

## PR review loop

A bounded set of fresh reviews and fixes on an open pull request. It records
every finding and its outcome in the pull request description.

## Preregistration

A written record of the arms, run count, measurements, and decision rule saved
before a decision-making eval run starts.

## Prompt sequence

An ordered list of prompts that one trial runs in one agent session. A case
declares it with an `inputs.prompts` directory, and the trial keeps one trace
file for each prompt.

Related: [case](#case) and the
[prompt sequence policy](specs/2026-12-25-prompt-sequence-policy-design.md).

## Public record

The engine-independent JSON result for one eval trial, and the authority on the
result. It holds the [run capture metrics](#run-capture-metrics), and public
trial record is an older name for it.

Related: [case](#case) and the
[record schema](https://github.com/satyrn-ai/satyrn-evals/blob/main/src/satyrn_evals/runtime/record.schema.json).

## Retained evidence

The records, notes, and artifacts kept with an eval run so that another person
can inspect and trust the result.

## Run capture metrics

The measured run values that one [public record](#public-record) holds, such as
turns, tool calls, tokens, and token rate. A source that holds no value reports
`missing` and not `0`.

Related: [trace state](#trace-state).

## Completion follow-ups

The fixed capped reply prompts selected by
`satyrn-evals run --completion-followups` for Satyrn Agent. The rule sends
`Continue.` after an empty reply or refused finish and one skip-questions
prompt after a question. Pi keeps its fixed behavior.

## Test interface

The required `interface` record in a [case](#case). Its command starts the
application on the reserved loopback port. Hidden tests connect through
`SATYRN_APPLICATION_URL`.

Related: [verifier isolation design](specs/2026-12-25-verifier-isolation-design.md) and [application sandbox](#application-sandbox).

## User documentation

The public material in `docs/` that explains how to use Satyrn Evals. It is
not a spec, plan, research note, or ADR.

Related: [development process](sdd.md#user-documentation).

## Trace state

The `metrics.trace` value of one [public record](#public-record). It is
`measured`, `missing`, or `corrupt`, and it tells an absent trace from an
unreadable one.

## Agent input

A workspace-relative extension file or skill directory that a case declares in
its `inputs` block. The harness loads only declared inputs, and the case hash
covers them.

## Project extension

A Python file below the Satyrn Agent project directory that exports
`capabilities(project_dir)` and returns Pydantic AI capabilities. The harness
loads it only when an explicit `--extension` path names it.

## Tool allowlist

A fixed comma-separated set of Satyrn Agent tool names selected by
`satyrn-evals run --tool-allowlist NAMES`. The default keeps every tool that
the selected profile exposes, and Pi keeps its fixed four tools.

## Compaction window

The recent-context token count that Satyrn Agent automatic compaction retains,
selected by `satyrn-evals run --compaction-keep-recent-tokens N`. The default
keeps the ds4-py tail budget, and Pi keeps its fixed settings.

## Trial

One eval run that `satyrn-evals qualify` and `satyrn-evals run` operate on a
[case](#case) with a [host profile](#host-profile) and a
[model profile](#model-profile). A build measurement is not a trial and does
not show that a GPU operates.

Related: [run a trial](run-evals.md#run-a-trial) and
[trial-verified GPU](#trial-verified-gpu).

## Trial-verified GPU

A GPU model that the operator guide lists only after a completed real trial on
that model with the pinned build. The guide keeps this list separate from the
compiled CUDA targets.

Related: [operator guide](run-evals.md) and [trial](#trial).
