from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from agentclinic.attempt import Attempt, status_for, write_public_record
from agentclinic.config import EngineConfig
from tests.schema_helpers import sandbox_metadata, validate_record


def checks(*, exit_code: int = 0) -> dict:
    return {
        "all_passed": exit_code == 0,
        "checks": {
            "grader_tests/test_phase1_home.py::test_home": {
                "status": "passed" if exit_code == 0 else "failed",
                "exit_code": exit_code,
            }
        },
    }


class PublicRecordTests(unittest.TestCase):
    def attempt(self, agent_exit_code: int, grade: dict) -> Attempt:
        root = Path(self.temporary.name)
        return Attempt(
            engine="custom",
            config=EngineConfig("fence", root / "host.json"),
            run_id="custom-test",
            workspace=root / "workspace",
            artifacts=root / "artifacts",
            pristine={},
            started_at=datetime.now(UTC),
            agent_exit_code=agent_exit_code,
            grade=grade,
            sandbox_metadata=sandbox_metadata(),
        )

    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_status_distinguishes_agent_grader_timeout_and_check_failures(self) -> None:
        cases = [
            (0, checks(), "passed"),
            (1, checks(), "agent_failed"),
            (124, checks(), "stopped"),
            (0, checks(exit_code=1), "failed"),
            (0, checks(exit_code=127), "grader_failed"),
            (0, checks(exit_code=124), "stopped"),
        ]
        for agent_exit_code, grade, expected in cases:
            with self.subTest(expected=expected, agent=agent_exit_code, grade=grade):
                self.assertEqual(status_for(agent_exit_code, grade), expected)

    def test_sandbox_failure_has_no_expected_grader_checks(self) -> None:
        attempt = self.attempt(0, {"checks": {}, "all_passed": False})
        attempt.agent_exit_code = None
        attempt.error = {"stage": "preflight", "message": "namespace unavailable"}
        attempt.workspace.mkdir(parents=True)
        attempt.artifacts.mkdir(parents=True)
        record = write_public_record(attempt)
        self.assertEqual(record["status"], "sandbox_failed")
        self.assertEqual(record["checks"], {})
        validate_record(record)

    def test_sandbox_error_stages_share_public_status(self) -> None:
        for stage in ("preflight", "proxy", "hardware", "cleanup"):
            with self.subTest(stage=stage):
                self.assertEqual(
                    status_for(None, {"checks": {}, "all_passed": False}, {"stage": stage}),
                    "sandbox_failed",
                )

    def test_public_record_has_shared_json_fields(self) -> None:
        attempt = self.attempt(0, checks())
        attempt.workspace.mkdir(parents=True)
        attempt.artifacts.mkdir(parents=True)
        record = write_public_record(attempt)
        self.assertEqual(record["schema_version"], 3)
        self.assertEqual(record["engine"], "custom")
        self.assertEqual(record["task"], "satyrn/mellum-agentclinic-easy-phase1")
        self.assertEqual(record["status"], "passed")
        validate_record(record)
        self.assertEqual(record["agent"]["name"], "pi")
        self.assertEqual(record["agent"]["version"], "1.6.1")
        self.assertEqual(record["agent"]["model"], "satyrn-local/qwen3.8-27b")
        self.assertEqual(record["checks"], checks()["checks"])
        self.assertEqual(record["sandbox"]["provider"], "fence")
        self.assertTrue(record["sandbox"]["hardware"]["qualified"])
        self.assertEqual(record["artifacts"]["root"], "runs/custom-test")
        self.assertNotIn("workspace", record)
        json.dumps(record)
        self.assertEqual(json.loads((attempt.artifacts / "result.json").read_text()), record)

    def test_public_record_uses_the_selected_agent(self) -> None:
        from satyrn_sandbox.agent import SUBSTITUTE_AGENT

        attempt = self.attempt(0, checks())
        attempt.agent = SUBSTITUTE_AGENT
        attempt.workspace.mkdir(parents=True)
        attempt.artifacts.mkdir(parents=True)
        record = write_public_record(attempt)
        self.assertEqual(record["agent"]["name"], "deterministic-substitute")
        self.assertEqual(record["agent"]["model"], "none")


if __name__ == "__main__":
    unittest.main()
