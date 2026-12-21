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
from pathlib import Path
from types import SimpleNamespace
from typing import cast, override
from unittest.mock import Mock, patch

from satyrn_evals.nono import process as nono_process
from satyrn_evals.nono import worker
from satyrn_evals.nono.cgroup import (
    COMMAND_CGROUP_ENV,
    CgroupUnavailableError,
    CommandCgroup,
)
from satyrn_evals.nono.process import (
    NonoProcessRunner,
    RunningNonoCommand,
    _open_worker_pidfd,  # pyright: ignore[reportPrivateUsage]
)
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
    def __init__(self, result: JsonValue | None = None, hang: bool = False) -> None:
        self.result = result
        self.hang = hang
        self.returncode: int | None = None
        self.pid = 742001
        self.request_path: Path | None = None
        self.environment: dict[str, str] = {}
        self.finished = asyncio.Event()
        self.killed = False

    def kill(self) -> None:
        self.killed = True
        self.finish(-9)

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


class FakeCgroup(CommandCgroup):
    """Record command cgroup cleanup without a real delegated cgroup."""

    def __init__(
        self,
        fake_process: FakeWorkerProcess,
        error: str | None = None,
        *,
        finish_on_kill: bool = True,
    ) -> None:
        super().__init__(Path("/sys/fs/cgroup/fake-command"))
        self.fake_process = fake_process
        self.error = error
        self.finish_on_kill = finish_on_kill
        self.kills = 0
        self.waits: list[float] = []
        self.removed = False
        self.entered = asyncio.Event()
        self.gate: asyncio.Event | None = None

    @override
    def kill(self) -> None:
        self.kills += 1
        if self.error is not None:
            raise OSError(self.error)
        if self.finish_on_kill and self.fake_process.returncode is None:
            self.fake_process.finish(-9)

    @override
    async def wait_empty(self, timeout_seconds: float) -> None:
        self.waits.append(timeout_seconds)
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.error is not None:
            raise OSError(self.error)

    @override
    def remove(self) -> None:
        self.removed = True
        if self.error is not None:
            raise OSError(self.error)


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
        self.fake_pidfd = 424200
        self.pidfd_signals: list[tuple[int, int]] = []
        self.closed_fds: list[int] = []
        self.pidfd_error: OSError | None = None
        self.pidfd_signal_error: OSError | None = None
        self.close_error: OSError | None = None
        self.finish_on_kill = True
        self.gate: asyncio.Event | None = None
        self.cleanup_error: str | None = None
        self.cgroup = FakeCgroup(self.fake)
        self.real_close = os.close
        patch(
            "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
            side_effect=self.create_worker,
        ).start()
        patch(
            "satyrn_evals.nono.process.CommandCgroup.create",
            side_effect=self.create_cgroup,
        ).start()
        patch(
            "satyrn_evals.nono.process._open_worker_pidfd",
            side_effect=self.open_worker_pidfd,
        ).start()
        patch(
            "satyrn_evals.nono.process.signal.pidfd_send_signal",
            side_effect=self.send_pidfd_signal,
            create=True,
        ).start()
        patch(
            "satyrn_evals.nono.process.os.close",
            side_effect=self.close_fd,
        ).start()
        patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 0.05).start()

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    def create_cgroup(self, *_arguments: object, **_kwargs: object) -> FakeCgroup:
        self.cgroup = FakeCgroup(
            self.fake,
            self.cleanup_error,
            finish_on_kill=self.finish_on_kill,
        )
        self.cgroup.gate = self.gate
        return self.cgroup

    def open_worker_pidfd(self, _process: asyncio.subprocess.Process) -> int | None:
        if self.pidfd_error is not None:
            raise self.pidfd_error
        return self.fake_pidfd

    def send_pidfd_signal(self, pidfd: int, sig: int) -> None:
        self.pidfd_signals.append((pidfd, sig))
        if self.pidfd_signal_error is not None:
            raise self.pidfd_signal_error

    def close_fd(self, fd: int) -> None:
        if fd == self.fake_pidfd:
            if self.close_error is not None:
                raise self.close_error
            self.closed_fds.append(fd)
            return
        self.real_close(fd)

    async def create_worker(
        self, *arguments: object, **kwargs: object
    ) -> FakeWorkerProcess:
        self.fake.request_path = Path(str(arguments[3]))
        self.fake.environment = cast("dict[str, str]", kwargs.get("env", {}))
        return self.fake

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
        self.assertTrue(self.cgroup.removed)

    async def test_start_places_the_worker_in_its_command_cgroup(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(
            self.fake.environment.get(COMMAND_CGROUP_ENV),
            str(self.cgroup.path),
        )
        self.assertTrue(self.cgroup.removed)

    async def test_start_refuses_unavailable_command_cgroup(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.CommandCgroup.create",
                side_effect=CgroupUnavailableError(
                    "Safe command cleanup requires cgroup v2 delegation"
                ),
            ),
            patch("satyrn_evals.nono.process.asyncio.create_subprocess_exec") as create,
            self.assertRaisesRegex(CgroupUnavailableError, "cgroup v2"),
        ):
            await NonoProcessRunner().start(self.request(1))
        create.assert_not_called()

    async def test_explicit_stop_terminates_the_whole_command_cgroup(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        await running.stop()
        result = await running.wait()
        self.assertEqual(result.exit_code, 137)
        self.assertIsNone(result.cleanup_error)
        self.assertTrue(self.cgroup.removed)
        self.assertIsNotNone(fake.returncode)

    async def test_stop_kills_the_worker_when_it_does_not_exit(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        await running.stop()
        self.assertTrue(self.cgroup.removed)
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
        self.assertTrue(self.cgroup.removed)

    async def test_external_cancellation_cleans_and_propagates(self) -> None:
        self.fake = FakeWorkerProcess(hang=True)
        running = await NonoProcessRunner().start(self.request(30))
        task = asyncio.create_task(running.wait())
        await asyncio.sleep(0)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        self.assertTrue(self.cgroup.removed)

    async def test_cleanup_never_signals_a_numeric_process_identity(self) -> None:
        with (
            patch("os.kill", side_effect=AssertionError("numeric process kill")),
            patch("os.killpg", side_effect=AssertionError("numeric group kill")),
        ):
            result = await self.run_command(
                FakeWorkerProcess(hang=True), timeout_seconds=0.05
            )
        self.assertEqual(result.exit_code, 124)
        self.assertIn((self.fake_pidfd, signal.SIGKILL), self.pidfd_signals)
        self.assertIn(self.fake_pidfd, self.closed_fds)
        self.assertTrue(self.cgroup.removed)

    async def test_start_cancellation_during_spawn_removes_the_cgroup(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
                side_effect=asyncio.CancelledError,
            ),
            self.assertRaises(asyncio.CancelledError),
        ):
            await NonoProcessRunner().start(self.request(30))
        self.assertGreaterEqual(self.cgroup.kills, 1)
        self.assertTrue(self.cgroup.removed)

    async def test_start_failure_cleanup_resists_a_second_cancellation(self) -> None:
        self.gate = asyncio.Event()
        with patch(
            "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
            side_effect=asyncio.CancelledError,
        ):
            start_task = asyncio.create_task(
                NonoProcessRunner().start(self.request(30))
            )
            for _ in range(100):
                if self.cgroup.entered.is_set():
                    break
                await asyncio.sleep(0.01)
            self.assertTrue(self.cgroup.entered.is_set())
            start_task.cancel()
            await asyncio.sleep(0)
            self.assertFalse(self.cgroup.removed)
            self.gate.set()
            with self.assertRaises(asyncio.CancelledError):
                await start_task
        self.assertTrue(self.cgroup.removed)

    async def test_start_pidfd_failure_stops_the_worker_and_removes_the_cgroup(
        self,
    ) -> None:
        self.finish_on_kill = False
        self.pidfd_error = OSError("pidfd unavailable")
        with self.assertRaisesRegex(OSError, "pidfd unavailable"):
            await NonoProcessRunner().start(self.request(30))
        self.assertTrue(self.fake.killed)
        self.assertEqual(self.fake.returncode, -9)
        self.assertTrue(self.cgroup.waits)
        self.assertTrue(self.cgroup.removed)

    async def test_cancelling_stop_finishes_cleanup_before_cancellation(self) -> None:
        self.finish_on_kill = False
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        with patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 5):
            running = await NonoProcessRunner().start(self.request(30))
            stop_task = asyncio.create_task(running.stop())
            for _ in range(100):
                if self.cgroup.kills >= 1:
                    break
                await asyncio.sleep(0.01)
            self.assertGreaterEqual(self.cgroup.kills, 1)
            self.assertFalse(self.cgroup.removed)
            stop_task.cancel()
            await asyncio.sleep(0)
            self.assertFalse(self.cgroup.removed)
            fake.finish(-9)
            with self.assertRaises(asyncio.CancelledError):
                await stop_task
        self.assertTrue(self.cgroup.removed)
        await running.stop()
        self.assertTrue(self.cgroup.removed)

    async def test_cancelling_timeout_cleanup_completes_the_finalizer(self) -> None:
        self.finish_on_kill = False
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        with patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 5):
            running = await NonoProcessRunner().start(self.request(0.05))
            task = asyncio.create_task(running.wait())
            for _ in range(100):
                if self.cgroup.kills >= 1:
                    break
                await asyncio.sleep(0.01)
            self.assertGreaterEqual(self.cgroup.kills, 1)
            task.cancel()
            await asyncio.sleep(0)
            self.assertFalse(self.cgroup.removed)
            fake.finish(-9)
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(self.cgroup.removed)

    async def test_direct_cancellation_waits_for_shielded_cleanup(self) -> None:
        self.finish_on_kill = False
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        with patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 5):
            running = await NonoProcessRunner().start(self.request(30))
            task = asyncio.create_task(running.wait())
            await asyncio.sleep(0)
            task.cancel()
            for _ in range(100):
                if self.cgroup.kills >= 1:
                    break
                await asyncio.sleep(0.01)
            self.assertGreaterEqual(self.cgroup.kills, 1)
            self.assertFalse(self.cgroup.removed)
            fake.finish(-9)
            with self.assertRaises(asyncio.CancelledError):
                await task
        self.assertTrue(self.cgroup.removed)

    async def test_malformed_worker_result_cleans_up_before_raising(self) -> None:
        with self.assertRaises(ValueError):
            await self.run_command(FakeWorkerProcess([1]))
        self.assertTrue(self.cgroup.removed)

    async def test_unreadable_worker_result_cleans_up_before_raising(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.read_json",
                side_effect=OSError("denied"),
            ),
            self.assertRaisesRegex(OSError, "denied"),
        ):
            await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertTrue(self.cgroup.removed)

    async def test_result_fault_preserves_its_error_when_cleanup_also_fails(
        self,
    ) -> None:
        self.cleanup_error = "injected cleanup failure"
        with (
            patch(
                "satyrn_evals.nono.process.read_json",
                side_effect=OSError("denied"),
            ),
            self.assertRaisesRegex(OSError, "denied"),
        ):
            await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertGreaterEqual(self.cgroup.kills, 1)
        self.assertTrue(self.cgroup.waits)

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

    async def test_proxy_failure_with_empty_error_keeps_its_stage(self) -> None:
        result = await self.run_command(
            FakeWorkerProcess(
                {
                    "exit_code": 125,
                    "error_stage": "proxy",
                    "error": "",
                }
            )
        )
        self.assertEqual(result.exit_code, 125)
        self.assertEqual(result.error_stage, "proxy")
        self.assertIn("proxy", result.cleanup_error or "")
        self.assertGreater(len(result.cleanup_error or ""), len("proxy"))

    async def test_sandbox_failure_with_empty_error_keeps_its_stage(self) -> None:
        result = await self.run_command(
            FakeWorkerProcess(
                {
                    "exit_code": 125,
                    "error_stage": "sandbox",
                    "error": "",
                }
            )
        )
        self.assertEqual(result.exit_code, 125)
        self.assertEqual(result.error_stage, "sandbox")
        self.assertIn("sandbox", result.cleanup_error or "")
        self.assertGreater(len(result.cleanup_error or ""), len("sandbox"))

    async def test_cleanup_failure_returns_125(self) -> None:
        self.cleanup_error = "injected cleanup failure"
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 125)
        self.assertIn("injected", result.cleanup_error or "")


class PidfdTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.process = FakeWorkerProcess(hang=True)
        self.cgroup = FakeCgroup(self.process)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "sleep"),
            cwd=self.root,
            env={},
            profile_path=self.root / "profile.json",
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=5,
        )

    def running(self, pidfd: int | None) -> RunningNonoCommand:
        return RunningNonoCommand(
            cast("asyncio.subprocess.Process", self.process),
            self.request(),
            self.root,
            self.cgroup,
            pidfd,
        )

    async def stop_running(self, pidfd: int | None) -> CommandResult:
        running = self.running(pidfd)
        await running.stop()
        return await running.wait()

    async def test_open_skips_reaped_process_without_a_pidfd(self) -> None:
        process = FakeWorkerProcess()
        process.returncode = 0
        with patch.object(nono_process.os, "pidfd_open", create=True) as open_pidfd:
            self.assertIsNone(
                _open_worker_pidfd(cast("asyncio.subprocess.Process", process))
            )
        open_pidfd.assert_not_called()

    async def test_open_returns_the_pidfd_for_a_live_process(self) -> None:
        process = FakeWorkerProcess()
        with patch.object(
            nono_process.os, "pidfd_open", return_value=91, create=True
        ) as open_fd:
            self.assertEqual(
                _open_worker_pidfd(cast("asyncio.subprocess.Process", process)),
                91,
            )
        open_fd.assert_called_once_with(process.pid)

    async def test_open_returns_none_when_the_process_is_gone(self) -> None:
        process = FakeWorkerProcess()
        with patch.object(
            nono_process.os,
            "pidfd_open",
            side_effect=ProcessLookupError,
            create=True,
        ):
            self.assertIsNone(
                _open_worker_pidfd(cast("asyncio.subprocess.Process", process))
            )

    async def test_open_propagates_other_pidfd_faults(self) -> None:
        process = FakeWorkerProcess()
        with (
            patch.object(
                nono_process.os,
                "pidfd_open",
                side_effect=OSError("denied"),
                create=True,
            ),
            self.assertRaisesRegex(OSError, "denied"),
        ):
            _open_worker_pidfd(cast("asyncio.subprocess.Process", process))

    async def test_stop_signals_and_closes_the_pidfd(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.signal.pidfd_send_signal",
                create=True,
            ) as send,
            patch("satyrn_evals.nono.process.os.close") as close,
        ):
            result = await self.stop_running(77)
        send.assert_called_once_with(77, signal.SIGKILL)
        close.assert_called_once_with(77)
        self.assertIsNone(result.cleanup_error)

    async def test_stop_ignores_a_gone_process_and_closes(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.signal.pidfd_send_signal",
                side_effect=ProcessLookupError,
                create=True,
            ),
            patch("satyrn_evals.nono.process.os.close") as close,
        ):
            result = await self.stop_running(77)
        close.assert_called_once_with(77)
        self.assertIsNone(result.cleanup_error)

    async def test_stop_records_a_signal_fault_and_closes(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.signal.pidfd_send_signal",
                side_effect=OSError("denied"),
                create=True,
            ),
            patch("satyrn_evals.nono.process.os.close") as close,
        ):
            result = await self.stop_running(77)
        close.assert_called_once_with(77)
        self.assertIn("worker kill failed", result.cleanup_error or "")

    async def test_stop_records_a_close_fault(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.signal.pidfd_send_signal",
                create=True,
            ),
            patch(
                "satyrn_evals.nono.process.os.close",
                side_effect=OSError("close denied"),
            ),
        ):
            result = await self.stop_running(77)
        self.assertIn("close denied", result.cleanup_error or "")

    async def test_stop_uses_a_live_process_handle_without_a_pidfd(self) -> None:
        with patch(
            "satyrn_evals.nono.process.signal.pidfd_send_signal", create=True
        ) as send:
            result = await self.stop_running(None)
        send.assert_not_called()
        self.assertTrue(self.process.killed)
        self.assertEqual(self.process.returncode, -9)
        self.assertIsNone(result.cleanup_error)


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


if __name__ == "__main__":
    unittest.main()
