"""Prepare, execute, grade, and record one trial of a loaded case."""

from __future__ import annotations

import hashlib
import json
import uuid
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from typing import TYPE_CHECKING

from pydantic import BaseModel, ConfigDict

from satyrn_evals.cases.acceptance import (
    MANIFEST_FILENAME,
    manifest_bytes,
    manifest_sha256,
)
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
    map_sha256,
    pristine_map,
    workspace_sha256,
)
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.record import (
    AgentBlock,
    ArtifactsBlock,
    CheckOutcome,
    ConfigurationBlock,
    ErrorBlock,
    PublicRecord,
    RuntimeConfigurationBlock,
    TimingBlock,
    WorkspaceDigestsBlock,
    write_record,
)
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    AgentInputs,
    AgentSpec,
    acceptance_verification_config,
    agent_for_model,
    completion_followups_config,
)
from satyrn_evals.sandbox.pi_config import pi_model_id
from satyrn_evals.sandbox.satyrn_agent_trace import (
    read_satyrn_agent_effective_configuration,
)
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
    outcome_reason: OutcomeReason | None = None
    grade: GradeBlock | None = None
    sandbox: AttemptSandbox | None = None
    sandbox_metadata: SandboxMetadata | None = None
    error: ErrorBlock | None = None
    grader_started: bool = False
    agent: AgentSpec = PI_AGENT
    workspace_launch_sha256: Sha256Hex | None = None
    arm: str | None = None
    command_sha256: Sha256Hex | None = None
    inputs_sha256: Sha256Hex | None = None
    prompts: tuple[str, ...] | None = None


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


def _input_digests(case: LoadedCase) -> dict[str, dict[str, str]]:
    """Return content digests for declared extensions, skills, and system prefix."""

    def digest_path(path: Path) -> str:
        digest = hashlib.sha256()
        if path.is_dir():
            for child in sorted(item for item in path.rglob("*") if item.is_file()):
                digest.update(child.relative_to(path).as_posix().encode())
                digest.update(b"\0")
                digest.update(child.read_bytes())
        else:
            digest.update(path.read_bytes())
        return digest.hexdigest()

    digests = {
        "extensions": {
            relative: digest_path(case.workspace / relative)
            for relative in case.extensions
        },
        "skills": {
            relative: digest_path(case.workspace / relative) for relative in case.skills
        },
    }
    if case.system_prefix is not None:
        digests["system_prefix"] = {
            "sha256": hashlib.sha256(case.system_prefix.encode()).hexdigest()
        }
    if case.acceptance_file is not None and case.acceptance_sha256 is not None:
        digests["acceptance"] = {
            case.acceptance_file: case.acceptance_sha256,
        }
    if case.acceptance_steps:
        digests["acceptance_steps"] = {
            step.file: step.sha256 for step in case.acceptance_steps
        }
        digests["acceptance_manifest"] = {
            "sha256": manifest_sha256(case.acceptance_steps),
        }
    return digests


def _inputs_sha256(input_digests: dict[str, dict[str, str]]) -> str:
    """Return one content digest over the declared input paths and digests."""
    content = json.dumps(input_digests, sort_keys=True).encode()
    return hashlib.sha256(content).hexdigest()


def _model_argument_shape(
    effective_agent: AgentSpec, config: EngineConfig
) -> tuple[str, ...]:
    """Return the model arguments that the harness adds to the agent command."""
    if effective_agent.toolchain != SATYRN_AGENT.toolchain:
        return ()
    return (
        "--model",
        "<model-profile>",
        "--ctx",
        str(config.model_profile.settings.context_window),
    )


