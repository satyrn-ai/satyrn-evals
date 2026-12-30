"""Turn an approved case directory into a Pydantic Evals case."""

from __future__ import annotations

import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING

from pydantic_evals import Case, Dataset

from satyrn_evals.cases.acceptance import AcceptanceStep
from satyrn_evals.cases.model import (
    CaseInput,
    CaseMetadata,
    CaseSpec,
    InstructionInputs,
    PromptsInputs,
    Provenance,
    read_case_file,
)
from satyrn_evals.cases.registry import CASES_DIRECTORY
from satyrn_evals.runtime.grade import Layout
from satyrn_evals.runtime.json import read_json

if TYPE_CHECKING:
    from collections.abc import Sequence
    from pathlib import Path

    from satyrn_evals.cases.model import CheckId, ManifestEntry, Sha256Hex
    from satyrn_evals.runtime.record import PublicRecord as CaseOutput

_PUBLICATION_LICENSE_STATUSES: frozenset[str] = frozenset(
    {"licensed", "permission-granted"}
)
CASE_FILE: str = "case.yaml"
GRADER_DIRECTORY: str = "grader"
LAYOUT_FILE: str = "grader/layout.json"
BASELINE_DIRECTORY: str = "baseline"
KNOWN_GOOD_DIRECTORY: str = "known-good"
KNOWN_BROKEN_DIRECTORY: str = "known-broken"
DATASET_NAME: str = "satyrn-evals"


@dataclass(frozen=True)
class LoadedCase:
    """One approved case with its resolved paths and its authored content."""

    spec: CaseSpec
    root: Path
    instruction: str
    prompts: tuple[str, ...]
    workspace: Path
    grader: Path
    layout: Layout
    known_good: Path
    known_broken: Path
    expected_checks: tuple[CheckId, ...]
    known_broken_check: CheckId
    provenance: Provenance
    sha256: Sha256Hex
    extensions: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    system_prefix: str | None = None
    acceptance_file: str | None = None
    acceptance_command: tuple[str, ...] = ()
    acceptance_sha256: Sha256Hex | None = None
    acceptance_steps: tuple[AcceptanceStep, ...] = ()


def _resolve_inside(case_dir: Path, relative: str) -> Path:
    """Resolve one authored path and refuse a path that leaves the case."""
    path = (case_dir / relative).resolve()
    if not path.is_relative_to(case_dir):
        raise ValueError(f"Path leaves the case directory: {relative!r}")
    return path


def _case_directory(entry: ManifestEntry, root: Path) -> Path:
    """Return the real case directory, and refuse a link or a missing one."""
    cases_root = root / CASES_DIRECTORY
    case_dir = cases_root / entry.id
    if case_dir.is_symlink():
        raise ValueError(f"Case directory is a symbolic link: {entry.id}")
    if not case_dir.is_dir():
        raise FileNotFoundError(f"Case directory is missing: {case_dir}")
    resolved = case_dir.resolve()
    if not resolved.is_relative_to(cases_root.resolve()):
        raise ValueError(f"Case directory leaves the cases directory: {entry.id}")
    return resolved


def _require_directory(path: Path) -> None:
    """Refuse a case when a required directory is absent."""
    if not path.is_dir():
        raise FileNotFoundError(f"Case directory is missing: {path}")


def _load_agent_inputs(
    workspace: Path,
    values: tuple[str, ...],
    field: str,
    *,
    directories: bool,
) -> tuple[str, ...]:
    """Validate declared extension files or skill directories below a workspace."""
    for relative in values:
        path = _resolve_inside(workspace, relative)
        if directories and not path.is_dir():
            raise ValueError(f"Skill path is not a directory: {relative}")
        if not directories and not path.is_file():
            raise ValueError(f"Extension path is not a file: {relative}")
    return values


def _load_prompts(case_dir: Path, relative: str) -> tuple[str, ...]:
    """Read the ordered markdown prompts below one case directory."""
    directory = _resolve_inside(case_dir, relative)
    _require_directory(directory)
    files = sorted(path for path in directory.glob("*.md") if path.is_file())
    if not files:
        raise ValueError(f"The prompts directory holds no markdown files: {relative}")
    prompts: list[str] = []
    for path in files:
        source = _resolve_inside(case_dir, f"{relative}/{path.name}")
        prompt = source.read_text().strip()
        if not prompt:
            raise ValueError(f"The prompt file is empty: {relative}/{path.name}")
        prompts.append(prompt)
    return tuple(prompts)


def _check_license(
    case_dir: Path, entry: ManifestEntry, provenance: Provenance
) -> None:
    """Refuse missing license evidence and a published case without permission."""
    license_state = provenance.license
    if license_state.text is not None:
        text_path = _resolve_inside(case_dir, license_state.text)
        if not text_path.is_file():
            raise FileNotFoundError(
                f"License text file is missing: {license_state.text}"
            )
    if (
        entry.publication == "published"
        and license_state.status not in _PUBLICATION_LICENSE_STATUSES
    ):
        raise ValueError(
            "Published case lacks license or permission evidence: "
            f"{entry.id}: {license_state.status}"
        )


