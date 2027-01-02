"""Prove the shared verifier request, tree, timeout, and import trust."""

from __future__ import annotations

import asyncio
import json
import os
import re
import subprocess
import sys
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, override
from unittest.mock import patch

import pytest

from satyrn_evals.cases.fixture import prove_fixture
from satyrn_evals.runtime import verifier as verifier_runtime
from satyrn_evals.runtime.grade import (
    COLLECTION_EXIT_CODE,
    FAILED_EXIT_CODE,
    GRADER_TIMEOUT_SECONDS,
)
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.runtime.verifier import (
    APPLICATION_URL_ENV,
    APPLICATION_WORKSPACE_NAME,
    VERIFIER_WORKSPACE_NAME,
    ApplicationFault,
    VerifierPaths,
    VerifierRequestError,
    run_with_application,
)
from satyrn_evals.runtime.verifier import verifier_paths as real_verifier_paths
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests import attempt_helpers
from tests.attempt_helpers import DOCTYPE_CHECK

if TYPE_CHECKING:
    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.sandbox.process import CommandErrorStage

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


def _case_with_probe(case: LoadedCase) -> LoadedCase:
    """Return a loaded case whose interface declares its authored probe."""
    interface = case.spec.interface.model_copy(update={"probe": "application_probe.py"})
    return replace(
        case,
        spec=case.spec.model_copy(update={"interface": interface}),
    )


def _normalized_request(
    request: CommandRequest, root: Path, application_port: str
) -> tuple[object, ...]:
    """Replace caller-owned paths and the port in one command request."""

    def normalize(value: str) -> str:
        return value.replace(str(root), "{root}").replace(application_port, "{port}")

    return (
        tuple(normalize(argument) for argument in request.argv),
        normalize(str(request.cwd)),
        {key: normalize(value) for key, value in request.env.items()},
        normalize(str(request.profile_path.parent)),
        request.stdout_path.name,
        request.stderr_path.name,
        request.timeout_seconds,
    )


