"""Prove the shared verifier request, tree, timeout, and import trust."""

from __future__ import annotations

import asyncio
import os
import subprocess
import sys
import unittest
from pathlib import Path
from unittest.mock import patch

from satyrn_evals.cases.fixture import prove_fixture
from satyrn_evals.runtime.grade import (
    COLLECTION_EXIT_CODE,
    FAILED_EXIT_CODE,
    GRADER_TIMEOUT_SECONDS,
)
from satyrn_evals.runtime.sandbox import AttemptStageError
from satyrn_evals.runtime.verifier import (
    APPLICATION_URL_ENV,
    APPLICATION_WORKSPACE_NAME,
    VERIFIER_WORKSPACE_NAME,
    VerifierPaths,
)
from satyrn_evals.runtime.verifier import verifier_paths as real_verifier_paths
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.process import CommandRequest
from tests import attempt_helpers
from tests.attempt_helpers import DOCTYPE_CHECK

APP_CHECK: str = "grader_tests/test_app.py::test_app_is_importable"
LAZY_IMPORT_CHECK: str = (
    "grader_tests/test_phase.py::test_missing_phase_module_fails_the_check"
)
LAZY_IMPORT_GRADER: str = """\
import importlib
import os
import sys


def test_missing_phase_module_fails_the_check() -> None:
    sys.path.insert(0, os.environ["SATYRN_VERIFIER_WORKSPACE"])
    models = importlib.import_module("models")
    assert models is not None
"""
HOSTILE_MARKER: str = "hostile-pytest-ran"
HOSTILE_PYTEST: str = f"""\
from pathlib import Path

Path({HOSTILE_MARKER!r}).write_text("ran")
raise SystemExit(66)
"""
APP_GRADER: str = """\
import os
import sys

import pytest  # noqa: F401 - the trusted module is imported before the workspace

workspace = os.environ["SATYRN_VERIFIER_WORKSPACE"]
sys.path.insert(0, workspace)

from app import app  # noqa: E402 - the trusted variable names the workspace


def test_app_is_importable() -> None:
    assert app == "trusted app"
"""


def _verifier_owner(request: CommandRequest) -> Path:
    """Return the directory that one verifier request treats as its root.

    The proof and the trial each own a root. Both name the verifier tree and
    the copied workspace below it, so the shape of the two requests is the
    same and the roots are not.
    """
    return request.cwd.parent.parent


def _verifier_shape(root: Path) -> tuple[list[str], dict[str, str]]:
    """Return every path below one verifier root and its trusted file contents.

    The proof overlays a baseline on the copied workspace, so the workspace
    contents differ by design and are compared by path only. The layout and
    every trusted file outside the workspace must be the same.
    """
    paths: list[str] = []
    trusted: dict[str, str] = {}
    for path in sorted(root.rglob("*")):
        relative = path.relative_to(root)
        paths.append(str(relative))
        workspace_roots = {VERIFIER_WORKSPACE_NAME, APPLICATION_WORKSPACE_NAME}
        if relative.parts[0] not in workspace_roots and path.is_file():
            trusted[str(relative)] = path.read_text(encoding="utf-8", errors="replace")
    return paths, trusted


def _without_root(environment: dict[str, str], root: Path) -> dict[str, str]:
    """Return one environment with the caller's own root replaced by a name."""
    normalized = {
        key: value.replace(str(root), "{root}") for key, value in environment.items()
    }
    if APPLICATION_URL_ENV in normalized:
        normalized[APPLICATION_URL_ENV] = "http://127.0.0.1:{port}"
    return normalized


def _application_port(request: CommandRequest) -> str:
    """Return the loopback port that the request argv carries."""
    port = request.argv[-1]
    assert port.isdigit(), request.argv
    return port


