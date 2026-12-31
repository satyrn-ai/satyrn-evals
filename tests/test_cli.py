"""Prove the command line: records, exit codes, and the fixture proof."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast, override
from unittest.mock import AsyncMock, patch

import pytest

from satyrn_evals.cases.model import content_hash
from satyrn_evals.cli import main
from satyrn_evals.sandbox.agent import SATYRN_AGENT_VERSION
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from satyrn_evals.sandbox.process import (
    CommandRequest,
    CommandResult,
    ProcessRunner,
)
from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    OneShotRunner,
    make_host_executables,
)
from tests.cases.conftest import TemporaryCase, write_case

CASE_ID: str = "alpha"
GRADER_TEST: str = "def test_home_has_html5_doctype() -> None:\n    pass\n"
CANARY: str = "cli-proof-canary-91d2ba"


def _approve(temporary_case: TemporaryCase) -> None:
    """Approve the proof files by writing the current content hash to the manifest."""
    manifest_path = temporary_case.root / "cases" / "manifest.json"
    manifest_path.write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": CASE_ID,
                        "sha256": content_hash(temporary_case.case_dir),
                        "approved_by": "review",
                    }
                ]
            }
        )
        + "\n"
    )


def _prepare_proof_case(temporary_case: TemporaryCase) -> None:
    """Add the grader, the canary, and both baselines that the proof needs."""
    (temporary_case.case_dir / "grader" / "test_home.py").write_text(GRADER_TEST)
    (temporary_case.case_dir / "grader" / "canary").write_text(CANARY + "\n")
    for baseline, body in (("known-good", "good"), ("known-broken", "broken")):
        (temporary_case.case_dir / "baseline" / baseline / "app.py").write_text(body)
    _approve(temporary_case)


class QualifyRunner(OneShotRunner):
    """Run the grader request and fail only the broken baseline."""

    def __init__(self) -> None:
        self.requests: list[CommandRequest] = []

    @override
    async def start(self, request: CommandRequest) -> QualifyRunner:
        return self

    @override
    async def wait(self) -> CommandResult:
        return CommandResult(0, "start", "stop", None)

    @override
    async def stop(self) -> None:
        return

    async def run(self, request: CommandRequest) -> CommandResult:
        self.requests.append(request)
        broken = (request.cwd / "app.py").read_text().strip() == "broken"
        return CommandResult(
            exit_code=1 if broken else 0,
            started_at="start",
            finished_at="stop",
            cleanup_error=None,
        )


class QualifyProvider:
    """Expose the host profile and supply a proof runner."""

    def __init__(self, host: HostProfile) -> None:
        self.host = host
        self.runner = QualifyRunner()
        self.profile_requests: list[ProfileRequest] = []

    def preflight(self, trial_root: Path) -> PreflightResult:
        return PreflightResult("fixture", "0.16.0+satyrn.1", ("fixture",))

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        self.profile_requests.append(request)
        destination.write_text(json.dumps({"phase": request.phase}) + "\n")
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def create_runner(self) -> ProcessRunner:
        return self.runner

    def package_revision(self) -> str:
        return "0.16.0+satyrn.1"


def test_cli_list_cases_filters_one_suite(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    manifest_path = root / "cases" / "manifest.json"
    manifest = json.loads(manifest_path.read_text())
    manifest["cases"][0]["suite"] = "demo"
    manifest_path.write_text(json.dumps(manifest) + "\n")
    monkeypatch.chdir(root)

    assert main(["list-cases"]) == 0
    assert json.loads(capsys.readouterr().out.strip()) == {
        "cases": [temporary_case.entry.id]
    }
    assert main(["list-cases", "--suite", "demo"]) == 0
    assert json.loads(capsys.readouterr().out.strip()) == {
        "suite": "demo",
        "cases": [temporary_case.entry.id],
    }
    assert main(["list-cases", "--suite", "other"]) == 0
    assert json.loads(capsys.readouterr().out.strip()) == {
        "suite": "other",
        "cases": [],
    }


def test_cli_exit_code_is_one_on_a_mechanical_fault(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    runner = FakeRunner()
    runner.exit_code = 1
    provider = FakeProvider(runner)
    server = FakeServer()

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    record_path = Path(cast("str", json.loads(lines[0])))
    assert record_path.is_file()
    assert record_path.is_relative_to(root / "runs")
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    assert stored["case"] == CASE_ID
    assert stored["mechanical_status"] == "invalid"


class GraderFaultRunner(FakeRunner):
    """Report one selected exit code for the grader command only."""

    def __init__(self, exit_code: int) -> None:
        super().__init__()
        self.grader_exit_code = exit_code

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        if "pytest" not in request.argv:
            return result
        return CommandResult(
            self.grader_exit_code,
            result.started_at,
            result.finished_at,
            result.cleanup_error,
            result.error_stage,
        )


@pytest.mark.parametrize("grader_exit_code", [3, 4])
def test_cli_exit_code_is_one_on_a_grader_internal_error(
    grader_exit_code: int,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    provider = FakeProvider(GraderFaultRunner(grader_exit_code))
    server = FakeServer()

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        cli_exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert cli_exit_code == 1
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    record_path = Path(cast("str", json.loads(lines[0])))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    assert stored["status"] == "grader_failed"
    assert stored["mechanical_status"] == "invalid"


def test_cli_run_exits_zero_on_a_valid_trial(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    provider = FakeProvider(FakeRunner())
    server = FakeServer()
    run_root = tmp_path / "out"

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
                "--run-root",
                str(run_root),
            ]
        )

    assert exit_code == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    record_path = Path(cast("str", json.loads(lines[0])))
    assert record_path.is_relative_to(run_root)
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    assert stored["case"] == CASE_ID
    assert stored["status"] == "passed"
    assert stored["mechanical_status"] == "valid"


def test_cli_runs_defaults_to_one_trial(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()
    run_root = tmp_path / "out"

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
                "--run-root",
                str(run_root),
            ]
        )

    assert exit_code == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    assert provider.preflight_calls == 1
    assert len(runner.requests) == 3


def test_cli_runs_repeats_the_case_and_prints_every_record(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()
    run_root = tmp_path / "out"
    runs = 3

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
                "--run-root",
                str(run_root),
                "--runs",
                str(runs),
            ]
        )

    assert exit_code == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == runs
    paths = [Path(cast("str", json.loads(line))) for line in lines]
    assert len(set(paths)) == runs
    assert all(path.is_file() for path in paths)
    assert all(path.is_relative_to(run_root) for path in paths)
    stored = [cast("dict[str, object]", json.loads(path.read_text())) for path in paths]
    assert len({cast("str", record["run_id"]) for record in stored}) == runs
    for record in stored:
        assert record["case"] == CASE_ID
        assert record["status"] == "passed"
        assert record["mechanical_status"] == "valid"
    assert provider.preflight_calls == runs
    assert len(runner.requests) == 3 * runs


@pytest.mark.parametrize("runs", ["0", "-1"])
def test_cli_runs_rejects_a_non_positive_value(
    runs: str,
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    run_root = tmp_path / "out"

    with (
        patch("satyrn_evals.cli.create_provider") as factory,
        pytest.raises(SystemExit) as exited,
    ):
        main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
                "--run-root",
                str(run_root),
                "--runs",
                runs,
            ]
        )

    assert exited.value.code != 0
    error = capsys.readouterr().err
    assert "--runs" in error
    assert "positive integer" in error
    factory.assert_not_called()
    assert not run_root.exists()


def test_cli_qualify_does_the_fixture_proof(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    _prepare_proof_case(temporary_case)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    provider = QualifyProvider(load_host_profile(host_profile))

    with patch("satyrn_evals.cli.create_provider", return_value=provider) as factory:
        exit_code = main(
            [
                "qualify",
                "--case",
                CASE_ID,
                "--host-profile",
                str(host_profile),
            ]
        )

    factory.assert_called_once()
    assert exit_code == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0]) == {"case": CASE_ID, "passed": True}
    assert provider.runner.requests


def test_cli_qualify_needs_no_model_weights(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The fixture proof is model-free and passes no weights to the engine."""
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    _prepare_proof_case(temporary_case)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    provider = QualifyProvider(load_host_profile(host_profile))

    with patch("satyrn_evals.cli.create_provider", return_value=provider):
        exit_code = main(
            [
                "qualify",
                "--case",
                CASE_ID,
                "--host-profile",
                str(host_profile),
            ]
        )

    assert exit_code == 0
    inference = [
        request for request in provider.profile_requests if request.phase == "inference"
    ]
    assert inference
    assert all(request.model_path is None for request in inference)
    assert json.loads(capsys.readouterr().out.strip())["passed"] is True


