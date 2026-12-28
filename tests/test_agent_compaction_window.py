"""Prove the explicit Satyrn Agent compaction window reaches commands and records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.runtime.attempt import Attempt, prepare_attempt, write_public_record
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    AgentInputs,
    agent_for_model,
    parse_keep_recent_tokens,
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
    compaction_keep_recent_tokens: int | None = None,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        compaction_keep_recent_tokens=compaction_keep_recent_tokens,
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


@pytest.mark.parametrize(
    ("value", "expected"),
    [(None, None), ("8000", 8000), (" 1 ", 1)],
)
def test_parse_keep_recent_tokens_accepts_values(
    value: str | None, expected: int | None
) -> None:
    assert parse_keep_recent_tokens(value) == expected


@pytest.mark.parametrize("value", ["", "0", "-1", "many"])
def test_parse_keep_recent_tokens_rejects_invalid_values(value: str) -> None:
    with pytest.raises(ValueError, match="positive integer"):
        parse_keep_recent_tokens(value)


def test_satyrn_agent_command_default_is_unchanged_and_window_is_explicit(
    tmp_path: Path,
) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    default = selected.commands_for(executable, ("fix",), tmp_path)[0]
    configured = selected.commands_for(
        executable,
        ("fix",),
        tmp_path,
        inputs=AgentInputs(compaction_keep_recent_tokens=8000),
    )[0]
    sequence = selected.commands_for(
        executable,
        ("first", "second"),
        tmp_path / "state",
        inputs=AgentInputs(compaction_keep_recent_tokens=8000),
    )[0]

    assert default[-4:] == (
        "--request-limit",
        "200",
        "--no-context-files",
        "--no-skills",
    )
    assert "--compaction-keep-recent-tokens" not in default
    assert configured[configured.index("--compaction-keep-recent-tokens") + 1] == "8000"
    assert sequence[sequence.index("--compaction-keep-recent-tokens") + 1] == "8000"
    assert (
        selected.digest(inputs=AgentInputs(compaction_keep_recent_tokens=8000))
        != selected.digest()
    )


def test_pi_rejects_a_compaction_window(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    inputs = AgentInputs(compaction_keep_recent_tokens=8000)

    with pytest.raises(ValueError, match="does not expose"):
        selected.commands_for(Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs)
    with pytest.raises(ValueError, match="does not expose"):
        selected.digest(inputs=inputs)


def test_prepare_attempt_records_window_and_changes_command_digest(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    configured = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, compaction_keep_recent_tokens=8000),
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

    assert "compaction_keep_recent_tokens" not in plain_document
    assert document["compaction_keep_recent_tokens"] == 8000
    assert configured.inputs_sha256 == plain.inputs_sha256
    assert configured.command_sha256 != plain.command_sha256


def test_compaction_window_runtime_identity_differs_from_plain(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    _write_session_events(
        plain,
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
        ),
    )
    plain_record, plain_stored = _record(plain)

    configured = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, compaction_keep_recent_tokens=8000),
        case,
        agent=SATYRN_AGENT,
    )
    _write_session_events(
        configured,
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            compaction_keep_recent_tokens=8000,
        )
        + _event(
            "capability_registered",
            capability="recent_context_compaction",
            capability_type="RecentContextCompaction",
            hosted=True,
        ),
    )
    configured_record, configured_stored = _record(configured)

    plain_config = cast("dict[str, object]", plain_stored["configuration"])
    configured_config = cast("dict[str, object]", configured_stored["configuration"])
    assert plain_config["runtime"] == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }
    assert (
        cast("dict[str, object]", configured_config["runtime"])[
            "compaction_keep_recent_tokens"
        ]
        == 8000
    )
    assert (
        plain_record.configuration.effective_sha256
        != configured_record.configuration.effective_sha256
    )


def test_trace_reader_maps_compaction_window_and_ignores_a_bad_value(
    tmp_path: Path,
) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            compaction_keep_recent_tokens=8000,
        ),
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
        "compaction_keep_recent_tokens": 8000,
    }
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert trace[0]["compaction_keep_recent_tokens"] == 8000

    events.write_text(
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            compaction_keep_recent_tokens="many",
        ),
        encoding="utf-8",
    )
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }


def test_plain_pi_agent_keeps_its_fixed_command() -> None:
    selected = agent_for_model(model_settings(), PI_AGENT)
    command = selected.command_factory(Path("/toolchain/pi"), "fix")
    assert "--tools" in command
    assert command[command.index("--tools") + 1] == "read,bash,edit,write"
