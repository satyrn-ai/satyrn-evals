# satyrn-evals: how this repository is built

Read this before you change a case, a harness module or a record.

## What the package is for

`Satyrn Evals measures whether the Satyrn engine keeps a local model on track.` One
command line, two jobs: qualify a case without a model, or run its trials. The engine
is Pydantic Evals and the sandbox is Nono (ADR 0002), pinned in `SOURCE.json`.

## Layout

```
src/satyrn_evals/
  cli.py              the one command line
  cases/              what a contributor authors: case record, loader, registry, fixture proof
  runtime/            one trial: attempt, engine, grading, metrics, record, report, trajectory
  sandbox/            provider-neutral contract: agent, inference, host and model profiles
  nono/               the Nono provider: cgroup v2, Darwin Mach ports, launcher, worker
  SOURCE.json         pinned tool revisions and source hashes
docs/                 every record is a public page (ADR 0004)
runs/                 local run records, outside Git (ADR 0006)
```

## The case side: what you author

| Path | What it is |
|---|---|
| `cases/<id>/case.yaml` | The case record a contributor authors. Its shape is `cases/case.schema.json`. |
| `cases/<id>/instruction.md`, `workspace/`, `verifier.py` | Inputs, the workspace copy, and the verifier request |
| `cases/manifest.json` | `id`, `sha256`, `approved_by` for every approved case |
| `cases/model.py` | The case record and the hash of one case |
| `cases/registry.py` | **The only source** of the cases a command operates on |
| `cases/loader.py` | An approved case directory becomes a Pydantic Evals case |
| `cases/fixture.py` | Prove a case with its baselines in the sandbox, without a model |

A case is identified by id and pinned by hash. The manifest entry records who approved
it. That pairing is the contract: an unapproved or changed case does not qualify.

The command from `case.yaml` uses placeholders — `{python}` for the resolved host
executable and `{port}` for the reserved loopback port. Timeouts live in `AgentSpec`,
never as a wall-clock string, so they survive replay (ADR 0005).

## The runtime side: what one trial does

| Module | What it owns |
|---|---|
| `runtime/attempt.py` | Prepare, execute, grade and record one trial of a loaded case |
| `runtime/engine.py` | Run each approved case as one Pydantic Evals trial and return its record |
| `runtime/sandbox.py` | Own one agent trial, its local inference and its verifier sandbox (762 lines — the biggest module; read it before touching trial lifecycle) |
| `runtime/grade.py` | The rules that score a workspace against its expected checks |
| `runtime/record.py` | The public record of one trial and the one schema it owns |
| `runtime/record.schema.json`, `record.v4.schema.json` | The versioned public record contract |
| `runtime/metrics.py` | Turn one trial directory into run-capture metrics from the agent trace and inference log |
| `runtime/trajectory.py` | **The one reader** of the JSON Lines agent trace; parses it into typed events |
| `runtime/report.py` | Compare trial records into an arm matrix comparison report |
| `runtime/verifier.py` | Build the one verifier request that the fixture proof and a trial share |
| `runtime/json.py` | The one alias for untyped JSON, and the one function that reads it |

Single-owner rules are deliberate: one registry for cases, one reader of the trace, one
schema for the record, one verifier request. Adding a second path that does the same job
is the failure mode this codebase guards against.

## The sandbox side

`sandbox/` is provider-neutral; `nono/` implements it. Host and model profiles are
versioned documents — host profile schema version 3, model profiles schema version 1 —
read from the devenv toolchain fragment. Inference is served locally on a reserved
loopback port (`sandbox/loopback.py`) and validated before a trial uses it. Pi runs with
a per-trial provider that carries **no hosted credentials** (`sandbox/pi_config.py`).

`nono/cgroup.py` owns one command process tree in a per-command cgroup v2 directory;
`nono/darwin.py` does the same on Darwin with Mach ports and audit tokens. All sandboxed
trials disable skills, extensions and approvals (ADR 0005).

`sandbox/satyrn_agent_trace.py` is labelled a spike prototype: it adapts satyrn-agent
session events to the Pi trace contract. Do not build on it as if it were settled.

## Where the decisions live

Seven ADRs, indexed in `docs/adr/README.md`. The ones that bind ordinary work: 0001 open
weights only; 0002 engine, sandbox and record authority; 0004 every `docs/` record is a
public page with a navigation link; 0005 extension-free non-interactive trials with
timeouts in `AgentSpec`; 0006 raw evidence outside Git. 0003 is superseded by 0004 for
publication policy.
