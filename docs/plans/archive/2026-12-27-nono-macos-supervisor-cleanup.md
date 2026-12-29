# Nono macOS Supervisor Cleanup Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Use the Nono supervisor for complete macOS command cleanup, remove the Satyrn process tracker, and prove real sandbox behavior on Linux and macOS.

**Architecture:** Pin a Satyrn `nono-py` fork with a tracked Rust lockfile. On macOS, keep command control data beside the trusted profile, pass a private lifecycle directory to Nono, kill only the worker, and use the supervisor status and identity for cleanup. Keep Linux cgroup cleanup separate and unchanged.

**Tech Stack:** Python 3.14, asyncio, `nono-py==0.16.0+satyrn.1`, Rust and Cargo, uv, Nix devenv, pytest, GitHub Actions, Zensical.

**Spec:** [Nono supervisor cleanup on macOS](../../specs/2026-12-27-nono-macos-supervisor-cleanup-design.md)

- Status: closed
- Issues: #54 and #96

## Global Constraints

- Base the fork on `0cae43f6cf1bc7937cb7ee17723f2ba2a096d228`, add a tracked `Cargo.lock`, and pin the new commit in `pyproject.toml` and `uv.lock`.
- Use `nono-py==0.16.0+satyrn.1` in every version record and affected test.
- Do not update the fork's Rust lockfile during a source build.
- Require macOS 14 or later. GitHub CI supplies macOS 15 or later.
- On macOS, put the control directory beside the trusted profile with mode `0700`, never beside stdout or under `/tmp`.
- Pass `os.path.realpath(lifecycle_dir)` to `sandboxed_exec()` and keep the directory outside every writable sandbox grant.
- Use a six-second macOS lifecycle deadline. Fail immediately when a nonfinal status has a dead supervisor.
- Keep Linux cgroup v2, pidfd behavior, its two-second cleanup deadline, and its preflight unchanged.
- Remove `darwin.py` and every Satyrn mechanism that tracks or signals macOS descendants.
- Include the neutral shared names from #54 and preserve the narrow pidfd type boundaries from PR #79.
- Run the pinned fork's real `tests/test_darwin_lifecycle.py` on `macos-latest` in Task 1, before Satyrn runner implementation starts.
- Run real Nono tests on `ubuntu-latest` and `macos-latest`. Deselect only the two documented Linux-only tests on macOS. No remaining selected test may skip.
- Set the `quality`, `unit`, `sandbox`, and `site` job timeouts to 60 minutes.
- Write public documentation in ASD-STE100 Strict mode. Do not change identifiers, commands, or verbatim errors to satisfy language rules.
- Add no automated test for static versions, lock contents, or workflow YAML. Use direct builds, syncs, lint, and real workflow evidence for those artifacts.

## Review Focus

1. Only a normal worker result proves that `sandboxed_exec()` returned. Task 3 pins missing status after normal, `sandbox`-error, `proxy`-error, and absent worker results, and Task 4 pins the caller result.
2. A reused supervisor PID must not look alive, and a terminal status published during the liveness check must not become a false failure. Task 3 compares all identity fields and re-reads the status after a failed liveness check.
3. A verifier or hardware agent must not alter lifecycle state. Task 2 pins the trusted control location, and Task 6 exercises writable verifier logs and `/tmp` grants.
4. Missing `/proc` data or a macOS zombie must not corrupt the process result. Task 6 pins Linux `/proc` handling and macOS `ps` state handling, including `Z`.
5. CI must not pass through skipped real tests or an unlocked Rust build. Task 1 verifies the Rust lock, and Task 7 fails on skipped selected tests and builds both matrix legs.

### Task 1: Lock the Fork and Update the Dependency

**Files:**
- Modify externally: `rochecompaan/nono-py` on `satyrn/0.16.0`, adding `Cargo.lock`
- Modify: `pyproject.toml`
- Modify: `uv.lock`
- Modify: `devenv.nix`
- Modify: `.github/workflows/ci.yml`
- Modify: `src/satyrn_evals/SOURCE.json`
- Modify: `docs/host-profile.example.json`
- Modify: version expectations in `tests/test_nono_*.py` and other affected tests

