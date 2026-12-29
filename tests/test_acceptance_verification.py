"""Prove acceptance policy flags, trace metrics, identity, and outcome handling."""

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from satyrn_evals import cli
from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import content_hash
from satyrn_evals.runtime.attempt import (
    Attempt,
    prepare_attempt,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.record import CleanupBlock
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
    fixture_model_profile,
    grade_with,
    make_attempt,
    sandbox_block,
)
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings
from tests.schema_helpers import validate_record
from tests.support import as_object

CHECK_RELATIVE = "acceptance/test_acceptance.py"
CHECK_TEXT = "def test_ok():\n    assert True\n"
ACCEPTANCE_BLOCK: dict[str, object] = {
    "require_verification": True,
    "acceptance_goal": True,
    "verification_max_attempts": 2,
    "goal_output_retries": 2,
    "acceptance_file": CHECK_RELATIVE,
    "acceptance_sha256": "a" * 64,
    "acceptance_command_sha256": "b" * 64,
    "acceptance_timeout_seconds": 60,
}


def _case_with_acceptance(root: Path) -> TemporaryCase:
    temporary = write_case(root)
    workspace = temporary.case_dir / "workspace"
    check = workspace / CHECK_RELATIVE
    check.parent.mkdir(parents=True, exist_ok=True)
    check.write_text(CHECK_TEXT, encoding="utf-8")
    case_file = temporary.case_dir / "case.yaml"
    original = case_file.read_text()
    case_file.write_text(
        original.replace(
            "  instruction: instruction.md\n  workspace: workspace\n",
            "  instruction: instruction.md\n  workspace: workspace\n"
            "  acceptance:\n"
            f"    file: {CHECK_RELATIVE}\n"
            '    command: ["{python}", "-m", "pytest", "acceptance/test_acceptance.py"]\n',
        )
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    return TemporaryCase(temporary.root, entry, temporary.case_dir)


def _event(kind: str, **payload: object) -> str:
    return json.dumps({"kind": kind, "payload": payload}) + "\n"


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
    case: TemporaryCase,
    *,
    require_verification: bool = False,
    acceptance_goal: bool = False,
) -> EngineConfig:
    del case
    return EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "host.json",
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        require_verification=require_verification,
        acceptance_goal=acceptance_goal,
    )


def test_gate_flags_change_command_digest_and_pi_refuses_both() -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    executable = Path("/toolchain/satyrn-agent")
    declaration = AgentInputs(
        acceptance_file=CHECK_RELATIVE,
        acceptance_sha256="a" * 64,
        acceptance_command=("{python}", "-m", "pytest", CHECK_RELATIVE),
    )
    gate = AgentInputs(
        acceptance_file=CHECK_RELATIVE,
        acceptance_sha256="a" * 64,
        acceptance_command=("{python}", "-m", "pytest", CHECK_RELATIVE),
        require_verification=True,
        acceptance_goal=True,
    )
    control = selected.commands_for(
        executable, ("fix",), Path("state"), inputs=declaration
    )[0]
    gated = selected.commands_for(executable, ("fix",), Path("state"), inputs=gate)[0]
    sequence = selected.commands_for(
        executable, ("first", "second"), Path("state"), inputs=gate
    )[0]

    assert "--require-verification" not in control
    assert "--acceptance-goal" not in control
    assert "--require-verification" in gated
    assert "--acceptance-goal" in gated
    assert "--require-verification" in sequence
    assert selected.digest(inputs=declaration) != selected.digest(inputs=gate)

    pi = agent_for_model(model_settings(), PI_AGENT)
    with pytest.raises(ValueError, match="acceptance verification"):
        pi.commands_for(Path("/toolchain/pi"), ("fix",), Path("state"), inputs=gate)
    with pytest.raises(ValueError, match="acceptance verification"):
        pi.digest(inputs=gate)


