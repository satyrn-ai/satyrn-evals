"""Prove that the public record carries the run metric and owns its schema."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from satyrn_evals.runtime.grade import LayoutReport
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.runtime.metrics import RunMetrics, run_metrics
from satyrn_evals.runtime.record import (
    AgentBlock,
    ArtifactsBlock,
    CheckOutcome,
    CleanupBlock,
    ErrorBlock,
    HardwareBlock,
    PreflightBlock,
    PublicRecord,
    SandboxMetadata,
    TimingBlock,
    record_json_schema,
    write_record,
)
from tests.schema_helpers import validate_record

CASE_CHECK: str = "tests/test_home.py::test_home_renders"
CASE_SHA256: str = "0" * 64
SCHEMA_PATH: Path = (
    Path(__file__).parents[1] / "src/satyrn_evals/runtime/record.schema.json"
)
TRACE: str = "".join(
    json.dumps(event) + "\n"
    for event in (
        {"type": "turn_start"},
        {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "usage": {"input": 100, "output": 20, "totalTokens": 120},
            },
        },
        {"type": "tool_execution_end", "toolName": "bash"},
        {"type": "turn_end"},
        {"type": "turn_start"},
        {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "usage": {"input": 100, "output": 20, "totalTokens": 120},
            },
        },
        {"type": "tool_execution_end", "toolName": "bash"},
        {"type": "turn_end"},
    )
)
INFERENCE: str = """\
prompt eval time =     345.17 ms /   354 tokens (    0.98 ms per token,  1025.59 tokens per second)
eval time =    1172.60 ms /    47 tokens (   24.95 ms per token,    40.08 tokens per second)
"""


def _sandbox_metadata() -> SandboxMetadata:
    return SandboxMetadata(
        provider="nono",
        package_revision="0.16.0+satyrn.1",
        inference_package_revision="b9190+b64739ea393b3c9d07cc9907e0a611f707838051",
        agent_profile_sha256="a" * 64,
        verifier_profile_sha256="b" * 64,
        inference_profile_sha256="d" * 64,
        host_profile_sha256="c" * 64,
        model_profile_sha256="e" * 64,
        platform="Linux",
        architecture="x86_64",
        hardware=HardwareBlock(
            requested=True, qualified=True, offload_evidence="CUDA test evidence"
        ),
        preflight=PreflightBlock(qualified=True, capabilities=("loopback-only",)),
        cleanup=CleanupBlock(complete=True, error=None),
    )


def _record(
    metrics: RunMetrics,
    *,
    agent_exit_code: int | None = 0,
    error: ErrorBlock | None = None,
) -> PublicRecord:
    return PublicRecord(
        schema_version=5,
        case="agentclinic-01-home-page",
        case_sha256=CASE_SHA256,
        engine="pydantic-evals",
        run_id="pydantic-evals-20261212T000000Z-abc123",
        status="passed",
        mechanical_status="valid",
        check_status="passed",
        agent=AgentBlock(
            name="pi",
            version="1.6.1",
            model="satyrn-local/qwen3.8-27b",
            reasoning="off",
        ),
        model="satyrn-local/qwen3.8-27b",
        model_sha256="f" * 64,
        agent_exit_code=agent_exit_code,
        checks={CASE_CHECK: CheckOutcome(status="passed", exit_code=0)},
        layout=LayoutReport(
            created=("templates/home.html",), modified=(), out_of_layout=()
        ),
        sandbox=_sandbox_metadata(),
        artifacts=ArtifactsBlock(
            root="runs/pydantic-evals-20261212T000000Z-abc123",
            trace="agent.trace.jsonl",
            stderr="agent.stderr.log",
            grader="grader.json",
            model_profile="model-profile.json",
        ),
        timing=TimingBlock(
            started_at="2026-12-12T00:00:00+00:00",
            finished_at="2026-12-12T00:00:01+00:00",
            duration_seconds=1.0,
        ),
        metrics=metrics,
        error=error,
    )


def _object(value: JsonValue) -> dict[str, JsonValue]:
    """Narrow one JSON object, so a case can read its members."""
    assert isinstance(value, dict)
    return value


def _trial_metrics(tmp_path: Path) -> RunMetrics:
    trial = tmp_path / "trial"
    trial.mkdir()
    (trial / "agent.trace.jsonl").write_text(TRACE)
    (trial / "inference.stderr.log").write_text(INFERENCE)
    return run_metrics(trial, context_window=32768)


def test_run_metrics_flows_from_the_trial_into_the_record(tmp_path: Path) -> None:
    path = tmp_path / "result.json"

    write_record(_record(_trial_metrics(tmp_path)), path)

    metrics = _object(_object(read_json(path))["metrics"])
    assert metrics["turns"] == 2
    assert metrics["tool_calls"] == 2
    assert metrics["failed_tool_calls"] == 0
    assert metrics["tokens"] == {"input": 200, "output": 40, "total": 240}
    assert _object(metrics["tokens_per_second"])["requests"] == 1
    assert _object(metrics["budget"])["peak_prompt_tokens"] == 354
    assert metrics["compactions"] == {"count": 0, "exercised": False}


def test_a_qualified_hardware_block_needs_offload_evidence() -> None:
    unqualified = HardwareBlock(requested=True, qualified=False, offload_evidence="")

    assert unqualified.offload_evidence == ""
    with pytest.raises(ValidationError):
        HardwareBlock(requested=True, qualified=True, offload_evidence="")


def test_write_record_omits_an_absent_error_and_keeps_the_null_exit_code(
    tmp_path: Path,
) -> None:
    path = tmp_path / "result.json"

    write_record(_record(_trial_metrics(tmp_path), agent_exit_code=None), path)

    stored = _object(read_json(path))
    assert "error" not in stored
    assert stored["agent_exit_code"] is None


def test_write_record_keeps_the_fault_block(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    fault = ErrorBlock(stage="preflight", message="The toolchain is missing")

    write_record(_record(_trial_metrics(tmp_path), error=fault), path)

    assert _object(read_json(path))["error"] == {
        "stage": "preflight",
        "message": "The toolchain is missing",
    }


def test_the_record_schema_keeps_the_v3_layout_string_forms(tmp_path: Path) -> None:
    path = tmp_path / "result.json"
    layout = LayoutReport(
        created=("dir\\file.txt", "line\nbreak.txt", "./templates/./home.html"),
        modified=("templates\\home.html",),
        out_of_layout=(),
    )

    write_record(
        _record(_trial_metrics(tmp_path)).model_copy(update={"layout": layout}),
        path,
    )
    stored = _object(read_json(path))

    assert stored["layout"] == {
        "created": ["dir\\file.txt", "line\nbreak.txt", "./templates/./home.html"],
        "modified": ["templates\\home.html"],
        "out_of_layout": [],
    }
    validate_record(stored)


def test_committed_record_schema_matches_the_model() -> None:
    generated = json.dumps(record_json_schema(), indent=2, sort_keys=True) + "\n"

    assert SCHEMA_PATH.read_text() == generated