**Interfaces:**
- Consumes: fork base `0cae43f6cf1bc7937cb7ee17723f2ba2a096d228`
- Produces: final fork commit `<NONO_PY_REV>` and package version `0.16.0+satyrn.1` for every later task

- [ ] **Step 1: Create the fork lock commit**

Clone `rochecompaan/nono-py` at the base commit on `satyrn/0.16.0`. Generate `Cargo.lock`, remove its ignore rule, and set `locked = true` in `[tool.maturin]` so the outer build requires an up-to-date lockfile. Keep the nested supervisor's existing `cargo build --locked`. Review the lock diff, commit both changes, and record the new commit as `<NONO_PY_REV>`. Obtain human confirmation before pushing the fork branch.

- [ ] **Step 2: Pin Satyrn to the locked fork**

Set the dependency to `nono-py==0.16.0+satyrn.1`. Add `[tool.uv.sources]` with the fork URL and `rev = "<NONO_PY_REV>"`. Add `pkgs.cargo` and `pkgs.rustc` to `devenv.nix`. Regenerate `uv.lock` rather than editing it by hand.

- [ ] **Step 3: Update version records**

Set `0.16.0+satyrn.1` in `SOURCE.json`, `docs/host-profile.example.json`, and every test expectation that currently names `0.16.0`.

- [ ] **Step 4: Verify the locked source build**

In the fork clone, run `cargo build --locked` and `uv build`. After each build, require `git diff --exit-code -- Cargo.lock` and an empty `git status --porcelain -- Cargo.lock`. Expected: both builds pass and the lockfile remains unchanged. These commands prove outer and inner lock enforcement.

In the Satyrn worktree, run: `devenv shell -- uv sync --frozen`
Expected: the fork builds successfully from `<NONO_PY_REV>` with `locked = true`.

Run: `devenv shell -- uv run --frozen python -c "from importlib import metadata; print(metadata.version('nono-py'))"`
Expected: `0.16.0+satyrn.1`.

Run the affected version and host-profile tests.
Expected: PASS with no stale `0.16.0` expectation.

- [ ] **Step 5: Add early macOS fork qualification**

Add a temporary `fork-macos` job to `.github/workflows/ci.yml` with a 60-minute timeout on `macos-latest`. Check out Satyrn and `<NONO_PY_REV>` from `rochecompaan/nono-py` into `nono-fork`, with commit-pinned actions and disabled credential persistence. After the locked Satyrn sync, run:

```bash
devenv shell -- uv run --frozen python -m pytest -q nono-fork/tests/test_darwin_lifecycle.py
```

Require a nonempty result and no skipped selected tests. This run proves the pinned supervisor, probe capabilities, lifecycle states, caller death, `setsid`, and double-fork behavior before Satyrn runner changes start.

- [ ] **Step 6: Commit**

```bash
git add pyproject.toml uv.lock devenv.nix .github/workflows/ci.yml src/satyrn_evals/SOURCE.json docs/host-profile.example.json
git add -u -- tests
git commit -m "build(nono): pin and qualify the locked supervisor fork"
```

- [ ] **Step 7: Obtain macOS evidence before implementation**

After human confirmation, push the branch and dispatch `ci.yml`. Use `gh run watch --exit-status` and confirm that `fork-macos` passes with real tests and no skips. Record the run URL and commit in the pull request. Do not start Task 2 until this evidence exists.

### Task 2: Secure the Control Directory and Worker Argument

**Files:**
- Modify: `src/satyrn_evals/nono/process.py`
- Modify: `src/satyrn_evals/nono/worker.py`
- Test: `tests/test_nono_process.py`
- Test: `tests/test_nono_worker.py`

**Interfaces:**
- Consumes: the pinned `sandboxed_exec()` from Task 1
- Produces: `_prepare_control(request: CommandRequest, system: str) -> tuple[Path, Path, Path | None]`
- Produces: optional worker request field `lifecycle_dir: str`, containing the real lifecycle path on Darwin only

- [ ] **Step 1: Write failing control-location tests**

