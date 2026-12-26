# Inference preflight qualification

- Status: implemented
- Date: 2026-12-26
- Issue: [satyrn-evals#77](https://github.com/satyrn-ai/satyrn-evals/issues/77)
- Related: [harness design](2026-12-13-eval-harness-design.md),
  [PrismML inference support](2026-12-25-prism-inference-support-design.md),
  [ADR 0009](../adr/0009-accept-the-prismml-llama-cpp-server.md), and the
  [operator guide](../run-evals.md).

## Purpose

An unsupported model format can pass host profile validation and then fail
when a trial starts the inference server. In the LP.3 upstream baseline, all
six trials waited about 300 seconds for readiness after the server process had
already exited.

The harness adds a lightweight model-load qualification command and makes the
readiness loop detect an early server exit.

## Command

Add `satyrn-evals check-inference`:

```bash
uv run --frozen satyrn-evals check-inference \
  --host-profile <host-profile.json> \
  --model-profile <model-profile.json>
```

The command:

1. Loads and validates the host and model profiles, including the weights
   digest.
2. Runs provider preflight and writes an inference phase profile.
3. Starts the selected server with the selected weights in the inference
   sandbox.
4. Waits for the health endpoint and the expected accelerator offload
   evidence.
5. Stops the server and prints `{"model": "<id>", "passed": true}`.

A failed load prints the runtime diagnostic on stderr and exits 1. The command
does not start an agent, copy a case workspace, or grade a case. `qualify`
stays model-free and does not change.

## Readiness behavior

`LocalModelServer.start` starts one wait task for the server process. The
readiness loop checks whether that task has completed before it retries the
health endpoint. If the process exits before the server is ready, startup
fails immediately and includes the exit code and the last runtime errors.

A genuine slow load still waits until the readiness timeout.

## Tests

The tests cover:

- an immediate server exit with a long readiness timeout, which must fail
  quickly and report the runtime error;
- a successful `check-inference` command result and server cleanup;
- an unsupported model failure that returns exit code 1 and names the runtime
  diagnostic;
- the existing model-free `qualify` behavior.

The command uses the same pinned inference server and host profile rules as
`run`. It changes no model pin, server pin, or ADR 0009 decision.
