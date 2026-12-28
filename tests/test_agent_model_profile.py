"""Prove the explicit Satyrn Agent model-profile application reaches commands and records."""

from __future__ import annotations

import json
from dataclasses import replace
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
)
from satyrn_evals.sandbox.model_profile import ModelProfile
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


def _profile(
    tmp_path: Path,
    *,
    temperature: float = 0.0,
    top_p: float = 1.0,
    top_k: int = 0,
    thinking: str = "off",
) -> ModelProfile:
    base = fixture_model_profile(tmp_path)
    settings = replace(
        base.settings,
        temperature=temperature,
        top_p=top_p,
        top_k=top_k,
        thinking=thinking,
    )
    return replace(base, settings=settings)


def _config(
    tmp_path: Path,
    *,
    profile: ModelProfile | None = None,
    apply_model_profile: bool = False,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=_profile(tmp_path) if profile is None else profile,
        agent=SATYRN_AGENT,
        apply_model_profile=apply_model_profile,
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


def _model_profile_payload() -> dict[str, object]:
    return {
        "context_window": 20480,
        "max_output_tokens": 4096,
        "seed": 1,
        "temperature": 0.7,
        "top_p": 0.8,
        "top_k": 20,
        "min_p": 0.0,
        "presence_penalty": 1.5,
        "thinking": "off",
    }


def test_satyrn_agent_command_default_is_unchanged_and_profile_is_explicit(
    tmp_path: Path,
) -> None:
    profile = _profile(tmp_path, temperature=0.7, top_p=0.8, top_k=20)
    selected = agent_for_model(profile.settings, SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    default = selected.commands_for(executable, ("fix",), tmp_path)[0]
    configured = selected.commands_for(
        executable,
        ("fix",),
        tmp_path,
        inputs=AgentInputs(apply_model_profile=True),
    )[0]
    sequence = selected.commands_for(
        executable,
        ("first", "second"),
        tmp_path / "state",
        inputs=AgentInputs(apply_model_profile=True),
    )[0]

    assert default[-4:] == (
        "--request-limit",
        "200",
        "--no-context-files",
        "--no-skills",
    )
    assert "--record-model-profile" not in default
    assert configured[configured.index("--record-model-profile") :] == (
        "--record-model-profile",
        "--tokens",
        "4096",
        "--seed",
        "1",
        "--temp",
        "0.7",
        "--top-p",
        "0.8",
        "--top-k",
        "20",
    )
    assert "--nothink" in configured
    assert sequence[sequence.index("--top-k") + 1] == "20"
    assert (
        selected.digest(inputs=AgentInputs(apply_model_profile=True))
        != selected.digest()
    )


def test_model_profile_thinking_level_replaces_nothink(tmp_path: Path) -> None:
    profile = _profile(tmp_path, thinking="high")
    selected = agent_for_model(profile.settings, SATYRN_AGENT)
    command = selected.commands_for(
        Path("/toolchain/satyrn-agent"),
        ("fix",),
        tmp_path,
        inputs=AgentInputs(apply_model_profile=True),
    )[0]
    assert "--nothink" not in command
    assert command[command.index("--think") + 1] == "high"


def test_pi_rejects_model_profile_application(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    inputs = AgentInputs(apply_model_profile=True)
    with pytest.raises(ValueError, match="fixed model profile"):
        selected.commands_for(Path("/toolchain/pi"), ("fix",), tmp_path, inputs=inputs)
    with pytest.raises(ValueError, match="fixed model profile"):
        selected.digest(inputs=inputs)


def test_prepare_attempt_records_profile_application_and_changes_digests(
    tmp_path: Path,
) -> None:
    temporary = _case(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    configured = prepare_attempt(
        "pydantic-evals",
        _config(
            tmp_path,
            profile=_profile(tmp_path, temperature=0.7, top_p=0.8, top_k=20),
            apply_model_profile=True,
        ),
        case,
        agent=SATYRN_AGENT,
    )
    greedy = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path / "greedy", apply_model_profile=True),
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
    assert "apply_model_profile" not in plain_document
    assert document["apply_model_profile"] is True
    assert configured.inputs_sha256 == plain.inputs_sha256
    assert configured.command_sha256 != plain.command_sha256
    assert configured.command_sha256 != greedy.command_sha256


def test_model_profile_runtime_identity_and_record(tmp_path: Path) -> None:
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
        _config(tmp_path, apply_model_profile=True),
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
            model_profile=_model_profile_payload(),
        ),
    )
    configured_record, configured_stored = _record(configured)
    plain_config = cast("dict[str, object]", plain_stored["configuration"])
    configured_config = cast("dict[str, object]", configured_stored["configuration"])
    assert "model_profile" not in cast("dict[str, object]", plain_config["runtime"])
    assert (
        cast("dict[str, object]", configured_config["runtime"])["model_profile"]
        == _model_profile_payload()
    )
    assert (
        plain_record.configuration.effective_sha256
        != configured_record.configuration.effective_sha256
    )


def test_trace_reader_maps_model_profile_and_ignores_a_bad_value(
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
            model_profile=_model_profile_payload(),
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
        "model_profile": _model_profile_payload(),
    }
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert trace[0]["model_profile"] == _model_profile_payload()

    events.write_text(
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            model_profile={"context_window": "many"},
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
    assert "--thinking" in command
    assert command[command.index("--thinking") + 1] == "off"