def test_cli_refuses_gate_flags_on_pi(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(cli, "load_host_profile", lambda _path: object())
    monkeypatch.setattr(
        cli,
        "load_model_profile",
        lambda _path: SimpleNamespace(settings=model_settings()),
    )
    values: dict[str, object] = {
        "case": "alpha",
        "provider": "nono",
        "host_profile": Path("host.json"),
        "model_profile": Path("model.json"),
        "run_root": tmp_path / "run",
        "runs": 1,
        "agent": "pi",
        "arm": None,
        "tool_allowlist": None,
        "compaction_keep_recent_tokens": None,
        "apply_model_profile": False,
        "completion_followups": False,
        "require_verification": True,
        "acceptance_goal": False,
    }
    with pytest.raises(ValueError, match="--require-verification"):
        cli._run(values)
    values["require_verification"] = False
    values["acceptance_goal"] = True
    with pytest.raises(ValueError, match="--acceptance-goal"):
        cli._run(values)


def test_cli_refuses_gate_flags_on_a_case_without_acceptance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    write_case(tmp_path / "repo")
    monkeypatch.chdir(tmp_path / "repo")
    monkeypatch.setattr(cli, "load_host_profile", lambda _path: object())
    monkeypatch.setattr(
        cli,
        "load_model_profile",
        lambda _path: SimpleNamespace(settings=model_settings()),
    )
    monkeypatch.setattr(cli, "select_agent", lambda _name: SATYRN_AGENT)
    values: dict[str, object] = {
        "case": "alpha",
        "provider": "nono",
        "host_profile": Path("host.json"),
        "model_profile": Path("model.json"),
        "run_root": tmp_path / "run",
        "runs": 1,
        "agent": "satyrn-agent",
        "arm": None,
        "tool_allowlist": None,
        "compaction_keep_recent_tokens": None,
        "apply_model_profile": False,
        "completion_followups": False,
        "require_verification": True,
        "acceptance_goal": False,
    }
    with pytest.raises(ValueError, match="acceptance declaration"):
        cli._run(values)


def test_trace_reader_maps_gate_events_and_configuration(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _config_event(acceptance_verification=ACCEPTANCE_BLOCK)
        + _event("verification_redirect", attempt=1, max_attempts=2)
        + _event("completion_unverified", attempts=2, failed_commands=["pytest"])
        + _event(
            "acceptance_check",
            passed=False,
            exit_code=1,
            timed_out=True,
            digest_ok=True,
            approved_sha256="a" * 64,
            acceptance_sha256_before="a" * 64,
            acceptance_sha256_after="a" * 64,
            duration_seconds=0.5,
        )
        + _event(
            "acceptance_check",
            passed=True,
            exit_code=0,
            timed_out=False,
            digest_ok=True,
            approved_sha256="a" * 64,
            acceptance_sha256_before="a" * 64,
            acceptance_sha256_after="a" * 64,
            duration_seconds=0.2,
        )
        + _event("goal_rejected", reason="acceptance check failed")
        + _event("goal_accepted")
        + _event("goal_exhausted", rejections=2),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True
    trace = [json.loads(line) for line in destination.read_text().splitlines()]
    assert [item["type"] for item in trace[1:]] == [
        "verification_redirect",
        "completion_unverified",
        "acceptance_check",
        "acceptance_check",
        "goal_rejected",
        "goal_accepted",
        "goal_exhausted",
    ]
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
        "acceptance_verification": ACCEPTANCE_BLOCK,
    }
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert metrics.verification_redirects == 1
    assert metrics.completion_unverified == 1
    assert metrics.acceptance_checks == 2
    assert metrics.acceptance_check_failures == 1
    assert metrics.acceptance_check_timeouts == 1
    assert metrics.goal_accepts == 1
    assert metrics.goal_rejections == 1
    assert metrics.goal_exhaustions == 1
    check_events = [item for item in trace if item.get("type") == "acceptance_check"]
    assert check_events[0]["approved_sha256"] == "a" * 64
    assert check_events[0]["acceptance_sha256_before"] == "a" * 64
    assert check_events[0]["acceptance_sha256_after"] == "a" * 64


def test_acceptance_metrics_are_zero_when_measured_and_missing_without_trace(
    tmp_path: Path,
) -> None:
    measured_root = tmp_path / "measured"
    measured_root.mkdir()
    (measured_root / "agent.trace.jsonl").write_text(_event("run_start"))
    measured = run_metrics(
        measured_root, context_window=model_settings().context_window
    )
    assert measured.verification_redirects == 0
    assert measured.acceptance_checks == 0
    assert measured.goal_accepts == 0
    missing = run_metrics(
        tmp_path / "missing", context_window=model_settings().context_window
    )
    assert missing.verification_redirects == "missing"
    assert missing.goal_exhaustions == "missing"


def test_invalid_acceptance_configuration_block_is_ignored(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _config_event(acceptance_verification={"require_verification": "yes"}),
        encoding="utf-8",
    )
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
    }


