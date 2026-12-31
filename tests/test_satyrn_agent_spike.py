"""Prove the CPU-side satyrn-agent spike wiring and trace adapter."""

from __future__ import annotations

import asyncio
import json
import os
from pathlib import Path

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import TokenCounts, run_metrics
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.runtime.trajectory import parse_trace
from satyrn_evals.sandbox.agent import SATYRN_AGENT, SATYRN_AGENT_VERSION
from satyrn_evals.sandbox.satyrn_agent_trace import (
    SatyrnAgentEventError,
    read_satyrn_agent_effective_configuration,
    read_satyrn_agent_offload_evidence,
    write_satyrn_agent_trace,
)
from tests import attempt_helpers
from tests.cases.conftest import write_case
from tests.model_profile_helpers import model_settings


def _event(kind: str, **payload: object) -> str:
    return json.dumps({"kind": kind, "payload": payload}) + "\n"


def _agent_events() -> str:
    return "".join(
        [
            _event("run_start"),
            _event("model_step", step_index=1),
            _event(
                "FunctionToolCallEvent",
                part={"tool_name": "read_file", "tool_call_id": "1"},
            ),
            _event(
                "FunctionToolResultEvent",
                part={"tool_name": "read_file", "outcome": "success"},
            ),
            _event(
                "FunctionToolResultEvent",
                part={"tool_name": "write_file", "outcome": "failed"},
            ),
            _event("before_compact", reason="threshold"),
            _event("compaction_finished", reason="threshold", outcome="compacted"),
            _event("model_step", step_index=2),
            _event("run_end", status="success"),
        ]
    )


