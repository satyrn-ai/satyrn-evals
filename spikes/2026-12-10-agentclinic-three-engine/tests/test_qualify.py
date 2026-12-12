from __future__ import annotations

import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from agentclinic.config import EngineConfig
from agentclinic.qualify import LANGUAGE_CHECK, main, qualify_graders, write_evidence
from agentclinic.task import expected_ids
from satyrn_sandbox.process import CommandResult
from tests.schema_helpers import sandbox_metadata


class FakeAttemptSandbox:
    instances = []

    def __init__(self, attempt) -> None:
        self.attempt = attempt
        self.verifier_started = False
        self.agent_started = False
        self.closed = False
        self.nodes = []
        attempt.sandbox_metadata = sandbox_metadata()
        attempt.sandbox_metadata["provider"] = attempt.config.sandbox_provider
        self.__class__.instances.append(self)

    async def start_verifier(self) -> None:
        self.verifier_started = True

    async def start(self) -> None:
        self.agent_started = True

    async def run_grader(self, node_id: str, timeout: int) -> CommandResult:
        self.nodes.append(node_id)
        broken = any(
            "<html" in path.read_text() and "lang=" not in path.read_text()
            for path in self.attempt.workspace.rglob("*.html")
        )
        exit_code = int(node_id == LANGUAGE_CHECK and broken)
        return CommandResult(exit_code, "start", "stop", None)

    async def close(self) -> None:
        self.closed = True
        self.attempt.sandbox_metadata["cleanup"] = {"complete": True, "error": None}


class GraderQualificationTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        FakeAttemptSandbox.instances = []

    async def test_fixtures_use_selected_sandbox_and_never_host_grading(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider):
                FakeAttemptSandbox.instances = []
                config = EngineConfig(provider, Path("/host/profile.json"))
                with (
                    patch("agentclinic.qualify.AttemptSandbox", FakeAttemptSandbox),
                    patch("subprocess.run", side_effect=AssertionError("host grading")),
                    patch("asyncio.create_subprocess_exec", side_effect=AssertionError("host grading")),
                ):
                    summary = await qualify_graders(config)
                self.assertTrue(summary["qualified"])
                self.assertEqual(summary["provider"], provider)
                self.assertTrue(summary["fixtures"]["known-good"]["all_passed"])
                broken = summary["fixtures"]["known-broken"]
                failed = [
                    node for node, check in broken["checks"].items()
                    if check["status"] == "failed"
                ]
                self.assertEqual(failed, [LANGUAGE_CHECK])
                self.assertEqual(len(FakeAttemptSandbox.instances), 2)
                for sandbox in FakeAttemptSandbox.instances:
                    self.assertTrue(sandbox.verifier_started)
                    self.assertFalse(sandbox.agent_started)
                    self.assertTrue(sandbox.closed)
                    self.assertEqual(sandbox.nodes, expected_ids())
                    self.assertEqual(
                        sandbox.attempt.config.sandbox_provider, provider
                    )
                self.assertNotIn(str(sandbox.attempt.workspace), json.dumps(summary))

    def test_legacy_evidence_is_replaced_with_provider_schema(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            output = Path(temporary) / "grader.json"
            output.write_text(json.dumps({"schema_version": 1, "fixtures": {}}))
            document = write_evidence(output, {
                "provider": "fence",
                "expected_ids": expected_ids(),
                "fixtures": {},
                "qualified": True,
            })
            self.assertEqual(document["schema_version"], 2)
            self.assertTrue(document["providers"]["fence"]["qualified"])
            self.assertFalse(document["qualified"])

    def test_sandbox_argument_is_required(self) -> None:
        with patch.object(sys, "argv", ["agentclinic-qualify"]):
            with self.assertRaises(SystemExit):
                main()


if __name__ == "__main__":
    unittest.main()
