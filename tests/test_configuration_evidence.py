"""Prove the public record carries arm, effective configuration, and interventions."""

from __future__ import annotations

import json
from pathlib import Path
from typing import cast

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import content_hash
from satyrn_evals.runtime.attempt import Attempt, prepare_attempt, write_public_record
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.json import JsonValue
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.sandbox.agent import (
    SATYRN_AGENT,
    AgentInputs,
    AgentSpec,
    agent_for_model,
)
from satyrn_evals.sandbox.satyrn_agent_trace import (
    read_satyrn_agent_effective_configuration,
    write_satyrn_agent_trace,
)
from tests.attempt_helpers import (
    fixture_model_profile,
    grade_with,
    object_value,
    sandbox_block,
)
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings
from tests.schema_helpers import validate_record


def _event(kind: str, **payload: object) -> str:
    return json.dumps({"kind": kind, "payload": payload}) + "\n"


def _config(
    tmp_path: Path,
    *,
    agent: AgentSpec = SATYRN_AGENT,
    arm: str | None = None,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=agent,
        arm=arm,
    )


def _case_with_inputs(
    tmp_path: Path,
    *,
    extension_content: str = "# extension\n",
) -> TemporaryCase:
    temporary = write_case(tmp_path / "repo")
    workspace = temporary.case_dir / "workspace"
    extension = workspace / "extensions" / "guard.py"
    extension.parent.mkdir(parents=True)
    extension.write_text(extension_content)
    case_file = temporary.case_dir / "case.yaml"
    case_file.write_text(
        case_file.read_text().replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "  instruction: instruction.md\n  workspace: workspace\n"
            "  extensions: [extensions/guard.py]\n",
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir)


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
    attempt: Attempt, tmp_path: Path
) -> tuple[PublicRecord, dict[str, JsonValue]]:
    del tmp_path
    attempt.grade = grade_with(attempt.case.expected_checks[0])
    attempt.sandbox_metadata = sandbox_block()
    attempt.agent_exit_code = 0
    record = write_public_record(attempt)
    raw = cast("JsonValue", json.loads((attempt.artifacts / "result.json").read_text()))
    stored = object_value(raw)
    validate_record(stored)
    return record, stored


def test_command_digest_includes_input_content_and_model_arguments() -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    inputs = AgentInputs(extensions=("extensions/guard.py",))
    first_digests = {"extensions": {"extensions/guard.py": "a" * 64}, "skills": {}}
    second_digests = {"extensions": {"extensions/guard.py": "b" * 64}, "skills": {}}
    first = selected.digest(inputs=inputs, input_digests=first_digests)
    second = selected.digest(inputs=inputs, input_digests=second_digests)
    no_model = selected.digest(inputs=inputs, input_digests=first_digests)
    with_ctx = selected.digest(
        inputs=inputs,
        input_digests=first_digests,
        extra_arguments=("--model", "<model-profile>", "--ctx", "20480"),
    )

    assert first != second
    assert no_model != with_ctx
    assert first == selected.digest(inputs=inputs, input_digests=first_digests)


def test_prepare_attempt_records_arm_and_input_content_identity(tmp_path: Path) -> None:
    temporary = _case_with_inputs(tmp_path)
    case = load_case(temporary.entry, temporary.root)
    config = _config(tmp_path, arm="A1 v2")

    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    document = cast(
        "dict[str, object]",
        json.loads((attempt.artifacts / "agent-config.json").read_text()),
    )
    record, stored = _record(attempt, tmp_path)

    assert attempt.arm == "A1 v2"
    assert document["inputs_sha256"] == attempt.inputs_sha256
    assert document["command_sha256"] == attempt.command_sha256
    configuration = object_value(stored["configuration"])
    assert configuration["arm"] == "A1 v2"
    assert configuration["command_sha256"] == attempt.command_sha256
    assert configuration["inputs_sha256"] == attempt.inputs_sha256
    assert configuration["effective_sha256"] is not None
    assert record.configuration.arm == "A1 v2"


