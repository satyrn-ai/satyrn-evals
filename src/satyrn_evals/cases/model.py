"""The case record that a contributor authors, and the hash of one case."""

from __future__ import annotations

import hashlib
from pathlib import Path  # noqa: TC003 # Pydantic resolves field annotations here.
from typing import TYPE_CHECKING, Annotated, Literal, Self, cast

import yaml
from pydantic import (
    AfterValidator,
    BaseModel,
    ConfigDict,
    Field,
    StringConstraints,
    field_validator,
    model_validator,
)

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue

CaseId = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
"""The name of the case directory. It uses lower case, digits, and hyphens."""

SuiteId = Annotated[str, Field(pattern=r"^[a-z0-9]+(-[a-z0-9]+)*$")]
"""The name of a case suite. It uses lower case, digits, and hyphens."""

Sha256Hex = Annotated[str, Field(pattern=r"^[0-9a-f]{64}$")]
"""The content hash of one case directory."""

_PATH_SEGMENT: str = r"[^/\\]*[^./\\][^/\\]*"


def _reject_escape(path: str) -> str:
    """Reject an empty, dot, or line-break segment in a path below a case."""
    for segment in path.split("/"):
        if segment in {"", ".", ".."} or "\n" in segment or "\r" in segment:
            raise ValueError(f"Path is not below the case directory: {path!r}")
    return path


RelativePosixPath = Annotated[
    str,
    # The pattern rejects an empty segment, a leading slash, a trailing slash,
    # and a backslash. pydantic-core matches "$" before a line break, so the
    # validator also rejects dot segments and line breaks in a segment.
    Field(pattern=rf"^(?:{_PATH_SEGMENT}/)*{_PATH_SEGMENT}$"),
    AfterValidator(_reject_escape),
]
"""A path below the case directory, in posix form, that cannot leave it."""

CheckId = Annotated[str, Field(pattern=r"^[^\s]+\.py::[^\s]+$")]
"""A pytest node id. The grader reports node ids and looks them up by node id."""

EngineName = Literal["pydantic-evals"]
"""The one engine that ships."""

AcceptanceToken = Annotated[str, StringConstraints(min_length=1)]
"""One non-empty token in the acceptance check command."""


class AcceptanceInputs(BaseModel):
    """The public acceptance check file and command of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    file: RelativePosixPath
    command: tuple[AcceptanceToken, ...] = Field(
        min_length=1,
        json_schema_extra={"contains": {"type": "string", "pattern": r"\{python\}"}},
    )

    @field_validator("command")
    @classmethod
    def _command_is_complete(cls, command: tuple[str, ...]) -> tuple[str, ...]:
        if not command:
            raise ValueError("acceptance.command must not be empty")
        if any(not token for token in command):
            raise ValueError("acceptance.command must not contain an empty token")
        if not any("{python}" in token for token in command):
            raise ValueError("acceptance.command must include a {python} placeholder")
        return command


class InstructionInputs(BaseModel):
    """The instruction file and the workspace directory of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instruction: RelativePosixPath
    workspace: RelativePosixPath
    extensions: tuple[RelativePosixPath, ...] = ()
    skills: tuple[RelativePosixPath, ...] = ()
    system_prefix: RelativePosixPath | None = None
    acceptance: AcceptanceInputs | None = None


class PromptsInputs(BaseModel):
    """The ordered prompt directory and the workspace directory of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    prompts: RelativePosixPath
    workspace: RelativePosixPath
    extensions: tuple[RelativePosixPath, ...] = ()
    skills: tuple[RelativePosixPath, ...] = ()
    system_prefix: RelativePosixPath | None = None
    acceptance: AcceptanceInputs | None = None
    acceptance_steps: tuple[AcceptanceInputs, ...] | None = None

    @model_validator(mode="after")
    def _acceptance_steps_are_complete(self) -> Self:
        if self.acceptance is not None and self.acceptance_steps is not None:
            raise ValueError(
                "inputs must not declare both acceptance and acceptance_steps"
            )
        if self.acceptance_steps is None:
            return self
        if not self.acceptance_steps:
            raise ValueError("acceptance_steps must not be empty")
        files = [step.file for step in self.acceptance_steps]
        if len(set(files)) != len(files):
            raise ValueError("acceptance_steps must use distinct files")
        return self


type Inputs = InstructionInputs | PromptsInputs
"""One instruction file or one ordered prompt directory, and one workspace."""


class Interface(BaseModel):
    """The HTTP test interface of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    command: tuple[str, ...]

    @field_validator("command")
    @classmethod
    def _command_is_complete(cls, command: tuple[str, ...]) -> tuple[str, ...]:
        if not command:
            raise ValueError("interface.command must not be empty")
        if any(not token for token in command):
            raise ValueError("interface.command must not contain an empty token")
        if not any("{port}" in token for token in command):
            raise ValueError("interface.command must include a {port} placeholder")
        return command


