"""Prove the launcher contract without the Nono worker or the sandbox."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import override
from unittest.mock import Mock, patch

from nono_py import AccessMode

from satyrn_evals.nono.launcher import main


class LauncherTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _run(self, argv: list[str], name: str = "one") -> int:
        """Run one launcher request and return the exit code it reports."""
        request = self.root / f"{name}.json"
        self.request_paths(name)
        request.write_text(
            json.dumps(
                {
                    "argv": argv,
                    "cwd": str(self.root),
                    "stdout_path": str(self.stdout),
                    "stderr_path": str(self.stderr),
                }
            )
        )
        return main(request)

    def request_paths(self, name: str) -> None:
        """Name the two output files of one launcher request."""
        self.stdout = self.root / f"{name}.stdout.log"
        self.stderr = self.root / f"{name}.stderr.log"

    def test_the_launcher_runs_one_command_and_records_its_output(self) -> None:
        """The launcher owns the exit code, both logs, and the child group.

        The command inherits the launcher process group and session, so the
        host cleanup owns the group without a writable group file.
        """
        code = "import sys; print('launcher out'); print('launcher err', file=sys.stderr); raise SystemExit(3)"

        exit_code = self._run([sys.executable, "-c", code])

        self.assertEqual(exit_code, 3)
        self.assertEqual(self.stdout.read_text(), "launcher out\n")
        self.assertEqual(self.stderr.read_text(), "launcher err\n")

    def test_the_child_stays_in_the_launcher_process_group(self) -> None:
        code = (
            "import os, sys; print(os.getpid(), os.getpgrp());"
            "sys.stdout.flush(); raise SystemExit(0)"
        )

        exit_code = self._run([sys.executable, "-c", code])

        self.assertEqual(exit_code, 0)
        pid, group = map(int, self.stdout.read_text().split())
        self.assertEqual(group, os.getpgrp())
        self.assertNotEqual(group, pid)

    def test_a_missing_command_reports_127_and_the_reason(self) -> None:
        """A command that cannot be found must report the start-failure code."""
        exit_code = self._run([str(self.root / "absent-command")])

        self.assertEqual(exit_code, 127)
        self.assertIn("command not found", self.stderr.read_text())

    def test_a_command_that_cannot_start_reports_126(self) -> None:
        """A file that cannot run must report the other start-failure code."""
        unexecutable = self.root / "unexecutable"
        unexecutable.write_text("#!/bin/sh\nexit 0\n")

        exit_code = self._run([str(unexecutable)])

        self.assertEqual(exit_code, 126)
        self.assertIn("command could not start", self.stderr.read_text())

    def test_the_launcher_appends_to_an_existing_log(self) -> None:
        """A repeated command appends, so the first log content is not lost."""
        self.request_paths("two")
        self.stdout.write_text("earlier line\n")
        request = self.root / "two.json"
        request.write_text(
            json.dumps(
                {
                    "argv": [sys.executable, "-c", "print('later line')"],
                    "cwd": str(self.root),
                    "stdout_path": str(self.stdout),
                    "stderr_path": str(self.stderr),
                }
            )
        )

        exit_code = main(request)

        self.assertEqual(exit_code, 0)
        self.assertEqual(self.stdout.read_text(), "earlier line\nlater line\n")
        self.assertTrue(self.stderr.is_file())


class SandboxedLauncherTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.profile = self.root / "profile.json"
        self.profile.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "phase": "agent",
                    "scratch_root": str(self.root),
                    "enforcement_mode": "seccomp",
                    "filesystem": [],
                    "network": {"mode": "block_network"},
                }
            )
        )
        self.request = self.root / "request.json"
        self.stdout = self.root / "stdout.log"
        self.stderr = self.root / "stderr.log"
        self.result = self.root / "result.json"
        self.error = self.root / "launcher-error.json"
        self.request.write_text(
            json.dumps(
                {
                    "argv": ["/bin/echo", "hello"],
                    "cwd": str(self.root),
                    "env": {},
                    "profile_path": str(self.profile),
                    "stdout_path": str(self.stdout),
                    "stderr_path": str(self.stderr),
                    "result_path": str(self.result),
                }
            )
        )

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_profile_launcher_applies_the_sandbox_then_execs_the_command(self) -> None:
        capabilities = Mock()
        seen = RuntimeError("exec seen")
        with (
            patch(
                "satyrn_evals.nono.launcher.capabilities_from_declaration",
                return_value=capabilities,
            ) as build,
            patch("satyrn_evals.nono.launcher.apply_capabilities") as apply,
            patch("satyrn_evals.nono.launcher.os.execvpe", side_effect=seen) as execvpe,
            patch("satyrn_evals.nono.launcher.os.dup2"),
            patch("satyrn_evals.nono.launcher.os.chdir"),
            self.assertRaisesRegex(RuntimeError, "exec seen"),
        ):
            main(self.request, proxy_port=1234)
        build.assert_called_once()
        self.assertEqual(build.call_args.kwargs["proxy_port"], 1234)
        capabilities.allow_file.assert_any_call(str(self.request), AccessMode.READ)
        self.assertGreaterEqual(capabilities.allow_file.call_count, 3)
        apply.assert_called_once_with(capabilities, "seccomp")
        execvpe.assert_called_once_with(
            "/bin/echo", ["/bin/echo", "hello"], dict(os.environ)
        )
        self.assertFalse(self.error.exists() and self.error.read_text())

    def test_sandbox_failure_records_the_error_and_does_not_exec(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.launcher.capabilities_from_declaration",
                return_value=Mock(),
            ),
            patch(
                "satyrn_evals.nono.launcher.apply_capabilities",
                side_effect=RuntimeError("apply failed"),
            ),
            patch("satyrn_evals.nono.launcher.os.execvpe") as execvpe,
            patch("satyrn_evals.nono.launcher.os.dup2"),
            patch("satyrn_evals.nono.launcher.os.chdir"),
        ):
            exit_code = main(self.request)
        self.assertEqual(exit_code, 125)
        execvpe.assert_not_called()
        self.assertIn("apply failed", self.error.read_text())
        self.assertIn("sandbox", self.error.read_text())


if __name__ == "__main__":
    unittest.main()