def _runtime_configuration(attempt: Attempt) -> RuntimeConfigurationBlock | None:
    """Return the runtime settings that the agent reported, with trial overrides."""
    if attempt.agent.toolchain != SATYRN_AGENT.toolchain:
        return None
    state_root = attempt.artifacts / "pi" / SATYRN_AGENT.toolchain
    try:
        raw = read_satyrn_agent_effective_configuration(state_root)
    except OSError, ValueError:
        return None
    overrides: dict[str, int] = {}
    if attempt.config.prompt_limit is not None:
        overrides["prompt_limit"] = attempt.config.prompt_limit
    if attempt.config.request_limit is not None:
        overrides["request_limit"] = attempt.config.request_limit
    if attempt.config.timeout_seconds is not None:
        overrides["timeout_seconds"] = attempt.config.timeout_seconds
    if raw is None:
        if not overrides:
            return None
        return RuntimeConfigurationBlock(
            prompt_limit=attempt.config.prompt_limit,
            request_limit=attempt.config.request_limit,
            timeout_seconds=attempt.config.timeout_seconds,
        )
    runtime = RuntimeConfigurationBlock.model_validate(raw)
    return runtime.model_copy(update=overrides) if overrides else runtime


def _effective_configuration_sha256(
    attempt: Attempt,
    runtime: RuntimeConfigurationBlock | None,
    capability_ids: tuple[str, ...] | None,
) -> str | None:
    """Return the configuration identity, or None before the command is known."""
    if attempt.command_sha256 is None or attempt.inputs_sha256 is None:
        return None
    settings = attempt.config.model_profile.settings
    document: dict[str, object] = {
        "arm": attempt.arm,
        "agent": attempt.agent.metadata(),
        "model": {
            "id": pi_model_id(settings),
            "sha256": settings.sha256,
            "context_window": settings.context_window,
            "max_output_tokens": settings.max_output_tokens,
            "seed": settings.seed,
            "temperature": settings.temperature,
            "top_p": settings.top_p,
        },
        "command_sha256": attempt.command_sha256,
        "inputs_sha256": attempt.inputs_sha256,
        "runtime": (
            runtime.model_dump(mode="json", exclude_none=True)
            if runtime is not None
            else None
        ),
        "capabilities": list(capability_ids) if capability_ids is not None else None,
    }
    content = json.dumps(document, sort_keys=True).encode()
    return hashlib.sha256(content).hexdigest()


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


def _agent_inputs(case: LoadedCase, config: EngineConfig) -> AgentInputs:
    """Return the explicit agent inputs and policy values of one trial."""
    return AgentInputs(
        extensions=case.extensions,
        skills=case.skills,
        system_prefix=case.system_prefix,
        tool_allowlist=config.tool_allowlist,
        request_limit=config.request_limit,
        compaction_keep_recent_tokens=config.compaction_keep_recent_tokens,
        apply_model_profile=config.apply_model_profile,
        completion_followups=config.completion_followups,
        require_verification=config.require_verification,
        acceptance_goal=config.acceptance_goal,
        acceptance_file=case.acceptance_file,
        acceptance_sha256=case.acceptance_sha256,
        acceptance_command=case.acceptance_command,
        acceptance_manifest_sha256=(
            manifest_sha256(case.acceptance_steps) if case.acceptance_steps else None
        ),
    )


def preflight_identity(
    case: LoadedCase,
    config: EngineConfig,
    agent: AgentSpec = SATYRN_AGENT,
) -> dict[str, object]:
    """Return the expected identity fields for one trial before it starts."""
    effective_agent = agent_for_model(config.model_profile.settings, agent)
    inputs = _agent_inputs(case, config)
    input_digests = _input_digests(case)
    inputs_sha256 = _inputs_sha256(input_digests)
    command_sha256 = effective_agent.digest(
        inputs=inputs,
        input_digests=input_digests,
        extra_arguments=_model_argument_shape(effective_agent, config),
    )
    settings = config.model_profile.settings
    return {
        "case": case.spec.id,
        "case_sha256": case.sha256,
        "instruction_sha256": hashlib.sha256(
            (case.instruction + "\n").encode()
        ).hexdigest(),
        "arm": config.arm,
        "agent": effective_agent.metadata(),
        "model": pi_model_id(settings),
        "model_sha256": settings.sha256,
        "inputs": input_digests,
        "inputs_sha256": inputs_sha256,
        "command_sha256": command_sha256,
    }


