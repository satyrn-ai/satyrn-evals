"""Prove the agent, grade, and close stages on the real attempt path."""

from __future__ import annotations

import asyncio
from pathlib import Path
from unittest.mock import AsyncMock, patch

import pytest

from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.runtime.attempt import (
    close_attempt,
    error_block_for,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.sandbox.agent import PI_AGENT
from tests.cases.conftest import TemporaryCase
from tests.runtime.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    case_with_model,
    make_host_executables,
    stored_record,
)
from tests.runtime.schema_helpers import validate_record


def test_the_fake_pi_agent_runs_the_real_command_path(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))
        asyncio.run(grade_attempt_async(attempt, provider))
        asyncio.run(close_attempt(attempt))

    agent_request = runner.requests[0]
    assert agent_request.cwd == attempt.workspace
    assert agent_request.argv[0] == str(tmp_path / "pi")
    assert agent_request.argv[-1] == loaded_case.instruction
    assert "--no-session" in agent_request.argv
    assert agent_request.timeout_seconds == PI_AGENT.timeout_seconds
    assert agent_request.stdout_path == attempt.artifacts / "agent.trace.jsonl"
    assert attempt.agent_exit_code == 0
    assert attempt.grade is not None
    assert set(attempt.grade.checks) == set(loaded_case.expected_checks)
    assert attempt.grade.all_passed is True
    assert attempt.grade.checks[loaded_case.expected_checks[0]].exit_code == 0
    assert attempt.sandbox_metadata is not None
    assert attempt.sandbox_metadata.cleanup.complete is True
    assert server.closed == 1

    record = write_public_record(attempt)
    stored = stored_record(attempt)

    assert record.status == "passed"
    assert record.mechanical_status == "valid"
    assert record.agent_exit_code == 0
    validate_record(stored)


def test_the_case_model_drives_the_pi_command_metadata_and_record(
    temporary_case: TemporaryCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    case = case_with_model(temporary_case, "satyrn-local/other-model")
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
    )
    attempt = prepare_attempt("pydantic-evals", config, case)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))
        asyncio.run(grade_attempt_async(attempt, provider))
        asyncio.run(close_attempt(attempt))

    agent_request = runner.requests[0]
    model_index = agent_request.argv.index("--model")
    assert agent_request.argv[model_index + 1] == "satyrn-local/other-model"
    assert attempt.agent.model == "satyrn-local/other-model"

    record = write_public_record(attempt)

    assert record.model == "satyrn-local/other-model"
    assert record.agent.model == "satyrn-local/other-model"
    validate_record(stored_record(attempt))


def test_a_proxy_failure_keeps_its_stage_and_message_after_cleanup_fails(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    runner.proxy_error = True
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = RuntimeError("inference close failed")

    with patch(
        "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        with pytest.raises(AttemptStageError) as caught:
            asyncio.run(run_agent_async(attempt, provider))

    assert caught.value.stage == "proxy"
    attempt.error = error_block_for(caught.value)
    asyncio.run(close_attempt(attempt))

    assert attempt.error is not None
    assert attempt.error.stage == "hardware"
    assert attempt.error.message == "proxy: startup failed"
    assert attempt.sandbox_metadata is not None
    assert attempt.sandbox_metadata.cleanup.complete is False
    assert attempt.sandbox_metadata.cleanup.error == "inference close failed"

    record = write_public_record(attempt)
    assert record.status == "sandbox_failed"
    assert record.error == attempt.error


def test_an_agent_failure_keeps_its_status_after_cleanup_fails(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    runner.fail_phase = "agent"
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = RuntimeError("inference close failed")

    with patch(
        "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        with pytest.raises(AttemptStageError) as caught:
            asyncio.run(run_agent_async(attempt, provider))

    assert caught.value.stage == "agent"
    attempt.error = error_block_for(caught.value)
    asyncio.run(close_attempt(attempt))

    assert attempt.sandbox_metadata is not None
    assert attempt.sandbox_metadata.cleanup.complete is False
    assert attempt.sandbox_metadata.cleanup.error == "inference close failed"

    record = write_public_record(attempt)
    assert record.status == "agent_failed"
    assert attempt.error is not None
    assert attempt.error.stage == "agent"
    assert attempt.error.message == "agent failed"
    assert record.error == attempt.error
