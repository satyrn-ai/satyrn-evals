"""Own one agent trial, its local inference, and its verifier sandbox."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import shlex
import shutil
import subprocess
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, Literal, cast

from satyrn_evals.cases.acceptance import (
    MANIFEST_FILENAME,
    manifest_bytes,
    manifest_sha256,
)
from satyrn_evals.runtime.record import (
    CleanupBlock,
    HardwareBlock,
    PreflightBlock,
    SandboxMetadata,
)
from satyrn_evals.runtime.verifier import (
    APPLICATION_TMP_NAME,
    APPLICATION_WORKSPACE_NAME,
    VERIFIER_WORKSPACE_NAME,
    ApplicationFault,
    VerifierPaths,
    application_request,
    run_with_application,
    verifier_paths,
    verifier_request,
)
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    SATYRN_AGENT_PAX,
    AgentInputs,
    AgentVersionError,
    require_pi_version,
    require_satyrn_agent_version,
)
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from satyrn_evals.sandbox.inference import (
    LocalModelServer,
    expected_inference_package_revisions,
)
from satyrn_evals.sandbox.loopback import loopback_port
from satyrn_evals.sandbox.model_profile import require_weights_digest
from satyrn_evals.sandbox.pi_config import write_pi_models
from satyrn_evals.sandbox.process import (
    CommandRequest,
    CommandResult,
    ProcessRunner,
)
from satyrn_evals.sandbox.profile import AGENT_BIN_DIRECTORY, ProfileRequest
from satyrn_evals.sandbox.satyrn_agent_trace import (
    read_satyrn_agent_offload_evidence,
    write_satyrn_agent_trace,
)
from satyrn_evals.sandbox.toolchain import (
    ToolchainError,
    toolchain_executable,
    toolchain_path,
)

if TYPE_CHECKING:
    from satyrn_evals.cases.model import CheckId
    from satyrn_evals.runtime.attempt import Attempt
    from satyrn_evals.sandbox.agent import AgentSpec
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

SATYRN_AGENT_TOOLCHAIN: str = SATYRN_AGENT.toolchain
"""The toolchain name of the satyrn-agent spike."""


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


class AttemptSandbox:
    """The provider, the profiles, and the commands of one trial."""

    def __init__(self, attempt: Attempt, provider: SandboxProvider) -> None:
        self.attempt = attempt
        self.host_profile_path = attempt.config.host_profile_path
        self.host: HostProfile | None = None
        self.provider = provider
        self.runner: ProcessRunner | None = None
        self.server: LocalModelServer | None = None
        self.agent_profile_path = attempt.artifacts / "sandbox-agent.json"
        self.verifier_profile_path = attempt.artifacts / "sandbox-verifier.json"
        self.application_profile_path = attempt.artifacts / "sandbox-application.json"
        self.inference_profile_path = attempt.artifacts / "sandbox-inference.json"
        self.verifier_root = attempt.artifacts / "verifier"
        self.verifier_workspace = self.verifier_root / VERIFIER_WORKSPACE_NAME
        self.scratch = attempt.artifacts / "scratch"
        self.pi_state = attempt.artifacts / "pi"
        self.port: int | None = None
        self.application_port: int | None = None
        self._verifier_paths: VerifierPaths | None = None
        self._provider_revision = "unavailable"
        self._inference_package_revision = "unavailable"
        self._agent_profile_sha256 = ""
        self._verifier_profile_sha256 = ""
        self._inference_profile_sha256 = ""
        self._host_profile_sha256 = ""
        self._model_profile_sha256 = attempt.config.model_profile.profile_sha256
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
            model_profile_sha256=self._model_profile_sha256,
            platform=platform.system(),
            architecture=platform.machine(),
            gpu_device=self.attempt.config.gpu_device,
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
        required = list(self.attempt.case.spec.sandbox.toolchains)
        agent_toolchain = self.attempt.agent.toolchain
        if agent_toolchain not in required:
            required.append(agent_toolchain)
        missing = [name for name in required if name not in host.toolchain_paths]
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
        try:
            if agent.toolchain == PI_AGENT.toolchain:
                require_pi_version(self._executable(agent.toolchain))
            elif agent.toolchain == SATYRN_AGENT_TOOLCHAIN:
                require_satyrn_agent_version(self._executable(agent.toolchain))
        except AgentVersionError as error:
            raise AttemptStageError("preflight", str(error)) from error

    def _check_weights(self) -> None:
        """Refuse weights that no longer match the digest selected at load."""
        model = self.attempt.config.model_profile
        require_weights_digest(model.settings, model.path)

    def _check_inference_revision(self, host: HostProfile) -> None:
        """Refuse a host profile with an inference revision that differs from the pin."""
        if (
            host.inference_package_revision
            not in expected_inference_package_revisions()
        ):
            raise AttemptStageError("preflight", "inference package revision mismatch")

    async def start_verifier(self) -> None:
        """Prepare all profiles without starting inference or an agent."""
        try:
            self._check_weights()
            host = load_host_profile(self.host_profile_path)
            self._check_case(host)
            if self.attempt.agent.requires_inference:
                self._check_inference_revision(host)
            self.host = host
            self._check_agent_version()
            provider = self.provider
            self._provider_revision = provider.package_revision()
            self._inference_package_revision = host.inference_package_revision
            self._host_profile_sha256 = hashlib.sha256(
                self.host_profile_path.read_bytes()
            ).hexdigest()
            result = provider.preflight(self.attempt.artifacts)
            self._preflight = PreflightBlock(
                qualified=True, capabilities=tuple(result.capabilities)
            )
            self.port = loopback_port()
            self.application_port = loopback_port()
            self.scratch.mkdir(parents=True, exist_ok=True)
            self.pi_state.mkdir(parents=True, exist_ok=True)
            agent_toolchain = self.attempt.agent.toolchain
            agent_toolchains = (
                (agent_toolchain, "python", "shell")
                if agent_toolchain == SATYRN_AGENT_TOOLCHAIN
                else ()
            )
            agent_request = ProfileRequest(
                phase="agent",
                trial_root=self.attempt.artifacts,
                workspace=self.attempt.workspace,
                verifier_root=self.verifier_root,
                scratch_root=self.scratch,
                pi_state=self.pi_state,
                inference_port=self.port,
                hardware=self.attempt.agent.agent_hardware,
                toolchains=agent_toolchains,
                model_path=self.attempt.config.model_profile.path,
                gpu_device=self.attempt.config.gpu_device,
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
                application_port=self.application_port,
            )
            application_profile_request = ProfileRequest(
                phase="application",
                trial_root=self.attempt.artifacts,
                workspace=self.verifier_root / APPLICATION_WORKSPACE_NAME,
                verifier_root=None,
                scratch_root=self.verifier_root / APPLICATION_TMP_NAME,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
                application_port=self.application_port,
            )
            self._agent_profile_sha256 = provider.write_profile(
                agent_request, self.agent_profile_path
            )
            self._verifier_profile_sha256 = provider.write_profile(
                verifier_request, self.verifier_profile_path
            )
            provider.write_profile(
                application_profile_request, self.application_profile_path
            )
            if self.attempt.agent.requires_inference:
                inference_request = ProfileRequest(
                    phase="inference",
                    trial_root=self.attempt.artifacts,
                    workspace=self.attempt.workspace,
                    verifier_root=self.verifier_root,
                    scratch_root=self.scratch,
                    pi_state=None,
                    inference_port=self.port,
                    hardware=True,
                    model_path=self.attempt.config.model_profile.path,
                    gpu_device=self.attempt.config.gpu_device,
                )
                self._inference_profile_sha256 = provider.write_profile(
                    inference_request, self.inference_profile_path
                )
                write_pi_models(
                    self.pi_state / "agent/models.json",
                    self.port,
                    self.attempt.config.model_profile.settings,
                )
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
                requested=self.attempt.agent.agent_hardware,
                qualified=False,
                offload_evidence="",
            )
            return
        try:
            self._hardware = HardwareBlock(
                requested=True, qualified=False, offload_evidence=""
            )
            self.server = await LocalModelServer.start(
                self._require_host(),
                self.attempt.config.model_profile,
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
        try:
            return toolchain_executable(self.host, name)
        except ToolchainError as error:
            raise AttemptStageError("preflight", str(error)) from error

    def _require_host(self) -> HostProfile:
        if self.host is None:
            raise AttemptStageError("preflight", "The host profile is not loaded")
        return self.host

    def _require_runner(self, stage: InternalStage) -> ProcessRunner:
        if self.runner is None:
            raise AttemptStageError(stage, "The sandbox runner is not ready")
        return self.runner

    def _require_verifier_paths(self) -> VerifierPaths:
        if self._verifier_paths is None:
            raise AttemptStageError("verifier", "The verifier tree is not ready")
        return self._verifier_paths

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
        return {
            "PATH": toolchain_path(self._require_host()),
            "NO_COLOR": "1",
            "PYTHONDONTWRITEBYTECODE": "1",
        }

    async def run_agent(self, prompts: str | tuple[str, ...]) -> CommandResult:
        instructions = (prompts,) if isinstance(prompts, str) else tuple(prompts)
        result = await self._run_agent_commands(instructions)
        if result.error_stage == "proxy":
            raise AttemptStageError(
                "proxy", result.cleanup_error or "proxy fault without a message"
            )
        return result

    async def _run_agent_commands(self, instructions: tuple[str, ...]) -> CommandResult:
        if not instructions:
            raise AttemptStageError("agent", "A trial needs at least one prompt")
        agent = self.attempt.agent
        trace_parts: list[Path] = []
        try:
            self._require_agent_hardware()
            environment = self._agent_environment()
            state_dir = self._prompt_state(instructions)
            commands = self._agent_commands(agent, instructions, state_dir)
            results = await self._execute_agent_commands(
                agent, commands, instructions, environment, trace_parts
            )
        except Exception as error:
            if isinstance(error, AttemptStageError):
                raise
            raise AttemptStageError("agent", str(error)) from error
        finally:
            trace_written = self._write_agent_trace(agent, trace_parts)
        result = self._merge_agent_results(results)
        if (
            agent.toolchain == SATYRN_AGENT_TOOLCHAIN
            and result.exit_code == 0
            and result.error_stage is None
            and not trace_written
        ):
            raise AttemptStageError(
                "agent", "The satyrn-agent session wrote no event log"
            )
        return result

    def _agent_environment(self) -> dict[str, str]:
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
        detect_loops = os.environ.get("DS4_PAX_DETECT_LOOPS")
        if detect_loops is not None:
            environment["DS4_PAX_DETECT_LOOPS"] = detect_loops
        if self.attempt.agent.toolchain == SATYRN_AGENT_TOOLCHAIN:
            environment["DS4PY_HOME"] = str(self.pi_state / SATYRN_AGENT_TOOLCHAIN)
            library = next(
                (
                    path
                    for path in self._require_host().toolchain_paths.get(
                        SATYRN_AGENT_TOOLCHAIN, ()
                    )
                    if path.name.startswith("libds4.")
                ),
                None,
            )
            if library is not None:
                environment["DS4_LIB"] = str(library)
            environment["DS4_LOCK_FILE"] = str(self.scratch / "ds4.lock")
            if self.attempt.agent.name == SATYRN_AGENT_PAX.name:
                environment["DS4_PAX_HOME"] = str(self.pi_state / "pax")
        return environment

    def _prompt_state(self, instructions: tuple[str, ...]) -> Path:
        state_dir = self.pi_state / "sequence"
        steps = self.attempt.case.acceptance_steps
        if len(instructions) > 1 or steps:
            state_dir.mkdir(parents=True, exist_ok=True)
            (state_dir / "prompts.json").write_text(
                json.dumps(list(instructions)) + "\n"
            )
        if steps:
            (state_dir / MANIFEST_FILENAME).write_bytes(manifest_bytes(steps))
        return state_dir

    def _agent_commands(
        self,
        agent: AgentSpec,
        instructions: tuple[str, ...],
        state_dir: Path,
    ) -> tuple[tuple[str, ...], ...]:
        executable = self._executable(agent.toolchain)
        inputs = AgentInputs(
            extensions=self.attempt.case.extensions,
            skills=self.attempt.case.skills,
            system_prefix=self.attempt.case.system_prefix,
            tool_allowlist=self.attempt.config.tool_allowlist,
            request_limit=self.attempt.config.request_limit,
            compaction_keep_recent_tokens=(
                self.attempt.config.compaction_keep_recent_tokens
            ),
            apply_model_profile=self.attempt.config.apply_model_profile,
            completion_followups=self.attempt.config.completion_followups,
            require_verification=self.attempt.config.require_verification,
            acceptance_goal=self.attempt.config.acceptance_goal,
            acceptance_file=self.attempt.case.acceptance_file,
            acceptance_sha256=self.attempt.case.acceptance_sha256,
            acceptance_command=self.attempt.case.acceptance_command,
            acceptance_manifest_sha256=(
                manifest_sha256(self.attempt.case.acceptance_steps)
                if self.attempt.case.acceptance_steps
                else None
            ),
        )
        commands = agent.commands_for(
            executable, instructions, state_dir, inputs=inputs
        )
        if not commands:
            raise AttemptStageError("agent", "The agent command list is empty")
        return commands

    def _agent_argv(
        self,
        agent: AgentSpec,
        raw_argv: tuple[str, ...],
    ) -> list[str]:
        """Return one command with the satyrn-agent model arguments added."""
        argv = list(raw_argv)
        if agent.toolchain == SATYRN_AGENT_TOOLCHAIN:
            model = self.attempt.config.model_profile
            argv.extend(
                [
                    "--model",
                    str(model.path),
                    "--ctx",
                    str(model.settings.context_window),
                ]
            )
        return argv

    def _agent_stdout_path(
        self,
        agent: AgentSpec,
        instructions: tuple[str, ...],
        index: int,
        trace_path: Path,
    ) -> Path:
        """Return the file that captures the output of one agent command."""
        if agent.toolchain == SATYRN_AGENT_TOOLCHAIN:
            return self.attempt.artifacts / "agent.stdout.log"
        if len(instructions) > 1:
            return self.attempt.artifacts / f"agent.trace.{index}.jsonl"
        return trace_path

    async def _execute_agent_commands(
        self,
        agent: AgentSpec,
        commands: tuple[tuple[str, ...], ...],
        instructions: tuple[str, ...],
        environment: dict[str, str],
        trace_parts: list[Path],
    ) -> list[CommandResult]:
        trace_path = self.attempt.artifacts / "agent.trace.jsonl"
        results: list[CommandResult] = []
        for index, raw_argv in enumerate(commands, start=1):
            argv = self._agent_argv(agent, raw_argv)
            stdout_path = self._agent_stdout_path(
                agent, instructions, index, trace_path
            )
            if stdout_path != trace_path and agent.toolchain != SATYRN_AGENT_TOOLCHAIN:
                trace_parts.append(stdout_path)
            request = CommandRequest(
                argv=tuple(argv),
                cwd=self.attempt.workspace,
                env=dict(environment),
                profile_path=self.agent_profile_path,
                stdout_path=stdout_path,
                stderr_path=self.attempt.artifacts / "agent.stderr.log",
                timeout_seconds=agent.timeout_seconds,
            )
            result = await self._require_runner("agent").run(request)
            results.append(result)
            if result.exit_code != 0 or result.error_stage is not None:
                break
        return results

    def _write_agent_trace(self, agent: AgentSpec, trace_parts: list[Path]) -> bool:
        """Write the agent trace, and report whether one now exists."""
        trace_path = self.attempt.artifacts / "agent.trace.jsonl"
        try:
            if agent.toolchain == SATYRN_AGENT_TOOLCHAIN:
                state_root = self.pi_state / SATYRN_AGENT_TOOLCHAIN
                written = write_satyrn_agent_trace(state_root, trace_path)
                if agent.agent_hardware:
                    evidence = read_satyrn_agent_offload_evidence(state_root)
                    self._hardware = HardwareBlock(
                        requested=True,
                        qualified=bool(evidence),
                        offload_evidence=evidence,
                    )
                return written
            if not trace_parts:
                return False
            with trace_path.open("wb") as output:
                for part in trace_parts:
                    if part.is_file():
                        output.write(part.read_bytes())
        except Exception as error:
            raise AttemptStageError("agent", str(error)) from error
        return True

    @staticmethod
    def _merge_agent_results(results: list[CommandResult]) -> CommandResult:
        first, last = results[0], results[-1]
        return CommandResult(
            exit_code=last.exit_code,
            started_at=first.started_at,
            finished_at=last.finished_at,
            cleanup_error=next(
                (
                    item.cleanup_error
                    for item in results
                    if item.cleanup_error is not None
                ),
                None,
            ),
            error_stage=next(
                (item.error_stage for item in results if item.error_stage is not None),
                None,
            ),
            timed_out=any(item.timed_out for item in results),
        )

    def _seed_cache(self, lock: Path, interpreter: Path) -> Path:
        """Return the cache entry for one case, its lock, and its interpreter.

        Two cases can name the same lock and interpreter, so the approved
        case hash is part of the key. A repeated attempt of one case keeps
        the same key, so the entry is reused.
        """
        key = hashlib.sha256(
            "\0".join(
                (
                    hashlib.sha256(lock.read_bytes()).hexdigest(),
                    str(interpreter),
                    self.attempt.case.sha256,
                )
            ).encode()
        ).hexdigest()[:16]
        return Path.home() / ".cache" / "satyrn-evals" / "venvs" / key

    def _seed_project_environment(self) -> dict[str, str]:
        """Copy a prepared Python environment into the trial, offline.

        The sandbox has no package index. A project with a lock file gets a
        cached environment built on the host, copied into the scratch space,
        and pinned with UV_OFFLINE so the agent can run its tests. This method
        also writes the scratch/bin/uv wrapper that exports the seeded venv and
        offline values to agent shells through PATH.
        """
        lock = self.attempt.workspace / "uv.lock"
        if not lock.exists():
            return {}
        host = self._require_host()
        interpreter = toolchain_executable(host, "python")
        cache = self._seed_cache(lock, interpreter)
        target = self.scratch / "agent-venv"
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
        if not cache.is_dir():
            build = self.scratch / "venv-build"
            shutil.copytree(
                self.attempt.workspace,
                build,
                ignore=shutil.ignore_patterns(".venv", "agent-venv"),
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
            self._publish_seed(build / ".venv", cache)
            shutil.rmtree(build, ignore_errors=True)
        shutil.copytree(cache, target, symlinks=True, dirs_exist_ok=True)
        bin_dir = self.scratch / AGENT_BIN_DIRECTORY
        bin_dir.mkdir(parents=True, exist_ok=True)
        wrapper = bin_dir / "uv"
        wrapper.write_text(
            "#!/bin/sh\n"
            f"export UV_PROJECT_ENVIRONMENT={shlex.quote(str(target))}\n"
            "export UV_OFFLINE=1\n"
            f"export UV_CACHE_DIR={shlex.quote(str(self.scratch / 'uv-cache'))}\n"
            f'exec {shlex.quote(str(uv))} "$@"\n'
        )
        wrapper.chmod(0o755)
        return {"UV_OFFLINE": "1"}

    def _publish_seed(self, environment: Path, cache: Path) -> None:
        """Publish one completed seed environment in one step.

        A copy that fails or is interrupted must not leave a partial entry,
        because the next trial would trust it and copy a broken environment.
        The build is copied to a unique sibling, and `os.replace` publishes
        that copy only after it is complete. A concurrent publisher keeps the
        complete entry that it published first, and the losing copy is
        removed.
        """
        cache.parent.mkdir(parents=True, exist_ok=True)
        temporary = cache.with_name(f"{cache.name}.tmp-{uuid.uuid4().hex}")
        try:
            shutil.copytree(environment, temporary, symlinks=True)
            try:
                temporary.replace(cache)
            except OSError:
                if not cache.is_dir():
                    raise
                # Another trial published a complete entry while this copy ran.
        finally:
            if temporary.exists():
                shutil.rmtree(temporary, ignore_errors=True)

    def _prepare_verifier_snapshot(self) -> None:
        if self._verifier_paths is not None:
            return
        self._verifier_paths = verifier_paths(
            self.verifier_root,
            self.attempt.case.grader,
            self.attempt.workspace,
            self.verifier_profile_path,
            self.attempt.artifacts,
            self.application_profile_path,
        )

    def _require_application_port(self) -> int:
        if self.application_port is None:
            raise AttemptStageError(
                "preflight", "No application loopback port was reserved"
            )
        return self.application_port

    async def run_grader(self, node_id: CheckId, index: int) -> CommandResult:
        try:
            self._prepare_verifier_snapshot()
            paths = self._require_verifier_paths()
            host = self._require_host()
            python = self._executable("python")
            application_port = self._require_application_port()
            runner = self._require_runner("verifier")
            request = verifier_request(
                paths,
                node_id,
                index,
                host,
                python,
                application_port,
            )
            application = application_request(
                paths,
                self.attempt.case.spec.interface.command,
                index,
                host,
                python,
                application_port,
            )
            return await run_with_application(runner, application, request)
        except AttemptStageError:
            raise
        except ApplicationFault as caught:
            raise AttemptStageError(
                "verifier" if caught.kind == "sandbox" else "cleanup", str(caught)
            ) from caught
        except Exception as caught:
            raise AttemptStageError("verifier", str(caught)) from caught

    async def close(self) -> None:
        try:
            if self.server is not None:
                await self.server.close()
            self._cleanup = CleanupBlock(complete=True, error=None)
        except Exception as error:
            self._cleanup = CleanupBlock(complete=False, error=str(error))
            raise AttemptStageError("cleanup", str(error)) from error
