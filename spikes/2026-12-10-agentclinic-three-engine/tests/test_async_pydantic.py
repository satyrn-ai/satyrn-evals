from __future__ import annotations

import asyncio
import json
import os
import sys
import tempfile
import unittest
from datetime import UTC, datetime
from pathlib import Path
from unittest.mock import patch

from agentclinic.attempt import Attempt
from agentclinic.pydantic_engine import execute
from agentclinic.sandbox import run_command_async
from agentclinic.task import expected_ids


class AsyncCommandTests(unittest.IsolatedAsyncioTestCase):
    async def test_timeout_kills_real_child_and_returns_124(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            code = await run_command_async(
                [sys.executable, "-c", "import time; time.sleep(30)"],
                root / "stdout.log",
                root / "stderr.log",
                timeout=1,
            )
        self.assertEqual(code, 124)

    async def test_external_cancellation_kills_real_child(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            task = asyncio.create_task(
                run_command_async(
                    [
                        sys.executable,
                        "-c",
                        "import os,time; print(os.getpid(),flush=True); time.sleep(30)",
                    ],
                    root / "stdout.log",
                    root / "stderr.log",
                    timeout=30,
                )
            )
            for _ in range(30):
                await asyncio.sleep(0.1)
                if (root / "stdout.log").read_text().strip():
                    break
            pid = int((root / "stdout.log").read_text().strip())
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaises(ProcessLookupError):
                os.kill(pid, 0)


class PydanticCancellationTests(unittest.IsolatedAsyncioTestCase):
    async def test_cancelled_task_writes_partial_public_record(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            attempt = Attempt(
                engine="pydantic-evals",
                run_id="pydantic-cancelled",
                workspace=root / "workspace",
                artifacts=root / "artifacts",
                pristine={},
                started_at=datetime.now(UTC),
            )
            attempt.workspace.mkdir()
            attempt.artifacts.mkdir()

            async def cancel_run(_: Attempt) -> int:
                raise asyncio.CancelledError

            with patch("agentclinic.pydantic_engine.run_pi_async", cancel_run):
                with self.assertRaises(asyncio.CancelledError):
                    await execute(attempt)
            record = json.loads((attempt.artifacts / "result.json").read_text())
            self.assertEqual(record["status"], "stopped")
            self.assertEqual(record["agent_exit_code"], 124)
            self.assertEqual(set(record["checks"]), set(expected_ids()))


if __name__ == "__main__":
    unittest.main()
