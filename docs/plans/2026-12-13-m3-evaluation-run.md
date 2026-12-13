# M3 evaluation run plan

- Status: active
- Date: 2026-12-13

## Purpose

This plan states how to finish the M3 evaluation. It uses evidence that already
exists and adds only the evidence that does not.

The selection criteria are preregistered in the
[decision plan](2026-12-12-m3-eval-framework-decision.md). This plan does not
change them.

## What already exists

Eighteen trials ran on the Linux host under one instruction: three engines, two
providers, three repeats per cell. Every trial holds these files:

| File | Purpose | Count |
| --- | --- | --- |
| `result.json` | the public trial record | 18 |
| agent trajectory | turns, tool calls, tokens, compactions | 18 |
| inference log | tokens per second, prompt size | 18 |
| grader output | the four check identifiers | 18 |

All eighteen trials are mechanically valid. Sixteen pass every check. The two
that do not wrote the route without a type annotation.

Do not repeat these trials. A repeat produces the same evidence and spends GPU
time.

## Step 1: extract the run metrics

No GPU and no new trial. Read the eighteen trial directories and produce the
run capture metrics.

| Metric | Source | Rule |
| --- | --- | --- |
| Turns | `turn_end` events | count |
| Failed tool calls | `tool_execution_end` with `isError` | count |
| Tokens in, out, total | `usage` per assistant message | sum |
| Tokens per second | inference log `eval time` and `prompt eval time` | median per trial |
| Budget use | prompt tokens per request against the 32,000 window | peak |
| Compactions | `compaction_start` and `compaction_end` | count |

Rules:

1. Report a value that the source does not hold as `missing`. Never report it
   as `0`. Zero is a measured value.
2. Record compactions as `0, unexercised`. No trial crossed the threshold, so
   the count proves nothing about the parser.
3. Keep the extractor in the spike directory. It reads a trial directory and
   prints one JSON object.

Acceptance: the extractor reproduces the fixture values in
`TODO-ace4f1c1` and the six harbor trials and twelve engine trials each produce
a complete row.

## Step 2: the macOS cells

A contributor with an Apple Silicon host runs six trials: three engines with
Nono. The steps and failure signatures are in
[`MACOS.md`](../../spikes/2026-12-10-agentclinic-three-engine/MACOS.md).

The Fence cells on macOS stay empty. Fence fails the external network row on
macOS and cannot reach the Metal device. Record the cells as unqualified with
the failed row named. Do not substitute Linux evidence.

Preflight: one behavior check and one hardware check for Nono. A failed
preflight stops the step. The preflight output is evidence.

## Step 3: the session-to-eval probe

This is the only scored criterion where the engines are not tied.

Input: one recorded Pi session from this project, redacted. Use the same session
for all three engines.

For each engine, record:

1. The minutes from the stored session to a case that runs.
2. The files touched outside the engine adapter.
3. Whether the grader can be a hidden test or must be a Python function.
4. Whether redaction is a step inside the engine or a script we own.
5. Whether the case reproduces the four check identifiers.

Label the result as a stand-in. A real user-reported issue does not exist yet.

## Step 4: the decision

Write an ADR. Apply the gates first, then the four scored criteria with run
capture added.

The ADR states:

1. Each gate and its evidence.
2. Each score and its evidence file.
3. The provider decision, with the macOS evidence named.
4. The condition that would reverse the decision.

## Validity and retry rules

1. A trial counts only when `mechanical_status` is `valid`.
2. Retry only a fault in `preflight`, `engine`, `hardware`, or `cleanup`, and
   at most twice. Record every attempt and the cause.
3. Never retry a failed check, a wrong file, or an agent timeout. Those are
   results.
4. Do not replace a failed trial with a later pass.
5. Run one trial at a time on the Linux host. The model and its context cache
   exceed the free memory when two trials overlap.

## Fixed inputs

Record these in the run manifest before step 2, and commit it:

- The model file digest and the llama.cpp revision.
- The Pi version, and the version of each engine and provider package.
- The suite hash and the instruction hash.
- The host profile digest and each phase profile digest.
- The sampling settings.

A value that differs from the pin is recorded as a deviation, not corrected
silently.

## Evidence handling

1. Commit the sanitized record, the metrics row, the manifests, and the
   preflight output.
2. Keep raw trial directories out of the repository. Remove them after the
   metrics row is complete.
3. Do not store model weights, credentials, hidden grader contents, or
   unredacted sessions.

## Exclusions

1. No Linux matrix rerun. The evidence exists.
2. No compaction test. It measures Pi, not the engine.
3. No engine ranking from check results. They measure the model.
4. No new task. One task is enough for a mechanical claim.

## Open blockers

| Item | Owner | Effect |
| --- | --- | --- |
| macOS host access | contributor | six Nono trials cannot run |
| Fence macOS network fault | upstream | four Fence macOS cells stay empty |
| Fence Metal device client | upstream issue 210 | Fence cannot infer on macOS |

## Order and cost

| Step | Time | Card |
| --- | --- | --- |
| 1. Metrics extraction | 2 hours | no |
| 2. macOS cells | 1 hour on the contributor host | no |
| 3. Probe, three engines | 3 hours | yes, for the agent trials |
| 4. Decision record | 1 hour | no |
