# Glossary

This file defines project-specific or potentially ambiguous terms used across
Satyrn Evals documentation.

## Case

One directory that holds the instruction, the workspace, the grader, the
baselines, and the provenance of one eval task. Each engine operates the same
directory, and only the loader changes.

Related: [case format](specs/2026-12-13-eval-case-format-design.md),
[fixture proof](#fixture-proof), and [public record](#public-record).

## Case id

The name of the [case](#case) directory, in lower case, digits, and hyphens. It
identifies the case in the [manifest](#manifest) and the
[public record](#public-record), and it does not change after publication.
Publication is the merge of the case to `main`. The approver can approve a
corrected id before publication.

Related: [case format](specs/2026-12-13-eval-case-format-design.md), which
states the naming rule.

## Engine adapter

Code that connects an eval engine to the shared Satyrn task and trial contract.
The adapter converts engine-native inputs and results. It does not put
engine-specific types in the public contract.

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
[case schema](../src/satyrn_evals/cases/case.schema.json).

## Manifest

The approved list of [case](#case) ids, content hashes, and approver names in
`cases/manifest.json`. A case that is not in the manifest does not run.

## PR review loop

A bounded set of fresh reviews and fixes on an open pull request. It records
every finding and its outcome in the pull request description.

## Preregistration

A written record of the arms, run count, measurements, and decision rule saved
before a decision-making eval run starts.

## Public record

The engine-independent JSON result for one eval trial, and the authority on the
result. It holds the [run capture metrics](#run-capture-metrics), and public
trial record is an older name for it.

Related: [case](#case) and the
[record schema](../src/satyrn_evals/runtime/record.schema.json).

## Run capture metrics

The measured run values that one [public record](#public-record) holds, such as
turns, tool calls, tokens, and token rate. A source that holds no value reports
`missing` and not `0`.

Related: [trace state](#trace-state).

## Trace state

The `metrics.trace` value of one [public record](#public-record). It is
`measured`, `missing`, or `corrupt`, and it tells an absent trace from an
unreadable one.
