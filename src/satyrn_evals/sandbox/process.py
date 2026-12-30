"""Provider-neutral command values and asynchronous process contracts."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, Protocol

if TYPE_CHECKING:
    from pathlib import Path

type CommandErrorStage = Literal["proxy", "sandbox", "worker"]
"""The internal stage that a command provider reports, including its fallback."""


@dataclass(frozen=True)
class CommandRequest:
    argv: tuple[str, ...]
    cwd: Path
    env: dict[str, str]
    profile_path: Path
    stdout_path: Path
    stderr_path: Path
    timeout_seconds: float
    expose_ports: tuple[int, ...] = ()


@dataclass(frozen=True)
class CommandResult:
    exit_code: int
    started_at: str
    finished_at: str
    cleanup_error: str | None
    error_stage: CommandErrorStage | None = None
    timed_out: bool = False


class RunningCommand(Protocol):
    """One running sandboxed command with explicit cleanup."""

    def exited(self) -> bool:
        """Return true when the command process has exited."""
        ...

    async def wait(self) -> CommandResult:
        """Wait for exit and return one stable command result."""
        ...

    async def stop(self) -> None:
        """Stop the command and its descendants."""
        ...


class ProcessRunner(Protocol):
    """Start and run commands through one sandbox provider."""

    async def start(self, request: CommandRequest) -> RunningCommand:
        """Start one sandboxed command."""
        ...

    async def run(self, request: CommandRequest) -> CommandResult:
        """Run one sandboxed command to completion."""
        ...
