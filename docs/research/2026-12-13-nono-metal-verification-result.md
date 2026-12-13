# Nono Metal verification result

- Status: stopped at the Harbor timeout
- Date: 2026-12-13

## Purpose

This note records run 2 of the [Nono Metal verification
plan](../plans/2026-12-13-nono-metal-verification.md). The plan asked one
question. Can Nono run the AgentClinic work on Apple Silicon Metal to the Linux
standard? The fixed rule returns No. The Metal path worked for Custom and
Pydantic Evals. Harbor timed out.

## Inputs

| Input | Value |
| --- | --- |
| Host | macOS 27.2.1, Apple M5 Max, 128 GiB, arm64 |
| Nono | `nono-py==0.16.0` |
| llama.cpp | `b9190+b64739ea393b3c9d07cc9907e0a611f707838051`, Metal |
| Pi | 1.6.1 |
| Node | 25.8.1 |
| Python | 3.14 |
| Model | local `Qwen3.8-27B-Q4_K_M.gguf` |

The model digest is
`e00082f779fa385cee8c68a3ec8833a75778cc87272240b942f74e0b8243e520`. The
pinned value is
`f5f1dd8920d417aac2718b0bda3403da274301efdd6760b4f0f4b864ff2ad57d`.
The host does not hold the pinned file. The plan amendment A1 records this
deviation. The result applies to the local file only.

Review finding R1-4 is deferred. The run used the current Nono profile. Plan
amendment A2 records this decision.

## Run 1: the node grant fault

Attempt 1, Custom repeat 1, failed with agent exit code `245`. Metal offload was
66 of 66 layers. The agent profile did not grant the `node` toolchain. Node
crashed in its process-title setter inside `CFBundleGetInfoDictionary`.

The fix adds the `node` toolchain to the agent profile when the host declares
it. Profile tests cover Fence and Nono. Attempt 1 is a failed attempt. It is not
a trial.

## Run 2: results

| Order | Engine | Result | Checks | Metal |
| --- | --- | --- | --- | --- |
| 1 | Custom | Valid | 4 of 4 passed | 66 of 66 layers |
| 2 | Pydantic Evals | Valid | 4 of 4 passed | 66 of 66 layers |
| 3 | Harbor | Invalid | 4 of 4 failed | 66 of 66 layers |

The run stopped at trial 3. The six later trials did not operate.

Custom took 107 seconds and had 10 turns. Pydantic Evals took 111 seconds and
had 12 turns.

## The Harbor timeout

The Harbor agent stopped with `AgentTimeoutError` after 600 seconds. The agent
exit code was `124`.

The inference log holds 115 model requests. The typical output rate was 15.8
tokens per second, with 67 output tokens per request. The agent was active. It
did not stall at startup.

The workspace holds a correct `app.py` route:

```python
@app.get("/")
def home(request: Request):
    return templates.TemplateResponse(
        request, "home.html", {"request": request}
    )
```

The four grader checks still failed with exit code `1`. The agent did not
finish the task inside the fixed time limit.

Cleanup completed. No inference server or descendant process remained. The
loopback port closed.

## What the result shows about Metal

Every trial loaded 66 of 66 layers on Metal. The device was `Apple M5 Max`.
There was no CPU fallback, no command-queue failure, and no Metal compiler
error.

Custom and Pydantic Evals completed with all four checks. Nono can operate the
llama.cpp Metal path for those two engines.

The Harbor failure is a time-limit fault, not a Metal fault. The agent produced
115 requests through Metal. The fixed 600 second limit stopped the trial.

## Decision

The fixed rule returns No. Condition 5 failed. The rule requires nine
mechanically valid trials. Harbor repeat 1 is invalid.

Do not change the rule after the run. Do not replace the failed trial.

## Limits

- One host, one chip, and one run per completed engine.
- The local model file is not the pinned file. The result does not compare
  directly with the Linux matrix.
- The Harbor agent trace is empty. The five agent metrics are partial. Record
  each missing value as missing.
- The network capture used per-process totals. It cannot show remote
  destinations. `HARBOR_TELEMETRY=0` was set. Third-party egress is not proven.
- R1-4 is deferred. The broad Nono runtime grants remain.

## Next steps

1. Decide the Harbor time limit. A new preregistered run can use a larger
   Harbor agent limit, or a smaller agent scope.
2. Keep the Metal evidence for Custom and Pydantic Evals.
3. Fix the run-capture and network-destination gaps before the next run.
4. Operate the remaining trials after the Harbor decision.

## Evidence

Raw evidence is outside the repository at
`$HOME/satyrn-evidence/2026-12-13-nono-metal`. The file
`run2-manifest.sha256` holds the hashes of the retained files.

Retained raw records:

- `run2-custom-r1/`.
- `run2-pydantic-r1/`.
- `run2-harbor-r1/`, including the native result, the exception, the inference
  log, and the adapter checks.
- `run1-custom-r1/`, the failed node-grant attempt.
- `macos-nono-behavior.json` and `macos-nono-hardware.json`.
