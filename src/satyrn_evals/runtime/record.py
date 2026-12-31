"""The public record of one trial, and the one schema that it owns."""

from __future__ import annotations

from typing import TYPE_CHECKING, Annotated, Literal, Self, cast

from pydantic import BaseModel, ConfigDict, Field, model_validator

from satyrn_evals.cases.model import (  # noqa: TC001 # Pydantic resolves these.
    CaseId,
    CheckId,
    EngineName,
    Sha256Hex,
)
from satyrn_evals.runtime.grade import LayoutReport  # noqa: TC001 # Pydantic resolves it.
from satyrn_evals.runtime.metrics import RunMetrics  # noqa: TC001 # Pydantic resolves it.

if TYPE_CHECKING:
    from pathlib import Path

    from pydantic.main import IncEx

    from satyrn_evals.runtime.json import JsonValue

_SCHEMA_URI: str = "https://json-schema.org/draft/2020-12/schema"
"""The dialect of the committed record schema."""

NonEmptyStr = Annotated[str, Field(min_length=1)]
"""A text value that a record never leaves empty."""

ProfileDigest = Annotated[str, Field(pattern=r"^([0-9a-f]{64})?$")]
"""A profile hash, or the empty value of a profile that a phase did not build."""

type Status = Literal[
    "sandbox_failed",
    "passed",
    "failed",
    "stopped",
    "agent_failed",
    "grader_failed",
    "environment_failed",
    "engine_failed",
]
"""The outcome of one trial, from the sandbox and the graded checks."""

type MechanicalStatus = Literal["valid", "invalid"]
"""What the engine and the sandbox did, apart from the result."""

type OutcomeReason = Literal["timeout", "parser_error", "request_limit"]
"""An explicit agent deadline or model outcome cause."""

type CheckStatus = Literal["passed", "failed", "incomplete"]
"""The outcome of the graded checks only."""

type ErrorStage = Literal[
    "preflight",
    "hardware",
    "proxy",
    "agent",
    "verifier",
    "cleanup",
    "stopped",
    "engine",
]
"""The stage that raised the one fault of a trial."""

_OFFLOAD_EVIDENCE_RULE: dict[str, JsonValue] = {
    "if": {"properties": {"qualified": {"const": True}}},
    "then": {"properties": {"offload_evidence": {"minLength": 1}}},
}
"""The v3 schema rule that a qualified hardware block reports its evidence."""


class CheckOutcome(BaseModel):
    """One expected check, as the public record holds it."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: Literal["passed", "failed"]
    exit_code: int | None


class ErrorBlock(BaseModel):
    """The one fault that stopped a trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    stage: ErrorStage
    message: str


class AgentBlock(BaseModel):
    """The agent that ran the trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    name: str
    version: str
    model: str
    """The model that the agent metadata names.

    For the Pi agent, this value is the selected Pi model id, the same value
    as the top-level ``model`` field. ``write_record`` refuses a Pi record
    where the two differ. For another agent, such as the deterministic
    substitute, this value stays the agent metadata value and can differ from
    the top-level selected model target.
    """
    reasoning: str


class RuntimeModelProfileBlock(BaseModel):
    """The effective model settings that the agent reported at runtime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    context_window: int
    max_output_tokens: int
    seed: int | None
    temperature: float
    top_p: float
    top_k: int
    min_p: float
    presence_penalty: float
    thinking: str


class RuntimeCompletionFollowupsBlock(BaseModel):
    """The fixed completion follow-up caps and prompts that the agent used."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    empty_reply_continues: int
    refused_finish_continues: int
    question_skips: int
    continue_prompt: NonEmptyStr
    skip_questions_prompt: NonEmptyStr


class RuntimeAcceptanceVerificationBlock(BaseModel):
    """The fixed single-check acceptance verification policy that the agent reported."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    require_verification: bool
    acceptance_goal: bool
    verification_max_attempts: int
    goal_output_retries: int
    acceptance_file: NonEmptyStr
    acceptance_sha256: Sha256Hex
    acceptance_command_sha256: Sha256Hex
    acceptance_timeout_seconds: int


