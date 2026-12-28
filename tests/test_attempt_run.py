"""Prove the agent, grade, and close stages on the real attempt path."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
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
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    fixture_model_profile,
    make_host_executables,
    object_value,
    stored_record,
)
from tests.schema_helpers import validate_record


def test_the_fake_pi_agent_runs_the_real_command_path(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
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


def test_the_selected_model_drives_the_pi_command_metadata_and_record(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    base = fixture_model_profile(tmp_path)
    profile_path = base.source_path
    profile_path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model": {
                    "id": "other-model",
                    "path": str(base.path),
                    "sha256": base.settings.sha256,
                },
            }
        )
        + "\n"
    )
    selected = replace(
        base,
        settings=replace(base.settings, id="other-model"),
        profile_sha256=hashlib.sha256(profile_path.read_bytes()).hexdigest(),
    )
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=selected,
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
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
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    runner.proxy_error = True
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = RuntimeError("inference close failed")

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        with pytest.raises(AttemptStageError) as caught:
            asyncio.run(run_agent_async(attempt, provider))

    assert caught.value.stage == "proxy"
    attempt.error = error_block_for(caught.value)
    asyncio.run(close_attempt(attempt))

    assert attempt.error is not None
    assert attempt.error.stage == "proxy"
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
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    runner.fail_phase = "agent"
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = RuntimeError("inference close failed")

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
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


def test_a_pi_binary_that_reports_another_version_stops_at_preflight(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    """The record names one Pi version, so the host must run that version.

    The fake Pi answers `--version` with another release. Preflight refuses
    the trial before inference starts and no agent command runs, so the
    authoritative record cannot name a Pi version that did not run.
    """
    make_host_executables(host_profile, pi_version="1.6.1")
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    inference = AsyncMock(return_value=FakeServer())

    with patch("satyrn_evals.runtime.sandbox.LocalModelServer.start", new=inference):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        with pytest.raises(AttemptStageError) as caught:
            asyncio.run(run_agent_async(attempt, provider))

    assert caught.value.stage == "preflight"
    assert "1.6.1" in str(caught.value)
    assert PI_AGENT.version in str(caught.value)
    assert runner.requests == []
    inference.assert_not_awaited()

    attempt.error = error_block_for(caught.value)
    asyncio.run(close_attempt(attempt))
    record = write_public_record(attempt)
    stored_error = object_value(stored_record(attempt)["error"])

    assert record.status == "sandbox_failed"
    assert stored_error["stage"] == "preflight"
    assert "1.6.1" in str(stored_error["message"])
    assert PI_AGENT.version in str(stored_error["message"])


def test_agent_cleanup_error_is_preserved_in_the_record(
    loaded_case: LoadedCase, host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, loaded_case)
    runner = FakeRunner()
    runner.agent_cleanup_error = "worker kill failed"
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))
        asyncio.run(grade_attempt_async(attempt, provider))
        asyncio.run(close_attempt(attempt))

    record = write_public_record(attempt)

    assert record.status == "sandbox_failed"
    assert record.mechanical_status == "invalid"
    assert record.agent_exit_code == 0
    assert record.error is not None
    assert record.error.stage == "cleanup"
    assert record.error.message == "worker kill failed"
    validate_record(stored_record(attempt))
