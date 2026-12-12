from __future__ import annotations

import asyncio
import json
import os
import signal
import sys
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from satyrn_nono import worker
from satyrn_nono.process import NonoProcessRunner
from satyrn_nono.process_groups import kill_process_groups
from satyrn_nono.profile import build_profile
from satyrn_sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_sandbox.process import CommandRequest
from satyrn_sandbox.profile import ProfileRequest


class LauncherTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes: list[asyncio.subprocess.Process] = []

    def tearDown(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                try:
                    os.killpg(process.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
        self.temporary.cleanup()

    async def start_launcher(
        self, argv: list[str], extra_env: dict[str, str] | None = None
    ) -> tuple[asyncio.subprocess.Process, dict]:
        request = {
            "argv": argv,
            "cwd": str(self.root),
            "env": {"PATH": os.environ.get("PATH", "")},
            "stdout_path": str(self.root / "stdout.log"),
            "stderr_path": str(self.root / "stderr.log"),
            "process_group_path": str(self.root / "process-group"),
        }
        request_path = self.root / "launcher-request.json"
        request_path.write_text(json.dumps(request))
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "satyrn_nono.launcher",
            str(request_path),
            cwd=self.root,
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
                **(extra_env or {}),
            },
            start_new_session=True,
        )
        self.processes.append(process)
        return process, request

    async def test_streams_both_output_files_while_child_is_active(self) -> None:
        code = (
            "import os,time;os.write(1,b'out\\n');os.write(2,b'err\\n');"
            "time.sleep(1.5)"
        )
        process, request = await self.start_launcher([sys.executable, "-c", code])
        deadline = time.monotonic() + 1.0
        while time.monotonic() < deadline:
            try:
                stdout = Path(request["stdout_path"]).read_text()
                stderr = Path(request["stderr_path"]).read_text()
            except FileNotFoundError:
                await asyncio.sleep(0.02)
                continue
            if "out" in stdout and "err" in stderr:
                break
            await asyncio.sleep(0.02)
        self.assertIsNone(process.returncode)
        self.assertIn("out", Path(request["stdout_path"]).read_text())
        self.assertIn("err", Path(request["stderr_path"]).read_text())
        self.assertEqual(await asyncio.wait_for(process.wait(), 3), 0)

    async def test_preserves_argument_boundaries_and_exit_status(self) -> None:
        arguments = ["two words", ";printf injected", "$HOME"]
        code = (
            "import json,sys;print(json.dumps(sys.argv[1:]));"
            "raise SystemExit(7)"
        )
        process, request = await self.start_launcher(
            [sys.executable, "-c", code, *arguments]
        )
        self.assertEqual(await asyncio.wait_for(process.wait(), 3), 7)
        self.assertEqual(
            json.loads(Path(request["stdout_path"]).read_text()), arguments
        )
        self.assertFalse((self.root / "injected").exists())

    async def test_child_receives_prepared_proxy_environment(self) -> None:
        process, request = await self.start_launcher(
            [sys.executable, "-c", "import os; print(os.environ.get('HTTP_PROXY', 'missing'))"],
            extra_env={"HTTP_PROXY": "http://127.0.0.1:1234"},
        )
        self.assertEqual(await asyncio.wait_for(process.wait(), 3), 0)
        self.assertEqual(
            Path(request["stdout_path"]).read_text().strip(),
            "http://127.0.0.1:1234",
        )

    async def test_missing_executable_returns_127_and_closes_files(self) -> None:
        missing = self.root / "missing-executable"
        process, request = await self.start_launcher([str(missing)])
        self.assertEqual(await asyncio.wait_for(process.wait(), 3), 127)
        self.assertIn("missing-executable", Path(request["stderr_path"]).read_text())
        for key in ("stdout_path", "stderr_path", "process_group_path"):
            path = Path(request[key])
            path.unlink()
            self.assertFalse(path.exists())


