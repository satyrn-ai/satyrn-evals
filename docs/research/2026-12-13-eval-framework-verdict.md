# Eval framework verdict

- Status: research verdict
- Date: 2026-12-13
- Closes: issue 8

## Question

Which eval framework should this project use to run coding-agent evaluations? The
framework must run any coding agent, use a sandbox, and make it easy to turn a
real issue, challenge, workflow, or trace into a repeatable eval.

## Method

1. The criteria were preregistered before any score existed: five hard gates,
   then scored criteria.
2. Three engines ran the same task, the same agent, and the same two sandboxes:
   eighteen Linux trials, three repeats per cell.
3. A trial counts only when the mechanical trial rule passes. The rule checks a
   completed agent, a completed grader, the expected check identifiers, a
   layout result, and no sandbox or cleanup error.
4. A second contributor ran the preflight on macOS with Metal. The six macOS
   trials did not run.

The comparison worktree and its evidence are archived in
[PR #18](https://github.com/satyrn-ai/satyrn-evals/pull/18). This document states
the result. It does not repeat the evidence tables.

## Result: the engines

| | Custom runner | Pydantic Evals | Harbor |
| --- | --- | --- | --- |
| Trials that are mechanically valid | 6 of 6 | 6 of 6 | 6 of 6 |
| Engine-specific code | 51 lines | 93 lines, a wrapper | 861 lines across three files |
| Faults repaired to reach a valid trial | 0 | 0 | 10 |
| Record path | written directly | written directly | converted from Harbor `result.json` |
| Run capture | trace and inference log | trace, inference log, span tree | trajectory and inference log |

Custom and Pydantic Evals produce identical behaviour because Pydantic Evals
wraps the same attempt code. The choice therefore rests on code the project
would own, not on trial results. Trial results measure the model.

## Result: the sandboxes

| Evidence | Fence | Nono |
| --- | --- | --- |
| Linux behavior, 12 rows | pass | pass |
| Linux CUDA inference, RTX 3090 | pass | pass |
| macOS behavior, 12 rows | fail, external network reachable | pass |
| macOS Metal inference | fail, no Metal device client | pass |

Fence permits an external connection from the agent sandbox on macOS, against a
profile that requests a deny default. That is a network policy defect. Nono uses
a strict allowlist and needs explicit grants; four such faults appeared and each
received a recorded grant or rule.

## Result: run capture

Measured from the eighteen stored trials, without a rerun:

| Metric | Range |
| --- | --- |
| Turns | 8 to 258 |
| Failed tool calls | 1 to 3 in a normal trial; 65 of 80 and 243 of 259 in two trials |
| Tokens | 39,541 to 5,049,322 |
| Output tokens per second | 35.9 to 41.7 |
| Budget peak | 0.089 of the 32,000 window in 17 trials; 0.315 in one |
| Compactions | 0 in every trial, recorded as unexercised |

The failed-call ratio separates a slow trial from a trial that fights the
sandbox policy. A high turn count alone does not.

## Verdict

Use Pydantic Evals as the engine and Nono as the sandbox. Keep the public trial
record as the authority and treat the engine report as derived. Fence stays
available on Linux.

The decision is recorded in
[ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md).

## What this verdict does not claim

1. It does not rank the engines on check results. Those measure the model.
2. It does not measure session-to-eval. No real user session exists from a
   small local model driving Satyrn's agent.
3. It does not prove the compaction capture path.
4. It does not cover macOS for any engine, or Fence on macOS at all.
5. It does not cover `satyrn-agent`. Pi is the only agent that ran.
