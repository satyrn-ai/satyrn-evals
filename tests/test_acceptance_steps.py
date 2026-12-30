"""Prove ordered acceptance manifests, per-feature evidence, and reports."""

from __future__ import annotations

import asyncio
import hashlib
import json
from pathlib import Path

import pytest

from satyrn_evals.cases.acceptance import (
    MANIFEST_FILENAME,
    manifest_bytes,
    manifest_sha256,
)
from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import (
    Attempt,
    GradeBlock,
    preflight_identity,
    prepare_attempt,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import FeatureGateMetrics, run_metrics
from satyrn_evals.runtime.record import CheckOutcome
from satyrn_evals.runtime.report import build_report
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    AgentInputs,
    acceptance_verification_config,
    agent_for_model,
)
from satyrn_evals.sandbox.satyrn_agent_trace import (
    read_satyrn_agent_effective_configuration,
    write_satyrn_agent_trace,
)
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    fixture_model_profile,
    grade_with,
    make_attempt,
    sandbox_block,
    write_sandbox_host,
)
from tests.model_profile_helpers import model_settings
from tests.schema_helpers import validate_record
from tests.support import as_object

REPOSITORY_ROOT: Path = Path(__file__).parents[1]
CASE_ID: str = "agentclinic-medium-r2-feature-easy-acceptance"
ORDERED_BLOCK: dict[str, object] = {
    "require_verification": True,
    "acceptance_goal": True,
    "verification_max_attempts": 2,
    "goal_output_retries": 2,
    "acceptance_manifest_sha256": "c" * 64,
    "acceptance_steps": [
        {
            "file": "acceptance/feature1_acceptance.py",
            "sha256": "d" * 64,
            "command_sha256": "e" * 64,
        },
        {
            "file": "acceptance/feature2_acceptance.py",
            "sha256": "f" * 64,
            "command_sha256": "1" * 64,
        },
    ],
    "acceptance_timeout_seconds": 60,
}


def _case():
    registry = Registry.load(REPOSITORY_ROOT)
    return load_case(registry.entry(CASE_ID), REPOSITORY_ROOT)


def _event(kind: str, **payload: object) -> str:
    return json.dumps({"kind": kind, "payload": payload}) + "\n"


def _trace_event(kind: str, **fields: object) -> str:
    return json.dumps({"type": kind, **fields}) + "\n"


def _grade(case, *, failed: bool = False) -> GradeBlock:
    checks = {
        check: CheckOutcome(
            status="failed" if failed and index == 0 else "passed",
            exit_code=1 if failed and index == 0 else 0,
        )
        for index, check in enumerate(case.expected_checks)
    }
    return GradeBlock(checks=checks, all_passed=not failed)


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


def _write_session_events(attempt: Attempt, content: str) -> None:
    state_root = attempt.artifacts / "pi" / "satyrn-agent"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True, exist_ok=True)
    events.write_text(content, encoding="utf-8")
    write_satyrn_agent_trace(state_root, attempt.artifacts / "agent.trace.jsonl")


def _config(
    tmp_path: Path,
    *,
    require_verification: bool = False,
    acceptance_goal: bool = False,
) -> EngineConfig:
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        require_verification=require_verification,
        acceptance_goal=acceptance_goal,
    )


def test_ordered_agent_commands_carry_manifest_flags_and_digest() -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    manifest = AgentInputs(
        acceptance_manifest_sha256="a" * 64,
        require_verification=True,
        acceptance_goal=True,
    )
    control = AgentInputs(acceptance_manifest_sha256="a" * 64)
    single = selected.commands_for(
        executable, ("fix",), Path("state"), inputs=manifest
    )[0]
    sequence = selected.commands_for(
        executable, ("first", "second"), Path("state"), inputs=manifest
    )[0]
    declaration_only = selected.commands_for(
        executable, ("fix",), Path("state"), inputs=control
    )[0]
    assert single == sequence
    assert source_manifest_flag(single) == "state"
    assert single[single.index("--acceptance-manifest-sha256") + 1] == "a" * 64
    assert "--acceptance-goal" in single
    assert "--require-verification" in single
    assert "--acceptance-goal" not in declaration_only
    assert "--require-verification" not in declaration_only
    assert source_manifest_flag(declaration_only) == "state"
    assert selected.digest(inputs=manifest) != selected.digest(inputs=control)
    assert selected.digest(inputs=manifest) != selected.digest()

    pi = agent_for_model(model_settings(), PI_AGENT)
    with pytest.raises(ValueError, match="acceptance verification"):
        pi.commands_for(executable, ("fix",), Path("state"), inputs=manifest)
    with pytest.raises(ValueError, match="acceptance verification"):
        pi.digest(inputs=manifest)


