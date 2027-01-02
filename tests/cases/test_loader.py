"""Prove that the loader turns a case directory into a Pydantic Evals case."""

from __future__ import annotations

import shutil
from pathlib import Path

import pytest
from pydantic_evals import Dataset

from satyrn_evals.cases.loader import LoadedCase, build_dataset, load_case
from satyrn_evals.cases.model import CaseInput, CaseMetadata, Provenance, Redaction
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.grade import Layout
from satyrn_evals.runtime.record import PublicRecord
from tests.cases.conftest import (
    CASE_ID,
    EXPECTED_CHECKS,
    INSTRUCTION,
    KNOWN_BROKEN_CHECK,
    LAYOUT_ALLOW,
    LAYOUT_IGNORE,
    PROVENANCE_AUTHOR,
    PROVENANCE_COMMIT,
    PROVENANCE_LICENSE,
    PROVENANCE_REVIEWER,
    PROVENANCE_SOURCE,
    REDACTION_APPLIED_AT,
    REDACTION_PATTERNS,
    TemporaryCase,
    write_case,
)


def test_loader_builds_a_case_from_a_case_directory(
    temporary_case: TemporaryCase,
) -> None:
    entry = Registry.load(temporary_case.root).entry(CASE_ID)
    case = load_case(entry, temporary_case.root)
    case_dir = temporary_case.case_dir.resolve()
    assert case.spec.id == CASE_ID
    assert case.root == case_dir
    assert case.workspace == (case_dir / "workspace").resolve()
    assert case.grader == (case_dir / "grader").resolve()
    assert case.layout == Layout(allow=LAYOUT_ALLOW, ignore=LAYOUT_IGNORE)
    assert case.known_good == (case_dir / "baseline" / "known-good").resolve()
    assert case.known_broken == (case_dir / "baseline" / "known-broken").resolve()
    assert case.expected_checks == EXPECTED_CHECKS
    assert case.known_broken_check == KNOWN_BROKEN_CHECK
    assert case.sha256 == entry.sha256


@pytest.mark.parametrize("baseline", ["known-good", "known-broken"])
def test_loader_rejects_a_missing_baseline(tmp_path: Path, baseline: str) -> None:
    temporary_case = write_case(tmp_path / "repo")
    shutil.rmtree(temporary_case.case_dir / "baseline" / baseline)
    with pytest.raises(FileNotFoundError, match=baseline):
        load_case(temporary_case.entry, temporary_case.root)


@pytest.mark.parametrize("source_kind", ["missing", "directory", "symbolic link"])
def test_loader_rejects_an_unusable_probe_source(
    tmp_path: Path, source_kind: str
) -> None:
    """Case loading rejects a declared probe that is not a regular file."""
    temporary_case = write_case(tmp_path / "repo")
    case_record = temporary_case.case_dir / "case.yaml"
    case_record.write_text(
        case_record.read_text().replace(
            "interface:\n", "interface:\n  probe: application_probe.py\n"
        )
    )
    probe_source = temporary_case.case_dir / "grader" / "application_probe.py"
    if source_kind == "directory":
        probe_source.mkdir()
    elif source_kind == "symbolic link":
        target = probe_source.parent / "target.py"
        target.write_text("print('probe')\n")
        probe_source.symlink_to(target)

    with pytest.raises(ValueError, match="application probe"):
        load_case(temporary_case.entry, temporary_case.root)


def test_loader_reads_the_provenance_file(tmp_path: Path) -> None:
    temporary_case = write_case(tmp_path / "repo", provenance_name="source.json")
    case = load_case(temporary_case.entry, temporary_case.root)
    assert case.provenance == Provenance(
        source=PROVENANCE_SOURCE,
        commit=PROVENANCE_COMMIT,
        license=PROVENANCE_LICENSE,
        author=PROVENANCE_AUTHOR,
        reviewer=PROVENANCE_REVIEWER,
        redaction=Redaction(
            patterns=REDACTION_PATTERNS,
            applied_at=REDACTION_APPLIED_AT,
        ),
    )


def test_loader_rejects_a_case_record_whose_id_differs_from_the_manifest(
    tmp_path: Path,
) -> None:
    temporary_case = write_case(tmp_path / "repo")
    (temporary_case.case_dir / "case.yaml").write_text(
        (temporary_case.case_dir / "case.yaml")
        .read_text()
        .replace("id: alpha", "id: beta")
    )
    with pytest.raises(ValueError, match="differs"):
        load_case(temporary_case.entry, temporary_case.root)


def test_loader_rejects_a_workspace_symlink_that_leaves_the_case(
    tmp_path: Path,
) -> None:
    temporary_case = write_case(tmp_path / "repo")
    outside = tmp_path / "outside"
    outside.mkdir()
    workspace = temporary_case.case_dir / "workspace"
    shutil.rmtree(workspace)
    workspace.symlink_to(outside, target_is_directory=True)
    with pytest.raises(ValueError, match="leaves the case"):
        load_case(temporary_case.entry, temporary_case.root)


def test_loader_rejects_a_symlinked_case_directory(tmp_path: Path) -> None:
    temporary_case = write_case(tmp_path / "repo")
    outside = tmp_path / "outside"
    shutil.move(str(temporary_case.case_dir), outside)
    temporary_case.case_dir.symlink_to(outside, target_is_directory=True)

    with pytest.raises(ValueError, match="symbolic link"):
        load_case(temporary_case.entry, temporary_case.root)


def test_loader_reads_the_instruction_file(loaded_case: LoadedCase) -> None:
    assert loaded_case.instruction == INSTRUCTION.strip()


def test_workspace_contains_no_hidden_grader(loaded_case: LoadedCase) -> None:
    assert (loaded_case.workspace / "specs" / "mission.md").is_file()
    assert not (loaded_case.workspace / "grader").exists()
    assert not (loaded_case.workspace / "grader_tests").exists()
    assert not (loaded_case.workspace / "expected.json").exists()
    assert loaded_case.grader != loaded_case.workspace


def test_build_dataset_maps_a_loaded_case(loaded_case: LoadedCase) -> None:
    dataset: Dataset[CaseInput, PublicRecord, CaseMetadata] = build_dataset(
        [loaded_case]
    )
    assert len(dataset.cases) == 1
    case = dataset.cases[0]
    assert case.name == CASE_ID
    assert case.inputs == CaseInput(
        instruction=loaded_case.instruction, workspace=loaded_case.workspace
    )
    assert case.metadata == CaseMetadata(case=CASE_ID, sha256=loaded_case.sha256)
