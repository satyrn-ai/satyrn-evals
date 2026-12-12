from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from agentclinic.attempt import Attempt
from agentclinic.config import EngineConfig
from agentclinic.sandbox import AttemptSandbox, AttemptStageError
from satyrn_sandbox.process import CommandResult
from satyrn_sandbox.profile import PreflightResult


class FakeRunner:
    def __init__(self) -> None:
        self.requests = []
        self.fail_phase = None
        self.proxy_error = False

    async def run(self, request) -> CommandResult:
        self.requests.append(request)
        phase = "verifier" if "pytest" in request.argv else "agent"
        if self.fail_phase == phase:
            raise RuntimeError(f"{phase} failed")
        if self.proxy_error and phase == "agent":
            return CommandResult(125, "start", "stop", "proxy: startup failed")
        return CommandResult(0, "start", "stop", None)


class FakeProvider:
    def __init__(self, runner: FakeRunner) -> None:
        self.runner = runner
        self.preflight_error = None
        self.preflight_calls = 0

    def preflight(self) -> PreflightResult:
        self.preflight_calls += 1
        if self.preflight_error is not None:
            raise RuntimeError(self.preflight_error)
        return PreflightResult("1", "selected+commit", ("qualified",))

    def write_profile(self, request, destination: Path) -> str:
        content = json.dumps({
            "phase": request.phase,
            "hardware": request.hardware,
        }, sort_keys=True) + "\n"
        destination.write_text(content)
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def create_runner(self) -> FakeRunner:
        return self.runner

    def package_revision(self) -> str:
        return "selected+commit"


class AttemptSandboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.executables = {}
        for name in ("pi", "python", "llama-server", "fence"):
            executable = self.root / name
            executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)
            self.executables[name] = executable
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.host_path = self.root / "host.json"
        self.host_path.write_text(json.dumps({
            "schema_version": 2,
            "providers": {
                "fence": {
                    "executable": str(self.executables["fence"]),
                    "package_revision": "0.1.68+commit",
                },
                "nono": {"package_revision": "0.16.0"},
            },
            "inference_executable": str(self.executables["llama-server"]),
            "inference_package_revision": "b9190+commit",
            "model_path": str(self.model),
            "model_sha256": hashlib.sha256(b"model").hexdigest(),
            "toolchain_paths": {
                "pi": [str(self.executables["pi"])],
                "python": [str(self.executables["python"])],
                "llama.cpp": [str(self.executables["llama-server"])],
                "shell": [str(self.executables["pi"])],
            },
        }))
        self.attempt = self.make_attempt("fence")
        self.runner = FakeRunner()
        self.provider = FakeProvider(self.runner)
        self.server = type("FakeServer", (), {
            "offload_evidence": "CUDA offload",
            "endpoint": "http://127.0.0.1:9931/v1",
            "close": AsyncMock(),
        })()
        self.factory = patch(
            "agentclinic.sandbox.create_provider", return_value=self.provider
        ).start()
        self.inference_start = patch(
            "agentclinic.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=self.server),
        ).start()
        self.sandbox = AttemptSandbox(self.attempt)

    def make_attempt(self, provider: str) -> Attempt:
        workspace = self.root / f"workspace-{provider}"
        artifacts = self.root / f"artifacts-{provider}"
        workspace.mkdir(exist_ok=True)
        artifacts.mkdir(exist_ok=True)
        (workspace / "app.py").write_text("print('ok')")
        return Attempt(
            engine="custom",
            config=EngineConfig(provider, self.host_path),
            run_id=f"test-{provider}",
            workspace=workspace,
            artifacts=artifacts,
            pristine={},
        )

    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    async def test_agent_verifier_and_inference_use_separate_profiles(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader("grader_tests/test_phase1_home.py::test_home", 1)
        self.assertEqual(self.factory.call_args.args[0], "fence")
        agent, verifier = self.runner.requests
        self.assertNotEqual(agent.profile_path, verifier.profile_path)
        self.assertNotEqual(agent.profile_path, self.sandbox.inference_profile_path)
        self.assertEqual(
            json.loads(agent.profile_path.read_text()),
            {"phase": "agent", "hardware": False},
        )
        self.assertEqual(
            json.loads(verifier.profile_path.read_text()),
            {"phase": "verifier", "hardware": False},
        )
        self.assertEqual(
            json.loads(self.sandbox.inference_profile_path.read_text()),
            {"phase": "inference", "hardware": True},
        )
        self.assertEqual(
            self.inference_start.await_args.args[2],
            self.sandbox.inference_profile_path,
        )
        metadata = self.sandbox.metadata()
        self.assertEqual(metadata["package_revision"], "selected+commit")
        self.assertEqual(len(metadata["inference_profile_sha256"]), 64)
        for request in (agent, verifier):
            self.assertNotIn("OPENROUTER_API_KEY", request.env)
            self.assertFalse(any("docker" in argument for argument in request.argv))
        await self.sandbox.close()
        self.server.close.assert_awaited_once()
        self.assertTrue(self.sandbox.metadata()["cleanup"]["complete"])

    async def test_nono_is_passed_to_public_provider_factory(self) -> None:
        attempt = self.make_attempt("nono")
        sandbox = AttemptSandbox(attempt)
        await sandbox.start_verifier()
        self.assertEqual(self.factory.call_args.args[0], "nono")
        self.assertEqual(sandbox.metadata()["provider"], "nono")

    async def test_start_verifier_starts_neither_agent_nor_inference(self) -> None:
        await self.sandbox.start_verifier()
        self.inference_start.assert_not_awaited()
        self.assertEqual(self.runner.requests, [])
        self.assertFalse(self.sandbox.metadata()["hardware"]["requested"])
        await self.sandbox.run_grader("grader_tests/test_phase1_home.py::test_home", 1)
        self.assertEqual(len(self.runner.requests), 1)
        self.assertIn("pytest", self.runner.requests[0].argv)
        self.assertIn(
            "/run/current-system/sw/bin",
            self.runner.requests[0].env["PATH"].split(os.pathsep),
        )

    async def test_substitute_agent_skips_inference_and_uses_its_toolchain(self) -> None:
        from satyrn_sandbox.agent import SUBSTITUTE_AGENT

        self.attempt.agent = SUBSTITUTE_AGENT
        sandbox = AttemptSandbox(self.attempt)
        await sandbox.start()
        self.inference_start.assert_not_awaited()
        self.assertFalse(sandbox.metadata()["hardware"]["requested"])
        await sandbox.run_agent("instruction")
        request = self.runner.requests[0]
        self.assertEqual(request.argv[0], str(self.executables["python"]))
        self.assertNotIn("satyrn-local/qwen3.8-27b", request.argv)
        await sandbox.close()

    async def test_preflight_failure_prevents_agent_startup(self) -> None:
        self.provider.preflight_error = "missing namespace"
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.start()
        self.assertEqual(caught.exception.stage, "preflight")
        self.assertEqual(self.runner.requests, [])
        self.inference_start.assert_not_awaited()

    async def test_proxy_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.proxy_error = True
        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_agent("instruction")
        self.assertEqual(caught.exception.stage, "proxy")
        await self.sandbox.close()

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