def source_manifest_flag(argv: tuple[str, ...]) -> str:
    index = argv.index("--acceptance-manifest")
    value = argv[index + 1]
    assert Path(value).name == MANIFEST_FILENAME
    return Path(value).as_posix().removesuffix(f"/{MANIFEST_FILENAME}")


def test_ordered_case_prepare_writes_manifest_and_configuration(tmp_path: Path) -> None:
    case = _case()
    control = prepare_attempt(
        "pydantic-evals", _config(tmp_path), case, agent=SATYRN_AGENT
    )
    gate = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, require_verification=True, acceptance_goal=True),
        case,
        agent=SATYRN_AGENT,
    )
    manifest_digest = manifest_sha256(case.acceptance_steps)
    document = json.loads((gate.artifacts / "agent-config.json").read_text())
    manifest_path = gate.artifacts / document["acceptance_manifest"]
    assert manifest_path == gate.artifacts / "pi" / "sequence" / MANIFEST_FILENAME
    assert manifest_path.read_bytes() == manifest_bytes(case.acceptance_steps)
    assert not manifest_path.is_relative_to(gate.workspace)
    assert document["acceptance_manifest_sha256"] == manifest_digest
    assert document["inputs"]["acceptance_steps"] == {
        step.file: step.sha256 for step in case.acceptance_steps
    }
    assert document["inputs"]["acceptance_manifest"] == {"sha256": manifest_digest}
    assert document["acceptance_verification"] == {
        "require_verification": True,
        "acceptance_goal": True,
        "verification_max_attempts": 2,
        "goal_output_retries": 2,
        "acceptance_manifest_sha256": manifest_digest,
        "acceptance_steps": [
            {
                "file": step.file,
                "sha256": step.sha256,
                "command_sha256": hashlib.sha256(
                    "\0".join(step.command).encode()
                ).hexdigest(),
            }
            for step in case.acceptance_steps
        ],
        "acceptance_timeout_seconds": 60,
    }
    assert control.inputs_sha256 == gate.inputs_sha256
    assert control.command_sha256 != gate.command_sha256
    control_document = json.loads((control.artifacts / "agent-config.json").read_text())
    assert "acceptance_verification" not in control_document
    assert control_document["acceptance_manifest_sha256"] == manifest_digest
    identity = preflight_identity(case, _config(tmp_path), agent=SATYRN_AGENT)
    assert identity["command_sha256"] == control.command_sha256
    assert identity["inputs_sha256"] == control.inputs_sha256

    _write_session_events(control, _config_event())
    _write_session_events(gate, _config_event(acceptance_verification=ORDERED_BLOCK))
    control.grade = grade_with(case.expected_checks[0])
    gate.grade = grade_with(case.expected_checks[0])
    control.sandbox_metadata = sandbox_block()
    gate.sandbox_metadata = sandbox_block()
    control.agent_exit_code = 0
    gate.agent_exit_code = 0
    control_record = write_public_record(control)
    gate_record = write_public_record(gate)
    assert (
        control_record.configuration.effective_sha256
        != gate_record.configuration.effective_sha256
    )
    stored = json.loads((gate.artifacts / "result.json").read_text())
    assert (
        stored["configuration"]["runtime"]["acceptance_verification"] == ORDERED_BLOCK
    )
    validate_record(as_object(stored))


def test_ordered_sandbox_command_receives_manifest_path_and_digest(
    tmp_path: Path,
) -> None:
    case = _case()
    host_path = write_sandbox_host(tmp_path)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        require_verification=True,
        acceptance_goal=True,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    sandbox = AttemptSandbox(attempt, provider)
    events = (
        attempt.artifacts
        / "pi"
        / "satyrn-agent"
        / "sessions"
        / "session-one"
        / "events.jsonl"
    )
    events.parent.mkdir(parents=True)
    events.write_text(_event("run_start") + _event("run_end"))
    asyncio.run(sandbox.start())
    asyncio.run(sandbox.run_agent(case.prompts))
    assert len(runner.requests) == 1
    request = runner.requests[0]
    index = request.argv.index("--acceptance-manifest")
    manifest_path = Path(request.argv[index + 1])
    assert manifest_path.is_file()
    assert manifest_path.name == MANIFEST_FILENAME
    assert manifest_path.read_bytes() == manifest_bytes(case.acceptance_steps)
    assert request.argv[
        request.argv.index("--acceptance-manifest-sha256") + 1
    ] == manifest_sha256(case.acceptance_steps)
    assert "--prompt-sequence-file" in request.argv
    assert not manifest_path.is_relative_to(attempt.workspace)
    asyncio.run(sandbox.close())


