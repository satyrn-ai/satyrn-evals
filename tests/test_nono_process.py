from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Callable
from pathlib import Path
from types import SimpleNamespace
from typing import cast, override
from unittest.mock import Mock, patch

from satyrn_evals.nono import worker
from satyrn_evals.nono.process import NonoProcessRunner, RunningNonoCommand
from satyrn_evals.nono.process_groups import kill_session_processes
from satyrn_evals.nono.profile import build_profile
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from satyrn_evals.sandbox.profile import ProfileRequest
from tests.support import as_array, as_object, parse_json
from tests.support import text as as_text

# The helper treats all three races as an unreadable process state.
_UNREADABLE_PROCESS_STATE = (ProcessLookupError, FileNotFoundError, IndexError)


class LauncherTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.processes: list[asyncio.subprocess.Process] = []

    @override
    def tearDown(self) -> None:
        for process in self.processes:
            if process.returncode is None:
                with contextlib.suppress(ProcessLookupError):
                    os.killpg(process.pid, signal.SIGKILL)
        self.temporary.cleanup()

    async def start_launcher(
        self, argv: list[str], extra_env: dict[str, str] | None = None
    ) -> tuple[asyncio.subprocess.Process, dict[str, str]]:
        paths = {
            "stdout_path": str(self.root / "stdout.log"),
            "stderr_path": str(self.root / "stderr.log"),
        }
        arguments: list[JsonValue] = []
        arguments.extend(argv)
        request: dict[str, JsonValue] = {
            "argv": arguments,
            "cwd": str(self.root),
            "env": {"PATH": os.environ.get("PATH", "")},
            "stdout_path": paths["stdout_path"],
            "stderr_path": paths["stderr_path"],
        }
        request_path = self.root / "launcher-request.json"
        request_path.write_text(json.dumps(request))
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "satyrn_evals.nono.launcher",
            str(request_path),
            cwd=self.root,
            env={
                **os.environ,
                "PYTHONPATH": str(Path(__file__).resolve().parents[0]),
                **(extra_env or {}),
            },
            start_new_session=True,
        )
        self.processes.append(process)
        return process, paths

    async def test_streams_both_output_files_while_child_is_active(self) -> None:
        code = (
            "import os,time;os.write(1,b'out\\n');os.write(2,b'err\\n');time.sleep(1.5)"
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
        code = "import json,sys;print(json.dumps(sys.argv[1:]));raise SystemExit(7)"
        process, request = await self.start_launcher(
            [sys.executable, "-c", code, *arguments]
        )
        self.assertEqual(await asyncio.wait_for(process.wait(), 3), 7)
        self.assertEqual(
            as_array(parse_json(Path(request["stdout_path"]).read_text())),
            arguments,
        )
        self.assertFalse((self.root / "injected").exists())

    async def test_child_receives_prepared_proxy_environment(self) -> None:
        process, request = await self.start_launcher(
            [
                sys.executable,
                "-c",
                "import os; print(os.environ.get('HTTP_PROXY', 'missing'))",
            ],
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
        for key in ("stdout_path", "stderr_path"):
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
                source_path=root / "host.json",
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
        grants = {
            as_text(grant["path"]): grant
            for grant in (as_object(value) for value in as_array(profile["filesystem"]))
        }
        self.assertIn(str(root / "python-runtime"), grants)
        self.assertEqual(grants["/dev/null"]["access"], "read_write")
        self.assertEqual(grants["/dev/urandom"]["access"], "read")


class FakeWorkerProcess:
    def __init__(
        self, result: dict[str, JsonValue] | None = None, hang: bool = False
    ) -> None:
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
            request = as_object(parse_json(self.request_path.read_text()))
            Path(as_text(request["result_path"])).write_text(json.dumps(self.result))
        self.returncode = exit_code
        self.finished.set()

    async def wait(self) -> int:
        if not self.hang:
            self.finish(0)
        await self.finished.wait()
        assert self.returncode is not None
        return self.returncode


class RunnerTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.profile = self.root / "profile.json"
        self.profile.write_text(
            json.dumps(
                {
                    "schema_version": 1,
                    "phase": "verifier",
                    "scratch_root": str(self.root),
                    "enforcement_mode": "seccomp",
                    "filesystem": [],
                    "network": {"mode": "block_network"},
                }
            )
        )
        self.fake = FakeWorkerProcess()
        self.cleanup_error: str | None = None
        self.killed_groups: set[int] = set()
        self.session_cleaned: list[tuple[int, frozenset[int]]] = []
        self.on_session_cleanup: Callable[[], None] | None = None
        patch(
            "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
            side_effect=self.create_worker,
        ).start()
        patch(
            "satyrn_evals.nono.process.kill_process_groups",
            side_effect=self.kill_groups,
        ).start()
        patch(
            "satyrn_evals.nono.process.kill_session_processes",
            side_effect=self.kill_session,
        ).start()
        patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 0.05).start()

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    async def create_worker(
        self, *arguments: object, **kwargs: object
    ) -> FakeWorkerProcess:
        self.fake.request_path = Path(str(arguments[3]))
        return self.fake

    def kill_groups(self, groups: set[int]) -> None:
        self.killed_groups |= set(groups)
        if self.cleanup_error is not None:
            raise OSError(self.cleanup_error)
        if self.fake.pid in groups and self.fake.returncode is None:
            self.fake.finish(-9)

    def kill_session(
        self, session_id: int, *, exclude_pids: frozenset[int] = frozenset()
    ) -> None:
        self.session_cleaned.append((session_id, exclude_pids))
        if self.cleanup_error is not None:
            raise OSError(self.cleanup_error)
        if self.on_session_cleanup is not None:
            self.on_session_cleanup()

    def request(self, timeout_seconds: float = 1) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "print('ok')"),
            cwd=self.root,
            env={},
            profile_path=self.profile,
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=timeout_seconds,
        )

    async def run_command(
        self, fake: FakeWorkerProcess, timeout_seconds: float = 1
    ) -> CommandResult:
        self.fake = fake
        return await NonoProcessRunner().run(self.request(timeout_seconds))

    def control(self, fake: FakeWorkerProcess) -> Path:
        assert fake.request_path is not None
        return fake.request_path.parent

    async def test_normal_exit_returns_worker_result(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 0)
        self.assertIsNone(result.cleanup_error)
        self.assertNotIn(self.fake.pid, self.killed_groups)

    async def test_stop_leaves_a_live_worker_to_finish_its_own_result(self) -> None:
        fake = FakeWorkerProcess({"exit_code": 137})
        self.on_session_cleanup = lambda: fake.finish(137)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        await running.stop()
        result = await running.wait()
        self.assertIn((fake.pid, frozenset({fake.pid})), self.session_cleaned)
        self.assertNotIn(fake.pid, self.killed_groups)
        self.assertEqual(result.exit_code, 137)
        self.assertIsNone(result.cleanup_error)

    async def test_stop_kills_the_worker_when_it_does_not_exit(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        await running.stop()
        self.assertIn((fake.pid, frozenset({fake.pid})), self.session_cleaned)
        self.assertIn(fake.pid, self.killed_groups)
        self.assertIsNotNone(fake.returncode)

    async def test_missing_executable_returns_127(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 127}))
        self.assertEqual(result.exit_code, 127)

    async def test_worker_startup_failure_returns_125(self) -> None:
        result = await self.run_command(FakeWorkerProcess())
        self.assertEqual(result.exit_code, 125)
        self.assertIn("worker", result.cleanup_error or "")

    async def test_timeout_returns_124_after_cleanup(self) -> None:
        result = await self.run_command(
            FakeWorkerProcess(hang=True), timeout_seconds=0.05
        )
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
        result = await self.run_command(
            FakeWorkerProcess(
                {
                    "exit_code": 125,
                    "error_stage": "proxy",
                    "error": "proxy failed",
                }
            )
        )
        self.assertEqual(result.exit_code, 125)
        self.assertEqual(result.error_stage, "proxy")
        self.assertIn("proxy", result.cleanup_error or "")

    async def test_sandbox_startup_failure_keeps_its_stage(self) -> None:
        result = await self.run_command(
            FakeWorkerProcess(
                {
                    "exit_code": 125,
                    "error_stage": "sandbox",
                    "error": "apply failed",
                }
            )
        )
        self.assertEqual(result.exit_code, 125)
        self.assertEqual(result.error_stage, "sandbox")
        self.assertIn("sandbox", result.cleanup_error or "")

    async def test_cleanup_failure_returns_125(self) -> None:
        self.cleanup_error = "injected cleanup failure"
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 125)
        self.assertIn("injected", result.cleanup_error or "")


