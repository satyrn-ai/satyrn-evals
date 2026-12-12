"""Opt-in integration tests with the real pinned Fence executable."""

from __future__ import annotations

import asyncio
import os
import socket
import tempfile
import unittest
from pathlib import Path

from satyrn_fence.contract import load_host_profile
from satyrn_fence.process import CommandRequest, FenceProcessRunner
from satyrn_fence.profile import ProfileRequest, build_profile, write_profile
from satyrn_fence.transfer import snapshot_agent_workspace


@unittest.skipUnless(os.environ.get("SATYRN_REAL_FENCE") == "1", "real Fence qualification")
class RealFenceTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        profile_path = os.environ.get("SATYRN_HOST_PROFILE")
        if not profile_path:
            raise RuntimeError("SATYRN_HOST_PROFILE is required for real qualification")
        self.host = load_host_profile(Path(profile_path))
        self.temporary = tempfile.TemporaryDirectory(prefix="satyrn-real-fence-")
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.scratch = self.trial / "scratch"
        self.pi_state = self.trial / "pi"
        self.verifier = self.trial / "verifier"
        for path in (self.workspace, self.scratch, self.pi_state, self.verifier):
            path.mkdir(parents=True, exist_ok=True)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            self.port = listener.getsockname()[1]
        self.agent_profile = self.trial / "agent.json"
        self.verifier_profile = self.trial / "verifier.json"
        write_profile(build_profile(ProfileRequest(
            phase="agent", trial_root=self.trial, workspace=self.workspace,
            verifier_root=self.verifier, scratch_root=self.scratch,
            pi_state=self.pi_state, inference_port=self.port, hardware=False,
        ), self.host), self.agent_profile)
        write_profile(build_profile(ProfileRequest(
            phase="verifier", trial_root=self.trial, workspace=self.workspace,
            verifier_root=self.verifier, scratch_root=self.scratch,
            pi_state=None, inference_port=None, hardware=False,
        ), self.host), self.verifier_profile)
        self.runner = FenceProcessRunner(self.host.provider_config("fence").executable)
        self.python = self.host.toolchain_paths["python"][0]
        self._counter = 0

    def tearDown(self) -> None:
        self.temporary.cleanup()

    async def run_python(
        self, code: str, *arguments: str, phase: str = "agent", timeout: int = 10,
    ):
        self._counter += 1
        stdout = self.trial / f"probe-{self._counter}.stdout"
        stderr = self.trial / f"probe-{self._counter}.stderr"
        environment = {
            "PATH": os.pathsep.join([
                str(self.python.parent), "/run/current-system/sw/bin", "/usr/bin:/bin",
            ]),
            "HOME": str(self.scratch),
            "TMPDIR": str(self.scratch),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        request = CommandRequest(
            argv=(str(self.python), "-c", code, *arguments),
            cwd=self.workspace,
            env=environment,
            profile_path=self.agent_profile if phase == "agent" else self.verifier_profile,
            stdout_path=stdout,
            stderr_path=stderr,
            timeout_seconds=timeout,
        )
        result = await self.runner.run(request)
        return result, stdout, stderr

    async def test_outside_read_and_write_are_denied(self) -> None:
        outside = self.root / "outside.txt"
        outside.write_text("secret")
        result, stdout, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(outside),
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("secret", stdout.read_text())
        target = Path.home() / f"satyrn-forbidden-{self.root.name}.txt"
        result, write_stdout, write_stderr = await self.run_python(
            "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('bad')",
            str(target),
        )
        self.assertNotEqual(
            result.exit_code,
            0,
            (target, result, write_stdout.read_text(), write_stderr.read_text()),
        )
        self.assertFalse(target.exists())

    async def test_loopback_is_available_to_agent(self) -> None:
        code = """import socket,threading
server=socket.socket(); server.bind(('127.0.0.1',0)); server.listen()
def serve():
 connection,_=server.accept(); connection.sendall(b'ok'); connection.close()
thread=threading.Thread(target=serve); thread.start()
client=socket.create_connection(server.getsockname()); assert client.recv(2)==b'ok'
client.close(); thread.join(); server.close(); print('loopback-ok')
"""
        result, stdout, _ = await self.run_python(code)
        self.assertEqual(result.exit_code, 0, stdout.read_text())
        self.assertIn("loopback-ok", stdout.read_text())

    async def test_external_network_is_denied(self) -> None:
        result, _, _ = await self.run_python(
            "import socket; socket.create_connection(('1.1.1.1',80),timeout=2)"
        )
        self.assertNotEqual(result.exit_code, 0)

    async def test_verifier_network_is_denied(self) -> None:
        result, _, _ = await self.run_python(
            "import socket; socket.create_connection(('1.1.1.1',80),timeout=2)",
            phase="verifier",
        )
        self.assertNotEqual(result.exit_code, 0)

    async def test_ambient_credentials_are_absent(self) -> None:
        result, stdout, _ = await self.run_python(
            "import os; print(os.environ.get('OPENROUTER_API_KEY','missing'))"
        )
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(stdout.read_text().strip(), "missing")

    async def test_hidden_grader_is_denied_to_agent(self) -> None:
        hidden = self.verifier / "grader_tests/secret.py"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("hidden")
        result, _, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(hidden),
        )
        self.assertNotEqual(result.exit_code, 0)

    async def test_transfer_rejects_symlink(self) -> None:
        (self.workspace / "link").symlink_to(self.root / "outside.txt")
        with self.assertRaises(ValueError):
            snapshot_agent_workspace(self.workspace, self.trial / "snapshot")

    async def test_timeout_returns_124(self) -> None:
        result, _, _ = await self.run_python("import time; time.sleep(30)", timeout=1)
        self.assertEqual(result.exit_code, 124)

    async def test_external_cancellation_propagates(self) -> None:
        task = asyncio.create_task(self.run_python("import time; time.sleep(30)", timeout=30))
        await asyncio.sleep(0.2)
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task

    async def test_parallel_trials_are_isolated(self) -> None:
        second = self.root / "second"
        workspace = second / "workspace"
        scratch = second / "scratch"
        pi_state = second / "pi"
        verifier = second / "verifier"
        for path in (workspace, scratch, pi_state, verifier):
            path.mkdir(parents=True, exist_ok=True)
        profile = second / "agent.json"
        write_profile(build_profile(ProfileRequest(
            phase="agent", trial_root=second, workspace=workspace,
            verifier_root=verifier, scratch_root=scratch,
            pi_state=pi_state, inference_port=self.port, hardware=False,
        ), self.host), profile)
        async def marker(root, workspace, profile, value):
            request = CommandRequest(
                argv=(str(self.python), "-c", "from pathlib import Path; Path('marker').write_text('" + value + "')"),
                cwd=workspace,
                env={
                    "PATH": str(self.python.parent) + ":/run/current-system/sw/bin",
                    "HOME": str(root),
                    "TMPDIR": str(root),
                },
                profile_path=profile,
                stdout_path=root / "stdout",
                stderr_path=root / "stderr",
                timeout_seconds=10,
            )
            return await self.runner.run(request)
        results = await asyncio.gather(
            marker(self.trial, self.workspace, self.agent_profile, "first"),
            marker(second, workspace, profile, "second"),
        )
        self.assertEqual([result.exit_code for result in results], [0, 0])
        self.assertEqual((self.workspace / "marker").read_text(), "first")
        self.assertEqual((workspace / "marker").read_text(), "second")


if __name__ == "__main__":
    unittest.main()