def _attempt_prompts(case: LoadedCase, config: EngineConfig) -> tuple[str, ...]:
    """Return the prompts for one trial, honoring an explicit validation slice."""
    prompts = case.prompts
    if config.prompt_limit is None:
        return prompts
    if config.prompt_limit < 1:
        raise ValueError("--prompt-limit must be a positive integer")
    if config.prompt_limit > len(prompts):
        raise ValueError(
            f"--prompt-limit {config.prompt_limit} exceeds the case prompt count {len(prompts)}"
        )
    return prompts[: config.prompt_limit]


def prepare_attempt(
    engine: EngineName,
    config: EngineConfig,
    case: LoadedCase,
    agent: AgentSpec = PI_AGENT,
) -> Attempt:
    """Copy the case workspace and write the trial inputs below the run root."""
    effective_agent = agent_for_model(config.model_profile.settings, agent)
    if config.timeout_seconds is not None:
        if config.timeout_seconds < 1:
            raise ValueError("--timeout-seconds must be a positive integer")
        effective_agent = replace(
            effective_agent, timeout_seconds=config.timeout_seconds
        )
    prompts = _attempt_prompts(case, config)
    stamp = datetime.now(UTC).strftime("%Y%m%dT%H%M%SZ")
    run_id = f"{engine}-{stamp}-{uuid.uuid4().hex[:6]}"
    workspace = config.run_root / "workspaces" / run_id
    artifacts = config.run_root / "runs" / run_id
    artifacts.mkdir(parents=True)
    copy_declared_tree(case.workspace, workspace)
    pristine = pristine_map(workspace)
    launch_sha256 = map_sha256(pristine)
    (artifacts / "workspace-launch.sha256").write_text(launch_sha256 + "\n")
    (artifacts / "instruction.md").write_text("\n\n".join(prompts) + "\n")
    if len(prompts) > 1:
        prompt_dir = artifacts / "prompts"
        prompt_dir.mkdir()
        for index, prompt in enumerate(prompts, start=1):
            (prompt_dir / f"{index:02d}.md").write_text(prompt + "\n")
    (artifacts / "pristine.json").write_text(json.dumps(pristine, indent=2) + "\n")
    (artifacts / "model-profile.json").write_bytes(
        _validated_profile_bytes(config.model_profile)
    )
    manifest_relative: str | None = None
    manifest_digest: str | None = None
    if case.acceptance_steps:
        manifest_directory = artifacts / "pi" / "sequence"
        manifest_directory.mkdir(parents=True, exist_ok=True)
        (manifest_directory / MANIFEST_FILENAME).write_bytes(
            manifest_bytes(case.acceptance_steps)
        )
        manifest_relative = (
            (manifest_directory / MANIFEST_FILENAME).relative_to(artifacts).as_posix()
        )
        manifest_digest = manifest_sha256(case.acceptance_steps)
    inputs = _agent_inputs(case, config)
    input_digests = _input_digests(case)
    inputs_sha256 = _inputs_sha256(input_digests)
    command_sha256 = effective_agent.digest(
        inputs=inputs,
        input_digests=input_digests,
        extra_arguments=_model_argument_shape(effective_agent, config),
    )
    agent_config: dict[str, object] = {
        **effective_agent.metadata(),
        "session": "sequence" if len(prompts) > 1 else "disabled",
        "timeout_seconds": effective_agent.timeout_seconds,
        "command_sha256": command_sha256,
        "inputs_sha256": inputs_sha256,
        "inputs": input_digests,
    }
    if config.tool_allowlist is not None:
        agent_config["tool_allowlist"] = list(config.tool_allowlist)
    if config.prompt_limit is not None:
        agent_config["prompt_limit"] = config.prompt_limit
        agent_config["prompt_count"] = len(prompts)
    if config.request_limit is not None:
        agent_config["request_limit"] = config.request_limit
    if config.compaction_keep_recent_tokens is not None:
        agent_config["compaction_keep_recent_tokens"] = (
            config.compaction_keep_recent_tokens
        )
    if config.apply_model_profile:
        agent_config["apply_model_profile"] = True
    if config.completion_followups:
        agent_config["completion_followups"] = completion_followups_config()
    if manifest_relative is not None and manifest_digest is not None:
        agent_config["acceptance_manifest"] = manifest_relative
        agent_config["acceptance_manifest_sha256"] = manifest_digest
    if config.require_verification or config.acceptance_goal:
        agent_config["acceptance_verification"] = acceptance_verification_config(
            require_verification=config.require_verification,
            acceptance_goal=config.acceptance_goal,
            acceptance_file=case.acceptance_file,
            acceptance_sha256=case.acceptance_sha256,
            acceptance_command=case.acceptance_command,
            acceptance_manifest_sha256=manifest_digest,
            acceptance_steps=[
                (step.file, step.sha256, step.command) for step in case.acceptance_steps
            ],
        )
    (artifacts / "agent-config.json").write_text(
        json.dumps(agent_config, indent=2) + "\n"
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
        arm=config.arm,
        command_sha256=command_sha256,
        inputs_sha256=inputs_sha256,
        prompts=prompts,
        workspace_launch_sha256=launch_sha256,
    )


