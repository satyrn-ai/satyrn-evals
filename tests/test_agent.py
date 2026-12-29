from __future__ import annotations

import hashlib
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import override

from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    SATYRN_AGENT_PAX,
    SUBSTITUTE_AGENT,
    AgentSpec,
    agent_for_model,
)
from tests.model_profile_helpers import model_settings
from tests.support import as_object, parse_json


class PiAgentTests(unittest.TestCase):
    def test_selected_model_command_uses_the_local_model(self) -> None:
        selected = agent_for_model(model_settings())
        executable = Path("/toolchain/pi")
        command = selected.command_factory(executable, "fix the page")
        self.assertEqual(command[0], str(executable))
        self.assertIn("satyrn-local/qwen3.8-27b", command)
        self.assertIn("--no-approve", command)
        self.assertEqual(command[-1], "fix the page")
        self.assertFalse(any("docker" in argument for argument in command))

    def test_unselected_template_refuses_direct_use(self) -> None:
        with self.assertRaisesRegex(ValueError, "selected model"):
            PI_AGENT.command_factory(Path("/toolchain/pi"), "fix the page")

    def test_metadata_preserves_name_version_and_reasoning(self) -> None:
        selected = agent_for_model(model_settings())
        self.assertEqual(
            selected.metadata(),
            {
                "name": "pi",
                "version": "1.10.0",
                "model": "satyrn-local/qwen3.8-27b",
                "reasoning": "off",
            },
        )
        self.assertTrue(selected.requires_inference)
        self.assertEqual(selected.toolchain, "pi")
        self.assertEqual(selected.timeout_seconds, 600)

    def test_digest_changes_with_the_sequence_contract(self) -> None:
        def first_sequence(
            executable: Path, prompts: tuple[str, ...], state_dir: Path
        ) -> tuple[tuple[str, ...], ...]:
            del state_dir
            return tuple((str(executable), prompt) for prompt in prompts)

        def other_sequence(
            executable: Path, prompts: tuple[str, ...], state_dir: Path
        ) -> tuple[tuple[str, ...], ...]:
            del state_dir
            return tuple(
                (str(executable), "--session-id", "other", prompt) for prompt in prompts
            )

        first = AgentSpec(
            name="pi",
            version="1.10.0",
            model="satyrn-local/qwen3.8-27b",
            reasoning="off",
            toolchain="pi",
            timeout_seconds=600,
            command_factory=lambda executable, instruction: (
                str(executable),
                instruction,
            ),
            sequence_commands=first_sequence,
        )
        self.assertEqual(first.digest(), first.digest())
        self.assertEqual(first.digest(), replace(first).digest())
        self.assertNotEqual(
            first.digest(), replace(first, sequence_commands=other_sequence).digest()
        )

    def test_digest_changes_only_with_the_command(self) -> None:
        first = agent_for_model(model_settings()).digest()
        self.assertEqual(first, agent_for_model(model_settings()).digest())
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


class SatyrnAgentPaxTests(unittest.TestCase):
    def test_selected_pax_command_uses_the_explicit_ui_and_keeps_identity(self) -> None:
        stock = agent_for_model(model_settings(), SATYRN_AGENT)
        pax = agent_for_model(model_settings(), SATYRN_AGENT_PAX)
        executable = Path("/toolchain/satyrn-agent")

        command = pax.command_factory(executable, "fix the page")

        self.assertEqual(pax.name, SATYRN_AGENT_PAX.name)
        self.assertEqual(pax.toolchain, SATYRN_AGENT.toolchain)
        self.assertEqual(pax.metadata()["version"], stock.metadata()["version"])
        self.assertEqual(
            command[:5],
            (
                str(executable),
                "--ui",
                "pax",
                "--non-interactive",
                "--prompt",
            ),
        )
        self.assertNotEqual(pax.digest(), stock.digest())

    def test_pax_frontend_supports_prompt_sequences(self) -> None:
        selected = agent_for_model(model_settings(), SATYRN_AGENT_PAX)

        commands = selected.commands_for(
            Path("/toolchain/satyrn-agent"), ("one", "two"), Path("state")
        )

        self.assertEqual(len(commands), 1)
        self.assertEqual(commands[0][:3], ("/toolchain/satyrn-agent", "--ui", "pax"))
        self.assertIn("--prompt-sequence-file", commands[0])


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
