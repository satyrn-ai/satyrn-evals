"""Shared values and test doubles for the attempt lifecycle tests."""

from __future__ import annotations

import hashlib
import json
import tempfile
import unittest
from dataclasses import replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal, Self, override
from unittest.mock import AsyncMock, patch

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import CheckId, content_hash
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import Attempt, GradeBlock, prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.runtime.record import (
    CheckOutcome,
    CleanupBlock,
    ErrorBlock,
    HardwareBlock,
    PreflightBlock,
    SandboxMetadata,
)
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.sandbox.agent import PI_AGENT, AgentSpec, agent_for_model
from satyrn_evals.sandbox.model_profile import ModelProfile
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings

CASE_CHECK: CheckId = "grader_tests/test_home.py::test_home_has_html5_doctype"
DOCTYPE_CHECK: str = CASE_CHECK
FIXTURE_WEIGHTS: bytes = b"model"


def fixture_model_profile(
    root: Path, *, sha256: str | None = None, weights: bytes | None = None
) -> ModelProfile:
    """Return one model profile whose weights live below a temporary root.

    Without `weights`, the profile names the fixture weights file that a test
    wrote, or writes the fixture weights when it does not exist yet. The same
    root serves one host profile and its model profile.
    """
    root.mkdir(parents=True, exist_ok=True)
    weights_path = root / "model.gguf"
    if weights is not None:
        weights_path.write_bytes(weights)
    elif not weights_path.exists():
        weights_path.write_bytes(FIXTURE_WEIGHTS)
    content = weights_path.read_bytes()
    digest = hashlib.sha256(content).hexdigest() if sha256 is None else sha256
    settings = replace(model_settings(), sha256=digest)
    source_path = root / "model-profile.json"
    source_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model": {
                    "id": settings.id,
                    "path": str(weights_path),
                    "sha256": digest,
                },
            }
        )
        + "\n"
    )
    return ModelProfile(
        settings=settings,
        path=weights_path,
        source_path=source_path,
        profile_sha256=hashlib.sha256(source_path.read_bytes()).hexdigest(),
    )


EMPTY_GRADE: GradeBlock = GradeBlock(checks={}, all_passed=False)


def sandbox_block() -> SandboxMetadata:
    """Return one complete -- qualified sandbox block for a record."""
    return SandboxMetadata(
        provider="nono",
        package_revision="0.16.0+satyrn.1",
        inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        agent_profile_sha256="a" * 64,
        verifier_profile_sha256="b" * 64,
        inference_profile_sha256="d" * 64,
        host_profile_sha256="c" * 64,
        model_profile_sha256="e" * 64,
        platform="Linux",
        architecture="x86_64",
        hardware=HardwareBlock(
            requested=True, qualified=True, offload_evidence="CUDA test evidence"
        ),
        preflight=PreflightBlock(qualified=True, capabilities=("loopback-only",)),
        cleanup=CleanupBlock(complete=True, error=None),
    )


def grade_with(check: CheckId = CASE_CHECK, exit_code: int = 0) -> GradeBlock:
    """Return one grade block with one check outcome."""
    if exit_code == 0:
        outcome = CheckOutcome(status="passed", exit_code=0)
    else:
        outcome = CheckOutcome(status="failed", exit_code=exit_code)
    return GradeBlock(
        checks={check: outcome},
        all_passed=exit_code == 0,
    )


def make_attempt(
    case: LoadedCase,
    root: Path,
    *,
    run_id: str = "pydantic-evals-test",
    agent: AgentSpec = PI_AGENT,
    grade: GradeBlock | None = None,
    agent_exit_code: int | None = 0,
    error: ErrorBlock | None = None,
    sandbox_metadata: SandboxMetadata | None = None,
) -> Attempt:
    """Return one attempt with its directories, for a record or status test."""
    temporary_agent = agent
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=root / "host.json",
        run_root=root / "run",
        model_profile=fixture_model_profile(root),
    )
    workspace = config.run_root / "workspaces" / run_id
    artifacts = config.run_root / "runs" / run_id
    workspace.mkdir(parents=True)
    artifacts.mkdir(parents=True)
    return Attempt(
        engine="pydantic-evals",
        config=config,
        case=case,
        run_id=run_id,
        workspace=workspace,
        artifacts=artifacts,
        pristine={},
        started_at=datetime.now(UTC),
        finished_at=datetime.now(UTC),
        agent_exit_code=agent_exit_code,
        grade=grade,
        sandbox_metadata=sandbox_metadata,
        error=error,
        agent=agent_for_model(config.model_profile.settings, agent=temporary_agent),
    )


def _refresh_manifest(temporary_case: TemporaryCase) -> None:
    """Approve the edited case by updating its manifest content hash."""
    manifest_path = temporary_case.root / "cases" / "manifest.json"
    raw = read_json(manifest_path)
    assert isinstance(raw, dict)
    entries = raw["cases"]
    assert isinstance(entries, list)
    entry = entries[0]
    assert isinstance(entry, dict)
    entry["sha256"] = content_hash(temporary_case.case_dir)
    manifest_path.write_text(json.dumps(raw, indent=2) + "\n")