Add tests that use a profile in `root/trusted/profile.json` and stdout in `root/verifier/logs/stdout.log`. Assert that Darwin control is `root/trusted/nono-<id>` and is not below stdout. Assert that both control and lifecycle modes are `0700` and that `request.json` contains `lifecycle_dir == os.path.realpath(control / "lifecycle")`. Keep the existing Linux control location assertion. Task 6 supplies the real macOS `/tmp` evidence.

```python
assert control.parent == request.profile_path.parent
assert lifecycle_dir == Path(os.path.realpath(control / "lifecycle"))
assert stat.S_IMODE(control.stat().st_mode) == 0o700
assert stat.S_IMODE(lifecycle_dir.stat().st_mode) == 0o700
assert not lifecycle_dir.is_relative_to(Path(stdout_path).parent)
```

- [ ] **Step 2: Run the control tests and confirm RED**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_process.py -q`
Expected: the new Darwin assertions fail because control is below stdout and no lifecycle directory exists.

- [ ] **Step 3: Implement trusted control creation**

Change `_prepare_control()` to accept `system`. On Darwin, use `request.profile_path.parent` for the unique control directory and create `lifecycle` with mode `0700`. Add its real path to the worker request. Return `(control, request_path, lifecycle_dir)`, where `lifecycle_dir` is the resolved path. On Linux, preserve the existing stdout-adjacent control directory and return `None` for the lifecycle path. Pass `platform.system()` from `NonoProcessRunner.start()`.

- [ ] **Step 4: Write and run the worker argument test**

Mock `sandboxed_exec()` in `tests/test_nono_worker.py`. Assert that a request with `lifecycle_dir` calls it with the real path, and a request without that field does not pass the keyword. Confirm the first assertion fails before the worker change.

- [ ] **Step 5: Pass the lifecycle argument in the worker**

Add a helper that returns `None` for an absent field and `os.path.realpath(require_string(...))` for a present field. Pass the `lifecycle_dir` keyword only when the value is not `None`. Do not add a filesystem grant for the lifecycle directory.

- [ ] **Step 6: Run focused tests and commit**

Run both test files. Expected: PASS.

```bash
git add src/satyrn_evals/nono/process.py src/satyrn_evals/nono/worker.py tests/test_nono_process.py tests/test_nono_worker.py
git commit -m "fix(nono): protect macOS lifecycle state"
```

### Task 3: Add the Lifecycle Status Module

**Files:**
- Create: `src/satyrn_evals/nono/lifecycle.py`
- Create: `tests/test_nono_lifecycle.py`

**Interfaces:**
- Produces: `LIFECYCLE_TIMEOUT_SECONDS = 6.0`
- Produces: `LifecycleError(RuntimeError)`
- Produces: `SupervisorIdentity(pid: int, unique_id: int, start_sec: int, start_usec: int)`
- Produces: `LifecycleStatus(state: str, supervisor: SupervisorIdentity, error: str | None)`
- Produces: `read_lifecycle_status(path: Path) -> LifecycleStatus`
- Produces: `finish_lifecycle(status_path: Path, worker_result: dict[str, JsonValue] | None, timeout_seconds: float = LIFECYCLE_TIMEOUT_SECONDS) -> None`
- Produces: `_query_supervisor(pid: int) -> tuple[SupervisorIdentity, bool] | None`, returning the current identity and zombie state
- Produces: `_supervisor_alive(identity: SupervisorIdentity) -> bool`, which compares the queried identity and zombie state

- [ ] **Step 1: Write failing status and missing-file tests**

Cover every valid state, malformed JSON, a non-object document, missing fields, wrong version, unknown state, and invalid identity types. Add these exact outcome cases:

```python
# Exclusive creation with no worker result: safe success.
await finish_lifecycle(status_path, None)

# Proxy and sandbox errors can precede command start: safe exclusive creation.
await finish_lifecycle(status_path, {"error_stage": "proxy", "error": "denied"})
await finish_lifecycle(status_path, {"error_stage": "sandbox", "error": "bad profile"})

