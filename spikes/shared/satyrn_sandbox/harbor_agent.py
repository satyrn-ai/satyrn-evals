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

    def _command(self, instruction: str) -> str:
        executable = Path(self.executable or self.spec.toolchain)
        argv = self.spec.command_factory(executable, instruction)
        return " ".join(shlex.quote(argument) for argument in argv)

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        result = await environment.exec(
            self._command(instruction),
            cwd="/app",
            env={"NO_COLOR": "1"},
            timeout_sec=self.spec.timeout_seconds,
        )
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / "trajectory.jsonl").write_text(result.stdout or "")
        if result.stderr:
            (self.logs_dir / "stderr.log").write_text(result.stderr)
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