class Sandbox(BaseModel):
    """The sandbox declaration of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    hardware: str
    network: Literal["loopback-only", "open"]
    artifacts: tuple[RelativePosixPath, ...]
    toolchains: tuple[str, ...]


class ExpectedOutput(BaseModel):
    """The checks that must pass, and the one check known-broken must fail."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    checks: tuple[CheckId, ...]
    known_broken_check: CheckId

    @model_validator(mode="after")
    def _known_broken_check_is_expected(self) -> Self:
        if self.known_broken_check not in self.checks:
            raise ValueError(
                "known_broken_check is not one of expected_output.checks: "
                f"{self.known_broken_check}"
            )
        return self


class Metadata(BaseModel):
    """The tags and the provenance file of one case."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    tags: tuple[str, ...]
    source: RelativePosixPath


class CaseSpec(BaseModel):
    """The case record. It replaces task.json."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: CaseId
    title: str
    inputs: Inputs
    interface: Interface
    sandbox: Sandbox
    expected_output: ExpectedOutput
    metadata: Metadata


class Redaction(BaseModel):
    """The patterns that the author applied, and the time of the scan."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    patterns: tuple[str, ...]
    applied_at: str


LicenseStatus = Literal[
    "licensed",
    "unlicensed",
    "permission-pending",
    "permission-granted",
    "permission-denied",
]
"""The allowed license and permission states of one case."""

LicenseValue = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
"""A non-empty license identifier or permission reference."""


class License(BaseModel):
    """The license state and the evidence for one case source."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    status: LicenseStatus
    identifier: LicenseValue | None = None
    text: RelativePosixPath | None = None
    reference: LicenseValue | None = None

    @model_validator(mode="after")
    def _evidence_matches_status(self) -> Self:
        if self.status == "licensed":
            if self.identifier is None:
                raise ValueError("licensed status requires a license identifier")
            if self.text is None:
                raise ValueError("licensed status requires a license text file")
        elif self.status == "unlicensed":
            if self.identifier is not None or self.text is not None:
                raise ValueError(
                    "unlicensed status must not name a license identifier or text file"
                )
        elif self.reference is None:
            raise ValueError(f"{self.status} status requires a permission reference")
        return self


class Provenance(BaseModel):
    """The source, the license, the author, the reviewer, and the redaction."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    source: str
    commit: str
    license: License
    author: str
    reviewer: str
    redaction: Redaction


Publication = Literal["published", "local-only"]
"""Whether a manifest entry is approved for publication or only local use."""


class ManifestEntry(BaseModel):
    """One approved case, its content hash, and its grouping metadata."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    id: CaseId
    sha256: Sha256Hex
    approved_by: str
    publication: Publication = "published"
    suite: SuiteId | None = None
    requires: CaseId | None = None


class Manifest(BaseModel):
    """The approved cases of this repository."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    cases: tuple[ManifestEntry, ...]

    @model_validator(mode="after")
    def _dependencies_resolve(self) -> Self:
        ids = {entry.id for entry in self.cases}
        for entry in self.cases:
            if entry.requires is None:
                continue
            if entry.requires == entry.id:
                raise ValueError(f"Case {entry.id} cannot require itself")
            if entry.requires not in ids:
                raise ValueError(
                    f"Case {entry.id} requires an unapproved case: {entry.requires}"
                )
        return self


class CaseInput(BaseModel):
    """What one trial gives the agent."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    instruction: str
    workspace: Path


class CaseMetadata(BaseModel):
    """The case identity that the evaluator writes in the public record."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    case: CaseId
    sha256: Sha256Hex


def read_case_file(path: Path) -> JsonValue:
    """Read one authored case YAML file. A model owns the data after this call."""
    # yaml.safe_load returns Any. This cast is the one place where untyped data
    # enters the package from YAML, and this comment is the exception that
    # rule 2 allows.
    return cast("JsonValue", yaml.safe_load(path.read_text()))


def content_hash(case_dir: Path) -> Sha256Hex:
    """Return the one digest for the files below a case directory.

    The recipe takes the relative posix paths in sorted order. For each file,
    it feeds the path, one null byte, and the file bytes into one SHA-256.
    """
    relative_paths = sorted(
        path.relative_to(case_dir).as_posix()
        for path in case_dir.rglob("*")
        if path.is_file()
    )
    digest = hashlib.sha256()
    for relative in relative_paths:
        digest.update(relative.encode())
        digest.update(b"\0")
        digest.update((case_dir / relative).read_bytes())
    return digest.hexdigest()