def test_cli_qualify_redacts_the_canary_on_a_fault(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    _prepare_proof_case(temporary_case)
    (temporary_case.case_dir / "workspace" / "leak.txt").write_text(CANARY + "\n")
    _approve(temporary_case)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    provider = QualifyProvider(load_host_profile(host_profile))

    with patch("satyrn_evals.cli.create_provider", return_value=provider):
        exit_code = main(
            [
                "qualify",
                "--case",
                CASE_ID,
                "--host-profile",
                str(host_profile),
            ]
        )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert CANARY not in captured.out
    assert CANARY not in captured.err
    lines = captured.out.strip().splitlines()
    assert len(lines) == 1
    payload = cast("dict[str, object]", json.loads(lines[0]))
    assert payload["case"] == CASE_ID
    assert payload["passed"] is False
    fault = cast("dict[str, object]", payload["fault"])
    assert fault["stage"] == "case"
    message = cast("str", fault["message"])
    assert "leaks the canary" in message
    assert "leak.txt" in message
    assert provider.runner.requests == []


def _write_model_profile(path: Path, weights: Path) -> Path:
    """Write one schema version 1 model profile over the given weights."""
    if not weights.exists():
        weights.write_bytes(b"model")
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model": {
                    "id": "other-model",
                    "path": str(weights),
                    "sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
                    "context_window": 65536,
                    "max_output_tokens": 8192,
                    "seed": 9,
                    "temperature": 0.7,
                    "top_p": 0.9,
                },
            }
        )
        + "\n"
    )
    return path