# Only a normal result proves a sandbox return: missing status is LifecycleError.
await finish_lifecycle(status_path, {"exit_code": 0})
```

For the normal-result case, assert that exclusive creation still prevents a later start and that the error names the missing supervisor result. For each error result, assert that its primary error remains and no new missing-status error is added.

- [ ] **Step 2: Write failing final-state and supervisor-death tests**

Use temporary status documents and a patched `_query_supervisor()`. Assert that `succeeded` succeeds, `failed` includes its error text, and nonfinal states wait only while the supervisor is alive. Test a PID match with a different `unique_id`, `start_sec`, or `start_usec`, plus a zombie, an absent process, and a query error. Assert that a live supervisor with a nonfinal state raises at the deadline.

Add the late-terminal race: the first read is `cleaning`, the query returns no live supervisor, and the second read is `succeeded`. Assert success and no wait for the deadline. Repeat with second-read `failed` and assert its supervisor error. Only a fresh nonfinal, missing, or malformed document produces the dead-supervisor error.

- [ ] **Step 3: Run the lifecycle tests and confirm RED**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_lifecycle.py -q`
Expected: collection fails because `satyrn_evals.nono.lifecycle` does not exist.

- [ ] **Step 4: Implement status parsing and exclusive creation**

Parse only version 1 documents with a known state and a valid supervisor identity. Use exclusive creation for an absent file. Treat only `worker_result is not None and worker_result.get("error_stage") is None` as proof that `sandboxed_exec()` returned. Successful exclusive creation with that proof raises `LifecycleError`. With any error stage or no worker result, return without a new missing-status error; the primary error remains.

- [ ] **Step 5: Implement bounded final-state waits and identity checks**

Poll nonfinal states until the supplied deadline. Implement `_query_supervisor()` with `proc_pidinfo`, flavor `PROC_PIDT_BSDINFOWITHUNIQID` (18), argument `INCLUDE_ZOMBIES` (1), and a `BsdInfoWithUniqueId` buffer whose exact size the call must return. Read `unique.unique_id`, `bsd.pbi_start_tvsec`, `bsd.pbi_start_tvusec`, and `bsd.pbi_status`; zombie status is `SZOMB` (5). Match the fork's Darwin structure layout. `_supervisor_alive()` requires an identical `SupervisorIdentity` and a non-zombie result.

After a false liveness result or query error, re-read `status.json` once and apply its terminal state. This covers terminal publication between the first read and the query. Raise the dead-supervisor error only when the fresh document is still nonfinal, absent, or malformed. Keep this supervisor-only query separate from descendant discovery. Terminal states found on the first read do not need a liveness query.

- [ ] **Step 6: Run focused tests and commit**

Run the lifecycle tests and the existing Nono unit tests. Expected: PASS.

```bash
git add src/satyrn_evals/nono/lifecycle.py tests/test_nono_lifecycle.py
git commit -m "feat(nono): read macOS supervisor cleanup status"
```

### Task 4: Integrate the Runner and Remove the Tracker

**Files:**
- Modify: `src/satyrn_evals/nono/process.py`
- Modify: `src/satyrn_evals/nono/cleanup.py`
- Modify: `src/satyrn_evals/nono/cgroup.py`
- Delete: `src/satyrn_evals/nono/darwin.py`
- Modify: `tests/test_nono_process.py`
- Modify: `tests/test_nono_worker.py`
- Modify: `tests/test_nono_cgroup.py`
- Modify: `tests/nono_process_helpers.py`
- Modify: `tests/test_nono_darwin.py`, removing tracker tests

**Interfaces:**
- Consumes: `finish_lifecycle()` and `LIFECYCLE_TIMEOUT_SECONDS` from Task 3
- Consumes: `(control, request_path, lifecycle_dir)` from Task 2
- Produces: `RunningNonoCommand(..., cleanup: CommandCleanup | None, pidfd: int | None = None, lifecycle_dir: Path | None = None)`
- Produces: a `CommandCleanup` contract with only `worker_environment`, `kill`, `wait_empty`, and `remove`

- [ ] **Step 1: Write failing runner lifecycle tests**