class RuntimeAcceptanceStepBlock(BaseModel):
    """One ordered public acceptance step that the agent reported."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    file: NonEmptyStr
    sha256: Sha256Hex
    command_sha256: Sha256Hex


class RuntimeAcceptanceStepsVerificationBlock(BaseModel):
    """The fixed ordered acceptance verification policy that the agent reported."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    require_verification: bool
    acceptance_goal: bool
    verification_max_attempts: int
    goal_output_retries: int
    acceptance_manifest_sha256: Sha256Hex
    acceptance_steps: tuple[RuntimeAcceptanceStepBlock, ...] = Field(min_length=1)
    acceptance_timeout_seconds: int


class RuntimeConfigurationBlock(BaseModel):
    """The effective agent settings that the agent reported at runtime."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    remediations: str | None = None
    context_files: bool | None = None
    skills: bool | None = None
    skill_paths: tuple[str, ...] = ()
    extension_paths: tuple[str, ...] = ()
    tool_allowlist: tuple[str, ...] | None = None
    prompt_limit: int | None = None
    request_limit: int | None = None
    timeout_seconds: int | None = None
    compaction_keep_recent_tokens: int | None = None
    model_profile: RuntimeModelProfileBlock | None = None
    completion_followups: RuntimeCompletionFollowupsBlock | None = None
    acceptance_verification: (
        RuntimeAcceptanceVerificationBlock
        | RuntimeAcceptanceStepsVerificationBlock
        | None
    ) = None


class ConfigurationBlock(BaseModel):
    """The explicit arm and effective configuration identity of one trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    arm: NonEmptyStr | None = None
    command_sha256: Sha256Hex | None = None
    inputs_sha256: Sha256Hex | None = None
    runtime: RuntimeConfigurationBlock | None = None
    effective_sha256: Sha256Hex | None = None


class HardwareBlock(BaseModel):
    """The hardware that the trial asked for, and its offload evidence."""

    model_config = ConfigDict(
        frozen=True,
        extra="forbid",
        json_schema_extra={"allOf": [_OFFLOAD_EVIDENCE_RULE]},
    )

    requested: bool
    qualified: bool
    offload_evidence: str

    @model_validator(mode="after")
    def _require_offload_evidence(self) -> Self:
        """Refuse a qualified hardware block that reports no evidence."""
        if self.qualified and not self.offload_evidence:
            raise ValueError("Qualified hardware must report offload evidence")
        return self


class PreflightBlock(BaseModel):
    """The preflight result and the capabilities that the provider reported."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    qualified: bool
    capabilities: tuple[str, ...]


class CleanupBlock(BaseModel):
    """Whether the sandbox cleanup completed, and the error that it saw."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    complete: bool
    error: str | None


class SandboxMetadata(BaseModel):
    """The sandbox that ran the trial, and the profiles that it built."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    provider: Literal["nono"]
    package_revision: NonEmptyStr
    inference_package_revision: NonEmptyStr
    agent_profile_sha256: ProfileDigest
    verifier_profile_sha256: ProfileDigest
    inference_profile_sha256: ProfileDigest
    host_profile_sha256: ProfileDigest
    # The selected model profile is required and checksummed before any start,
    # so its digest is never empty.
    model_profile_sha256: Sha256Hex
    platform: NonEmptyStr
    architecture: NonEmptyStr
    gpu_device: str | None = None
    hardware: HardwareBlock
    preflight: PreflightBlock
    cleanup: CleanupBlock


class ArtifactsBlock(BaseModel):
    """The artifact file names below one trial root."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    root: str
    trace: str
    stderr: str
    grader: str
    model_profile: str


class TimingBlock(BaseModel):
    """When the trial ran, and for how long."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    started_at: str
    finished_at: str
    duration_seconds: float


class WorkspaceDigestsBlock(BaseModel):
    """The launch and final workspace digests of one trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    launch_sha256: Sha256Hex
    final_sha256: Sha256Hex


