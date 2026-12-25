"""Common command cleanup contract for Nono providers."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    import asyncio


class CommandCleanupUnavailableError(RuntimeError):
    """The host cannot provide safe command cleanup."""


class CommandCleanup(Protocol):
    """A platform backend that owns one command process tree."""

    @property
    def owns_worker_kill(self) -> bool: ...

    def worker_environment(self) -> dict[str, str]:
        """Return environment values that the worker needs for cleanup."""
        ...

    def attach_worker(self, process: asyncio.subprocess.Process) -> None:
        """Attach one freshly started worker to the cleanup backend."""
        ...

    def start_monitoring(self) -> None:
        """Start any background work that records command descendants."""
        ...

    def kill(self) -> None:
        """Stop the worker and every tracked descendant."""
        ...

    async def wait_empty(self, timeout_seconds: float) -> None:
        """Wait until the backend reports no live process."""
        ...

    def remove(self) -> None:
        """Release the backend resources after every process is gone."""
        ...
