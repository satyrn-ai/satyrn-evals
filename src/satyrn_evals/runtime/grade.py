"""The rules that score a workspace and its expected checks."""

from __future__ import annotations

import fnmatch
import hashlib
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.cases.model import CheckId, Sha256Hex

GRADER_TIMEOUT_SECONDS: int = 60
"""The one time limit for a grader check, because a case cannot set it."""

PYTEST_CONFIG_FILE: str = "pytest.ini"
"""The trusted pytest config file that a verifier owns."""

PASSED_EXIT_CODE: int = 0
"""The exit code of a passed check."""

FAILED_EXIT_CODE: int = 1
"""The exit code of a failed check. This is a result, not a fault."""

COLLECTION_EXIT_CODE: int = 2
"""The pytest exit code for a test that could not be used or collected."""

TIMEOUT_EXIT_CODE: int = 124
"""The command exit code that reports a timeout."""

SANDBOX_FAILURE_EXIT_CODE: int = 125
"""The command exit code that reports a sandbox fault."""

type CheckExitKind = Literal["passed", "failed", "infrastructure"]
"""What one grader exit code reports: a check result, or no result at all."""

type CheckExitOwner = Literal["case", "provider"]
"""The party that owns a grader exit which reports no check result."""

_EXIT_OWNERS: dict[int, CheckExitOwner] = {
    # pytest could not use or collect the test, so the case owns the fault.
    COLLECTION_EXIT_CODE: "case",
    # The sandbox time limit ended the check.
    TIMEOUT_EXIT_CODE: "provider",
    # The sandbox reported a fault.
    SANDBOX_FAILURE_EXIT_CODE: "provider",
}
"""The owner of each known infrastructure exit code.

An exit code that is not in this map produced no pytest result at all, so the
provider owns it.
"""


def check_exit_kind(exit_code: int) -> CheckExitKind:
    """Return what one grader exit code reports."""
    if exit_code == PASSED_EXIT_CODE:
        return "passed"
    if exit_code == FAILED_EXIT_CODE:
        return "failed"
    return "infrastructure"


def check_exit_owner(exit_code: int) -> CheckExitOwner:
    """Return the party that owns one infrastructure exit code.

    The answer is meaningful only for a code that `check_exit_kind` reports
    as infrastructure.
    """
    return _EXIT_OWNERS.get(exit_code, "provider")


VERIFIER_WORKSPACE_ENV: str = "SATYRN_VERIFIER_WORKSPACE"
"""The trusted variable that names the copied workspace for the grader.

The grader command uses a safe path, so the workspace is not an import
root. The trusted grader reads this variable and adds the workspace to
`sys.path` after every trusted module has loaded.
"""


def write_pytest_config(directory: Path) -> Path:
    """Write the trusted pytest config below one verifier directory.

    pytest climbs from the directory that it runs in to the first config
    file that it finds. The verifier profile grants no read above the
    verifier root, so the trusted config keeps root discovery inside the
    grants and the command names it with `-c`.
    """
    path = directory / PYTEST_CONFIG_FILE
    path.write_text("[pytest]\n")
    return path


def grader_argv(python: Path, config: Path, target: str) -> tuple[str, ...]:
    """Return the trusted pytest command for one expected check.

    `-P` keeps the current directory off `sys.path`. The verifier runs with
    the copied workspace as its working directory, so without a safe path an
    agent module could stand in for pytest.
    """
    return (
        str(python),
        "-P",
        "-m",
        "pytest",
        "-q",
        "-p",
        "no:cacheprovider",
        "-c",
        str(config),
        target,
    )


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

    created: tuple[str, ...]
    modified: tuple[str, ...]
    out_of_layout: tuple[str, ...]


def pristine_map(workspace: Path) -> dict[str, Sha256Hex]:
    """Return the content hash of every regular file below the workspace.

    The agent can create a symbolic link to a host file. Such a link is
    skipped, so the map never reads the file at its target.
    """
    return {
        path.relative_to(workspace).as_posix(): hashlib.sha256(
            path.read_bytes()
        ).hexdigest()
        for path in sorted(workspace.rglob("*"))
        if not path.is_symlink() and path.is_file()
    }


def map_sha256(files: dict[str, Sha256Hex]) -> Sha256Hex:
    """Return one digest over a sorted relative-path and file-digest map."""
    digest = hashlib.sha256()
    for relative in sorted(files):
        digest.update(relative.encode("utf-8"))
        digest.update(b"\0")
        digest.update(files[relative].encode("ascii"))
        digest.update(b"\n")
    return digest.hexdigest()


def workspace_sha256(workspace: Path) -> Sha256Hex:
    """Return one digest over every regular file in a workspace."""
    return map_sha256(pristine_map(workspace))


def _matches(relative: str, patterns: tuple[str, ...]) -> bool:
    return any(fnmatch.fnmatch(relative, pattern) for pattern in patterns)


def layout_report(
    workspace: Path,
    pristine: dict[str, Sha256Hex],
    layout: Layout,
) -> LayoutReport:
    """Compare the workspace with its pristine snapshot and the case layout.

    A deleted path is outside the layout. The case declares the files that
    its workspace holds, and the record has no deleted field, so a deletion
    that this report dropped would read as no change at all.
    """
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
    deleted = tuple(
        sorted(
            path
            for path in pristine.keys() - current.keys()
            if not _matches(path, layout.ignore)
        )
    )
    additions = (
        path for path in (*created, *modified) if not _matches(path, layout.allow)
    )
    # Every deletion is outside the layout, because the layout allows a path
    # that the workspace holds, not a path that the agent removed.
    out_of_layout = tuple(sorted((*additions, *deleted)))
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
