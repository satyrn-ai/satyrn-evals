# Nono sandbox qualification

- Status: preregistered
- Date: 2026-12-11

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