def _edited_case(temporary_case: TemporaryCase, old: str, new: str) -> LoadedCase:
    case_file = temporary_case.case_dir / "case.yaml"
    authored = case_file.read_text()
    assert old in authored
    case_file.write_text(authored.replace(old, new, 1))
    _refresh_manifest(temporary_case)
    registry = Registry.load(temporary_case.root)
    return load_case(registry.entry(temporary_case.entry.id), temporary_case.root)


def case_with_network(temporary_case: TemporaryCase, network: str) -> LoadedCase:
    """Return the temporary case with another declared network policy."""
    return _edited_case(temporary_case, "network: loopback-only", f"network: {network}")


def case_with_toolchains(
    temporary_case: TemporaryCase, toolchains: tuple[str, ...]
) -> LoadedCase:
    """Return the temporary case with another toolchain declaration."""
    return _edited_case(
        temporary_case,
        "toolchains: [pi, python, llama.cpp]",
        f"toolchains: [{', '.join(toolchains)}]",
    )


def _pi_stub(version: str) -> str:
    """Return the fake Pi executable that reports one version."""
    return (
        "#!/bin/sh\n"
        f'if [ "$1" = "--version" ]; then printf "%s\\n" "{version}"; exit 0; fi\n'
        "exit 0\n"
    )


def write_sandbox_host(
    root: Path,
    *,
    with_uv: bool = True,
    pi_version: str = PI_AGENT.version,
    uv_failure: str | None = None,
) -> Path:
    """Write one host profile and its executable stubs for a sandbox test."""
    executables: dict[str, Path] = {}
    for name in ("pi", "satyrn-agent", "python", "llama-server", "sh"):
        executable = root / name
        if name == "pi":
            executable.write_text(_pi_stub(pi_version))
        elif name == "satyrn-agent":
            executable.write_text(
                "#!/bin/sh\n"
                'if [ "$1" = "--version" ]; then printf "%s\\n" "0.1.0"; exit 0; fi\n'
                "exit 0\n"
            )
        else:
            executable.write_text("#!/bin/sh\nexit 0\n")
        executable.chmod(0o755)
        executables[name] = executable
    recorded_environment = root / "uv-environment.txt"
    recorded_arguments = root / "uv-arguments.txt"
    uv = root / "uv"
    if with_uv:
        if uv_failure is None:
            uv.write_text(
                "#!/bin/sh\n"
                f"printf '%s\\n' \"$UV_PROJECT_ENVIRONMENT\" > '{recorded_environment}'\n"
                f"printf '%s\\n' \"$@\" > '{recorded_arguments}'\n"
                "mkdir -p .venv\n"
            )
        else:
            uv.write_text(f'#!/bin/sh\nprintf "%s\\n" "{uv_failure}" >&2\nexit 1\n')
        uv.chmod(0o755)
    else:
        uv = root / "absent" / "uv"
    executables["uv"] = uv
    host_path = root / "host.json"
    host_path.write_text(
        json.dumps(
            {
                "schema_version": 3,
                "providers": {"nono": {"package_revision": "0.16.0+satyrn.1"}},
                "inference_executable": str(executables["llama-server"]),
                "inference_package_revision": (
                    "b9190+b64739ea393b3c9d07cc9907e0a611f707838051"
                ),
                "toolchain_paths": {
                    "pi": [str(executables["pi"])],
                    "satyrn-agent": [str(executables["satyrn-agent"])],
                    "python": [
                        str(executables["python"]),
                        str(executables["uv"]),
                    ],
                    "llama.cpp": [str(executables["llama-server"])],
                    "shell": [str(executables["sh"])],
                },
            }
        )
    )
    return host_path


class SandboxTestCase(unittest.IsolatedAsyncioTestCase):
    """Share the temporary case, host, and sandbox builders of the tests."""

    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.root = Path(self.temporary.name)
        self.host_path = self._write_host()
        self.temporary_case = write_case(self.root / "repo")
        self.case = self._load(self.temporary_case)
        self.runner = FakeRunner()
        self.provider = FakeProvider(self.runner)
        self.server = FakeServer()
        self.inference_start = patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=self.server),
        ).start()
        self.attempt = self.make_attempt(self.case)
        self.sandbox = AttemptSandbox(self.attempt, self.provider)

    @override
    def tearDown(self) -> None:
        patch.stopall()
        self.temporary.cleanup()

    def _write_host(
        self,
        *,
        with_uv: bool = True,
        pi_version: str = PI_AGENT.version,
        uv_failure: str | None = None,
    ) -> Path:
        return write_sandbox_host(
            self.root,
            with_uv=with_uv,
            pi_version=pi_version,
            uv_failure=uv_failure,
        )

    def _load(self, temporary_case: TemporaryCase) -> LoadedCase:
        registry = Registry.load(temporary_case.root)
        return load_case(registry.entry(temporary_case.entry.id), temporary_case.root)

    def make_attempt(self, case: LoadedCase) -> Attempt:
        config = EngineConfig(
            sandbox_provider="nono",
            host_profile_path=self.host_path,
            run_root=self.root / "run",
            model_profile=fixture_model_profile(self.root),
        )
        return prepare_attempt("pydantic-evals", config, case)