def load_case(entry: ManifestEntry, root: Path) -> LoadedCase:
    """Read one approved case directory into a resolved value."""
    case_dir = _case_directory(entry, root)
    spec = CaseSpec.model_validate(read_case_file(_resolve_inside(case_dir, CASE_FILE)))
    if spec.id != entry.id:
        raise ValueError(
            f"Case id differs from the manifest entry: {spec.id!r} != {entry.id!r}"
        )
    if isinstance(spec.inputs, InstructionInputs):
        instruction = _resolve_inside(case_dir, spec.inputs.instruction).read_text()
        prompts = (instruction.strip(),)
    else:
        prompts = _load_prompts(case_dir, spec.inputs.prompts)
        instruction = "\n\n".join(prompts)
    workspace = _resolve_inside(case_dir, spec.inputs.workspace)
    extensions = _load_agent_inputs(
        workspace, spec.inputs.extensions, "extensions", directories=False
    )
    skills = _load_agent_inputs(
        workspace, spec.inputs.skills, "skills", directories=True
    )
    system_prefix: str | None = None
    if spec.inputs.system_prefix is not None:
        system_path = _resolve_inside(workspace, spec.inputs.system_prefix)
        if not system_path.is_file():
            raise ValueError(
                f"System prefix path is not a file: {spec.inputs.system_prefix}"
            )
        system_prefix = system_path.read_text(encoding="utf-8").strip()
    acceptance_file: str | None = None
    acceptance_command: tuple[str, ...] = ()
    acceptance_sha256: Sha256Hex | None = None
    acceptance_steps: tuple[AcceptanceStep, ...] = ()
    if spec.inputs.acceptance is not None:
        acceptance = spec.inputs.acceptance
        acceptance_path = _resolve_inside(workspace, acceptance.file)
        if not acceptance_path.is_file():
            raise ValueError(f"Acceptance path is not a file: {acceptance.file}")
        acceptance_file = acceptance.file
        acceptance_command = acceptance.command
        acceptance_sha256 = hashlib.sha256(acceptance_path.read_bytes()).hexdigest()
    if isinstance(spec.inputs, PromptsInputs) and spec.inputs.acceptance_steps is not None:
        if len(spec.inputs.acceptance_steps) != len(prompts):
            raise ValueError(
                "acceptance_steps must have one step per prompt: "
                f"{len(spec.inputs.acceptance_steps)} steps for {len(prompts)} prompts"
            )
        steps: list[AcceptanceStep] = []
        for declaration in spec.inputs.acceptance_steps:
            step_path = _resolve_inside(workspace, declaration.file)
            if not step_path.is_file():
                raise ValueError(
                    f"Acceptance path is not a file: {declaration.file}"
                )
            steps.append(
                AcceptanceStep(
                    file=declaration.file,
                    command=declaration.command,
                    sha256=hashlib.sha256(step_path.read_bytes()).hexdigest(),
                )
            )
        acceptance_steps = tuple(steps)
    provenance = Provenance.model_validate(
        read_json(_resolve_inside(case_dir, spec.metadata.source))
    )
    _check_license(case_dir, entry, provenance)
    grader = _resolve_inside(case_dir, GRADER_DIRECTORY)
    layout = Layout.model_validate(read_json(_resolve_inside(case_dir, LAYOUT_FILE)))
    known_good = _resolve_inside(
        case_dir, f"{BASELINE_DIRECTORY}/{KNOWN_GOOD_DIRECTORY}"
    )
    known_broken = _resolve_inside(
        case_dir, f"{BASELINE_DIRECTORY}/{KNOWN_BROKEN_DIRECTORY}"
    )
    for path in (workspace, grader, known_good, known_broken):
        _require_directory(path)
    return LoadedCase(
        spec=spec,
        root=case_dir,
        instruction=instruction.strip(),
        prompts=prompts,
        workspace=workspace,
        grader=grader,
        layout=layout,
        known_good=known_good,
        known_broken=known_broken,
        expected_checks=spec.expected_output.checks,
        known_broken_check=spec.expected_output.known_broken_check,
        provenance=provenance,
        sha256=entry.sha256,
        extensions=extensions,
        skills=skills,
        system_prefix=system_prefix,
        acceptance_file=acceptance_file,
        acceptance_command=acceptance_command,
        acceptance_sha256=acceptance_sha256,
        acceptance_steps=acceptance_steps,
    )


def build_dataset(
    cases: Sequence[LoadedCase],
) -> Dataset[CaseInput, CaseOutput, CaseMetadata]:
    """Build one Pydantic Evals dataset from the loaded cases."""
    return Dataset(
        name=DATASET_NAME,
        cases=[
            Case(
                name=case.spec.id,
                inputs=CaseInput(
                    instruction=case.instruction, workspace=case.workspace
                ),
                metadata=CaseMetadata(case=case.spec.id, sha256=case.sha256),
            )
            for case in cases
        ],
    )