def test_trace_adapter_maps_satyrn_agent_events(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(_agent_events(), encoding="utf-8")
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    event_types = [event.type for event in parse_trace(destination)]
    assert event_types.count("turn_end") == 2
    assert event_types.count("tool_execution_end") == 2
    assert event_types.count("compaction_end") == 1
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert metrics.turns == 2
    assert metrics.tool_calls == 2
    assert metrics.failed_tool_calls == 1
    assert metrics.compactions.count == 1
    # satyrn-agent does not record per-message token usage yet.
    assert metrics.tokens == "missing"


def test_trace_adapter_maps_usage_and_offload_evidence(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _event("run_start")
        + _event("model_step", step_index=1)
        + _event(
            "model_usage",
            run_id="run-1",
            step_index=1,
            usage={"input": 12, "output": 4, "totalTokens": 16},
        )
        + _event(
            "offload_evidence",
            backend="cuda",
            gpu="NVIDIA A40",
            model="qwen3.8-27b",
            offload_state="full",
        )
        + _event("run_end", status="success"),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    event_types = [event.type for event in parse_trace(destination)]
    assert event_types.count("turn_end") == 1
    assert event_types.count("message_end") == 1
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert isinstance(metrics.tokens, TokenCounts)
    assert metrics.tokens.input == 12
    assert metrics.tokens.output == 4
    assert metrics.tokens.total == 16
    evidence = read_satyrn_agent_offload_evidence(state_root)
    assert evidence == "cuda; NVIDIA A40; offload full; model qwen3.8-27b"
    assert SATYRN_AGENT_VERSION == "0.1.0"


def test_trace_adapter_maps_offload_state_evidence(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _event(
            "offload_evidence",
            backend="metal",
            gpu="Apple Metal GPU",
            model="qwen.gguf",
            offload_state="full",
        ),
        encoding="utf-8",
    )

    assert read_satyrn_agent_offload_evidence(state_root) == (
        "metal; Apple Metal GPU; offload full; model qwen.gguf"
    )


def test_satyrn_agent_sandbox_wiring(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv("DS4_PAX_DETECT_LOOPS", "0")
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    temporary_case = write_case(tmp_path / "repo")
    registry = Registry.load(temporary_case.root)
    case = load_case(registry.entry(temporary_case.entry.id), temporary_case.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=attempt_helpers.fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = attempt_helpers.FakeRunner()
    provider = attempt_helpers.FakeProvider(runner)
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
    events.write_text(_agent_events(), encoding="utf-8")

    asyncio.run(sandbox.start())
    asyncio.run(sandbox.run_agent("fix the page"))

    assert runner.requests
    request = runner.requests[0]
    assert request.argv[:3] == (
        str(tmp_path / "satyrn-agent"),
        "--non-interactive",
        "--prompt",
    )
    assert "--nothink" in request.argv
    assert "--model" in request.argv
    assert request.env["DS4PY_HOME"] == str(attempt.artifacts / "pi" / "satyrn-agent")
    assert request.env["DS4_PAX_DETECT_LOOPS"] == "0"
    assert request.stdout_path == attempt.artifacts / "agent.stdout.log"
    assert sandbox.metadata().hardware.requested is True
    assert sandbox.metadata().hardware.qualified is False
    assert (attempt.artifacts / "agent.trace.jsonl").is_file()
    asyncio.run(sandbox.close())


def test_satyrn_agent_offload_event_qualifies_hardware(tmp_path: Path) -> None:
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    temporary_case = write_case(tmp_path / "repo")
    registry = Registry.load(temporary_case.root)
    case = load_case(registry.entry(temporary_case.entry.id), temporary_case.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=attempt_helpers.fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = attempt_helpers.FakeRunner()
    provider = attempt_helpers.FakeProvider(runner)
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
    events.write_text(
        _event("run_start")
        + _event(
            "offload_evidence",
            backend="cuda",
            gpu="NVIDIA A40",
            model="qwen3.8-27b",
            offload_state="full",
        )
        + _event("run_end", status="success"),
        encoding="utf-8",
    )

    asyncio.run(sandbox.start())
    asyncio.run(sandbox.run_agent("fix the page"))

    hardware = sandbox.metadata().hardware
    assert hardware.requested is True
    assert hardware.qualified is True
    assert "offload full" in hardware.offload_evidence
    asyncio.run(sandbox.close())


def _events_path(tmp_path: Path, content: str) -> Path:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(content, encoding="utf-8")
    return state_root


def test_trace_adapter_merges_setup_and_active_sessions(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    setup = state_root / "sessions" / "setup" / "events.jsonl"
    setup.parent.mkdir(parents=True)
    setup.write_text(
        _event(
            "configuration_effective",
            remediations="none",
            context_files=False,
            skills=False,
            skill_paths=[],
            extension_paths=[],
            tool_allowlist=["read_file", "shell"],
        ),
        encoding="utf-8",
    )
    os.utime(setup, (1, 1))
    active = state_root / "sessions" / "active" / "events.jsonl"
    active.parent.mkdir(parents=True)
    active.write_text(
        _event(
            "offload_evidence",
            backend="cuda",
            gpu="NVIDIA GeForce RTX 4090",
            model="bonsai",
            offload_state="full",
        )
        + _event("run_start")
        + _event("model_step", step_index=1),
        encoding="utf-8",
    )
    os.utime(active, (2, 2))
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    events = parse_trace(destination)
    assert [event.type for event in events] == [
        "configuration_effective",
        "agent_start",
        "turn_end",
    ]
    assert read_satyrn_agent_effective_configuration(state_root) == {
        "remediations": "none",
        "context_files": False,
        "skills": False,
        "skill_paths": [],
        "extension_paths": [],
        "tool_allowlist": ["read_file", "shell"],
    }
    assert (
        read_satyrn_agent_offload_evidence(state_root)
        == "cuda; NVIDIA GeForce RTX 4090; offload full; model bonsai"
    )


def test_trace_adapter_rejects_a_malformed_middle_event_line(tmp_path: Path) -> None:
    """A damaged session log must not become a trace that reads as measured."""
    state_root = _events_path(
        tmp_path,
        _event("run_start") + '{"kind": "model_step"\n' + _event("run_end"),
    )
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        write_satyrn_agent_trace(state_root, tmp_path / "agent.trace.jsonl")
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        read_satyrn_agent_offload_evidence(state_root)


def test_trace_adapter_rejects_a_malformed_terminated_final_event_line(
    tmp_path: Path,
) -> None:
    state_root = _events_path(tmp_path, _event("run_start") + '{"kind": "run_end"\n')
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        write_satyrn_agent_trace(state_root, tmp_path / "agent.trace.jsonl")


def test_trace_adapter_rejects_a_blank_middle_event_line(tmp_path: Path) -> None:
    state_root = _events_path(tmp_path, _event("run_start") + "\n" + _event("run_end"))
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        write_satyrn_agent_trace(state_root, tmp_path / "agent.trace.jsonl")


def test_trace_adapter_skips_only_an_unterminated_final_event_line(
    tmp_path: Path,
) -> None:
    state_root = _events_path(tmp_path, _event("run_start") + '{"kind": "run_end"')
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    assert [event.type for event in parse_trace(destination)] == ["agent_start"]
    assert read_satyrn_agent_offload_evidence(state_root) == ""


def test_trace_adapter_rejects_a_non_object_event_line(tmp_path: Path) -> None:
    state_root = _events_path(
        tmp_path, _event("run_start") + "[1, 2]\n" + _event("run_end")
    )
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        write_satyrn_agent_trace(state_root, tmp_path / "agent.trace.jsonl")
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        read_satyrn_agent_offload_evidence(state_root)


def test_trace_adapter_rejects_a_non_object_final_event_line(tmp_path: Path) -> None:
    state_root = _events_path(tmp_path, _event("run_start") + '"text"\n')
    with pytest.raises(SatyrnAgentEventError, match="line 2"):
        write_satyrn_agent_trace(state_root, tmp_path / "agent.trace.jsonl")


def test_trace_adapter_ignores_a_linked_or_non_regular_event_log(
    tmp_path: Path,
) -> None:
    """The agent phase writes the state root, so the reader trusts no link."""
    content = _event("run_start")
    outside = tmp_path / "outside.jsonl"
    outside.write_text(content, encoding="utf-8")

    linked_log = tmp_path / "linked-log"
    events = linked_log / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.symlink_to(outside)
    assert write_satyrn_agent_trace(linked_log, tmp_path / "a.jsonl") is False
    assert read_satyrn_agent_offload_evidence(linked_log) == ""

    events.unlink()
    events.mkdir()
    assert write_satyrn_agent_trace(linked_log, tmp_path / "b.jsonl") is False

    session_target = tmp_path / "session-target"
    session_target.mkdir()
    (session_target / "events.jsonl").write_text(content, encoding="utf-8")
    linked_session = tmp_path / "linked-session"
    (linked_session / "sessions").mkdir(parents=True)
    (linked_session / "sessions" / "session-one").symlink_to(session_target)
    assert write_satyrn_agent_trace(linked_session, tmp_path / "c.jsonl") is False

    sessions_target = tmp_path / "sessions-target"
    (sessions_target / "session-one").mkdir(parents=True)
    (sessions_target / "session-one" / "events.jsonl").write_text(
        content, encoding="utf-8"
    )
    linked_sessions = tmp_path / "linked-sessions"
    linked_sessions.mkdir()
    (linked_sessions / "sessions").symlink_to(sessions_target)
    assert write_satyrn_agent_trace(linked_sessions, tmp_path / "d.jsonl") is False

    linked_root = tmp_path / "linked-root"
    linked_root.symlink_to(session_target.parent)
    assert write_satyrn_agent_trace(linked_root, tmp_path / "e.jsonl") is False


def test_trace_adapter_maps_legacy_model_step_usage(tmp_path: Path) -> None:
    """An older log carries the usage inside the model_step payload."""
    state_root = _events_path(
        tmp_path,
        _event(
            "model_step",
            step_index=1,
            usage={"input": 7, "output": 3, "totalTokens": 10},
        ),
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    event_types = [event.type for event in parse_trace(destination)]
    assert event_types == ["turn_end", "message_end"]
    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert isinstance(metrics.tokens, TokenCounts)
    assert metrics.tokens.input == 7
    assert metrics.tokens.output == 3
    assert metrics.tokens.total == 10


def test_satyrn_agent_needs_a_session_event_log(tmp_path: Path) -> None:
    """A successful agent command with no session log stops at the agent stage."""
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    temporary_case = write_case(tmp_path / "repo")
    registry = Registry.load(temporary_case.root)
    case = load_case(registry.entry(temporary_case.entry.id), temporary_case.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=attempt_helpers.fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = attempt_helpers.FakeRunner()
    provider = attempt_helpers.FakeProvider(runner)
    sandbox = AttemptSandbox(attempt, provider)

    asyncio.run(sandbox.start())
    with pytest.raises(AttemptStageError, match="event log") as caught:
        asyncio.run(sandbox.run_agent("fix the page"))

    assert caught.value.stage == "agent"
    assert not (attempt.artifacts / "agent.trace.jsonl").exists()
    asyncio.run(sandbox.close())


def test_satyrn_agent_keeps_the_fault_of_a_failed_command(tmp_path: Path) -> None:
    """A failed agent command keeps its own exit code without an event log."""
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    temporary_case = write_case(tmp_path / "repo")
    registry = Registry.load(temporary_case.root)
    case = load_case(registry.entry(temporary_case.entry.id), temporary_case.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=attempt_helpers.fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = attempt_helpers.FakeRunner()
    runner.exit_code = 2
    provider = attempt_helpers.FakeProvider(runner)
    sandbox = AttemptSandbox(attempt, provider)

    asyncio.run(sandbox.start())
    result = asyncio.run(sandbox.run_agent("fix the page"))

    assert result.exit_code == 2
    assert not (attempt.artifacts / "agent.trace.jsonl").exists()
    asyncio.run(sandbox.close())


def test_trace_adapter_maps_guardrail_interventions(tmp_path: Path) -> None:
    state_root = tmp_path / "state"
    events = state_root / "sessions" / "session-one" / "events.jsonl"
    events.parent.mkdir(parents=True)
    events.write_text(
        _event("run_start")
        + _event("model_step", step_index=1)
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
        )
        + _event("run_end", status="success"),
        encoding="utf-8",
    )
    destination = tmp_path / "agent.trace.jsonl"

    assert write_satyrn_agent_trace(state_root, destination) is True

    metrics = run_metrics(tmp_path, context_window=model_settings().context_window)
    assert metrics.guard_blocks == 1
    assert metrics.guard_replacements == 1
