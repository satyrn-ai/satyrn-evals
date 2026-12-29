from __future__ import annotations

import asyncio
import contextlib
import json
import os
import signal
import stat
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import cast, override
from unittest.mock import AsyncMock, patch

from satyrn_evals.nono.cgroup import COMMAND_CGROUP_ENV, CgroupUnavailableError
from satyrn_evals.nono.lifecycle import LIFECYCLE_TIMEOUT_SECONDS, LifecycleError
from satyrn_evals.nono.process import (
    NonoProcessRunner,
    RunningNonoCommand,
    _prepare_control,  # pyright: ignore[reportPrivateUsage]
)
from satyrn_evals.nono.profile import build_profile
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from satyrn_evals.sandbox.profile import ProfileRequest
from tests.nono_process_helpers import FakeCgroup, FakeWorkerProcess
from tests.support import as_array, as_object, parse_json
from tests.support import text as as_text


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
                providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
                inference_executable=root / "llama-server",
                inference_package_revision="b9190+commit",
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
                model_path=root / "model.gguf",
            )
            profile = build_profile(request, host)
        grants = {
            as_text(grant["path"]): grant
            for grant in (as_object(value) for value in as_array(profile["filesystem"]))
        }
        self.assertIn(str(root / "python-runtime"), grants)
        self.assertEqual(grants["/dev/null"]["access"], "read_write")
        self.assertEqual(grants["/dev/urandom"]["access"], "read")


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
        patch("satyrn_evals.nono.process.platform.system", return_value="Linux").start()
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

    def request(
        self,
        timeout_seconds: float = 1,
        *,
        profile_path: Path | None = None,
        stdout_path: Path | None = None,
    ) -> CommandRequest:
        stdout = stdout_path or self.root / "stdout.log"
        return CommandRequest(
            argv=(sys.executable, "-c", "print('ok')"),
            cwd=self.root,
            env={},
            profile_path=profile_path or self.profile,
            stdout_path=stdout,
            stderr_path=stdout.with_name("stderr.log"),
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

    async def test_linux_control_directory_stays_beside_stdout(self) -> None:
        result = await self.run_command(FakeWorkerProcess({"exit_code": 0}))
        self.assertEqual(result.exit_code, 0)
        control = self.control(self.fake)
        worker_request = as_object(parse_json((control / "request.json").read_text()))
        self.assertEqual(control.parent, self.root)
        self.assertNotIn("lifecycle_dir", worker_request)

    async def test_darwin_control_and_lifecycle_directories_are_private(self) -> None:
        trusted = self.root / "trusted"
        trusted.mkdir()
        profile = trusted / "profile.json"
        profile.write_text(self.profile.read_text())
        stdout = self.root / "verifier" / "logs" / "stdout.log"
        self.fake = FakeWorkerProcess({"exit_code": 0})
        with (
            patch("satyrn_evals.nono.process.platform.system", return_value="Darwin"),
            patch("satyrn_evals.nono.process.finish_lifecycle", new_callable=AsyncMock),
        ):
            result = await NonoProcessRunner().run(
                self.request(profile_path=profile, stdout_path=stdout)
            )
        self.assertEqual(result.exit_code, 0)
        control = self.control(self.fake)
        self.assertEqual(control.parent, profile.parent)
        self.assertRegex(control.name, r"^nono-[0-9a-f]{32}$")
        self.assertFalse(control.is_relative_to(stdout.parent))
        worker_request = as_object(parse_json((control / "request.json").read_text()))
        lifecycle_dir = Path(as_text(worker_request["lifecycle_dir"]))
        self.assertEqual(lifecycle_dir, Path(os.path.realpath(control / "lifecycle")))
        self.assertEqual(stat.S_IMODE(control.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(lifecycle_dir.stat().st_mode), 0o700)
        self.assertFalse(lifecycle_dir.is_relative_to(stdout.parent))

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

    async def test_stop_after_unresulted_worker_exit_keeps_the_fault(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        self.fake = fake
        running = await NonoProcessRunner().start(self.request(30))
        fake.finish(1)
        await running.stop()
        result = await running.wait()
        self.assertEqual(result.exit_code, 125)
        self.assertIsNotNone(result.cleanup_error)
        assert result.cleanup_error is not None
        self.assertIn("without a result", result.cleanup_error)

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
        self.assertTrue(result.timed_out)
        self.assertTrue(self.cgroup.removed)

    async def test_timeout_with_slow_worker_exit_keeps_124_and_cleanup_error(
        self,
    ) -> None:
        self.finish_on_kill = False
        self.fake = FakeWorkerProcess(hang=True)
        with patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 0.05):
            result = await NonoProcessRunner().run(self.request(timeout_seconds=0.05))
        self.assertEqual(result.exit_code, 124)
        self.assertTrue(result.timed_out)
        assert result.cleanup_error is not None
        self.assertIn("worker did not exit", result.cleanup_error)

    async def test_timeout_with_cleanup_error_keeps_124_and_cleanup_error(
        self,
    ) -> None:
        self.cleanup_error = "Cannot remove the command cgroup: Device or resource busy"
        result = await self.run_command(
            FakeWorkerProcess(hang=True), timeout_seconds=0.05
        )
        self.assertEqual(result.exit_code, 124)
        self.assertTrue(result.timed_out)
        assert result.cleanup_error is not None
        self.assertIn("Device or resource busy", result.cleanup_error)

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


class DarwinLifecycleRunnerTests(unittest.IsolatedAsyncioTestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trusted = self.root / "trusted"
        self.trusted.mkdir()
        self.profile = self.trusted / "profile.json"
        self.profile.write_text("{}")
        self.stdout = self.root / "verifier" / "logs" / "stdout.log"
        self.control = self.root / "control"
        self.control.mkdir()
        (self.control / "result.json").touch()
        self.lifecycle = self.control / "lifecycle"
        self.lifecycle.mkdir(mode=0o700)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, timeout_seconds: float = 5) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "print('ok')"),
            cwd=self.root,
            env={},
            profile_path=self.profile,
            stdout_path=self.stdout,
            stderr_path=self.stdout.with_name("stderr.log"),
            timeout_seconds=timeout_seconds,
        )

    def running(
        self, process: FakeWorkerProcess, timeout_seconds: float = 5
    ) -> RunningNonoCommand:
        return RunningNonoCommand(
            cast("asyncio.subprocess.Process", process),
            self.request(timeout_seconds),
            self.control,
            None,
            None,
            self.lifecycle,
        )

    async def test_stop_kills_only_the_worker_and_finishes_lifecycle(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        (self.control / "result.json").write_text('{"exit_code": 0}')
        finish = AsyncMock()
        running = self.running(fake)
        with (
            patch("satyrn_evals.nono.process.finish_lifecycle", finish),
            patch("os.kill", side_effect=AssertionError("numeric process kill")),
            patch("os.killpg", side_effect=AssertionError("numeric group kill")),
        ):
            await running.stop()
        self.assertTrue(fake.killed)
        self.assertEqual(fake.returncode, -9)
        finish.assert_awaited_once_with(
            self.lifecycle / "status.json",
            {"exit_code": 0},
            LIFECYCLE_TIMEOUT_SECONDS,
        )

    async def test_stop_without_result_returns_137_after_lifecycle(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        finish = AsyncMock()
        running = self.running(fake)
        with patch("satyrn_evals.nono.process.finish_lifecycle", finish):
            await running.stop()
            result = await running.wait()
        self.assertEqual(result.exit_code, 137)
        self.assertIsNone(result.cleanup_error)
        finish.assert_awaited_once_with(
            self.lifecycle / "status.json", None, LIFECYCLE_TIMEOUT_SECONDS
        )

    async def test_timeout_with_successful_lifecycle_returns_124(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        finish = AsyncMock()
        running = self.running(fake, timeout_seconds=0.05)
        with patch("satyrn_evals.nono.process.finish_lifecycle", finish):
            result = await running.wait()
        self.assertEqual(result.exit_code, 124)
        self.assertIsNone(result.cleanup_error)
        self.assertTrue(fake.killed)
        finish.assert_awaited_once_with(
            self.lifecycle / "status.json", None, LIFECYCLE_TIMEOUT_SECONDS
        )

    async def test_lifecycle_error_on_normal_exit_returns_125(self) -> None:
        fake = FakeWorkerProcess({"exit_code": 0})
        (self.control / "result.json").write_text('{"exit_code": 0}')
        finish = AsyncMock(side_effect=LifecycleError("status file missing"))
        running = self.running(fake)
        with patch("satyrn_evals.nono.process.finish_lifecycle", finish):
            result = await running.wait()
        self.assertEqual(result.exit_code, 125)
        self.assertIn("status file missing", result.cleanup_error or "")

    async def test_lifecycle_error_on_timeout_keeps_124_and_cleanup_error(
        self,
    ) -> None:
        fake = FakeWorkerProcess(hang=True)
        finish = AsyncMock(side_effect=LifecycleError("supervisor died"))
        running = self.running(fake, timeout_seconds=0.05)
        with patch("satyrn_evals.nono.process.finish_lifecycle", finish):
            result = await running.wait()
        self.assertEqual(result.exit_code, 124)
        self.assertTrue(result.timed_out)
        self.assertIn("supervisor died", result.cleanup_error or "")

    async def test_worker_kill_error_does_not_skip_lifecycle(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        finish = AsyncMock()
        running = self.running(fake)
        with (
            patch("satyrn_evals.nono.process.finish_lifecycle", finish),
            patch.object(fake, "kill", side_effect=OSError("kill denied")),
            patch.object(fake, "wait", new=AsyncMock(return_value=-9)),
        ):
            await running.stop()
            result = await running.wait()
        self.assertEqual(result.exit_code, 125)
        self.assertIn("kill denied", result.cleanup_error or "")
        finish.assert_awaited_once_with(
            self.lifecycle / "status.json", None, LIFECYCLE_TIMEOUT_SECONDS
        )

    async def test_worker_reap_error_does_not_skip_lifecycle(self) -> None:
        fake = FakeWorkerProcess(hang=True)
        finish = AsyncMock()
        running = self.running(fake)
        waits = AsyncMock(side_effect=[OSError("reap denied"), -9])
        with (
            patch("satyrn_evals.nono.process.finish_lifecycle", finish),
            patch.object(fake, "wait", new=waits),
        ):
            await running.stop()
            result = await running.wait()
        self.assertEqual(result.exit_code, 125)
        self.assertIn("reap denied", result.cleanup_error or "")
        finish.assert_awaited_once_with(
            self.lifecycle / "status.json", None, LIFECYCLE_TIMEOUT_SECONDS
        )

    async def test_darwin_start_uses_the_supervisor_lifecycle_without_cgroup(
        self,
    ) -> None:
        fake = FakeWorkerProcess({"exit_code": 0})
        finish = AsyncMock()

        async def spawn(*arguments: object, **kwargs: object) -> FakeWorkerProcess:
            fake.request_path = Path(str(arguments[3]))
            fake.environment = cast("dict[str, str]", kwargs.get("env", {}))
            return fake

        with (
            patch("satyrn_evals.nono.process.platform.system", return_value="Darwin"),
            patch(
                "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
                side_effect=spawn,
            ),
            patch(
                "satyrn_evals.nono.process.CommandCgroup.create",
                side_effect=AssertionError("Darwin start created a cgroup"),
            ),
            patch(
                "satyrn_evals.nono.process._open_worker_pidfd",
                side_effect=AssertionError("Darwin start opened a pidfd"),
            ),
            patch("satyrn_evals.nono.process.finish_lifecycle", finish),
        ):
            running = await NonoProcessRunner().start(self.request())
            await running.stop()
        assert fake.request_path is not None
        control = fake.request_path.parent
        lifecycle = Path(os.path.realpath(control / "lifecycle"))
        self.assertNotIn(COMMAND_CGROUP_ENV, fake.environment)
        finish.assert_awaited_once_with(
            lifecycle / "status.json",
            {"exit_code": 0},
            LIFECYCLE_TIMEOUT_SECONDS,
        )

    async def test_darwin_start_failure_removes_the_trusted_control_directory(
        self,
    ) -> None:
        with (
            patch("satyrn_evals.nono.process.platform.system", return_value="Darwin"),
            patch(
                "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
                side_effect=OSError("spawn denied"),
            ),
            patch(
                "satyrn_evals.nono.process.CommandCgroup.create",
                side_effect=AssertionError("Darwin start created a cgroup"),
            ),
            self.assertRaisesRegex(OSError, "spawn denied"),
        ):
            await NonoProcessRunner().start(self.request())
        self.assertEqual(list(self.trusted.iterdir()), [self.profile])


class PrepareControlTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trusted = self.root / "trusted"
        self.trusted.mkdir()
        self.profile = self.trusted / "profile.json"
        self.profile.write_text("{}")
        self.stdout = self.root / "verifier" / "logs" / "stdout.log"
        self.stderr = self.stdout.with_name("stderr.log")

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, profile: Path | None = None) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", "print('ok')"),
            cwd=self.root,
            env={},
            profile_path=profile or self.profile,
            stdout_path=self.stdout,
            stderr_path=self.stderr,
            timeout_seconds=1,
        )

    def test_darwin_returns_a_resolved_lifecycle_directory(self) -> None:
        real_trusted = self.root / "trusted-real"
        real_trusted.mkdir()
        trusted_link = self.root / "trusted-link"
        trusted_link.symlink_to(real_trusted, target_is_directory=True)
        profile = trusted_link / "profile.json"
        profile.write_text("{}")
        control, request_path, lifecycle_dir = _prepare_control(
            self.request(profile), "Darwin"
        )
        assert lifecycle_dir is not None
        self.assertEqual(control.parent, trusted_link)
        self.assertEqual(lifecycle_dir, Path(os.path.realpath(control / "lifecycle")))
        self.assertNotEqual(str(lifecycle_dir), str(control / "lifecycle"))
        self.assertEqual(stat.S_IMODE(control.stat().st_mode), 0o700)
        self.assertEqual(stat.S_IMODE(lifecycle_dir.stat().st_mode), 0o700)
        worker_request = as_object(parse_json(request_path.read_text()))
        self.assertEqual(worker_request["lifecycle_dir"], str(lifecycle_dir))

    def test_linux_returns_no_lifecycle_directory(self) -> None:
        control, request_path, lifecycle_dir = _prepare_control(self.request(), "Linux")
        self.assertIsNone(lifecycle_dir)
        self.assertFalse((control / "lifecycle").exists())
        self.assertEqual(control.parent, self.stdout.parent)
        worker_request = as_object(parse_json(request_path.read_text()))
        self.assertNotIn("lifecycle_dir", worker_request)

    def test_darwin_control_failure_removes_the_partial_directory(self) -> None:
        with (
            patch(
                "satyrn_evals.nono.process.json.dumps",
                side_effect=OSError("denied"),
            ),
            self.assertRaisesRegex(OSError, "denied"),
        ):
            _prepare_control(self.request(), "Darwin")
        self.assertEqual(list(self.trusted.iterdir()), [self.profile])
