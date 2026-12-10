from __future__ import annotations

import subprocess
import sys
import tempfile
import unittest
import uuid
from pathlib import Path
from unittest.mock import patch

from agentclinic.sandbox import docker_command, run_command


class SandboxCleanupTests(unittest.TestCase):
    def test_timeout_removes_real_docker_container(self) -> None:
        name = f"agentclinic-test-{uuid.uuid4().hex}"
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            workspace = root / "workspace"
            workspace.mkdir()
            command = docker_command(
                workspace,
                ["sleep", "30"],
                network=False,
                writable_workspace=True,
                name=name,
            )
            code = run_command(
                command,
                root / "stdout.log",
                root / "stderr.log",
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
                "agentclinic.sandbox.subprocess.run",
                return_value=subprocess.CompletedProcess([], 0),
            ):
                code = run_command(
                    [sys.executable, "-c", "import time; time.sleep(30)", "--name", "fake"],
                    root / "stdout.log",
                    root / "stderr.log",
                    timeout=1,
                )
            stderr = (root / "stderr.log").read_text()
        self.assertEqual(code, 125)
        self.assertIn("cleanup failed", stderr)


if __name__ == "__main__":
    unittest.main()