def make_host_executables(
    profile_path: Path, *, pi_version: str = PI_AGENT.version
) -> None:
    """Create one executable at each toolchain path of a host profile.

    The Pi executable answers `--version` with the frozen agent version, so
    the preflight probe sees the version that the public record names.
    """
    raw = read_json(profile_path)
    assert isinstance(raw, dict)
    toolchains = raw["toolchain_paths"]
    assert isinstance(toolchains, dict)
    for name, values in toolchains.items():
        assert isinstance(values, list)
        for value in values:
            assert isinstance(value, str)
            executable = Path(value)
            if name == "pi":
                executable.write_text(_pi_stub(pi_version))
            else:
                executable.write_text("#!/bin/sh\nexit 0\n")
            executable.chmod(0o755)


def object_value(value: JsonValue) -> dict[str, JsonValue]:
    """Narrow one JSON value to an object, so a test can read a member."""
    assert isinstance(value, dict)
    return value


def stored_record(attempt: Attempt) -> dict[str, JsonValue]:
    """Read the stored record and narrow it to one JSON object."""
    return object_value(read_json(attempt.artifacts / "result.json"))


class OneShotRunner:
    """Base for fakes that answer run() and never keep a command running."""

    def __init__(self) -> None:
        self.requests: list[CommandRequest] = []

    async def start(self, request: CommandRequest) -> Self:
        return self

    def exited(self) -> bool:
        return False

    async def wait(self) -> CommandResult:
        raise NotImplementedError

    async def stop(self) -> None:
        return


class FakeRunner(OneShotRunner):
    """Run commands without a sandbox, and fail a selected phase on demand."""

    def __init__(self) -> None:
        super().__init__()
        self.events: list[str] = []
        self.fail_phase: Literal["agent", "verifier"] | None = None
        self.proxy_error: bool = False
        self.proxy_empty_error: bool = False
        self.sandbox_empty_error: bool = False
        self.agent_cleanup_error: str | None = None
        self.application_cleanup_error: str | None = None
        self.application_error_stage: Literal["proxy", "sandbox", "worker"] | None = (
            None
        )
        self.exit_code: int = 0

    @override
    async def start(self, request: CommandRequest) -> Self:
        self.requests.append(request)
        self.events.append("application")
        return self

    @override
    async def wait(self) -> CommandResult:
        """Return the result that the provider records for the application.

        A provider records a cleanup fault instead of raising it, and `wait()`
        collects that fault and a worker fault into the one result.
        """
        return CommandResult(
            0,
            "start",
            "stop",
            self.application_cleanup_error,
            error_stage=self.application_error_stage,
        )

    @override
    async def stop(self) -> None:
        self.events.append("stop")

    async def run(self, request: CommandRequest) -> CommandResult:
        self.requests.append(request)
        phase: Literal["agent", "verifier"] = (
            "verifier" if "pytest" in request.argv else "agent"
        )
        self.events.append(phase)
        if self.fail_phase == phase:
            raise RuntimeError(f"{phase} failed")
        if self.proxy_error and phase == "agent":
            return CommandResult(
                125, "start", "stop", "proxy: startup failed", error_stage="proxy"
            )
        if self.proxy_empty_error and phase == "agent":
            return CommandResult(125, "start", "stop", None, error_stage="proxy")
        if self.sandbox_empty_error and phase == "agent":
            return CommandResult(125, "start", "stop", None, error_stage="sandbox")
        if self.agent_cleanup_error is not None and phase == "agent":
            return CommandResult(
                self.exit_code, "start", "stop", self.agent_cleanup_error
            )
        return CommandResult(self.exit_code, "start", "stop", None)


class FakeProvider:
    """Supply provider values and one fake runner to the attempt sandbox."""

    def __init__(self, runner: FakeRunner) -> None:
        self.runner = runner
        self.preflight_error: str | None = None
        self.preflight_calls: int = 0
        self.preflight_roots: list[Path] = []
        self.profile_writes: list[ProfileRequest] = []

    def preflight(self, trial_root: Path) -> PreflightResult:
        self.preflight_roots.append(trial_root)
        self.preflight_calls += 1
        if self.preflight_error is not None:
            raise RuntimeError(self.preflight_error)
        return PreflightResult("1", "selected+commit", ("qualified",))

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        self.profile_writes.append(request)
        content = (
            json.dumps(
                {"phase": request.phase, "hardware": request.hardware},
                sort_keys=True,
            )
            + "\n"
        )
        destination.write_text(content)
        return hashlib.sha256(destination.read_bytes()).hexdigest()

    def create_runner(self) -> FakeRunner:
        return self.runner

    def package_revision(self) -> str:
        return "selected+commit"


class FakeServer:
    """Stand in for one local inference server."""

    def __init__(self) -> None:
        self.offload_evidence = "CUDA offload"
        self.endpoint = "http://127.0.0.1:9931/v1"
        self.closed: int = 0
        self.close_error: RuntimeError | None = None

    async def close(self) -> None:
        self.closed += 1
        if self.close_error is not None:
            raise self.close_error