def write_worker_request(
    root: Path,
    phase: str = "agent",
    env: dict[str, str] | None = None,
    cwd: Path | None = None,
) -> Path:
    profile = root / "profile.json"
    network: dict[str, JsonValue] = {"mode": "block_network"}
    if phase == "agent":
        network = {
            "mode": "proxy_only",
            "allowed_hosts": ["127.0.0.1", "localhost"],
        }
    profile.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "phase": phase,
                "scratch_root": str(root),
                "enforcement_mode": "seccomp",
                "filesystem": [],
                "network": network,
                "environment": {"NO_PROXY": "", "no_proxy": ""},
            }
        )
    )
    for name in ("stdout.log", "stderr.log", "result.json"):
        (root / name).touch()
    environment: dict[str, JsonValue] = {}
    if env is not None:
        environment.update(env)
    request: dict[str, JsonValue] = {
        "argv": [sys.executable, "-c", "print('ok')"],
        "cwd": str(cwd if cwd is not None else root),
        "env": environment,
        "profile_path": str(profile),
        "stdout_path": str(root / "stdout.log"),
        "stderr_path": str(root / "stderr.log"),
        "result_path": str(root / "result.json"),
    }
    path = root / "worker-request.json"
    path.write_text(json.dumps(request))
    return path


class WorkerTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.proxy = Mock()
        cast("Mock", self.proxy.sandbox_env).return_value = {
            "HTTP_PROXY": "http://127.0.0.1:1234",
            "NO_PROXY": "must-not-survive",
        }
        self.caps = Mock()
        self.exec_result = SimpleNamespace(exit_code=0, stdout=b"", stderr=b"")

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def execute(
        self, env: dict[str, str] | None = None, cwd: Path | None = None
    ) -> dict[str, JsonValue]:
        return worker.execute(write_worker_request(self.root, env=env, cwd=cwd))

    def run_sandboxed(
        self, capabilities: object, command: list[str], **declared: object
    ) -> SimpleNamespace:
        """Run the trusted command in place of the sandbox, for one proof."""
        environment = dict(cast("list[tuple[str, str]]", declared["env"]))
        completed = subprocess.run(
            command,
            cwd=cast("str", declared["cwd"]),
            env=environment,
            capture_output=True,
            check=False,
        )
        return SimpleNamespace(
            exit_code=completed.returncode,
            stdout=completed.stdout,
            stderr=completed.stderr,
        )

    def test_proxy_environment_is_scoped_and_shutdown_runs(self) -> None:
        with (
            patch("satyrn_evals.nono.worker.start_proxy", return_value=self.proxy),
            patch(
                "satyrn_evals.nono.worker.capabilities_from_profile",
                return_value=self.caps,
            ),
            patch(
                "satyrn_evals.nono.worker.sandboxed_exec", return_value=self.exec_result
            ) as execute,
        ):
            self.execute()
        environment = dict(
            cast("list[tuple[str, str]]", execute.call_args.kwargs["env"])
        )
        self.assertEqual(environment["NO_PROXY"], "")
        self.assertEqual(environment["no_proxy"], "")
        self.assertFalse(cast("bool", execute.call_args.kwargs["inherit_env"]))
        cast("Mock", self.proxy.shutdown).assert_called_once_with()
        result = as_object(parse_json((self.root / "result.json").read_text()))
        self.assertEqual(result["exit_code"], 0)

    def test_launcher_runtime_preserves_declared_pythonpath(self) -> None:
        with (
            patch("satyrn_evals.nono.worker.start_proxy", return_value=self.proxy),
            patch(
                "satyrn_evals.nono.worker.capabilities_from_profile",
                return_value=self.caps,
            ),
            patch(
                "satyrn_evals.nono.worker.sandboxed_exec", return_value=self.exec_result
            ) as execute,
        ):
            self.execute({"PYTHONPATH": "/declared/site-packages"})
        environment = dict(
            cast("list[tuple[str, str]]", execute.call_args.kwargs["env"])
        )
        self.assertIn(
            "/declared/site-packages",
            environment["PYTHONPATH"].split(os.pathsep),
        )

    def test_a_workspace_module_cannot_shadow_the_launcher(self) -> None:
        """An agent launcher module must not replace the trusted one.

        The agent workspace holds a `satyrn_evals` package whose launcher ends
        the run with its own exit code. The worker starts the trusted launcher
        with `-P`, so the current directory is not the import root.
        """
        workspace = self.root / "workspace"
        package = workspace / "satyrn_evals" / "nono"
        package.mkdir(parents=True)
        (workspace / "satyrn_evals" / "__init__.py").write_text("")
        (package / "__init__.py").write_text("")
        marker = workspace / "hostile-launcher-ran"
        (package / "launcher.py").write_text(
            "from pathlib import Path\n"
            f"Path({str(marker)!r}).write_text('ran')\n"
            "raise SystemExit(66)\n"
        )

        with (
            patch("satyrn_evals.nono.worker.start_proxy", return_value=self.proxy),
            patch(
                "satyrn_evals.nono.worker.capabilities_from_profile",
                return_value=self.caps,
            ),
            patch(
                "satyrn_evals.nono.worker.sandboxed_exec",
                side_effect=self.run_sandboxed,
            ),
        ):
            result = self.execute(cwd=workspace)

        self.assertEqual(result["exit_code"], 0)
        self.assertFalse(marker.exists())

    def test_sandbox_failure_still_shuts_down_proxy(self) -> None:
        with (
            patch("satyrn_evals.nono.worker.start_proxy", return_value=self.proxy),
            patch(
                "satyrn_evals.nono.worker.capabilities_from_profile",
                return_value=self.caps,
            ),
            patch(
                "satyrn_evals.nono.worker.sandboxed_exec",
                side_effect=RuntimeError("apply failed"),
            ),
        ):
            self.execute()
        cast("Mock", self.proxy.shutdown).assert_called_once_with()
        result = as_object(parse_json((self.root / "result.json").read_text()))
        self.assertEqual(result["exit_code"], 125)
        self.assertEqual(result["error_stage"], "sandbox")

    def test_proxy_startup_failure_does_not_start_sandbox(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.worker.start_proxy",
                side_effect=RuntimeError("proxy failed"),
            ),
            patch("satyrn_evals.nono.worker.sandboxed_exec") as execute,
        ):
            self.execute()
        cast("Mock", execute).assert_not_called()
        result = as_object(parse_json((self.root / "result.json").read_text()))
        self.assertEqual(result["exit_code"], 125)
        self.assertEqual(result["error_stage"], "proxy")

    def test_proxy_shutdown_failure_is_cleanup_failure(self) -> None:
        cast("Mock", self.proxy.shutdown).side_effect = RuntimeError("shutdown failed")
        with (
            patch("satyrn_evals.nono.worker.start_proxy", return_value=self.proxy),
            patch(
                "satyrn_evals.nono.worker.capabilities_from_profile",
                return_value=self.caps,
            ),
            patch(
                "satyrn_evals.nono.worker.sandboxed_exec", return_value=self.exec_result
            ),
        ):
            self.execute()
        result = as_object(parse_json((self.root / "result.json").read_text()))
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
        except _UNREADABLE_PROCESS_STATE:
            return False
    return True


