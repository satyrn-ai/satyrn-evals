"""Prove a case with its baselines in the sandbox, and without a model."""

from __future__ import annotations

import asyncio
import os
import shutil
import socket
import tempfile
from dataclasses import dataclass
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Literal, Protocol, cast, runtime_checkable

from satyrn_evals.runtime.grade import (
    GRADER_TIMEOUT_SECONDS,
    VERIFIER_WORKSPACE_ENV,
    CheckResult,
    build_check_results,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.sandbox.process import CommandRequest
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.provider import SandboxProvider
from satyrn_evals.sandbox.transfer import (
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

if TYPE_CHECKING:
    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.sandbox.contract import HostProfile
    from satyrn_evals.sandbox.process import CommandResult, ProcessRunner

CANARY_FILE: str = "canary"
ENGINE_PROFILE_FILE: str = "engine.json"
VERIFIER_PROFILE_FILE: str = "verifier.json"
GRADER_DIRECTORY: str = "grader_tests"

ProofStage = Literal["case", "provider"]
"""The two owners of one proof fault. A provider fault is not a case fault."""


class ProofFault(RuntimeError):
    """One proof stage failed, and the stage names which party owns it."""

    def __init__(self, stage: ProofStage, message: str) -> None:
        super().__init__(f"The {stage} failed the fixture proof: {message}")
        self.stage: ProofStage = stage


@dataclass(frozen=True)
class ProofResult:
    """The check results of both baselines, and whether the proof passed."""

    known_good: tuple[CheckResult, ...]
    known_broken: tuple[CheckResult, ...]
    passed: bool


@runtime_checkable
class HostedProvider(SandboxProvider, Protocol):
    """A provider that exposes the host profile used to build the profiles."""

    @property
    def host(self) -> HostProfile:
        """Return the host profile that the provider was built from."""
        ...


def _toolchain_executable(host: HostProfile, name: str) -> Path:
    """Return one executable of a required toolchain, or a provider fault."""
    paths = host.toolchain_paths.get(name)
    if paths is None or not paths:
        raise ProofFault("provider", f"The host profile lacks the {name} toolchain")
    for path in paths:
        if path.is_file() and os.access(path, os.X_OK):
            return path
    raise ProofFault("provider", f"The {name} toolchain has no executable")


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = cast("tuple[str, int]", listener.getsockname())
    return address[1]


def _copy_workspace(case: LoadedCase, destination: Path) -> None:
    """Copy the authored workspace without changing the authored directory."""
    try:
        copy_declared_tree(case.workspace, destination)
    except (OSError, ValueError) as error:
        raise ProofFault(
            "case", f"The workspace is not a safe copy source: {error}"
        ) from error


def _copy_grader(case: LoadedCase, destination: Path) -> None:
    """Copy the hidden grader into the verifier sandbox tree."""
    try:
        copy_declared_tree(case.grader, destination)
    except (OSError, ValueError) as error:
        raise ProofFault(
            "case", f"The grader is not a safe copy source: {error}"
        ) from error


def _overlay(baseline: Path, workspace: Path) -> None:
    """Apply one baseline over a copied workspace, without links or specials."""
    overlay = workspace.with_name("overlay")
    try:
        copy_declared_tree(baseline, overlay)
        for path in sorted(overlay.rglob("*")):
            target = workspace / path.relative_to(overlay)
            if path.is_dir():
                target.mkdir(parents=True, exist_ok=True)
            elif path.is_file():
                target.parent.mkdir(parents=True, exist_ok=True)
                path.replace(target)
            else:
                raise ValueError(  # noqa: TRY301 - the loop rejects one bad entry
                    f"Unsupported baseline file: {path}"
                )
    except (OSError, ValueError) as error:
        raise ProofFault(
            "case", f"The {baseline.name} baseline is not a safe overlay: {error}"
        ) from error
    finally:
        shutil.rmtree(overlay, ignore_errors=True)


def _canary(case: LoadedCase) -> str | None:
    """Return the canary marker, or None when the case opts out."""
    path = case.grader / CANARY_FILE
    if not path.exists() and not path.is_symlink():
        return None
    if path.is_symlink() or not path.is_file():
        raise ProofFault("case", f"The grader canary is not a regular file: {path}")
    try:
        token = path.read_text().strip()
    except OSError as error:
        raise ProofFault("case", f"The grader canary is unreadable: {error}") from error
    if not token:
        raise ProofFault("case", "The grader canary file is empty")
    return token


def _assert_canary_absent(workspace: Path, token: str | None, baseline: Path) -> None:
    """Refuse a workspace snapshot that holds the hidden grader marker."""
    if token is None:
        return
    encoded = token.encode()
    for path in sorted(workspace.rglob("*")):
        if not path.is_file():
            continue
        try:
            content = path.read_bytes()
        except OSError as error:
            raise ProofFault(
                "case", f"A workspace file is unreadable: {path}: {error}"
            ) from error
        if encoded in content:
            relative = path.relative_to(workspace).as_posix()
            raise ProofFault(
                "case",
                f"The {baseline.name} workspace leaks the canary in {relative}",
            )


def _create_runner(provider: SandboxProvider) -> ProcessRunner:
    try:
        return provider.create_runner()
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed to create the runner: {error}"
        ) from error


def _write_profiles(  # noqa: PLR0913, PLR0917 - one proof names its phase values
    provider: SandboxProvider,
    host: HostProfile,
    case: LoadedCase,
    root: Path,
    workspace: Path,
    hardware: bool,  # noqa: FBT001 - the approved proof interface names it
) -> Path:
    """Build the inference-engine profile and the verifier profile."""
    try:
        provider.preflight()
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed preflight: {error}"
        ) from error
    for name in case.spec.sandbox.toolchains:
        _toolchain_executable(host, name)
    _toolchain_executable(host, "python")
    scratch = root / "scratch"
    scratch.mkdir()
    verifier_root = root / "verifier"
    verifier_profile = root / VERIFIER_PROFILE_FILE
    try:
        provider.write_profile(
            ProfileRequest(
                phase="inference",
                trial_root=root,
                workspace=workspace,
                verifier_root=None,
                scratch_root=scratch,
                pi_state=None,
                inference_port=_port(),
                hardware=hardware,
                toolchains=case.spec.sandbox.toolchains,
            ),
            root / ENGINE_PROFILE_FILE,
        )
        provider.write_profile(
            ProfileRequest(
                phase="verifier",
                trial_root=root,
                workspace=workspace,
                verifier_root=verifier_root,
                scratch_root=scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
            ),
            verifier_profile,
        )
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed to build the profiles: {error}"
        ) from error
    return verifier_profile


