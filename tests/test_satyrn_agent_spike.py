"""Prove the CPU-side satyrn-agent spike wiring and trace adapter."""

from __future__ import annotations

import asyncio
import hashlib
import json
from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.runtime.trajectory import parse_trace
from satyrn_evals.sandbox.agent import SATYRN_AGENT
from satyrn_evals.sandbox.pinned import model_pin
from satyrn_evals.sandbox.satyrn_agent_trace import write_satyrn_agent_trace
from tests import attempt_helpers
from tests.cases.conftest import write_case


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
    metrics = run_metrics(tmp_path)
    assert metrics.turns == 2
    assert metrics.tool_calls == 2
    assert metrics.failed_tool_calls == 1
    assert metrics.compactions.count == 1
    # satyrn-agent does not record per-message token usage yet.
    assert metrics.tokens == "missing"


def test_satyrn_agent_sandbox_wiring(tmp_path: Path) -> None:
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    temporary_case = write_case(tmp_path / "repo")
    registry = Registry.load(temporary_case.root)
    case = load_case(registry.entry(temporary_case.entry.id), temporary_case.root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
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

    with patch(
        "satyrn_evals.sandbox.contract.model_pin",
        return_value=replace(model_pin(), sha256=hashlib.sha256(b"model").hexdigest()),
    ):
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
    assert request.stdout_path == attempt.artifacts / "agent.stdout.log"
    assert sandbox.metadata().hardware.requested is True
    assert sandbox.metadata().hardware.qualified is False
    assert (attempt.artifacts / "agent.trace.jsonl").is_file()
    asyncio.run(sandbox.close())