Patch `finish_lifecycle()` and construct Darwin commands with `cleanup=None`. Assert that stop kills only the worker and passes the lifecycle path plus the parsed worker result to `finish_lifecycle()`. Add a mocked Darwin `NonoProcessRunner.start()` test that asserts no `SATYRN_NONO_CGROUP` environment entry, no tracker factory call, the lifecycle path on `RunningNonoCommand`, and safe failed-start cleanup with `cleanup=None`. Assert these caller outcomes:

```python
# Successful lifecycle, explicit stop, no result: 137.
# Successful lifecycle, timeout: 124.
# LifecycleError on normal exit or timeout: 125 with cleanup_error, never an exception from wait().
# A worker kill or reap error does not skip finish_lifecycle().
```

- [ ] **Step 2: Run the new runner tests and confirm RED**

Run the focused runner tests.
Expected: failures because the runner still requires a Darwin tracker and has no lifecycle integration.

- [ ] **Step 3: Replace Darwin tracker use in the runner**

Return `CommandCgroup` on Linux and `None` on Darwin from platform cleanup creation. Guard every optional cleanup use: `worker_environment()`, `_kill_cleanup()`, `_cleanup_failed_start()`, and `_drain_cleanup()` must accept or avoid `None`. Do not call `attach_worker()` or `start_monitoring()`. On Darwin, kill and reap only the worker, then await `finish_lifecycle(lifecycle_dir / "status.json", self._worker_result())`. Record `LifecycleError` through `_record_cleanup_error()` so `wait()` returns 125 rather than raising. On Linux, preserve the existing kill, reap, wait, and remove order.

- [ ] **Step 4: Remove tracker-only contracts and rename shared symbols**

Delete `darwin.py` and its tracker tests. In the same change, remove its import and the Darwin branch from `cgroup.py`, and remove the Darwin dispatch test from `tests/test_nono_cgroup.py`. Task 5 owns the replacement profile routing test.

Remove `owns_worker_kill`, `attach_worker`, and `start_monitoring` from `CommandCleanup` and `CommandCgroup`. Rename shared process symbols to `cleanup`, `_kill_cleanup`, `_finish_cleanup`, `_drain_cleanup`, and `_CLEANUP_TIMEOUT_SECONDS`. Update `CommandCleanup`, `RunningNonoCommand`, and `stop()` docstrings so they do not describe every backend as a cgroup. Keep the Linux timeout value at 2.0 and preserve PR #79's narrow pidfd type boundaries.

- [ ] **Step 5: Update test doubles and remove obsolete seams**

Remove tracker-only fake methods and tests that only exercised those seams. Retain real Linux behavior proof and the new lifecycle tests. Update `tests/test_nono_darwin.py` so it contains only runner or real integration coverage that still has value.

- [ ] **Step 6: Run the Nono suite and commit**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_process.py tests/test_nono_worker.py tests/test_nono_lifecycle.py tests/test_nono_cgroup.py -q`
Expected: PASS, with no `DarwinCommandTree` import or tracker test remaining.

```bash
git add src/satyrn_evals/nono tests/test_nono_process.py tests/test_nono_worker.py tests/test_nono_cgroup.py tests/test_nono_darwin.py tests/nono_process_helpers.py
git commit -m "feat(nono): delegate macOS cleanup to the supervisor"
```

### Task 5: Replace the macOS Preflight Probe

**Files:**
- Modify: `src/satyrn_evals/nono/profile.py`
- Modify: `src/satyrn_evals/nono/lifecycle.py`
- Test: `tests/test_nono_profile.py`
- Test: `tests/test_nono_lifecycle.py`

**Interfaces:**
- Produces: `profile._base_capabilities() -> CapabilitySet`, containing the existing read-only base grants and blocked network
- Produces: `probe_darwin_lifecycle(control_root: Path, capabilities: CapabilitySet) -> None`
- Consumes: `read_lifecycle_status()` from Task 3

- [ ] **Step 1: Write failing preflight tests**

Assert that Darwin preflight calls `probe_darwin_lifecycle(host.source_path.parent, capabilities)` and Linux preflight still calls `probe_command_cgroup()`. Remove the old cgroup Darwin dispatch test in Task 4. For the probe itself, mock `sandboxed_exec()` and use a test-owned root below the repository or another non-`/tmp` location. Assert `/usr/bin/true`, `inherit_env=False`, `timeout_secs=5`, a resolved lifecycle path outside `/tmp` and `/private/tmp`, directory mode `0700`, and directory removal on success and failure. Assert that `/tmp` and `/private/tmp` control roots fail closed before `sandboxed_exec()`.

At the capability-construction boundary, assert read grants for `/usr` and `/System/Library` and a blocked network. Assert that exit code 0 plus `succeeded` passes, while exceptions, another exit code, `failed`, malformed status, and timeout raise `CommandCleanupUnavailableError` with the required prefix. Task 7 supplies the real macOS probe proof.

- [ ] **Step 2: Run the preflight tests and confirm RED**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_profile.py tests/test_nono_lifecycle.py -q`
Expected: failures because the old Darwin probe is still selected.

