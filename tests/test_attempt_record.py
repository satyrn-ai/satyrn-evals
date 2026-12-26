"""Prove that the public record comes from the loaded case and the trial."""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from unittest.mock import patch

import pytest

from satyrn_evals.cases.loader import LoadedCase
from satyrn_evals.runtime.attempt import (
    Attempt,
    error_block_for,
    write_public_record,
)
from satyrn_evals.runtime.grade import LayoutReport
from satyrn_evals.runtime.metrics import BudgetPeak
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.runtime.sandbox import AttemptStageError
from satyrn_evals.sandbox.agent import SUBSTITUTE_AGENT
from tests.attempt_helpers import (
    CASE_CHECK,
    grade_with,
    make_attempt,
    object_value,
    sandbox_block,
    stored_record,
)
from tests.schema_helpers import validate_record

METRICS_INFERENCE: str = (
    "prompt eval time =     345.17 ms /   354 tokens "
    "(    0.98 ms per token,  1025.59 tokens per second)\n"
)


def _recorded(attempt: Attempt) -> PublicRecord:
    return write_public_record(attempt)


def test_the_record_uses_the_case_identity(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )

    record = _recorded(attempt)

    assert record.case == loaded_case.spec.id
    assert record.case_sha256 == loaded_case.sha256


def test_public_record_has_shared_json_fields(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    grade = grade_with(CASE_CHECK)
    attempt = make_attempt(
        loaded_case, tmp_path, grade=grade, sandbox_metadata=sandbox_block()
    )

    record = _recorded(attempt)
    stored = stored_record(attempt)

    assert stored["schema_version"] == 5
    assert stored["engine"] == "pydantic-evals"
    assert stored["case"] == loaded_case.spec.id
    assert stored["case_sha256"] == loaded_case.sha256
    assert stored["status"] == "passed"
    assert stored["mechanical_status"] == "valid"
    assert stored["check_status"] == "passed"
    agent = object_value(stored["agent"])
    sandbox = object_value(stored["sandbox"])
    hardware = object_value(sandbox["hardware"])
    artifacts = object_value(stored["artifacts"])
    assert agent["name"] == "pi"
    assert agent["version"] == "1.10.0"
    assert agent["model"] == "satyrn-local/qwen3.8-27b"
    assert stored["model"] == "satyrn-local/qwen3.8-27b"
    assert stored["model_sha256"] == attempt.config.model_profile.settings.sha256
    assert stored["checks"] == {CASE_CHECK: {"status": "passed", "exit_code": 0}}
    assert sandbox["provider"] == "nono"
    assert hardware["qualified"] is True
    assert artifacts["root"] == f"runs/{attempt.run_id}"
    assert artifacts["model_profile"] == "model-profile.json"
    assert "workspace" not in stored
    assert "metrics" in stored
    assert "error" not in stored
    validate_record(stored)
    assert record.checks == grade.checks
    assert record.layout == LayoutReport(created=(), modified=(), out_of_layout=())


def test_sandbox_failure_has_no_expected_grader_checks(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        agent_exit_code=None,
        error=error_block_for(AttemptStageError("preflight", "namespace unavailable")),
        sandbox_metadata=sandbox_block(),
    )

    record = _recorded(attempt)
    stored = stored_record(attempt)

    assert record.status == "sandbox_failed"
    assert record.check_status == "incomplete"
    assert record.mechanical_status == "invalid"
    assert record.checks == {}
    assert stored["error"] == {
        "stage": "preflight",
        "message": "namespace unavailable",
    }
    validate_record(stored)


def test_public_record_uses_the_selected_agent(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        agent=SUBSTITUTE_AGENT,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )

    record = _recorded(attempt)

    assert record.agent.name == "deterministic-substitute"
    assert record.agent.model == "none"
    assert record.model == "satyrn-local/qwen3.8-27b"


def test_a_valid_record_keeps_the_same_selected_model_in_both_fields(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )

    record = _recorded(attempt)
    stored = stored_record(attempt)

    assert record.model == "satyrn-local/qwen3.8-27b"
    assert record.agent.model == record.model
    assert stored["model"] == object_value(stored["agent"])["model"]
    validate_record(stored)


def test_a_substitute_record_keeps_its_agent_model_value(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        agent=SUBSTITUTE_AGENT,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )

    record = _recorded(attempt)

    assert record.agent.name == "deterministic-substitute"
    assert record.agent.model == "none"
    assert record.model == "satyrn-local/qwen3.8-27b"


def test_a_pi_record_whose_agent_model_differs_is_rejected(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    attempt.agent = replace(attempt.agent, model="satyrn-local/other-model")

    with pytest.raises(ValueError, match=r"agent\.model") as caught:
        _recorded(attempt)

    assert "satyrn-local/other-model" in str(caught.value)
    assert not (attempt.artifacts / "result.json").exists()


def test_the_record_accepts_legal_posix_backslash_and_newline_names(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    backslash = "back\\slash.html"
    newline = "line\nbreak.html"
    (attempt.workspace / backslash).write_text("created")
    (attempt.workspace / newline).write_text("created")

    record = _recorded(attempt)
    stored = stored_record(attempt)

    assert set(record.layout.created) == {backslash, newline}
    validate_record(stored)


def test_the_record_carries_the_trial_metrics(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (attempt.artifacts / "agent.trace.jsonl").write_text('{"type": "turn_end"}\n')
    (attempt.artifacts / "inference.stdout.log").write_text(METRICS_INFERENCE)

    record = _recorded(attempt)
    stored = stored_record(attempt)

    assert record.metrics.trace == "measured"
    assert record.metrics.turns == 1
    assert record.metrics.tool_calls == 0
    assert record.metrics.tokens == "missing"
    budget = record.metrics.budget
    assert isinstance(budget, BudgetPeak)
    assert budget.peak_prompt_tokens == 354
    metrics = object_value(stored["metrics"])
    stored_budget = object_value(metrics["budget"])
    assert metrics["trace"] == "measured"
    assert metrics["turns"] == 1
    assert stored_budget["peak_prompt_tokens"] == 354


def test_a_malformed_non_final_trace_line_still_writes_the_record(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    """An unreadable trace writes a record and reports missing metrics.

    The record tells the reader that the trace could not be measured. It must
    not claim that the trial showed no activity.
    """
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (attempt.artifacts / "agent.trace.jsonl").write_text(
        '{"type": "turn_end"}\n{not json}\n{"type": "turn_end"}\n'
    )

    record = _recorded(attempt)

    assert (attempt.artifacts / "result.json").is_file()
    assert record.metrics.turns == "missing"
    assert record.metrics.tool_calls == "missing"
    assert record.metrics.trace == "corrupt"


def test_a_corrupt_trace_is_distinguishable_from_an_absent_trace(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    """The record must say whether the trace was unreadable or absent.

    Issue #28 needs an explicit corruption signal. A reader of the record
    alone must be able to tell that the trace existed and could not be
    measured, and the trial stays mechanically valid either way.
    """
    absent = make_attempt(
        loaded_case,
        tmp_path / "absent",
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    corrupt = make_attempt(
        loaded_case,
        tmp_path / "corrupt",
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (corrupt.artifacts / "agent.trace.jsonl").write_text(
        '{"type": "turn_end"}\n{not json}\n{"type": "turn_end"}\n'
    )

    absent_record = _recorded(absent)
    corrupt_record = _recorded(corrupt)
    stored_corrupt = object_value(stored_record(corrupt)["metrics"])

    assert absent_record.metrics.trace == "missing"
    assert corrupt_record.metrics.trace == "corrupt"
    assert stored_corrupt["trace"] == "corrupt"
    assert corrupt_record.mechanical_status == "valid"
    assert corrupt_record.metrics.turns == "missing"


def test_invalid_utf8_trace_still_writes_the_public_record(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (attempt.artifacts / "agent.trace.jsonl").write_bytes(b"\xff\n")

    record = _recorded(attempt)

    assert (attempt.artifacts / "result.json").is_file()
    assert record.metrics.trace == "corrupt"
    assert record.metrics.turns == "missing"
    assert record.metrics.tool_calls == "missing"
    assert record.metrics.tokens == "missing"


def test_a_trace_read_error_still_writes_the_public_record(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (attempt.artifacts / "agent.trace.jsonl").write_text('{"type": "turn_end"}\n')
    original = Path.read_bytes

    def fail_trace_read(path: Path) -> bytes:
        if path.name == "agent.trace.jsonl":
            raise PermissionError("trace read denied")
        return original(path)

    with patch.object(Path, "read_bytes", fail_trace_read):
        record = _recorded(attempt)

    assert (attempt.artifacts / "result.json").is_file()
    assert record.metrics.trace == "corrupt"
    assert record.metrics.turns == "missing"
    assert record.metrics.tool_calls == "missing"


def test_a_partial_final_trace_line_does_not_stop_the_public_record(
    loaded_case: LoadedCase, tmp_path: Path
) -> None:
    attempt = make_attempt(
        loaded_case,
        tmp_path,
        grade=grade_with(CASE_CHECK),
        sandbox_metadata=sandbox_block(),
    )
    (attempt.artifacts / "agent.trace.jsonl").write_text(
        '{"type": "turn_end"}\n{"type": "turn_en'
    )

    record = _recorded(attempt)

    assert (attempt.artifacts / "result.json").is_file()
    assert record.metrics.turns == 1
    assert record.metrics.tool_calls == 0
