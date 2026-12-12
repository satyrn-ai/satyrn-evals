from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock

from satyrn_sandbox.harbor_agent import (
    DeterministicSubstituteAgent,
    LocalQwenPiAgent,
    SandboxCommandAgent,
)


class FakeExecResult:
    def __init__(self, return_code: int = 0, stdout: str = "") -> None:
        self.return_code = return_code
        self.stdout = stdout
        self.stderr = ""


class FakeEnvironment:
    def __init__(self, root: Path) -> None:
        self.environment_dir = root / "environment"
        self.environment_dir.mkdir(parents=True)
        (self.environment_dir / "app.py").write_text("print('ok')\n")
        self.inference_endpoint = "http://127.0.0.1:9931/v1"
        self.commands = []
        self.uploads = []
        self.inference_starts = []
        self.result = FakeExecResult(stdout='{"event":"end"}\n')

    async def upload_dir(self, source, target) -> None:
        self.uploads.append((Path(source), target))

    async def start_local_inference(self, port: int) -> None:
        self.inference_starts.append(port)

    async def exec(self, command, cwd=None, env=None, timeout_sec=None) -> FakeExecResult:
        self.commands.append({
            "command": command, "cwd": cwd, "env": env, "timeout_sec": timeout_sec,
        })
        return self.result


class HarborAgentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.environment = FakeEnvironment(self.root)
        self.logs_dir = self.root / "logs"

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def agent(self, agent_class):
        agent = agent_class(logs_dir=self.logs_dir)
        return agent

    async def test_pi_agent_starts_inference_and_writes_a_trajectory(self) -> None:
        agent = self.agent(LocalQwenPiAgent)
        await agent.setup(self.environment)
        context = type("Context", (), {"metadata": None})()
        await agent.run("fix the page", self.environment, context)
        self.assertEqual(len(self.environment.inference_starts), 1)
        self.assertEqual(self.environment.commands[0]["cwd"], "/app")
        self.assertIn("fix the page", self.environment.commands[0]["command"])
        trace = json.loads(
            (self.logs_dir / "trajectory.jsonl").read_text().strip()
        )
        self.assertEqual(trace["event"], "end")
        self.assertEqual(context.metadata["model"], "satyrn-local/qwen3.8-27b")

    async def test_substitute_agent_skips_inference(self) -> None:
        agent = self.agent(DeterministicSubstituteAgent)
        await agent.setup(self.environment)
        context = type("Context", (), {"metadata": None})()
        await agent.run("fix the page", self.environment, context)
        self.assertEqual(self.environment.inference_starts, [])
        self.assertNotIn("satyrn-local/qwen3.8-27b", self.environment.commands[0]["command"])
        self.assertEqual(context.metadata["agent"], "deterministic-substitute")

    async def test_both_agents_share_the_failure_path(self) -> None:
        for agent_class in (LocalQwenPiAgent, DeterministicSubstituteAgent):
            with self.subTest(agent=agent_class.__name__):
                environment = FakeEnvironment(self.root / agent_class.__name__)
                environment.result = FakeExecResult(return_code=3, stdout="")
                agent = self.agent(agent_class)
                await agent.setup(environment)
                context = type("Context", (), {"metadata": None})()
                with self.assertRaisesRegex(RuntimeError, "exited with 3"):
                    await agent.run("fix", environment, context)

    async def test_names_and_versions_are_stable(self) -> None:
        self.assertEqual(LocalQwenPiAgent.name(), "pi")
        self.assertEqual(LocalQwenPiAgent.version(), "1.6.1")
        self.assertEqual(DeterministicSubstituteAgent.name(), "deterministic-substitute")
        self.assertTrue(issubclass(LocalQwenPiAgent, SandboxCommandAgent))
        self.assertTrue(issubclass(DeterministicSubstituteAgent, SandboxCommandAgent))


if __name__ == "__main__":
    unittest.main()