- [ ] **Step 3: Implement base capabilities and the probe**

Build capabilities from `_base_grants()` and call `block_network()`. Do not use an empty capability set. Resolve the supplied control root and reject `/tmp`, `/private/tmp`, and their descendants before any probe starts. Create a unique `0700` probe directory below the safe root, call `sandboxed_exec()`, and require exit code 0 plus final `succeeded`. Remove the probe directory after success and failure. Convert probe faults to `CommandCleanupUnavailableError` with `Safe command cleanup requires macOS 14 or later` at the start of the message.

- [ ] **Step 4: Route preflight by platform**

Call the new probe from `profile.preflight()` on Darwin and retain `probe_command_cgroup()` on Linux. Task 4 already removed the old Darwin import and branch from `cgroup.py`.

- [ ] **Step 5: Run focused tests and commit**

Run the profile, lifecycle, and cgroup tests. Expected: PASS. Leave real probe proof to Task 7's macOS runner.

```bash
git add src/satyrn_evals/nono/profile.py src/satyrn_evals/nono/lifecycle.py tests/test_nono_profile.py tests/test_nono_lifecycle.py
git commit -m "fix(nono): probe the macOS supervisor lifecycle"
```

### Task 6: Repair Process Checks and Add Real macOS Coverage

**Files:**
- Modify: `tests/behavior_matrix.py`
- Create: `tests/test_behavior_matrix.py`
- Modify: `tests/test_nono_darwin.py`
- Modify only if shared helpers are needed: `tests/nono_process_helpers.py`

**Interfaces:**
- Consumes: the real runner, trusted control location, and preflight from Tasks 2 through 5
- Produces: platform-safe `_process_running(pid: int) -> bool`
- Produces: real `DarwinIntegrationTests` selected by Task 7

- [ ] **Step 1: Write failing platform process-check tests**

Patch `os.kill()`, `/proc` reads, and `subprocess.run()` for `/bin/ps`. On Darwin, assert that `os.kill(pid, 0)` is followed by `/bin/ps -o stat= -p <pid>`, never `/proc`. Assert that a `Z...` state returns `False`, another nonempty state returns `True`, and an empty result or command error raises rather than returning `False`. On Linux, retain `/proc` zombie detection. Assert that a `/proc` read error raises or returns `True`, never `False`.

- [ ] **Step 2: Fix `_process_running()` and run its tests**

Use `os.kill(pid, 0)` for existence. On Darwin, query `/bin/ps -o stat= -p <pid>`, return `False` for a state that starts with `Z`, return `True` for another nonempty state, and surface an empty or failed query. Use `/proc` only on Linux for zombie state and surface a `/proc` read error instead of converting it to a stopped result. Run `tests/test_behavior_matrix.py`. Expected: PASS.

- [ ] **Step 3: Add real lifecycle scenarios**

In `DarwinIntegrationTests`, add real Nono tests named and scoped as follows:

- `test_normal_exit_stops_setsid_and_double_forked_descendants`
- `test_timeout_stops_descendants_and_preserves_unrelated`
- `test_external_stop_stops_descendants`
- `test_exclusive_claim_prevents_later_command_start`
- `test_missing_status_after_exit_returns_125`
- `test_verifier_logs_do_not_expose_lifecycle_directory`
- `test_hardware_tmp_grant_does_not_expose_lifecycle_directory`

