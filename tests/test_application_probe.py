"""Prove the application probe request, tree, and lifecycle trust."""

from __future__ import annotations

import asyncio
import json
import os
import re
import tempfile
import unittest
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING, override

import pytest

from satyrn_evals.cases.fixture import prove_fixture
from satyrn_evals.runtime import verifier as verifier_runtime
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.runtime.verifier import (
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


def _verifier_owner(request: CommandRequest) -> Path:
    """Return the directory that one verifier request treats as its root."""
    return request.cwd.parent.parent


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
