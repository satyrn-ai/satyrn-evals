"""Prepare, execute, grade, and record one trial of a loaded case."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from satyrn_evals.cases.model import (  # noqa: TC001 # Pydantic resolves it.
    CheckId,
)
from satyrn_evals.runtime.grade import (
    SANDBOX_FAILURE_EXIT_CODE,
    TIMEOUT_EXIT_CODE,
    LayoutReport,
    build_check_results,
    check_exit_kind,
    layout_report,
    pristine_map,
)
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.record import (
    AgentBlock,
    ArtifactsBlock,
    CheckOutcome,
    ErrorBlock,
    PublicRecord,
    TimingBlock,
    write_record,
)
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.sandbox.agent import PI_AGENT, AgentSpec, agent_for_model
from satyrn_evals.sandbox.pi_config import pi_model_id
from satyrn_evals.sandbox.transfer import copy_declared_tree

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.cases.model import (
        EngineName,
        Sha256Hex,
    )
    from satyrn_evals.runtime.config import EngineConfig
    from satyrn_evals.runtime.record import (
        CheckStatus,
        ErrorStage,
        MechanicalStatus,
        OutcomeReason,
        SandboxMetadata,
        Status,
    )
    from satyrn_evals.runtime.sandbox import InternalStage
    from satyrn_evals.sandbox.model_profile import ModelProfile
    from satyrn_evals.sandbox.process import CommandResult
    from satyrn_evals.sandbox.provider import SandboxProvider


class GradeBlock(BaseModel):
    """The outcome of every expected check, and whether all of them passed."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    checks: dict[CheckId, CheckOutcome]
    all_passed: bool


@dataclass
class Attempt:
    """One mutable trial below the run root. The stages write to it."""

    engine: EngineName
    config: EngineConfig
    case: LoadedCase
    run_id: str
    workspace: Path
    artifacts: Path
    pristine: dict[str, Sha256Hex]
    started_at: datetime | None = None
    finished_at: datetime | None = None
    agent_exit_code: int | None = None
    agent_timed_out: bool = False
    outcome_reason: OutcomeReason | None = None
    grade: GradeBlock | None = None
    sandbox: AttemptSandbox | None = None
    sandbox_metadata: SandboxMetadata | None = None
    error: ErrorBlock | None = None
    grader_started: bool = False
    agent: AgentSpec = PI_AGENT


_PUBLIC_STAGES: dict[InternalStage, ErrorStage] = {
    "preflight": "preflight",
    "proxy": "proxy",
    "hardware": "hardware",
    "agent": "agent",
    "verifier": "verifier",
    "cleanup": "cleanup",
}
"""The public stage of each internal stage.

The proxy stage names the process that the agent phase served through, so an
operator does not read a proxy fault as a host or GPU fault.
"""

MECHANICAL_FAILURES: frozenset[ErrorStage] = frozenset(
    {"preflight", "hardware", "proxy", "cleanup", "verifier", "engine"}
)
"""The fault stages that make a trial a mechanical failure, not a result."""


def error_block_for(error: AttemptStageError) -> ErrorBlock:
    """Return the public fault block for one internal stage fault."""
    return ErrorBlock(stage=_PUBLIC_STAGES[error.stage], message=str(error))


PARSER_ERROR_MARKER: str = "model response ended with parser_error"
"""The agent stderr text of a terminal model parser error."""

REQUEST_LIMIT_MARKER: str = "exceed the request_limit of"
"""The agent stderr text of a model request budget exhaustion."""


def _timeout_message(timeout_seconds: float) -> str:
    """Return the deadline diagnostic for one agent timeout."""
    return f"Agent command timed out after {timeout_seconds:g} seconds"


def _stderr_lines(path: Path) -> list[str]:
    """Return the last non-empty lines of an agent stderr log."""
    try:
        text = path.read_text(encoding="utf-8", errors="replace")
    except OSError:
        return []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    return lines[-200:]