class NonoRuntimeDeclarationTests(unittest.TestCase):
    def test_inference_declares_python_and_base_launcher_runtime(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            host = HostProfile(
                providers={"nono": NonoProviderConfig("0.16.0")},
                inference_executable=root / "llama-server",
                inference_package_revision="b9190+commit",
                model_path=root / "model.gguf",
                model_sha256="0" * 64,
                toolchain_paths={
                    "pi": (root / "pi-runtime",),
                    "python": (root / "python-runtime",),
                    "llama.cpp": (root / "llama-runtime",),
                    "shell": (root / "shell-runtime",),
                },
            )
            request = ProfileRequest(
                phase="inference",
                trial_root=root / "trial",
                workspace=root / "workspace",
                verifier_root=root / "verifier",
                scratch_root=root / "scratch",
                pi_state=None,
                inference_port=9931,
                hardware=False,
            )
            profile = build_profile(request, host)
        grants = {grant["path"]: grant for grant in profile["filesystem"]}
        self.assertIn(str(root / "python-runtime"), grants)
        self.assertEqual(grants["/dev/null"]["access"], "read_write")
        self.assertEqual(grants["/dev/urandom"]["access"], "read")


class FakeWorkerProcess:
    def __init__(self, result: dict | None = None, hang: bool = False) -> None:
        self.result = result
        self.hang = hang
        self.returncode: int | None = None
        self.pid = 742001
        self.request_path: Path | None = None
        self.finished = asyncio.Event()

    def finish(self, exit_code: int) -> None:
        if self.returncode is not None:
            return
        if self.result is not None and self.request_path is not None:
            request = json.loads(self.request_path.read_text())
            Path(request["result_path"]).write_text(json.dumps(self.result))
        self.returncode = exit_code
        self.finished.set()

    async def wait(self) -> int:
        if not self.hang:
            self.finish(0)
        await self.finished.wait()
        return self.returncode


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.profile = self.root / "profile.json"
        self.profile.write_text(json.dumps({
            "schema_version": 1,
            "phase": "verifier",
            "scratch_root": str(self.root),
            "enforcement_mode": "seccomp",
            "filesystem": [],
            "network": {"mode": "block_network"},
        }))
        self.fake: FakeWorkerProcess | None = None
        self.cleanup_error = None
        self.killed_groups: set[int] = set()
        self.on_descendant_kill = None
        patch(
            "satyrn_nono.process.asyncio.create_subprocess_exec",
            side_effect=self.create_worker,
        ).start()
        patch(
            "satyrn_nono.process.kill_process_groups",
            side_effect=self.kill_groups,
        ).start()
        patch(
            "satyrn_nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 0.05
        ).start()

    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    async def create_worker(self, *arguments, **kwargs):
        self.fake.request_path = Path(arguments[3])
        return self.fake

    def kill_groups(self, groups: set[int]) -> None:
        self.killed_groups |= set(groups)
        if self.cleanup_error is not None:
            raise OSError(self.cleanup_error)
        if self.fake is None:
            return
        if self.fake.pid in groups and self.fake.returncode is None:
            self.fake.finish(-9)
        elif set(groups) - {self.fake.pid} and self.on_descendant_kill is not None:
            self.on_descendant_kill()

    def request(self, timeout: float = 1) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "print('ok')"),
            cwd=self.root,
            env={},
            profile_path=self.profile,
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=timeout,
        )

    async def run_command(self, fake: FakeWorkerProcess, timeout: float = 1):
        self.fake = fake
        return await NonoProcessRunner().run(self.request(timeout))

    async def test_normal_exit_returns_worker_result(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 0)
        self.assertIsNone(result.cleanup_error)
        self.assertNotIn(self.fake.pid, self.killed_groups)

    async def test_stop_leaves_a_live_worker_to_finish_its_own_result(self) -> None:
        fake = FakeWorkerProcess({"exit_code": 137})
        self.on_descendant_kill = lambda: fake.finish(137)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        control = fake.request_path.parent
        (control / "process-group").write_text("742002\n")
        await running.stop()
        result = await running.wait()
        self.assertIn(742002, self.killed_groups)
        self.assertNotIn(fake.pid, self.killed_groups)
        self.assertEqual(result.exit_code, 137)
        self.assertIsNone(result.cleanup_error)

    async def test_stop_kills_the_worker_when_it_does_not_exit(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        control = fake.request_path.parent
        (control / "process-group").write_text("742003\n")
        await running.stop()
        self.assertIn(742003, self.killed_groups)
        self.assertIn(fake.pid, self.killed_groups)
        self.assertIsNotNone(fake.returncode)

    async def test_missing_executable_returns_127(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 127}))
        self.assertEqual(result.exit_code, 127)

    async def test_worker_startup_failure_returns_125(self) -> None:
        result = await self.run_command(FakeWorkerProcess())
        self.assertEqual(result.exit_code, 125)
        self.assertIn("worker", result.cleanup_error)

    async def test_timeout_returns_124_after_cleanup(self) -> None:
        result = await self.run_command(FakeWorkerProcess(hang=True), timeout=0.05)
        self.assertEqual(result.exit_code, 124)
        self.assertIn(self.fake.pid, self.killed_groups)

    async def test_external_cancellation_cleans_and_propagates(self) -> None:
        self.fake = FakeWorkerProcess(hang=True)
        running = await NonoProcessRunner().start(self.request(30))
        task = asyncio.create_task(running.wait())
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertIn(self.fake.pid, self.killed_groups)

    async def test_proxy_startup_failure_is_structured(self) -> None:
        result = await self.run_command(FakeWorkerProcess({
            "exit_code": 125,
            "error_stage": "proxy",
            "error": "proxy failed",
        }))
        self.assertEqual(result.exit_code, 125)
        self.assertIn("proxy", result.cleanup_error)

    async def test_cleanup_failure_returns_125(self) -> None:
        self.cleanup_error = "injected cleanup failure"
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 125)
        self.assertIn("injected", result.cleanup_error)


