from __future__ import annotations

import asyncio
import json
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

from agentclinic.attempt import Attempt
from agentclinic.config import EngineConfig
from agentclinic.pydantic_engine import SandboxOracle, execute
from agentclinic.sandbox import AttemptStageError
from tests.schema_helpers import sandbox_metadata, validate_record


class PydanticCancellationTests(unittest.IsolatedAsyncioTestCase):
    def attempt(self, root: Path) -> Attempt:
        attempt = Attempt(
            engine="pydantic-evals",
            config=EngineConfig("fence", root / "host.json"),
            run_id="pydantic-cancelled",
            workspace=root / "workspace",
            artifacts=root / "artifacts",
            pristine={},
            started_at=datetime.now(UTC),
            sandbox_metadata=sandbox_metadata(),
        )
        attempt.workspace.mkdir()
        attempt.artifacts.mkdir()
        return attempt

    async def test_cancelled_task_writes_partial_public_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            attempt = self.attempt(Path(temporary))

            async def cancel_run(_: Attempt) -> int:
                raise asyncio.CancelledError

            with patch("agentclinic.pydantic_engine.run_agent_async", cancel_run):
                with self.assertRaises(asyncio.CancelledError):
                    await execute(attempt)
            record = json.loads((attempt.artifacts / "result.json").read_text())
            self.assertEqual(record["status"], "stopped")
            self.assertEqual(record["agent_exit_code"], 124)
            self.assertEqual(record["checks"], {})
            validate_record(record)

    async def test_fence_oracle_awaits_shared_grading(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            attempt = self.attempt(Path(temporary))
            attempt.agent_exit_code = 0
            grade = {
                "all_passed": True,
                "checks": {"check": {"status": "passed", "exit_code": 0}},
            }
            with patch(
                "agentclinic.pydantic_engine.grade_attempt_async",
                new=AsyncMock(return_value=grade),
            ) as grading:
                passed = await SandboxOracle().evaluate(SimpleNamespace(output=attempt))
            self.assertTrue(passed)
            grading.assert_awaited_once_with(attempt)
            validate_record(attempt.grade and json.loads((attempt.artifacts / "result.json").read_text()))

    async def test_fence_oracle_records_verifier_failure(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            attempt = self.attempt(Path(temporary))
            attempt.agent_exit_code = 0
            with patch(
                "agentclinic.pydantic_engine.grade_attempt_async",
                new=AsyncMock(side_effect=AttemptStageError("verifier", "pytest missing")),
            ):
                passed = await SandboxOracle().evaluate(SimpleNamespace(output=attempt))
            self.assertFalse(passed)
            record = json.loads((attempt.artifacts / "result.json").read_text())
            self.assertEqual(record["status"], "grader_failed")
            self.assertEqual(record["error"]["stage"], "verifier")
            self.assertEqual(record["checks"], {})
            validate_record(record)



if __name__ == "__main__":
    unittest.main()
