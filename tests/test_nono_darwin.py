"""Prove real macOS Nono cleanup boundaries."""

from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
import unittest
import uuid
from pathlib import Path
from typing import override

from nono_py import sandboxed_exec

from satyrn_evals.nono.lifecycle import (
    LifecycleError,
    finish_lifecycle,
    read_lifecycle_status,
)
from satyrn_evals.nono.process import NonoProcessRunner
from satyrn_evals.nono.profile import capabilities_from_profile
from satyrn_evals.nono.provider import NonoProvider
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.profile import ProfileRequest
from tests.behavior_matrix import _process_running
from tests.support import as_object, parse_json
from tests.support import text as as_text

_SPAWN_DESCENDANTS = """import os, sys, time
from pathlib import Path
setsid_pid = Path(sys.argv[1])
double_pid = Path(sys.argv[2])

def announce(path, pid):
    temporary = path.with_name(path.name + ".tmp")
    temporary.write_text(str(pid))
    temporary.rename(path)

child = os.fork()
if child == 0:
    os.setsid()
    announce(setsid_pid, os.getpid())
    time.sleep(60)
    os._exit(0)
first = os.fork()
if first == 0:
    os.setsid()
    second = os.fork()
    if second == 0:
        announce(double_pid, os.getpid())
        time.sleep(60)
        os._exit(0)
    os._exit(0)
deadline = time.monotonic() + 10
while not (setsid_pid.exists() and double_pid.exists()):
    if time.monotonic() > deadline:
        raise SystemExit('the descendants did not start')
    time.sleep(0.01)
"""

_hold = "\ntime.sleep(60)\n"
_WRITE_MARKER = (
    "from pathlib import Path; import sys; Path(sys.argv[1]).write_text('started')"
)
_LIFECYCLE_ACCESS_CODE = """import json, sys, time
from pathlib import Path
go = Path(sys.argv[1])
allowed = Path(sys.argv[2])
deadline = time.monotonic() + 10
while not go.exists():
    if time.monotonic() > deadline:
        raise SystemExit('the lifecycle go file did not appear')
    time.sleep(0.01)
lifecycle = Path(go.read_text().strip())
report = {}
try:
    allowed.write_text('allowed')
    report['allowed'] = 'allowed'
except OSError as error:
    report['allowed'] = f'denied:{type(error).__name__}'
try:
    (lifecycle / 'status.json').write_text('{}')
    report['status'] = 'allowed'
except OSError as error:
    report['status'] = f'denied:{type(error).__name__}'
try:
    lifecycle.rename(lifecycle.with_name('moved'))
    report['rename'] = 'allowed'
except OSError as error:
    report['rename'] = f'denied:{type(error).__name__}'
print(json.dumps(report, sort_keys=True))
"""


async def _wait_for_file(path: Path, timeout_seconds: float = 10) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"file did not appear: {path}")


async def _wait_for_content(path: Path, timeout_seconds: float = 10) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists() and path.stat().st_size > 0:
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"file did not receive content: {path}")