class ProcessStateTests(unittest.TestCase):
    @unittest.skipUnless(Path("/proc").is_dir(), "requires procfs")
    def test_a_vanished_process_is_not_running(self) -> None:
        with patch.object(Path, "read_text", side_effect=ProcessLookupError):
            self.assertFalse(process_running(os.getpid()))


class ProcessGroupTests(unittest.IsolatedAsyncioTestCase):
    async def test_session_cleanup_stops_child_and_grandchild(self) -> None:
        launcher = LauncherTests()
        launcher.setUp()
        try:
            grandchild_code = "import time;time.sleep(30)"
            child_code = (
                "import os,subprocess,sys,time;"
                f"p=subprocess.Popen([sys.executable,'-c',{grandchild_code!r}]);"
                "print(os.getpid(),p.pid,flush=True);time.sleep(30)"
            )
            process, request = await launcher.start_launcher(
                [sys.executable, "-c", child_code]
            )
            deadline = time.monotonic() + 2
            child = grandchild = 0
            while time.monotonic() < deadline:
                try:
                    output = Path(request["stdout_path"]).read_text().strip()
                except FileNotFoundError:
                    output = ""
                if output:
                    child, grandchild = map(int, output.split())
                    break
                await asyncio.sleep(0.02)
            self.assertTrue(process_running(child))
            self.assertTrue(process_running(grandchild))
            kill_session_processes(process.pid, exclude_pids=frozenset({process.pid}))
            await asyncio.wait_for(process.wait(), 2)
            self.assertFalse(process_running(child))
            self.assertFalse(process_running(grandchild))
        finally:
            launcher.tearDown()

    async def test_session_cleanup_refuses_the_runner_session(self) -> None:
        with self.assertRaisesRegex(ValueError, "own session"):
            kill_session_processes(os.getsid(0))


class SessionCleanupTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_tampered_group_file_cannot_kill_an_unrelated_group(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            unrelated = await asyncio.create_subprocess_exec(
                sys.executable,
                "-c",
                "import time; time.sleep(30)",
                stdout=asyncio.subprocess.DEVNULL,
                start_new_session=True,
            )
            try:
                tampered = root / "process-group"
                child_code = (
                    "import time\n"
                    f"from pathlib import Path\n"
                    f"Path({str(tampered)!r}).write_text('{unrelated.pid}\\n')\n"
                    "time.sleep(30)\n"
                )
                worker_code = (
                    "import subprocess, sys\n"
                    f"child = subprocess.Popen([sys.executable, '-c', {child_code!r}])\n"
                    "print(child.pid, flush=True)\n"
                    "raise SystemExit(child.wait())\n"
                )
                worker = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-c",
                    worker_code,
                    stdout=asyncio.subprocess.PIPE,
                    start_new_session=True,
                )
                assert worker.stdout is not None
                line = await asyncio.wait_for(worker.stdout.readline(), 3)
                child = int(line)
                deadline = time.monotonic() + 2
                while time.monotonic() < deadline and not tampered.exists():
                    await asyncio.sleep(0.02)
                self.assertTrue(tampered.exists())
                request = CommandRequest(
                    argv=(sys.executable, "-c", "pass"),
                    cwd=root,
                    env={},
                    profile_path=root / "profile.json",
                    stdout_path=root / "stdout.log",
                    stderr_path=root / "stderr.log",
                    timeout_seconds=5,
                )
                running = RunningNonoCommand(worker, request, root)

                await running.stop()

                await asyncio.wait_for(worker.wait(), 2)
                self.assertFalse(process_running(child))
                self.assertTrue(process_running(unrelated.pid))
            finally:
                if unrelated.returncode is None:
                    with contextlib.suppress(ProcessLookupError):
                        os.killpg(unrelated.pid, signal.SIGKILL)
                    await unrelated.wait()


if __name__ == "__main__":
    unittest.main()
