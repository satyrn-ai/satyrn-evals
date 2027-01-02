# Verifier isolation for trusted grading

- Status: proposed design
- Date: 2026-12-25
- Issue: [satyrn-evals#29](https://github.com/satyrn-ai/satyrn-evals/issues/29)
- Related: [eval harness design](2026-12-13-eval-harness-design.md),
  [case format design](2026-12-13-eval-case-format-design.md),
  [operator guide](../run-evals.md), and
  [same-UID `/proc` limit](https://github.com/satyrn-ai/satyrn-evals/issues/33).

## Purpose

The verifier process imports agent-controlled application code in the trusted
pytest process. That code can read the hidden grader tree and can stop pytest
with a passing exit code. As a result, a check outcome cannot judge model
quality.

This design runs the application and the hidden tests in separate sandboxes.
The application gets only its declared workspace and one defined HTTP test
interface. The hidden grader tree stays outside the read grants of the
application sandbox. A separate fix for the broad `/proc` read grants is issue
`#33`.

## Current state

`AttemptSandbox.run_grader()` copies the agent workspace and the hidden grader
below the verifier root. The verifier profile grants read access to the verifier
root, which includes the grader tree, and to the workspace. The verifier runs
pytest in one process. The case grader adds the workspace to `sys.path` and
imports the application. It also renders agent templates with Jinja2 in the same
process.

The fixture proof and a trial share the verifier tree and request builders in
`runtime/verifier.py`. Any isolation change must keep that shared path so a
proof cannot pass on a tree that a trial never builds.

## Goals

1. Run the agent application and the hidden tests in separate sandboxes.
2. Give the application sandbox only its declared workspace, a temporary
   directory, the Python toolchain, and one loopback HTTP port.
3. Keep the hidden grader tree outside the application read grants.
4. Run pytest in a trusted verifier sandbox that has no application import.
   Hidden tests use HTTP and read workspace files as data only. They do not
   execute agent templates.
5. Add hostile application regressions for hidden grader reads and early
   application exit.
6. Keep the shared proof and trial path and the exit-code taxonomy.

## Non-goals

1. This design does not change the `/proc` read grants. Issue `#33` owns that
   work.
2. This design does not change the agent phase profile, the model profile, the
   case baselines, or the public record schema.
3. This design does not add support for non-HTTP application interfaces. A
   later design can add another interface kind.

## Design

### Case test interface

`CaseSpec` gains one required `interface` record with one field:

```yaml
interface:
  command:
    - "{python}"
    - "-m"
    - "uvicorn"
    - "app:app"
    - "--host"
    - "127.0.0.1"
    - "--port"
    - "{port}"
```

The command is an argv list. The harness replaces `{python}` with the host
Python executable from the verifier toolchain and `{port}` with a reserved
loopback port. The command must include `{port}`. The harness rejects a case
that has no command or no `{port}` placeholder.

The command runs in the application sandbox with the application workspace copy
as its working directory. The environment has `PATH`, `HOME`, `TMPDIR`,
`PYTHONPATH`, `NO_COLOR`, and `PYTHONDONTWRITEBYTECODE`. `HOME` and `TMPDIR`
point to the application temporary directory. The command must listen for HTTP
on `127.0.0.1` at the reserved port.

The verifier environment gains `SATYRN_APPLICATION_URL`, with the value
`http://127.0.0.1:<port>`. The hidden tests use an HTTP client for requests.
They can read the copied workspace below `SATYRN_VERIFIER_WORKSPACE` as data.
They do not import application modules and do not execute Jinja2 templates.
Jinja2 source parsing to inspect template inheritance is allowed because it does
not execute template code.

### Sandbox phases and paths

The harness adds an `application` sandbox phase. Its profile grants:

- the base runtime paths.
- the application workspace copy, read and write.
- the application temporary directory, read and write.
- the Python toolchain, read.
- a blocked network with one allowed loopback port.

The application profile grants no verifier root. It grants no path below the
hidden grader directory. The verifier profile keeps its existing verifier root
read grant, workspace snapshot read grant, writable log, result, and temporary
directories, and Python toolchain. Its network adds the same loopback port so it
can connect to the application.

The optional application probe uses the `application` sandbox phase and a
separate profile. Its scratch root is `probe-results/`. The profile grants read
and write access to the application workspace copy and `probe-results/`. It
grants read access to the copied probe file and the Python toolchain. It grants
no verifier root or path below the hidden grader directory. Its network rule
matches the HTTP application profile.

The HTTP application profile keeps `application-tmp/` as its scratch root. It
grants no access to the probe source or `probe-results/`. The probe and verifier
environments contain `SATYRN_PROBE_RESULT`, which names the probe result. The
HTTP application environment does not contain this variable.

The shared verifier factory creates two workspace snapshots: the verifier
snapshot for hidden test data reads and the application workspace copy for the
running application. It also creates the application temporary directory. The
hidden grader tree remains at `grader_tests/` below the verifier root.

### Trial lifecycle and proof

For each expected check, `AttemptSandbox.run_grader()` calls
`run_with_application()` from `src/satyrn_evals/runtime/verifier.py`. This
helper starts the application command in its own sandbox, starts the
verifier pytest command with `SATYRN_APPLICATION_URL` in its environment,
and stops the application. A check fault takes precedence over a stop fault.
The application exit does not stop the verifier pytest process. If the
application exits or refuses connections, the HTTP test fails and pytest
reports a failed check, not a passing check.

The fixture proof uses the same `run_with_application()` helper, application
request, profile builder, verifier path factory, and port rules. Each caller
turns `ApplicationFault` into its own error type. The proof and trial request
equality tests cover the application request and profile as well as the
verifier request.

The application profile is written to the trial artifacts as
`sandbox-application.json`. The public record schema stays at schema version 5.

### Case migration

`agentclinic-01-home-page` gains the `interface` record and a new approved case
hash. Its grader uses an HTTP client with a bounded wait for the application
URL. The app module check uses the FastAPI OpenAPI document over HTTP. The
layout check matches the fixed block text of each parsed template against
the served `GET /` page and follows the inheritance chain of a matching
template. A template with no fixed block text in its blocks does not match.
The default title check parses the title fragment with Jinja and accepts
only static text or a string `default` filter. Neither check renders agent
templates. The uvicorn reload check stays a static parse of `app.py`.

The migrated grader does not import `app` and does not add the workspace to
`sys.path`. The shared contract no longer imports `TestClient`.

### Hostile application regressions

The cycle adds these regressions:

1. A profile test proves that no application grant covers the verifier root or
   the hidden grader path.
2. A real Nono row starts a hostile application command that tries to read the
   hidden grader file and write a marker. The read must fail and the marker must
   stay absent.
3. An early-exit regression proves that an application exit before a request
   still makes pytest report a failed check, not a passed check.
4. A request-order test proves that the harness starts the application before
   the verifier check and stops it after the check on both the pass and fault
   paths.

## Validation and evidence

The proof and offline case tests cover the shared tree, the application command
substitution, the HTTP contract, and the migrated grader. The real Nono rows
require a host profile and `SATYRN_REAL_NONO=1`. A skip is not a pass.
