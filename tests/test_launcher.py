"""Prove the launcher contract without the Nono worker or the sandbox."""

from __future__ import annotations

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import override


class LauncherTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _request(self, argv: list[str], name: str = "one") -> Path:
        self.stdout = self.root / f"{name}.stdout.log"
        self.stderr = self.root / f"{name}.stderr.log"
        request = self.root / f"{name}.json"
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
        return request

    def _run(self, argv: list[str], name: str = "one") -> int:
        request = self._request(argv, name)
        completed = subprocess.run(
            [sys.executable, "-m", "satyrn_evals.nono.launcher", str(request)],
            check=False,
            env=os.environ,
        )
        return completed.returncode

    def test_the_launcher_executes_the_command_in_place(self) -> None:
        code = "import os; print(os.getpid())"
        request = self._request([sys.executable, "-c", code], "pid")
        process = subprocess.Popen(
            [sys.executable, "-m", "satyrn_evals.nono.launcher", str(request)],
            env=os.environ,
        )
        assert process.wait() == 0
        assert self.stdout.read_text().strip() == str(process.pid)

    def test_the_launcher_runs_one_command_and_records_its_output(self) -> None:
        code = "import sys; print('launcher out'); print('launcher err', file=sys.stderr); raise SystemExit(3)"

        exit_code = self._run([sys.executable, "-c", code])

        self.assertEqual(exit_code, 3)
        self.assertEqual(self.stdout.read_text(), "launcher out\n")
        self.assertEqual(self.stderr.read_text(), "launcher err\n")

    def test_a_missing_command_reports_127_and_the_reason(self) -> None:
        exit_code = self._run([str(self.root / "absent-command")])

        self.assertEqual(exit_code, 127)
        self.assertIn("command not found", self.stderr.read_text())

    def test_a_command_that_cannot_start_reports_126(self) -> None:
        unexecutable = self.root / "unexecutable"
        unexecutable.write_text("#!/bin/sh\nexit 0\n")

        exit_code = self._run([str(unexecutable)])

        self.assertEqual(exit_code, 126)
        self.assertIn("command could not start", self.stderr.read_text())

    def test_the_launcher_appends_to_an_existing_log(self) -> None:
        self.stdout = self.root / "two.stdout.log"
        self.stderr = self.root / "two.stderr.log"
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

        exit_code = subprocess.run(
            [sys.executable, "-m", "satyrn_evals.nono.launcher", str(request)],
            check=False,
        ).returncode

        self.assertEqual(exit_code, 0)
        self.assertEqual(self.stdout.read_text(), "earlier line\nlater line\n")
        self.assertTrue(self.stderr.is_file())


if __name__ == "__main__":
    unittest.main()
