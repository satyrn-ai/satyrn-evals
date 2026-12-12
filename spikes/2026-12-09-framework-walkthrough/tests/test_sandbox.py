from __future__ import annotations

import hashlib
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from eval_spike.attempt import Attempt, grade_attempt, run_attempt
from eval_spike.config import parse_calculator_args
from eval_spike.sandbox import CalculatorSandbox, CalculatorStageError
from satyrn_sandbox.process import CommandResult
from satyrn_sandbox.profile import PreflightResult

TASK = Path(__file__).resolve().parents[1] / "tasks" / "calculator"


def write_host_profile(root: Path) -> Path:
    executables = {}
    for name in ("pi", "python", "llama-server", "fence", "node"):
        executable = root / name
        executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
        executables[name] = executable
    model = root / "model.gguf"
    model.write_bytes(b"model")
    path = root / "host.json"
    path.write_text(json.dumps({
        "schema_version": 2,
        "providers": {
            "fence": {
                "executable": str(executables["fence"]),
                "package_revision": "0.1.68+commit",
            },
            "nono": {"package_revision": "0.16.0"},
        },
        "inference_executable": str(executables["llama-server"]),
        "inference_package_revision": "b9190+commit",
        "model_path": str(model),
        "model_sha256": hashlib.sha256(b"model").hexdigest(),
        "toolchain_paths": {
            "pi": [str(executables["pi"])],
            "python": [str(executables["python"])],
            "llama.cpp": [str(executables["llama-server"])],
            "shell": [str(executables["pi"])],
            "node": [str(executables["node"])],
        },
    }))
    return path


class FakeRunner:
    def __init__(self) -> None:
        self.requests = []
        self.verifier_exit_code = 0
        self.fail_phase = None

    async def run(self, request) -> CommandResult:
        self.requests.append(request)
        phase = "verifier" if "node" in request.argv[0] else "agent"
        if self.fail_phase == phase:
            raise RuntimeError(f"{phase} failed")
        exit_code = self.verifier_exit_code if phase == "verifier" else 0
        return CommandResult(exit_code, "start", "stop", None)

    def phase(self, name: str):
        index = 1 if name == "verifier" else 0
        return self.requests[index]


class FakeProvider:
    def __init__(self, runner: FakeRunner) -> None:
        self.runner = runner
        self.preflight_error = None

    def preflight(self) -> PreflightResult:
        if self.preflight_error is not None:
            raise RuntimeError(self.preflight_error)
        return PreflightResult("1", "selected+commit", ("qualified",))

    def write_profile(self, request, destination: Path) -> str:
        content = json.dumps({
            "phase": request.phase,
            "hardware": request.hardware,
            "toolchains": list(request.toolchains),
        }, sort_keys=True) + "\n"
        destination.write_text(content)
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def create_runner(self) -> FakeRunner:
        return self.runner

    def package_revision(self) -> str:
        return "selected+commit"


class CalculatorSandboxTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.executables = {}
        for name in ("pi", "python", "llama-server", "fence", "node"):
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
                "node": [str(self.executables["node"])],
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
        patch(
            "eval_spike.sandbox.create_provider", return_value=self.provider
        ).start()
        self.inference_start = patch(
            "eval_spike.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=self.server),
        ).start()
        self.sandbox = CalculatorSandbox(self.attempt)

    def make_attempt(self, provider: str) -> Attempt:
        workspace = self.root / f"workspace-{provider}"
        artifacts = self.root / f"artifacts-{provider}"
        workspace.mkdir(exist_ok=True)
        artifacts.mkdir(exist_ok=True)
        for name in ("calculator.js", "calculator.test.js", "package.json"):
            (workspace / name).write_bytes((TASK / "base" / name).read_bytes())
        return Attempt(
            candidate="custom",
            config=parse_calculator_args(
                ["--sandbox", provider, "--host-profile", str(self.host_path)]
            ),
            run_id=f"test-{provider}",
            workspace=workspace,
            artifacts=artifacts,
        )

    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    async def test_agent_verifier_and_inference_use_separate_profiles(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader()
        agent, verifier = self.runner.requests
        self.assertNotEqual(agent.profile_path, verifier.profile_path)
        self.assertNotEqual(agent.profile_path, self.sandbox.inference_profile_path)
        self.assertEqual(
            json.loads(agent.profile_path.read_text())["phase"], "agent"
        )
        self.assertEqual(
            json.loads(verifier.profile_path.read_text())["phase"], "verifier"
        )
        self.assertEqual(
            json.loads(self.sandbox.inference_profile_path.read_text())["phase"],
            "inference",
        )
        self.assertEqual(
            self.inference_start.await_args.args[2],
            self.sandbox.inference_profile_path,
        )
        await self.sandbox.close()
        self.assertTrue(self.sandbox.metadata()["cleanup"]["complete"])

    async def test_verifier_declares_node_and_agent_does_not(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        await self.sandbox.run_grader()
        agent, verifier = self.runner.requests
        self.assertEqual(
            json.loads(agent.profile_path.read_text())["toolchains"], ["pi"]
        )
        self.assertEqual(
            json.loads(verifier.profile_path.read_text())["toolchains"],
            ["python", "node"],
        )
        await self.sandbox.close()

    async def test_agent_uses_local_model_without_hosted_credentials(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_agent("instruction")
        agent = self.runner.requests[0]
        self.assertIn("satyrn-local/qwen3.8-27b", agent.argv)
        self.assertNotIn("openrouter", " ".join(agent.argv))
        for name in agent.env:
            self.assertNotRegex(name, r"(?:API_?KEY|TOKEN|SECRET|CREDENTIAL)")
        self.assertFalse(any("docker" in argument for argument in agent.argv))
        await self.sandbox.close()

    async def test_grader_runs_node_in_the_verifier_snapshot(self) -> None:
        await self.sandbox.start()
        await self.sandbox.run_grader()
        verifier = self.runner.requests[-1]
        self.assertEqual(verifier.argv[0], str(self.executables["node"]))
        self.assertIn("--test", verifier.argv)
        self.assertEqual(verifier.cwd, self.sandbox.verifier_workspace)
        self.assertEqual(verifier.profile_path, self.sandbox.verifier_profile_path)
        self.assertNotEqual(verifier.cwd, self.attempt.workspace)
        self.assertIn(
            "/run/current-system/sw/bin",
            verifier.env["PATH"].split(os.pathsep),
        )
        await self.sandbox.close()

    async def test_grader_snapshot_copies_the_agent_workspace(self) -> None:
        await self.sandbox.start()
        (self.attempt.workspace / "calculator.js").write_text("export const x = 1;\n")
        await self.sandbox.run_grader()
        snapshot = self.sandbox.verifier_workspace / "calculator.js"
        self.assertEqual(snapshot.read_text(), "export const x = 1;\n")
        self.assertEqual(self.runner.requests[-1].cwd, self.sandbox.verifier_workspace)
        await self.sandbox.close()

    async def test_preflight_failure_prevents_start(self) -> None:
        self.provider.preflight_error = "missing namespace"
        with self.assertRaises(CalculatorStageError) as caught:
            await self.sandbox.start()
        self.assertEqual(caught.exception.stage, "preflight")
        self.assertEqual(self.runner.requests, [])
        self.inference_start.assert_not_awaited()

    async def test_agent_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "agent"
        with self.assertRaises(CalculatorStageError) as caught:
            await self.sandbox.run_agent("instruction")
        self.assertEqual(caught.exception.stage, "agent")
        await self.sandbox.close()

    async def test_verifier_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.runner.fail_phase = "verifier"
        with self.assertRaises(CalculatorStageError) as caught:
            await self.sandbox.run_grader()
        self.assertEqual(caught.exception.stage, "verifier")
        await self.sandbox.close()

    async def test_cleanup_failure_is_distinct(self) -> None:
        await self.sandbox.start()
        self.server.close.side_effect = RuntimeError("still running")
        with self.assertRaises(CalculatorStageError) as caught:
            await self.sandbox.close()
        self.assertEqual(caught.exception.stage, "cleanup")
        self.assertFalse(self.sandbox.metadata()["cleanup"]["complete"])


class CalculatorConfigTests(unittest.TestCase):
    def test_sandbox_selection_is_required(self) -> None:
        with self.assertRaises(SystemExit):
            parse_calculator_args([])

    def test_rejects_an_unsupported_sandbox(self) -> None:
        with self.assertRaises(SystemExit):
            parse_calculator_args(["--sandbox", "docker"])

    def test_selects_nono_with_a_host_profile(self) -> None:
        config = parse_calculator_args(
            ["--sandbox", "nono", "--host-profile", "/tmp/host.json"]
        )
        self.assertEqual(config.sandbox_provider, "nono")
        self.assertEqual(config.host_profile_path, Path("/tmp/host.json"))


class CalculatorGradeTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "workspace"
        self.artifacts = self.root / "artifacts"
        self.workspace.mkdir()
        self.artifacts.mkdir()
        for name in ("calculator.js", "calculator.test.js", "package.json"):
            (self.workspace / name).write_bytes((TASK / "base" / name).read_bytes())
        self.host_path = write_host_profile(self.root)
        self.attempt = Attempt(
            candidate="custom",
            config=parse_calculator_args(
                ["--sandbox", "fence", "--host-profile", str(self.host_path)]
            ),
            run_id="grade-test",
            workspace=self.workspace,
            artifacts=self.artifacts,
        )

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def result(self, exit_code: int) -> CommandResult:
        return CommandResult(exit_code, "start", "stop", None)

    def test_known_good_workspace_passes(self) -> None:
        self.attempt.agent_exit_code = 0
        grade = grade_attempt(self.attempt, self.result(0))
        self.assertTrue(grade["passed"])
        self.assertTrue(grade["oracle_passed"])
        self.assertTrue(grade["tests_unchanged"])
        self.assertEqual(grade["sandbox_provider"], "fence")

    def test_untouched_fixture_fails_the_oracle(self) -> None:
        self.attempt.agent_exit_code = 0
        grade = grade_attempt(self.attempt, self.result(1))
        self.assertFalse(grade["passed"])
        self.assertFalse(grade["oracle_passed"])
        self.assertTrue(grade["tests_unchanged"])
        self.assertEqual(grade["test_exit_code"], 1)

    def test_changed_tests_are_detected(self) -> None:
        (self.workspace / "calculator.test.js").write_text("test('x', () => {});\n")
        self.attempt.agent_exit_code = 0
        grade = grade_attempt(self.attempt, self.result(0))
        self.assertFalse(grade["passed"])
        self.assertFalse(grade["oracle_passed"])
        self.assertFalse(grade["tests_unchanged"])

    def test_agent_failure_fails_the_grade(self) -> None:
        self.attempt.agent_exit_code = 124
        grade = grade_attempt(self.attempt, self.result(0))
        self.assertFalse(grade["passed"])
        self.assertTrue(grade["oracle_passed"])
        self.assertEqual(grade["agent_exit_code"], 124)

    async def test_run_attempt_writes_a_sanitized_result(self) -> None:
        runner = FakeRunner()
        provider = FakeProvider(runner)
        server = type("FakeServer", (), {
            "offload_evidence": "CUDA offload",
            "endpoint": "http://127.0.0.1:9931/v1",
            "close": AsyncMock(),
        })()
        with (
            patch("eval_spike.sandbox.create_provider", return_value=provider),
            patch(
                "eval_spike.sandbox.LocalQwenServer.start",
                new=AsyncMock(return_value=server),
            ),
        ):
            grade = await run_attempt(self.attempt)
        self.assertTrue(grade["passed"])
        written = json.loads((self.artifacts / "result.json").read_text())
        self.assertEqual(written["sandbox_provider"], "fence")
        self.assertNotIn("image", written)
        self.assertNotIn(str(self.root), json.dumps(written))


if __name__ == "__main__":
    unittest.main()
