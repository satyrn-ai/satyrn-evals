from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from typing import override

from satyrn_evals.sandbox.agent import PI_AGENT, SUBSTITUTE_AGENT, AgentSpec
from tests.support import as_object, parse_json


class PiAgentTests(unittest.TestCase):
    def test_pinned_command_uses_the_local_model(self) -> None:
        executable = Path("/toolchain/pi")
        command = PI_AGENT.command_factory(executable, "fix the page")
        self.assertEqual(command[0], str(executable))
        self.assertIn("satyrn-local/qwen3.8-27b", command)
        self.assertIn("--no-approve", command)
        self.assertEqual(command[-1], "fix the page")
        self.assertFalse(any("docker" in argument for argument in command))

    def test_metadata_preserves_name_version_and_reasoning(self) -> None:
        self.assertEqual(
            PI_AGENT.metadata(),
            {
                "name": "pi",
                "version": "1.10.0",
                "model": "satyrn-local/qwen3.8-27b",
                "reasoning": "off",
            },
        )
        self.assertTrue(PI_AGENT.requires_inference)
        self.assertEqual(PI_AGENT.toolchain, "pi")
        self.assertEqual(PI_AGENT.timeout_seconds, 600)

    def test_digest_changes_only_with_the_command(self) -> None:
        first = PI_AGENT.digest()
        self.assertEqual(first, PI_AGENT.digest())
        other = AgentSpec(
            name="pi",
            version="1.10.0",
            model="satyrn-local/qwen3.8-27b",
            reasoning="off",
            toolchain="pi",
            timeout_seconds=600,
            command_factory=lambda executable, instruction: (
                str(executable),
                "--help",
                instruction,
            ),
        )
        self.assertNotEqual(first, other.digest())


class SubstituteAgentTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_substitute_requires_no_inference(self) -> None:
        self.assertFalse(SUBSTITUTE_AGENT.requires_inference)
        self.assertEqual(SUBSTITUTE_AGENT.toolchain, "python")

    def test_substitute_emits_events_without_writing_the_workspace(self) -> None:
        command = SUBSTITUTE_AGENT.command_factory(Path(sys.executable), "fix the page")
        completed = subprocess.run(
            command,
            cwd=self.root,
            text=True,
            capture_output=True,
            check=True,
        )
        events = [as_object(parse_json(line)) for line in completed.stdout.splitlines()]
        self.assertEqual([event["event"] for event in events], ["start", "end"])
        self.assertEqual(
            events[0]["instruction_sha256"],
            hashlib.sha256(b"fix the page").hexdigest(),
        )
        self.assertTrue(events[1]["workspace_available"])
        self.assertFalse(events[1]["wrote_workspace"])
        self.assertEqual(list(self.root.iterdir()), [])


if __name__ == "__main__":
    unittest.main()
