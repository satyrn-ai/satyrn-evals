"""Prove Darwin command-tree identity and cleanup boundaries."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections import deque
from collections.abc import Callable
from pathlib import Path
from typing import Any, cast, override
from unittest.mock import patch

import pytest

from satyrn_evals.nono import darwin
from satyrn_evals.nono.cleanup import CommandCleanupUnavailableError
from satyrn_evals.nono.darwin import (
    DarwinCommandTree,
    _ProcessSnapshot,
    probe_darwin_command_cleanup,
)
from satyrn_evals.nono.process import NonoProcessRunner, RunningNonoCommand
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.profile import ProfileRequest
from tests.nono_process_helpers import FakeWorkerProcess

_SLEEPER = "import time; time.sleep(60)"
_SETSID_DESCENDANT = (
    "import os,sys,time; from pathlib import Path; os.setsid(); "
    "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
)
_SPAWN_SETSID = """import subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-c", sys.argv[1], sys.argv[2]])
Path(sys.argv[2]).write_text(str(child.pid))
time.sleep(float(sys.argv[3]))
"""
_SPAWN_AND_EXEC = """import subprocess, sys, time
from pathlib import Path
child_code = (
    "import os,sys,time; from pathlib import Path; "
    "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(0.2); "
    "os.execv('/bin/sleep', ['/bin/sleep', '60'])"
)
child = subprocess.Popen([sys.executable, "-c", child_code, sys.argv[1]])
Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(60)
"""
_RAW_HELPER = """import subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-c", sys.argv[1], sys.argv[2]])
Path(sys.argv[2]).write_text(str(child.pid))
time.sleep(60)
"""
_SPAWN_EXITING_CHILD = """import subprocess, sys, time
from pathlib import Path
child = subprocess.Popen([sys.executable, "-c", "pass"])
Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(60)
"""


def _snapshot(
    pid: int,
    ppid: int,
    start: int = 1,
    status: int = 2,
) -> _ProcessSnapshot:
    return _ProcessSnapshot(
        pid=pid,
        ppid=ppid,
        start_seconds=start,
        start_microseconds=0,
        status=status,
    )


class FakeProcess:
    def __init__(self, pid: int) -> None:
        self.pid = pid


class FakeDarwinApi:
    def __init__(self) -> None:
        self.snapshots: dict[int, deque[_ProcessSnapshot]] = {}
        self.children: dict[int, list[int]] = {}
        self.ports: dict[int, int] = {}
        self.tokens: dict[int, bytes] = {}
        self.token_pids: dict[bytes, int] = {}
        self.signalled_tokens: list[tuple[bytes, int]] = []
        self.deallocated_ports: list[int] = []
        self.signal_error: OSError | None = None
        self.signal_results: list[int] = []
        self.list_children_hook: Callable[[int], None] | None = None

    def add_process(
        self,
        pid: int,
        *,
        ppid: int = 1,
        start: int = 1,
        port: int | None = None,
        token: bytes | None = None,
        snapshots: list[_ProcessSnapshot] | None = None,
    ) -> int | None:
        values = snapshots or [_snapshot(pid, ppid, start)]
        self.snapshots[pid] = deque(values)
        if port is not None:
            self.ports[pid] = port
            selected = token or f"token-{pid}".encode()
            self.tokens[port] = selected
            self.token_pids[selected] = pid
            return port
        return None

    def list_children(self, pid: int) -> list[int]:
        if self.list_children_hook is not None:
            self.list_children_hook(pid)
        return list(self.children.get(pid, []))

    def process_info(self, pid: int) -> _ProcessSnapshot | None:
        values = self.snapshots.get(pid)
        if values is None or len(values) == 0:
            return None
        if len(values) > 1:
            return values.popleft()
        return values[0]

    def open_task_port(self, pid: int) -> int | None:
        return self.ports.get(pid)

    def audit_token(self, port: int) -> bytes | None:
        return self.tokens.get(port)

    def token_pid(self, token: bytes) -> int:
        return self.token_pids[token]

    def signal_token(self, token: bytes, signal_number: int) -> int:
        if self.signal_error is not None:
            raise self.signal_error
        self.signalled_tokens.append((token, signal_number))
        if self.signal_results:
            return self.signal_results.pop(0)
        return 0

    def deallocate(self, port: int) -> None:
        self.deallocated_ports.append(port)
        self.tokens.pop(port, None)


class ScriptedKernelDarwinApi(FakeDarwinApi):
    """Simulate the kernel task-detached exit window over fake process state."""

    def __init__(self) -> None:
        super().__init__()
        self._self_task = 0
        self.empty_port_pids: set[int] = set()
        self.transient_empty_port_pids: set[int] = set()

    def _task_name_for_pid(self, self_task: int, pid: int, port: Any) -> int:
        del self_task
        pointer = ctypes.cast(port, ctypes.POINTER(ctypes.c_uint))
        if pid in self.empty_port_pids:
            pointer.contents.value = 0
            return 0
        if pid in self.transient_empty_port_pids:
            self.transient_empty_port_pids.remove(pid)
            pointer.contents.value = 0
            return 0
        value = self.ports.get(pid)
        if value is None:
            pointer.contents.value = 0
            return 5
        pointer.contents.value = value
        return 0

    @override
    def open_task_port(self, pid: int) -> int | None:
        return darwin._CtypesDarwinApi.open_task_port(cast("Any", self), pid)


def _process_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    result = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    )
    state = result.stdout.strip()
    return bool(state) and not state.startswith("Z")


def test_acquire_rejects_a_reused_pid_identity() -> None:
    fake = FakeDarwinApi()
    fake.add_process(100, ppid=1, start=10, port=1)
    fake.add_process(
        900,
        ppid=100,
        port=2,
        snapshots=[
            _snapshot(900, 100, start=1),
            _snapshot(900, 100, start=2),
        ],
    )
    fake.children[100] = [900]
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    tree.scan_once()

    assert fake.signalled_tokens == []
    assert fake.deallocated_ports == [2]


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
def test_audit_token_pid_uses_the_value_structure() -> None:
    api = darwin._CtypesDarwinApi()
    assert api._audit_token_to_pid.argtypes == [darwin._AuditToken]


def test_dead_port_without_a_task_is_not_a_cleanup_fault() -> None:
    async def run() -> None:
        fake = FakeDarwinApi()
        fake.add_process(100, ppid=1, start=10, port=1)
        tree = DarwinCommandTree(api=fake)
        tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))
        fake.tokens.pop(1)
        fake.snapshots.pop(100)
        fake.ports.pop(100)

        await tree.wait_empty(0.05)
        tree.remove()

        assert fake.deallocated_ports == [1]

    asyncio.run(run())


def test_reacquire_fault_preserves_tracked_state() -> None:
    async def run() -> None:
        fake = FakeDarwinApi()
        fake.add_process(100, ppid=1, start=10, port=1)
        tree = DarwinCommandTree(api=fake)
        tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))
        fake.tokens.pop(1)
        fake.ports.pop(100)

        with pytest.raises(OSError, match="Cannot reacquire"):
            await tree.wait_empty(0.05)

        assert fake.deallocated_ports == []
        with pytest.raises(OSError, match="Cannot reacquire"):
            tree.remove()

    asyncio.run(run())


def test_scan_skips_a_zombie_child() -> None:
    fake = FakeDarwinApi()
    fake.add_process(100, ppid=1, start=10, port=1)
    fake.add_process(900, ppid=100, port=2, snapshots=[_snapshot(900, 100, status=5)])
    fake.children[100] = [900]
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    tree.scan_once()

    assert 900 not in tree._tracked
    assert fake.signalled_tokens == []


def test_kill_fault_can_retry_after_state_is_restored() -> None:
    fake = FakeDarwinApi()
    fake.add_process(100, ppid=1, start=10, port=1)
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))
    fake.tokens.pop(1)
    fake.ports.pop(100)

    with pytest.raises(OSError, match="Cannot reacquire"):
        tree.kill()

    fake.tokens[1] = b"token-100"
    fake.token_pids[b"token-100"] = 100
    fake.ports[100] = 1
    tree.kill()

    assert (b"token-100", signal.SIGKILL) in fake.signalled_tokens


class FailingLookupApi(FakeDarwinApi):
    @override
    def process_info(self, pid: int) -> _ProcessSnapshot | None:
        del pid
        raise OSError("proc denied")


def test_attach_process_lookup_fault_raises_unavailable() -> None:
    fake = FailingLookupApi()
    tree = DarwinCommandTree(api=fake)
    with pytest.raises(CommandCleanupUnavailableError, match="proc denied"):
        tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    assert tree._tracked == {}
    assert not tree.owns_worker_kill


def test_scan_rejects_children_after_parent_pid_is_reused() -> None:
    fake = FakeDarwinApi()
    fake.add_process(100, ppid=1, start=10, port=1)
    fake.add_process(900, ppid=100, start=50, port=2)
    fake.children[100] = [900]
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    def replace_parent(_pid: int) -> None:
        fake.snapshots[100] = deque([_snapshot(100, 1, start=11)])
        fake.tokens.pop(1)
        fake.ports.pop(100)

    fake.list_children_hook = replace_parent
    tree.scan_once()

    assert 900 not in tree._tracked
    assert fake.signalled_tokens == []


def test_scan_tracks_new_child_after_reused_pid() -> None:
    fake = FakeDarwinApi()
    fake.add_process(100, ppid=1, start=10, port=1)
    fake.add_process(900, ppid=100, start=1, port=2)
    fake.children[100] = [900]
    tree = DarwinCommandTree(api=fake)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))
    tree.scan_once()
    assert tree._tracked[900].port == 2

    fake.tokens.pop(2)
    fake.snapshots[900] = deque([_snapshot(900, 100, start=5)])
    fake.ports[900] = 3
    fake.tokens[3] = b"new-900"
    fake.token_pids[b"new-900"] = 900
    tree.scan_once()

    assert tree._tracked[900].port == 3
    assert 2 in fake.deallocated_ports
    tree.kill()
    assert (b"new-900", signal.SIGKILL) in fake.signalled_tokens


def test_wait_empty_timeout_keeps_ports_and_tracked_state() -> None:
    async def run() -> None:
        fake = FakeDarwinApi()
        fake.add_process(100, ppid=1, start=10, port=1)
        tree = DarwinCommandTree(api=fake)
        tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

        tree.kill()
        with pytest.raises(OSError, match="still has processes"):
            await tree.wait_empty(0.05)

        assert fake.deallocated_ports == []
        with pytest.raises(OSError, match="still live"):
            tree.remove()

    asyncio.run(run())


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
def test_probe_uses_a_real_helper_process() -> None:
    probe_darwin_command_cleanup()


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
def test_probe_missing_interface_raises() -> None:
    with (
        patch(
            "satyrn_evals.nono.darwin._load_api",
            side_effect=AttributeError("proc_signal_with_audittoken"),
        ),
        pytest.raises(
            CommandCleanupUnavailableError,
            match=(
                r"Safe command cleanup requires macOS process cleanup: "
                r".*proc_signal_with_audittoken"
            ),
        ),
    ):
        probe_darwin_command_cleanup()


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
def test_probe_fault_reaps_the_helper_and_port() -> None:
    base = darwin._load_api()
    opened_ports: list[int] = []
    opened_pids: list[int] = []
    deallocated: list[int] = []

    class FaultingApi:
        def list_children(self, pid: int) -> list[int]:
            return base.list_children(pid)

        def process_info(self, pid: int) -> _ProcessSnapshot | None:
            return base.process_info(pid)

        def open_task_port(self, pid: int) -> int | None:
            port = base.open_task_port(pid)
            if port is not None:
                opened_ports.append(port)
                opened_pids.append(pid)
            return port

        def audit_token(self, port: int) -> bytes | None:
            return base.audit_token(port)

        def token_pid(self, token: bytes) -> int:
            return base.token_pid(token)

        def signal_token(self, token: bytes, signal_number: int) -> int:
            raise OSError("signal denied")

        def deallocate(self, port: int) -> None:
            deallocated.append(port)
            base.deallocate(port)

    with (
        patch("satyrn_evals.nono.darwin._load_api", return_value=FaultingApi()),
        pytest.raises(
            CommandCleanupUnavailableError,
            match="Safe command cleanup requires macOS process cleanup: signal denied",
        ),
    ):
        probe_darwin_command_cleanup()

    assert opened_ports
    assert deallocated == opened_ports
    assert all(not _process_running(pid) for pid in opened_pids)


async def _wait_for_file(path: Path, timeout_seconds: float = 5) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"file did not appear: {path}")


@unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
class DarwinTreeRealTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes: list[asyncio.subprocess.Process] = []
        self.pids: list[int] = []

    @override
    async def asyncTearDown(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
                await process.wait()
        for pid in self.pids:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        self.temporary.cleanup()

    async def spawn_worker(
        self, code: str, *arguments: str
    ) -> asyncio.subprocess.Process:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            code,
            *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(process)
        return process

    async def spawn_unrelated(self) -> asyncio.subprocess.Process:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _SLEEPER,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(process)
        return process

    async def test_stop_kills_a_setsid_descendant_not_an_unrelated_process(
        self,
    ) -> None:
        unrelated = await self.spawn_unrelated()
        marker = self.root / "descendant.pid"
        worker = await self.spawn_worker(
            _SPAWN_SETSID, _SETSID_DESCENDANT, str(marker), "60"
        )
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        tree.scan_once()

        tree.kill()
        await tree.wait_empty(2)
        tree.remove()

        self.assertFalse(_process_running(worker.pid))
        self.assertFalse(_process_running(spawned))
        self.assertTrue(_process_running(unrelated.pid))

    async def test_normal_completion_child_stays_tracked(self) -> None:
        marker = self.root / "complete.pid"
        worker = await self.spawn_worker(
            _SPAWN_SETSID, _SETSID_DESCENDANT, str(marker), "0.2"
        )
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        self.assertEqual(await asyncio.wait_for(worker.wait(), 5), 0)
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        self.assertTrue(_process_running(spawned))

        tree.kill()
        await tree.wait_empty(2)
        tree.remove()

        self.assertFalse(_process_running(spawned))

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
    async def test_zombie_child_does_not_fail_cleanup(self) -> None:
        marker = self.root / "zombie.pid"
        worker = await self.spawn_worker(_SPAWN_EXITING_CHILD, str(marker))
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        await _wait_for_file(marker)
        child_pid = int(marker.read_text())
        await asyncio.sleep(0.2)

        tree.kill()
        await tree.wait_empty(2)
        tree.remove()

        self.assertFalse(_process_running(worker.pid))
        self.assertFalse(_process_running(child_pid))

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
    async def test_stop_kills_a_descendant_after_exec(self) -> None:
        marker = self.root / "exec.pid"
        worker = await self.spawn_worker(_SPAWN_AND_EXEC, str(marker))
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.scan_once()
        await asyncio.sleep(0.4)

        tree.kill()
        await tree.wait_empty(2)
        tree.remove()

        self.assertFalse(_process_running(spawned))

    async def test_stop_stops_the_monitor_before_remove(self) -> None:
        worker = await self.spawn_worker(_RAW_HELPER, _SLEEPER, str(self.root / "x"))
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        task = tree._monitor_task
        self.assertIsNotNone(task)
        assert task is not None
        self.assertFalse(task.done())

        tree.kill()
        await tree.wait_empty(2)
        tree.remove()

        self.assertTrue(task.done())


class FakeCleanup:
    def __init__(self, *, fail_attach: bool = False) -> None:
        self.owns_worker_kill = False
        self.fail_attach = fail_attach
        self.calls: list[str] = []

    def worker_environment(self) -> dict[str, str]:
        return {}

    def attach_worker(self, process: asyncio.subprocess.Process) -> None:
        self.calls.append("attach")
        if self.fail_attach:
            raise OSError("attach denied")

    def start_monitoring(self) -> None:
        self.calls.append("monitor")

    def kill(self) -> None:
        self.calls.append("kill")

    async def wait_empty(self, timeout_seconds: float) -> None:
        self.calls.append("wait_empty")

    def remove(self) -> None:
        self.calls.append("remove")


class FakeOwnedCleanup:
    def __init__(self, process: FakeWorkerProcess, *, fail_kill: bool = False) -> None:
        self.process = process
        self.fail_kill = fail_kill
        self.calls: list[str] = []

    @property
    def owns_worker_kill(self) -> bool:
        return True

    def worker_environment(self) -> dict[str, str]:
        return {}

    def attach_worker(self, process: asyncio.subprocess.Process) -> None:
        self.calls.append("attach")

    def start_monitoring(self) -> None:
        self.calls.append("monitor")

    def kill(self) -> None:
        self.calls.append("kill")
        if self.fail_kill:
            raise OSError("kill denied")
        if self.process.returncode is None:
            self.process.finish(-9)

    async def wait_empty(self, timeout_seconds: float) -> None:
        self.calls.append("wait_empty")

    def remove(self) -> None:
        self.calls.append("remove")


def _control_request(root: Path, timeout_seconds: float = 5) -> CommandRequest:
    control = root / "control"
    control.mkdir(exist_ok=True)
    (control / "result.json").touch()
    return CommandRequest(
        argv=(sys.executable, "-c", "pass"),
        cwd=root,
        env={},
        profile_path=root / "profile.json",
        stdout_path=control / "stdout.log",
        stderr_path=control / "stderr.log",
        timeout_seconds=timeout_seconds,
    )


class DarwinRunnerIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes: list[asyncio.subprocess.Process] = []
        self.pids: list[int] = []

    @override
    async def asyncTearDown(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    process.kill()
                await process.wait()
        for pid in self.pids:
            with contextlib.suppress(ProcessLookupError):
                os.kill(pid, signal.SIGKILL)
        self.temporary.cleanup()

    async def spawn_worker(
        self, code: str, *arguments: str
    ) -> asyncio.subprocess.Process:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            code,
            *arguments,
            stdout=asyncio.subprocess.DEVNULL,
            stderr=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(process)
        return process

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
    async def test_normal_completion_cleans_a_setsid_descendant(self) -> None:
        marker = self.root / "normal.pid"
        worker = await self.spawn_worker(
            _SPAWN_SETSID, _SETSID_DESCENDANT, str(marker), "0.2"
        )
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        request = _control_request(self.root)
        control = Path(request.stdout_path).parent
        (control / "result.json").write_text('{"exit_code": 0}')

        running = RunningNonoCommand(worker, request, control, tree, None)
        result = await running.wait()

        self.assertEqual(result.exit_code, 0, result.cleanup_error)
        self.assertIsNone(result.cleanup_error)
        self.assertFalse(_process_running(spawned))

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
    async def test_timeout_returns_124_and_stops_a_setsid_descendant(self) -> None:
        marker = self.root / "timeout.pid"
        worker = await self.spawn_worker(
            _SPAWN_SETSID, _SETSID_DESCENDANT, str(marker), "60"
        )
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        request = _control_request(self.root, timeout_seconds=0.1)

        running = RunningNonoCommand(
            worker, request, Path(request.stdout_path).parent, tree, None
        )
        result = await running.wait()

        self.assertEqual(result.exit_code, 124, result.cleanup_error)
        self.assertIsNone(result.cleanup_error)
        self.assertFalse(_process_running(spawned))

    @unittest.skipUnless(sys.platform == "darwin", "requires Darwin")
    async def test_external_cancellation_stops_the_tree(self) -> None:
        marker = self.root / "cancel.pid"
        worker = await self.spawn_worker(
            _SPAWN_SETSID, _SETSID_DESCENDANT, str(marker), "60"
        )
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.pids.append(spawned)
        tree = DarwinCommandTree.create()
        tree.attach_worker(worker)
        tree.start_monitoring()
        request = _control_request(self.root, timeout_seconds=30)
        running = RunningNonoCommand(
            worker, request, Path(request.stdout_path).parent, tree, None
        )
        task = asyncio.create_task(running.wait())
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertFalse(_process_running(spawned))

    async def test_start_skips_pidfd_on_darwin_when_worker_is_already_gone(
        self,
    ) -> None:
        fake = FakeWorkerProcess()
        cleanup = FakeCleanup()
        request = CommandRequest(
            argv=(sys.executable, "-c", "pass"),
            cwd=self.root,
            env={},
            profile_path=self.root / "profile.json",
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=5,
        )
        with (
            patch("satyrn_evals.nono.process.platform.system", return_value="Darwin"),
            patch(
                "satyrn_evals.nono.process.DarwinCommandTree.create",
                return_value=cleanup,
            ),
            patch(
                "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
                return_value=fake,
            ),
            patch(
                "satyrn_evals.nono.process._open_worker_pidfd",
                side_effect=AssertionError("pidfd called on Darwin"),
            ) as open_pidfd,
        ):
            running = await NonoProcessRunner().start(request)
            await running.stop()
        open_pidfd.assert_not_called()

    async def test_start_attach_failure_stops_the_worker_and_removes_tree(self) -> None:
        fake = FakeWorkerProcess()
        cleanup = FakeCleanup(fail_attach=True)
        with (
            patch("satyrn_evals.nono.process.platform.system", return_value="Darwin"),
            patch(
                "satyrn_evals.nono.process.DarwinCommandTree.create",
                return_value=cleanup,
            ),
            patch(
                "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
                return_value=fake,
            ),
            self.assertRaisesRegex(OSError, "attach denied"),
        ):
            await NonoProcessRunner().start(
                CommandRequest(
                    argv=(sys.executable, "-c", "pass"),
                    cwd=self.root,
                    env={},
                    profile_path=self.root / "profile.json",
                    stdout_path=self.root / "stdout.log",
                    stderr_path=self.root / "stderr.log",
                    timeout_seconds=5,
                )
            )
        self.assertTrue(fake.killed)
        self.assertIn("kill", cleanup.calls)
        self.assertIn("wait_empty", cleanup.calls)
        self.assertIn("remove", cleanup.calls)

    async def test_running_command_defers_worker_kill_to_cleanup(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        cleanup = FakeOwnedCleanup(fake)
        request = _control_request(self.root, timeout_seconds=1)
        running = RunningNonoCommand(
            cast("asyncio.subprocess.Process", fake),
            request,
            Path(request.stdout_path).parent,
            cleanup,
            None,
        )
        await running.stop()
        self.assertFalse(fake.killed)
        self.assertEqual(fake.returncode, -9)
        self.assertIn("kill", cleanup.calls)

    async def test_running_command_kills_worker_handle_when_owned_kill_faults(
        self,
    ) -> None:
        fake = FakeWorkerProcess(hang=True)
        cleanup = FakeOwnedCleanup(fake, fail_kill=True)
        request = _control_request(self.root, timeout_seconds=1)
        running = RunningNonoCommand(
            cast("asyncio.subprocess.Process", fake),
            request,
            Path(request.stdout_path).parent,
            cleanup,
            None,
        )

        await running.stop()

        self.assertTrue(fake.killed)
        self.assertEqual(fake.returncode, -9)


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("SATYRN_REAL_NONO") == "1",
    "requires Darwin and SATYRN_REAL_NONO=1",
)
class DarwinIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @override
    async def asyncSetUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.verifier = self.trial / "verifier"
        self.scratch = self.trial / "scratch"
        for path in (self.workspace, self.verifier, self.scratch):
            path.mkdir(parents=True, exist_ok=True)
        for name in ("logs", "results", "tmp"):
            (self.verifier / name).mkdir()
        self.profile = self.trial / "verifier.json"
        host = HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0")},
            inference_executable=Path(sys.executable),
            inference_package_revision="b9190+test",
            toolchain_paths={
                "pi": (Path(sys.executable),),
                "python": (Path(sys.executable), Path(sys.base_prefix)),
                "llama.cpp": (Path(sys.executable),),
                "shell": (Path("/bin/sh"),),
            },
            source_path=Path(__file__),
        )
        self.host = host

    @override
    async def asyncTearDown(self) -> None:
        self.temporary.cleanup()

    async def test_real_nono_darwin_cleanup_stops_setsid_descendant(self) -> None:
        from satyrn_evals.nono.provider import NonoProvider

        provider = NonoProvider(self.host)
        provider.preflight()
        provider.write_profile(
            ProfileRequest(
                phase="verifier",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=self.verifier,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
            ),
            self.profile,
        )
        marker = self.scratch / "real-child.pid"
        code = (
            "import subprocess,sys,time\n"
            "from pathlib import Path\n"
            "child=subprocess.Popen([sys.executable,'-c',sys.argv[2],sys.argv[1]])\n"
            "while not Path(sys.argv[1]).exists(): time.sleep(0.01)\n"
        )
        request = CommandRequest(
            argv=(
                sys.executable,
                "-c",
                code,
                str(marker),
                _SETSID_DESCENDANT,
            ),
            cwd=self.workspace,
            env={"PATH": os.environ.get("PATH", "")},
            profile_path=self.profile,
            stdout_path=self.verifier / "logs" / "stdout.log",
            stderr_path=self.verifier / "logs" / "stderr.log",
            timeout_seconds=10,
        )
        result = await NonoProcessRunner().run(request)
        self.assertEqual(result.exit_code, 0, result.cleanup_error)
        self.assertIsNone(result.cleanup_error)
        await _wait_for_file(marker)
        child_pid = int(marker.read_text())
        self.assertFalse(_process_running(child_pid))


def test_scan_ignores_task_port_emptied_during_exit_and_kills_live_sibling() -> None:
    api = ScriptedKernelDarwinApi()
    api.add_process(100, ppid=1, start=10, port=1)
    api.add_process(900, ppid=100, start=20)
    api.add_process(901, ppid=100, start=30, port=3)
    api.empty_port_pids.add(900)
    api.children[100] = [900, 901]
    tree = DarwinCommandTree(api=api)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    tree.scan_once()

    assert 900 not in tree._tracked
    assert tree._tracked[901].port == 3
    tree.kill()
    assert (b"token-901", signal.SIGKILL) in api.signalled_tokens
    assert (b"token-100", signal.SIGKILL) in api.signalled_tokens


def test_scan_retries_empty_task_port_for_a_live_controllable_child() -> None:
    api = ScriptedKernelDarwinApi()
    api.add_process(100, ppid=1, start=10, port=1)
    api.add_process(900, ppid=100, start=20, port=2)
    api.transient_empty_port_pids.add(900)
    api.children[100] = [900]
    tree = DarwinCommandTree(api=api)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))

    tree.scan_once()

    assert tree._tracked[900].port == 2
    tree.kill()
    assert (b"token-900", signal.SIGKILL) in api.signalled_tokens


def test_kill_tolerates_tracked_process_that_detached_during_exit() -> None:
    api = ScriptedKernelDarwinApi()
    api.add_process(100, ppid=1, start=10, port=1)
    tree = DarwinCommandTree(api=api)
    tree.attach_worker(cast("asyncio.subprocess.Process", FakeProcess(100)))
    api.tokens.pop(1)
    api.empty_port_pids.add(100)

    tree.kill()
    tree.remove()

    assert api.signalled_tokens == []
    assert api.deallocated_ports == [1]


def test_empty_task_port_for_exited_process_is_none() -> None:
    api = cast("Any", object.__new__(darwin._CtypesDarwinApi))
    api._self_task = 0

    def empty_port(self_task: int, pid: int, port: Any) -> int:
        pointer = ctypes.cast(port, ctypes.POINTER(ctypes.c_uint))
        pointer.contents.value = 0
        return 0

    api._task_name_for_pid = empty_port
    api.process_info = lambda _pid: None
    assert api.open_task_port(12345) is None
    api.process_info = lambda _pid: _snapshot(12345, 1, status=2)
    with pytest.raises(OSError, match="empty port"):
        api.open_task_port(12345)
