"""Build the one verifier request that the fixture proof and a trial run."""

from __future__ import annotations

import asyncio
import contextlib
import os
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Literal

from satyrn_evals.runtime.grade import (
    GRADER_TIMEOUT_SECONDS,
    VERIFIER_WORKSPACE_ENV,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.toolchain import toolchain_path
from satyrn_evals.sandbox.transfer import (
    copy_declared_file,
    copy_declared_tree,
    ensure_declared_directory,
    resolve_declared_path,
    snapshot_agent_workspace,
)

if TYPE_CHECKING:
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.sandbox.contract import HostProfile
    from satyrn_evals.sandbox.process import (
        CommandResult,
        ProcessRunner,
        RunningCommand,
    )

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

PROBE_RESULT_ENV: str = "SATYRN_PROBE_RESULT"
"""The environment variable that names the latest application probe result."""


class VerifierRequestError(ValueError):
    """The expected check names no grader file below the verifier root."""


class ApplicationFault(RuntimeError):
    """The application sandbox or cleanup failed after or during a stop."""

    def __init__(self, kind: Literal["sandbox", "cleanup"], message: str) -> None:
        super().__init__(message)
        self.kind = kind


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

    probe_script: Path | None
    """The copied application probe, or None when the case declares no probe."""

    probe_result: Path | None
    """The latest application probe result, or None without a probe."""

    probe_profile: Path | None
    """The application probe sandbox profile, or None without a probe."""


def verifier_paths(  # noqa: PLR0913, PLR0917 - one shared verifier tree builder
    root: Path,
    grader_source: Path,
    workspace_source: Path,
    profile: Path,
    log_directory: Path,
    application_profile: Path,
    probe_source: Path | None = None,
    probe_profile: Path | None = None,
) -> VerifierPaths:
    """Create one verifier tree and install the trusted files in it.

    The proof and a trial must build the same tree, or a proof can pass on a
    layout that a trial never creates. This factory owns the directories that
    a check writes, the snapshot names, and the grader copy. Each caller keeps
    only the verifier root, the log directory, and the profile file names that
    it owns.
    """
    if probe_source is not None and probe_profile is None:
        raise VerifierRequestError(
            f"The application probe requires a sandbox profile: {probe_source}"
        )
    if probe_source is None and probe_profile is not None:
        raise VerifierRequestError(
            f"A probe sandbox profile requires a probe source: {probe_profile}"
        )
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
    probe_script: Path | None = None
    probe_result: Path | None = None
    if probe_source is not None:
        if probe_source.is_symlink() or not probe_source.is_file():
            raise VerifierRequestError(
                f"The application probe is not a regular file: {probe_source}"
            )
        probe_script = root / "probe" / probe_source.name
        try:
            copy_declared_file(probe_source, probe_script)
        except (OSError, ValueError) as error:
            raise VerifierRequestError(
                f"The application probe is not a safe copy source: "
                f"{probe_source}: {error}"
            ) from error
        probe_result = root / "probe-results" / "result.json"
        ensure_declared_directory(probe_result.parent)
    return VerifierPaths(
        root=root,
        workspace=workspace,
        profile=profile,
        application_profile=application_profile,
        log_directory=log_directory,
        application_workspace=application_workspace,
        application_tmp=application_tmp,
        probe_script=probe_script,
        probe_result=probe_result,
        probe_profile=probe_profile,
    )


def verifier_environment(
    host: HostProfile,
    root: Path,
    workspace: Path,
    application_port: int,
    probe_result: Path | None = None,
) -> dict[str, str]:
    """Return the environment of one grader check.

    The check finds the copied workspace through the trusted variable, so
    the working directory stays off the import path. The same environment
    names the HTTP interface of the application sandbox.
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
        APPLICATION_URL_ENV: f"http://127.0.0.1:{application_port}",
    }
    if probe_result is not None:
        environment[PROBE_RESULT_ENV] = str(probe_result)
    return environment


def application_environment(host: HostProfile, paths: VerifierPaths) -> dict[str, str]:
    """Return the environment of the application process.

    The loopback port reaches the application through the `{port}` argv
    substitution, so the environment holds no port value.
    """
    return {
        "PATH": toolchain_path(host),
        "HOME": str(paths.application_tmp),
        "TMPDIR": str(paths.application_tmp),
        "PYTHONPATH": os.pathsep.join(
            str(path) for path in host.toolchain_paths["python"] if path.is_dir()
        ),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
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
    """Return the request that runs the application test interface."""
    return CommandRequest(
        argv=application_argv(command, python, application_port),
        cwd=paths.application_workspace,
        env=application_environment(host, paths),
        profile_path=paths.application_profile,
        stdout_path=paths.log_directory / f"application-{index}.stdout.log",
        stderr_path=paths.log_directory / f"application-{index}.stderr.log",
        timeout_seconds=GRADER_TIMEOUT_SECONDS,
    )


def application_probe_request(
    paths: VerifierPaths,
    index: int,
    host: HostProfile,
    python: Path,
    application_port: int,
) -> CommandRequest:
    """Return the request that runs the copied application probe.

    The probe profile owns the application loopback port rule. The probe runs
    before the HTTP application starts, so its environment has no application
    URL.
    """
    if (
        paths.probe_script is None
        or paths.probe_result is None
        or paths.probe_profile is None
    ):
        raise VerifierRequestError("The application probe request requires probe paths")
    environment = application_environment(host, paths)
    environment[PROBE_RESULT_ENV] = str(paths.probe_result)
    return CommandRequest(
        argv=(str(python), "-P", str(paths.probe_script)),
        cwd=paths.application_workspace,
        env=environment,
        profile_path=paths.probe_profile,
        stdout_path=paths.log_directory / f"probe-{index}.stdout.log",
        stderr_path=paths.log_directory / f"probe-{index}.stderr.log",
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


def application_fault(
    result: CommandResult,
) -> tuple[Literal["sandbox", "cleanup"], str] | None:
    """Return the fault kind and message of one application result.

    A provider records a cleanup fault on the command instead of raising it,
    and `wait()` collects that fault and a worker fault into the result. A
    normal application exit leaves both fields empty, because an application
    that exits early is a failed check and not an infrastructure fault.
    """
    if result.error_stage is not None:
        message = (
            f"The application sandbox failed at the {result.error_stage} stage: "
            f"{result.cleanup_error}"
        )
        return ("sandbox", message)
    if result.cleanup_error is not None:
        return ("cleanup", f"The application cleanup failed: {result.cleanup_error}")
    return None


async def _stop_application(running: RunningCommand) -> None:
    """Stop the application, and raise ApplicationFault on a stop fault.

    A provider records a cleanup fault on the command instead of raising it,
    and `wait()` collects that fault and an application sandbox fault into one
    result. `stop()` has already ended the process, so `wait()` returns at
    once instead of waiting for the application to exit.
    """
    try:
        await running.stop()
        result = await running.wait()
    except Exception as error:
        raise ApplicationFault(
            "cleanup", f"The provider failed to stop the application: {error}"
        ) from error
    fault = application_fault(result)
    if fault is not None:
        kind, message = fault
        raise ApplicationFault(kind, message)


def _remove_probe_result(probe_result: Path) -> None:
    """Remove an old regular result or link, and refuse another path type."""
    if probe_result.is_symlink() or probe_result.is_file():
        probe_result.unlink(missing_ok=True)
    elif probe_result.exists():
        raise ValueError(
            f"The application probe result is not a file or link: {probe_result}"
        )


async def run_with_application(
    runner: ProcessRunner,
    application: CommandRequest,
    check: CommandRequest,
    *,
    probe: CommandRequest | None = None,
    probe_result: Path | None = None,
) -> CommandResult:
    """Run one optional probe and one check with the application up.

    A normal nonzero probe exit leaves the grading decision to the check. A
    probe timeout returns its infrastructure result. A provider fault prevents
    application startup. A check fault wins over a stop fault.
    """
    if probe is not None:
        if probe_result is None:
            raise ValueError("The application probe result path is required")
        await asyncio.to_thread(_remove_probe_result, probe_result)
        probe_outcome = await runner.run(probe)
        if probe_outcome.timed_out:
            return probe_outcome
        fault = application_fault(probe_outcome)
        if fault is not None:
            kind, message = fault
            raise ApplicationFault(kind, message)
    running = await runner.start(application)
    try:
        result = await runner.run(check)
    except BaseException:
        with contextlib.suppress(ApplicationFault):
            await _stop_application(running)
        raise
    await _stop_application(running)
    return result


def verifier_request(  # noqa: PLR0913, PLR0917 - one shared request builder
    paths: VerifierPaths,
    node_id: CheckId,
    index: int,
    host: HostProfile,
    python: Path,
    application_port: int,
) -> CommandRequest:
    """Return the one request that runs one expected check.

    The trusted config, the `-P` safe path, the copied workspace, and the
    time limit are the same for the proof and for a trial. Only the log
    directory and the profile file name differ, and each caller supplies
    both. The same environment names the HTTP interface of the application.
    """
    return CommandRequest(
        argv=grader_argv(
            python,
            write_pytest_config(paths.root),
            grader_target(paths.root, node_id),
        ),
        cwd=paths.workspace,
        env=verifier_environment(
            host,
            paths.root,
            paths.workspace,
            application_port,
            paths.probe_result,
        ),
        profile_path=paths.profile,
        stdout_path=paths.log_directory / f"grader-{index}.stdout.log",
        stderr_path=paths.log_directory / f"grader-{index}.stderr.log",
        timeout_seconds=GRADER_TIMEOUT_SECONDS,
    )
