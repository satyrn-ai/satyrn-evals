from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch

from harbor.environments.base import ExecResult
from harbor.models.agent.context import AgentContext
from harbor.models.task.config import EnvironmentConfig, NetworkMode, NetworkPolicy
from harbor.models.trial.paths import TrialPaths

from satyrn_fence.harbor_environment import FenceEnvironment
from satyrn_fence.provider import FenceProvider
from satyrn_nono.harbor_environment import NonoEnvironment
from satyrn_nono.provider import NonoProvider
from satyrn_sandbox.harbor_agent import LocalQwenPiAgent
from satyrn_sandbox.process import CommandResult
from satyrn_sandbox.profile import PreflightResult


class FakeRunner:
    def __init__(self) -> None:
        self.requests = []

    async def run(self, request) -> CommandResult:
        self.requests.append(request)
        request.stdout_path.write_text("ok")
        request.stderr_path.write_text("")
        return CommandResult(0, "start", "finish", None)


class FakeProvider:
    def __init__(self, runner: FakeRunner) -> None:
        self.runner = runner
        self.requests = []
        self.preflight_calls = 0

    def preflight(self) -> PreflightResult:
        self.preflight_calls += 1
        return PreflightResult("1", "selected+commit", ("qualified",))

    def write_profile(self, request, destination: Path) -> str:
        self.requests.append(request)
        destination.write_text(json.dumps({"phase": request.phase}) + "\n")
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def create_runner(self) -> FakeRunner:
        return self.runner

    def package_revision(self) -> str:
        return "selected+commit"


class HarborEnvironmentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.environment_dir = self.root / "environment"
        self.environment_dir.mkdir()
        (self.root / "tests/grader_tests").mkdir(parents=True)
        (self.root / "tests/grader_tests/test_ok.py").write_text("def test_ok(): pass\n")
        self.model = self.root / "model.gguf"
        self.model.write_bytes(b"model")
        self.host_path = self.root / "host.json"
        self.host_path.write_text(json.dumps({
            "schema_version": 2,
            "providers": {
                "fence": {
                    "executable": "/bin/true",
                    "package_revision": "0.1.68+commit",
                },
                "nono": {"package_revision": "0.16.0"},
            },
            "inference_executable": "/bin/true",
            "inference_package_revision": "b9190+commit",
            "model_path": str(self.model),
            "model_sha256": hashlib.sha256(b"model").hexdigest(),
            "toolchain_paths": {
                "pi": ["/bin/true"],
                "python": ["/bin/true"],
                "llama.cpp": ["/bin/true"],
                "shell": ["/bin/true"],
            },
        }))

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def config(self, **changes) -> EnvironmentConfig:
        values = {
            "network_mode": NetworkMode.NO_NETWORK,
            "workdir": "/app",
            "env": {},
        }
        values.update(changes)
        return EnvironmentConfig(**values)

    def environment(
        self,
        config: EnvironmentConfig | None = None,
        provider: str = "fence",
        **kwargs,
    ):
        config = config or self.config()
        environment_class = {"fence": FenceEnvironment, "nono": NonoEnvironment}[provider]
        return environment_class(
            environment_dir=self.environment_dir,
            environment_name="agentclinic",
            session_id="agentclinic__test__env",
            trial_paths=TrialPaths(self.root / f"trial-{provider}"),
            task_env_config=config,
            network_policy=NetworkPolicy(
                network_mode=config.network_mode,
                allowed_hosts=config.allowed_hosts or [],
            ),
            host_profile_path=self.host_path,
            **kwargs,
        )

    def test_thin_classes_load_selected_provider_and_type(self) -> None:
        for provider, environment_class, provider_class in (
            ("fence", FenceEnvironment, FenceProvider),
            ("nono", NonoEnvironment, NonoProvider),
        ):
            with self.subTest(provider=provider):
                environment = self.environment(provider=provider)
                self.assertIsInstance(environment, environment_class)
                self.assertIsInstance(environment.provider, provider_class)
                self.assertEqual(environment.type(), provider)
                self.assertEqual(environment.host_profile_path, self.host_path)
                self.assertEqual(environment.metadata_path.parent.name, f"{provider}-metadata")

    def test_rejects_container_build_and_resource_declarations(self) -> None:
        invalid_configs = [
            self.config(docker_image="example:latest"),
            self.config(cpus=2),
            self.config(memory_mb=4096),
            self.config(storage_mb=1024),
            self.config(gpus=1),
            self.config(network_mode=NetworkMode.PUBLIC),
            self.config(network_mode=NetworkMode.ALLOWLIST, allowed_hosts=["example.com"]),
            self.config(workdir="/other"),
        ]
        for provider in ("fence", "nono"):
            for config in invalid_configs:
                with self.subTest(provider=provider, config=config):
                    with self.assertRaises((ValueError, RuntimeError)):
                        self.environment(config, provider)

    def test_rejects_dockerfiles_and_compose_files(self) -> None:
        for provider in ("fence", "nono"):
            for name in ("Dockerfile", "docker-compose.yaml", "compose.yaml"):
                with self.subTest(provider=provider, file=name):
                    for child in self.environment_dir.iterdir():
                        child.unlink()
                    (self.environment_dir / name).write_text("invalid")
                    with self.assertRaisesRegex(ValueError, "Docker|Compose"):
                        self.environment(provider=provider)
                    (self.environment_dir / name).unlink()

    def test_rejects_credentials_interpolation_and_unsupported_users(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider, kind="credential"):
                with self.assertRaisesRegex(ValueError, "Credential"):
                    self.environment(self.config(env={"API_KEY": "secret"}), provider)
            with self.subTest(provider=provider, kind="interpolation"):
                with self.assertRaisesRegex(ValueError, "interpolation"):
                    self.environment(self.config(env={"HOME_OVERRIDE": "${HOME}"}), provider)

    async def test_translates_container_paths_and_rejects_unknown_users(self) -> None:
        for provider in ("fence", "nono"):
            environment = self.environment(provider=provider)
            with self.assertRaisesRegex(ValueError, "invoking user"):
                await environment.exec("true", user="nobody")
            runner = FakeRunner()
            environment.runner = runner
            await environment.exec("python /tests/grade.py --out /logs/reward.txt")
            command = runner.requests[0].argv[2]
            self.assertIn(f"{environment.tests_root}/grade.py", command)
            self.assertIn(f"{environment.logs_root}/reward.txt", command)
            self.assertNotIn(" /tests/", command)

    async def test_exec_uses_shared_runner_and_structured_cwd(self) -> None:
        for provider in ("fence", "nono"):
            environment = self.environment(provider=provider)
            runner = FakeRunner()
            environment.runner = runner
            result = await environment.exec("printf ok", cwd="/app")
            self.assertEqual(result.return_code, 0)
            self.assertEqual(result.stdout, "ok")
            argv = runner.requests[0].argv
            self.assertEqual(argv[:2], ("sh", "-lc"))
            self.assertIn("cd ", argv[2])
            self.assertTrue(argv[2].endswith("printf ok"))
            self.assertEqual(runner.requests[0].cwd, environment.workspace)
            self.assertNotIn("OPENROUTER_API_KEY", runner.requests[0].env)

    async def test_common_lifecycle_writes_three_profiles_and_metadata(self) -> None:
        for provider in ("fence", "nono"):
            with self.subTest(provider=provider):
                environment = self.environment(provider=provider)
                runner = FakeRunner()
                fake_provider = FakeProvider(runner)
                environment.provider = fake_provider
                server = type("Server", (), {
                    "endpoint": "http://127.0.0.1:9931/v1",
                    "offload_evidence": "CUDA offload",
                    "close": AsyncMock(),
                })()
                await environment.start(False)
                with patch(
                    "satyrn_sandbox.harbor_environment.LocalQwenServer.start",
                    new=AsyncMock(return_value=server),
                ):
                    await environment.start_local_inference(0)
                await environment.prepare_verifier_snapshot()
                phases = {request.phase for request in fake_provider.requests}
                self.assertEqual(phases, {"agent", "verifier", "inference"})
                metadata = environment.metadata()
                self.assertEqual(metadata["provider"], provider)
                self.assertEqual(metadata["package_revision"], "selected+commit")
                for key in (
                    "agent_profile_sha256",
                    "verifier_profile_sha256",
                    "inference_profile_sha256",
                ):
                    self.assertEqual(len(metadata[key]), 64, key)
                self.assertTrue(environment._snapshot_ready)
                await environment.stop(delete=False)
                server.close.assert_awaited_once()

    async def test_delete_preserves_sandbox_metadata(self) -> None:
        for provider in ("fence", "nono"):
            environment = self.environment(provider=provider)
            await environment.stop(delete=True)
            self.assertFalse(environment.trial_root.exists())
            self.assertTrue(environment.metadata_path.is_file())

    async def test_structured_paths_map_to_declared_roots(self) -> None:
        for provider in ("fence", "nono"):
            environment = self.environment(provider=provider)
            source = self.root / "source.txt"
            source.write_text("expected")
            for target, root_name in (
                ("/app/nested/app.txt", "workspace"),
                ("/tests/nested/test.txt", "tests"),
                ("/logs/nested/log.txt", "logs"),
            ):
                with self.subTest(provider=provider, target=target):
                    await environment.upload_file(source, target)
                    copied = environment.trial_root / root_name / "nested" / target.rsplit("/", 1)[-1]
                    self.assertEqual(copied.read_text(), "expected")
            with self.assertRaisesRegex(ValueError, "declared"):
                await environment.upload_file(source, "/etc/passwd")


