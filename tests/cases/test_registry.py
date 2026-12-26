"""Prove that the registry approves a case and refuses drift."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from satyrn_evals.cases.model import content_hash
from satyrn_evals.cases.registry import CaseDriftError, Registry, UnapprovedCaseError
from satyrn_evals.runtime.json import JsonValue

# The digest follows the recipe in the design: one SHA-256 over the sorted
# relative posix paths, and for each file the path, one null byte, and the
# file bytes. The files are "case.yaml" with b"id: alpha\n" and
# "workspace/readme.md" with b"hello\n", in that sorted order. The test writes
# the workspace file first, so a reader that keeps the write order fails here.
APPROVED_ALPHA: str = "72e3ad0c660faf307a8221b12e57173d2cd5a25721ecd82ccf3b360ce3b55c4a"


def write_case(root: Path, case_id: str) -> Path:
    """Write one case directory below a repository root."""
    case_dir = root / "cases" / case_id
    workspace = case_dir / "workspace"
    workspace.mkdir(parents=True)
    (workspace / "readme.md").write_bytes(b"hello\n")
    (case_dir / "case.yaml").write_bytes(f"id: {case_id}\n".encode())
    return case_dir


def write_manifest(root: Path, cases: list[dict[str, JsonValue]]) -> None:
    """Write the authored manifest for the cases below a repository root."""
    (root / "cases" / "manifest.json").write_text(json.dumps({"cases": cases}))


def entry(case_id: str, sha256: str) -> dict[str, JsonValue]:
    """Return one authored manifest entry."""
    return {"id": case_id, "sha256": sha256, "approved_by": "review"}


def test_registry_refuses_a_case_that_is_not_in_the_manifest(tmp_path: Path) -> None:
    write_case(tmp_path, "alpha")
    write_manifest(tmp_path, [])
    registry = Registry.load(tmp_path)
    assert registry.approved() == ()
    with pytest.raises(UnapprovedCaseError, match="alpha"):
        registry.entry("alpha")


def test_registry_refuses_a_case_whose_content_hash_drifted(tmp_path: Path) -> None:
    case_dir = write_case(tmp_path, "alpha")
    write_manifest(tmp_path, [entry("alpha", APPROVED_ALPHA)])
    (case_dir / "case.yaml").write_bytes(b"id: alpha\ntitle: edited\n")
    with pytest.raises(
        CaseDriftError, match=rf"^alpha: {APPROVED_ALPHA} != [0-9a-f]{{64}}$"
    ):
        Registry.load(tmp_path)


def test_registry_accepts_an_approved_case(tmp_path: Path) -> None:
    write_case(tmp_path, "alpha")
    write_manifest(tmp_path, [entry("alpha", APPROVED_ALPHA)])
    registry = Registry.load(tmp_path)
    assert registry.approved() == ("alpha",)
    assert registry.entry("alpha").sha256 == APPROVED_ALPHA


def test_registry_refuses_a_missing_case_directory(tmp_path: Path) -> None:
    (tmp_path / "cases").mkdir()
    empty_digest = content_hash(tmp_path / "cases" / "alpha")
    write_manifest(tmp_path, [entry("alpha", empty_digest)])

    with pytest.raises(CaseDriftError, match="missing"):
        Registry.load(tmp_path)


def test_registry_refuses_an_empty_case_directory(tmp_path: Path) -> None:
    case_dir = tmp_path / "cases" / "alpha"
    case_dir.mkdir(parents=True)
    write_manifest(tmp_path, [entry("alpha", content_hash(case_dir))])

    with pytest.raises(CaseDriftError, match="empty"):
        Registry.load(tmp_path)


def test_registry_refuses_a_case_directory_that_holds_only_directories(
    tmp_path: Path,
) -> None:
    case_dir = tmp_path / "cases" / "alpha"
    (case_dir / "workspace" / "specs").mkdir(parents=True)
    write_manifest(tmp_path, [entry("alpha", content_hash(case_dir))])

    with pytest.raises(CaseDriftError, match="empty"):
        Registry.load(tmp_path)


def test_registry_lists_one_suite_in_manifest_order(tmp_path: Path) -> None:
    for case_id in ("alpha", "beta", "gamma"):
        write_case(tmp_path, case_id)
    hashes = {
        case_id: content_hash(tmp_path / "cases" / case_id)
        for case_id in ("alpha", "beta", "gamma")
    }
    write_manifest(
        tmp_path,
        [
            {**entry("gamma", hashes["gamma"]), "suite": "demo"},
            entry("alpha", hashes["alpha"]),
            {
                **entry("beta", hashes["beta"]),
                "suite": "demo",
                "requires": "gamma",
            },
        ],
    )

    registry = Registry.load(tmp_path)

    assert [case.id for case in registry.suite("demo")] == ["gamma", "beta"]
    assert registry.suite("absent") == ()


def test_real_workshop_suite_has_ordered_dependencies() -> None:
    registry = Registry.load(Path(__file__).parents[2])
    entries = registry.suite("agentclinic-workshop")

    assert [entry.id for entry in entries] == [
        "agentclinic-workshop-01-complaints-board",
        "agentclinic-workshop-02-add-complaint",
        "agentclinic-workshop-03-resolve-complaint",
    ]
    assert entries[0].requires is None
    assert entries[1].requires == entries[0].id
    assert entries[2].requires == entries[1].id


def test_registry_refuses_a_symlinked_case_directory(tmp_path: Path) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    (outside / "case.yaml").write_bytes(b"id: alpha\n")
    cases = tmp_path / "cases"
    cases.mkdir()
    (cases / "alpha").symlink_to(outside, target_is_directory=True)
    write_manifest(tmp_path, [entry("alpha", content_hash(outside))])

    with pytest.raises(CaseDriftError, match="symbolic link"):
        Registry.load(tmp_path)
