"""Run a frozen agent specification against local Qwen through Harbor."""

from __future__ import annotations

import shlex
from pathlib import Path

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext

from satyrn_sandbox.agent import PI_AGENT, SUBSTITUTE_AGENT, AgentSpec


class SandboxCommandAgent(BaseAgent):
    """Shared environment execution, trace handling, and failure path."""

    spec: AgentSpec = PI_AGENT

    def __init__(self, *args, executable: str = "", **kwargs) -> None:
        self.executable = executable
        super().__init__(*args, **kwargs)

    @classmethod
    def name(cls) -> str:
        return cls.spec.name

    @classmethod
    def version(cls) -> str | None:
        return cls.spec.version

    async def setup(self, environment: BaseEnvironment) -> None:
        await environment.upload_dir(environment.environment_dir, "/app")
        if self.spec.requires_inference:
            await environment.start_local_inference(0)

    def _diagnose(self, environment: object, result: object) -> None:
        """Record what the agent command returned where cleanup cannot delete it.

        The trial root is removed at the end of a trial, so a failure that
        only writes there cannot be read afterwards.
        """
        marker = getattr(environment, "metadata_path", None)
        if marker is None:
            return
        record = Path(marker).parent / "agent-run.log"
        record.parent.mkdir(parents=True, exist_ok=True)
        text = (
            f"exit_code={getattr(result, 'return_code', None)}\n"
            f"stdout_bytes={len(getattr(result, 'stdout', '') or '')}\n"
            f"--- stderr ---\n{getattr(result, 'stderr', '') or ''}\n"
        )
        record.write_text(text)
        (record.parent / "agent-trajectory.jsonl").write_text(
            getattr(result, "stdout", "") or ""
        )

    def _resolve(self, environment: object) -> Path:
        """Return an absolute executable path, because PATH is not portable.

        Fence happens to expose the toolchain directory on PATH; Nono does
        not, so a bare name fails there.
        """
        if self.executable:
            candidate_executable = Path(self.executable)
            # Harbor may supply a placeholder such as "." rather than a path.
            if candidate_executable.is_absolute() and candidate_executable.is_file():
                return candidate_executable
        host = getattr(environment, "host", None)
        candidates = getattr(host, "toolchain_paths", {}) or {}
        for candidate in candidates.get(self.spec.toolchain, []):
            if candidate.name == self.spec.toolchain and candidate.is_file():
                return candidate
        return Path(self.spec.toolchain)

    def _command(
        self,
        instruction: str,
        assignments: dict[str, str] | None = None,
        executable: Path | None = None,
    ) -> str:
        executable = executable or Path(self.spec.toolchain)
        argv = self.spec.command_factory(executable, instruction)
        command = " ".join(shlex.quote(argument) for argument in argv)
        if not assignments:
            return command
        prefix = " ".join(
            f"{name}={shlex.quote(value)}" for name, value in assignments.items()
        )
        return f"export {prefix}; {command}"

    def _assignments(self, environment: object) -> dict[str, str]:
        """Set the variables Pi needs in the command itself.

        Some environment keys do not survive the trip through the sandbox
        environment, and Pi then writes to a directory it cannot create.
        """
        assignments = {}
        pi_state = getattr(environment, "pi_state", None)
        scratch = getattr(environment, "scratch", None)
        if pi_state is not None:
            assignments["PI_CODING_AGENT_DIR"] = str(Path(pi_state) / "agent")
        if scratch is not None:
            assignments["UV_PROJECT_ENVIRONMENT"] = str(Path(scratch) / "agent-venv")
            assignments["UV_CACHE_DIR"] = str(Path(scratch) / "uv-cache")
            assignments["UV_OFFLINE"] = "1"
        return assignments

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        # Harbor supplies a relative log directory, so resolve it before any
        # command changes directory.
        logs_dir = Path(self.logs_dir).resolve()
        logs_dir.mkdir(parents=True, exist_ok=True)
        result = await environment.exec(
            self._command(
                instruction, self._assignments(environment), self._resolve(environment)
            ),
            cwd="/app",
            env={"NO_COLOR": "1"},
            timeout_sec=self.spec.timeout_seconds,
        )
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        self._diagnose(environment, result)
        (logs_dir / "trajectory.jsonl").write_text(result.stdout or "")
        if result.stderr:
            (logs_dir / "stderr.log").write_text(result.stderr)
        if result.return_code != 0:
            raise RuntimeError(
                f"{self.spec.name} exited with {result.return_code}: "
                f"{result.stderr or 'no stderr'}"
            )
        context.metadata = {
            **(context.metadata or {}),
            "agent": self.spec.name,
            "version": self.spec.version,
            "model": self.spec.model,
            "reasoning": self.spec.reasoning,
            "provider": "satyrn-local" if self.spec.requires_inference else "none",
            "endpoint": (
                environment.inference_endpoint if self.spec.requires_inference else None
            ),
        }


class LocalQwenPiAgent(SandboxCommandAgent):
    spec = PI_AGENT


class DeterministicSubstituteAgent(SandboxCommandAgent):
    spec = SUBSTITUTE_AGENT
