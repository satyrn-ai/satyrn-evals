from __future__ import annotations

import sys
import tempfile
import unittest
from pathlib import Path
from typing import override

from satyrn_evals.nono.process import NonoProcessRunner
from satyrn_evals.sandbox.process import CommandRequest


class CommandRequestTests(unittest.IsolatedAsyncioTestCase):
    """The runner rejects a request that cannot describe one command."""

    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def request(self, argv: tuple[str, ...], timeout: float = 2) -> CommandRequest:
        return CommandRequest(
            argv=argv,
            cwd=self.root,
            env={},
            profile_path=self.root / "profile.json",
            stdout_path=self.root / "stdout.log",
            stderr_path=self.root / "stderr.log",
            timeout_seconds=timeout,
        )

    async def test_start_rejects_an_empty_argv(self) -> None:
        with self.assertRaisesRegex(ValueError, "argv"):
            await NonoProcessRunner().start(self.request(()))

    async def test_start_rejects_a_non_positive_timeout(self) -> None:
        with self.assertRaisesRegex(ValueError, "timeout_seconds"):
            await NonoProcessRunner().start(
                self.request((sys.executable, "-c", "pass"), timeout=0)
            )


if __name__ == "__main__":
    unittest.main()