def test_cli_run_uses_the_required_model_profile(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The required model profile selects the model that the trial runs."""
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    weights = tmp_path / "other.gguf"
    weights.write_bytes(b"other model weights")
    model_profile = _write_model_profile(tmp_path / "other.json", weights)
    provider = FakeProvider(FakeRunner())
    server = FakeServer()
    run_root = tmp_path / "out"

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
                "--run-root",
                str(run_root),
            ]
        )

    assert exit_code == 0
    lines = capsys.readouterr().out.strip().splitlines()
    assert len(lines) == 1
    record_path = Path(cast("str", json.loads(lines[0])))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    assert stored["model"] == "satyrn-local/other-model"


def test_cli_check_inference_loads_and_stops_the_selected_model(
    tmp_path: Path,
    host_profile: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "other.gguf"
    weights.write_bytes(b"other model weights")
    model_profile = _write_model_profile(tmp_path / "other.json", weights)
    provider = FakeProvider(FakeRunner())
    server = FakeServer()

    with (
        patch(
            "satyrn_evals.sandbox.inference_check.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.sandbox.inference_check.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ) as start,
    ):
        exit_code = main(
            [
                "check-inference",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    assert json.loads(capsys.readouterr().out.strip()) == {
        "model": "other-model",
        "passed": True,
    }
    assert provider.preflight_calls == 1
    request = provider.profile_writes[0]
    assert request.phase == "inference"
    assert request.hardware is True
    assert request.model_path == weights
    assert server.closed == 1
    start.assert_awaited_once()


def test_cli_check_inference_reports_a_model_load_fault(
    tmp_path: Path,
    host_profile: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    weights = tmp_path / "other.gguf"
    weights.write_bytes(b"other model weights")
    model_profile = _write_model_profile(tmp_path / "other.json", weights)
    provider = FakeProvider(FakeRunner())

    with (
        patch(
            "satyrn_evals.sandbox.inference_check.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.sandbox.inference_check.LocalModelServer.start",
            new=AsyncMock(
                side_effect=RuntimeError(
                    "inference server exited before it was ready: "
                    "exit 1; runtime log: unsupported gguf"
                )
            ),
        ),
    ):
        exit_code = main(
            [
                "check-inference",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    captured = capsys.readouterr()
    assert captured.out == ""
    assert "unsupported gguf" in captured.err


def test_cli_check_inference_rejects_a_bad_model_profile_before_provider(
    tmp_path: Path,
    host_profile: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    missing = tmp_path / "absent-model.json"

    with patch("satyrn_evals.sandbox.inference_check.create_provider") as factory:
        exit_code = main(
            [
                "check-inference",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(missing),
            ]
        )

    assert exit_code == 1
    assert "absent-model.json" in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_requires_a_model_profile(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The run command has no legacy host-profile fallback for the model."""
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)

    with pytest.raises(SystemExit) as exited:
        main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
            ]
        )

    assert exited.value.code != 0
    error = capsys.readouterr().err
    assert "--model-profile" in error


