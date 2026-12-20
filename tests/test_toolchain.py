"""Prove the one rule that resolves the host search path of the phases."""

from __future__ import annotations

import os
import tempfile
import unittest
from pathlib import Path
from typing import override

from satyrn_evals.sandbox.contract import HostProfile
from satyrn_evals.sandbox.toolchain import SEARCH_DIRECTORIES, toolchain_path


def _host(root: Path, toolchains: dict[str, tuple[Path, ...]]) -> HostProfile:
    """Return one host profile with the toolchains that the test names."""
    return HostProfile(
        providers={},
        inference_executable=root / "llama-server",
        inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        model_path=root / "model.gguf",
        model_sha256="b" * 64,
        toolchain_paths=toolchains,
        source_path=root / "host.json",
    )


class ToolchainPathTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def _executable(self, directory: str, name: str) -> Path:
        path = self.root / directory / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text("#!/bin/sh\nexit 0\n")
        path.chmod(0o755)
        return path

    def test_the_declared_directories_come_before_the_system_entries(self) -> None:
        """The search path must name the host profile first.

        A tool that the profile declares must win over the same name in a
        system directory, so the declared directories come first. An entry
        that is not a file declares no directory.
        """
        python = self._executable("toolchains/python", "python")
        shell = self._executable("toolchains/shell", "sh")
        absent = self.root / "absent" / "node"
        host = _host(
            self.root,
            {"python": (python, absent), "shell": (shell,)},
        )

        entries = toolchain_path(host).split(os.pathsep)
        system_entries = [
            entry for item in SEARCH_DIRECTORIES for entry in item.split(os.pathsep)
        ]

        self.assertEqual(
            entries,
            [str(python.parent), str(shell.parent), *system_entries],
        )


if __name__ == "__main__":
    unittest.main()
