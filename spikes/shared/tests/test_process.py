from __future__ import annotations

import asyncio
import os
import sys
import tempfile
import time
import unittest
from pathlib import Path

from satyrn_fence.process import CommandRequest, FenceProcessRunner


def process_exists(pid: int) -> bool:
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    try:
        state = Path(f"/proc/{pid}/stat").read_text().split()[2]
    except (FileNotFoundError, IndexError):
        return False
    return state != "Z"


class ProcessTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.profile = self.root / "profile.json"
        self.profile.write_text("{}")
        self.fence = self.root / "fence"
        self.fence.write_text("""#!/usr/bin/env python3
import os
import sys
arguments = sys.argv[1:]
if len(arguments) < 4 or arguments[0] != '--settings':
    raise SystemExit(90)
separator = arguments.index('--')
command = arguments[separator + 1:]
os.execvpe(command[0], command, os.environ)
""")
        self.fence.chmod(0o755)
        self.runner = FenceProcessRunner(self.fence)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, argv: list[str], name: str = "trial", timeout: float = 2) -> CommandRequest:
        return CommandRequest(
            argv=tuple(argv),
            cwd=self.root,
            env={"PATH": os.environ["PATH"]},
            profile_path=self.profile,
            stdout_path=self.root / f"{name}.stdout",
            stderr_path=self.root / f"{name}.stderr",
            timeout_seconds=timeout,
        )

    async def test_normal_exit_preserves_logs_and_code(self) -> None:
        command = [
            sys.executable,
            "-c",
            "import sys; print('stdout'); print('stderr', file=sys.stderr); raise SystemExit(7)",
        ]
        result = await self.runner.run(self.request(command))
        self.assertEqual(result.exit_code, 7)
        self.assertIsNone(result.cleanup_error)
        self.assertEqual((self.root / "trial.stdout").read_text().strip(), "stdout")
        self.assertEqual((self.root / "trial.stderr").read_text().strip(), "stderr")
        self.assertLessEqual(result.started_at, result.finished_at)

    async def test_tmpdir_uses_private_short_fence_tmp(self) -> None:
        request = self.request([sys.executable, "-c", "import os; print(os.environ['TMPDIR'])"])
        request.env["TMPDIR"] = str(self.root / "long-artifact-path")
        result = await self.runner.run(request)
        self.assertEqual(result.exit_code, 0)
        self.assertEqual((self.root / "trial.stdout").read_text().strip(), "/tmp")

    async def test_path_includes_system_shell_runtime(self) -> None:
        request = self.request([
            "/run/current-system/sw/bin/python", "-c",
            "import os; print(os.environ['PATH'])",
        ])
        request.env["PATH"] = "/usr/bin:/bin"
        result = await self.runner.run(request)
        self.assertEqual(
            result.exit_code, 0, (self.root / "trial.stderr").read_text()
        )
        self.assertIn(
            str(Path("/run/current-system/sw/bin").resolve()),
            (self.root / "trial.stdout").read_text().strip().split(os.pathsep),
        )

    async def test_missing_fence_executable_fails_before_start(self) -> None:
        runner = FenceProcessRunner(self.root / "missing")
        with self.assertRaises(FileNotFoundError):
            await runner.start(self.request([sys.executable, "-c", "pass"]))

    async def test_timeout_kills_child_and_grandchild(self) -> None:
        command = [
            sys.executable,
            "-c",
            (
                "import subprocess,sys,time; "
                "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
                "print(child.pid,flush=True); time.sleep(30)"
            ),
        ]
        result = await self.runner.run(self.request(command, timeout=0.3))
        self.assertEqual(result.exit_code, 124)
        self.assertIsNone(result.cleanup_error)
        grandchild = int((self.root / "trial.stdout").read_text().strip())
        deadline = time.monotonic() + 2
        while process_exists(grandchild) and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        self.assertFalse(process_exists(grandchild))

    async def test_external_cancellation_cleans_up_and_propagates(self) -> None:
        running = await self.runner.start(
            self.request([sys.executable, "-c", "import time; time.sleep(30)"], timeout=20)
        )
        waiting = asyncio.create_task(running.wait())
        await asyncio.sleep(0.1)
        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiting
        result = await running.wait()
        self.assertNotEqual(result.exit_code, 0)

    async def test_normal_parent_exit_cleans_orphaned_grandchild(self) -> None:
        command = [
            sys.executable,
            "-c",
            (
                "import subprocess,sys; "
                "child=subprocess.Popen([sys.executable,'-c','import time; time.sleep(30)']); "
                "print(child.pid,flush=True)"
            ),
        ]
        result = await self.runner.run(self.request(command))
        self.assertEqual(result.exit_code, 0)
        grandchild = int((self.root / "trial.stdout").read_text().strip())
        deadline = time.monotonic() + 2
        while process_exists(grandchild) and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        self.assertFalse(process_exists(grandchild))

    async def test_cleanup_error_is_not_a_qualified_timeout(self) -> None:
        running = await self.runner.start(
            self.request([sys.executable, "-c", "import time; time.sleep(30)"], timeout=0.2)
        )
        original = running._kill_process_group

        def injected_cleanup_error() -> None:
            original()
            raise OSError("injected cleanup failure")

        running._kill_process_group = injected_cleanup_error
        result = await running.wait()
        self.assertEqual(result.exit_code, 125)
        self.assertIn("injected cleanup failure", result.cleanup_error)


if __name__ == "__main__":
    unittest.main()
