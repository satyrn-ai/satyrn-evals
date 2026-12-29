"""Prove timeout, cleanup, and model-outcome causes in the public record."""

from __future__ import annotations

import asyncio
import json
import os
import sys
from pathlib import Path
from typing import override
from unittest.mock import AsyncMock, patch

from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.nono.process import NonoProcessRunner
from satyrn_evals.runtime.attempt import (
    close_attempt,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.sandbox.agent import PI_AGENT
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    fixture_model_profile,
    make_host_executables,
    stored_record,
)
from tests.nono_process_helpers import FakeCgroup, FakeWorkerProcess
from tests.schema_helpers import validate_record

PARSER_STDERR: str = (
    "ds4: Metal device Apple M5 Max\n"
    "satyrn-agent: model response ended with parser_error\n"
)
REQUEST_LIMIT_STDERR: str = (
    "ds4: Metal device Apple M5 Max\n"
    "satyrn-agent: The next request would exceed the request_limit of 200. "
    "Consider raising the limit.\n"
)


class ScriptedAgentRunner(FakeRunner):
    """Return one scripted agent result and simple grader results."""

    def __init__(
        self,
        agent_result: CommandResult,
        *,
        stderr_text: str = "",
        check_exit_code: int = 0,
    ) -> None:
        super().__init__()
        self.agent_result = agent_result
        self.stderr_text = stderr_text
        self.check_exit_code = check_exit_code

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        self.requests.append(request)
        if "pytest" in request.argv:
            self.events.append("verifier")
            return CommandResult(self.check_exit_code, "start", "stop", None)
        self.events.append("agent")
        request.stderr_path.write_text(self.stderr_text)
        return self.agent_result


def _real_timeout_result(
    root: Path, *, finish_on_kill: bool, cgroup_error: str | None = None
) -> CommandResult:
    """Produce a real Nono command result for an agent deadline timeout."""
    root.mkdir(parents=True, exist_ok=True)
    profile = root / "profile.json"
    profile.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "phase": "agent",
                "scratch_root": str(root),
                "enforcement_mode": "seccomp",
                "filesystem": [],
                "network": {"mode": "block_network"},
            }
        )
    )
    fake = FakeWorkerProcess(hang=True)
    cgroup = FakeCgroup(fake, cgroup_error, finish_on_kill=finish_on_kill)
    fake_pidfd = 424200
    real_close = os.close

    async def create_worker(*arguments: object, **_kwargs: object) -> FakeWorkerProcess:
        fake.request_path = Path(str(arguments[3]))
        return fake

    def close_fd(fd: int) -> None:
        if fd != fake_pidfd:
            real_close(fd)

    request = CommandRequest(
        argv=(sys.executable, "-c", "sleep 30"),
        cwd=root,
        env={},
        profile_path=profile,
        stdout_path=root / "stdout.log",
        stderr_path=root / "stderr.log",
        timeout_seconds=0.05,
    )
    with (
        patch("satyrn_evals.nono.process.platform.system", return_value="Linux"),
        patch(
            "satyrn_evals.nono.process.asyncio.create_subprocess_exec",
            side_effect=create_worker,
        ),
        patch(
            "satyrn_evals.nono.process.CommandCgroup.create",
            return_value=cgroup,
        ),
        patch("satyrn_evals.nono.process._open_worker_pidfd", return_value=fake_pidfd),
        patch(
            "satyrn_evals.nono.process.signal.pidfd_send_signal",
            create=True,
        ),
        patch("satyrn_evals.nono.process.os.close", side_effect=close_fd),
        patch("satyrn_evals.nono.process.WORKER_EXIT_TIMEOUT_SECONDS", 0.02),
    ):
        return asyncio.run(NonoProcessRunner().run(request))


def _run_trial(
    case: LoadedCase,
    host_profile: Path,
    root: Path,
    runner: FakeRunner,
    *,
    close_error: RuntimeError | None = None,
) -> tuple[PublicRecord, dict[str, JsonValue]]:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=root / "run",
        model_profile=fixture_model_profile(root),
    )
    attempt = prepare_attempt("pydantic-evals", config, case)
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = close_error

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))
        asyncio.run(grade_attempt_async(attempt, provider))
        asyncio.run(close_attempt(attempt))

    record = write_public_record(attempt)
    stored = stored_record(attempt)
    validate_record(stored)
    return record, stored