def _agent_outcome(
    result: CommandResult,
    *,
    timeout_seconds: float,
    stderr_lines: list[str],
) -> tuple[OutcomeReason | None, ErrorBlock | None]:
    """Return the outcome reason and agent fault block for one command result."""
    if result.timed_out or result.exit_code == TIMEOUT_EXIT_CODE:
        message = _timeout_message(timeout_seconds)
        if result.cleanup_error is not None:
            message = f"{message}. Cleanup error: {result.cleanup_error}"
        return "timeout", ErrorBlock(stage="stopped", message=message)
    if (
        result.exit_code == 1
        and result.cleanup_error is None
        and result.error_stage is None
    ):
        for line in reversed(stderr_lines):
            if PARSER_ERROR_MARKER in line:
                return "parser_error", ErrorBlock(stage="agent", message=line)
            if REQUEST_LIMIT_MARKER in line:
                return "request_limit", ErrorBlock(stage="agent", message=line)
    if result.cleanup_error is not None and result.error_stage is None:
        return None, ErrorBlock(stage="cleanup", message=result.cleanup_error)
    return None, None


def _validated_profile_bytes(model_profile: ModelProfile) -> bytes:
    """Return the profile bytes, refusing a source change after the load."""
    source_bytes = model_profile.source_path.read_bytes()
    actual = hashlib.sha256(source_bytes).hexdigest()
    if actual != model_profile.profile_sha256:
        raise ValueError(
            "model profile changed after load: "
            f"expected {model_profile.profile_sha256}, got {actual}"
        )
    return source_bytes


def prepare_attempt(
    engine: EngineName,
    config: EngineConfig,
    case: LoadedCase,
    agent: AgentSpec = PI_AGENT,
) -> Attempt:
    """Copy the case workspace and write the trial inputs below the run root."""
    effective_agent = agent_for_model(config.model_profile.settings, agent)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{engine}-{stamp}-{uuid.uuid4().hex[:6]}"
    workspace = config.run_root / "workspaces" / run_id
    artifacts = config.run_root / "runs" / run_id
    artifacts.mkdir(parents=True)
    copy_declared_tree(case.workspace, workspace)
    pristine = pristine_map(workspace)
    (artifacts / "instruction.md").write_text(case.instruction + "\n")
    if len(case.prompts) > 1:
        prompt_dir = artifacts / "prompts"
        prompt_dir.mkdir()
        for index, prompt in enumerate(case.prompts, start=1):
            (prompt_dir / f"{index:02d}.md").write_text(prompt + "\n")
    (artifacts / "pristine.json").write_text(json.dumps(pristine, indent=2) + "\n")
    (artifacts / "model-profile.json").write_bytes(
        _validated_profile_bytes(config.model_profile)
    )
    (artifacts / "agent-config.json").write_text(
        json.dumps(
            {
                **effective_agent.metadata(),
                "session": "sequence" if len(case.prompts) > 1 else "disabled",
                "timeout_seconds": effective_agent.timeout_seconds,
                "command_sha256": effective_agent.digest(),
            },
            indent=2,
        )
        + "\n"
    )
    return Attempt(
        engine=engine,
        config=config,
        case=case,
        run_id=run_id,
        workspace=workspace,
        artifacts=artifacts,
        pristine=pristine,
        agent=effective_agent,
    )


async def run_agent_async(attempt: Attempt, provider: SandboxProvider) -> None:
    """Start the sandbox and run the agent in the copied workspace."""
    attempt.started_at = datetime.now(UTC)
    if attempt.sandbox is None:
        attempt.sandbox = AttemptSandbox(attempt, provider)
    await attempt.sandbox.start()
    result = await attempt.sandbox.run_agent(attempt.case.prompts)
    attempt.agent_exit_code = result.exit_code
    attempt.agent_timed_out = result.timed_out or result.exit_code == TIMEOUT_EXIT_CODE
    stderr_path = attempt.artifacts / "agent.stderr.log"
    stderr_lines = _stderr_lines(stderr_path) if stderr_path.is_file() else []
    outcome_reason, command_error = _agent_outcome(
        result,
        timeout_seconds=attempt.agent.timeout_seconds,
        stderr_lines=stderr_lines,
    )
    attempt.outcome_reason = outcome_reason
    if command_error is not None and attempt.error is None:
        # Record the command fault before cleanup so a later close fault cannot replace it.
        attempt.error = command_error