def test_ordered_trace_reader_maps_ordered_config_and_feature_metrics(
    tmp_path: Path,
) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=False,
            exit_code=1,
            timed_out=False,
            digest_ok=True,
            approved_sha256="d" * 64,
            acceptance_sha256_before="d" * 64,
            acceptance_sha256_after="d" * 64,
            duration_seconds=0.1,
        )
        + _event("goal_rejected", prompt_index=1, reason="failed")
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            approved_sha256="d" * 64,
            acceptance_sha256_before="d" * 64,
            acceptance_sha256_after="d" * 64,
            duration_seconds=0.1,
        )
        + _event("goal_accepted", prompt_index=1)
        + _event(
            "acceptance_check",
            prompt_index=2,
            passed=False,
            exit_code=None,
            timed_out=True,
            digest_ok=True,
            approved_sha256="f" * 64,
            acceptance_sha256_before="f" * 64,
            acceptance_sha256_after="f" * 64,
            duration_seconds=0.2,
        )
        + _event("goal_rejected", prompt_index=2, reason="timeout")
        + _event("goal_exhausted", prompt_index=2, rejections=3),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"
    assert write_satyrn_agent_trace(state_root, destination) is True
    configuration = read_satyrn_agent_effective_configuration(state_root)
    assert configuration is not None
    assert configuration["acceptance_verification"] == ORDERED_BLOCK
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert metrics.acceptance_checks == 3
    assert metrics.acceptance_check_failures == 2
    assert metrics.acceptance_check_timeouts == 1
    assert metrics.goal_accepts == 1
    assert metrics.goal_rejections == 2
    assert metrics.goal_exhaustions == 1
    assert metrics.feature_gates == (
        FeatureGateMetrics(
            prompt_index=1,
            opportunities=1,
            acceptance_checks=2,
            acceptance_check_failures=1,
            acceptance_check_timeouts=0,
            goal_accepts=1,
            goal_rejections=1,
            goal_exhaustions=0,
        ),
        FeatureGateMetrics(
            prompt_index=2,
            opportunities=1,
            acceptance_checks=1,
            acceptance_check_failures=1,
            acceptance_check_timeouts=1,
            goal_accepts=0,
            goal_rejections=1,
            goal_exhaustions=1,
        ),
    )


def test_feature_metrics_are_empty_when_measured_and_missing_without_trace(
    tmp_path: Path,
) -> None:
    measured_root = tmp_path / "measured"
    measured_root.mkdir()
    (measured_root / "agent.trace.jsonl").write_text(
        _trace_event("agent_start")
        + _trace_event(
            "acceptance_check",
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _trace_event("goal_accepted"),
        encoding="utf-8",
    )
    measured = run_metrics(
        measured_root, context_window=model_settings().context_window
    )
    assert measured.acceptance_checks == 1
    assert measured.goal_accepts == 1
    assert measured.feature_gates == ()
    missing = run_metrics(
        tmp_path / "missing", context_window=model_settings().context_window
    )
    assert missing.feature_gates == "missing"


@pytest.mark.parametrize(
    "raw_steps",
    [
        "not-a-list",
        [],
        ["not-an-object"],
        [{"file": "a.py", "sha256": "a" * 64}],
        [{"file": "", "sha256": "a" * 64, "command_sha256": "b" * 64}],
        [{"file": "a.py", "sha256": "", "command_sha256": "b" * 64}],
        [{"file": "a.py", "sha256": "a" * 64, "command_sha256": ""}],
    ],
)
def test_invalid_ordered_acceptance_configuration_is_ignored(
    tmp_path: Path, raw_steps: object
) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    block = {**ORDERED_BLOCK, "acceptance_steps": raw_steps}
    events.write_text(_config_event(acceptance_verification=block), encoding="utf-8")
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }


def test_ordered_configuration_must_have_complete_steps() -> None:
    with pytest.raises(ValueError, match="ordered manifest and steps"):
        acceptance_verification_config(
            require_verification=True,
            acceptance_goal=True,
            acceptance_manifest_sha256="a" * 64,
        )
    block = acceptance_verification_config(
        require_verification=True,
        acceptance_goal=False,
        acceptance_manifest_sha256="a" * 64,
        acceptance_steps=[("acceptance/step.py", "b" * 64, ("{python}", "-c", "pass"))],
    )
    assert block["acceptance_steps"] == [
        {
            "file": "acceptance/step.py",
            "sha256": "b" * 64,
            "command_sha256": hashlib.sha256("{python}\0-c\0pass".encode()).hexdigest(),
        }
    ]


