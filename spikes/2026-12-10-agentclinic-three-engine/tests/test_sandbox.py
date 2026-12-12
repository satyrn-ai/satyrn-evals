from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agentclinic.attempt import Attempt
from agentclinic.sandbox import AttemptStageError, AttemptSandbox
from satyrn_fence.process import CommandResult
from satyrn_fence.profile import PreflightResult


class FakeRunner:
    def __init__(self) -> None:
        self.requests = []
        self.fail_phase = None

    async def run(self, request) -> CommandResult:
        self.requests.append(request)
        if self.fail_phase and self.fail_phase in request.profile_path.name:
            raise RuntimeError(f"injected {self.fail_phase} failure")
        return CommandResult(0, "start", "finish", None)


class FakeServer:
    def __init__(self) -> None:
        self.close = AsyncMock()
        self.offload_evidence = "CUDA fake-server evidence"


class FenceSandboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.executables = {}
        for name in ("fence", "pi", "python", "llama-server"):
            path = self.root / name
            path.write_text("")
            path.chmod(0o755)
            self.executables[name] = path
        self.host_path = self.root / "host.json"
        self.host_path.write_text(json.dumps({
            "schema_version": 2,
            "providers": {
                "fence": {
                    "executable": str(self.executables["fence"]),
                    "package_revision": "0.1.68+3e0a1b871bc4187731f55b92de039751214a0032",
                },
            },
            "inference_executable": str(self.executables["llama-server"]),
            "inference_package_revision": "b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
            "model_path": str(self.model),
            "model_sha256": hashlib.sha256(b"model").hexdigest(),
            "toolchain_paths": {
                "pi": [str(self.executables["pi"])],
                "python": [str(self.executables["python"]), str(self.root / "site-packages")],
                "llama.cpp": [str(self.executables["llama-server"])],
            },
        }))
        workspace = self.root / "workspace"
        artifacts = self.root / "artifacts"
        workspace.mkdir()
        artifacts.mkdir()
        (workspace / "app.py").write_text("print('ok')")
        self.attempt = Attempt(
            engine="custom",
            run_id="test",
            workspace=workspace,
            artifacts=artifacts,
            pristine={},
        )
        self.runner = FakeRunner()
        self.server = FakeServer()
        self.preflight = patch(
            "agentclinic.sandbox.preflight",
            return_value=PreflightResult(
                "0.1.68", "0.1.68+commit", ("Network namespace", "Socat")
            ),
        ).start()
        self.inference_start = patch(
            "agentclinic.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=self.server),
        ).start()
        patch("agentclinic.sandbox.FenceProcessRunner", return_value=self.runner).start()
        self.sandbox = AttemptSandbox(self.attempt, host_profile_path=self.host_path)

    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    async def test_agent_and_verifier_use_distinct_safe_requests(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader("grader_tests/test_phase1_home.py::test_home", 1)
        agent, verifier = self.runner.requests
        self.assertNotEqual(agent.profile_path, verifier.profile_path)
        self.assertNotEqual(
            json.loads(agent.profile_path.read_text()),
            json.loads(verifier.profile_path.read_text()),
        )
        self.assertEqual(agent.cwd, self.attempt.workspace)
        self.assertNotEqual(verifier.cwd, self.attempt.workspace)
        self.assertIn("verifier-workspace", str(verifier.cwd))
        self.assertTrue((verifier.cwd / "app.py").is_file())
        for request in (agent, verifier):
            self.assertNotIn("OPENROUTER_API_KEY", request.env)
            self.assertFalse(any("docker" in argument for argument in request.argv))
            self.assertNotIn("docker", request.profile_path.read_text())
        self.assertIn("scratch", str(agent.env["UV_PROJECT_ENVIRONMENT"]))
        self.assertNotIn(str(self.attempt.workspace), str(agent.env["UV_PROJECT_ENVIRONMENT"]))
        await self.sandbox.close()
        self.server.close.assert_awaited_once()
        self.assertTrue(self.sandbox.metadata()["cleanup"]["complete"])

    async def test_inference_uses_dedicated_hardware_profile(self) -> None:
        await self.sandbox.start()
        profile_path = self.inference_start.await_args.args[2]
        self.assertEqual(profile_path, self.sandbox.inference_profile_path)
        inference = json.loads(profile_path.read_text())
        agent = json.loads(self.sandbox.agent_profile_path.read_text())
        self.assertIn(str(self.model), inference["filesystem"]["allowRead"])
        self.assertNotIn(str(self.model), agent["filesystem"]["allowRead"])
        await self.sandbox.close()

    async def test_preflight_failure_is_distinct(self) -> None:
        self.preflight.side_effect = RuntimeError("missing namespace")
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.start()
        self.assertEqual(caught.exception.stage, "preflight")
        self.assertFalse(self.sandbox.metadata()["preflight"]["qualified"])

    async def test_hardware_failure_is_distinct(self) -> None:
        self.inference_start.side_effect = RuntimeError("missing CUDA")
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.start()
        self.assertEqual(caught.exception.stage, "hardware")
        self.assertFalse(self.sandbox.metadata()["hardware"]["qualified"])

    async def test_agent_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "agent"
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")
        self.assertEqual(caught.exception.stage, "agent")
        await self.sandbox.close()

    async def test_verifier_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "verifier"
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader("grader_tests/test_phase1_home.py::test_home", 1)
        self.assertEqual(caught.exception.stage, "verifier")
        await self.sandbox.close()

    async def test_cleanup_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.server.close.side_effect = RuntimeError("still running")
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.close()
        self.assertEqual(caught.exception.stage, "cleanup")
        self.assertFalse(self.sandbox.metadata()["cleanup"]["complete"])


if __name__ == "__main__":
    unittest.main()