def write_worker_request(
    root: Path, phase: str = "agent", env: dict[str, str] | None = None
) -> Path:
    profile = root / "profile.json"
    network = {"mode": "block_network"}
    if phase == "agent":
        network = {
            "mode": "proxy_only",
            "allowed_hosts": ["127.0.0.1", "localhost"],
        }
    profile.write_text(json.dumps({
        "schema_version": 1,
        "phase": phase,
        "scratch_root": str(root),
        "enforcement_mode": "seccomp",
        "filesystem": [],
        "network": network,
        "environment": {"NO_PROXY": "", "no_proxy": ""},
    }))
    for name in ("stdout.log", "stderr.log", "process-group", "result.json"):
        (root / name).touch()
    request = {
        "argv": [sys.executable, "-c", "print('ok')"],
        "cwd": str(root),
        "env": env or {},
        "profile_path": str(profile),
        "stdout_path": str(root / "stdout.log"),
        "stderr_path": str(root / "stderr.log"),
        "process_group_path": str(root / "process-group"),
        "result_path": str(root / "result.json"),
    }
    path = root / "worker-request.json"
    path.write_text(json.dumps(request))
    return path


class WorkerTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.proxy = Mock()
        self.proxy.sandbox_env.return_value = {
            "HTTP_PROXY": "http://127.0.0.1:1234",
            "NO_PROXY": "must-not-survive",
        }
        self.caps = Mock()
        self.exec_result = SimpleNamespace(exit_code=0, stdout=b"", stderr=b"")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def execute(self, env: dict[str, str] | None = None):
        return worker.execute(write_worker_request(self.root, env=env))

    def test_proxy_environment_is_scoped_and_shutdown_runs(self) -> None:
        with (
            patch("satyrn_nono.worker.start_proxy", return_value=self.proxy),
            patch("satyrn_nono.worker.capabilities_from_profile", return_value=self.caps),
            patch("satyrn_nono.worker.sandboxed_exec", return_value=self.exec_result) as execute,
        ):
            self.execute()
        environment = dict(execute.call_args.kwargs["env"])
        self.assertEqual(environment["NO_PROXY"], "")
        self.assertEqual(environment["no_proxy"], "")
        self.assertFalse(execute.call_args.kwargs["inherit_env"])
        self.proxy.shutdown.assert_called_once_with()
        result = json.loads((self.root / "result.json").read_text())
        self.assertEqual(result["exit_code"], 0)

    def test_launcher_runtime_preserves_declared_pythonpath(self) -> None:
        with (
            patch("satyrn_nono.worker.start_proxy", return_value=self.proxy),
            patch("satyrn_nono.worker.capabilities_from_profile", return_value=self.caps),
            patch("satyrn_nono.worker.sandboxed_exec", return_value=self.exec_result) as execute,
        ):
            self.execute({"PYTHONPATH": "/declared/site-packages"})
        environment = dict(execute.call_args.kwargs["env"])
        self.assertIn(
            "/declared/site-packages",
            environment["PYTHONPATH"].split(os.pathsep),
        )

    def test_sandbox_failure_still_shuts_down_proxy(self) -> None:
        with (
            patch("satyrn_nono.worker.start_proxy", return_value=self.proxy),
            patch("satyrn_nono.worker.capabilities_from_profile", return_value=self.caps),
            patch("satyrn_nono.worker.sandboxed_exec", side_effect=RuntimeError("apply failed")),
        ):
            self.execute()
        self.proxy.shutdown.assert_called_once_with()
        result = json.loads((self.root / "result.json").read_text())
        self.assertEqual(result["exit_code"], 125)
        self.assertEqual(result["error_stage"], "sandbox")

    def test_proxy_startup_failure_does_not_start_sandbox(self) -> None:
        with (
            patch("satyrn_nono.worker.start_proxy", side_effect=RuntimeError("proxy failed")),
            patch("satyrn_nono.worker.sandboxed_exec") as execute,
        ):
            self.execute()
        execute.assert_not_called()
        result = json.loads((self.root / "result.json").read_text())
        self.assertEqual(result["exit_code"], 125)
        self.assertEqual(result["error_stage"], "proxy")

    def test_proxy_shutdown_failure_is_cleanup_failure(self) -> None:
        self.proxy.shutdown.side_effect = RuntimeError("shutdown failed")
        with (
            patch("satyrn_nono.worker.start_proxy", return_value=self.proxy),
            patch("satyrn_nono.worker.capabilities_from_profile", return_value=self.caps),
            patch("satyrn_nono.worker.sandboxed_exec", return_value=self.exec_result),
        ):
            self.execute()
        result = json.loads((self.root / "result.json").read_text())
        self.assertEqual(result["exit_code"], 125)
        self.assertEqual(result["error_stage"], "proxy")


