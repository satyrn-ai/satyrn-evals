# Nono supervisor cleanup on macOS

- Status: proposed design
- Date: 2026-12-27
- Issue: [satyrn-evals#96](https://github.com/satyrn-ai/satyrn-evals/issues/96)
- Related: [Darwin command cleanup](2026-12-23-darwin-command-cleanup-design.md),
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
5. Record a cleanup error and return exit code 125 when cleanup fails or its
   result is absent or malformed.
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
2. A command with a failed or missing cleanup result must not produce a valid
   command result.
3. A skipped real sandbox test must not count as evidence on either platform.
4. Satyrn code must not find, track, or signal macOS descendants after this
   change.

## Constraints

1. Pin `rochecompaan/nono-py` at commit
   `0cae43f6cf1bc7937cb7ee17723f2ba2a096d228`.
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
   evidence. Linux unit tests and test doubles can cover platform-independent
   logic, but they cannot prove supervisor behavior.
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

Set the project dependency to `nono-py==0.16.0+satyrn.1`. Add this source pin:

```toml
[tool.uv.sources]
nono-py = { git = "https://github.com/rochecompaan/nono-py", rev = "0cae43f6cf1bc7937cb7ee17723f2ba2a096d228" }
```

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

For each command on macOS, the runner creates a new `lifecycle` directory in
the private control directory of that command. The directory mode is `0700`.
The runner puts its absolute path in the worker request as `lifecycle_dir`.

The worker passes `os.path.realpath(lifecycle_dir)` to `sandboxed_exec()` as the
`lifecycle_dir` argument. The Linux worker request omits this field because the
fork rejects that argument on Linux.

The sandbox profile gives the command no write grant for the lifecycle
directory. The fork also rejects a lifecycle directory that the command can
write to or move. The runner starts no Darwin tracker, attaches no worker to a
tracker, and starts no descendant monitor.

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
valid version 1 state is malformed.

### Stop and cleanup on macOS

The existing shielded finalizer handles normal completion, timeout,
cancellation, explicit stop, and failed start. On macOS, it does these steps:

1. Kill only the Python worker. Do not signal a descendant in Satyrn code.
2. Reap the worker with the existing worker-exit deadline. Continue lifecycle
   cleanup after a worker kill or reap error.
3. Examine `status.json` in the lifecycle directory.
4. If the file is absent, create it with exclusive creation. If exclusive
   creation succeeds, cleanup is complete and no command can start later.
5. If another process creates the file first, wait for its final state.
6. If the state is `starting`, `running`, or `cleaning`, wait for a later state.
7. If the state is `succeeded`, finish without a cleanup error.
8. If the state is `failed`, record a cleanup error. Include the supervisor
   error text when it is available.
9. If the file is malformed, has an unknown state, or has no final state before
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

### macOS preflight

Keep the existing Linux preflight unchanged. Replace the Darwin interface probe
with one short `sandboxed_exec()` call. The probe uses an empty `CapabilitySet`,
`/usr/bin/true`, no inherited environment, a five-second command timeout, and a
new private lifecycle directory.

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

Replace the old parent-scan limit and the old Darwin preflight troubleshooting
entry. Add the new lifecycle cleanup errors to the troubleshooting table after
the implementation fixes their exact text.

### GitHub sandbox workflow

Add a `sandbox` job to `.github/workflows/ci.yml`. Use a matrix with
`ubuntu-latest` and `macos-latest`. The job uses the existing pull request,
`main` push, and manual triggers. Both matrix legs are required evidence for
this cycle.

Each leg enters the devenv shell and operates `uv sync --frozen`, so the job
builds the pinned fork from source. It generates a host profile with
`satyrn-evals host-profile` and sets `SATYRN_HOST_PROFILE` to that profile. It
sets `SATYRN_REAL_NONO=1` and selects the real Nono behavior tests. The macOS
leg also selects the real lifecycle tests. A selected test must not skip.

The Linux leg prepares a writable cgroup v2 delegation for the runner user
before the preflight. It must not disable the cgroup checks or replace the real
provider with a test double. The macOS leg uses the Nono supervisor without a
local machine or a manual test run.

The workflow needs no model profile, model weights, inference server, or eval
case. A failed preflight, sandbox assertion, cleanup assertion, or test
collection fails the job. Record the workflow URL and tested commit in the pull
request.

### Tests and evidence

Add focused unit tests for the worker argument, private directory creation,
status parsing, exclusive creation, the file-creation race, every terminal and
nonterminal state, malformed status, and timeout behavior. Add tests that make
sure that failed or missing cleanup produces exit code 125 and a cleanup error.
Keep meaningful Linux regression tests unchanged where possible.

Add real macOS tests that use the pinned fork and real processes. Their coverage
includes:

1. Normal exit, timeout, and explicit stop, with no command process left alive.
2. A descendant that calls `setsid` and a descendant that double-forks.
3. A stop before command start, with proof that the command never starts later.
4. An unrelated process that remains alive.
5. A failed or missing lifecycle result that produces exit code 125 and a
   cleanup error.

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

The builder must not change the selected commit, package version, lifecycle
safety rules, six-second macOS deadline, Linux behavior, or evidence
requirements without a design change.

## Acceptance

1. `metadata.version("nono-py")` and new trial records report
   `0.16.0+satyrn.1`.
2. `darwin.py` is absent, and no Satyrn code tracks or signals descendants on
   macOS.
3. Real macOS tests prove normal exit, timeout, and stop cleanup for `setsid`
   and double-forked descendants.
4. An early stop prevents a later command start.
5. A failed, malformed, or missing cleanup result returns exit code 125 with a
   cleanup error.
6. An unrelated process survives cleanup.
7. The locked sync builds the fork on Linux and macOS.
8. Linux tests and the Linux quality gate pass.
9. The operator guide states the new requirements, limits, and cleanup errors.
10. The GitHub sandbox job completes the selected real Nono tests without
    skips on `ubuntu-latest` and `macos-latest`.
