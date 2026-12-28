"""Common command cleanup contract for Nono providers."""

from __future__ import annotations

from typing import Protocol


class CommandCleanupUnavailableError(RuntimeError):
    """The host cannot provide safe command cleanup."""


class CommandCleanup(Protocol):
    """A platform backend that owns one command process tree."""

    def worker_environment(self) -> dict[str, str]:
        """Return environment values that the worker needs for cleanup."""
        ...

    def kill(self) -> None:
        """Stop every process that the backend owns."""
        ...

    async def wait_empty(self, timeout_seconds: float) -> None:
        """Wait until the backend reports no live process."""
        ...

    def remove(self) -> None:
        """Release the backend resources after every process is gone."""
        ...
