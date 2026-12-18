"""Own one agent trial, its local inference, and its verifier sandbox."""

from __future__ import annotations

import hashlib
import os
import platform
import re
import shutil
import socket
import subprocess
from pathlib import Path, PurePath
from typing import TYPE_CHECKING, Literal, cast

from satyrn_evals.runtime.grade import (
    GRADER_TIMEOUT_SECONDS,
    VERIFIER_WORKSPACE_ENV,
    grader_argv,
    write_pytest_config,
)
from satyrn_evals.runtime.record import (
    CleanupBlock,
    HardwareBlock,
    PreflightBlock,
    SandboxMetadata,
)
from satyrn_evals.sandbox.agent import PI_AGENT
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from satyrn_evals.sandbox.inference import LocalQwenServer
from satyrn_evals.sandbox.pi_config import write_pi_models
from satyrn_evals.sandbox.process import CommandRequest, CommandResult, ProcessRunner
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.transfer import (
    copy_declared_tree,
    resolve_declared_path,
    snapshot_agent_workspace,
)

if TYPE_CHECKING:
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.runtime.attempt import Attempt
    from satyrn_evals.sandbox.provider import SandboxProvider

type InternalStage = Literal[
    "preflight",
    "proxy",
    "hardware",
    "agent",
    "verifier",
    "cleanup",
]
"""The internal stage that raised one fault. The proxy stage is not public."""

AGENT_NETWORK_POLICY: Literal["loopback-only"] = "loopback-only"
"""The network policy that the Nono agent phase builds and serves."""

PI_VERSION_ARGUMENT: str = "--version"
"""The one argument that asks the host Pi executable for its version."""

AGENT_VERSION_TIMEOUT_SECONDS: int = 60
"""The time limit for the one version probe of the host agent executable."""

_SEMANTIC_VERSION = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
"""The complete semantic version that one agent version report must hold.

The whole report must be one `major.minor.patch` version. Pre-release
suffixes, a fourth part, and extra text name something other than the frozen
release, so the probe does not match a prefix of them.
"""