Use marker files and PID files written by real processes. Place every real-test trial root outside `/tmp` and `/private/tmp`; if the default temporary root would be there, create the trial below a test-owned home or repository directory and remove it afterward.

For early stop, create the real lifecycle directory, call `finish_lifecycle(status_path, None)` so Satyrn exclusively claims `status.json`, and then invoke real `sandboxed_exec()` with the same `lifecycle_dir` and a command that would write a marker. Assert that the fork refuses the later start and the marker never appears. Task 4 separately proves that a runner stop with no worker result returns 137. This composition exercises the barrier without a `SIGSTOP` race or a production test hook.

For missing status, start a real command, wait for its worker result and final supervisor status, remove the status as the host, and require exit code 125 when `wait()` finalizes. For the hardware case, use a dummy model-path file only to construct the profile. Do not start inference.

- [ ] **Step 4: Verify collection on Linux without claiming macOS proof**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_darwin.py --collect-only -q`
Expected: all new tests collect. Darwin-only execution remains skipped on Linux and is not evidence.

- [ ] **Step 5: Commit**

```bash
git add tests/behavior_matrix.py tests/test_behavior_matrix.py tests/test_nono_darwin.py tests/nono_process_helpers.py
git commit -m "test(nono): cover real macOS supervisor cleanup"
```

### Task 7: Add Required Linux and macOS Sandbox CI

**Files:**
- Modify: `.github/workflows/ci.yml`
- Modify: `.github/workflows/site.yml`

**Interfaces:**
- Consumes: all production and test behavior from Tasks 1 through 6
- Produces: required `sandbox` matrix evidence on `ubuntu-latest` and `macos-latest`

- [ ] **Step 1: Add the sandbox matrix job**

Replace the temporary `fork-macos` qualification job with a `sandbox` job using `os: [ubuntu-latest, macos-latest]`, a 60-minute timeout, read-only permissions, commit-pinned actions, and `persist-credentials: false`. Preserve the Task 1 run URL as early fork evidence. Reuse the existing checkout, Nix, and devenv setup. Raise `quality` and `unit` to 60 minutes. Raise the site build to 60 minutes too.

- [ ] **Step 2: Prepare the real host on each matrix leg**

Run `devenv shell -- uv sync --frozen`, then generate `$RUNNER_TEMP/host-profile.json` with `satyrn-evals host-profile`. Set `SATYRN_HOST_PROFILE` to that file and `SATYRN_REAL_NONO=1` for the test step. On Linux, give the runner user a writable delegation for its current cgroup v2 directory. Do not disable cgroup checks or substitute a fake provider.

- [ ] **Step 3: Select real tests without skips**

On Linux, select `tests/test_nono_integration.py::RealNonoTests`. On macOS, select the same class with exactly these deselections, plus `tests/test_nono_darwin.py::DarwinIntegrationTests`:

```text
RealNonoTests::test_a_child_cannot_select_the_host_cleanup_group
RealNonoTests::test_agent_cannot_read_harness_environ
```

Use `set -euo pipefail` and propagate pytest's exit status directly. Require a nonempty JUnit report for each leg, a testcase count greater than zero, and zero `skipped` elements. Fail if the report is absent or empty, collection selects zero tests, pytest fails, or any selected testcase skips. Print the selected test count with the report.

- [ ] **Step 4: Verify workflow syntax and hooks locally**

Run: `devenv shell -- uv run --frozen prek run --files .github/workflows/ci.yml .github/workflows/site.yml --show-diff-on-failure`
Expected: all applicable hooks pass. This verifies configuration only, not sandbox behavior.

- [ ] **Step 5: Commit**

```bash
git add .github/workflows/ci.yml .github/workflows/site.yml
git commit -m "ci(nono): test real sandboxes on Linux and macOS"
```

- [ ] **Step 6: Run the real workflow**

After human confirmation, push the branch. Dispatch `ci.yml` on the feature branch with `gh workflow run`, then use `gh run watch --exit-status`. Expected: `quality`, `unit`, and both `sandbox` matrix legs pass with zero skipped selected tests. Record the run URL and commit. Investigate failures at their platform boundary. Do not bypass a failed preflight or remove a failing assertion.

### Task 8: Update Operator Records and Complete the Cycle Evidence

**Files:**
- Modify: `docs/run-evals.md`
- Modify: `docs/plans/2026-12-27-nono-macos-supervisor-cleanup.md` and move it to `docs/plans/archive/`
- Modify: `zensical.toml`
- Modify: pull request description and review evidence

**Interfaces:**
- Consumes: Linux local results and both CI matrix results
- Produces: operator guidance, an archived plan, and review evidence for #54 and #96

- [ ] **Step 1: Update the operator guide**

State macOS 14 or later, the pinned fork and required host-profile regeneration, supervisor cleanup behavior, all lifecycle limits from the spec, and the implemented cleanup error messages. Replace the old parent-scan limit and old Darwin preflight troubleshooting entry. Include the macOS 14 CI limitation, the lack of a controlling terminal, and the opt-in local macOS real-test command beside the existing Nono test commands.

- [ ] **Step 2: Close the plan record**

Change the plan status to `closed`, add a concise `## Result` with the implementation and evidence links, and move it to `docs/plans/archive/2026-12-27-nono-macos-supervisor-cleanup.md`. Update its Zensical navigation path and all links to it.

