from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from eval_spike.sandbox import docker_command, run_command


class SandboxCredentialTests(unittest.TestCase):
    def test_grader_command_excludes_openrouter_credential(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            command = docker_command(
                Path(temporary),
                ["node", "--test", "calculator.test.js"],
                network=False,
                writable_workspace=False,
            )
        self.assertNotIn("OPENROUTER_API_KEY", command)

    def test_agent_can_opt_into_openrouter_credential(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            command = docker_command(
                Path(temporary),
                ["pi", "--print"],
                network=True,
                writable_workspace=True,
                include_openrouter=True,
            )
        self.assertIn("OPENROUTER_API_KEY", command)


class SandboxCleanupTests(unittest.TestCase):
    def test_timeout_removes_real_docker_container(self) -> None:
        name = f"calculator-test-{uuid.uuid4().hex}"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            code = run_command(
                docker_command(
                    root,
                    ["sleep", "30"],
                    network=False,
                    writable_workspace=True,
                    name=name,
                ),
                stdout_path=root / "stdout.log",
                stderr_path=root / "stderr.log",
                timeout=1,
            )
        self.assertEqual(code, 124)
        inspection = subprocess.run(
            ["docker", "inspect", name],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            check=False,
        )
        self.assertNotEqual(inspection.returncode, 0)

    def test_failed_cleanup_does_not_return_qualified_timeout(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            with patch(
                "eval_spike.sandbox.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0),
            ):
                code = run_command(
                    [sys.executable, "-c", "import time; time.sleep(30)", "--name", "fake"],
                    stdout_path=root / "stdout.log",
                    stderr_path=root / "stderr.log",
                    timeout=1,
                )
            stderr = (root / "stderr.log").read_text()
        self.assertEqual(code, 125)
        self.assertIn("cleanup failed", stderr)


if __name__ == "__main__":
    unittest.main()
