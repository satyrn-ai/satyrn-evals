"""Prove the Nono worker and pidfd behavior without a real sandbox."""

from __future__ import annotations

import asyncio
import json
import os
import signal
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from typing import cast, override
from unittest.mock import Mock, patch

from satyrn_evals.nono import process as nono_process
from satyrn_evals.nono import worker
from satyrn_evals.nono.process import (
    RunningNonoCommand,
    _open_worker_pidfd,  # pyright: ignore[reportPrivateUsage]
)
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests.nono_process_helpers import FakeCgroup, FakeWorkerProcess
from tests.support import as_object, parse_json

# The helper treats all three races as an unreadable process state.
_UNREADABLE_PROCESS_STATE = (ProcessLookupError, FileNotFoundError, IndexError)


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
    lifecycle_dir: str | None = None,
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
    if lifecycle_dir is not None:
        request["lifecycle_dir"] = lifecycle_dir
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
        self,
        env: dict[str, str] | None = None,
        cwd: Path | None = None,
        lifecycle_dir: str | None = None,
    ) -> dict[str, JsonValue]:
        return worker.execute(
            write_worker_request(
                self.root, env=env, cwd=cwd, lifecycle_dir=lifecycle_dir
            )
        )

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

    def test_lifecycle_directory_passes_its_real_path_to_the_sandbox(self) -> None:
        lifecycle = self.root / "lifecycle"
        lifecycle.mkdir(mode=0o700)
        link = self.root / "lifecycle-link"
        link.symlink_to(lifecycle, target_is_directory=True)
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
            self.execute(lifecycle_dir=str(link))
        self.assertIn("lifecycle_dir", execute.call_args.kwargs)
        self.assertEqual(
            execute.call_args.kwargs["lifecycle_dir"],
            os.path.realpath(link),
        )
        self.assertNotEqual(os.path.realpath(link), str(link))

    def test_request_without_lifecycle_directory_omits_the_keyword(self) -> None:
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
        self.assertNotIn("lifecycle_dir", execute.call_args.kwargs)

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
