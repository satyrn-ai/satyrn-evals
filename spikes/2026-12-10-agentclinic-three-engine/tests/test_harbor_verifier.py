from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from harbor.environments.base import ExecResult
from harbor.models.task.task import Task
from harbor.models.trial.paths import TrialPaths

from agentclinic.harbor_verifier import AgentClinicVerifier
from agentclinic.task import ROOT, expected_ids


class FakeVerifierEnvironment:
    def __init__(self, root: Path, fail_start: bool = False) -> None:
        self.workspace = root / "snapshot"
        self.fail_start = fail_start
        self.phase = None
        self.snapshot_ready = False
        self.commands = []
        self.files = {}
        self.downloads = []

    def set_phase(self, phase: str) -> None:
        self.phase = phase

    async def prepare_verifier_snapshot(self) -> None:
        if self.fail_start:
            raise RuntimeError("snapshot failed")
        self.workspace.mkdir(parents=True)
        (self.workspace / "app.py").write_text("print('ok')")
        self.snapshot_ready = True

    async def exec(self, command: str, cwd=None, env=None, timeout_sec=None, user=None) -> ExecResult:
        self.commands.append((command, cwd))
        return ExecResult(stdout="ok", stderr="", return_code=0)

    async def upload_file(self, source, target) -> None:
        self.files[target] = Path(source).read_bytes()

    async def download_file(self, source, target) -> None:
        self.downloads.append((source, Path(target)))
        target = Path(target)
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(self.files[source])


class HarborVerifierTests(unittest.IsolatedAsyncioTestCase):
    async def test_verifier_uses_snapshot_relative_commands_and_declared_downloads(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            environment = FakeVerifierEnvironment(root)
            verifier = AgentClinicVerifier(
                task=Task(ROOT / "harbor/agentclinic"),
                trial_paths=TrialPaths(root / "trial"),
                environment=environment,
            )
            result = await verifier.verify()
            self.assertEqual(result.rewards, {"reward": 1.0})
            self.assertEqual(environment.phase, "verifier")
            self.assertTrue(environment.snapshot_ready)
            self.assertEqual(len(environment.commands), len(expected_ids()))
            for command, cwd in environment.commands:
                # The verifier names the tests root; the sandbox environment
                # rewrites that container path to a host path itself.
                self.assertIn("/tests/grader_tests/", command)
                self.assertNotIn("/app", command)
                self.assertIn("--rootdir /tests", command)
                self.assertEqual(cwd, "/app")
            checks = json.loads(environment.files["/logs/verifier/checks.json"])
            self.assertEqual(set(checks["checks"]), set(expected_ids()))
            self.assertIn(
                "/logs/verifier/checks.json",
                [source for source, _ in environment.downloads],
            )

    async def test_unstarted_grader_does_not_fabricate_checks(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            environment = FakeVerifierEnvironment(root, fail_start=True)
            verifier = AgentClinicVerifier(
                task=Task(ROOT / "harbor/agentclinic"),
                trial_paths=TrialPaths(root / "trial"),
                environment=environment,
            )
            with self.assertRaisesRegex(RuntimeError, "snapshot failed"):
                await verifier.verify()
            self.assertEqual(environment.commands, [])
            self.assertEqual(environment.files, {})
            self.assertEqual(environment.downloads, [])


if __name__ == "__main__":
    unittest.main()