def _environment(
    host: HostProfile, verifier_root: Path, verifier_workspace: Path
) -> dict[str, str]:
    parents = sorted(
        {
            str(path.parent)
            for paths in host.toolchain_paths.values()
            for path in paths
            if path.is_file()
        }
    )
    return {
        "PATH": os.pathsep.join(
            [*parents, "/run/current-system/sw/bin", "/usr/bin:/bin"]
        ),
        "HOME": str(verifier_root / "tmp"),
        "TMPDIR": str(verifier_root / "tmp"),
        VERIFIER_WORKSPACE_ENV: str(verifier_workspace),
        "PYTHONPATH": os.pathsep.join(
            str(path) for path in host.toolchain_paths["python"] if path.is_dir()
        ),
        "NO_COLOR": "1",
        "PYTHONDONTWRITEBYTECODE": "1",
    }


def _grader_request(  # noqa: PLR0913, PLR0917 - one command names its sandbox paths
    node_id: CheckId,
    index: int,
    host: HostProfile,
    python: Path,
    verifier_root: Path,
    verifier_workspace: Path,
    profile: Path,
) -> CommandRequest:
    relative_node, separator, test_id = node_id.partition("::")
    relative = relative_node.removeprefix(f"{GRADER_DIRECTORY}/")
    try:
        test_path = resolve_declared_path(
            verifier_root / GRADER_DIRECTORY, PurePath(relative)
        )
    except ValueError as error:
        raise ProofFault(
            "case", f"The expected check is not below the grader: {node_id}: {error}"
        ) from error
    if not test_path.is_file():
        raise ProofFault(
            "case", f"The expected check names a missing grader file: {node_id}"
        )
    target = str(test_path) + (separator + test_id if separator else "")
    return CommandRequest(
        argv=grader_argv(python, write_pytest_config(verifier_root), target),
        cwd=verifier_workspace,
        env=_environment(host, verifier_root, verifier_workspace),
        profile_path=profile,
        stdout_path=verifier_root / "logs" / f"grader-{index}.stdout.log",
        stderr_path=verifier_root / "logs" / f"grader-{index}.stderr.log",
        timeout_seconds=GRADER_TIMEOUT_SECONDS,
    )


