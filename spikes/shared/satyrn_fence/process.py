"""Execute commands through Fence with explicit async cleanup."""

from __future__ import annotations

import asyncio
import os
import signal
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path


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


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunningFenceCommand:
    """One Fence process in its own process session."""

    def __init__(self, process: asyncio.subprocess.Process, request: CommandRequest) -> None:
        self._process = process
        self._request = request
        self._started_at = _utc_now()
        self._result: CommandResult | None = None
        self._cleanup_error: str | None = None
        self._wait_lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()

    def _kill_process_group(self) -> None:
        try:
            os.killpg(self._process.pid, signal.SIGKILL)
        except ProcessLookupError:
            pass

    async def stop(self) -> None:
        async with self._stop_lock:
            if self._process.returncode is None:
                try:
                    self._kill_process_group()
                except Exception as error:
                    self._cleanup_error = str(error)
                try:
                    if self._cleanup_error is None:
                        await self._process.wait()
                    else:
                        await asyncio.wait_for(
                            asyncio.shield(self._process.wait()), timeout=5
                        )
                except Exception as error:
                    message = f"process cleanup did not finish: {error}"
                    self._cleanup_error = "; ".join(
                        filter(None, (self._cleanup_error, message))
                    )
            else:
                try:
                    self._kill_process_group()
                except Exception as error:
                    self._cleanup_error = str(error)
                await self._process.wait()

    def _finish(self, exit_code: int) -> CommandResult:
        if self._result is None:
            self._result = CommandResult(
                exit_code=exit_code,
                started_at=self._started_at,
                finished_at=_utc_now(),
                cleanup_error=self._cleanup_error,
            )
        return self._result

    async def _stop_after_cancellation(self) -> None:
        cleanup = asyncio.create_task(self.stop())
        while not cleanup.done():
            try:
                await asyncio.shield(cleanup)
            except asyncio.CancelledError:
                continue
        await cleanup

    async def wait(self) -> CommandResult:
        async with self._wait_lock:
            if self._result is not None:
                return self._result
            try:
                exit_code = await asyncio.wait_for(
                    asyncio.shield(self._process.wait()),
                    timeout=self._request.timeout_seconds,
                )
            except asyncio.TimeoutError:
                await self.stop()
                if self._cleanup_error is not None:
                    return self._finish(125)
                return self._finish(124)
            except asyncio.CancelledError:
                await self._stop_after_cancellation()
                raise
            try:
                self._kill_process_group()
            except Exception as error:
                self._cleanup_error = str(error)
                return self._finish(125)
            return self._finish(exit_code)


class FenceProcessRunner:
    def __init__(self, fence_executable: Path) -> None:
        self.fence_executable = fence_executable

    async def start(self, request: CommandRequest) -> RunningFenceCommand:
        if not request.argv:
            raise ValueError("A command argv is required")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        request.stdout_path.parent.mkdir(parents=True, exist_ok=True)
        request.stderr_path.parent.mkdir(parents=True, exist_ok=True)
        fence_arguments = [
            str(self.fence_executable),
            "--settings",
            str(request.profile_path),
        ]
        for port in request.expose_ports:
            fence_arguments.extend(("--port", str(port)))
        fence_arguments.extend(("--", *request.argv))
        environment = dict(request.env)
        environment["PATH"] = (
            str(self.fence_executable.parent)
            + os.pathsep
            + environment.get("PATH", "")
        )
        with request.stdout_path.open("wb") as stdout, request.stderr_path.open("wb") as stderr:
            process = await asyncio.create_subprocess_exec(
                *fence_arguments,
                cwd=request.cwd,
                env=environment,
                stdin=asyncio.subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
                start_new_session=True,
            )
        return RunningFenceCommand(process, request)

    async def run(self, request: CommandRequest) -> CommandResult:
        running = await self.start(request)
        return await running.wait()

