"""Prove command cgroup ownership and kernel cleanup boundaries."""

from __future__ import annotations

import asyncio
import contextlib
import os
import signal
import sys
import tempfile
import time
import unittest
from collections.abc import Generator
from pathlib import Path
from typing import TYPE_CHECKING, cast, override

if TYPE_CHECKING:
    from collections.abc import Callable
from unittest.mock import Mock, patch

from satyrn_evals.nono.cgroup import (
    CgroupUnavailableError,
    CommandCgroup,
    join_command_cgroup,
    probe_command_cgroup,
)
from satyrn_evals.nono.process import RunningNonoCommand
from satyrn_evals.sandbox.process import CommandRequest

_SETSID_DESCENDANT_CODE = (
    "import os,sys,time; from pathlib import Path; os.setsid(); "
    "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
)
_JOIN_AND_SPAWN_DESCENDANT = f"""
import subprocess, sys, time
from pathlib import Path
from satyrn_evals.nono.cgroup import join_command_cgroup
join_command_cgroup(Path(sys.argv[1]))
child = subprocess.Popen([sys.executable, "-c", {_SETSID_DESCENDANT_CODE!r}, sys.argv[2]])
Path(sys.argv[3]).write_text(str(child.pid))
time.sleep(float(sys.argv[4]))
"""
_JOIN_AFTER_GATE = f"""
import os, subprocess, sys, time
from pathlib import Path
from satyrn_evals.nono.cgroup import join_command_cgroup
cgroup = Path(sys.argv[1])
ready = Path(sys.argv[2])
gate = Path(sys.argv[3])
marker = Path(sys.argv[4])
pid_file = Path(sys.argv[5])
if not cgroup.is_dir():
    raise SystemExit("missing command cgroup")
ready.write_text(str(os.getpid()))
while not gate.exists():
    time.sleep(0.01)
join_command_cgroup(cgroup)
child = subprocess.Popen([sys.executable, "-c", {_SETSID_DESCENDANT_CODE!r}, str(marker)])
pid_file.write_text(str(child.pid))
time.sleep(60)
"""


@contextlib.contextmanager
def _linux_probe_pidfd(
    *,
    open_error: OSError | None = None,
    close_error: OSError | None = None,
) -> Generator[tuple[Mock, Mock, Mock]]:
    """Simulate the Linux platform, pidfd, and signal probe on any host."""
    with (
        patch("satyrn_evals.nono.cgroup.platform.system", return_value="Linux"),
        patch(
            "satyrn_evals.nono.cgroup.os.pidfd_open",
            return_value=77,
            side_effect=open_error,
            create=True,
        ) as open_pidfd,
        patch(
            "satyrn_evals.nono.cgroup.os.close",
            side_effect=close_error,
        ) as close_pidfd,
        patch(
            "satyrn_evals.nono.cgroup.signal.pidfd_send_signal",
            create=True,
        ) as send_pidfd_signal,
    ):
        assert getattr(signal, "pidfd_send_signal", None) is send_pidfd_signal
        yield open_pidfd, close_pidfd, send_pidfd_signal


def _open_pidfd(pid: int) -> int:
    """Open one Linux pidfd through the platform-specific os member."""
    open_pidfd = cast(
        "Callable[[int], int]",
        getattr(os, "pidfd_open"),  # noqa: B009 - Linux-only os member on Darwin
    )
    return open_pidfd(pid)


def _process_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    try:
        stat = Path(f"/proc/{pid}/stat").read_text()
        return stat.rsplit(")", 1)[1].split()[0] != "Z"
    except OSError, IndexError:
        return False


async def _wait_for_file(path: Path, timeout_seconds: float = 5) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"file did not appear: {path}")


class FakeProbeCgroup(CommandCgroup):
    """Record the probe calls without writing host cgroup files."""

    def __init__(
        self,
        path: Path,
        fail_kill: str | None = None,
        fail_remove: str | None = None,
    ) -> None:
        super().__init__(path)
        self.killed = False
        self.removed = False
        self.fail_kill = fail_kill
        self.fail_remove = fail_remove

    @override
    def kill(self) -> None:
        self.killed = True
        if self.fail_kill is not None:
            raise OSError(self.fail_kill)

    @override
    def remove(self) -> None:
        if self.fail_remove is not None:
            raise OSError(self.fail_remove)
        self.removed = True


class CommandCgroupProtocolTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_join_writes_own_pid_to_cgroup_procs(self) -> None:
        join_command_cgroup(self.root)
        self.assertEqual((self.root / "cgroup.procs").read_text(), f"{os.getpid()}\n")

    def test_kill_writes_cgroup_kill(self) -> None:
        CommandCgroup(self.root).kill()
        self.assertEqual((self.root / "cgroup.kill").read_text(), "1\n")

    async def test_wait_empty_reports_remaining_processes(self) -> None:
        (self.root / "cgroup.procs").write_text("123\n456\n")
        (self.root / "cgroup.events").write_text("populated 1\nfrozen 0\n")
        with self.assertRaisesRegex(OSError, "123"):
            await CommandCgroup(self.root).wait_empty(0.05)

    async def test_wait_empty_reports_a_populated_cgroup(self) -> None:
        (self.root / "cgroup.procs").write_text("")
        (self.root / "cgroup.events").write_text("populated 1\nfrozen 0\n")

        with self.assertRaisesRegex(OSError, "still populated"):
            await CommandCgroup(self.root).wait_empty(0.05)

    async def test_wait_empty_waits_for_unpopulated_events_after_procs_clear(
        self,
    ) -> None:
        (self.root / "cgroup.procs").write_text("")
        events = self.root / "cgroup.events"
        events.write_text("populated 1\nfrozen 0\n")

        async def clear_events() -> None:
            await asyncio.sleep(0.02)
            events.write_text("populated 0\nfrozen 0\n")

        clearer = asyncio.create_task(clear_events())
        await CommandCgroup(self.root).wait_empty(2)
        await clearer

    async def test_wait_empty_polls_without_blocking_the_event_loop(self) -> None:
        procs = self.root / "cgroup.procs"
        procs.write_text("123\n")

        async def clear() -> None:
            await asyncio.sleep(0.02)
            procs.write_text("")

        clearer = asyncio.create_task(clear())
        await CommandCgroup(self.root).wait_empty(2)
        await clearer

    def test_remove_removes_the_cgroup_directory(self) -> None:
        CommandCgroup(self.root).remove()
        self.assertFalse(self.root.exists())

    def test_unwritable_delegation_reports_an_actionable_error(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.cgroup._current_cgroup_directory",
                return_value=self.root,
            ),
            patch.object(Path, "mkdir", side_effect=PermissionError("denied")),
            self.assertRaisesRegex(CgroupUnavailableError, "cgroup v2 delegation"),
        ):
            CommandCgroup.create()

    def test_probe_kills_and_removes_its_cgroup(self) -> None:
        cgroup = FakeProbeCgroup(self.root / "probe")
        with (
            _linux_probe_pidfd() as (open_pidfd, close_pidfd, _send_pidfd_signal),
            patch.object(CommandCgroup, "create", return_value=cgroup),
        ):
            probe_command_cgroup()
        open_pidfd.assert_called_once_with(os.getpid())
        close_pidfd.assert_called_once_with(77)
        self.assertTrue(cgroup.killed)
        self.assertTrue(cgroup.removed)

    def test_probe_reports_a_pidfd_fault(self) -> None:
        with (
            _linux_probe_pidfd(open_error=OSError("pidfd denied")),
            patch.object(CommandCgroup, "create") as create,
            self.assertRaisesRegex(
                CgroupUnavailableError, "cannot open a pidfd: pidfd denied"
            ),
        ):
            probe_command_cgroup()
        create.assert_not_called()

    def test_probe_reports_a_pidfd_close_fault(self) -> None:
        with (
            _linux_probe_pidfd(close_error=OSError("close denied")),
            patch.object(CommandCgroup, "create") as create,
            self.assertRaisesRegex(
                CgroupUnavailableError, "cannot close a pidfd: close denied"
            ),
        ):
            probe_command_cgroup()
        create.assert_not_called()

    def test_probe_removes_its_cgroup_when_kill_fails(self) -> None:
        cgroup = FakeProbeCgroup(self.root / "probe", fail_kill="kill denied")
        with (
            _linux_probe_pidfd(),
            patch.object(CommandCgroup, "create", return_value=cgroup),
            self.assertRaisesRegex(CgroupUnavailableError, "kill denied"),
        ):
            probe_command_cgroup()
        self.assertTrue(cgroup.killed)
        self.assertTrue(cgroup.removed)

    def test_probe_preserves_kill_fault_when_remove_also_fails(self) -> None:
        cgroup = FakeProbeCgroup(
            self.root / "probe",
            fail_kill="kill denied",
            fail_remove="busy",
        )
        with (
            _linux_probe_pidfd(),
            patch.object(CommandCgroup, "create", return_value=cgroup),
            self.assertRaisesRegex(CgroupUnavailableError, "kill denied"),
        ):
            probe_command_cgroup()

    def test_probe_reports_a_remove_fault(self) -> None:
        cgroup = FakeProbeCgroup(self.root / "probe", fail_remove="busy")
        with (
            _linux_probe_pidfd(),
            patch.object(CommandCgroup, "create", return_value=cgroup),
            self.assertRaisesRegex(
                CgroupUnavailableError, "cannot own its cgroup .*: busy"
            ),
        ):
            probe_command_cgroup()

    def test_probe_refuses_unsupported_hosts_before_opening_a_pidfd(self) -> None:
        with (
            patch("satyrn_evals.nono.cgroup.platform.system", return_value="FreeBSD"),
            patch(
                "satyrn_evals.nono.cgroup.os.pidfd_open",
                create=True,
            ) as open_pidfd,
            self.assertRaisesRegex(CgroupUnavailableError, "unsupported platform"),
        ):
            probe_command_cgroup()
        open_pidfd.assert_not_called()


@unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux pidfds")
class CommandCgroupKernelTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes: list[asyncio.subprocess.Process] = []

    @override
    async def asyncTearDown(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
                await process.wait()
        self.temporary.cleanup()

    def new_cgroup(self) -> CommandCgroup:
        try:
            return CommandCgroup.create()
        except CgroupUnavailableError as error:
            self.skipTest(str(error))

    async def spawn_sleeper(self) -> asyncio.subprocess.Process:
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            "import time; time.sleep(30)",
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(process)
        return process

    def request(self) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "sleep"),
            cwd=self.root,
            env={},
            profile_path=self.root / "profile.json",
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=5,
        )

    async def test_stop_kills_a_setsid_descendant_not_an_unrelated_process(
        self,
    ) -> None:
        cgroup = self.new_cgroup()
        unrelated = await self.spawn_sleeper()
        marker = self.root / "descendant.started"
        pid_file = self.root / "descendant.pid"
        worker = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _JOIN_AND_SPAWN_DESCENDANT,
            str(cgroup.path),
            str(marker),
            str(pid_file),
            "60",
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(worker)
        await _wait_for_file(marker)
        await _wait_for_file(pid_file)
        spawned = int(marker.read_text())
        self.assertEqual(int(pid_file.read_text()), spawned)
        self.assertTrue(_process_running(spawned))
        pidfd = _open_pidfd(worker.pid)
        running = RunningNonoCommand(worker, self.request(), self.root, cgroup, pidfd)

        with (
            patch("os.kill", side_effect=AssertionError("numeric process kill")),
            patch("os.killpg", side_effect=AssertionError("numeric group kill")),
        ):
            await running.stop()

        self.assertFalse(_process_running(worker.pid))
        self.assertFalse(_process_running(spawned))
        self.assertTrue(_process_running(unrelated.pid))
        self.assertFalse(cgroup.path.exists())

    async def test_normal_completion_leaves_a_setsid_descendant_for_stop(
        self,
    ) -> None:
        cgroup = self.new_cgroup()
        marker = self.root / "complete.started"
        worker = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _JOIN_AND_SPAWN_DESCENDANT,
            str(cgroup.path),
            str(marker),
            str(self.root / "complete.pid"),
            "0.2",
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(worker)
        pidfd = _open_pidfd(worker.pid)
        await _wait_for_file(marker)
        spawned = int(marker.read_text())
        self.assertEqual(await asyncio.wait_for(worker.wait(), 5), 0)
        self.assertTrue(_process_running(spawned))
        running = RunningNonoCommand(worker, self.request(), self.root, cgroup, pidfd)

        await running.stop()

        self.assertFalse(_process_running(spawned))
        self.assertFalse(cgroup.path.exists())

    async def test_stop_before_join_prevents_late_descendants(self) -> None:
        cgroup = self.new_cgroup()
        unrelated = await self.spawn_sleeper()
        ready = self.root / "worker.ready"
        gate = self.root / "worker.gate"
        marker = self.root / "late.started"
        pid_file = self.root / "late.pid"
        worker = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            _JOIN_AFTER_GATE,
            str(cgroup.path),
            str(ready),
            str(gate),
            str(marker),
            str(pid_file),
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        self.processes.append(worker)
        await _wait_for_file(ready)
        self.assertEqual(int(ready.read_text()), worker.pid)
        self.assertTrue(_process_running(worker.pid))
        self.assertEqual(cgroup.process_ids(), [])
        pidfd = _open_pidfd(worker.pid)
        running = RunningNonoCommand(worker, self.request(), self.root, cgroup, pidfd)

        with (
            patch("os.kill", side_effect=AssertionError("numeric process kill")),
            patch("os.killpg", side_effect=AssertionError("numeric group kill")),
        ):
            await running.stop()

        self.assertEqual(worker.returncode, -signal.SIGKILL)
        self.assertFalse(_process_running(worker.pid))
        self.assertFalse(cgroup.path.exists())
        # Release the gate after stop. The live worker was poised to call the
        # production join and spawn a setsid descendant if it had survived.
        gate.write_text("go")
        await asyncio.sleep(0.5)
        self.assertFalse(marker.exists(), "a late descendant escaped cleanup")
        self.assertFalse(pid_file.exists(), "a late descendant was spawned")
        self.assertTrue(_process_running(unrelated.pid))


if __name__ == "__main__":
    unittest.main()