def process_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    if Path("/proc").is_dir():
        try:
            return Path(f"/proc/{pid}/stat").read_text().split()[2] != "Z"
        except (FileNotFoundError, IndexError):
            return False
    return True


class ProcessGroupTests(unittest.IsolatedAsyncioTestCase):
    async def test_recorded_group_includes_child_and_grandchild(self) -> None:
        launcher = LauncherTests()
        launcher.setUp()
        try:
            grandchild_code = "import time;time.sleep(30)"
            child_code = (
                "import subprocess,sys,time;"
                "p=subprocess.Popen([sys.executable,'-c',%r]);"
                "print(p.pid,flush=True);time.sleep(30)" % grandchild_code
            )
            process, request = await launcher.start_launcher(
                [sys.executable, "-c", child_code]
            )
            group_path = Path(request["process_group_path"])
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline:
                try:
                    group_ready = group_path.read_text().strip()
                    output_ready = Path(request["stdout_path"]).read_text().strip()
                except FileNotFoundError:
                    await asyncio.sleep(0.02)
                    continue
                if group_ready and output_ready:
                    break
                await asyncio.sleep(0.02)
            group = int(group_path.read_text())
            grandchild = int(Path(request["stdout_path"]).read_text())
            self.assertTrue(process_running(group))
            self.assertTrue(process_running(grandchild))
            kill_process_groups({process.pid, group})
            await asyncio.wait_for(process.wait(), 2)
            deadline = time.monotonic() + 2
            while time.monotonic() < deadline and (
                process_running(group) or process_running(grandchild)
            ):
                await asyncio.sleep(0.02)
            self.assertFalse(process_running(group))
            self.assertFalse(process_running(grandchild))
        finally:
            launcher.tearDown()


if __name__ == "__main__":
    unittest.main()
