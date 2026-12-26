"""The case registry. It is the only source of the cases that a command operates."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from satyrn_evals.cases.model import (
    CaseId,
    Manifest,
    ManifestEntry,
    SuiteId,
    content_hash,
)
from satyrn_evals.runtime.json import read_json

if TYPE_CHECKING:
    from pathlib import Path

CASES_DIRECTORY: str = "cases"
"""The directory at the repository root that holds the manifest and the cases."""

MANIFEST_NAME: str = "manifest.json"
"""The name of the manifest below the case directory."""


class UnapprovedCaseError(LookupError):
    """The case is not in the manifest."""


class CaseDriftError(ValueError):
    """The case content hash differs from the approved hash."""


def _case_directory(cases_root: Path, case_id: CaseId) -> Path:
    """Return the approved case directory, and refuse a link, a missing one, or one outside the root."""
    case_dir = cases_root / case_id
    if case_dir.is_symlink():
        raise CaseDriftError(f"{case_id}: case directory is a symbolic link")
    if not case_dir.is_dir():
        raise CaseDriftError(f"{case_id}: case directory is missing")
    if not case_dir.resolve().is_relative_to(cases_root.resolve()):
        raise CaseDriftError(f"{case_id}: case directory leaves the cases directory")
    if not any(path.is_file() for path in case_dir.rglob("*")):
        # content_hash feeds only regular files, so a tree of directories
        # alone hashes to the empty content digest. Require one hashed file.
        raise CaseDriftError(f"{case_id}: case directory is empty of files")
    return case_dir


@dataclass(frozen=True)
class Registry:
    """The approved cases and their content hashes."""

    entries: tuple[ManifestEntry, ...]

    @classmethod
    def load(cls, root: Path) -> Registry:
        """Read the manifest and make sure that each case hash matches its files."""
        cases_root = root / CASES_DIRECTORY
        manifest = Manifest.model_validate(read_json(cases_root / MANIFEST_NAME))
        for entry in manifest.cases:
            case_dir = _case_directory(cases_root, entry.id)
            approved = entry.sha256
            actual = content_hash(case_dir)
            if approved != actual:
                raise CaseDriftError(f"{entry.id}: {approved} != {actual}")
        return cls(entries=manifest.cases)

    def approved(self) -> tuple[CaseId, ...]:
        """Return the approved case ids in manifest order."""
        return tuple(entry.id for entry in self.entries)

    def entry(self, case_id: CaseId) -> ManifestEntry:
        """Return the manifest entry for one case. Refuse a case that is not approved."""
        for entry in self.entries:
            if entry.id == case_id:
                return entry
        raise UnapprovedCaseError(f"Case is absent from the manifest: {case_id}")

    def suite(self, suite: SuiteId) -> tuple[ManifestEntry, ...]:
        """Return the manifest entries of one suite in manifest order."""
        return tuple(entry for entry in self.entries if entry.suite == suite)