async def _wait_for_succeeded_status(path: Path, timeout_seconds: float = 10) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists():
            try:
                if read_lifecycle_status(path).state == "succeeded":
                    return
            except LifecycleError:
                pass
        await asyncio.sleep(0.02)
    raise AssertionError(f"status did not succeed: {path}")


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("SATYRN_REAL_NONO") == "1",
    "requires Darwin and SATYRN_REAL_NONO=1",
)
class DarwinIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @override
    async def asyncSetUp(self) -> None:
        # The macOS lifecycle directory must stay outside /tmp and /private/tmp.
        self.temporary = tempfile.TemporaryDirectory(
            prefix="satyrn-darwin-", dir=Path(__file__).resolve().parent
        )

        async def cleanup_temporary() -> None:
            self.temporary.cleanup()

        self.addAsyncCleanup(cleanup_temporary)
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.verifier = self.trial / "verifier"
        self.scratch = self.trial / "scratch"
        self.pi_state = self.trial / "pi"
        for path in (
            self.workspace,
            self.verifier,
            self.scratch,
            self.pi_state,
        ):
            path.mkdir(parents=True)
        for name in ("logs", "results", "tmp"):
            (self.verifier / name).mkdir()
        self.profile = self.trial / "verifier.json"
        self.host = HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
            inference_executable=Path(sys.executable),
            inference_package_revision="b9190+test",
            toolchain_paths={
                "pi": (Path(sys.executable),),
                "python": (Path(sys.executable), Path(sys.base_prefix)),
                "llama.cpp": (Path(sys.executable),),
                "shell": (Path("/bin/sh"),),
            },
            source_path=Path(__file__).resolve(),
        )
        self.provider = NonoProvider(self.host)
        self.provider.preflight(self.trial)

    def _verifier_profile(self) -> Path:
        return self._write_profile(
            ProfileRequest(
                phase="verifier",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=self.verifier,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
                application_port=9932,
            ),
            self.profile,
        )

    def _application_profile(self) -> Path:
        path = self.trial / "application.json"
        return self._write_profile(
            ProfileRequest(
                phase="application",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=None,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
                application_port=9932,
            ),
            path,
        )

    def _hardware_agent_profile(self) -> Path:
        model = self.trial / "model.gguf"
        model.write_text("dummy weights")
        path = self.trial / "agent.json"
        return self._write_profile(
            ProfileRequest(
                phase="agent",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=self.verifier,
                scratch_root=self.scratch,
                pi_state=self.pi_state,
                inference_port=9933,
                hardware=True,
                toolchains=("python",),
                model_path=model,
            ),
            path,
        )

    def _write_profile(self, request: ProfileRequest, path: Path) -> Path:
        self.provider.write_profile(request, path)
        return path

    def _request(
        self,
        profile: Path,
        code: str,
        *arguments: str,
        stdout: Path | None = None,
        stderr: Path | None = None,
        timeout_seconds: float = 10,
    ) -> CommandRequest:
        return CommandRequest(
            argv=(sys.executable, "-c", code, *arguments),
            cwd=self.workspace,
            env={"PATH": os.environ.get("PATH", "")},
            profile_path=profile,
            stdout_path=stdout or self.verifier / "logs" / "stdout.log",
            stderr_path=stderr or self.verifier / "logs" / "stderr.log",
            timeout_seconds=timeout_seconds,
        )

    def _lifecycle_directory(self) -> Path:
        matches = list(self.trial.glob("nono-*/lifecycle"))
        self.assertEqual(len(matches), 1, matches)
        return Path(os.path.realpath(matches[0]))

    async def test_normal_exit_stops_setsid_and_double_forked_descendants(
        self,
    ) -> None:
        profile = self._verifier_profile()
        setsid_pid = self.scratch / "normal-setsid.pid"
        double_pid = self.scratch / "normal-double.pid"
        request = self._request(
            profile,
            _SPAWN_DESCENDANTS,
            str(setsid_pid),
            str(double_pid),
        )
        result = await NonoProcessRunner().run(request)
        self.assertEqual(result.exit_code, 0, result.cleanup_error)
        self.assertIsNone(result.cleanup_error)
        await _wait_for_file(setsid_pid)
        await _wait_for_file(double_pid)
        self.assertFalse(_process_running(int(setsid_pid.read_text())))
        self.assertFalse(_process_running(int(double_pid.read_text())))

    async def test_timeout_stops_descendants_and_preserves_unrelated(self) -> None:
        unrelated = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            "import time; time.sleep(60)",
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        try:
            profile = self._verifier_profile()
            setsid_pid = self.scratch / "timeout-setsid.pid"
            double_pid = self.scratch / "timeout-double.pid"
            request = self._request(
                profile,
                _SPAWN_DESCENDANTS + _hold,
                str(setsid_pid),
                str(double_pid),
                timeout_seconds=3,
            )
            result = await NonoProcessRunner().run(request)
            self.assertEqual(result.exit_code, 124, result.cleanup_error)
            self.assertIsNone(result.cleanup_error)
            await _wait_for_file(setsid_pid)
            await _wait_for_file(double_pid)
            self.assertFalse(_process_running(int(setsid_pid.read_text())))
            self.assertFalse(_process_running(int(double_pid.read_text())))
            self.assertTrue(_process_running(unrelated.pid))
        finally:
            if unrelated.returncode is None:
                unrelated.kill()
                await unrelated.wait()

    async def test_external_stop_stops_descendants(self) -> None:
        profile = self._verifier_profile()
        setsid_pid = self.scratch / "stop-setsid.pid"
        double_pid = self.scratch / "stop-double.pid"
        request = self._request(
            profile,
            _SPAWN_DESCENDANTS + _hold,
            str(setsid_pid),
            str(double_pid),
            timeout_seconds=30,
        )
        running = await NonoProcessRunner().start(request)
        try:
            await _wait_for_file(setsid_pid)
            await _wait_for_file(double_pid)
            await running.stop()
            result = await running.wait()
            self.assertEqual(result.exit_code, 137, result.cleanup_error)
            self.assertIsNone(result.cleanup_error)
            self.assertFalse(_process_running(int(setsid_pid.read_text())))
            self.assertFalse(_process_running(int(double_pid.read_text())))
        finally:
            await running.stop()

    async def test_exclusive_claim_prevents_later_command_start(self) -> None:
        profile = self._application_profile()
        lifecycle = self.trial / "early-lifecycle"
        lifecycle.mkdir(mode=0o700)
        resolved = Path(os.path.realpath(lifecycle))
        await finish_lifecycle(resolved / "status.json", None)
        self.assertTrue((resolved / "status.json").exists())
        marker = self.workspace / "early-start-marker.txt"
        capabilities = capabilities_from_profile(profile)
        with self.assertRaises(RuntimeError) as context:
            sandboxed_exec(
                capabilities,
                [sys.executable, "-c", _WRITE_MARKER, str(marker)],
                timeout_secs=5,
                inherit_env=False,
                lifecycle_dir=str(resolved),
            )
        self.assertIn("status.json", str(context.exception))
        self.assertFalse(marker.exists())

    async def test_missing_status_after_exit_returns_125(self) -> None:
        profile = self._verifier_profile()
        request = self._request(
            profile,
            "print('done')",
            timeout_seconds=10,
        )
        running = await NonoProcessRunner().start(request)
        try:
            matches = list(self.trial.glob("nono-*"))
            self.assertEqual(len(matches), 1, matches)
            control = matches[0]
            status_path = control / "lifecycle" / "status.json"
            await _wait_for_content(control / "result.json")
            await _wait_for_succeeded_status(status_path)
            status_path.unlink()
            result = await running.wait()
            self.assertEqual(result.exit_code, 125, result.cleanup_error)
            self.assertIsNotNone(result.cleanup_error)
            self.assertIn("no status", result.cleanup_error or "")
        finally:
            await running.stop()

    async def test_verifier_logs_do_not_expose_lifecycle_directory(self) -> None:
        profile = self._verifier_profile()
        go = self.scratch / "lifecycle.txt"
        allowed = self.verifier / "logs" / "verifier-marker.txt"
        stdout = self.verifier / "logs" / "stdout.log"
        request = self._request(
            profile,
            _LIFECYCLE_ACCESS_CODE,
            str(go),
            str(allowed),
            stdout=stdout,
        )
        running = await NonoProcessRunner().start(request)
        try:
            lifecycle = self._lifecycle_directory()
            go.write_text(str(lifecycle))
            result = await running.wait()
            self.assertEqual(result.exit_code, 0, result.cleanup_error)
            self.assertIsNone(result.cleanup_error)
            report = as_object(parse_json(stdout.read_text()))
            self.assertEqual(as_text(report["allowed"]), "allowed")
            self.assertTrue(as_text(report["status"]).startswith("denied:"))
            self.assertTrue(as_text(report["rename"]).startswith("denied:"))
            self.assertTrue(lifecycle.exists())
            self.assertFalse((lifecycle.parent / "moved").exists())
            status = read_lifecycle_status(lifecycle / "status.json")
            self.assertEqual(status.state, "succeeded")
        finally:
            await running.stop()

    async def test_hardware_tmp_grant_does_not_expose_lifecycle_directory(
        self,
    ) -> None:
        profile = self._hardware_agent_profile()
        go = self.scratch / "lifecycle.txt"
        allowed = Path("/tmp") / f"satyrn-hardware-{uuid.uuid4().hex}.txt"
        stdout = self.scratch / "agent-hardware.stdout"
        stderr = self.scratch / "agent-hardware.stderr"
        request = self._request(
            profile,
            _LIFECYCLE_ACCESS_CODE,
            str(go),
            str(allowed),
            stdout=stdout,
            stderr=stderr,
        )
        running = await NonoProcessRunner().start(request)
        try:
            lifecycle = self._lifecycle_directory()
            go.write_text(str(lifecycle))
            result = await running.wait()
            self.assertEqual(result.exit_code, 0, result.cleanup_error)
            self.assertIsNone(result.cleanup_error)
            report = as_object(parse_json(stdout.read_text()))
            self.assertEqual(as_text(report["allowed"]), "allowed")
            self.assertTrue(as_text(report["status"]).startswith("denied:"))
            self.assertTrue(as_text(report["rename"]).startswith("denied:"))
            self.assertTrue(lifecycle.exists())
            self.assertFalse((lifecycle.parent / "moved").exists())
            status = read_lifecycle_status(lifecycle / "status.json")
            self.assertEqual(status.state, "succeeded")
            self.assertTrue(allowed.exists())
        finally:
            await running.stop()
            if allowed.exists():
                allowed.unlink()


if __name__ == "__main__":
    unittest.main()
