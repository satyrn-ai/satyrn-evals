"""Prove the explicit Satyrn Agent completion follow-up rule reaches commands and records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.runtime.attempt import Attempt, prepare_attempt, write_public_record
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    AgentInputs,
    agent_for_model,
    completion_followups_config,
)
from satyrn_evals.sandbox.satyrn_agent_trace import (
    read_satyrn_agent_effective_configuration,
    write_satyrn_agent_trace,
)
from tests.attempt_helpers import fixture_model_profile, grade_with, sandbox_block
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings


def _event(kind: str, **payload: object) -> str:
    return json.dumps({"kind": kind, "payload": payload}) + "\n"


def _case(tmp_path: Path) -> TemporaryCase:
    return write_case(tmp_path / "repo")


def _config(
    tmp_path: Path,
    *,
    completion_followups: bool = False,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        completion_followups=completion_followups,
    )


def _write_session_events(attempt: Attempt, content: str) -> None:
    events = (
        attempt.artifacts
        / "pi"
        / "satyrn-agent"
        / "sessions"
        / "session-one"
        / "events.jsonl"
    )
    events.parent.mkdir(parents=True, exist_ok=True)
    events.write_text(content, encoding="utf-8")


def _record(attempt: Attempt) -> tuple[PublicRecord, dict[str, object]]:
    attempt.grade = grade_with(attempt.case.expected_checks[0])
    attempt.sandbox_metadata = sandbox_block()
    attempt.agent_exit_code = 0
    record = write_public_record(attempt)
    stored = cast(
        "dict[str, object]", json.loads((attempt.artifacts / "result.json").read_text())
    )
    return record, stored


def _config_event(**extra: object) -> str:
    return _event(
        "configuration_effective",
        remediations="none",
        context_files=False,
        skills=False,
        skill_paths=[],
        extension_paths=[],
        **extra,
    )


def test_satyrn_agent_command_default_is_unchanged_and_followups_are_explicit(
    tmp_path: Path,
) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    default = selected.commands_for(executable, ("fix",), tmp_path)[0]
    configured = selected.commands_for(
        executable,
        ("fix",),
        tmp_path,
        inputs=AgentInputs(completion_followups=True),
    )[0]
    sequence = selected.commands_for(
        executable,
        ("first", "second"),
        tmp_path / "state",
        inputs=AgentInputs(completion_followups=True),
    )[0]

    assert default[-4:] == (
        "--request-limit",
        "200",
        "--no-context-files",
        "--no-skills",
    )
    assert "--completion-followups" not in default
    assert configured[-1] == "--completion-followups"
    assert sequence[-1] == "--completion-followups"
    assert (
        selected.digest(inputs=AgentInputs(completion_followups=True))
        != selected.digest()
    )


def test_pi_rejects_completion_followups(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings(), PI_AGENT)
    inputs = AgentInputs(completion_followups=True)

    with pytest.raises(ValueError, match="completion follow-ups"):
        selected.commands_for(Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs)
    with pytest.raises(ValueError, match="completion follow-ups"):
        selected.digest(inputs=inputs)


def test_prepare_attempt_records_completion_followups_and_changes_digest(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    configured = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, completion_followups=True),
        case,
        agent=SATYRN_AGENT,
    )
    document = cast(
        "dict[str, object]",
        json.loads((configured.artifacts / "agent-config.json").read_text()),
    )
    plain_document = cast(
        "dict[str, object]",
        json.loads((plain.artifacts / "agent-config.json").read_text()),
    )

    assert "completion_followups" not in plain_document
    assert document["completion_followups"] == completion_followups_config()
    assert configured.inputs_sha256 == plain.inputs_sha256
    assert configured.command_sha256 != plain.command_sha256


def test_completion_followups_runtime_identity_differs_from_plain(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    _write_session_events(plain, _config_event())
    plain_record, plain_stored = _record(plain)

    configured = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, completion_followups=True),
        case,
        agent=SATYRN_AGENT,
    )
    _write_session_events(
        configured,
        _config_event(completion_followups=completion_followups_config()),
    )
    configured_record, configured_stored = _record(configured)

    plain_config = cast("dict[str, object]", plain_stored["configuration"])
    configured_config = cast("dict[str, object]", configured_stored["configuration"])
    assert "completion_followups" not in cast(
        "dict[str, object]", plain_config["runtime"]
    )
    assert (
        cast("dict[str, object]", configured_config["runtime"])["completion_followups"]
        == completion_followups_config()
    )
    assert (
        plain_record.configuration.effective_sha256
        != configured_record.configuration.effective_sha256
    )


def test_trace_reader_maps_completion_followups_and_caps(
    tmp_path: Path,
) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _config_event(completion_followups=completion_followups_config()),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
        "completion_followups": completion_followups_config(),
    }
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert trace[0]["completion_followups"] == completion_followups_config()

    events.write_text(
        _config_event(completion_followups={"empty_reply_continues": "many"}),
        encoding="utf-8",
    )
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }


def test_completion_events_count_as_metrics(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _config_event(completion_followups=completion_followups_config())
        + _event("completion_check", reason="empty_reply")
        + _event("completion_check", reason="refused_finish")
        + _event("completion_check", reason="question")
        + _event("completion_check", reason="complete")
        + _event(
            "completion_followup",
            reason="empty_reply",
            prompt="Continue.",
            count=1,
        )
        + _event(
            "completion_followup",
            reason="refused_finish",
            prompt="Continue.",
            count=1,
        )
        + _event(
            "completion_followup",
            reason="question",
            prompt="Skip the questions; the task requirements have the decisions. Continue and complete the task.",
            count=1,
        ),
        encoding="utf-8",
    )
    trial = tmp_path / "trial"
    trial.mkdir()
    destination = trial / "agent.trace.jsonl"
    assert write_satyrn_agent_trace(state_root, destination) is True
    metrics = run_metrics(trial, context_window=20480)

    assert metrics.followups == 3
    assert metrics.empty_turns == 1
    assert metrics.refused_finishes == 1
    assert metrics.question_turns == 1
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert trace[-3]["type"] == "completion_followup"
    assert trace[-3]["reason"] == "empty_reply"
    assert trace[-3]["prompt"] == "Continue."
    assert trace[-3]["count"] == 1