def test_input_content_change_changes_attempt_digests(tmp_path: Path) -> None:
    first = _case_with_inputs(tmp_path / "one", extension_content="# first\n")
    second = _case_with_inputs(tmp_path / "two", extension_content="# second\n")
    first_case = load_case(first.entry, first.root)
    second_case = load_case(second.entry, second.root)
    first_attempt = prepare_attempt(
        "pydantic-evals", _config(tmp_path / "one"), first_case, agent=SATYRN_AGENT
    )
    second_attempt = prepare_attempt(
        "pydantic-evals", _config(tmp_path / "two"), second_case, agent=SATYRN_AGENT
    )

    assert first_attempt.command_sha256 != second_attempt.command_sha256
    assert first_attempt.inputs_sha256 != second_attempt.inputs_sha256


def test_runtime_configuration_separates_two_arms_with_the_same_command(
    tmp_path: Path,
) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    plain = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, arm="A0 v2"),
        case,
        agent=SATYRN_AGENT,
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
    plain_record, plain_stored = _record(plain, tmp_path)

    arm = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, arm="A1 v2"),
        case,
        agent=SATYRN_AGENT,
    )
    _write_session_events(
        arm,
        _event(
            "configuration_effective",
            remediations="minimum",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
        )
        + _event(
            "capability_registered",
            capability="minimum_remediations_guard",
            capability_type="ToolGuardrail",
            hosted=True,
        ),
    )
    arm_record, arm_stored = _record(arm, tmp_path)

    assert plain.command_sha256 == arm.command_sha256
    plain_config = object_value(plain_stored["configuration"])
    arm_config = object_value(arm_stored["configuration"])
    assert object_value(plain_config["runtime"])["remediations"] == "none"
    assert object_value(arm_config["runtime"])["remediations"] == "minimum"
    assert (
        plain_record.configuration.effective_sha256
        != arm_record.configuration.effective_sha256
    )


def test_session_events_map_to_configuration_capabilities_and_interventions(
    tmp_path: Path,
) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _event("run_start")
        + _event(
            "configuration_effective",
            remediations="minimum",
            context_files=False,
            skills=False,
            skill_paths=["skills/alpha"],
            extension_paths=["extensions/guard.py"],
        )
        + _event(
            "capability_registered",
            capability="minimum_remediations",
            capability_type="ModelInstructions",
            hosted=False,
        )
        + _event(
            "capability_registered",
            capability="minimum_remediations_guard",
            capability_type="ToolGuardrail",
            hosted=True,
        )
        + _event(
            "guardrail_block",
            guardrail="minimum_remediations_guard",
            tool="run_command",
            reason="blocked",
        )
        + _event(
            "guardrail_replace",
            guardrail="minimum_remediations_guard",
            tool="run_command",
            fields=["timeout"],
            intervention="timeout_replace",
        )
        + _event("run_end", status="success"),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    configuration = read_satyrn_agent_effective_configuration(state_root)

    assert configuration == {
        "remediations": "minimum",
        "context_files": False,
        "skills": False,
        "skill_paths": ["skills/alpha"],
        "extension_paths": ["extensions/guard.py"],
    }
    assert metrics.capability_registrations == 2
    assert metrics.capability_ids == (
        "minimum_remediations",
        "minimum_remediations_guard",
    )
    assert metrics.guard_blocks == 1
    assert metrics.guard_replacements == 1
    assert metrics.timeout_replacements == 1


def test_a_measured_trace_with_no_events_reports_zero_and_missing_reports_missing(
    tmp_path: Path,
) -> None:
    (tmp_path / "agent.trace.jsonl").write_text(_event("run_start"))
    measured = run_metrics(tmp_path, context_window=model_settings().context_window)

    assert measured.capability_registrations == 0
    assert measured.capability_ids == ()
    assert measured.timeout_replacements == 0

    absent = run_metrics(
        tmp_path / "absent", context_window=model_settings().context_window
    )
    assert absent.capability_registrations == "missing"
    assert absent.capability_ids == "missing"
    assert absent.timeout_replacements == "missing"
