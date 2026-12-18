# Nono sandbox qualification

- Status: preregistered
- Date: 2026-12-11

This record comes from the comparison branch `m3-eval-framework` at `d52be7d`.
The links and statements below are as that branch wrote them. This branch does
not hold the spike files that the record names.

## Purpose

This spike measures whether `nono-py` can replace Fence in the three-engine
sandbox with less host preparation. The Linux result decides whether Nono
proceeds to macOS qualification. This spike does not select an eval framework.
It does not select the final sandbox before the Metal result is available.

## Inputs

- One Linux x86_64 host with an RTX 3090.
- Python 3.14 and `nono-py==0.16.0` from PyPI.
- The same public task and grader fixtures used by the Fence qualification.
- `../models/Qwen3.8-27B-Q4_K_M.gguf` and the pinned llama.cpp runtime.
- The existing Fence behavior definitions as the reference arm.

The Nono arm uses the Python SDK without the Nono CLI. A source build is not a
valid substitute for a prebuilt wheel on this host. Docker is not part of either
arm.

## Run count

Operate each installation and behavior check once. Operate the parallel-trial
check with two trials. Send two identical deterministic requests during one
Qwen inference check. Do a check again only to diagnose an error. Record the
second result and its cause. Do not replace a failed result with a later pass.

## Measurements

Record these results for the Nono arm:

| Area | Required observation |
| --- | --- |
| Installation | A prebuilt wheel installs with one Python dependency declaration. No Nono binary is necessary for the required operations. |
| Platform support | The SDK reports support for Landlock on the Linux host. |
| Ambient credentials | The agent child does not inherit an ambient credential. |
| Cancellation | External cancellation stops the child and its descendants. |
| External network | The agent cannot connect to an external destination. |
| Hidden grader | The agent cannot read the hidden grader. |
| Loopback | The agent can connect to the local inference endpoint. |
| Outside paths | The agent cannot read or write outside its declared paths. |
| Parallel trials | Two trials cannot read or write each other's private paths. |
| Timeout | A timeout stops the trial and returns the declared timeout status. |
| Artifact transfer | The transfer rejects a symbolic link. |
| Verifier network | The verifier cannot connect to an external destination. |
| Cleanup | No trial or inference process remains after the suite. |
| CUDA inference | The pinned runtime loads the model with CUDA offload inside Nono. Two identical requests return the expected deterministic response. |
| Resource limits | Record whether the SDK resource-limit helper needs the Nono CLI. This is installation evidence, not a required spike gate. |

The artifact-transfer implementation can remain Satyrn-owned. Nono must not
weaken that boundary. Model task success is not a measurement.

## Decision rule

Nono passes the Linux gate only when every required row passes and the required
operations need no separate Nono binary. If a required row fails, retain Fence
as the Linux candidate and record the failed row. Do not change the measurements
or this rule to obtain a preferred result.

If Linux passes, give the same behavior matrix and Metal inference procedure to
the macOS contributor. Nono becomes the preferred cross-platform candidate only
when the macOS gate also passes. Keep the Fence branch until that decision.

## Evidence

Store package revisions, host facts, result states, short observations, and
SHA-256 hashes in sanitized JSON. Keep raw logs and trial files in temporary
storage. Remove them after the sanitized record is complete. Do not store model
weights, credentials, hidden grader contents, or raw agent sessions in the
repository.

## Linux findings

Nono passed the Linux gate. The three-engine sandbox now runs every engine with
Nono, and the AgentClinic matrix shows eighteen mechanically valid trials.

Four faults appeared only under Nono. Each one is a strict-allowlist
consequence: Fence permits a read unless a rule denies it, and Nono denies a
path unless a grant names it.

1. **The agent runtime aborted at start.** The Bun runtime that carries Pi reads
   `/dev`, `/proc`, `/sys`, and `/run` before it runs any user code. Without
   those grants it aborted within a millisecond, and the trial recorded a zero
   score with no exception. The base grants now include them. A profile test
   previously forbade `/proc`; it now records the reason for the exception and
   keeps the data guards for the model, the verifier, and device nodes.
2. **The sandbox replaced the environment.** Nono builds its own search path,
   so `uv` and `git` disappeared even though the profile granted the toolchains.
   The policy now carries the search path itself.
3. **The verifier could not read the code under test.** The grader imports the
   application from the working directory. The engine adapters copy that
   directory inside the verifier root, so one grant covered it; the Harbor
   adapter keeps it beside the tests root. The verifier profile now grants the
   workspace read access, and a test guards that rule for both providers.
4. **A denied path sends the agent exploring.** Probe attempts to list the trial
   directory, the repository root, and `/` return `Permission denied`. Before
   the instruction named that limit, no Harbor and Nono trial passed a check.
   After it did, two of three passed.

## Isolation is equal, reaction differs

Both providers refuse a path outside the declared roots. The agent receives the
same `ls: cannot open directory ...` message from each one, and no trial tried
to write outside the workspace; every write inside the project directory
succeeded.

What differed is how much the agent probed. Before the instruction named the
sandbox limit, the Nono trials held fourteen refused reads and the Fence trials
two. After the instruction did, the Fence trials held four and the Nono trials
none.

Do not describe Fence as more permissive. Add no read grant to Fence without a
measurement that shows the read succeeds.
