"""Prove real macOS Nono cleanup boundaries."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path
from typing import override

from satyrn_evals.nono.process import NonoProcessRunner
from satyrn_evals.sandbox.contract import HostProfile, NonoProviderConfig
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.profile import ProfileRequest

_SETSID_DESCENDANT = (
    "import os,sys,time; from pathlib import Path; os.setsid(); "
    "Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)"
)


def _process_running(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    result = subprocess.run(
        ["ps", "-o", "stat=", "-p", str(pid)],
        capture_output=True,
        text=True,
        check=False,
    )
    state = result.stdout.strip()
    return bool(state) and not state.startswith("Z")


async def _wait_for_file(path: Path, timeout_seconds: float = 5) -> None:
    deadline = time.monotonic() + timeout_seconds
    while time.monotonic() < deadline:
        if path.exists():
            return
        await asyncio.sleep(0.02)
    raise AssertionError(f"file did not appear: {path}")


@unittest.skipUnless(
    sys.platform == "darwin" and os.environ.get("SATYRN_REAL_NONO") == "1",
    "requires Darwin and SATYRN_REAL_NONO=1",
)
class DarwinIntegrationTests(unittest.IsolatedAsyncioTestCase):
    @override
    async def asyncSetUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.verifier = self.trial / "verifier"
        self.scratch = self.trial / "scratch"
        for path in (self.workspace, self.verifier, self.scratch):
            path.mkdir(parents=True, exist_ok=True)
        for name in ("logs", "results", "tmp"):
            (self.verifier / name).mkdir()
        self.profile = self.trial / "verifier.json"
        host = HostProfile(
            providers={"nono": NonoProviderConfig("0.16.0+satyrn.1")},
            inference_executable=Path(sys.executable),
            inference_package_revision="b9190+test",
            toolchain_paths={
                "pi": (Path(sys.executable),),
                "python": (Path(sys.executable), Path(sys.base_prefix)),
                "llama.cpp": (Path(sys.executable),),
                "shell": (Path("/bin/sh"),),
            },
            source_path=Path(__file__),
        )
        self.host = host

    @override
    async def asyncTearDown(self) -> None:
        self.temporary.cleanup()

    async def test_real_nono_darwin_cleanup_stops_setsid_descendant(self) -> None:
        from satyrn_evals.nono.provider import NonoProvider

        provider = NonoProvider(self.host)
        provider.preflight()
        provider.write_profile(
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
        marker = self.scratch / "real-child.pid"
        code = (
            "import subprocess,sys,time\n"
            "from pathlib import Path\n"
            "child=subprocess.Popen([sys.executable,'-c',sys.argv[2],sys.argv[1]])\n"
            "while not Path(sys.argv[1]).exists(): time.sleep(0.01)\n"
        )
        request = CommandRequest(
            argv=(
                sys.executable,
                "-c",
                code,
                str(marker),
                _SETSID_DESCENDANT,
            ),
            cwd=self.workspace,
            env={"PATH": os.environ.get("PATH", "")},
            profile_path=self.profile,
            stdout_path=self.verifier / "logs" / "stdout.log",
            stderr_path=self.verifier / "logs" / "stderr.log",
            timeout_seconds=10,
        )
        result = await NonoProcessRunner().run(request)
        self.assertEqual(result.exit_code, 0, result.cleanup_error)
        self.assertIsNone(result.cleanup_error)
        await _wait_for_file(marker)
        child_pid = int(marker.read_text())
        self.assertFalse(_process_running(child_pid))
