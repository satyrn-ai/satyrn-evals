"""Build the one verifier request that the fixture proof and a trial run."""

from __future__ import annotations

import os
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING

from satyrn_evals.runtime.grade import (
    GRADER_TIMEOUT_SECONDS,
    VERIFIER_WORKSPACE_ENV,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.toolchain import toolchain_path
from satyrn_evals.sandbox.transfer import (
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

if TYPE_CHECKING:
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.sandbox.contract import HostProfile

GRADER_DIRECTORY: str = "grader_tests"
"""The directory below the verifier root that holds the copied grader."""

VERIFIER_DIRECTORIES: tuple[str, ...] = ("logs", "results", "tmp")
"""The directories that a verifier root must hold for one check."""

VERIFIER_WORKSPACE_NAME: str = "verifier-workspace"
"""The directory below the verifier root that holds the workspace snapshot."""

APPLICATION_WORKSPACE_NAME: str = "application-workspace"
"""The directory below the verifier root that holds the application copy."""

APPLICATION_TMP_NAME: str = "application-tmp"
"""The directory below the verifier root that holds application temporary files."""

APPLICATION_URL_ENV: str = "SATYRN_APPLICATION_URL"
"""The verifier environment variable that names the application URL."""


class VerifierRequestError(ValueError):
    """The expected check names no grader file below the verifier root."""


@dataclass(frozen=True)
class VerifierPaths:
    """The verifier paths that one grader request names."""

    root: Path
    """The verifier root. The trusted config and the copied grader sit here."""

    workspace: Path
    """The copied workspace, and the working directory of the check."""

    profile: Path
    """The verifier sandbox profile. Each caller owns the file name."""

    application_profile: Path
    """The application sandbox profile. Each caller owns the file name."""

    log_directory: Path
    """The directory that holds the stdout and stderr of one check."""

    application_workspace: Path
    """The application workspace copy read and write by the application."""

    application_tmp: Path
    """The temporary directory read and write by the application."""


def verifier_paths(  # noqa: PLR0913, PLR0917 - one shared verifier tree builder
    root: Path,
    grader_source: Path,
    workspace_source: Path,
    profile: Path,
    log_directory: Path,
    application_profile: Path | None = None,
) -> VerifierPaths:
    """Create one verifier tree and install the trusted files in it.

    The proof and a trial must build the same tree, or a proof can pass on a
    layout that a trial never creates. This factory owns the directories that
    a check writes, the snapshot names, and the grader copy. Each caller keeps
    only the verifier root, the log directory, and the profile file names that
    it owns.
    """
    root.mkdir(parents=True, exist_ok=True)
    for name in VERIFIER_DIRECTORIES:
        (root / name).mkdir(exist_ok=True)
    application_tmp = root / APPLICATION_TMP_NAME
    application_tmp.mkdir(exist_ok=True)
    workspace = root / VERIFIER_WORKSPACE_NAME
    snapshot_agent_workspace(workspace_source, workspace)
    application_workspace = root / APPLICATION_WORKSPACE_NAME
    snapshot_agent_workspace(workspace_source, application_workspace)
    copy_declared_tree(grader_source, root / GRADER_DIRECTORY)
    return VerifierPaths(
        root=root,
        workspace=workspace,
        profile=profile,
        application_profile=(
            application_profile
            if application_profile is not None
            else root / "application.json"
        ),
        log_directory=log_directory,
        application_workspace=application_workspace,
        application_tmp=application_tmp,
    )


def verifier_environment(
    host: HostProfile,
    root: Path,
    workspace: Path,
    application_port: int | None = None,
) -> dict[str, str]:
    """Return the environment of one grader check.

    The check finds the copied workspace through the trusted variable, so
    the working directory stays off the import path. When the application
    sandbox runs, the same environment names its HTTP interface.
    """
    environment = {
        "PATH": toolchain_path(host),
        "HOME": str(root / "tmp"),
        "TMPDIR": str(root / "tmp"),
        VERIFIER_WORKSPACE_ENV: str(workspace),
        "PYTHONPATH": os.pathsep.join(
            str(path) for path in host.toolchain_paths["python"] if path.is_dir()
        ),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    if application_port is not None:
        environment[APPLICATION_URL_ENV] = f"http://127.0.0.1:{application_port}"
    return environment


def application_environment(
    host: HostProfile, paths: VerifierPaths, application_port: int
) -> dict[str, str]:
    """Return the environment of the application process."""
    return {
        "PATH": toolchain_path(host),
        "HOME": str(paths.application_tmp),
        "TMPDIR": str(paths.application_tmp),
        "PYTHONPATH": os.pathsep.join(
            str(path) for path in host.toolchain_paths["python"] if path.is_dir()
        ),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
        "SATYRN_APPLICATION_PORT": str(application_port),
    }


def application_argv(
    command: tuple[str, ...], python: Path, application_port: int
) -> tuple[str, ...]:
    """Return one application argv with the trusted Python and port values."""
    python_text = str(python)
    port_text = str(application_port)
    return tuple(
        token.replace("{python}", python_text).replace("{port}", port_text)
        for token in command
    )


def application_request(  # noqa: PLR0913, PLR0917 - one shared request builder
    paths: VerifierPaths,
    command: tuple[str, ...],
    index: int,
    host: HostProfile,
    python: Path,
    application_port: int,
) -> CommandRequest:
    """Return the request that runs the application test interface.

    The harness starts this process and stops it after the check. No wait()
    reads timeout_seconds, so the field records the lifecycle limit only.
    """
    return CommandRequest(
        argv=application_argv(command, python, application_port),
        cwd=paths.application_workspace,
        env=application_environment(host, paths, application_port),
        profile_path=paths.application_profile,
        stdout_path=paths.log_directory / f"application-{index}.stdout.log",
        stderr_path=paths.log_directory / f"application-{index}.stderr.log",
        # The runner never waits on this process; stop() ends its lifetime.
        timeout_seconds=GRADER_TIMEOUT_SECONDS,
    )


def grader_target(root: Path, node_id: CheckId) -> str:
    """Return the pytest target of one expected check.

    The check must name a file below the copied grader, because a declared
    path outside it would let the grader escape the verifier tree.
    """
    relative_node, separator, test_id = node_id.partition("::")
    relative = relative_node.removeprefix(f"{GRADER_DIRECTORY}/")
    try:
        path = resolve_declared_path(root / GRADER_DIRECTORY, PurePath(relative))
    except ValueError as error:
        raise VerifierRequestError(
            f"The expected check is not below the grader: {node_id}: {error}"
        ) from error
    if not path.is_file():
        raise VerifierRequestError(
            f"The expected check names a missing grader file: {node_id}"
        )
    return str(path) + (separator + test_id if separator else "")


def verifier_request(  # noqa: PLR0913, PLR0917 - one shared request builder
    paths: VerifierPaths,
    node_id: CheckId,
    index: int,
    host: HostProfile,
    python: Path,
    application_port: int | None = None,
) -> CommandRequest:
    """Return the one request that runs one expected check.

    The trusted config, the `-P` safe path, the copied workspace, and the
    time limit are the same for the proof and for a trial. Only the log
    directory and the profile file name differ, and each caller supplies
    both. When the application sandbox runs, the same environment names its
    HTTP interface.
    """
    return CommandRequest(
        argv=grader_argv(
            python,
            write_pytest_config(paths.root),
            grader_target(paths.root, node_id),
        ),
        cwd=paths.workspace,
        env=verifier_environment(host, paths.root, paths.workspace, application_port),
        profile_path=paths.profile,
        stdout_path=paths.log_directory / f"grader-{index}.stdout.log",
        stderr_path=paths.log_directory / f"grader-{index}.stderr.log",
        timeout_seconds=GRADER_TIMEOUT_SECONDS,
    )
