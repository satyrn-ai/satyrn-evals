"""Prove a case with its baselines in the sandbox, and without a model."""

from __future__ import annotations

import asyncio
import platform
import shutil
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, Literal, Protocol, runtime_checkable

from satyrn_evals.runtime.grade import (
    CheckResult,
    build_check_results,
    check_exit_kind,
    check_exit_owner,
)
from satyrn_evals.runtime.verifier import (
    APPLICATION_TMP_NAME,
    APPLICATION_WORKSPACE_NAME,
    ApplicationFault,
    VerifierPaths,
    VerifierRequestError,
    application_probe_request,
    application_request,
    run_with_application,
    verifier_paths,
    verifier_request,
)
from satyrn_evals.sandbox.loopback import loopback_port
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.provider import SandboxProvider
from satyrn_evals.sandbox.toolchain import ToolchainError, toolchain_executable
from satyrn_evals.sandbox.transfer import copy_declared_tree

if TYPE_CHECKING:
    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.sandbox.contract import HostProfile
    from satyrn_evals.sandbox.process import (
        CommandRequest,
        CommandResult,
        ProcessRunner,
    )

CANARY_FILE: str = "canary"
ENGINE_PROFILE_FILE: str = "engine.json"
VERIFIER_PROFILE_FILE: str = "verifier.json"
APPLICATION_PROFILE_FILE: str = "application.json"
PROBE_PROFILE_FILE: str = "probe.json"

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
    try:
        return toolchain_executable(host, name)
    except ToolchainError as error:
        raise ProofFault("provider", str(error)) from error


def _copy_workspace(case: LoadedCase, destination: Path) -> None:
    """Copy the authored workspace without changing the authored directory."""
    try:
        copy_declared_tree(case.workspace, destination)
    except (OSError, ValueError) as error:
        raise ProofFault(
            "case", f"The workspace is not a safe copy source: {error}"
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
    application_port: int,
) -> tuple[Path, Path, Path | None]:
    """Build the inference, verifier, application, and optional probe profiles."""
    try:
        provider.preflight(root)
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
    application_profile = root / APPLICATION_PROFILE_FILE
    probe = case.spec.interface.probe
    probe_profile = root / PROBE_PROFILE_FILE if probe is not None else None
    try:
        provider.write_profile(
            ProfileRequest(
                phase="inference",
                trial_root=root,
                workspace=workspace,
                verifier_root=None,
                scratch_root=scratch,
                pi_state=None,
                inference_port=loopback_port(),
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
                application_port=application_port,
            ),
            verifier_profile,
        )
        provider.write_profile(
            ProfileRequest(
                phase="application",
                trial_root=root,
                workspace=verifier_root / APPLICATION_WORKSPACE_NAME,
                verifier_root=None,
                scratch_root=verifier_root / APPLICATION_TMP_NAME,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
                application_port=application_port,
            ),
            application_profile,
        )
        if probe is not None:
            provider.write_profile(
                ProfileRequest(
                    phase="application",
                    trial_root=root,
                    workspace=verifier_root / APPLICATION_WORKSPACE_NAME,
                    verifier_root=None,
                    scratch_root=verifier_root / "probe-results",
                    pi_state=None,
                    inference_port=None,
                    hardware=False,
                    toolchains=("python",),
                    application_port=application_port,
                    probe_script=verifier_root / "probe" / Path(probe).name,
                ),
                root / PROBE_PROFILE_FILE,
            )
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed to build the profiles: {error}"
        ) from error
    return verifier_profile, application_profile, probe_profile


def _grader_request(  # noqa: PLR0913, PLR0917 - one shared request builder
    paths: VerifierPaths,
    node_id: CheckId,
    index: int,
    host: HostProfile,
    python: Path,
    application_port: int,
) -> CommandRequest:
    """Return the shared verifier request, or a case fault for a bad check."""
    try:
        return verifier_request(paths, node_id, index, host, python, application_port)
    except VerifierRequestError as error:
        raise ProofFault("case", str(error)) from error


async def _run_check(
    runner: ProcessRunner,
    request: CommandRequest,
    application: CommandRequest,
    probe: CommandRequest | None = None,
    probe_result: Path | None = None,
) -> CommandResult:
    """Run one check with the application up, and stop the application after it.

    A fault of the application or of its stop must not replace the fault of
    the check, because the check fault names the party that owns the failure.
    """
    try:
        return await run_with_application(
            runner,
            application,
            request,
            probe=probe,
            probe_result=probe_result,
        )
    except ApplicationFault as error:
        raise ProofFault("provider", str(error)) from error
    except Exception as error:
        raise ProofFault(
            "provider", f"The provider failed during the check: {error}"
        ) from error


async def _prove_fixture_async(
    provider: SandboxProvider,
    host: HostProfile,
    case: LoadedCase,
    baseline: Path,
    hardware: bool,  # noqa: FBT001 - the approved proof interface names it
) -> tuple[CheckResult, ...]:
    temporary_parent = (
        host.source_path.parent if platform.system() == "Darwin" else None
    )
    with tempfile.TemporaryDirectory(
        prefix="satyrn-fixture-proof-", dir=temporary_parent
    ) as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        _copy_workspace(case, workspace)
        _overlay(baseline, workspace)
        _assert_canary_absent(workspace, _canary(case), baseline)
        verifier_root = root / "verifier"
        application_port = loopback_port()
        profile, application_profile, probe_profile = _write_profiles(
            provider, host, case, root, workspace, hardware, application_port
        )
        probe = case.spec.interface.probe
        try:
            paths = verifier_paths(
                verifier_root,
                case.grader,
                workspace,
                profile,
                verifier_root / "logs",
                application_profile,
                probe_source=case.grader / probe if probe is not None else None,
                probe_profile=probe_profile,
            )
        except (OSError, ValueError) as error:
            raise ProofFault(
                "case", f"The verifier tree is not a safe copy source: {error}"
            ) from error
        python = _toolchain_executable(host, "python")
        runner = _create_runner(provider)
        exit_codes: dict[CheckId, int | None] = {}
        for index, node_id in enumerate(case.expected_checks, start=1):
            request = _grader_request(
                paths, node_id, index, host, python, application_port
            )
            application = application_request(
                paths,
                case.spec.interface.command,
                index,
                host,
                python,
                application_port,
            )
            probe = (
                application_probe_request(paths, index, host, python, application_port)
                if paths.probe_script is not None
                else None
            )
            result = await _run_check(
                runner, request, application, probe, paths.probe_result
            )
            _require_check_exit(node_id, result.exit_code)
            exit_codes[node_id] = result.exit_code
        return build_check_results(case.expected_checks, exit_codes)


def _require_check_exit(node_id: CheckId, exit_code: int) -> None:
    """Refuse a grader exit that is not a pass or a check failure.

    A known-broken baseline is qualified by exactly one check that fails with
    the pytest failure code. A sandbox fault, a timeout, or a pytest error
    must stop the proof, because such an exit says nothing about whether the
    grader detects the intended defect.
    """
    if check_exit_kind(exit_code) != "infrastructure":
        return
    raise ProofFault(
        check_exit_owner(exit_code),
        f"The grader exited {exit_code} for {node_id}, and a check reports "
        "only 0 (passed) or 1 (failed)",
    )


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
    passed = all(
        check.status == "passed" for check in known_good
    ) and broken_failures == (case.known_broken_check,)
    return ProofResult(
        known_good=known_good,
        known_broken=known_broken,
        passed=passed,
    )