def test_ordered_report_aggregates_feature_gate_counts(tmp_path: Path) -> None:
    case = _case()
    root = tmp_path / "run"
    first = make_attempt(
        case,
        tmp_path,
        run_id="ordered-1",
        agent=SATYRN_AGENT,
        grade=_grade(case),
        sandbox_metadata=sandbox_block(),
        agent_exit_code=0,
    )
    second = make_attempt(
        case,
        tmp_path,
        run_id="ordered-2",
        agent=SATYRN_AGENT,
        grade=_grade(case),
        sandbox_metadata=sandbox_block(),
        agent_exit_code=0,
    )
    session_one = (
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _event("goal_accepted", prompt_index=1)
    )
    session_two = (
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=False,
            exit_code=1,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _event("goal_rejected", prompt_index=1, reason="failed")
        + _event(
            "acceptance_check",
            prompt_index=2,
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _event("goal_accepted", prompt_index=2)
    )
    _write_session_events(first, session_one)
    _write_session_events(second, session_two)
    write_public_record(first)
    write_public_record(second)
    report = build_report(root)
    arm = report.cases[0].arms[0]
    features = {item.prompt_index: item for item in arm.feature_gates}
    assert features[1].opportunities == 2
    assert features[1].acceptance_checks == 2
    assert features[1].acceptance_check_failures == 1
    assert features[1].goal_accepts == 1
    assert features[1].goal_rejections == 1
    assert features[2].opportunities == 1
    assert features[2].acceptance_checks == 1
    assert features[2].goal_accepts == 1


def test_gate_accept_with_hidden_check_failure_is_a_failed_record(
    tmp_path: Path,
) -> None:
    case = _case()
    attempt = make_attempt(
        case,
        tmp_path,
        agent=SATYRN_AGENT,
        grade=_grade(case, failed=True),
        sandbox_metadata=sandbox_block(),
        agent_exit_code=0,
    )
    _write_session_events(
        attempt,
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _event("goal_accepted", prompt_index=1),
    )
    record = write_public_record(attempt)
    assert record.status == "failed"
    assert record.mechanical_status == "valid"
    assert record.metrics.goal_accepts == 1
    feature_gates = record.metrics.feature_gates
    assert isinstance(feature_gates, tuple)
    assert feature_gates[0].goal_accepts == 1
    stored = json.loads((attempt.artifacts / "result.json").read_text())
    validate_record(as_object(stored))


def test_ordered_goal_exhaustion_stays_valid_and_mechanical_fault_stays_invalid(
    tmp_path: Path,
) -> None:
    case = _case()
    exhaustion_events = (
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event(
            "acceptance_check",
            prompt_index=1,
            passed=False,
            exit_code=1,
            timed_out=False,
            digest_ok=True,
            duration_seconds=0.1,
        )
        + _event("goal_rejected", prompt_index=1, reason="failed")
        + _event("goal_exhausted", prompt_index=1, rejections=3)
    )
    exhausted = make_attempt(
        case,
        tmp_path,
        run_id="ordered-exhausted",
        agent=SATYRN_AGENT,
        grade=_grade(case),
        sandbox_metadata=sandbox_block(),
        agent_exit_code=1,
    )
    _write_session_events(exhausted, exhaustion_events)
    record = write_public_record(exhausted)
    assert record.status == "failed"
    assert record.mechanical_status == "valid"
    assert record.metrics.goal_exhaustions == 1
    feature_gates = record.metrics.feature_gates
    assert isinstance(feature_gates, tuple)
    assert feature_gates[0].goal_exhaustions == 1

    bad_cleanup = sandbox_block().model_copy(
        update={
            "cleanup": sandbox_block().cleanup.model_copy(
                update={"complete": False, "error": "leftover"}
            )
        }
    )
    failed = make_attempt(
        case,
        tmp_path,
        run_id="ordered-cleanup",
        agent=SATYRN_AGENT,
        grade=_grade(case),
        sandbox_metadata=bad_cleanup,
        agent_exit_code=1,
    )
    _write_session_events(
        failed,
        _config_event(acceptance_verification=ORDERED_BLOCK)
        + _event("run_end", status="error"),
    )
    failed_record = write_public_record(failed)
    assert failed_record.status == "agent_failed"
    assert failed_record.mechanical_status == "invalid"
