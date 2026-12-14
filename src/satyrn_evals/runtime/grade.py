"""The rules that score a workspace and its expected checks."""

from __future__ import annotations

import fnmatch
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from satyrn_evals.cases.model import (  # noqa: TC001 # Pydantic resolves it.
    RelativePosixPath,
)

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.cases.model import CheckId, Sha256Hex

GRADER_TIMEOUT_SECONDS: int = 60
"""The one time limit for a grader check, because a case cannot set it."""


class Layout(BaseModel):
    """The workspace paths that the case allows and the paths that it ignores."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    allow: tuple[str, ...]
    ignore: tuple[str, ...]


@dataclass(frozen=True)
class CheckResult:
    """One expected check and the exit code that the grader reported."""

    id: CheckId
    status: Literal["passed", "failed"]
    exit_code: int | None


@dataclass(frozen=True)
class LayoutReport:
    """The created and modified paths, and the paths outside the layout."""

    created: tuple[RelativePosixPath, ...]
    modified: tuple[RelativePosixPath, ...]
    out_of_layout: tuple[RelativePosixPath, ...]


def pristine_map(workspace: Path) -> dict[RelativePosixPath, Sha256Hex]:
    """Return the content hash of every file below the workspace."""
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(workspace.rglob("*"))
        if path.is_file()
    }


def _matches(relative: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def layout_report(
    workspace: Path,
    pristine: dict[RelativePosixPath, Sha256Hex],
    layout: Layout,
) -> LayoutReport:
    """Compare the workspace with its pristine snapshot and the case layout."""
    current = pristine_map(workspace)
    created = tuple(
        sorted(
            path
            for path in current.keys() - pristine.keys()
            if not _matches(path, layout.ignore)
        )
    )
    modified = tuple(
        sorted(
            path
            for path in current.keys() & pristine.keys()
            if current[path] != pristine[path] and not _matches(path, layout.ignore)
        )
    )
    out_of_layout = tuple(
        sorted(
            path for path in (*created, *modified) if not _matches(path, layout.allow)
        )
    )
    return LayoutReport(
        created=created,
        modified=modified,
        out_of_layout=out_of_layout,
    )


def build_check_results(
    expected: tuple[CheckId, ...],
    exit_codes: dict[CheckId, int | None],
) -> tuple[CheckResult, ...]:
    """Report one check result for each expected id, in the expected order."""
    return tuple(
        CheckResult(
            id=node_id,
            status="passed" if exit_codes.get(node_id) == 0 else "failed",
            exit_code=exit_codes.get(node_id),
        )
        for node_id in expected
    )