def test_cli_run_names_a_bad_model_profile_before_a_trial(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """An unusable model profile must stop the command before provider work."""
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    make_host_executables(host_profile)
    missing = tmp_path / "absent-model.json"

    with patch("satyrn_evals.cli.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(missing),
            ]
        )

    assert exit_code == 1
    assert "absent-model.json" in capsys.readouterr().err
    factory.assert_not_called()


def _satyrn_agent_host(host_profile: Path, root: Path, version: str) -> Path:
    """Add the satyrn-agent toolchain to a host profile and write its stub."""
    root.mkdir(parents=True, exist_ok=True)
    raw = cast("dict[str, object]", json.loads(host_profile.read_text()))
    toolchains = cast("dict[str, list[str]]", raw["toolchain_paths"])
    toolchains["satyrn-agent"] = [str(root / "satyrn-agent")]
    host_profile.write_text(json.dumps(raw) + "\n")
    make_host_executables(host_profile)
    (root / "satyrn-agent").write_text(
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then printf "%s\\n" "{version}"; exit 0; fi\n'
        "exit 0\n"
    )
    return host_profile


class SatyrnAgentRunner(FakeRunner):
    """Write one session event log when the satyrn-agent command runs."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        if "--non-interactive" in request.argv:
            events = (
                Path(request.env["DS4PY_HOME"])
                / "sessions"
                / "session-one"
                / "events.jsonl"
            )
            events.parent.mkdir(parents=True, exist_ok=True)
            events.write_text(
                json.dumps({"kind": "run_start", "payload": {}}) + "\n",
                encoding="utf-8",
            )
        return result


def test_cli_run_selects_the_satyrn_agent_agent(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """The --agent value reaches the trial that the command starts."""
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--arm",
                "A1 v2",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    assert runner.requests
    request = runner.requests[0]
    assert request.argv[:3] == (
        str(tmp_path / "host" / "satyrn-agent"),
        "--non-interactive",
        "--prompt",
    )
    assert request.env["DS4PY_HOME"].endswith("/pi/satyrn-agent")
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    agent = cast("dict[str, object]", stored["agent"])
    assert agent["name"] == "satyrn-agent"
    assert agent["version"] == SATYRN_AGENT_VERSION
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["arm"] == "A1 v2"
    assert configuration["command_sha256"] is not None
    assert configuration["effective_sha256"] is not None


def test_cli_run_selects_the_satyrn_agent_pax_frontend(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent-pax",
                "--arm",
                "E-04 Pax",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert request.argv[:5] == (
        str(tmp_path / "host" / "satyrn-agent"),
        "--ui",
        "pax",
        "--non-interactive",
        "--prompt",
    )
    assert request.env["DS4_PAX_HOME"].endswith("/pi/pax")
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    agent = cast("dict[str, object]", stored["agent"])
    assert agent["name"] == "satyrn-agent-pax"
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["arm"] == "E-04 Pax"


def test_cli_run_selects_the_only_linux_nvidia_device(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with (
        patch("satyrn_evals.cli.platform.system", return_value="Linux"),
        patch("satyrn_evals.cli.available_nvidia_devices", return_value=(5,)),
        patch("satyrn_evals.runtime.engine.create_provider", return_value=provider),
    ):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    sandbox = cast("dict[str, object]", stored["sandbox"])
    assert sandbox["gpu_device"] == "/dev/nvidia5"


def test_cli_run_fails_before_provider_when_multiple_linux_gpus_have_no_tty(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with (
        patch("satyrn_evals.cli.platform.system", return_value="Linux"),
        patch("satyrn_evals.cli.available_nvidia_devices", return_value=(0, 1)),
        patch("satyrn_evals.runtime.engine.create_provider") as factory,
    ):
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "Multiple NVIDIA GPU device nodes" in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_passes_the_explicit_satyrn_agent_tool_allowlist(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--tool-allowlist",
                "read_file,write_file,edit_file,run_command",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert request.argv[request.argv.index("--tool-allowlist") + 1] == (
        "read_file,write_file,edit_file,run_command"
    )
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["command_sha256"] is not None


def test_cli_run_passes_validation_task_overrides(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--prompt-limit",
                "1",
                "--request-limit",
                "40",
                "--timeout-seconds",
                "300",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert request.timeout_seconds == 300
    assert request.argv[request.argv.index("--request-limit") + 1] == "40"
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    configuration = cast("dict[str, object]", stored["configuration"])
    runtime = cast("dict[str, object]", configuration["runtime"])
    assert runtime["prompt_limit"] == 1
    assert runtime["request_limit"] == 40
    assert runtime["timeout_seconds"] == 300


def test_cli_run_rejects_a_request_limit_for_pi(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--request-limit",
                "40",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "only with --agent satyrn-agent" in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_rejects_a_tool_allowlist_for_pi(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--tool-allowlist",
                "read_file",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "only with --agent satyrn-agent" in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_passes_the_explicit_satyrn_agent_compaction_window(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--compaction-keep-recent-tokens",
                "8000",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert request.argv[request.argv.index("--compaction-keep-recent-tokens") + 1] == (
        "8000"
    )
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["command_sha256"] is not None


def test_cli_run_applies_a_model_profile_to_satyrn_agent(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--apply-model-profile",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert "--record-model-profile" in request.argv
    assert request.argv[request.argv.index("--tokens") + 1] == "8192"
    assert request.argv[request.argv.index("--seed") + 1] == "9"
    assert request.argv[request.argv.index("--temp") + 1] == "0.7"
    assert request.argv[request.argv.index("--top-k") + 1] == "0"
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["command_sha256"] is not None


def test_cli_run_rejects_model_profile_application_for_pi(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--apply-model-profile",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "only with --agent satyrn-agent" in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_rejects_a_compaction_window_for_pi(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--compaction-keep-recent-tokens",
                "8000",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "only with --agent satyrn-agent" in capsys.readouterr().err
    factory.assert_not_called()


@pytest.mark.parametrize(
    ("value", "message"),
    [("0", "positive integer"), ("65536", "smaller than the model context")],
)
def test_cli_run_rejects_an_invalid_compaction_window(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    value: str,
    message: str,
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--compaction-keep-recent-tokens",
                value,
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert message in capsys.readouterr().err
    factory.assert_not_called()


def test_cli_run_fails_a_satyrn_agent_trial_with_no_event_log(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A successful agent command with no session log is an agent-stage fault."""
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = FakeRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    error = cast("dict[str, object]", stored["error"])
    assert error["stage"] == "agent"
    assert "event log" in cast("str", error["message"])


