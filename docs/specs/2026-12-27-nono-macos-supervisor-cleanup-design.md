# Nono supervisor cleanup on macOS

- Status: proposed design
- Date: 2026-12-27
- Issue: [satyrn-evals#96](https://github.com/satyrn-ai/satyrn-evals/issues/96)
- Related: [satyrn-evals#54](https://github.com/satyrn-ai/satyrn-evals/issues/54),
  [Darwin command cleanup](2026-12-23-darwin-command-cleanup-design.md),
  [nono-py#128](https://github.com/nolabs-ai/nono-py/pull/128), and the
  [operator guide](../run-evals.md).

## Purpose

This design uses the Nono supervisor to stop a complete sandboxed command tree
on macOS. It removes the Satyrn process tracker that can miss a descendant after
the descendant loses its parent. It also makes the cleanup result available
after the Satyrn worker dies.

The change uses a fork of `nono-py` because the required change has no upstream
release at this time. The fork reports the version `0.16.0+satyrn.1`, so a trial
record identifies the code that operated the sandbox.

## User-facing behavior

This cycle keeps the `qualify` and `run` commands, options, output, and record
schema. It changes the macOS requirements, the host profile, and the cleanup
results and errors that the user sees. The
[operator guide](../run-evals.md) gives the full steps. The
[Model-free and sandbox tests](../run-evals.md#model-free-and-sandbox-tests)
section of the guide gives the real Linux and macOS test commands. The
[Troubleshooting](../run-evals.md#troubleshooting) table of the guide gives the
full error list.

Nono on macOS requires macOS 14 or later and the pinned fork
`nono-py==0.16.0+satyrn.1`. The devenv shell supplies `cargo` and `rustc`. In
the devenv shell, `uv sync --frozen` builds the fork from source. The package
revision changed in this cycle, so the operator must generate the host profile
again:

```bash
uv run --frozen satyrn-evals host-profile \
  --output <host-profile.json>
```

The host profile and the run root must be outside `/tmp` and `/private/tmp`.
Satyrn puts the control directory and its `lifecycle` directory beside the
phase profile in the trial artifacts directory, with mode `0700`. The macOS
preflight uses that trial artifacts directory as the supplied control root. The
sandbox profile gives the command no write grant for these directories or their
parents. Set `SATYRN_HOST_PROFILE` and `SATYRN_REAL_NONO` to operate the real
test rows on Linux and macOS.

The macOS preflight stops with `Safe command cleanup requires macOS 14 or
later: ...` when its probe fails, when the control root is `/tmp`,
`/private/tmp`, or below either path, or when the host predates macOS 14. The
preflight starts no command after this error.

On macOS, Satyrn kills only the Python worker, and the Nono supervisor stops
the command tree. The supervisor publishes the cleanup result in `status.json`,
and Satyrn waits up to six seconds for a final state. Satyrn treats only
`succeeded` as successful cleanup. Descendants that call `setsid` or
double-fork stop with the command. Work that another service starts, such as a
`launchd` job, can survive. Processes can remain when both the caller and the
supervisor die before cleanup finishes.

These cleanup conditions record a `cleanup_error` in the trial record:

- `macOS command cleanup failed`
- `the macOS supervisor published no status at ...`
- `the macOS supervisor is not alive and ... is not final`
- `malformed lifecycle status ...`
- `macOS command cleanup did not reach a final state within 6 seconds`

A normal command with a cleanup error returns exit code 125. A timeout with a
cleanup error returns exit code 125 instead of 124. A stop with successful
cleanup and no worker result returns exit code 137. Treat a trial with a
cleanup error as invalid, and do not use its result as evidence.

## Current state

`src/satyrn_evals/nono/darwin.py` finds descendants through repeated scans of
parent links. A descendant that double-forks can lose its parent between two
scans. The tracker can then leave that descendant alive.

The pinned fork starts a separate supervisor for each macOS command. Every
descendant inherits the sandbox of that command. The supervisor uses the
inherited sandbox to find the descendants. It stops them after normal command
exit, a timeout, or the death of the caller.

The two cleanup mechanisms cannot operate together. The Satyrn tracker can kill
the supervisor before the supervisor finishes cleanup. The change to the fork
and the removal of the tracker must thus land in one pull request.

## Goals

1. Install the pinned fork and record its exact version in each new trial.
2. Stop the worker and every sandboxed descendant on macOS after normal exit,
   a timeout, and an explicit stop.
3. Stop descendants that call `setsid` and descendants that double-fork.
4. Prevent a command from starting later when a stop occurs before its start.
5. Record a cleanup error and return exit code 125 when cleanup fails, its
   result is malformed, or its result is absent after a normal worker result
   proves that `sandboxed_exec()` returned.
6. Keep an unrelated process alive during command cleanup.
7. Remove the Satyrn macOS process tracker and simplify the shared cleanup
   contract.
8. Keep Linux cgroup v2 and pidfd behavior unchanged.
9. Operate real sandbox tests in GitHub Actions on Linux and macOS.

## Non-goals

1. This design does not change Linux cleanup, the Linux cleanup deadline, or
   the Linux preflight behavior.
2. This design does not move the dependency back to PyPI. A later cycle can use
   an upstream release that contains `nono-py#128`.
3. This design does not change the host-profile schema or the public record
   schema.
4. This design does not stop work that another service starts for the command,
   such as a `launchd` job.
5. This design does not operate a model or an eval case in the sandbox
   workflow.

## Anti-goals

1. The Satyrn tracker and the Nono supervisor must not operate together.
2. A command with a failed or malformed cleanup result must not produce a valid
   command result. A missing result after a normal worker result has the same
   rule.
3. A skipped real sandbox test must not count as evidence on either platform.
4. Satyrn code must not find, track, or signal macOS descendants after this
   change.

## Constraints

1. Base the fork on commit
   `0cae43f6cf1bc7937cb7ee17723f2ba2a096d228`. Add a tracked `Cargo.lock` in a
   new commit on `satyrn/0.16.0`, and pin that new commit. The source build must
   use the lockfile without updating it.
2. Use the exact package version `0.16.0+satyrn.1` in the dependency,
   `SOURCE.json`, the example host profile, and affected tests.
3. Add `pkgs.cargo` and `pkgs.rustc` to `devenv.nix` because `uv` builds the
   fork from source.
4. Require macOS 14 or later for the Nono provider on macOS.
5. Give each macOS command a private lifecycle directory that the sandboxed
   command cannot write to or move.
6. Preserve the narrow Darwin type boundaries from pull request #79 if that
   work merges first or needs a rebase.
7. Use GitHub-hosted `ubuntu-latest` and `macos-latest` runners for real sandbox
   evidence. Run the pinned fork's real macOS lifecycle suite before Satyrn
   runner implementation starts. Linux unit tests and test doubles can cover
   platform-independent logic, but they cannot prove supervisor behavior.
8. Keep the existing read-only workflow permissions, commit-pinned actions, and
   disabled credential persistence. The sandbox workflow needs no repository
   secrets.

## Approaches

1. Use the pinned Nono supervisor. The runner kills only the Python worker on
   macOS. The supervisor stops the sandboxed command tree and publishes the
   cleanup result. This approach covers descendants that lose their parents and
   also covers the death of the worker. The human partner selected this
   approach for issue 96.
2. Keep the Satyrn process tracker. This approach keeps the parent-scan race and
   can kill the new supervisor. It does not meet the goal.
3. Wait for an upstream `nono-py` release. This approach delays the cleanup fix
   and has no release date. It does not meet the goal of this cycle.

## Design

### Dependency and version records

Set the project dependency to `nono-py==0.16.0+satyrn.1`. The source pin names
`https://github.com/rochecompaan/nono-py` and the new commit that adds the
tracked `Cargo.lock`.

The base commit ignores `Cargo.lock`, so its commit pin does not lock the Rust
dependencies. Generate the lockfile from the base commit, review it, and commit
it to the fork. Set `locked = true` in the fork's `[tool.maturin]` configuration
so the outer build requires an up-to-date lockfile. The nested supervisor build
already uses `cargo build --locked`. Record the final fork commit in
`pyproject.toml`, `uv.lock`, and the pull request.

Regenerate `uv.lock` from that configuration. The lock must identify the same
commit and version. Add the Rust compiler and Cargo to the devenv shell so the
same locked sync works on Linux and macOS.

Update `src/satyrn_evals/SOURCE.json`,
`docs/host-profile.example.json`, and every test that expects `0.16.0`. The
preflight continues to compare the declared and installed versions as exact
text. An operator must generate the host profile again after this change. The
existing trial record reads the host-profile revision, so its schema does not
change.

### Command start on macOS

On macOS, move the per-command control directory away from the stdout
directory. Create it beside the trusted sandbox profile, with mode `0700`.
This directory holds the worker request, worker result, worker logs, and a new
`lifecycle` directory, also with mode `0700`. Linux keeps its current control
location.

Do not put the control or lifecycle directory in `/tmp`, the verifier log
directory, or another location that the command can write to or move. In
particular, a hardware agent can write to `/tmp` on macOS. Existing profile
parents are outside the writable grants. A caller must preserve that rule. The
fork rejects an unsafe profile parent or lifecycle directory.

The runner puts the absolute lifecycle path in the worker request as
`lifecycle_dir`. The worker passes `os.path.realpath(lifecycle_dir)` to
`sandboxed_exec()` as the `lifecycle_dir` argument. The Linux worker request
omits this field because the fork rejects that argument on Linux.

The sandbox profile gives the command no write grant for the lifecycle
directory or its parents. Moving the control directory also prevents a
verifier from replacing `result.json` through its writable log directory. The
runner starts no Darwin tracker, attaches no worker to a tracker, and starts no
descendant monitor.

### Lifecycle status

The supervisor exclusively creates `status.json` before the command starts. It
publishes updates through atomic replacement. The document has version 1 and a
`state` field with one of these values:

- `starting`: The supervisor is preparing the command.
- `running`: The command is active.
- `cleaning`: The supervisor is stopping the command tree.
- `succeeded`: No process of the command remains.
- `failed`: The supervisor could not complete cleanup. Its `error` field can
  contain the reason.

Satyrn treats only `succeeded` as successful cleanup. A document without a
valid version 1 state is malformed. The `supervisor` field holds a PID, a
unique id, and a start time. Satyrn uses all four values to establish whether
the same supervisor process is alive.

### Stop and cleanup on macOS

The existing shielded finalizer handles normal completion, timeout,
cancellation, explicit stop, and failed start. On macOS, it does these steps:

1. Kill only the Python worker. Do not signal a descendant in Satyrn code.
2. Reap the worker with the existing worker-exit deadline. Continue lifecycle
   cleanup after a worker kill or reap error.
3. Read the worker result. Only a result without `error_stage` proves that
   `sandboxed_exec()` returned. Any error stage, including `sandbox`, can occur
   before the command starts. An error result or no worker result gives no proof
   of a normal sandbox return.
4. Create `status.json` with exclusive creation. If another process created it
   first, read that file instead.
5. If exclusive creation succeeds and the worker has a normal result, record a
   cleanup error because the supervisor result is absent. With an error result
   or no result, finish without a new missing-status error. The primary error
   remains, and no command can start later.
6. If the state is `starting`, `running`, or `cleaning`, wait for a later state
   while the same supervisor process is alive.
7. If the supervisor is dead while the state is not final, read `status.json`
   once more. The supervisor can publish a terminal state between the first
   read and the liveness query. Accept a fresh terminal state under the normal
   rules. Record a dead-supervisor cleanup error only if the fresh state is
   still nonfinal, or the fresh document is absent or malformed. Compare the
   PID, unique id, start seconds, and start microseconds through `proc_pidinfo`.
   Treat a zombie, an absent process, an identity mismatch, or a liveness query
   error as a failed liveness check.
8. If the state is `succeeded`, finish without a cleanup error.
9. If the state is `failed`, record a cleanup error. Include the supervisor
   error text when it is available.
10. If the file is malformed, has an unknown state, or has no final state before
    the deadline, record a cleanup error.

Use a six-second deadline for the macOS lifecycle wait. The supervisor can make
two cleanup attempts of two seconds each. The extra two seconds cover process
scheduling and file publication. This is a design call. Linux keeps its current
two-second cgroup deadline.

A cleanup error follows the existing result rules. A normal command with a
cleanup error returns exit code 125. A timeout with a cleanup error also returns
125 instead of 124. The `cleanup_error` field contains the reason. A stop with
successful cleanup and no worker result keeps the existing exit code 137.

### Shared cleanup contract

Remove `src/satyrn_evals/nono/darwin.py` and its tracker tests. Remove the
`owns_worker_kill`, `attach_worker`, and `start_monitoring` parts of the
`CommandCleanup` contract because only the tracker needs them. Retain the
operations that the shared runner uses for Linux resources:
`worker_environment`, `kill`, `wait_empty`, and `remove`.

In `src/satyrn_evals/nono/process.py`, use cleanup-neutral names for shared
symbols. These names include `cleanup`, `_kill_cleanup`, `_finish_cleanup`,
`_drain_cleanup`, and `_CLEANUP_TIMEOUT_SECONDS`. Keep cgroup-specific names in
the Linux backend and its tests. Update shared docstrings so they do not
describe every backend as a cgroup.

This work includes issue #54. Link the pull request to issues #54 and #96 so
both close after merge. The old #54 constraint that leaves Darwin behavior
unchanged is superseded by this approved design.

### macOS preflight

Keep the existing Linux preflight unchanged. Replace the Darwin interface probe
with one short `sandboxed_exec()` call. Build its `CapabilitySet` from the same
read-only base grants that a real profile uses, including `/usr` and
`/System/Library`, and block its network. Do not use an empty capability set.
The probe uses `/usr/bin/true`, no inherited environment, a five-second command
timeout, and a new private lifecycle directory outside `/tmp`. Resolve the
supplied control root and fail closed if it is `/tmp`, `/private/tmp`, or below
either path. The supplied control root is the trial artifacts directory that
holds the trusted phase profiles. The trial artifacts directory is below the
run root, so the run root must be outside `/tmp` and `/private/tmp`.

The probe passes only when the command returns exit code 0 and `status.json`
ends in `succeeded`. An exception, another exit code, a failed or malformed
status, or a timeout raises `CommandCleanupUnavailableError`. Its message starts
with `Safe command cleanup requires macOS 14 or later` and includes the probe
reason. Remove the temporary lifecycle directory after the probe.

### Operator documentation

Update `docs/run-evals.md` with these facts:

1. Nono on macOS requires macOS 14 or later and the pinned fork.
2. An operator must generate the host profile again because the package
   revision changed.
3. The supervisor stops descendants that call `setsid` or double-fork, but work
   started by another service, such as `launchd`, can survive.
4. Processes can remain if both the caller and the supervisor die before
   cleanup finishes.
5. Discovery uses the private macOS `sandbox_check` interface. Nono makes sure
   that the interface works before each command starts.
6. Nono has no evidence for programs that macOS puts in a separate sandbox of
   their own.
7. Continuous process exits during every discovery pass can produce a cleanup
   error even when no command process remains.
8. A macOS sandboxed command has no controlling terminal.
9. CI tests macOS 15 and later. Nono supports macOS 14, but the current GitHub
   runners do not supply it.

Replace the old parent-scan limit and the old Darwin preflight troubleshooting
entry. Add the new lifecycle cleanup errors to the troubleshooting table after
the implementation fixes their exact text.

### GitHub sandbox workflow

Before runner implementation, add a temporary `fork-macos` job that checks out
the pinned fork and runs its real `tests/test_darwin_lifecycle.py` on
`macos-latest`. Record this early evidence in the pull request. Replace that
job with the full Satyrn sandbox matrix after the runner and tests are ready.

Add a `sandbox` job to `.github/workflows/ci.yml`. Use a matrix with
`ubuntu-latest` and `macos-latest`. The job uses the existing pull request,
`main` push, and manual triggers. Both matrix legs are required evidence for
this cycle.

Each leg enters the devenv shell and operates `uv sync --frozen`, so the job
builds the pinned fork and its locked Rust dependencies from source. It
generates a host profile with `satyrn-evals host-profile` and sets
`SATYRN_HOST_PROFILE` to that profile. It sets `SATYRN_REAL_NONO=1` and selects
the real Nono behavior tests.

The Linux leg selects the complete `RealNonoTests` class. The macOS leg
deselects only `test_a_child_cannot_select_the_host_cleanup_group` and
`test_agent_cannot_read_harness_environ`, because they require Linux cgroup or
`/proc` behavior. It also selects the real lifecycle tests. Every test that
remains selected must operate rather than skip. Use the pytest report to fail
the job if a selected test skips.

The Linux leg prepares a writable cgroup v2 delegation for the runner user
before the preflight. It must not disable the cgroup checks or replace the real
provider with a test double. The macOS leg uses the Nono supervisor without a
local machine or a manual test run.

The workflow needs no model profile, model weights, inference server, or eval
case. A failed preflight, sandbox assertion, cleanup assertion, or test
collection fails the job. Record the workflow URL and tested commit in the pull
request.

Set the `quality`, `unit`, and `sandbox` job timeouts to 60 minutes. The current
Linux jobs take 24 to 27 minutes, and the Rust source build adds work. Set the
`site` build timeout to 60 minutes too because its locked sync also builds the
fork.

### Tests and evidence

Add focused unit tests for the worker argument, control location, private
directory creation, status parsing, exclusive creation, the file-creation race,
every terminal and nonterminal state, supervisor identity and death, malformed
status, and timeout behavior. Cover both missing-file cases: an error result or
no worker result means that exclusive creation can finish safely, but a normal
worker result requires a cleanup error. Add tests that make sure that failed
or malformed cleanup produces exit code 125 and a cleanup error. Keep
meaningful Linux regression tests unchanged where possible.

Fix `_process_running()` in `tests/behavior_matrix.py` before the matrix uses
it. `os.kill(pid, 0)` also succeeds for a zombie on macOS. On macOS, query
`/bin/ps -o stat= -p <pid>` after the existence check, count a state that starts
with `Z` as stopped, and count another nonempty state as live. Use `/proc` only
on Linux to detect a zombie. A process-state query error must surface an error
or a live result, never a stopped result.

Add real macOS tests that use the pinned fork and real processes. Their coverage
includes:

1. Normal exit, timeout, and explicit stop, with no command process left alive.
2. A descendant that calls `setsid` and a descendant that double-forks.
3. A stop before command start, with proof that the command never starts later.
   Compose Satyrn's real exclusive-creation barrier with a later real
   `sandboxed_exec()` attempt, so the test proves that the fork refuses the
   later start.
4. An unrelated process that remains alive.
5. A failed lifecycle result, or a missing result after a normal worker result,
   that produces exit code 125 and a cleanup error.
6. A verifier command that can write its stdout directory but cannot write or
   move the lifecycle directory.
7. A hardware-agent command that can write `/tmp` but cannot write or move the
   lifecycle directory. This test needs a model-path file for the profile, but
   it does not operate a model.

The real tests remain opt-in through `SATYRN_REAL_NONO=1` for local development.
The GitHub sandbox job sets that variable and is mandatory on both platforms.
Do not describe skipped rows as passes.

On Linux, record `devenv shell` followed by `uv sync --frozen`, the complete
unit suite, the complete quality gate, and the strict documentation build.
GitHub Actions supplies the locked-sync and real-process evidence for Linux and
macOS. Record both matrix results in the pull request.

## Builder decisions

The builder can choose private helper structure, status polling intervals, and
test helper organization. The builder can choose exact cleanup diagnostic text
if it identifies the failed condition and matches the operator guide. The
builder can choose the Linux delegation commands and workflow step layout if
the selected real tests operate without skips. The builder can resolve small
conflicts with pull request #79 without changing its narrow type boundaries.

The builder must not change the fork base, package version, lifecycle safety
rules, six-second macOS deadline, Linux behavior, or evidence requirements
without a design change. The builder records the new fork commit after adding
`Cargo.lock`. The builder must not omit or update that lockfile during the
source build.

## Acceptance

1. `metadata.version("nono-py")` and new trial records report
   `0.16.0+satyrn.1`.
2. `darwin.py` is absent, and no Satyrn code tracks or signals descendants on
   macOS.
3. Real macOS tests prove normal exit, timeout, and stop cleanup for `setsid`
   and double-forked descendants.
4. An early stop prevents a later command start.
5. A failed or malformed cleanup result returns exit code 125 with a cleanup
   error. A missing result after a normal worker result has the same result.
6. An unrelated process survives cleanup.
7. The locked sync builds the fork and its locked Rust dependencies on Linux
   and macOS.
8. Linux tests and the Linux quality gate pass.
9. The operator guide states the new requirements, limits, and cleanup errors.
10. The GitHub sandbox job completes every selected real Nono test without
    skips on `ubuntu-latest` and `macos-latest`, after the two documented
    Linux-only deselections on macOS.
11. The lifecycle directory is outside the stdout directory, `/tmp`, and every
    writable sandbox grant.
12. A nonfinal status with a dead supervisor produces an immediate cleanup
    error rather than a wait for the full deadline.
13. The pull request closes issues #54 and #96.
