"""Freeze the coding agent, its command, and its declared toolchain."""

from __future__ import annotations

import hashlib
import json
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from collections.abc import Callable

LOCAL_MODEL = "satyrn-local/qwen3.8-27b"

_PI_ARGUMENTS = (
    "--print",
    "--mode",
    "json",
    "--no-session",
    "--model",
    LOCAL_MODEL,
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

_SUBSTITUTE_SCRIPT = """import hashlib, json, sys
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
    return (str(executable), *_PI_ARGUMENTS, instruction)


def _substitute_command(executable: Path, instruction: str) -> tuple[str, ...]:
    return (str(executable), "-c", _SUBSTITUTE_SCRIPT, instruction)


PI_AGENT = AgentSpec(
    name="pi",
    version="1.6.1",
    model=LOCAL_MODEL,
    reasoning="off",
    toolchain="pi",
    timeout_seconds=600,
    command_factory=_pi_command,
)

SUBSTITUTE_AGENT = AgentSpec(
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


def select_agent(name: str) -> AgentSpec:
    try:
        return AGENTS[name]
    except KeyError as error:
        raise ValueError(f"Unknown agent: {name}") from error