async def run_agent_async(attempt: Attempt, provider: SandboxProvider) -> None:
    """Start the sandbox and run the agent in the copied workspace."""
    attempt.started_at = datetime.now(UTC)
    if attempt.sandbox is None:
        attempt.sandbox = AttemptSandbox(attempt, provider)
    await attempt.sandbox.start()
    prompts = attempt.prompts if attempt.prompts is not None else attempt.case.prompts
    result = await attempt.sandbox.run_agent(prompts)
    attempt.agent_exit_code = result.exit_code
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
    *,
    goal_exhausted: bool = False,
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
    if goal_exhausted and agent_exit_code == 1 and error is None:
        return "failed"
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
    goal_exhausted: bool = False,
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
    goal_exit = goal_exhausted and agent_exit_code == 1
    if agent_exit_code not in {0, None} and not (model_exit or goal_exit):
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
    final_workspace_sha256 = (
        workspace_sha256(attempt.workspace) if attempt.workspace.exists() else None
    )
    if final_workspace_sha256 is not None:
        (attempt.artifacts / "workspace-final.sha256").write_text(
            final_workspace_sha256 + "\n"
        )
    workspace_digests = (
        WorkspaceDigestsBlock(
            launch_sha256=attempt.workspace_launch_sha256,
            final_sha256=final_workspace_sha256,
        )
        if attempt.workspace_launch_sha256 is not None
        and final_workspace_sha256 is not None
        else None
    )
    agent = attempt.agent.metadata()
    metrics = run_metrics(
        attempt.artifacts,
        context_window=attempt.config.model_profile.settings.context_window,
    )
    goal_exhausted = (
        isinstance(metrics.goal_exhaustions, int) and metrics.goal_exhaustions > 0
    )
    runtime_configuration = _runtime_configuration(attempt)
    capability_ids = (
        metrics.capability_ids if isinstance(metrics.capability_ids, tuple) else None
    )
    configuration = ConfigurationBlock(
        arm=attempt.arm,
        command_sha256=attempt.command_sha256,
        inputs_sha256=attempt.inputs_sha256,
        runtime=runtime_configuration,
        effective_sha256=_effective_configuration_sha256(
            attempt, runtime_configuration, capability_ids
        ),
    )
    error = attempt.error
    outcome_reason = attempt.outcome_reason
    record = PublicRecord(
        schema_version=5,
        case=attempt.case.spec.id,
        case_sha256=attempt.case.sha256,
        engine=attempt.engine,
        run_id=attempt.run_id,
        status=status_for(
            attempt.agent_exit_code,
            attempt.grade,
            error,
            goal_exhausted=goal_exhausted,
        ),
        mechanical_status=mechanical_status_for(
            attempt.agent_exit_code,
            attempt.grade,
            attempt.case.expected_checks,
            error,
            attempt.sandbox_metadata,
            goal_exhausted=goal_exhausted,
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
        metrics=metrics,
        configuration=configuration,
        workspace=workspace_digests,
        outcome_reason=outcome_reason,
        error=error,
    )
    write_record(record, attempt.artifacts / "result.json")
    return record