class FakeAgentEnvironment:
    def __init__(self, environment_dir: Path) -> None:
        self.environment_dir = environment_dir
        self.uploads = []
        self.inference_port = None
        self.exec_requests = []

    async def upload_dir(self, source, target) -> None:
        self.uploads.append((Path(source), target))

    async def start_local_inference(self, port: int) -> None:
        self.inference_port = port
        self.inference_endpoint = "http://127.0.0.1:9931/v1"

    async def exec(self, command: str, cwd=None, env=None, timeout_sec=None, user=None) -> ExecResult:
        self.exec_requests.append((command, cwd, env, timeout_sec, user))
        return ExecResult(stdout='{"type":"result"}\n', stderr="", return_code=0)


class LocalPiAgentTests(unittest.IsolatedAsyncioTestCase):
    async def test_agent_uses_local_endpoint_and_native_trajectory(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            environment = FakeAgentEnvironment(root / "environment")
            agent = LocalQwenPiAgent(
                logs_dir=root / "logs",
                model_name="satyrn-local/qwen3.8-27b",
            )
            await agent.setup(environment)
            context = AgentContext()
            await agent.run("Implement the task", environment, context)
            self.assertEqual(environment.inference_port, 0)
            self.assertEqual(environment.uploads, [(root / "environment", "/app")])
            command, cwd, env, _, _ = environment.exec_requests[0]
            self.assertIn("satyrn-local/qwen3.8-27b", command)
            self.assertNotIn("/app", command)
            self.assertNotIn("OPENROUTER", str(env))
            self.assertEqual(cwd, "/app")
            self.assertEqual((root / "logs/trajectory.jsonl").read_text(), '{"type":"result"}\n')
            self.assertEqual(context.metadata["endpoint"], "http://127.0.0.1:9931/v1")


if __name__ == "__main__":
    unittest.main()