class PublicRecord(BaseModel):
    """The public record of one trial. It is the authority on the result."""

    model_config = ConfigDict(
        frozen=True, extra="forbid", title="Satyrn public trial record"
    )

    schema_version: Literal[5]
    case: CaseId
    case_sha256: Sha256Hex
    engine: EngineName
    run_id: str
    status: Status
    mechanical_status: MechanicalStatus
    check_status: CheckStatus
    agent: AgentBlock
    model: str
    """The selected Pi model id. The record owns this value.

    For the Pi agent, ``agent.model`` copies the same id for schema
    compatibility and ``write_record`` refuses a record where the two differ.
    Another agent, such as the deterministic substitute, keeps its own agent
    metadata value in ``agent.model`` while this field stays the selected
    model target.
    """
    model_sha256: Sha256Hex
    agent_exit_code: int | None
    checks: Annotated[
        dict[CheckId, CheckOutcome],
        Field(json_schema_extra={"additionalProperties": False}),
    ]
    layout: LayoutReport
    sandbox: SandboxMetadata
    artifacts: ArtifactsBlock
    timing: TimingBlock
    metrics: RunMetrics
    configuration: ConfigurationBlock = Field(default_factory=ConfigurationBlock)
    workspace: WorkspaceDigestsBlock | None = None
    outcome_reason: OutcomeReason | None = None
    """The explicit timeout or model outcome cause, or null for another result."""

    error: ErrorBlock | None = None


def _require_one_model(record: PublicRecord) -> None:
    """Refuse a Pi record whose top-level model and agent model disagree."""
    if record.agent.name != "pi":
        return
    if record.agent.model != record.model:
        raise ValueError(
            "agent.model must equal the top-level model for the Pi agent: "
            f"got agent.model={record.agent.model!r} and model={record.model!r}"
        )


def _runtime_exclusions(runtime: RuntimeConfigurationBlock) -> dict[str, object]:
    """Return the unset optional runtime fields that the record omits."""
    fields: tuple[tuple[str, object], ...] = (
        ("tool_allowlist", runtime.tool_allowlist),
        ("prompt_limit", runtime.prompt_limit),
        ("request_limit", runtime.request_limit),
        ("timeout_seconds", runtime.timeout_seconds),
        ("compaction_keep_recent_tokens", runtime.compaction_keep_recent_tokens),
        ("model_profile", runtime.model_profile),
        ("completion_followups", runtime.completion_followups),
        ("acceptance_verification", runtime.acceptance_verification),
    )
    return {name: True for name, value in fields if value is None}


def write_record(record: PublicRecord, path: Path) -> None:
    """Write one public record as the one JSON artifact of a trial."""
    _require_one_model(record)
    # The record artifact omits the fault key when a trial did not fault, and
    # keeps the required agent_exit_code key, which a valid trial leaves null.
    excluded: dict[str, object] = {}
    if record.error is None:
        excluded["error"] = True
    if record.sandbox.gpu_device is None:
        excluded["sandbox"] = {"gpu_device": True}
    if record.workspace is None:
        excluded["workspace"] = True
    runtime = record.configuration.runtime
    runtime_excluded = _runtime_exclusions(runtime) if runtime is not None else {}
    if runtime_excluded:
        excluded["configuration"] = {"runtime": runtime_excluded}
    path.write_text(
        record.model_dump_json(indent=2, exclude=cast("IncEx", excluded or None)) + "\n"
    )


def record_json_schema() -> dict[str, JsonValue]:
    """Return the committed record schema, generated from the record model."""
    # Pydantic builds the schema from untyped JSON data. This cast is the one
    # place where the schema enters the package, and rule 2 allows it.
    schema = cast("dict[str, JsonValue]", PublicRecord.model_json_schema())
    return {"$schema": _SCHEMA_URI, **schema}