def test_cli_run_stops_the_preflight_on_another_satyrn_agent_version(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    """A host executable of another version stops before the agent command."""
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", "9.9.9")
    runner = FakeRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert runner.requests == []
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    error = cast("dict[str, object]", stored["error"])
    assert error["stage"] == "preflight"
    message = cast("str", error["message"])
    assert "9.9.9" in message
    assert SATYRN_AGENT_VERSION in message


def test_cli_run_passes_explicit_satyrn_agent_completion_followups(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )
    host = _satyrn_agent_host(host_profile, tmp_path / "host", SATYRN_AGENT_VERSION)
    runner = SatyrnAgentRunner()
    provider = FakeProvider(runner)

    with patch("satyrn_evals.runtime.engine.create_provider", return_value=provider):
        exit_code = main(
            [
                "run",
                "--case",
                temporary_case.entry.id,
                "--provider",
                "nono",
                "--agent",
                "satyrn-agent",
                "--completion-followups",
                "--host-profile",
                str(host),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 0
    request = runner.requests[0]
    assert "--completion-followups" in request.argv
    record_path = Path(cast("str", json.loads(capsys.readouterr().out)))
    stored = cast("dict[str, object]", json.loads(record_path.read_text()))
    configuration = cast("dict[str, object]", stored["configuration"])
    assert configuration["command_sha256"] is not None


def test_cli_run_rejects_completion_followups_for_pi(
    tmp_path: Path,
    host_profile: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_profile = _write_model_profile(
        tmp_path / "model.json", tmp_path / "model.gguf"
    )

    with patch("satyrn_evals.runtime.engine.create_provider") as factory:
        exit_code = main(
            [
                "run",
                "--case",
                CASE_ID,
                "--provider",
                "nono",
                "--completion-followups",
                "--host-profile",
                str(host_profile),
                "--model-profile",
                str(model_profile),
            ]
        )

    assert exit_code == 1
    assert "only with --agent satyrn-agent" in capsys.readouterr().err
    factory.assert_not_called()
