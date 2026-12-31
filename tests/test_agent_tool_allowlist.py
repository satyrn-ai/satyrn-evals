"""Prove the explicit Satyrn Agent tool allowlist reaches commands and records."""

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
    SATYRN_AGENT_PAX,
    AgentInputs,
    agent_for_model,
    parse_tool_allowlist,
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
    tool_allowlist: tuple[str, ...] | None = None,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        tool_allowlist=tool_allowlist,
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


def _record(
    attempt: Attempt,
) -> tuple[PublicRecord, dict[str, object]]:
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
    [
        (None, None),
        ("read_file", ("read_file",)),
        ("read_file, run_command", ("read_file", "run_command")),
    ],
)
def test_parse_tool_allowlist_accepts_values(
    value: str | None, expected: tuple[str, ...] | None
) -> None:
    assert parse_tool_allowlist(value) == expected


@pytest.mark.parametrize(
    ("value", "message"),
    [
        ("", "non-empty"),
        ("read_file,", "non-empty"),
        ("read_file,read_file", "must not repeat"),
    ],
)
def test_parse_tool_allowlist_rejects_invalid_values(value: str, message: str) -> None:
    with pytest.raises(ValueError, match=message):
        parse_tool_allowlist(value)


def test_satyrn_agent_command_default_is_unchanged_and_allowlist_is_explicit(
    tmp_path: Path,
) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    default = selected.commands_for(executable, ("fix",), tmp_path)[0]
    allowed = selected.commands_for(
        executable,
        ("fix",),
        tmp_path,
        inputs=AgentInputs(
            tool_allowlist=("read_file", "write_file", "edit_file", "run_command")
        ),
    )[0]
    sequence = selected.commands_for(
        executable,
        ("first", "second"),
        tmp_path / "state",
        inputs=AgentInputs(
            tool_allowlist=("read_file", "write_file", "edit_file", "run_command")
        ),
    )[0]

    assert default[-4:] == (
        "--request-limit",
        "200",
        "--no-context-files",
        "--no-skills",
    )
    assert "--tool-allowlist" not in default
    assert allowed[allowed.index("--tool-allowlist") + 1] == (
        "read_file,write_file,edit_file,run_command"
    )
    assert "--no-context-files" in allowed
    assert "--no-skills" in allowed
    assert sequence[sequence.index("--tool-allowlist") + 1] == (
        "read_file,write_file,edit_file,run_command"
    )
    assert (
        selected.digest(
            inputs=AgentInputs(
                tool_allowlist=("read_file", "write_file", "edit_file", "run_command")
            )
        )
        != selected.digest()
    )


def test_satyrn_agent_request_limit_override_reaches_commands_and_digest(
    tmp_path: Path,
) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT_PAX)
    executable = Path("/toolchain/satyrn-agent")
    inputs = AgentInputs(request_limit=40)

    single = selected.commands_for(executable, ("fix",), tmp_path, inputs=inputs)[0]
    sequence = selected.commands_for(
        executable, ("first", "second"), tmp_path / "state", inputs=inputs
    )[0]
    default = selected.commands_for(executable, ("fix",), tmp_path)[0]

    assert default[default.index("--request-limit") + 1] == "200"
    assert single[single.index("--request-limit") + 1] == "40"
    assert sequence[sequence.index("--request-limit") + 1] == "40"
    assert selected.digest(inputs=inputs) != selected.digest()


def test_pi_rejects_a_request_limit(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    inputs = AgentInputs(request_limit=40)

    with pytest.raises(ValueError, match="request limit"):
        selected.commands_for(Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs)


def test_validation_overrides_reach_the_record_runtime_identity(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        prompt_limit=1,
        request_limit=40,
        timeout_seconds=300,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    _write_session_events(
        attempt,
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
        ),
    )
    record, stored = _record(attempt)

    runtime = cast(
        "dict[str, object]",
        cast("dict[str, object]", stored["configuration"])["runtime"],
    )
    assert runtime["prompt_limit"] == 1
    assert runtime["request_limit"] == 40
    assert runtime["timeout_seconds"] == 300
    assert attempt.agent.timeout_seconds == 300
    assert record.configuration.effective_sha256 is not None


def test_pi_rejects_a_tool_allowlist(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    inputs = AgentInputs(tool_allowlist=("read_file",))

    with pytest.raises(ValueError, match="Pi keeps its fixed"):
        selected.commands_for(Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs)
    with pytest.raises(ValueError, match="Pi keeps its fixed"):
        selected.digest(inputs=inputs)


def test_prepare_attempt_records_tool_allowlist_and_changes_command_digest(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path),
        case,
        agent=SATYRN_AGENT,
    )
    allowed = prepare_attempt(
        "pydantic-evals",
        _config(
            tmp_path,
            tool_allowlist=("read_file", "write_file", "edit_file", "run_command"),
        ),
        case,
        agent=SATYRN_AGENT,
    )
    document = cast(
        "dict[str, object]",
        json.loads((allowed.artifacts / "agent-config.json").read_text()),
    )
    plain_document = cast(
        "dict[str, object]",
        json.loads((plain.artifacts / "agent-config.json").read_text()),
    )

    assert "tool_allowlist" not in plain_document
    assert document["tool_allowlist"] == [
        "read_file",
        "write_file",
        "edit_file",
        "run_command",
    ]
    assert allowed.inputs_sha256 == plain.inputs_sha256
    assert allowed.command_sha256 != plain.command_sha256


def test_tool_allowlist_runtime_identity_differs_from_plain(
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

    allowed = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, tool_allowlist=("read_file", "run_command")),
        case,
        agent=SATYRN_AGENT,
    )
    _write_session_events(
        allowed,
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            tool_allowlist=["read_file", "run_command"],
        )
        + _event(
            "capability_registered",
            capability="tool_allowlist",
            capability_type="ToolAllowlist",
            hosted=True,
        ),
    )
    allowed_record, allowed_stored = _record(allowed)

    plain_config = cast("dict[str, object]", plain_stored["configuration"])
    allowed_config = cast("dict[str, object]", allowed_stored["configuration"])
    assert plain_config["runtime"] == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }
    assert cast("dict[str, object]", allowed_config["runtime"])["tool_allowlist"] == [
        "read_file",
        "run_command",
    ]
    assert (
        plain_record.configuration.effective_sha256
        != allowed_record.configuration.effective_sha256
    )


def test_trace_reader_maps_tool_allowlist_and_ignores_a_bad_value(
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
            tool_allowlist=["read_file", "run_command"],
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
        "tool_allowlist": ["read_file", "run_command"],
    }
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert trace[0]["tool_allowlist"] == ["read_file", "run_command"]

    events.write_text(
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            tool_allowlist=[1],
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
