"""Prove the launcher contract without the Nono worker or the sandbox."""

from __future__ import annotations

import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from typing import override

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


if __name__ == "__main__":
    unittest.main()