def _reported_version(executable: Path, argument: str) -> str:
    """Return the one semantic version that a host executable reports.

    The supported `pi --version` output is one line on stdout with the version
    only. The probe reads stdout alone and refuses a non-empty stderr, because
    the two streams must not combine into one version. A suffix, a fourth part,
    or extra text is a fault and not a prefix match.
    """
    try:
        completed = subprocess.run(  # noqa: S603 - the host profile names the executable
            [str(executable), argument],
            capture_output=True,
            text=True,
            timeout=AGENT_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise AttemptStageError(
            "preflight", f"The host profile agent executable does not run: {error}"
        ) from error
    if completed.returncode != 0:
        raise AttemptStageError(
            "preflight",
            "The host profile agent executable exited "
            f"{completed.returncode} for {argument}",
        )
    reported = completed.stdout.strip()
    diagnostic = completed.stderr.strip()
    if diagnostic:
        raise AttemptStageError(
            "preflight",
            "The host profile agent executable writes text on stderr for "
            f"{argument}, so the version report is ambiguous: {diagnostic!r}",
        )
    if _SEMANTIC_VERSION.fullmatch(reported) is None:
        raise AttemptStageError(
            "preflight",
            "The host profile agent executable reports no semantic version "
            f"for {argument}: {reported!r}",
        )
    return reported


class AttemptStageError(RuntimeError):
    """One attempt stage failed, and the stage names where it failed."""

    def __init__(self, stage: InternalStage, message: str) -> None:
        super().__init__(message)
        self.stage: InternalStage = stage


def _seed_failure_message(error: subprocess.CalledProcessError) -> str:
    """Return the seed fault message with the diagnostic that the command printed.

    The message keeps the command and the exit status of the fault. It adds the
    stderr text, or the stdout text when stderr is empty, and it adds nothing
    from the environment that the step passes to the command.
    """
    # subprocess reports these two streams as untyped, and this step never
    # captures text, so each stream is bytes or None.
    stderr = cast("bytes | None", error.stderr) or b""
    stdout = cast("bytes | None", error.stdout) or b""
    diagnostic = stderr.decode(errors="replace").strip()
    if not diagnostic:
        diagnostic = stdout.decode(errors="replace").strip()
    if not diagnostic:
        return str(error)
    return f"{str(error).rstrip('.')}: {diagnostic}"


def _loopback_port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        address = cast("tuple[str, int]", listener.getsockname())
        return address[1]


class AttemptSandbox:
    """The provider, the profiles, and the commands of one trial."""

    def __init__(self, attempt: Attempt, provider: SandboxProvider) -> None:
        self.attempt = attempt
        self.host_profile_path = attempt.config.host_profile_path
        self.host: HostProfile | None = None
        self.provider = provider
        self.runner: ProcessRunner | None = None
        self.server: LocalQwenServer | None = None
        self.agent_profile_path = attempt.artifacts / "sandbox-agent.json"
        self.verifier_profile_path = attempt.artifacts / "sandbox-verifier.json"
        self.inference_profile_path = attempt.artifacts / "sandbox-inference.json"
        self.verifier_root = attempt.artifacts / "verifier"
        self.verifier_workspace = self.verifier_root / "verifier-workspace"
        self.scratch = attempt.artifacts / "scratch"
        self.pi_state = attempt.artifacts / "pi"
        self.port: int | None = None
        self._snapshot_ready = False
        self._provider_revision = "unavailable"
        self._inference_package_revision = "unavailable"
        self._agent_profile_sha256 = ""
        self._verifier_profile_sha256 = ""
        self._inference_profile_sha256 = ""
        self._host_profile_sha256 = ""
        self._hardware = HardwareBlock(
            requested=True, qualified=False, offload_evidence=""
        )
        self._preflight = PreflightBlock(qualified=False, capabilities=())
        self._cleanup = CleanupBlock(complete=False, error=None)
        attempt.sandbox = self
        attempt.sandbox_metadata = self.metadata()

    def metadata(self) -> SandboxMetadata:
        """Return one frozen sandbox block for the public record."""
        return SandboxMetadata(
            provider=self.attempt.config.sandbox_provider,
            package_revision=self._provider_revision,
            inference_package_revision=self._inference_package_revision,
            agent_profile_sha256=self._agent_profile_sha256,
            verifier_profile_sha256=self._verifier_profile_sha256,
            inference_profile_sha256=self._inference_profile_sha256,
            host_profile_sha256=self._host_profile_sha256,
            platform=platform.system(),
            architecture=platform.machine(),
            hardware=self._hardware,
            preflight=self._preflight,
            cleanup=self._cleanup,
        )

    def _check_case(self, host: HostProfile) -> None:
        """Refuse a case that the host profile or the agent phase cannot serve."""
        declared = self.attempt.case.spec.sandbox.network
        if declared != AGENT_NETWORK_POLICY:
            raise AttemptStageError(
                "preflight",
                f"The agent phase serves {AGENT_NETWORK_POLICY}, not {declared}",
            )
        missing = [
            name
            for name in self.attempt.case.spec.sandbox.toolchains
            if name not in host.toolchain_paths
        ]
        if missing:
            raise AttemptStageError(
                "preflight",
                f"The host profile lacks toolchains: {', '.join(missing)}",
            )

    def _check_agent_version(self) -> None:
        """Require the host agent executable to report the recorded version.

        The public record names the frozen agent version. A Pi executable that
        reports another version would make that record false, so the trial
        stops before inference or agent startup.
        """
        agent = self.attempt.agent
        if agent.toolchain != PI_AGENT.toolchain:
            return
        reported = _reported_version(
            self._executable(agent.toolchain), PI_VERSION_ARGUMENT
        )
        if reported != agent.version:
            raise AttemptStageError(
                "preflight",
                f"The host profile runs {agent.name} {reported}, "
                f"and the record names {agent.name} {agent.version}",
            )

    async def start_verifier(self) -> None:
        """Prepare all profiles without starting inference or an agent."""
        try:
            host = load_host_profile(self.host_profile_path)
            self._check_case(host)
            self.host = host
            self._check_agent_version()
            provider = self.provider
            self._provider_revision = provider.package_revision()
            self._inference_package_revision = host.inference_package_revision
            self._host_profile_sha256 = hashlib.sha256(
                self.host_profile_path.read_bytes()
            ).hexdigest()
            result = provider.preflight()
            self._preflight = PreflightBlock(
                qualified=True, capabilities=tuple(result.capabilities)
            )
            self.port = _loopback_port()
            self.scratch.mkdir(parents=True, exist_ok=True)
            self.pi_state.mkdir(parents=True, exist_ok=True)
            agent_request = ProfileRequest(
                phase="agent",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=self.pi_state,
                inference_port=self.port,
                hardware=False,
            )
            verifier_request = ProfileRequest(
                phase="verifier",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
            )
            inference_request = ProfileRequest(
                phase="inference",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=self.port,
                hardware=True,
            )
            self._agent_profile_sha256 = provider.write_profile(
                agent_request, self.agent_profile_path
            )
            self._verifier_profile_sha256 = provider.write_profile(
                verifier_request, self.verifier_profile_path
            )
            self._inference_profile_sha256 = provider.write_profile(
                inference_request, self.inference_profile_path
            )
            write_pi_models(self.pi_state / "agent/models.json", self.port)
            self.runner = provider.create_runner()
            self._hardware = HardwareBlock(
                requested=False, qualified=False, offload_evidence=""
            )
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("preflight", str(error)) from error

    async def start(self) -> None:
        await self.start_verifier()
        if not self.attempt.agent.requires_inference:
            self._hardware = HardwareBlock(
                requested=False, qualified=False, offload_evidence=""
            )
            return
        try:
            self._hardware = HardwareBlock(
                requested=True, qualified=False, offload_evidence=""
            )
            self.server = await LocalQwenServer.start(
                self._require_host(),
                self._require_runner("hardware"),
                self.inference_profile_path,
                self.attempt.artifacts,
                self._require_port(),
            )
            self._hardware = HardwareBlock(
                requested=True,
                qualified=True,
                offload_evidence=self.server.offload_evidence,
            )
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("hardware", str(error)) from error

    def _executable(self, name: str) -> Path:
        if self.host is None:
            raise AttemptStageError("preflight", "The host profile is not loaded")
        paths = self.host.toolchain_paths.get(name)
        if paths is None:
            raise AttemptStageError("preflight", f"Unknown toolchain: {name}")
        for path in paths:
            if path.is_file() and os.access(path, os.X_OK):
                return path
        raise AttemptStageError("preflight", f"No executable for toolchain {name}")

    def _require_host(self) -> HostProfile:
        if self.host is None:
            raise AttemptStageError("preflight", "The host profile is not loaded")
        return self.host

    def _require_runner(self, stage: InternalStage) -> ProcessRunner:
        if self.runner is None:
            raise AttemptStageError(stage, "The sandbox runner is not ready")
        return self.runner

    def _require_port(self) -> int:
        if self.port is None:
            raise AttemptStageError("hardware", "No loopback port was reserved")
        return self.port

    def _require_agent_hardware(self) -> None:
        agent = self.attempt.agent
        if agent.requires_inference and self.server is None:
            raise AttemptStageError("hardware", "Local inference is not ready")
        self._require_port()

    def _base_environment(self) -> dict[str, str]:
        host = self._require_host()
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
                [
                    *parents,
                    "/run/current-system/sw/bin",
                    "/usr/bin:/bin",
                ]
            ),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    async def run_agent(self, instruction: str) -> CommandResult:
        result = await self._run_agent_command(instruction)
        if result.cleanup_error is not None and result.cleanup_error.startswith(
            "proxy:"
        ):
            raise AttemptStageError("proxy", result.cleanup_error)
        return result

    async def _run_agent_command(self, instruction: str) -> CommandResult:
        try:
            agent = self.attempt.agent
            self._require_agent_hardware()
            home = self.pi_state / "home"
            home.mkdir(parents=True, exist_ok=True)
            environment = self._base_environment()
            environment.update(
                {
                    "HOME": str(home),
                    "TMPDIR": str(self.scratch),
                    "PI_CODING_AGENT_DIR": str(self.pi_state / "agent"),
                    "UV_PROJECT_ENVIRONMENT": str(self.scratch / "agent-venv"),
                    "UV_CACHE_DIR": str(self.scratch / "uv-cache"),
                }
            )
            environment.update(self._seed_project_environment())
            request = CommandRequest(
                argv=agent.command_factory(
                    self._executable(agent.toolchain), instruction
                ),
                cwd=self.attempt.workspace,
                env=environment,
                profile_path=self.agent_profile_path,
                stdout_path=self.attempt.artifacts / "agent.trace.jsonl",
                stderr_path=self.attempt.artifacts / "agent.stderr.log",
                timeout_seconds=agent.timeout_seconds,
            )
            return await self._require_runner("agent").run(request)
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("agent", str(error)) from error

    def _seed_project_environment(self) -> dict[str, str]:
        """Copy a prepared Python environment into the trial, offline.

        The sandbox has no package index. A project with a lock file gets a
        cached environment built on the host, copied into the scratch space,
        and pinned with UV_OFFLINE so the agent can run its tests.
        """
        lock = self.attempt.workspace / "uv.lock"
        if not lock.exists():
            return {}
        host = self._require_host()
        interpreter = host.toolchain_paths["python"][0]
        key = hashlib.sha256(lock.read_bytes() + str(interpreter).encode()).hexdigest()[
            :16
        ]
        cache = Path.home() / ".cache" / "satyrn-evals" / "venvs" / key
        target = self.scratch / "agent-venv"
        if not cache.exists():
            build = self.scratch / "venv-build"
            shutil.copytree(
                self.attempt.workspace,
                build,
                ignore=shutil.ignore_patterns(".venv", "agent-venv"),
            )
            uv = next(
                (
                    path
                    for path in host.toolchain_paths["python"]
                    if path.name == "uv" and path.is_file()
                ),
                None,
            )
            if uv is None:
                raise AttemptStageError(
                    "preflight", "The host profile names no uv executable"
                )
            try:
                subprocess.run(  # noqa: S603 - the host profile names the executable
                    [
                        str(uv),
                        "sync",
                        "--frozen",
                        "--python",
                        str(interpreter),
                    ],
                    cwd=build,
                    check=True,
                    capture_output=True,
                    env={**os.environ, "UV_PROJECT_ENVIRONMENT": str(build / ".venv")},
                )
            except subprocess.CalledProcessError as error:
                raise AttemptStageError(
                    "agent", _seed_failure_message(error)
                ) from error
            cache.parent.mkdir(parents=True, exist_ok=True)
            shutil.copytree(build / ".venv", cache, symlinks=True)
            shutil.rmtree(build, ignore_errors=True)
        shutil.copytree(cache, target, symlinks=True, dirs_exist_ok=True)
        return {"UV_OFFLINE": "1"}

    def _prepare_verifier_snapshot(self) -> None:
        if self._snapshot_ready:
            return
        self.verifier_root.mkdir(parents=True, exist_ok=True)
        for name in ("logs", "results", "tmp"):
            (self.verifier_root / name).mkdir(exist_ok=True)
        snapshot_agent_workspace(self.attempt.workspace, self.verifier_workspace)
        copy_declared_tree(
            self.attempt.case.grader, self.verifier_root / "grader_tests"
        )
        self._snapshot_ready = True

    async def run_grader(self, node_id: CheckId, index: int) -> CommandResult:
        try:
            self._prepare_verifier_snapshot()
            relative_node, separator, test_id = node_id.partition("::")
            relative = relative_node.removeprefix("grader_tests/")
            test_path = resolve_declared_path(
                self.verifier_root / "grader_tests", PurePath(relative)
            )
            target = str(test_path) + (separator + test_id if separator else "")
            host = self._require_host()
            environment = self._base_environment()
            environment.update(
                {
                    "HOME": str(self.verifier_root / "tmp"),
                    "TMPDIR": str(self.verifier_root / "tmp"),
                    VERIFIER_WORKSPACE_ENV: str(self.verifier_workspace),
                    "PYTHONPATH": os.pathsep.join(
                        str(path)
                        for path in host.toolchain_paths["python"]
                        if path.is_dir()
                    ),
                }
            )
            request = CommandRequest(
                argv=grader_argv(
                    self._executable("python"),
                    write_pytest_config(self.verifier_root),
                    target,
                ),
                cwd=self.verifier_workspace,
                env=environment,
                profile_path=self.verifier_profile_path,
                stdout_path=(self.attempt.artifacts / f"grader-{index}.stdout.log"),
                stderr_path=(self.attempt.artifacts / f"grader-{index}.stderr.log"),
                timeout_seconds=GRADER_TIMEOUT_SECONDS,
            )
            return await self._require_runner("verifier").run(request)
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("verifier", str(error)) from error

    async def close(self) -> None:
        try:
            if self.server is not None:
                await self.server.close()
            self._cleanup = CleanupBlock(complete=True, error=None)
        except Exception as error:
            self._cleanup = CleanupBlock(complete=False, error=str(error))
            raise AttemptStageError("cleanup", str(error)) from error
