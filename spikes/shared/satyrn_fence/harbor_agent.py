"""Run the pinned Pi coding agent against local Qwen through Harbor."""

from __future__ import annotations

import shlex

from harbor.agents.base import BaseAgent
from harbor.environments.base import BaseEnvironment
from harbor.models.agent.context import AgentContext


class LocalQwenPiAgent(BaseAgent):
    @staticmethod
    def name() -> str:
        return "pi"

    @staticmethod
    def version() -> str | None:
        return "1.6.1"

    async def setup(self, environment: BaseEnvironment) -> None:
        await environment.upload_dir(environment.environment_dir, "/app")
        await environment.start_local_inference(0)

    async def run(
        self,
        instruction: str,
        environment: BaseEnvironment,
        context: AgentContext,
    ) -> None:
        command = " ".join([
            "pi", "--print", "--mode", "json", "--no-session",
            "--model", "satyrn-local/qwen3.8-27b",
            "--no-extensions", "--no-skills", "--no-prompt-templates",
            "--no-themes", "--no-context-files", "--no-approve", "--no-mcp",
            "--tools", "read,bash,edit,write", "--thinking", "off",
            shlex.quote(instruction),
        ])
        result = await environment.exec(
            command,
            cwd="/app",
            env={"NO_COLOR": "1"},
            timeout_sec=600,
        )
        self.logs_dir.mkdir(parents=True, exist_ok=True)
        (self.logs_dir / "trajectory.jsonl").write_text(result.stdout or "")
        if result.stderr:
            (self.logs_dir / "stderr.log").write_text(result.stderr)
        if result.return_code != 0:
            raise RuntimeError(
                f"Pi exited with {result.return_code}: {result.stderr or 'no stderr'}"
            )
        context.metadata = {
            **(context.metadata or {}),
            "provider": "satyrn-local",
            "model": "qwen3.8-27b",
            "endpoint": environment.inference_endpoint,
        }