class _AttemptProbeRunner(attempt_helpers.FakeRunner):
    """Answer the optional probe before the inherited application lifecycle."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        if request.profile_path.name != "sandbox-probe.json":
            return await super().run(request)
        self.requests.append(request)
        self.events.append("probe")
        probe_result = Path(request.env[verifier_runtime.PROBE_RESULT_ENV])
        probe_result.write_text(json.dumps({"fresh": True}))
        return _command_result(0)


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

    def test_the_proof_and_the_trial_build_the_same_probe_requests(self) -> None:
        """Proof and trial normalize to the same probe, application, and check."""
        case = _case_with_probe(self.case)
        (case.grader / "application_probe.py").write_text("print('probe')\n")
        runner = _AttemptProbeRunner()
        self.provider.runner = runner
        attempt = self.make_attempt(case)
        sandbox = AttemptSandbox(attempt, self.provider)

        prove_fixture(
            self.provider,
            load_host_profile(self.host_path),
            case,
            case.known_good,
            hardware=False,
        )
        proof_requests = runner.requests[-3:]
        asyncio.run(sandbox.start_verifier())
        asyncio.run(sandbox.run_grader(DOCTYPE_CHECK, 1))
        trial_requests = runner.requests[-3:]

        self.assertEqual(len(proof_requests), 3)
        self.assertEqual(len(trial_requests), 3)
        proof_root = _verifier_owner(proof_requests[-1])
        trial_root = _verifier_owner(trial_requests[-1])
        proof_port = _application_port(proof_requests[1])
        trial_port = _application_port(trial_requests[1])
        for proof, trial in zip(proof_requests, trial_requests, strict=True):
            self.assertEqual(
                _normalized_request(proof, proof_root, proof_port),
                _normalized_request(trial, trial_root, trial_port),
            )
        self.assertEqual(
            runner.events[-4:], ["probe", "application", "verifier", "stop"]
        )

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


def _verifier_sources(root: Path) -> tuple[Path, Path]:
    grader = root / "grader"
    grader.mkdir()
    workspace = root / "workspace"
    workspace.mkdir()
    return grader, workspace


def _build_verifier_paths(
    root: Path,
    grader: Path,
    workspace: Path,
    *,
    probe_source: Path | None = None,
    probe_profile: Path | None = None,
) -> VerifierPaths:
    return real_verifier_paths(
        root / "verifier",
        grader,
        workspace,
        root / "verifier.json",
        root / "verifier" / "logs",
        root / "application.json",
        probe_source=probe_source,
        probe_profile=probe_profile,
    )


def _request_host(root: Path) -> HostProfile:
    return HostProfile(
        providers={},
        inference_executable=root / "llama-server",
        inference_package_revision="test",
        toolchain_paths={"python": (root / "python",)},
        source_path=root / "host.json",
    )


def test_the_probe_request_is_separate_from_the_http_application(
    tmp_path: Path,
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_source = grader / "application_probe.py"
    probe_source.write_text("print('probe')\n")
    paths = _build_verifier_paths(
        tmp_path,
        grader,
        workspace,
        probe_source=probe_source,
        probe_profile=tmp_path / "sandbox-probe.json",
    )
    host = _request_host(tmp_path)
    python = tmp_path / "python"

    probe_request = verifier_runtime.application_probe_request(
        paths, 2, host, python, 9932
    )
    http_application = verifier_runtime.application_request(
        paths, ("{python}", "-m", "app"), 2, host, python, 9932
    )

    assert paths.probe_result is not None
    assert probe_request.env[verifier_runtime.PROBE_RESULT_ENV] == str(
        paths.probe_result
    )
    assert verifier_runtime.PROBE_RESULT_ENV not in http_application.env
    assert probe_request.profile_path != http_application.profile_path
    assert paths.probe_script is not None
    assert probe_request.argv == (str(python), "-P", str(paths.probe_script))
    assert probe_request.cwd == paths.application_workspace
    assert probe_request.stdout_path == paths.log_directory / "probe-2.stdout.log"
    assert probe_request.stderr_path == paths.log_directory / "probe-2.stderr.log"


@pytest.mark.parametrize("with_probe", [False, True])
def test_the_verifier_receives_the_probe_result_only_for_a_probe_case(
    tmp_path: Path, with_probe: bool
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    (grader / "test_probe.py").write_text("def test_probe():\n    pass\n")
    probe_source = grader / "application_probe.py"
    probe_profile = tmp_path / "sandbox-probe.json"
    if with_probe:
        probe_source.write_text("print('probe')\n")
    else:
        probe_source = None
        probe_profile = None
    paths = _build_verifier_paths(
        tmp_path,
        grader,
        workspace,
        probe_source=probe_source,
        probe_profile=probe_profile,
    )

    request = verifier_runtime.verifier_request(
        paths,
        "grader_tests/test_probe.py::test_probe",
        1,
        _request_host(tmp_path),
        tmp_path / "python",
        9932,
    )

    if with_probe:
        assert paths.probe_result is not None
        assert request.env[verifier_runtime.PROBE_RESULT_ENV] == str(paths.probe_result)
    else:
        assert verifier_runtime.PROBE_RESULT_ENV not in request.env


def test_the_probe_tree_copies_only_the_declared_source(tmp_path: Path) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_source = grader / "application_probe.py"
    probe_source.write_text("print('probe')\n")
    (grader / "unrelated.py").write_text("print('unrelated')\n")
    probe_profile = tmp_path / "sandbox-probe.json"

    paths = _build_verifier_paths(
        tmp_path,
        grader,
        workspace,
        probe_source=probe_source,
        probe_profile=probe_profile,
    )

    assert paths.probe_script == paths.root / "probe" / "application_probe.py"
    assert paths.probe_result == paths.root / "probe-results" / "result.json"
    assert paths.probe_profile == probe_profile
    assert paths.probe_script is not None
    assert paths.probe_result is not None
    assert paths.probe_script.read_text() == "print('probe')\n"
    assert list(paths.probe_script.parent.iterdir()) == [paths.probe_script]
    assert paths.probe_result.parent.is_dir()


@pytest.mark.parametrize("destination_name", ["probe", "probe-results"])
def test_the_probe_tree_rejects_a_symbolic_link_destination(
    tmp_path: Path, destination_name: str
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_source = grader / "application_probe.py"
    probe_source.write_text("print('probe')\n")
    verifier_root = tmp_path / "verifier"
    verifier_root.mkdir()
    outside = tmp_path / "outside"
    outside.mkdir()
    destination = verifier_root / destination_name
    destination.symlink_to(outside, target_is_directory=True)

    with pytest.raises(
        (ValueError, VerifierRequestError), match=re.escape(str(destination))
    ):
        _build_verifier_paths(
            tmp_path,
            grader,
            workspace,
            probe_source=probe_source,
            probe_profile=tmp_path / "sandbox-probe.json",
        )

    assert list(outside.iterdir()) == []


def test_the_verifier_tree_has_no_probe_paths_without_a_probe(
    tmp_path: Path,
) -> None:
    grader, workspace = _verifier_sources(tmp_path)

    paths = _build_verifier_paths(tmp_path, grader, workspace)

    assert paths.probe_script is None
    assert paths.probe_result is None
    assert paths.probe_profile is None
    assert not (paths.root / "probe").exists()
    assert not (paths.root / "probe-results").exists()


@pytest.mark.parametrize("source_kind", ["missing", "directory", "symbolic link"])
def test_the_probe_tree_rejects_a_source_that_is_not_a_regular_file(
    tmp_path: Path, source_kind: str
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_source = grader / "application_probe.py"
    if source_kind == "directory":
        probe_source.mkdir()
    elif source_kind == "symbolic link":
        target = grader / "target.py"
        target.write_text("print('target')\n")
        probe_source.symlink_to(target)

    with pytest.raises(
        (ValueError, VerifierRequestError), match=re.escape(str(probe_source))
    ):
        _build_verifier_paths(
            tmp_path,
            grader,
            workspace,
            probe_source=probe_source,
            probe_profile=tmp_path / "sandbox-probe.json",
        )


def test_the_probe_tree_requires_a_profile_for_a_probe_source(
    tmp_path: Path,
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_source = grader / "application_probe.py"
    probe_source.write_text("print('probe')\n")

    with pytest.raises(VerifierRequestError, match=re.escape(str(probe_source))):
        _build_verifier_paths(tmp_path, grader, workspace, probe_source=probe_source)


def test_the_probe_tree_rejects_a_profile_without_a_probe_source(
    tmp_path: Path,
) -> None:
    grader, workspace = _verifier_sources(tmp_path)
    probe_profile = tmp_path / "sandbox-probe.json"

    with pytest.raises(VerifierRequestError, match=re.escape(str(probe_profile))):
        _build_verifier_paths(tmp_path, grader, workspace, probe_profile=probe_profile)


class _FakeRunningApplication:
    def __init__(
        self, result: CommandResult, stop_error: Exception | None = None
    ) -> None:
        self._result = result
        self._stop_error = stop_error
        self.stops = 0
        self.events: list[str] | None = None

    def exited(self) -> bool:
        return False

    async def stop(self) -> None:
        self.stops += 1
        if self.events is not None:
            self.events.append("stop")
        if self._stop_error is not None:
            raise self._stop_error

    async def wait(self) -> CommandResult:
        return self._result


class _FakeProcessRunner:
    def __init__(
        self,
        running: _FakeRunningApplication,
        check_result: CommandResult | None = None,
        check_error: Exception | None = None,
        *,
        probe_result_path: Path | None = None,
        probe_exit_code: int = 0,
        probe_error_stage: CommandErrorStage | None = None,
        probe_cleanup_error: str | None = None,
        probe_timed_out: bool = False,
        write_probe_result: bool = False,
    ) -> None:
        self._running = running
        self._check_result = check_result
        self._check_error = check_error
        self._probe_result_path = probe_result_path
        self._probe_exit_code = probe_exit_code
        self._probe_error_stage = probe_error_stage
        self._probe_cleanup_error = probe_cleanup_error
        self._probe_timed_out = probe_timed_out
        self._write_probe_result = write_probe_result
        self._pending_probe = probe_result_path is not None
        self.events: list[str] = []
        self.requests: list[CommandRequest] = []
        self.results: list[CommandResult] = []
        self.verifier_probe_results: list[dict[str, object] | None] = []
        self._running.events = self.events

    async def start(self, request: CommandRequest) -> _FakeRunningApplication:
        self.requests.append(request)
        self.events.append("application")
        return self._running

    async def run(self, request: CommandRequest) -> CommandResult:
        self.requests.append(request)
        if self._pending_probe:
            self._pending_probe = False
            self.events.append("probe")
            if self._write_probe_result:
                assert self._probe_result_path is not None
                self._probe_result_path.write_text(json.dumps({"fresh": True}))
            result = _command_result(
                self._probe_exit_code,
                error_stage=self._probe_error_stage,
                cleanup_error=self._probe_cleanup_error,
                timed_out=self._probe_timed_out,
            )
            self.results.append(result)
            return result
        self.events.append("verifier")
        if self._probe_result_path is not None:
            self.verifier_probe_results.append(
                json.loads(self._probe_result_path.read_text())
                if self._probe_result_path.exists()
                else None
            )
        if self._check_error is not None:
            raise self._check_error
        assert self._check_result is not None
        self.results.append(self._check_result)
        return self._check_result


def _command_result(
    exit_code: int,
    *,
    error_stage: CommandErrorStage | None = None,
    cleanup_error: str | None = None,
    timed_out: bool = False,
) -> CommandResult:
    return CommandResult(
        exit_code=exit_code,
        started_at="start",
        finished_at="finish",
        error_stage=error_stage,
        cleanup_error=cleanup_error,
        timed_out=timed_out,
    )


class RunWithApplicationTests(unittest.IsolatedAsyncioTestCase):
    async def test_a_check_fault_wins_over_application_stop_faults(self) -> None:
        for stop_error in (None, RuntimeError("stop failed")):
            with self.subTest(stop_error=stop_error):
                running = _FakeRunningApplication(
                    _command_result(137, cleanup_error="kill failed"),
                    stop_error=stop_error,
                )
                runner = _FakeProcessRunner(
                    running, check_error=RuntimeError("grader failed")
                )

                with self.assertRaisesRegex(RuntimeError, "grader failed"):
                    await run_with_application(runner, _request(), _request())

                self.assertEqual(running.stops, 1)
                self.assertEqual(runner.events, ["application", "verifier", "stop"])

    async def test_a_clean_check_raises_the_application_fault_kind(self) -> None:
        for kind, result in (
            ("sandbox", _command_result(125, error_stage="sandbox")),
            ("cleanup", _command_result(0, cleanup_error="kill failed")),
        ):
            with self.subTest(kind=kind):
                running = _FakeRunningApplication(result)
                runner = _FakeProcessRunner(running, check_result=_command_result(0))

                with self.assertRaises(ApplicationFault) as caught:
                    await run_with_application(runner, _request(), _request())

                self.assertEqual(caught.exception.kind, kind)
                self.assertEqual(running.stops, 1)
                self.assertEqual(runner.events, ["application", "verifier", "stop"])

    async def test_a_probe_runs_first_and_replaces_the_old_result(self) -> None:
        """Each check gets a fresh probe result before the application starts."""
        with tempfile.TemporaryDirectory() as directory:
            probe_result = Path(directory) / "result.json"
            probe_result.write_text(json.dumps({"fresh": False}))
            running = _FakeRunningApplication(_command_result(0))
            runner = _FakeProcessRunner(
                running,
                check_result=_command_result(0),
                probe_result_path=probe_result,
                write_probe_result=True,
            )

            result = await run_with_application(
                runner,
                _request(),
                _request(),
                probe=_request(),
                probe_result=probe_result,
            )

            self.assertEqual(result.exit_code, 0)
            self.assertEqual(
                runner.events, ["probe", "application", "verifier", "stop"]
            )
            self.assertEqual(runner.verifier_probe_results, [{"fresh": True}])

    async def test_a_nonzero_probe_exit_cannot_leave_a_stale_result(self) -> None:
        """A failed probe leaves no old result for the verifier to accept."""
        with tempfile.TemporaryDirectory() as directory:
            probe_result = Path(directory) / "result.json"
            probe_result.write_text(json.dumps({"fresh": False}))
            running = _FakeRunningApplication(_command_result(0))
            runner = _FakeProcessRunner(
                running,
                check_result=_command_result(0),
                probe_result_path=probe_result,
                probe_exit_code=1,
            )

            result = await run_with_application(
                runner,
                _request(),
                _request(),
                probe=_request(),
                probe_result=probe_result,
            )

            self.assertEqual(result.exit_code, 0)
            self.assertEqual(
                runner.events, ["probe", "application", "verifier", "stop"]
            )
            self.assertEqual(runner.verifier_probe_results, [None])
            self.assertFalse(probe_result.exists())

    async def test_stale_result_removal_does_not_follow_a_symbolic_link(self) -> None:
        """Removing a linked result leaves its external target unchanged."""
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            target = root / "target.json"
            target.write_text(json.dumps({"fresh": False}))
            probe_result = root / "result.json"
            probe_result.symlink_to(target)
            running = _FakeRunningApplication(_command_result(0))
            runner = _FakeProcessRunner(
                running,
                check_result=_command_result(0),
                probe_result_path=probe_result,
                probe_exit_code=1,
            )

            await run_with_application(
                runner,
                _request(),
                _request(),
                probe=_request(),
                probe_result=probe_result,
            )

            self.assertEqual(
                runner.events, ["probe", "application", "verifier", "stop"]
            )
            self.assertEqual(runner.verifier_probe_results, [None])
            self.assertFalse(probe_result.is_symlink())
            self.assertEqual(json.loads(target.read_text()), {"fresh": False})

    async def test_an_old_directory_or_special_result_is_refused(self) -> None:
        """Only a regular result file or its symbolic link can be removed."""
        for kind in ("directory", "fifo"):
            with self.subTest(kind=kind), tempfile.TemporaryDirectory() as directory:
                probe_result = Path(directory) / "result.json"
                if kind == "directory":
                    probe_result.mkdir()
                else:
                    os.mkfifo(probe_result)
                running = _FakeRunningApplication(_command_result(0))
                runner = _FakeProcessRunner(
                    running,
                    check_result=_command_result(0),
                    probe_result_path=probe_result,
                )

                with self.assertRaisesRegex(ValueError, "probe result"):
                    await run_with_application(
                        runner,
                        _request(),
                        _request(),
                        probe=_request(),
                        probe_result=probe_result,
                    )

                self.assertEqual(runner.events, [])
                self.assertEqual(running.stops, 0)

    async def test_a_probe_timeout_prevents_application_startup(self) -> None:
        """A timeout stays an infrastructure result even with a fresh result."""
        for fresh_result in (False, True):
            with (
                self.subTest(fresh_result=fresh_result),
                tempfile.TemporaryDirectory() as directory,
            ):
                probe_result = Path(directory) / "result.json"
                running = _FakeRunningApplication(_command_result(0))
                runner = _FakeProcessRunner(
                    running,
                    check_result=_command_result(0),
                    probe_result_path=probe_result,
                    probe_exit_code=124,
                    probe_timed_out=True,
                    write_probe_result=fresh_result,
                )

                result = await run_with_application(
                    runner,
                    _request(),
                    _request(),
                    probe=_request(),
                    probe_result=probe_result,
                )

                self.assertIs(result, runner.results[0])
                self.assertEqual(result.exit_code, 124)
                self.assertTrue(result.timed_out)
                self.assertEqual(runner.events, ["probe"])
                self.assertEqual(runner.verifier_probe_results, [])
                self.assertEqual(running.stops, 0)
                self.assertEqual(probe_result.exists(), fresh_result)

    async def test_a_probe_sandbox_fault_prevents_application_startup(self) -> None:
        """A provider fault of the probe is an application sandbox fault."""
        with tempfile.TemporaryDirectory() as directory:
            running = _FakeRunningApplication(_command_result(0))
            runner = _FakeProcessRunner(
                running,
                check_result=_command_result(0),
                probe_result_path=Path(directory) / "result.json",
                probe_error_stage="sandbox",
                probe_cleanup_error="sandbox: the profile was rejected",
            )

            with self.assertRaises(ApplicationFault) as caught:
                await run_with_application(
                    runner,
                    _request(),
                    _request(),
                    probe=_request(),
                    probe_result=Path(directory) / "result.json",
                )

            self.assertEqual(caught.exception.kind, "sandbox")
            self.assertEqual(runner.events, ["probe"])
            self.assertEqual(running.stops, 0)


def _request() -> CommandRequest:
    return CommandRequest(
        argv=("python",),
        cwd=Path("/tmp"),
        env={},
        profile_path=Path("/tmp/profile.json"),
        stdout_path=Path("/tmp/stdout.log"),
        stderr_path=Path("/tmp/stderr.log"),
        timeout_seconds=10,
    )


if __name__ == "__main__":
    unittest.main()
