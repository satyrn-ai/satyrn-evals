"""Prove the status and mechanical-status rules of one trial."""

from __future__ import annotations

import pytest

from satyrn_evals.runtime.attempt import (
    GradeBlock,
    error_block_for,
    mechanical_status_for,
    status_for,
)
from satyrn_evals.runtime.record import ErrorBlock, ErrorStage, Status
from satyrn_evals.runtime.sandbox import AttemptStageError
from tests.runtime.attempt_helpers import (
    CASE_CHECK,
    EMPTY_GRADE,
    grade_with,
    sandbox_block,
)


@pytest.mark.parametrize(
    ("agent_exit_code", "grade", "expected"),
    [
        (0, grade_with(CASE_CHECK), "passed"),
        (1, grade_with(CASE_CHECK), "agent_failed"),
        (124, grade_with(CASE_CHECK), "stopped"),
        (0, grade_with(CASE_CHECK, exit_code=1), "failed"),
        (0, grade_with(CASE_CHECK, exit_code=127), "grader_failed"),
        (0, grade_with(CASE_CHECK, exit_code=124), "stopped"),
    ],
)
def test_status_distinguishes_agent_grader_timeout_and_check_failures(
    agent_exit_code: int, grade: GradeBlock, expected: Status
) -> None:
    assert status_for(agent_exit_code, grade) == expected


@pytest.mark.parametrize("stage", ["preflight", "hardware", "cleanup"])
def test_sandbox_error_stages_share_public_status(stage: ErrorStage) -> None:
    error = ErrorBlock(stage=stage, message="sandbox stopped")

    assert status_for(None, EMPTY_GRADE, error) == "sandbox_failed"


def test_a_proxy_fault_keeps_its_own_public_stage() -> None:
    """A proxy fault is not a hardware fault.

    An operator who reads a hardware stage looks at the host and the GPU. The
    proxy stage names the process that the agent phase served through.
    """
    error = error_block_for(AttemptStageError("proxy", "proxy: startup failed"))

    assert error.stage == "proxy"
    assert error.message == "proxy: startup failed"
    assert status_for(None, EMPTY_GRADE, error) == "sandbox_failed"
    assert (
        mechanical_status_for(
            None,
            EMPTY_GRADE,
            (),
            error,
            sandbox_block(),
        )
        == "invalid"
    )


@pytest.mark.parametrize("stage", ["preflight", "hardware", "proxy", "cleanup"])
def test_a_sandbox_fault_reports_a_sandbox_failure(stage: ErrorStage) -> None:
    error = ErrorBlock(stage=stage, message="sandbox stopped")

    assert status_for(None, EMPTY_GRADE, error) == "sandbox_failed"


@pytest.mark.parametrize("exit_code", [2, 3, 4, 126, 127])
def test_any_check_exit_outside_zero_and_one_is_a_mechanical_fault(
    exit_code: int,
) -> None:
    assert (
        mechanical_status_for(
            0,
            grade_with(CASE_CHECK, exit_code=exit_code),
            (CASE_CHECK,),
            None,
            sandbox_block(),
        )
        == "invalid"
    )


@pytest.mark.parametrize("exit_code", [0, 1])
def test_a_check_pass_or_child_failure_stays_mechanically_valid(
    exit_code: int,
) -> None:
    assert (
        mechanical_status_for(
            0,
            grade_with(CASE_CHECK, exit_code=exit_code),
            (CASE_CHECK,),
            None,
            sandbox_block(),
        )
        == "valid"
    )