def empty_grade() -> GradeBlock:
    """Return the grade block of a trial that ran no grader check."""
    return GradeBlock(checks={}, all_passed=False)


async def grade_attempt_async(attempt: Attempt, provider: SandboxProvider) -> None:
    """Run every expected check in the sandbox and record its outcome."""
    if attempt.sandbox is None:
        attempt.sandbox = AttemptSandbox(attempt, provider)
    attempt.grader_started = True
    exit_codes: dict[CheckId, int | None] = {}
    for index, node_id in enumerate(attempt.case.expected_checks, start=1):
        result = await attempt.sandbox.run_grader(node_id, index)
        exit_codes[node_id] = result.exit_code
    results = build_check_results(attempt.case.expected_checks, exit_codes)
    checks = {
        result.id: CheckOutcome(status=result.status, exit_code=result.exit_code)
        for result in results
    }
    attempt.grade = GradeBlock(
        checks=checks,
        all_passed=all(result.status == "passed" for result in results),
    )
    (attempt.artifacts / "grader.json").write_text(
        attempt.grade.model_dump_json(indent=2) + "\n"
    )


def check_status_for(grade: GradeBlock) -> CheckStatus:
    """Report the outcome of the graded checks only."""
    if not grade.checks:
        return "incomplete"
    return "passed" if grade.all_passed else "failed"


def status_for(  # noqa: PLR0911 - the status rules are one ordered table
    agent_exit_code: int | None,
    grade: GradeBlock,
    error: ErrorBlock | None = None,
) -> Status:
    """Report the trial outcome from the sandbox, the agent, and the checks."""
    stage = error.stage if error is not None else None
    if stage in {"preflight", "hardware", "proxy", "cleanup"}:
        return "sandbox_failed"
    exit_codes = [check.exit_code for check in grade.checks.values()]
    if (
        stage == "stopped"
        or agent_exit_code == TIMEOUT_EXIT_CODE
        or TIMEOUT_EXIT_CODE in exit_codes
    ):
        return "stopped"
    if (
        agent_exit_code == SANDBOX_FAILURE_EXIT_CODE
        or SANDBOX_FAILURE_EXIT_CODE in exit_codes
    ):
        return "sandbox_failed"
    if stage == "verifier":
        return "grader_failed"
    if stage == "agent" or agent_exit_code not in {0, None}:
        return "agent_failed"
    if stage == "engine":
        return "engine_failed"
    if any(
        code is not None and check_exit_kind(code) == "infrastructure"
        for code in exit_codes
    ):
        return "grader_failed"
    return "passed" if grade.all_passed and grade.checks else "failed"


def mechanical_status_for(  # noqa: PLR0913 - the status rule reads the full trial state
    agent_exit_code: int | None,
    grade: GradeBlock,
    expected_checks: tuple[CheckId, ...],
    error: ErrorBlock | None = None,
    sandbox_metadata: SandboxMetadata | None = None,
    *,
    outcome_reason: OutcomeReason | None = None,
) -> MechanicalStatus:
    """Report what the sandbox and the harness did, apart from the result.

    A valid trial shows that the engine and the sandbox completed. It says
    nothing about the quality of the code the agent wrote. A model parser
    error or request-limit exit is a model outcome, not a harness fault.
    """
    stage = error.stage if error is not None else None
    if stage in MECHANICAL_FAILURES:
        return "invalid"
    model_exit = (
        outcome_reason in {"parser_error", "request_limit"} and agent_exit_code == 1
    )
    if agent_exit_code not in {0, None} and not model_exit:
        return "invalid"
    exit_codes = [check.exit_code for check in grade.checks.values()]
    if any(
        code is not None and check_exit_kind(code) == "infrastructure"
        for code in exit_codes
    ):
        return "invalid"
    if len(grade.checks) != len(expected_checks):
        return "invalid"
    if sandbox_metadata is not None and not sandbox_metadata.cleanup.complete:
        return "invalid"
    return "valid"