- [ ] **Step 3: Commit the documentation and plan closure**

```bash
git add docs/run-evals.md docs/plans zensical.toml
git commit -m "docs(nono): record supervisor cleanup operation"
```

- [ ] **Step 4: Run the complete local gate on the final documentation**

Run these commands in the worktree:

```bash
devenv shell -- uv sync --frozen
devenv shell -- uv run --frozen pytest -q
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
devenv shell -- uv run --frozen zensical build --strict --clean
```

Expected: every command passes. Record counts and skips exactly. Do not count local Darwin skips as macOS evidence.

- [ ] **Step 5: Confirm CI evidence on the final head**

Run the required CI jobs again because the head changed after Task 7. Confirm that both sandbox legs, quality, unit, and the strict site workflow pass on the exact final source commit. Record the run URLs and commit in the pull request.

- [ ] **Step 6: Run the required review loop**

Open or update the pull request with `Closes #54` and `Closes #96`, links to the spec and archived plan, and the exact Linux and macOS evidence. Run the project PR review loop before human review and after every later code change. Record every finding and its outcome in the pull request description.

## Result

Closed on 2026-12-29. Satyrn uses the Nono supervisor for macOS command cleanup
and removes the Satyrn process tracker. The project pins
`nono-py==0.16.0+satyrn.1` at fork commit
`2c7aac518446ea779443a12e84bba98453048411`. On macOS, Satyrn keeps the control
directory and its `lifecycle` directory beside the trusted profile with mode
`0700`, kills only the Python worker, and waits up to six seconds for the
supervisor status. The macOS preflight operates a real sandboxed probe and
fails with `Safe command cleanup requires macOS 14 or later` when the probe
does not pass. Review moved the preflight probe to the actual trial artifacts
directory. Linux cgroup v2, pidfd behavior, and the two-second cleanup
deadline do not change.

Direct evidence:

- The Task 7 CI run
  [52470843702](https://github.com/satyrn-ai/satyrn-evals/actions/runs/52470843702)
  passed `quality`, `unit`, and both `sandbox` matrix legs. The Linux sandbox
  leg passed 15 tests with JUnit 15 selected tests and 0 skipped. The macOS
  sandbox leg passed 20 tests with 2 intentional deselections and JUnit 20
  selected tests and 0 skipped. The unit job passed 672 tests, 26 documented
  skips, and 91 subtests.
- The early fork CI run
  [52380734633](https://github.com/satyrn-ai/satyrn-evals/actions/runs/52380734633)
  passed 8 real fork lifecycle tests at fork commit
  `2c7aac518446ea779443a12e84bba98453048411`.
- The operator guide [run-evals.md](../../run-evals.md) states the macOS 14
  requirement, the pinned fork, the required host-profile regeneration, the
  supervisor behavior, the lifecycle limits, and the cleanup errors.

The pull request description records the final-head CI run, the review
evidence, and `Closes #54` plus `Closes #96`.