async def _run(runner: ProcessRunner, request: CommandRequest) -> CommandResult:
    try:
        return await runner.run(request)
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed to run the grader: {error}"
        ) from error


async def _prove_fixture_async(
    provider: SandboxProvider,
    host: HostProfile,
    case: LoadedCase,
    baseline: Path,
    hardware: bool,  # noqa: FBT001 - the approved proof interface names it
) -> tuple[CheckResult, ...]:
    with tempfile.TemporaryDirectory(prefix="satyrn-fixture-proof-") as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        _copy_workspace(case, workspace)
        _overlay(baseline, workspace)
        _assert_canary_absent(workspace, _canary(case), baseline)
        verifier_root = root / "verifier"
        for name in ("logs", "results", "tmp"):
            (verifier_root / name).mkdir(parents=True, exist_ok=True)
        profile = _write_profiles(provider, host, case, root, workspace, hardware)
        _copy_grader(case, verifier_root / GRADER_DIRECTORY)
        verifier_workspace = verifier_root / "verifier-workspace"
        try:
            snapshot_agent_workspace(workspace, verifier_workspace)
        except (OSError, ValueError) as error:
            raise ProofFault(
                "case", f"The workspace snapshot failed: {error}"
            ) from error
        python = _toolchain_executable(host, "python")
        runner = _create_runner(provider)
        exit_codes: dict[CheckId, int | None] = {}
        for index, node_id in enumerate(case.expected_checks, start=1):
            request = _grader_request(
                node_id,
                index,
                host,
                python,
                verifier_root,
                verifier_workspace,
                profile,
            )
            result = await _run(runner, request)
            exit_codes[node_id] = result.exit_code
        return build_check_results(case.expected_checks, exit_codes)


def prove_fixture(
    provider: SandboxProvider,
    host: HostProfile,
    case: LoadedCase,
    fixture: Path,
    hardware: bool,  # noqa: FBT001 - the approved proof interface names it
) -> tuple[CheckResult, ...]:
    """Copy one baseline over the case workspace and run the grader."""
    return asyncio.run(_prove_fixture_async(provider, host, case, fixture, hardware))


def prove(case: LoadedCase, provider: SandboxProvider) -> ProofResult:
    """Prove both baselines without a model, a network, or a GPU."""
    if not isinstance(provider, HostedProvider):
        raise ProofFault(
            "provider",
            "The provider does not expose the host profile that the proof needs",
        )
    host = provider.host
    known_good = prove_fixture(provider, host, case, case.known_good, hardware=False)
    known_broken = prove_fixture(
        provider, host, case, case.known_broken, hardware=False
    )
    broken_failures = tuple(
        check.id for check in known_broken if check.status == "failed"
    )
    passed = (
        all(check.status == "passed" for check in known_good)
        and len(broken_failures) == 1
    )
    return ProofResult(
        known_good=known_good,
        known_broken=known_broken,
        passed=passed,
    )