async def close_attempt(attempt: Attempt) -> None:
    """Close the sandbox and publish the metadata that it reports.

    The production caller records the primary stage fault on the attempt
    before this call, so a cleanup fault cannot replace it. The code below
    keeps that first fault when the sandbox reports a cleanup error.
    """
    if attempt.sandbox is None:
        return
    try:
        await attempt.sandbox.close()
    except AttemptStageError as error:
        # The sandbox metadata holds the cleanup fault. Keep the first fault
        # as the primary result, so cleanup cannot change the public status.
        if attempt.error is None:
            attempt.error = error_block_for(error)
    finally:
        attempt.sandbox_metadata = attempt.sandbox.metadata()


def write_public_record(attempt: Attempt) -> PublicRecord:
    """Write the one public record of the trial below its artifacts."""
    if attempt.sandbox_metadata is None:
        raise ValueError("Sandbox metadata is required for a public record")
    if attempt.grade is None:
        attempt.grade = empty_grade()
    finished_at = datetime.now(UTC)
    attempt.finished_at = finished_at
    started = attempt.started_at or finished_at
    layout = (
        layout_report(attempt.workspace, attempt.pristine, attempt.case.layout)
        if attempt.workspace.exists()
        else LayoutReport(created=(), modified=(), out_of_layout=())
    )
    agent = attempt.agent.metadata()
    error = attempt.error
    outcome_reason = attempt.outcome_reason
    if outcome_reason is None and (
        attempt.agent_timed_out or attempt.agent_exit_code == TIMEOUT_EXIT_CODE
    ):
        outcome_reason = "timeout"
    if error is None and outcome_reason == "timeout":
        error = ErrorBlock(
            stage="stopped",
            message=_timeout_message(attempt.agent.timeout_seconds),
        )
    record = PublicRecord(
        schema_version=5,
        case=attempt.case.spec.id,
        case_sha256=attempt.case.sha256,
        engine=attempt.engine,
        run_id=attempt.run_id,
        status=status_for(attempt.agent_exit_code, attempt.grade, error),
        mechanical_status=mechanical_status_for(
            attempt.agent_exit_code,
            attempt.grade,
            attempt.case.expected_checks,
            error,
            attempt.sandbox_metadata,
            outcome_reason=outcome_reason,
        ),
        check_status=check_status_for(attempt.grade),
        agent=AgentBlock(
            name=agent["name"],
            version=agent["version"],
            model=agent["model"],
            reasoning=agent["reasoning"],
        ),
        model=pi_model_id(attempt.config.model_profile.settings),
        model_sha256=attempt.config.model_profile.settings.sha256,
        agent_exit_code=attempt.agent_exit_code,
        checks=attempt.grade.checks,
        layout=layout,
        sandbox=attempt.sandbox_metadata,
        artifacts=ArtifactsBlock(
            root=f"runs/{attempt.run_id}",
            trace="agent.trace.jsonl",
            stderr="agent.stderr.log",
            grader="grader.json",
            model_profile="model-profile.json",
        ),
        timing=TimingBlock(
            started_at=started.isoformat(),
            finished_at=finished_at.isoformat(),
            duration_seconds=(finished_at - started).total_seconds(),
        ),
        metrics=run_metrics(
            attempt.artifacts,
            context_window=attempt.config.model_profile.settings.context_window,
        ),
        outcome_reason=outcome_reason,
        error=error,
    )
    write_record(record, attempt.artifacts / "result.json")
    return record
