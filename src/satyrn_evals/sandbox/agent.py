"""Freeze the coding agent, its command, and its declared toolchain."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.sandbox.pi_config import pi_model_id

if TYPE_CHECKING:
    from collections.abc import Callable

LOCAL_MODEL: str = pi_model_id()
"""The provider-prefixed model id that the local provider serves."""

_SUBSTITUTE_SCRIPT: str = """import hashlib, json, sys
instruction = sys.argv[1]
print(json.dumps({
    "event": "start",
    "agent": "deterministic-substitute",
    "instruction_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
}))
print(json.dumps({
    "event": "end",
    "workspace_available": True,
    "wrote_workspace": False,
}))
"""


def _pi_arguments(model: str) -> tuple[str, ...]:
    """Return the frozen Pi arguments that name one model."""
    return (
        "--print",
        "--mode",
        "json",
        "--no-session",
        "--model",
        model,
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
        "--no-themes",
        "--no-context-files",
        "--no-approve",
        "--no-mcp",
        "--tools",
        "read,bash,edit,write",
        "--thinking",
        "off",
    )


@dataclass(frozen=True)
class AgentSpec:
    """One frozen agent, its metadata, and its command contract."""

    name: str
    version: str
    model: str
    reasoning: str
    toolchain: str
    timeout_seconds: int
    command_factory: Callable[[Path, str], tuple[str, ...]]
    requires_inference: bool = True

    def metadata(self) -> dict[str, str]:
        return {
            "name": self.name,
            "version": self.version,
            "model": self.model,
            "reasoning": self.reasoning,
        }

    def digest(self) -> str:
        command = self.command_factory(Path("executable"), "instruction")
        content = json.dumps(
            {"metadata": self.metadata(), "command": list(command)},
            sort_keys=True,
        ).encode()
        return hashlib.sha256(content).hexdigest()


def _pi_command(executable: Path, instruction: str) -> tuple[str, ...]:
    return (str(executable), *_pi_arguments(LOCAL_MODEL), instruction)


def pi_agent_for_model(model: str) -> AgentSpec:
    """Return the Pi agent whose metadata, digest, and command name one model."""

    def command(executable: Path, instruction: str) -> tuple[str, ...]:
        return (str(executable), *_pi_arguments(model), instruction)

    return AgentSpec(
        name=PI_AGENT.name,
        version=PI_AGENT.version,
        model=model,
        reasoning=PI_AGENT.reasoning,
        toolchain=PI_AGENT.toolchain,
        timeout_seconds=PI_AGENT.timeout_seconds,
        command_factory=command,
    )


def _substitute_command(executable: Path, instruction: str) -> tuple[str, ...]:
    return (str(executable), "-c", _SUBSTITUTE_SCRIPT, instruction)


PI_AGENT: AgentSpec = AgentSpec(
    name="pi",
    version="1.6.1",
    model=LOCAL_MODEL,
    reasoning="off",
    toolchain="pi",
    timeout_seconds=600,
    command_factory=_pi_command,
)

SUBSTITUTE_AGENT: AgentSpec = AgentSpec(
    name="deterministic-substitute",
    version="1",
    model="none",
    reasoning="off",
    toolchain="python",
    timeout_seconds=60,
    command_factory=_substitute_command,
    requires_inference=False,
)

AGENTS: dict[str, AgentSpec] = {
    "pi": PI_AGENT,
    "deterministic-substitute": SUBSTITUTE_AGENT,
}


def agent_for_case(model: str, agent: AgentSpec = PI_AGENT) -> AgentSpec:
    """Return a case-driven Pi agent, and keep any other agent as supplied."""
    if agent.toolchain != PI_AGENT.toolchain:
        return agent
    return pi_agent_for_model(model)


def select_agent(name: str) -> AgentSpec:
    try:
        return AGENTS[name]
    except KeyError as error:
        raise ValueError(f"Unknown agent: {name}") from error
