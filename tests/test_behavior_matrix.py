"""Platform process-state checks used by the real behavior matrix."""

from __future__ import annotations

import subprocess
import sys
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import override
from unittest.mock import patch

from tests.behavior_matrix import _process_running

_PID = 4242
_PS_COMMAND = ["/bin/ps", "-o", "stat=", "-p", str(_PID)]


def _completed(stdout: str) -> SimpleNamespace:
    return SimpleNamespace(stdout=stdout, returncode=0)


class DarwinProcessCheckTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.addCleanup(patch.stopall)
        patcher = patch.object(sys, "platform", "darwin")
        patcher.start()

    def test_a_zombie_state_is_stopped(self) -> None:
        calls: list[tuple[object, ...]] = []

        def kill(pid: int, signal: int) -> None:
            calls.append(("kill", pid, signal))

        def run(argv: list[str], **_options: object) -> SimpleNamespace:
            calls.append(("run", argv))
            return _completed("Z+\n")

        with (
            patch("os.kill", side_effect=kill),
            patch("subprocess.run", side_effect=run),
            patch.object(Path, "read_text", side_effect=AssertionError("read /proc")),
        ):
            self.assertFalse(_process_running(_PID))
        self.assertEqual(calls, [("kill", _PID, 0), ("run", _PS_COMMAND)])

    def test_another_nonempty_state_is_running(self) -> None:
        with (
            patch("os.kill"),
            patch("subprocess.run", return_value=_completed("S+\n")),
            patch.object(Path, "read_text", side_effect=AssertionError("read /proc")),
        ):
            self.assertTrue(_process_running(_PID))

    def test_an_empty_state_raises(self) -> None:
        with (
            patch("os.kill"),
            patch("subprocess.run", return_value=_completed("\n")),
            self.assertRaises(RuntimeError),
        ):
            _process_running(_PID)

    def test_a_command_error_raises(self) -> None:
        error = subprocess.CalledProcessError(1, _PS_COMMAND)
        with (
            patch("os.kill"),
            patch("subprocess.run", side_effect=error),
            self.assertRaises(subprocess.CalledProcessError),
        ):
            _process_running(_PID)

    def test_a_ps_failure_after_the_process_disappears_is_stopped(self) -> None:
        error = subprocess.CalledProcessError(1, _PS_COMMAND)
        with (
            patch("os.kill", side_effect=[None, ProcessLookupError]) as kill,
            patch("subprocess.run", side_effect=error),
        ):
            self.assertFalse(_process_running(_PID))
        self.assertEqual(kill.call_count, 2)

    def test_a_missing_process_is_stopped_before_the_query(self) -> None:
        with (
            patch("os.kill", side_effect=ProcessLookupError),
            patch("subprocess.run") as run,
        ):
            self.assertFalse(_process_running(_PID))
        run.assert_not_called()

    def test_a_forbidden_process_counts_as_running(self) -> None:
        with (
            patch("os.kill", side_effect=PermissionError),
            patch("subprocess.run") as run,
        ):
            self.assertTrue(_process_running(_PID))
        run.assert_not_called()


class LinuxProcessCheckTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.addCleanup(patch.stopall)
        patcher = patch.object(sys, "platform", "linux")
        patcher.start()

    def test_a_proc_zombie_state_is_stopped(self) -> None:
        with (
            patch("os.kill"),
            patch("subprocess.run") as run,
            patch.object(Path, "read_text", return_value="4242 (name) Z 1 2 3\n"),
        ):
            self.assertFalse(_process_running(_PID))
        run.assert_not_called()

    def test_a_proc_live_state_is_running(self) -> None:
        with (
            patch("os.kill"),
            patch.object(Path, "read_text", return_value="4242 (name) S 1 2 3\n"),
        ):
            self.assertTrue(_process_running(_PID))

    def test_a_proc_read_error_raises(self) -> None:
        with (
            patch("os.kill"),
            patch.object(Path, "read_text", side_effect=FileNotFoundError("/proc")),
            self.assertRaises(FileNotFoundError),
        ):
            _process_running(_PID)

    def test_malformed_proc_stat_raises_a_clear_error(self) -> None:
        for stat in ("4242 (name Z 1 2 3\n", "4242 (name)\n"):
            with (
                self.subTest(stat=stat),
                patch("os.kill"),
                patch.object(Path, "read_text", return_value=stat),
                self.assertRaises(RuntimeError) as context,
            ):
                _process_running(_PID)
            self.assertIn("malformed process state", str(context.exception))
