# Darwin command cleanup for Nono

- Status: proposed design
- Date: 2026-12-23
- Issue: [satyrn-evals#49](https://github.com/satyrn-ai/satyrn-evals/issues/49)
- Related: [eval harness design](2026-12-13-eval-harness-design.md),
  [ADR 0002](../adr/0002-pydantic-evals-engine-nono-sandbox.md),
  [operator guide](../run-evals.md), and
  [Darwin Metal path issue #38](https://github.com/satyrn-ai/satyrn-evals/issues/38).

## Purpose

This design lets `satyrn-evals qualify` and `satyrn-evals run` operate the
Nono sandbox on a supported macOS host. Today, the Nono preflight rejects every
Darwin host because command cleanup uses Linux cgroup v2 and Linux pidfds. This
design adds a macOS cleanup backend. The Linux backend and its tests do not
change.

The design keeps the safety rule that a cleanup signal must not go to a reused
numeric process id. It uses a macOS task-name port and an audit token to
identify one process execution. It stops the worker and its process tree,
including descendants that call `setsid`.

## Current state

`probe_command_cgroup()` in `src/satyrn_evals/nono/cgroup.py` raises
`CgroupUnavailableError` on every platform other than Linux. The error text
says that Darwin support is tracked in issue #49. `NonoProcessRunner.start()`
also creates a `CommandCgroup` before it starts the worker. The worker joins
that cgroup through `SATYRN_NONO_CGROUP`.

The Linux path uses kernel cgroup v2 ownership and a pidfd for the worker. A
descendant that calls `setsid` stays in the cgroup. The runner kills the
cgroup, waits until the cgroup is empty, and removes it. The Linux preflight
proves cgroup creation, kill, removal, and pidfd open and close.

The [operator guide](../run-evals.md) tells operators to use a Linux host for
`qualify` and `run`. It says that a Darwin host can operate only the build and
`llama-server --version` checks.

## Goals

1. A supported Darwin host passes the Nono preflight.
2. `satyrn-evals qualify` and `satyrn-evals run` can start and stop a
   sandboxed command on Darwin.
3. Cleanup stops the worker and every descendant in the worker process tree,
   including a descendant that calls `setsid`.
4. Cleanup does not signal an unrelated process when a numeric process id is
   reused, during discovery or during a later signal.
5. Linux cgroup v2 and pidfd behavior and tests do not change.
6. The operator guide and the Darwin preflight error name the macOS
   requirements and remove the Linux-only workaround.

## Non-goals

1. This design does not change the host-profile schema, the model pin, the
   inference pin, the case, or the public record schema.
2. This design does not change the Linux cleanup implementation, its test
   cases, or its error messages.
3. This design does not add a cgroup or pidfd package for macOS.
4. This design does not guarantee cleanup of a process that double-forks and
   reparents to `launchd` before the tracker finds it. The limit is stated in
   this design and in the operator guide.
5. This design does not change the Nono sandbox capability model, the sandbox
   profile, or the agent instruction.

## Approaches

1. Process-tree tracker with audit-token signals. The runner uses macOS
   `libproc` and Mach task information to walk the worker children, hold a
   task-name port and audit token for each process, freeze the tree, kill it,
   and wait for the ports to become dead. This covers `setsid` descendants and
   prevents a signal to a reused numeric process id. It needs no new package
   and no native build. The human partner selected this approach.
2. Process group or session kill. The runner starts the worker in one process
   group and uses a group kill. A descendant that calls `setsid` leaves the
   group, so this approach does not meet goal 3. Rejected.
3. One `launchd` job per command. The runner submits a temporary job and
   removes it for cleanup. A local test showed that `launchctl remove` does not
   stop a child that calls `setsid`. This approach also adds plist and
   `launchd` state to each command. Rejected.

## Design

### Platform selection

Platform selection happens in two places: the preflight and the command
runner.

`probe_command_cgroup()` keeps the Linux probe on Linux. On Darwin it calls a
Darwin probe. On another platform it raises `CgroupUnavailableError` with an
unsupported-platform message. The error class name stays for compatibility
with the Linux path and its tests.

`NonoProcessRunner.start()` creates the platform cleanup object before it
starts the worker. On Linux, this is the existing `CommandCgroup`. It supplies
`SATYRN_NONO_CGROUP` to the worker, and the worker joins the cgroup as it does
at this time. On Darwin, the cleanup object is a command-tree tracker. It
supplies no environment variable to the worker. The worker starts its
sandboxed command without a cgroup step.

The Linux cleanup order stays the same: kill the worker through the pidfd,
kill the cgroup, reap the worker, wait for the cgroup to empty, and remove the
cgroup. The Darwin cleanup object owns the worker stop order because it must
freeze the tree before it kills the worker.

The two objects provide the same cleanup contract to the command runner:
`create`, `kill`, `wait_empty`, and `remove`. The Darwin object also accepts
the started worker process before the runner returns it to the caller. A
platform attribute or method tells the runner whether the cleanup object owns
the worker kill. The Linux object does not own the worker kill.

### Darwin identity

The Darwin backend uses these macOS interfaces through Python `ctypes`:

1. `proc_listchildpids` returns the children of one process id.
2. `proc_pidinfo` returns the parent process id and start time for one process.
3. `task_name_for_pid` returns a task-name port for one same-user process.
4. `task_info` with `TASK_AUDIT_TOKEN` returns the opaque audit token for that
   task-name port.
5. `proc_signal_with_audittoken` sends a signal to one process execution
   identity and returns `ESRCH` when the identity is stale.
6. `mach_port_deallocate` releases a task-name port.

The backend holds a task-name port for each tracked process. The port keeps a
reference to the task object, and a dead task makes the port dead. The backend
queries the current audit token from the port before each signal. This step
makes sure that a later `exec` in the process cannot bypass cleanup. A stale
token or a token for another process execution does not send a signal.

The backend adds a child with an acquire-then-validate sequence. It first
makes sure that the parent port is live and that the parent process id matches
the port. It reads the child with `proc_pidinfo`, then opens the child port
with `task_name_for_pid`, then reads the child again. It stores the child only
when the parent process id matches, the child start time does not change, and
the token names the child process id. If a check fails, the backend releases
the port candidate and examines the tree again on the next pass. The backend
then stores the child port and token. It does not keep a numeric process
group or session for a signal.

### Tracking while the command runs

After the worker starts, the tracker examines the live tracked processes at a
short interval and stores each new child port. This step makes sure that a
direct child that outlives the worker stays in the tracked set after the worker
exits. A direct child that calls `setsid` still has the worker as its parent,
so the tracker can find it before the worker exits.

The monitor runs as a task on the runner event loop. It stops before a wait
step and before `remove` releases ports. The monitor does not run in the
synchronous preflight.

### Stop sequence

The stop sequence runs through one shielded finalizer, as the Linux path does.
A caller cancellation during cleanup does not skip the kill, wait, or port
release.

1. Freeze every live tracked process, starting with the worker. The runner
   stops the worker with `SIGSTOP` before it walks children, so the worker
   cannot add descendants during the walk.
2. Walk the children of every live tracked process. Freeze each new child with
   `SIGSTOP` through its token. Repeat the walk until it finds no new live
   child.
3. Send `SIGKILL` to every tracked process through a current token. Include the
   worker if its port is live.
4. Wait until every task-name port is dead within the cleanup timeout.
5. Release every task-name port and clear the tracked set, but only after
   every port is dead.

If the wait times out or a kill or wait step faults, the backend records the
cleanup error and does not call `remove`. The live task-name ports and tracked
state stay in place, as the failed Linux cgroup stays in place. The backend
releases the ports only after every port is dead.

If a process exits or calls `exec` between discovery and signal, the backend
queries the port again or treats `ESRCH` as an exited process. If the worker
starts and the attach step fails, the runner stops the live subprocess handle
and releases any captured ports. A process handle for an unreaped child is
safe because the operating system cannot reuse that process id before the
runner reaps the child.

On normal completion, timeout, cancellation, and failed start, the runner uses
this same stop sequence. A cleanup fault goes into `cleanup_error`, and the
existing command result rules stay the same.

### Preflight

On Darwin, the preflight makes sure that the required interfaces exist and
work. It starts one short helper process and makes sure that the backend can:

1. Find the helper with `proc_listchildpids`.
2. Get a task-name port and an audit token for the helper.
3. Stop the helper with a token signal.
4. Kill the helper with a token signal and wait for its port to become dead.
5. Release the helper port.

The preflight removes the helper process and releases its port when a fault
occurs. If an interface is absent or a step faults, the preflight raises
`CgroupUnavailableError` with a message that starts with `Safe command cleanup
requires` and names the macOS requirement. The preflight starts no
`qualify` or `run` command after that error.

### Known limit

The tracker finds descendants through the parent-child relation of live
processes. A descendant that calls `setsid` keeps its parent, so the tracker
finds it. A process that double-forks and exits the intermediate parent before
the walk finds the grandchild reparents the grandchild to `launchd`. The
tracker cannot find that process. This case can occur before cleanup starts or
during the freeze-and-walk steps. The Linux cgroup path does not have this gap
because the kernel keeps the process in the cgroup.

This limit is a documented non-goal for this cycle. The operator guide states
that `qualify` and `run` cover descendants that keep a parent link to a live
tracked process, including `setsid` descendants. They do not cover a process
that double-forks and reparents to `launchd` before the tracker finds it.

### Supported hosts

The design sets no macOS version floor. The preflight examines each required
interface at run time and fails before it starts a command when an interface
is absent. The recorded evidence for this cycle is `aarch64-darwin` on the
available Mac. This design makes no `x86_64-darwin` evidence claim.

### Operator guide and error text

The operator guide states the macOS requirement and removes the statement
that Darwin hosts cannot operate `qualify` or `run`. It keeps the Linux
procedure and its cgroup delegation requirement. The troubleshooting table
adds the Darwin preflight messages and removes the Linux-only workaround for a
Darwin host.

Linux preflight and cleanup error messages do not change.

## Test evidence

The Testing Value Gate applies to every new test.

1. Darwin real-process tests use the production backend on this Mac. They
   prove cleanup of a `setsid` descendant without a signal to an unrelated
   process, cleanup after normal completion when the child outlives the worker,
   timeout and cancellation cleanup, and failed start cleanup.
2. Platform dispatch tests prove that Linux selects the Linux backend and
   Darwin selects the Darwin backend without changing Linux expectations.
3. A Darwin preflight test proves that a supported host passes and that a
   missing interface or a failed probe raises the `Safe command cleanup
   requires` error.
4. The real Nono integration row on Darwin proves that a sandboxed command
   starts and stops through `NonoProcessRunner` with the Nono provider. The
   row is opt-in through `SATYRN_REAL_NONO=1`, as it is at this time.
5. The operator guide check is a direct check of the document and its links.
   The quality gate and the unit suite provide the remaining evidence.

The Linux kernel tests stay in place and run on Linux. The Darwin tests skip
on Linux in the same way that the Linux kernel tests skip on Darwin.
