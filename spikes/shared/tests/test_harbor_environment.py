from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace

from harbor.environments.base import ExecResult
from harbor.models.agent.context import AgentContext
from harbor.models.task.config import EnvironmentConfig, NetworkMode, NetworkPolicy
from harbor.models.trial.paths import TrialPaths

from satyrn_fence.harbor_agent import LocalQwenPiAgent
from satyrn_fence.harbor_environment import FenceEnvironment
from satyrn_fence.process import CommandResult


class FenceEnvironmentTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.environment_dir = self.root / "environment"
        self.environment_dir.mkdir()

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

    def environment(self, config: EnvironmentConfig | None = None, **kwargs) -> FenceEnvironment:
        config = config or self.config()
        return FenceEnvironment(
            environment_dir=self.environment_dir,
            environment_name="agentclinic",
            session_id="agentclinic__test__env",
            trial_paths=TrialPaths(self.root / "trial"),
            task_env_config=config,
            network_policy=NetworkPolicy(
                network_mode=config.network_mode,
                allowed_hosts=config.allowed_hosts or [],
            ),
            **kwargs,
        )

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
        for config in invalid_configs:
            with self.subTest(config=config):
                with self.assertRaises((ValueError, RuntimeError)):
                    self.environment(config)

    def test_rejects_dockerfiles_and_compose_files(self) -> None:
        for name in ("Dockerfile", "docker-compose.yaml", "compose.yaml"):
            with self.subTest(file=name):
                for child in self.environment_dir.iterdir():
                    child.unlink()
                (self.environment_dir / name).write_text("invalid")
                with self.assertRaisesRegex(ValueError, "Docker|Compose"):
                    self.environment()

    async def test_rejects_user_override_and_container_paths_in_commands(self) -> None:
        environment = self.environment()
        with self.assertRaisesRegex(ValueError, "user"):
            await environment.exec("true", user="root")
        for command in ("cd /app", "python /tests/grade.py", "cat /logs/verifier/reward.txt"):
            with self.subTest(command=command):
                with self.assertRaisesRegex(ValueError, "path parameters"):
                    await environment.exec(command)

    async def test_exec_uses_shared_runner_and_structured_cwd(self) -> None:
        environment = self.environment()
        environment.host = SimpleNamespace(toolchain_paths={
            "pi": (Path("/bin/true"),),
            "python": (Path("/bin/true"),),
            "llama.cpp": (Path("/bin/true"),),
        })
        requests = []

        class Runner:
            async def run(self, request):
                requests.append(request)
                request.stdout_path.write_text("ok")
                request.stderr_path.write_text("")
                return CommandResult(0, "start", "finish", None)

        environment.runner = Runner()
        result = await environment.exec("printf ok", cwd="/app")
        self.assertEqual(result.return_code, 0)
        self.assertEqual(result.stdout, "ok")
        self.assertEqual(requests[0].argv, ("bash", "-lc", "printf ok"))
        self.assertEqual(requests[0].cwd, environment.workspace)
        self.assertNotIn("OPENROUTER_API_KEY", requests[0].env)

    async def test_delete_preserves_sandbox_metadata(self) -> None:
        environment = self.environment()
        await environment.stop(delete=True)
        self.assertFalse(environment.trial_root.exists())
        self.assertTrue(environment.metadata_path.is_file())

    async def test_structured_paths_map_to_declared_roots(self) -> None:
        environment = self.environment()
        source = self.root / "source.txt"
        source.write_text("expected")
        for target, root_name in (
            ("/app/nested/app.txt", "workspace"),
            ("/tests/nested/test.txt", "tests"),
            ("/logs/nested/log.txt", "logs"),
        ):
            with self.subTest(target=target):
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
