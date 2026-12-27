"""Compare trial records into an arm matrix and a descriptive decision report."""

from __future__ import annotations

import hashlib
import json
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from satyrn_evals.runtime.json import read_json
from satyrn_evals.runtime.record import AgentBlock, PublicRecord

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

REPORT_SCHEMA_VERSION: int = 1
"""The report document schema version."""


class CheckSummary(BaseModel):
    """The pass and fail counts for one check in one arm."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    passed: int
    failed: int
    pass_rate: float | None


class ArmSummary(BaseModel):
    """The repeated-trial summary for one arm and one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    arm_id: str
    arm: str | None = None
    effective_configuration_sha256: str | None = None
    model: str
    model_sha256: str
    model_profile_sha256: str
    host_profile_sha256: str
    agent: AgentBlock
    trials: int
    valid_trials: int
    invalid_trials: int
    passed_trials: int
    failed_trials: int
    pass_rate: float | None
    mean_duration_seconds: float | None
    checks: dict[str, CheckSummary]


class Decision(BaseModel):
    """The descriptive leader decision for one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["leader", "tie", "inconclusive"]
    leaders: tuple[str, ...]


class CaseReport(BaseModel):
    """The arm matrix and decision for one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case: str
    case_sha256: str
    arms: tuple[ArmSummary, ...]
    ranking: tuple[str, ...]
    decision: Decision


class ComparisonReport(BaseModel):
    """The complete arm matrix and decision report for one run root."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    schema_version: int
    run_root: str
    record_count: int
    cases: tuple[CaseReport, ...]


def _arm_fields(record: PublicRecord) -> dict[str, object]:
    return {
        "agent": record.agent.model_dump(mode="json"),
        "configuration": record.configuration.model_dump(mode="json"),
        "host_profile_sha256": record.sandbox.host_profile_sha256,
        "model": record.model,
        "model_profile_sha256": record.sandbox.model_profile_sha256,
        "model_sha256": record.model_sha256,
    }


def _arm_id(record: PublicRecord) -> str:
    payload = json.dumps(_arm_fields(record), sort_keys=True).encode()
    return hashlib.sha256(payload).hexdigest()[:16]


def _record_paths(run_root: Path) -> tuple[Path, ...]:
    runs = run_root / "runs"
    if not runs.is_dir():
        raise ValueError(f"Run root holds no runs directory: {run_root}")
    paths = tuple(
        sorted(
            child / "result.json"
            for child in runs.iterdir()
            if child.is_dir() and (child / "result.json").is_file()
        )
    )
    if not paths:
        raise ValueError(f"No result.json records found below {run_root}")
    return paths


def load_records(paths: Sequence[Path]) -> tuple[PublicRecord, ...]:
    """Read and validate every result record below one run root."""
    records: list[PublicRecord] = []
    for path in paths:
        try:
            records.append(PublicRecord.model_validate(read_json(path)))
        except Exception as error:
            raise ValueError(f"Cannot read record {path}: {error}") from error
    return tuple(records)


def _summarize_arm(records: Sequence[PublicRecord], arm_id: str) -> ArmSummary:
    first = records[0]
    valid = [record for record in records if record.mechanical_status == "valid"]
    invalid = len(records) - len(valid)
    passed = sum(1 for record in valid if record.status == "passed")
    failed = len(valid) - passed
    pass_rate = passed / len(valid) if valid else None
    mean_duration = (
        sum(record.timing.duration_seconds for record in valid) / len(valid)
        if valid
        else None
    )
    check_ids = sorted({check_id for record in records for check_id in record.checks})
    checks: dict[str, CheckSummary] = {}
    for check_id in check_ids:
        check_passed = 0
        check_failed = 0
        for record in valid:
            outcome = record.checks.get(check_id)
            if outcome is not None and outcome.status == "passed":
                check_passed += 1
            else:
                check_failed += 1
        total = check_passed + check_failed
        checks[check_id] = CheckSummary(
            passed=check_passed,
            failed=check_failed,
            pass_rate=check_passed / total if total else None,
        )
    return ArmSummary(
        arm_id=arm_id,
        arm=first.configuration.arm,
        effective_configuration_sha256=first.configuration.effective_sha256,
        model=first.model,
        model_sha256=first.model_sha256,
        model_profile_sha256=first.sandbox.model_profile_sha256,
        host_profile_sha256=first.sandbox.host_profile_sha256,
        agent=first.agent,
        trials=len(records),
        valid_trials=len(valid),
        invalid_trials=invalid,
        passed_trials=passed,
        failed_trials=failed,
        pass_rate=pass_rate,
        mean_duration_seconds=mean_duration,
        checks=checks,
    )


def _rank_key(arm: ArmSummary) -> tuple[float, int, float, str]:
    return (
        -(arm.pass_rate if arm.pass_rate is not None else -1.0),
        arm.invalid_trials,
        arm.mean_duration_seconds
        if arm.mean_duration_seconds is not None
        else float("inf"),
        arm.arm_id,
    )


def _decision(arms: Sequence[ArmSummary]) -> Decision:
    rates = [(arm.pass_rate, arm.arm_id) for arm in arms if arm.pass_rate is not None]
    if not rates:
        return Decision(status="inconclusive", leaders=())
    best = max(rate for rate, _ in rates)
    leaders = tuple(sorted(arm_id for rate, arm_id in rates if rate == best))
    return Decision(
        status="leader" if len(leaders) == 1 else "tie",
        leaders=leaders,
    )


def build_report(run_root: Path) -> ComparisonReport:
    """Build one arm matrix and descriptive decision report from a run root."""
    records = load_records(_record_paths(run_root))
    by_case: dict[str, dict[str, list[PublicRecord]]] = {}
    for record in records:
        by_case.setdefault(record.case, {}).setdefault(_arm_id(record), []).append(
            record
        )
    cases: list[CaseReport] = []
    for case_id in sorted(by_case):
        arms_records = by_case[case_id]
        all_records = [record for group in arms_records.values() for record in group]
        hashes = {record.case_sha256 for record in all_records}
        if len(hashes) != 1:
            raise ValueError(
                f"Case {case_id} has more than one content hash: "
                + ", ".join(sorted(hashes))
            )
        arms = [
            _summarize_arm(group, arm_id)
            for arm_id, group in sorted(arms_records.items())
        ]
        ranked = tuple(sorted(arms, key=_rank_key))
        cases.append(
            CaseReport(
                case=case_id,
                case_sha256=all_records[0].case_sha256,
                arms=tuple(arms),
                ranking=tuple(arm.arm_id for arm in ranked),
                decision=_decision(arms),
            )
        )
    return ComparisonReport(
        schema_version=REPORT_SCHEMA_VERSION,
        run_root=str(run_root),
        record_count=len(records),
        cases=tuple(cases),
    )