def test_deadline_timeout_with_slow_worker_exit_and_cleanup_fault_maps_to_stopped(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    real_result = _real_timeout_result(
        tmp_path / "nono",
        finish_on_kill=False,
        cgroup_error="Cannot remove the command cgroup: Device or resource busy",
    )
    assert real_result.timed_out
    assert real_result.cleanup_error is not None
    runner = ScriptedAgentRunner(real_result)

    record, stored = _run_trial(
        loaded_case,
        host_profile,
        tmp_path,
        runner,
        close_error=RuntimeError("inference close failed"),
    )

    assert record.status == "stopped"
    assert record.outcome_reason == "timeout"
    assert record.mechanical_status == "invalid"
    assert record.error is not None
    assert record.error.stage == "stopped"
    assert "timed out" in record.error.message
    assert str(PI_AGENT.timeout_seconds) in record.error.message
    assert "Device or resource busy" in record.error.message
    assert stored["outcome_reason"] == "timeout"


def test_deadline_timeout_without_cleanup_fault_maps_to_stopped_with_error(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    real_result = _real_timeout_result(tmp_path / "nono", finish_on_kill=True)
    assert real_result.exit_code == 124
    assert real_result.timed_out
    runner = ScriptedAgentRunner(real_result)

    record, _ = _run_trial(loaded_case, host_profile, tmp_path, runner)

    assert record.status == "stopped"
    assert record.outcome_reason == "timeout"
    assert record.mechanical_status == "invalid"
    assert record.error is not None
    assert record.error.stage == "stopped"
    assert "timed out" in record.error.message


def test_parser_error_exit_is_a_valid_model_outcome(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    agent_result = CommandResult(1, "start", "stop", None)
    runner = ScriptedAgentRunner(
        agent_result, stderr_text=PARSER_STDERR, check_exit_code=1
    )

    record, stored = _run_trial(loaded_case, host_profile, tmp_path, runner)

    assert record.status == "agent_failed"
    assert record.mechanical_status == "valid"
    assert record.outcome_reason == "parser_error"
    assert record.check_status == "failed"
    assert record.error is not None
    assert record.error.stage == "agent"
    assert "parser_error" in record.error.message
    assert stored["outcome_reason"] == "parser_error"


def test_request_limit_exit_is_a_valid_model_outcome(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    agent_result = CommandResult(1, "start", "stop", None)
    runner = ScriptedAgentRunner(agent_result, stderr_text=REQUEST_LIMIT_STDERR)

    record, stored = _run_trial(loaded_case, host_profile, tmp_path, runner)

    assert record.status == "agent_failed"
    assert record.mechanical_status == "valid"
    assert record.outcome_reason == "request_limit"
    assert record.error is not None
    assert record.error.stage == "agent"
    assert "request_limit" in record.error.message
    assert stored["outcome_reason"] == "request_limit"


def test_an_ordinary_nonzero_agent_exit_stays_mechanically_invalid(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    agent_result = CommandResult(1, "start", "stop", None)
    runner = ScriptedAgentRunner(agent_result, stderr_text="Traceback: boom\n")

    record, _ = _run_trial(loaded_case, host_profile, tmp_path, runner)

    assert record.status == "agent_failed"
    assert record.mechanical_status == "invalid"
    assert record.outcome_reason is None


def test_a_non_timeout_cleanup_fault_writes_a_cleanup_error_block(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    agent_result = CommandResult(
        125,
        "start",
        "stop",
        "Cannot remove the command cgroup: Device or resource busy",
    )
    runner = ScriptedAgentRunner(agent_result)

    record, _ = _run_trial(loaded_case, host_profile, tmp_path, runner)

    assert record.status == "sandbox_failed"
    assert record.mechanical_status == "invalid"
    assert record.outcome_reason is None
    assert record.error is not None
    assert record.error.stage == "cleanup"
    assert "Device or resource busy" in record.error.message
