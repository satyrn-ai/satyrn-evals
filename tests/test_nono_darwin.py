"""Prove Darwin command-tree identity and cleanup boundaries."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections import deque
from pathlib import Path
from typing import cast, override
from unittest.mock import patch

import pytest

from satyrn_evals.nono import darwin
from satyrn_evals.nono.cleanup import CommandCleanupUnavailableError
from satyrn_evals.nono.darwin import (
    DarwinCommandTree,
    _ProcessSnapshot,
    probe_darwin_command_cleanup,
)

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


def _snapshot(
    pid: int,
    ppid: int,
    start: int = 1,
) -> _ProcessSnapshot:
    return _ProcessSnapshot(
        pid=pid,
        ppid=ppid,
        start_seconds=start,
        start_microseconds=0,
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
