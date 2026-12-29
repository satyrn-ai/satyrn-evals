"""Execute streamed commands through the Nono worker process."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import platform
import shutil
import signal
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Callable

from satyrn_evals.nono.cgroup import CommandCgroup
from satyrn_evals.nono.cleanup import (
    CommandCleanup,
    CommandCleanupUnavailableError,
)
from satyrn_evals.nono.lifecycle import (
    LIFECYCLE_TIMEOUT_SECONDS,
    LifecycleError,
    finish_lifecycle,
)
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.process import (
    CommandErrorStage,
    CommandRequest,
    CommandResult,
)

WORKER_EXIT_TIMEOUT_SECONDS: float = 5.0
_CLEANUP_TIMEOUT_SECONDS: float = 2.0

PACKAGE_ROOT: Path = Path(__file__).resolve().parents[2]

# The formatter drops the parentheses of a two-name except clause, so the pair
# stays a name.
_MISSING_WORKER_RESULT: tuple[type[OSError], type[ValueError]] = (
    FileNotFoundError,
    json.JSONDecodeError,
)


def _utc_now() -> str:
    return datetime.now(UTC).isoformat()


def _worker_exit_code(result: dict[str, JsonValue]) -> int:
    """Return the exit code the worker recorded, or the startup failure code."""
    exit_code = result.get("exit_code")
    if isinstance(exit_code, bool) or not isinstance(exit_code, int):
        return 125
    return exit_code


def _worker_error_stage(result: dict[str, JsonValue]) -> CommandErrorStage | None:
    """Return the worker stage when it is a valid structured value."""
    stage = result.get("error_stage")
    if stage == "proxy":
        return "proxy"
    if stage == "sandbox":
        return "sandbox"
    if stage == "worker":
        return "worker"
    return None


def _open_worker_pidfd(process: asyncio.subprocess.Process) -> int | None:
    """Open the kernel process handle for one freshly spawned worker."""
    if process.returncode is not None:
        return None
    open_pidfd = cast(
        "Callable[[int], int]",
        getattr(os, "pidfd_open"),  # noqa: B009 - Linux-only os member on Darwin
    )
    try:
        return open_pidfd(process.pid)
    except ProcessLookupError:
        return None


async def _await_cleanup(task: asyncio.Task[None]) -> None:
    """Wait for a cleanup task to finish before one caller cancellation."""
    cancellation: asyncio.CancelledError | None = None
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError as error:
            cancellation = error
        except Exception:  # noqa: BLE001 - cleanup task errors surface below
            break
    if task.cancelled():
        raise asyncio.CancelledError
    exception = task.exception()
    if exception is not None:
        raise exception
    if cancellation is not None:
        raise cancellation


class RunningNonoCommand:
    """One worker and the host-owned cleanup for its command tree."""

    def __init__(  # noqa: PLR0913, PLR0917 - one command names its resources
        self,
        process: asyncio.subprocess.Process,
        request: CommandRequest,
        control: Path,
        cleanup: CommandCleanup | None,
        pidfd: int | None = None,
        lifecycle_dir: Path | None = None,
    ) -> None:
        self._process = process
        self._request = request
        self._control = control
        self._cleanup_backend = cleanup
        self._lifecycle_dir = lifecycle_dir
        self._pidfd = pidfd
        self._started_at = _utc_now()
        self._result: CommandResult | None = None
        self._cleanup_error: str | None = None
        self._error_stage: CommandErrorStage | None = None
        self._timed_out = False
        self._stopped = False
        self._exited_before_stop = False
        self._cleanup_task: asyncio.Task[None] | None = None
        self._wait_lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()

    def _record_cleanup_error(self, error: BaseException | str) -> None:
        message = str(error)
        self._cleanup_error = "; ".join(filter(None, (self._cleanup_error, message)))

    def _kill_worker(self) -> None:
        pidfd, self._pidfd = self._pidfd, None
        if pidfd is not None:
            send_pidfd_signal = cast(
                "Callable[[int, int], None]",
                getattr(signal, "pidfd_send_signal"),  # noqa: B009 - Linux-only
            )
            try:
                send_pidfd_signal(pidfd, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError as error:
                self._record_cleanup_error(f"worker kill failed: {error}")
            finally:
                try:
                    os.close(pidfd)
                except OSError as error:
                    self._record_cleanup_error(f"worker pidfd close failed: {error}")
            return
        if self._process.returncode is None:
            try:
                self._process.kill()
            except ProcessLookupError:
                pass
            except OSError as error:
                self._record_cleanup_error(f"worker kill failed: {error}")

    def _kill_cleanup(self) -> None:
        if self._cleanup_backend is None:
            return
        try:
            self._cleanup_backend.kill()
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(error)

    async def _finish_cleanup(self) -> None:
        if self._cleanup_backend is None:
            await self._finish_lifecycle()
            return
        self._kill_cleanup()
        try:
            await self._cleanup_backend.wait_empty(_CLEANUP_TIMEOUT_SECONDS)
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(error)
            return
        try:
            self._cleanup_backend.remove()
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(error)

    async def _finish_lifecycle(self) -> None:
        if self._lifecycle_dir is None:
            return
        try:
            worker_result = self._worker_result()
            await finish_lifecycle(
                self._lifecycle_dir / "status.json",
                worker_result,
                LIFECYCLE_TIMEOUT_SECONDS,
            )
        except LifecycleError as error:
            self._record_cleanup_error(error)
        except (OSError, ValueError) as error:
            self._record_cleanup_error(error)

    async def _reap_worker(self) -> None:
        if self._process.returncode is None:
            try:
                await asyncio.wait_for(
                    self._process.wait(), timeout=WORKER_EXIT_TIMEOUT_SECONDS
                )
            except TimeoutError:
                self._record_cleanup_error(
                    "worker did not exit within "
                    f"{WORKER_EXIT_TIMEOUT_SECONDS:g} seconds"
                )
            except Exception as error:  # noqa: BLE001 - cleanup records every fault
                self._record_cleanup_error(f"worker cleanup did not finish: {error}")
            return
        try:
            await self._process.wait()
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(f"worker cleanup did not finish: {error}")

    async def _cleanup(self) -> None:
        self._exited_before_stop = self._process.returncode is not None
        self._kill_worker()
        self._kill_cleanup()
        await self._reap_worker()
        await self._finish_cleanup()
        self._stopped = True

    async def stop(self) -> None:
        """Stop the worker and every process that its command cleanup owns."""
        async with self._stop_lock:
            if self._stopped:
                return
            if self._cleanup_task is None:
                self._cleanup_task = asyncio.create_task(self._cleanup())
            task = self._cleanup_task
            try:
                await _await_cleanup(task)
            except BaseException:
                if task.cancelled() or task.exception() is not None:
                    self._cleanup_task = None
                raise

    def _worker_result(self) -> dict[str, JsonValue] | None:
        path = self._control / "result.json"
        try:
            value = read_json(path)
        except _MISSING_WORKER_RESULT:
            # The runner creates the result file empty, and a worker that never
            # wrote a result leaves it that way.
            return None
        if isinstance(value, dict):
            return value
        raise ValueError(f"worker result must be an object: {path}")

    def _finish(self, exit_code: int) -> CommandResult:
        if self._result is None:
            self._result = CommandResult(
                exit_code=exit_code,
                started_at=self._started_at,
                finished_at=_utc_now(),
                cleanup_error=self._cleanup_error,
                error_stage=self._error_stage,
                timed_out=self._timed_out,
            )
        return self._result

    async def _finalize_after_failure(self) -> None:
        """Complete cleanup without replacing the primary failure."""
        try:
            await self.stop()
        except asyncio.CancelledError:
            pass
        except Exception as error:  # noqa: BLE001 - keep the primary failure
            self._record_cleanup_error(error)

    def _result_exit_code(self, worker_exit: int) -> int:
        result = self._worker_result()
        if result is None:
            if self._stopped and not self._exited_before_stop:
                return 137
            self._record_cleanup_error(f"worker exited {worker_exit} without a result")
            return 125
        exit_code = _worker_exit_code(result)
        error = result.get("error")
        stage = _worker_error_stage(result)
        if bool(error) or stage is not None:
            resolved_stage: CommandErrorStage = stage or "worker"
            self._error_stage = resolved_stage
            message = str(error) if bool(error) else "empty diagnostic"
            self._record_cleanup_error(f"{resolved_stage}: {message}")
            return 125
        return exit_code

    def exited(self) -> bool:
        """Return true when the worker process has exited."""
        return self._result is not None or self._process.returncode is not None

    async def wait(self) -> CommandResult:
        async with self._wait_lock:
            if self._result is not None:
                return self._result
            try:
                worker_exit = await asyncio.wait_for(
                    asyncio.shield(self._process.wait()),
                    timeout=self._request.timeout_seconds,
                )
            except TimeoutError:
                # A deadline timeout keeps exit 124 and its timed_out fact.
                # The cleanup_error field still reports cleanup faults.
                self._timed_out = True
                await self.stop()
                return self._finish(124)
            except asyncio.CancelledError:
                await self._finalize_after_failure()
                raise

            try:
                exit_code = self._result_exit_code(worker_exit)
            except BaseException:
                await self._finalize_after_failure()
                raise
            await self.stop()
            if self._cleanup_error is not None:
                exit_code = 125
            return self._finish(exit_code)


def _prepare_control(
    request: CommandRequest, system: str
) -> tuple[Path, Path, Path | None]:
    """Create the output files, control directory, and lifecycle directory."""
    request.stdout_path.parent.mkdir(parents=True, exist_ok=True)
    request.stderr_path.parent.mkdir(parents=True, exist_ok=True)
    request.stdout_path.touch(exist_ok=True)
    request.stderr_path.touch(exist_ok=True)
    control_name = f"nono-{uuid.uuid7().hex}"
    parent = (
        request.profile_path.parent
        if system == "Darwin"
        else request.stdout_path.parent
    )
    control = parent / control_name
    created = False
    try:
        if system == "Darwin":
            control.mkdir(mode=0o700, parents=True)
            created = True
            lifecycle = control / "lifecycle"
            lifecycle.mkdir(mode=0o700)
            lifecycle_dir: Path | None = Path(os.path.realpath(lifecycle))
        else:
            control.mkdir(parents=True)
            created = True
            lifecycle_dir = None
        worker_request: dict[str, JsonValue] = {
            "argv": list(request.argv),
            "cwd": str(request.cwd),
            "env": dict(request.env),
            "profile_path": str(request.profile_path),
            "stdout_path": str(request.stdout_path),
            "stderr_path": str(request.stderr_path),
            "result_path": str(control / "result.json"),
        }
        if lifecycle_dir is not None:
            worker_request["lifecycle_dir"] = str(lifecycle_dir)
        request_path = control / "request.json"
        request_path.write_text(json.dumps(worker_request, sort_keys=True) + "\n")
        (control / "result.json").touch()
    except BaseException:
        if created:
            shutil.rmtree(control, ignore_errors=True)
        raise
    return control, request_path, lifecycle_dir


async def _drain_cleanup(cleanup: CommandCleanup | None) -> None:
    """Kill, wait for, and remove one command cleanup without a new fault."""
    if cleanup is None:
        return
    with contextlib.suppress(Exception):
        cleanup.kill()
    with contextlib.suppress(Exception):
        await cleanup.wait_empty(_CLEANUP_TIMEOUT_SECONDS)
    with contextlib.suppress(Exception):
        cleanup.remove()


async def _cleanup_failed_start(  # noqa: PLR0913, PLR0917 - start resources
    process: asyncio.subprocess.Process | None,
    request: CommandRequest,
    control: Path | None,
    cleanup: CommandCleanup | None,
    pidfd: int | None,
    lifecycle_dir: Path | None,
) -> None:
    """Remove every resource from a failed start without a new fault."""
    try:
        if process is not None and control is not None:
            running = RunningNonoCommand(
                process, request, control, cleanup, pidfd, lifecycle_dir
            )
            await running.stop()
        elif process is None and cleanup is not None:
            await _await_cleanup(asyncio.create_task(_drain_cleanup(cleanup)))
    finally:
        if cleanup is None and control is not None and process is None:
            shutil.rmtree(control, ignore_errors=True)


def _create_command_cleanup() -> CommandCleanup | None:
    system = platform.system()
    if system == "Linux":
        return CommandCgroup.create()
    if system == "Darwin":
        return None
    raise CommandCleanupUnavailableError(
        "Safe command cleanup requires Linux cgroup v2 or macOS supervisor "
        f"cleanup; unsupported platform: {system}"
    )


class NonoProcessRunner:
    async def start(self, request: CommandRequest) -> RunningNonoCommand:
        if not request.argv:
            raise ValueError("A command argv is required")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        system = platform.system()
        cleanup = _create_command_cleanup()
        process: asyncio.subprocess.Process | None = None
        pidfd: int | None = None
        control: Path | None = None
        lifecycle_dir: Path | None = None
        try:
            control, request_path, lifecycle_dir = _prepare_control(request, system)
            cleanup_environment = (
                cleanup.worker_environment() if cleanup is not None else {}
            )
            environment = {
                "PATH": os.environ.get("PATH", ""),
                "PYTHONPATH": str(PACKAGE_ROOT),
                "PYTHONDONTWRITEBYTECODE": "1",
                **cleanup_environment,
            }
            # The worker logs open before the subprocess starts, which is a short
            # blocking step inside the sandbox boundary.
            with (
                (control / "worker.stdout").open("wb") as stdout,
                (control / "worker.stderr").open("wb") as stderr,
            ):
                process = await asyncio.create_subprocess_exec(
                    sys.executable,
                    "-m",
                    "satyrn_evals.nono.worker",
                    str(request_path),
                    env=environment,
                    stdin=asyncio.subprocess.DEVNULL,
                    stdout=stdout,
                    stderr=stderr,
                    start_new_session=True,
                )
            if cleanup is not None:
                pidfd = _open_worker_pidfd(process)
        except BaseException:
            with contextlib.suppress(BaseException):
                await _cleanup_failed_start(
                    process, request, control, cleanup, pidfd, lifecycle_dir
                )
            raise
        return RunningNonoCommand(
            process, request, control, cleanup, pidfd, lifecycle_dir
        )

    async def run(self, request: CommandRequest) -> CommandResult:
        running = await self.start(request)
        return await running.wait()