def test_gate_policy_changes_runtime_and_effective_configuration_identity(
    tmp_path: Path,
) -> None:
    temporary = _case_with_acceptance(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    control = prepare_attempt(
        "pydantic-evals", _config(tmp_path, temporary), case, agent=SATYRN_AGENT
    )
    _write_session_events(control, _config_event())
    control.grade = grade_with(case.expected_checks[0])
    control.sandbox_metadata = sandbox_block()
    control.agent_exit_code = 0
    control_record = write_public_record(control)

    gate = prepare_attempt(
        "pydantic-evals",
        _config(tmp_path, temporary, require_verification=True, acceptance_goal=True),
        case,
        agent=SATYRN_AGENT,
    )
    _write_session_events(gate, _config_event(acceptance_verification=ACCEPTANCE_BLOCK))
    gate.grade = grade_with(case.expected_checks[0])
    gate.sandbox_metadata = sandbox_block()
    gate.agent_exit_code = 0
    gate_record = write_public_record(gate)

    assert control.command_sha256 != gate.command_sha256
    assert control.inputs_sha256 == gate.inputs_sha256
    assert (
        control_record.configuration.effective_sha256
        != gate_record.configuration.effective_sha256
    )
    control_stored = json.loads((control.artifacts / "result.json").read_text())
    gate_stored = json.loads((gate.artifacts / "result.json").read_text())
    control_runtime = control_stored["configuration"]["runtime"]
    gate_runtime = gate_stored["configuration"]["runtime"]
    assert "acceptance_verification" not in control_runtime
    assert gate_runtime["acceptance_verification"] == ACCEPTANCE_BLOCK
    validate_record(as_object(gate_stored))


def test_goal_exhaustion_is_a_valid_failed_completion(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    attempt = make_attempt(
        case,
        tmp_path,
        agent=SATYRN_AGENT,
        grade=grade_with(case.expected_checks[0]),
        agent_exit_code=1,
        sandbox_metadata=sandbox_block(),
    )
    _write_session_events(attempt, _event("goal_exhausted", rejections=2))
    record = write_public_record(attempt)

    assert record.status == "failed"
    assert record.mechanical_status == "valid"
    assert record.metrics.goal_exhaustions == 1


def test_agent_failure_without_goal_exhaustion_stays_invalid(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    attempt = make_attempt(
        case,
        tmp_path,
        agent=SATYRN_AGENT,
        grade=grade_with(case.expected_checks[0]),
        agent_exit_code=1,
        sandbox_metadata=sandbox_block(),
    )
    _write_session_events(attempt, _event("run_end", status="error"))
    record = write_public_record(attempt)

    assert record.status == "agent_failed"
    assert record.mechanical_status == "invalid"


def _goal_check(passed: bool) -> str:
    return _event(
        "acceptance_check",
        passed=passed,
        exit_code=0 if passed else 1,
        timed_out=False,
        digest_ok=True,
        approved_sha256="a" * 64,
        acceptance_sha256_before="a" * 64,
        acceptance_sha256_after="a" * 64,
        duration_seconds=0.01,
    )


def _goal_rejected() -> str:
    return _event("goal_rejected", reason="acceptance check failed")


def _goal_accepted() -> str:
    return _event("goal_accepted")


def _goal_exhausted() -> str:
    return _event("goal_exhausted", rejections=3)


@pytest.mark.parametrize(
    (
        "session_events",
        "expected_trace",
        "exit_code",
        "expected_status",
        "expected_mechanical",
        "expected_accepts",
        "expected_rejections",
        "expected_exhaustions",
    ),
    [
        pytest.param(
            _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_exhausted(),
            [
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "goal_exhausted",
            ],
            1,
            "failed",
            "valid",
            0,
            3,
            1,
            id="three-goal-rejections",
        ),
        pytest.param(
            _goal_check(False) + _goal_rejected(),
            ["acceptance_check", "goal_rejected"],
            1,
            "agent_failed",
            "invalid",
            0,
            1,
            0,
            id="two-empty-then-goal-rejection",
        ),
        pytest.param(
            _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected(),
            [
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
            ],
            1,
            "agent_failed",
            "invalid",
            0,
            2,
            0,
            id="goal-rejection-empty-goal-rejection",
        ),
        pytest.param(
            _goal_check(False) + _goal_rejected(),
            ["acceptance_check", "goal_rejected"],
            1,
            "agent_failed",
            "invalid",
            0,
            1,
            0,
            id="goal-rejection-then-two-empty",
        ),
        pytest.param(
            _goal_check(False) + _goal_rejected() + _event("run_end", status="error"),
            ["acceptance_check", "goal_rejected", "agent_end"],
            1,
            "agent_failed",
            "invalid",
            0,
            1,
            0,
            id="goal-rejection-then-parser-failure",
        ),
        pytest.param(
            _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _event("run_end", status="error"),
            [
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "agent_end",
            ],
            1,
            "agent_failed",
            "invalid",
            0,
            2,
            0,
            id="goal-rejections-then-request-limit",
        ),
        pytest.param(
            _goal_check(False)
            + _goal_rejected()
            + _goal_check(True)
            + _goal_accepted(),
            [
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_accepted",
            ],
            0,
            "passed",
            "valid",
            1,
            1,
            0,
            id="goal-rejection-then-success",
        ),
        pytest.param(
            _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_exhausted()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_check(False)
            + _goal_rejected()
            + _goal_exhausted(),
            [
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "goal_exhausted",
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "acceptance_check",
                "goal_rejected",
                "goal_exhausted",
            ],
            1,
            "failed",
            "valid",
            0,
            6,
            2,
            id="state-reset-between-prompts",
        ),
    ],
)
def test_goal_attribution_events_determine_public_record(
    tmp_path: Path,
    session_events: str,
    expected_trace: list[str],
    exit_code: int,
    expected_status: str,
    expected_mechanical: str,
    expected_accepts: int,
    expected_rejections: int,
    expected_exhaustions: int,
) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    attempt = make_attempt(
        case,
        tmp_path,
        agent=SATYRN_AGENT,
        grade=grade_with(case.expected_checks[0]),
        agent_exit_code=exit_code,
        sandbox_metadata=sandbox_block(),
    )
    _write_session_events(attempt, session_events)
    record = write_public_record(attempt)

    trace = [
        json.loads(line)["type"]
        for line in (attempt.artifacts / "agent.trace.jsonl").read_text().splitlines()
    ]
    assert trace == expected_trace
    assert record.agent_exit_code == exit_code
    assert record.status == expected_status
    assert record.mechanical_status == expected_mechanical
    assert record.metrics.goal_accepts == expected_accepts
    assert record.metrics.goal_rejections == expected_rejections
    assert record.metrics.goal_exhaustions == expected_exhaustions
    stored = json.loads((attempt.artifacts / "result.json").read_text())
    validate_record(as_object(stored))


def test_cleanup_fault_stays_invalid_even_with_goal_exhaustion(
    tmp_path: Path,
) -> None:
    temporary = write_case(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    bad_cleanup = sandbox_block().model_copy(
        update={"cleanup": CleanupBlock(complete=False, error="leftover")}
    )
    attempt = make_attempt(
        case,
        tmp_path,
        agent=SATYRN_AGENT,
        grade=grade_with(case.expected_checks[0]),
        agent_exit_code=1,
        sandbox_metadata=bad_cleanup,
    )
    _write_session_events(attempt, _event("goal_exhausted", rejections=2))
    record = write_public_record(attempt)

    assert record.mechanical_status == "invalid"


def test_record_separates_launch_and_final_workspace_digests(tmp_path: Path) -> None:
    temporary = _case_with_acceptance(tmp_path / "repo")
    case = load_case(temporary.entry, temporary.root)
    attempt = prepare_attempt(
        "pydantic-evals", _config(tmp_path, temporary), case, agent=SATYRN_AGENT
    )
    _write_session_events(attempt, _config_event())
    (attempt.workspace / "acceptance/test_acceptance.py").write_text(
        "changed\n", encoding="utf-8"
    )
    attempt.grade = grade_with(case.expected_checks[0])
    attempt.sandbox_metadata = sandbox_block()
    attempt.agent_exit_code = 0
    record = write_public_record(attempt)
    assert record.workspace is not None
    assert record.workspace.launch_sha256 != record.workspace.final_sha256
    stored = json.loads((attempt.artifacts / "result.json").read_text())
    assert stored["workspace"]["launch_sha256"] == record.workspace.launch_sha256
    assert stored["workspace"]["final_sha256"] == record.workspace.final_sha256
    validate_record(as_object(stored))


def test_acceptance_verification_config_contains_fixed_limits() -> None:
    block = acceptance_verification_config(
        require_verification=True,
        acceptance_goal=False,
        acceptance_file=CHECK_RELATIVE,
        acceptance_sha256="a" * 64,
        acceptance_command=("{python}", "-m", "pytest", CHECK_RELATIVE),
    )
    assert block["verification_max_attempts"] == 2
    assert block["goal_output_retries"] == 2
    assert block["acceptance_timeout_seconds"] == 60
    assert block["require_verification"] is True
    assert block["acceptance_goal"] is False
    with pytest.raises(ValueError, match="acceptance declaration"):
        acceptance_verification_config(
            require_verification=True,
            acceptance_goal=False,
            acceptance_file=None,
            acceptance_sha256=None,
            acceptance_command=(),
        )
