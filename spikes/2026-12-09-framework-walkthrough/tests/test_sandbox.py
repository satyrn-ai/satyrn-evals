from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from eval_spike.sandbox import docker_command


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


if __name__ == "__main__":
    unittest.main()