class AttemptSandboxTests(attempt_helpers.SandboxTestCase):
    async def test_the_grader_uses_the_shared_timeout(self) -> None:
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        self.assertEqual(
            self.runner.requests[-1].timeout_seconds,
            GRADER_TIMEOUT_SECONDS,
        )

    async def test_a_missing_grader_file_is_a_verifier_fault(self) -> None:
        """The trial refuses an expected check that names no grader file.

        The fixture proof reports such a check as a case fault. The trial
        must refuse the same check at the verifier stage, so one invalid
        node id is not refused by one path and graded by the other.
        """
        await self.sandbox.start_verifier()

        with self.assertRaises(AttemptStageError) as caught:
            await self.sandbox.run_grader("grader_tests/test_absent.py::test_absent", 1)

        self.assertEqual(caught.exception.stage, "verifier")
        self.assertIn("test_absent.py", str(caught.exception))
        self.assertEqual(self.runner.requests, [])

    def test_the_proof_and_the_trial_build_the_same_verifier_request(
        self,
    ) -> None:
        """The proof and a trial must run the one shared verifier contract.

        Both paths copy the grader and the workspace the same way, so for the
        same case, host, node id, and index they must run the same command in
        the same directory with the same environment and the same time limit.
        Each caller supplies only the log directory and the profile file name
        below the root that it owns.

        The proof runs its own event loop, so this test drives both paths
        from a synchronous method.
        """
        prove_fixture(
            self.provider,
            load_host_profile(self.host_path),
            self.case,
            self.case.known_good,
            hardware=False,
        )
        proof_application = self.runner.requests[-2]
        proof = self.runner.requests[-1]
        asyncio.run(self.sandbox.start_verifier())
        asyncio.run(self.sandbox.run_grader(DOCTYPE_CHECK, 1))
        trial_application = self.runner.requests[-2]
        trial = self.runner.requests[-1]

        proof_root = _verifier_owner(proof)
        trial_root = _verifier_owner(trial)
        proof_port = _application_port(proof_application)
        trial_port = _application_port(trial_application)
        self.assertEqual(
            tuple(
                argument.replace(str(proof_root), "{root}").replace(
                    proof_port, "{port}"
                )
                for argument in proof_application.argv
            ),
            tuple(
                argument.replace(str(trial_root), "{root}").replace(
                    trial_port, "{port}"
                )
                for argument in trial_application.argv
            ),
        )
        self.assertEqual(
            _without_root(proof_application.env, proof_root),
            _without_root(trial_application.env, trial_root),
        )
        self.assertEqual(
            proof_application.timeout_seconds,
            trial_application.timeout_seconds,
        )
        self.assertEqual(proof_application.profile_path.parent, proof_root)
        self.assertEqual(trial_application.profile_path.parent, trial_root)
        self.assertNotEqual(proof_root, trial_root)
        self.assertEqual(
            tuple(
                argument.replace(str(proof_root), "{root}") for argument in proof.argv
            ),
            tuple(
                argument.replace(str(trial_root), "{root}") for argument in trial.argv
            ),
        )
        self.assertEqual(
            _without_root(proof.env, proof_root),
            _without_root(trial.env, trial_root),
        )
        self.assertEqual(proof.timeout_seconds, trial.timeout_seconds)
        self.assertEqual(
            proof.cwd.relative_to(proof_root),
            trial.cwd.relative_to(trial_root),
        )
        self.assertEqual(proof.profile_path.parent, proof_root)
        self.assertEqual(trial.profile_path.parent, trial_root)
        self.assertEqual(proof.stdout_path.name, trial.stdout_path.name)
        self.assertEqual(proof.stderr_path.name, trial.stderr_path.name)
        self.assertEqual(
            proof.stdout_path.relative_to(proof_root),
            Path("verifier") / "logs" / proof.stdout_path.name,
        )
        self.assertEqual(trial.stdout_path.parent, trial_root)

    def test_the_proof_and_the_trial_build_the_same_verifier_tree(self) -> None:
        """Both callers must build one verifier tree, not two look-alikes.

        The factory owns the directories, the snapshot name, and the grader
        copy. A proof that passes on a tree that a trial never builds proves
        nothing, so each caller must produce the same layout and the same
        trusted files below the root that it owns.
        """
        trees: list[tuple[list[str], dict[str, str]]] = []

        def record(
            root: Path,
            grader_source: Path,
            workspace_source: Path,
            profile: Path,
            log_directory: Path,
            application_profile: Path,
            probe_source: Path | None = None,
            probe_profile: Path | None = None,
        ) -> VerifierPaths:
            paths = real_verifier_paths(
                root,
                grader_source,
                workspace_source,
                profile,
                log_directory,
                application_profile,
                probe_source=probe_source,
                probe_profile=probe_profile,
            )
            trees.append(_verifier_shape(root))
            return paths

        with (
            patch("satyrn_evals.cases.fixture.verifier_paths", side_effect=record),
            patch("satyrn_evals.runtime.sandbox.verifier_paths", side_effect=record),
        ):
            prove_fixture(
                self.provider,
                load_host_profile(self.host_path),
                self.case,
                self.case.known_good,
                hardware=False,
            )
            asyncio.run(self.sandbox.start_verifier())
            asyncio.run(self.sandbox.run_grader(DOCTYPE_CHECK, 1))

        self.assertEqual(len(trees), 2)
        self.assertEqual(trees[0], trees[1])
        paths, trusted = trees[0]
        self.assertIn("grader_tests/test_home.py", trusted)
        for name in (
            "logs",
            "results",
            "tmp",
            VERIFIER_WORKSPACE_NAME,
            APPLICATION_WORKSPACE_NAME,
        ):
            self.assertIn(name, paths)

    def run_captured_command(
        self, request: CommandRequest
    ) -> subprocess.CompletedProcess[str]:
        """Run one captured verifier command with the test interpreter."""
        environment = {
            key: value
            for key, value in {**os.environ, **request.env}.items()
            if not key.startswith("PYTEST")
        }
        return subprocess.run(
            [sys.executable, *request.argv[1:]],
            cwd=request.cwd,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
        )

    async def test_the_grader_never_reads_a_config_above_the_verifier_root(
        self,
    ) -> None:
        """A config file above the verifier root must not reach the grader.

        pytest climbs from the directory that it runs in to the first config
        file. Here the config above the verifier root carries an addopts
        selector, so a grader that read it selects no check and exits 5. The
        trusted config keeps root discovery inside the verifier root, so the
        expected check runs and exits 0.
        """
        above = self.root / "pyproject.toml"
        above.write_text('[tool.pytest]\nini_options.addopts = "-k no_such_check"\n')
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(DOCTYPE_CHECK, 1)

        request = self.runner.requests[-1]
        config = self.sandbox.verifier_root / "pytest.ini"
        self.assertEqual(request.argv[request.argv.index("-c") + 1], str(config))
        self.assertTrue(config.is_file())
        self.assertTrue(config.is_relative_to(self.sandbox.verifier_root))
        completed = self.run_captured_command(request)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)

    async def test_a_missing_phase_module_fails_the_check_not_collection(
        self,
    ) -> None:
        """A lazy workspace import turns a missing module into a failed check.

        A later-phase case starts without the module that the phase adds. A
        module-scope import would end pytest collection with exit code 2. The
        grader imports the workspace module inside the test, so pytest reports
        a failed check with exit code 1.
        """
        (self.case.grader / "test_phase.py").write_text(LAZY_IMPORT_GRADER)
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(LAZY_IMPORT_CHECK, 1)

        request = self.runner.requests[-1]
        completed = self.run_captured_command(request)
        output = completed.stdout + completed.stderr
        self.assertEqual(completed.returncode, FAILED_EXIT_CODE, output)
        self.assertNotEqual(completed.returncode, COLLECTION_EXIT_CODE)
        self.assertIn("ModuleNotFoundError", output)
        self.assertIn("1 failed", output)

    async def test_a_workspace_module_cannot_shadow_trusted_pytest(self) -> None:
        """An agent pytest module must not replace the trusted one.

        The agent workspace holds a pytest module that would end the run with
        its own exit code. The trusted grader imports pytest before it adds
        the workspace to `sys.path` from the trusted variable, so the check
        runs, and the application still imports from the workspace.
        """
        (self.case.grader / "test_app.py").write_text(APP_GRADER)
        (self.attempt.workspace / "app.py").write_text("app = 'trusted app'\n")
        (self.attempt.workspace / "pytest.py").write_text(HOSTILE_PYTEST)
        await self.sandbox.start_verifier()

        await self.sandbox.run_grader(APP_CHECK, 1)

        request = self.runner.requests[-1]
        self.assertIn("-P", request.argv)
        completed = self.run_captured_command(request)
        self.assertEqual(completed.returncode, 0, completed.stdout + completed.stderr)
        self.assertFalse((self.sandbox.verifier_workspace / HOSTILE_MARKER).exists())


if __name__ == "__main__":
    unittest.main()
