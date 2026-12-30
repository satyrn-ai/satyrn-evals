"""Prove the arm comparison report over trial records."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

import pytest

from satyrn_evals.cli import main
from satyrn_evals.runtime.grade import LayoutReport
from satyrn_evals.runtime.metrics import Compactions, RunMetrics
from satyrn_evals.runtime.record import (
    AgentBlock,
    ArtifactsBlock,
    CheckOutcome,
    MechanicalStatus,
    OutcomeReason,
    PublicRecord,
    Status,
    TimingBlock,
    write_record,
)
from satyrn_evals.runtime.report import build_report
from tests.attempt_helpers import sandbox_block

CASE = "agentclinic-01-home-page"
CHECK_ONE = "grader_tests/test_phase1_home.py::test_home_returns_200_and_tagline"
CHECK_TWO = "grader_tests/test_phase1_home.py::test_home_has_html5_doctype"


def _record(
    run_id: str,
    *,
    case: str = CASE,
    case_sha256: str = "a" * 64,
    model: str = "satyrn-local/qwen3.8-27b",
    model_sha256: str = "1" * 64,
    profile_sha256: str = "2" * 64,
    host_sha256: str = "3" * 64,
    status: Status = "passed",
    mechanical_status: MechanicalStatus = "valid",
    checks: dict[str, Literal["passed", "failed"]] | None = None,
    duration: float = 1.0,
    agent_exit_code: int | None = None,
    outcome_reason: OutcomeReason | None = None,
) -> PublicRecord:
    selected_checks = (
        {CHECK_ONE: "passed", CHECK_TWO: "passed"} if checks is None else checks
    )
    return PublicRecord(
        schema_version=5,
        case=case,
        case_sha256=case_sha256,
        engine="pydantic-evals",
        run_id=run_id,
        status=status,
        mechanical_status=mechanical_status,
        check_status="passed" if status == "passed" else "failed",
        agent=AgentBlock(
            name="pi",
            version="1.10.0",
            model=model,
            reasoning="off",
        ),
        model=model,
        model_sha256=model_sha256,
        agent_exit_code=(
            agent_exit_code
            if agent_exit_code is not None
            else (0 if mechanical_status == "valid" else 125)
        ),
        outcome_reason=outcome_reason,
        checks={
            check_id: CheckOutcome(status=check_status, exit_code=0)
            for check_id, check_status in selected_checks.items()
        },
        layout=LayoutReport(created=(), modified=(), out_of_layout=()),
        sandbox=sandbox_block().model_copy(
            update={
                "model_profile_sha256": profile_sha256,
                "host_profile_sha256": host_sha256,
            }
        ),
        artifacts=ArtifactsBlock(
            root=f"runs/{run_id}",
            trace="agent.trace.jsonl",
            stderr="agent.stderr.log",
            grader="grader.json",
            model_profile="model-profile.json",
        ),
        timing=TimingBlock(
            started_at="2026-12-25T00:00:00+00:00",
            finished_at="2026-12-25T00:00:01+00:00",
            duration_seconds=duration,
        ),
        metrics=RunMetrics(
            trace="measured",
            turns=1,
            tool_calls=0,
            failed_tool_calls=0,
            tokens="missing",
            tokens_per_second="missing",
            budget="missing",
            compactions=Compactions(count=0, exercised=False),
        ),
    )


def _write(root: Path, record: PublicRecord) -> None:
    path = root / "runs" / record.run_id / "result.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    write_record(record, path)


def test_report_groups_arms_repeats_and_checks(tmp_path: Path) -> None:
    root = tmp_path / "run-root"
    arm_a_passed = _record(
        "run-a-1",
        model="satyrn-local/qwen3.8-27b",
        model_sha256="1" * 64,
        profile_sha256="2" * 64,
        duration=1.0,
    )
    arm_a_failed = _record(
        "run-a-2",
        model="satyrn-local/qwen3.8-27b",
        model_sha256="1" * 64,
        profile_sha256="2" * 64,
        status="failed",
        checks={CHECK_ONE: "passed", CHECK_TWO: "failed"},
        duration=3.0,
    )
    arm_b_passed = _record(
        "run-b-1",
        model="satyrn-local/other-model",
        model_sha256="4" * 64,
        profile_sha256="5" * 64,
        duration=2.0,
    )
    arm_b_invalid = _record(
        "run-b-2",
        model="satyrn-local/other-model",
        model_sha256="4" * 64,
        profile_sha256="5" * 64,
        status="sandbox_failed",
        mechanical_status="invalid",
        checks={},
        duration=9.0,
    )
    for record in (arm_a_passed, arm_a_failed, arm_b_passed, arm_b_invalid):
        _write(root, record)

    report = build_report(root)

    assert report.record_count == 4
    assert len(report.cases) == 1
    case = report.cases[0]
    assert case.case == CASE
    assert case.case_sha256 == "a" * 64
    arms = {arm.model: arm for arm in case.arms}
    arm_a = arms["satyrn-local/qwen3.8-27b"]
    assert arm_a.trials == 2
    assert arm_a.valid_trials == 2
    assert arm_a.invalid_trials == 0
    assert arm_a.passed_trials == 1
    assert arm_a.failed_trials == 1
    assert arm_a.pass_rate == 0.5
    assert arm_a.mean_duration_seconds == 2.0
    assert arm_a.checks[CHECK_ONE].pass_rate == 1.0
    assert arm_a.checks[CHECK_TWO].pass_rate == 0.5
    arm_b = arms["satyrn-local/other-model"]
    assert arm_b.trials == 2
    assert arm_b.valid_trials == 1
    assert arm_b.invalid_trials == 1
    assert arm_b.pass_rate == 1.0
    assert arm_b.mean_duration_seconds == 2.0
    assert arm_b.checks[CHECK_TWO].pass_rate == 1.0
    assert case.ranking == (arm_b.arm_id, arm_a.arm_id)
    assert case.best_observed == (arm_b.arm_id,)


def test_report_groups_case_versions_by_hash(tmp_path: Path) -> None:
    root = tmp_path / "run-root"
    arm_a_v1 = _record(
        "run-a-v1",
        case_sha256="a" * 64,
        model="satyrn-local/model-a",
        model_sha256="1" * 64,
        status="failed",
        checks={CHECK_ONE: "passed", CHECK_TWO: "failed"},
    )
    arm_b_v1 = _record(
        "run-b-v1",
        case_sha256="a" * 64,
        model="satyrn-local/model-b",
        model_sha256="4" * 64,
    )
    arm_a_v2 = _record(
        "run-a-v2",
        case_sha256="b" * 64,
        model="satyrn-local/model-a",
        model_sha256="1" * 64,
    )
    for record in (arm_b_v1, arm_a_v2, arm_a_v1):
        _write(root, record)

    report = build_report(root)

    assert report.record_count == 3
    assert len(report.cases) == 2
    first, second = report.cases
    assert first.case == CASE
    assert first.case_sha256 == "a" * 64
    first_arms = {arm.model: arm for arm in first.arms}
    assert set(first_arms) == {"satyrn-local/model-a", "satyrn-local/model-b"}
    assert first_arms["satyrn-local/model-a"].pass_rate == 0.0
    assert first_arms["satyrn-local/model-b"].pass_rate == 1.0
    assert first.best_observed == (first_arms["satyrn-local/model-b"].arm_id,)
    assert second.case == CASE
    assert second.case_sha256 == "b" * 64
    assert len(second.arms) == 1
    assert second.arms[0].model == "satyrn-local/model-a"
    assert second.arms[0].pass_rate == 1.0
    assert second.best_observed == (second.arms[0].arm_id,)


def test_report_refuses_a_run_root_without_records(tmp_path: Path) -> None:
    (tmp_path / "runs").mkdir()
    with pytest.raises(ValueError, match=r"No result\.json records"):
        build_report(tmp_path)


def test_report_best_observed_for_tie_and_no_valid_trials(tmp_path: Path) -> None:
    root = tmp_path / "run-root"
    _write(
        root,
        _record(
            "run-tie-a",
            case="alpha",
            model="satyrn-local/alpha",
            model_sha256="a" * 64,
            profile_sha256="b" * 64,
        ),
    )
    _write(
        root,
        _record(
            "run-tie-b",
            case="alpha",
            model="satyrn-local/beta",
            model_sha256="c" * 64,
            profile_sha256="d" * 64,
        ),
    )
    _write(
        root,
        _record(
            "run-invalid",
            case="beta",
            model="satyrn-local/gamma",
            model_sha256="e" * 64,
            profile_sha256="f" * 64,
            status="sandbox_failed",
            mechanical_status="invalid",
            checks={},
        ),
    )

    report = build_report(root)

    cases = {case.case: case for case in report.cases}
    assert cases["alpha"].best_observed == tuple(
        sorted(arm.arm_id for arm in cases["alpha"].arms)
    )
    assert len(cases["alpha"].best_observed) == 2
    assert cases["beta"].best_observed == ()


def test_report_best_observed_for_a_single_arm(tmp_path: Path) -> None:
    root = tmp_path / "run-root"
    _write(root, _record("run-one", model="satyrn-local/only"))

    case = build_report(root).cases[0]

    arm_id = case.arms[0].arm_id
    assert len(case.arms) == 1
    assert case.ranking == (arm_id,)
    assert case.best_observed == (arm_id,)


def test_report_publishes_fixed_sample_and_valid_only_rates_and_reasons(
    tmp_path: Path,
) -> None:
    root = tmp_path / "run-root"
    records = (
        _record("run-passed"),
        _record(
            "run-parser",
            status="agent_failed",
            mechanical_status="valid",
            agent_exit_code=1,
            outcome_reason="parser_error",
        ),
        _record(
            "run-timeout",
            status="stopped",
            mechanical_status="invalid",
            agent_exit_code=124,
            outcome_reason="timeout",
        ),
        _record(
            "run-sandbox",
            status="sandbox_failed",
            mechanical_status="invalid",
            agent_exit_code=125,
        ),
    )
    for record in records:
        _write(root, record)

    arm = build_report(root).cases[0].arms[0]

    assert arm.trials == 4
    assert arm.valid_trials == 2
    assert arm.invalid_trials == 2
    assert arm.passed_trials == 1
    assert arm.failed_trials == 1
    assert arm.pass_rate == 0.5
    assert arm.fixed_sample_pass_rate == 0.25
    assert arm.outcome_reasons == {"parser_error": 1, "timeout": 1}


def test_report_best_observed_tie_ignores_lower_ranking_keys(
    tmp_path: Path,
) -> None:
    root = tmp_path / "run-root"
    steady = _record(
        "run-steady",
        model="satyrn-local/steady",
        model_sha256="a" * 64,
        profile_sha256="b" * 64,
        duration=1.0,
    )
    slower = _record(
        "run-slower",
        model="satyrn-local/slower",
        model_sha256="c" * 64,
        profile_sha256="d" * 64,
        duration=4.0,
    )
    _write(root, steady)
    _write(root, slower)

    case = build_report(root).cases[0]

    arms = {arm.model: arm for arm in case.arms}
    assert case.best_observed == tuple(sorted(arm.arm_id for arm in case.arms))
    assert len(case.best_observed) == 2
    assert case.ranking == (
        arms["satyrn-local/steady"].arm_id,
        arms["satyrn-local/slower"].arm_id,
    )


def test_cli_report_prints_the_report_and_refuses_a_missing_or_invalid_record(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "run-root"
    _write(root, _record("run-one"))

    exit_code = main(["report", "--run-root", str(root)])
    assert exit_code == 0
    report = json.loads(capsys.readouterr().out)
    assert report["schema_version"] == 1
    assert report["record_count"] == 1
    assert report["cases"][0]["case"] == CASE

    missing = main(["report", "--run-root", str(tmp_path / "missing")])
    assert missing == 1
    assert "Run root holds no runs directory" in capsys.readouterr().err

    broken = tmp_path / "broken-root" / "runs" / "run-broken"
    broken.mkdir(parents=True)
    (broken / "result.json").write_text("{}")
    assert main(["report", "--run-root", str(tmp_path / "broken-root")]) == 1
    assert "Cannot read record" in capsys.readouterr().err
