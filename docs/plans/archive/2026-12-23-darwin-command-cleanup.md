# Darwin command cleanup implementation plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use
> superpowers:subagent-driven-development (recommended) or
> superpowers:executing-plans to implement this plan task-by-task. Steps use
> checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a macOS command-tree cleanup backend so `satyrn-evals qualify`
and `satyrn-evals run` operate the Nono sandbox on a supported Darwin host.

**Architecture:** A new Darwin backend tracks the worker task and its
descendants with `libproc` process data, Mach task-name ports, and opaque audit
tokens. A monitor task records children while the command runs. Cleanup freezes
and kills the tracked tree through current audit tokens, waits for the ports to
die, and releases them. Linux keeps the cgroup v2 and pidfd path unchanged.

**Tech Stack:** Python 3.14, `ctypes`, macOS `libproc` and Mach task
interfaces, Nono, asyncio, pytest, Ruff, ty, prek, Zensical.

**Spec:** [Darwin command cleanup for Nono](../../specs/2026-12-23-darwin-command-cleanup-design.md)

- Status: closed
- Date: 2026-12-23
- Issue: [satyrn-evals#49](https://github.com/satyrn-ai/satyrn-evals/issues/49)

## Global Constraints

- Keep the host-profile schema, model pin, inference pin, case, and public
  record schema unchanged.
- Keep Linux cgroup v2 and pidfd behavior unchanged. Do not rewrite Linux
  cleanup expectations. Add only the required platform dispatch updates to the
  existing Linux test files.
- Use macOS process-tree cleanup on Darwin. Do not use Linux cgroups or pidfds
  on Darwin and do not signal a recorded numeric process group or session.
- Hold a task-name port for each tracked process. Query a current audit token
  from the port before each signal. A stale token must not signal another
  process.
- Keep live task ports and tracked state when `wait_empty` times out or a
  cleanup step faults. Do not call `remove` until every port is dead.
- A process that double-forks and reparents to `launchd` before the tracker
  finds it is a documented limit. Do not add a marker-fd or environment-marker
  workaround in this cycle.
- Use simple-english Strict for documentation. Read the
  [documentation language rules](https://github.com/satyrn-ai/satyrn-evals/blob/main/AGENTS.md#documentation-language).
- Apply the [Testing Value Gate](https://github.com/satyrn-ai/satyrn-evals/blob/main/.agents/skills/testing-value-gate/SKILL.md)
  to every new test. Test production cleanup and safety behavior. Use direct
  checks for documentation and static records.
- Keep the two Linux cgroup kernel tests on Linux. Darwin tests skip on Linux
  in the same way. The existing platform-refusal test changes from Darwin to
  FreeBSD because Darwin is now a supported platform.
- Do not operate a real inference trial or claim model evidence in this cycle.
  The opt-in real Nono row proves sandbox start, stop, and descendant cleanup.

## Review Focus

- A child exits and its PID is reused before validation. The backend must
  reject the changed start time or parent and must not signal the unrelated
  process. Test: `test_acquire_rejects_a_reused_pid_identity` in Task 1.
- A tracked descendant calls `exec` after discovery. Cleanup must query a
  current token from the held port and stop the process. Test:
  `test_stop_kills_a_descendant_after_exec` in Task 1.
- Stop begins while the monitor task runs. The monitor must stop before ports
  are released and must not revive the tracked set. Test:
  `test_stop_stops_the_monitor_before_remove` in Task 1.
- A worker exits normally and leaves a direct `setsid` child behind. The
  monitor must keep the child tracked and cleanup must stop it. Test:
  `test_normal_completion_cleans_a_setsid_descendant` in Task 2.
- A preflight signal step faults after it opens a helper port. The probe must
  kill the helper, release the port, and raise an actionable error. Test:
  `test_probe_fault_reaps_the_helper_and_port` in Task 1.

---

### Task 1: Add the Darwin API wrapper and command-tree tracker

**Files:**
- Create: `src/satyrn_evals/nono/cleanup.py`
- Create: `src/satyrn_evals/nono/darwin.py`
- Test: `tests/test_nono_darwin.py`

**Interfaces:**
- Consumes: no earlier task. Uses macOS `proc_listchildpids`,
  `proc_pidinfo`, `task_name_for_pid`, `task_info`, `proc_signal_with_audittoken`,
  `audit_token_to_pid`, and `mach_port_deallocate` through `ctypes`.
- Produces: `CommandCleanupUnavailableError(RuntimeError)` in `cleanup.py`.
- Produces: `CommandCleanup` protocol in `cleanup.py` with `owns_worker_kill:
  bool`, `worker_environment() -> dict[str, str]`, `attach_worker(process:
  asyncio.subprocess.Process) -> None`, `start_monitoring() -> None`, `kill() ->
  None`, `async wait_empty(timeout_seconds: float) -> None`, and `remove() ->
  None`.
- Produces: `DarwinCommandTree` in `darwin.py` with `@classmethod create() ->
  DarwinCommandTree`, `owns_worker_kill` property, `worker_environment()`,
  `attach_worker(process)`, `start_monitoring()`, `scan_once()`, `kill()`,
  `async wait_empty(timeout_seconds)`, and `remove()`.
- Produces: `probe_darwin_command_cleanup() -> None` in `darwin.py`.
- Produces internal seam for tests: `_DarwinApi` protocol methods
  `list_children(pid: int) -> list[int]`, `process_info(pid: int) ->
  _ProcessSnapshot | None` where `_ProcessSnapshot` has `pid`, `ppid`,
  `start_seconds`, and `start_microseconds`, `open_task_port(pid: int) -> int |
  None`, `audit_token(port: int) -> bytes | None`, `token_pid(token: bytes) ->
  int`, `signal_token(token: bytes, signal_number: int) -> int`, and
  `deallocate(port: int) -> None`. `_load_api() -> _DarwinApi` builds the
  `ctypes` implementation.

- [ ] **Step 1: Write failing tests for identity, validation, monitoring, timeout, and probe faults**

Add `tests/test_nono_darwin.py` with a `FakeDarwinApi` test double and these
cases:

```python
def test_acquire_rejects_a_reused_pid_identity() -> None:
    # parent 100 is live; child 900 has ppid 100 and start 1 on the first
    # snapshot, then start 2 on the validation snapshot.
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(fake_process(pid=100))
    tree.scan_once()
    assert fake.signalled_tokens == []
    assert fake.deallocated_ports == [child_port]


async def test_wait_empty_timeout_keeps_ports_and_tracked_state() -> None:
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(fake_process(pid=100))
    tree.kill()
    with pytest.raises(OSError, match="still has processes"):
        await tree.wait_empty(0.05)
    assert fake.deallocated_ports == []
    with pytest.raises(OSError, match="still live"):
        tree.remove()


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
def test_probe_uses_a_real_helper_process() -> None:
    probe_darwin_command_cleanup()


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
async def test_stop_kills_a_descendant_after_exec() -> None:
    # The descendant runs Python, then execs /bin/sleep 60 after its token is
    # recorded. kill/wait_empty/remove must stop it.
    ...
```

Also add these Darwin-only real tests; skip them on Linux:

- `test_stop_kills_a_setsid_descendant_not_an_unrelated_process`: a worker
  spawns a child that calls `os.setsid()` and sleeps. `scan_once` or the
  monitor tracks the child. `kill`, `wait_empty`, and `remove` stop the worker
  and child. An unrelated sleeper stays alive.
- `test_normal_completion_child_stays_tracked`: a worker spawns a `setsid`
  child, writes the child PID, sleeps 0.2 seconds, and exits. The monitor
  records the child before the worker exits. `kill`, `wait_empty`, and `remove`
  stop the child after the worker exits.
- `test_stop_stops_the_monitor_before_remove`: `start_monitoring` starts a
  task. After `kill`, `wait_empty`, and `remove`, `tree._monitor_task` is
  done.
- `test_probe_missing_interface_raises`: patch `_load_api` to raise
  `AttributeError("proc_signal_with_audittoken")`. The error message starts
  with `Safe command cleanup requires macOS process cleanup:` and names the
  symbol.
- `test_probe_fault_reaps_the_helper_and_port`: wrap the real API and make
  `signal_token` raise `OSError("signal denied")`. The probe kills the helper,
  releases the helper port, and raises the `Safe command cleanup requires macOS
  process cleanup:` error.

- [ ] **Step 2: Run the new tests to make sure they fail**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_darwin.py -q`

Expected: FAIL because `satyrn_evals.nono.darwin` and `cleanup.py` do not exist.

- [ ] **Step 3: Implement `cleanup.py` and `darwin.py`**

In `cleanup.py`, define `CommandCleanupUnavailableError` and the
`CommandCleanup` protocol. Use `from __future__ import annotations` and keep
`asyncio` under `TYPE_CHECKING`.

In `darwin.py`, implement the `_DarwinApi` protocol and `_CtypesDarwinApi`
with `ctypes.CDLL` for libSystem, libproc, and libbsm. Parse the audit token as
an opaque 32-byte value. Use `audit_token_to_pid` to validate the token PID and
`proc_signal_with_audittoken` for signals. Map a nonzero result to `OSError`
with the returned errno, except `ESRCH` (3), which means the identity is stale.

Implement `DarwinCommandTree` with these rules:

1. `attach_worker` validates the worker snapshot, port, and token. If the
   worker already exited, it returns without a tracked worker. If validation
   fails, it releases the candidate port and raises
   `CommandCleanupUnavailableError`.
2. `attach_worker` stores the worker only after validation. `owns_worker_kill`
   is true only when the worker is tracked.
3. `scan_once` walks children of live tracked processes. For each child, it
   reads `_ProcessSnapshot`, opens a port, reads a token, and reads the snapshot
   again. It adds the child only when the parent PID, child start time, and
   token PID all match. Otherwise it releases the candidate port.
4. `start_monitoring` creates one asyncio task when a loop is running. The
   task calls `scan_once` every `_MONITOR_SECONDS = 0.02` seconds until
   `_stopping` is set. A monitor error is stored for cleanup to report.
5. `kill` sets `_stopping`, freezes the worker first, then walks and freezes new
   children with `SIGSTOP` until a pass adds no live child. It then sends
   `SIGKILL` to every live tracked process through a current token. `ESRCH`
   means the process is gone. Use `SIGSTOP = 19` and `SIGKILL = 9` from the
   `signal` module.
6. `wait_empty` cancels and awaits the monitor task, then polls the ports until
   every `audit_token` returns `None`. On timeout, raise
   `OSError("The command process tree still has processes: ...")` and keep the
   ports and tracked state.
7. `remove` checks that every port is dead. If any process is live, raise
   `OSError("Cannot remove the command process tree: ...")`. Otherwise
   deallocate every port, clear the tracked set, and mark the tree removed.
8. `probe_darwin_command_cleanup` loads the API, starts one short Python helper
   process, finds it with `list_children(os.getpid())`, opens its port, signals
   `SIGSTOP` and `SIGKILL`, waits for the port to become dead, releases the
   port, and waits for the helper. On a fault, kill the helper with its process
   handle, release any port, and raise `CommandCleanupUnavailableError` with
   the prefix `Safe command cleanup requires macOS process cleanup:`.

- [ ] **Step 4: Run the new tests to make sure they pass**

Run: `devenv shell -- uv run --frozen pytest tests/test_nono_darwin.py -q`

Expected: PASS on this Mac. Tests that require Darwin do not skip.

- [ ] **Step 5: Commit**

```bash
git add src/satyrn_evals/nono/cleanup.py src/satyrn_evals/nono/darwin.py tests/test_nono_darwin.py
git commit -m "feat(nono): add Darwin command-tree cleanup"
```

---

### Task 2: Select the cleanup backend by platform and cover the runner

**Files:**
- Modify: `src/satyrn_evals/nono/cgroup.py`
- Modify: `src/satyrn_evals/nono/process.py`
- Modify: `tests/test_nono_cgroup.py`
- Modify: `tests/test_nono_process.py`
- Modify: `tests/test_nono_darwin.py`
- Modify: `tests/behavior_matrix.py`

**Interfaces:**
- Consumes: `CommandCleanup`, `CommandCleanupUnavailableError`, and
  `DarwinCommandTree` from Task 1.
- Produces: `CgroupUnavailableError` as an alias of
  `CommandCleanupUnavailableError` in `cgroup.py`.
- Produces: `CommandCgroup.owns_worker_kill = False`,
  `CommandCgroup.worker_environment()` returning
  `{COMMAND_CGROUP_ENV: str(self.path)}`, `CommandCgroup.attach_worker(process)`
  with no effect, and `CommandCgroup.start_monitoring()` with no effect.
- Produces: `probe_command_cgroup()` that runs the existing Linux body on
  Linux, calls `probe_darwin_command_cleanup()` on Darwin, and raises
  `Safe command cleanup requires Linux cgroup v2 or macOS process cleanup;
  unsupported platform: <system>` on another platform.
- Produces: `NonoProcessRunner.start()` that creates `CommandCgroup` on Linux
  and `DarwinCommandTree` on Darwin, adds `cleanup.worker_environment()` to the
  worker environment, calls `attach_worker(process)` and `start_monitoring()`,
  opens a pidfd only when `owns_worker_kill` is false, and passes the cleanup
  object through failed-start cleanup and `RunningNonoCommand`.
- Produces: `RunningNonoCommand` that accepts `CommandCleanup` and skips
  `_kill_worker` when `owns_worker_kill` is true. The Linux order stays: kill
  worker, kill cleanup, reap worker, finish cleanup.

- [ ] **Step 1: Write failing tests for dispatch and runner cleanup**

Update `tests/test_nono_cgroup.py`:

```python
def test_probe_refuses_unsupported_hosts_before_opening_a_pidfd(self) -> None:
    with (
        patch("satyrn_evals.nono.cgroup.platform.system", return_value="FreeBSD"),
        patch("satyrn_evals.nono.cgroup.os.pidfd_open", create=True) as open_pidfd,
        self.assertRaisesRegex(CgroupUnavailableError, "unsupported platform"),
    ):
        probe_command_cgroup()
    open_pidfd.assert_not_called()
```

Add a dispatch test:

```python
def test_probe_dispatches_darwin_to_darwin_probe(self) -> None:
    with (
        patch("satyrn_evals.nono.cgroup.platform.system", return_value="Darwin"),
        patch("satyrn_evals.nono.cgroup.probe_darwin_command_cleanup") as probe,
    ):
        probe_command_cgroup()
    probe.assert_called_once_with()
```

Update `tests/test_nono_process.py` `RunnerTests.setUp` to patch
`satyrn_evals.nono.process.platform.system` to `"Linux"`. Keep every existing
Linux assertion unchanged.

Add these tests in `tests/test_nono_darwin.py`:

```python
@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
async def test_normal_completion_cleans_a_setsid_descendant(self) -> None:
    # Use RunningNonoCommand with a real worker that spawns a setsid child,
    # writes the child pid, sleeps 0.2, and exits 0. await wait() returns 0
    # with cleanup_error None and the child is not running.

@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
async def test_timeout_returns_124_and_stops_a_setsid_descendant(self) -> None:
    # Worker spawns a setsid child and sleeps. wait() returns exit_code 124
    # and the child is not running.

@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
async def test_external_cancellation_stops_the_tree(self) -> None:
    # Cancel wait(). CancelledError propagates and the child is not running.

async def test_start_attach_failure_stops_the_worker_and_removes_tree(self) -> None:
    # Patch platform.system Darwin, create_subprocess_exec to FakeWorkerProcess,
    # and DarwinCommandTree.create to a fake tree whose attach_worker raises
    # OSError. start() raises OSError, fake.killed is true, and the tree drain
    # calls kill, wait_empty, and remove.

async def test_real_nono_darwin_cleanup_stops_setsid_descendant(self) -> None:
    # Skip unless Darwin and SATYRN_REAL_NONO == "1". Build a HostProfile with
    # python=(Path(sys.executable), Path(sys.base_prefix)). Write a verifier
    # profile and run a sandboxed Python command that spawns a setsid child,
    # writes its PID below scratch, and exits 0. Result exit_code is 0 and the
    # child is not running.
```

Add a skip to `tests/behavior_matrix.py` on
`test_a_child_cannot_select_the_host_cleanup_group`:

```python
@unittest.skipUnless(
    sys.platform.startswith("linux"), "requires Linux cgroup v2"
)
```

- [ ] **Step 2: Run the focused tests to make sure they fail**

Run:
`devenv shell -- uv run --frozen pytest tests/test_nono_cgroup.py tests/test_nono_process.py tests/test_nono_darwin.py -q`

Expected: FAIL on dispatch and runner cases because the platform selection and
runner cleanup branch do not exist. Existing Linux tests stay green.

- [ ] **Step 3: Implement platform dispatch and runner integration**

In `cgroup.py`, import `CommandCleanupUnavailableError` from `cleanup.py` and
set `CgroupUnavailableError = CommandCleanupUnavailableError`. Keep the Linux
probe body and its messages unchanged. Add the Darwin branch and the
unsupported-platform message to `probe_command_cgroup`. Add the four
`CommandCleanup` methods to `CommandCgroup`.

In `process.py`, add `_create_command_cleanup() -> CommandCleanup` to select
`CommandCgroup.create()` on Linux and `DarwinCommandTree.create()` on Darwin.
Raise `CommandCleanupUnavailableError` for another platform. Add the cleanup
environment through `cleanup.worker_environment()`. After the process starts,
call `cleanup.attach_worker(process)` and `cleanup.start_monitoring()`. Open the
pidfd only when `cleanup.owns_worker_kill` is false. In
`RunningNonoCommand._cleanup`, skip `_kill_worker()` when `owns_worker_kill` is
true and call `_kill_cgroup()` first. Keep the Linux sequence and its shielded
finalizer unchanged.

- [ ] **Step 4: Run the focused tests to make sure they pass**

Run:
`devenv shell -- uv run --frozen pytest tests/test_nono_cgroup.py tests/test_nono_process.py tests/test_nono_darwin.py -q`

Expected: PASS. The Linux assertions run with a mocked Linux platform and the
Darwin real tests pass on this Mac.

- [ ] **Step 5: Run the opt-in real Nono row on this Mac**

Run:
`devenv shell -- env SATYRN_REAL_NONO=1 uv run --frozen pytest tests/test_nono_darwin.py::DarwinIntegrationTests::test_real_nono_darwin_cleanup_stops_setsid_descendant -q`

Expected: PASS. Record the command and result in the plan Result.

- [ ] **Step 6: Commit**

```bash
git add src/satyrn_evals/nono/cgroup.py src/satyrn_evals/nono/process.py tests/test_nono_cgroup.py tests/test_nono_process.py tests/test_nono_darwin.py tests/behavior_matrix.py
git commit -m "feat(nono): select Darwin command cleanup on macOS"
```

---

### Task 3: Update the operator guide and close the cycle records

**Files:**
- Modify: `docs/run-evals.md`
- Modify: `zensical.toml`
- Modify: `docs/plans/2026-12-23-darwin-command-cleanup.md`

**Interfaces:**
- Consumes: the implemented preflight messages and the cleanup behavior from
  Tasks 1 and 2.
- Produces: operator guidance that supports `qualify` and `run` on macOS and a
  closed plan record at `docs/plans/archive/2026-12-23-darwin-command-cleanup.md`.

- [ ] **Step 1: Update the operator guide**

In `docs/run-evals.md`, keep the Linux cgroup requirement and the existing
Linux messages. Replace the statement that a Darwin host cannot operate
`qualify` or `run` with the macOS process-tree requirement. State that
`qualify` and `run` support a supported macOS host and a Linux host.

In `## macOS with Metal`, make the Mac steps operate `host-profile`, `qualify`,
and `run` on the Mac with the Mac host profile. Keep the Linux host procedure as
an alternative where the guide needs it. Add the documented limit: cleanup
covers descendants that keep a parent link to a live tracked process, including
`setsid` descendants, but not a process that double-forks and reparents to
`launchd` before the tracker finds it.

In `## Current limits`, remove the issue #49 Linux-only workaround. Add the
double-fork limit.

In `## Troubleshooting`, add a row for
`Safe command cleanup requires macOS process cleanup: ...`. State that the
Mac lacks a required process cleanup interface or the preflight helper faulted,
and the action is to use a supported macOS host. Keep the Linux rows unchanged.

- [ ] **Step 2: Close the plan and update the site navigation**

Change the plan status to `closed`. Add a `## Result` section with the
commands and results from Tasks 1 and 2, including the opt-in real Nono row.
Move the plan to `docs/plans/archive/2026-12-23-darwin-command-cleanup.md` with
`git mv`.

In `zensical.toml`, add
`specs/2026-12-23-darwin-command-cleanup-design.md` to the Specifications list
and `plans/archive/2026-12-23-darwin-command-cleanup.md` to the Plans list.
Keep the existing entries.

- [ ] **Step 3: Run the full checks**

Run:

```bash
devenv shell -- uv run --frozen pytest
devenv shell -- uv run --frozen prek run --all-files --show-diff-on-failure
devenv shell -- uv run --frozen zensical build --strict --clean
devenv shell -- uv run --frozen python -c 'from satyrn_evals.nono.cgroup import probe_command_cgroup; probe_command_cgroup()'
```

Expected: the unit suite passes, the quality gate passes, the Zensical build
passes with strict mode, and the preflight one-liner exits 0 on this Mac.

- [ ] **Step 4: Commit**

```bash
git add docs/run-evals.md zensical.toml docs/plans/archive/2026-12-23-darwin-command-cleanup.md
git commit -m "docs: document Darwin command cleanup"
```

---

## Self-Review

Spec coverage:

- Goal 1 and preflight: Task 1 probe, Task 2 dispatch, Task 3 guide.
- Goal 2 and runner: Task 2 runner integration and real Nono row.
- Goal 3 and descendants: Task 1 tracker and tests, Task 2 normal completion,
  timeout, and cancellation tests.
- Goal 4 and PID reuse safety: Task 1 fake identity test, acquire-then-validate,
  and current-token signals.
- Goal 5 and Linux behavior: Task 2 preserves Linux methods and order; the
  existing Linux assertions stay except the required unsupported-platform case.
- Goal 6 and guide: Task 3 updates the guide, error row, and limit.
- Non-goals: no schema, pin, case, cgroup, or marker change.
- Test evidence: Task 1 and Task 2 tests cover real process cleanup and the
  opt-in Nono row. Task 3 uses direct checks for documentation and the build.

## Result

The Darwin cleanup backend is implemented and verified on this Mac.

- `devenv shell -- uv run --frozen pytest tests/test_nono_darwin.py -q`:
  21 passed, 1 skipped.
- `devenv shell -- uv run --frozen pytest tests/test_nono_cgroup.py
  tests/test_nono_process.py tests/test_nono_darwin.py -q`: 64 passed, 4
  skipped.
- `devenv shell -- env SATYRN_REAL_NONO=1 uv run --frozen pytest
  tests/test_nono_darwin.py::DarwinIntegrationTests::test_real_nono_darwin_cleanup_stops_setsid_descendant
  -q`: 1 passed.
- `devenv shell -- uv run --frozen pytest -q`: 485 passed, 19 skipped, 26
  subtests passed.
- `devenv shell -- uv run --frozen python -c 'from satyrn_evals.nono.cgroup
  import probe_command_cgroup; probe_command_cgroup()'`: exit 0 on this Mac.
- `devenv shell -- uv run --frozen zensical build --strict --clean`: PASS.
- `devenv shell -- uv run --frozen prek run --all-files
  --show-diff-on-failure`: all hooks pass except `ty check`. The `ty` errors
  are the existing Linux pidfd attribute diagnostics on macOS. `ty check
  --python-platform linux` passes. The CI quality job runs on `ubuntu-latest`.
