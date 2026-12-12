from __future__ import annotations

import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path

from agentclinic.attempt import Attempt
from agentclinic.config import EngineConfig
from agentclinic.pydantic_engine import finalize_evaluation
from tests.schema_helpers import sandbox_metadata, validate_record


class PydanticConversionTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        root = Path(self.temporary.name)
        self.attempt = Attempt(
            engine="pydantic-evals",
            config=EngineConfig("fence", root / "host.json"),
            run_id="pydantic-test",
            workspace=root / "workspace",
            artifacts=root / "artifacts",
            pristine={},
            started_at=datetime.now(UTC),
            agent_exit_code=0,
            sandbox_metadata=sandbox_metadata(),
        )
        self.attempt.workspace.mkdir(parents=True)
        self.attempt.artifacts.mkdir(parents=True)
        self.grade = {
            "all_passed": True,
            "checks": {"check": {"status": "passed", "exit_code": 0}},
        }

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_finalize_returns_public_pass_and_writes_plain_json(self) -> None:
        self.assertTrue(finalize_evaluation(self.attempt, self.grade))
        record = json.loads((self.attempt.artifacts / "result.json").read_text())
        validate_record(record)
        self.assertEqual(record["engine"], "pydantic-evals")
        self.assertEqual(record["status"], "passed")
        self.assertEqual(record["checks"], self.grade["checks"])
        self.assertNotIn("report", record)
        self.assertNotIn("evaluators", record)
        json.dumps(record)

    def test_finalize_uses_agent_failure_instead_of_grader_only_success(self) -> None:
        self.attempt.agent_exit_code = 1
        self.assertFalse(finalize_evaluation(self.attempt, self.grade))
        record = json.loads((self.attempt.artifacts / "result.json").read_text())
        self.assertEqual(record["status"], "agent_failed")


if __name__ == "__main__":
    unittest.main()
