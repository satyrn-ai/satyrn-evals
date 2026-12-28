"""Execute streamed commands through the Nono worker process."""

from __future__ import annotations

import asyncio
import contextlib
import json
import os
import platform
import signal
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from satyrn_evals.nono.cgroup import CommandCgroup
from satyrn_evals.nono.cleanup import (
    CommandCleanup,
    CommandCleanupUnavailableError,
)
from satyrn_evals.nono.darwin import DarwinCommandTree
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.process import (
    CommandErrorStage,
    CommandRequest,
    CommandResult,
)

WORKER_EXIT_TIMEOUT_SECONDS: float = 5.0
_CGROUP_CLEANUP_TIMEOUT_SECONDS: float = 2.0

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
    try:
        return os.pidfd_open(process.pid)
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
    """One worker in its host-owned command cgroup."""

    def __init__(
        self,
        process: asyncio.subprocess.Process,
        request: CommandRequest,
        control: Path,
        cgroup: CommandCleanup,
        pidfd: int | None = None,
    ) -> None:
        self._process = process
        self._request = request
        self._control = control
        self._cgroup = cgroup
        self._pidfd = pidfd
        self._started_at = _utc_now()
        self._result: CommandResult | None = None
        self._cleanup_error: str | None = None
        self._error_stage: CommandErrorStage | None = None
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
            try:
                signal.pidfd_send_signal(pidfd, signal.SIGKILL)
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

    def _kill_cgroup(self) -> None:
        try:
            self._cgroup.kill()
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(error)

    async def _finish_cgroup(self) -> None:
        self._kill_cgroup()
        try:
            await self._cgroup.wait_empty(_CGROUP_CLEANUP_TIMEOUT_SECONDS)
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
            self._record_cleanup_error(error)
            return
        try:
            self._cgroup.remove()
        except Exception as error:  # noqa: BLE001 - cleanup records every fault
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
        if self._cgroup.owns_worker_kill:
            self._kill_cgroup()
            if self._cleanup_error is not None:
                self._kill_worker()
        else:
            self._kill_worker()
            self._kill_cgroup()
        await self._reap_worker()
        await self._finish_cgroup()
        self._stopped = True

    async def stop(self) -> None:
        """Stop the worker and every process in its host-owned cgroup."""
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
                await self.stop()
                return self._finish(125 if self._cleanup_error is not None else 124)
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
    if system == "Darwin":
        control_parent = request.profile_path.parent
    else:
        control_parent = request.stdout_path.parent
    control = control_parent / f"nono-{uuid.uuid4().hex}"
    if system == "Darwin":
        control.mkdir(mode=0o700, parents=True)
        lifecycle = control / "lifecycle"
        lifecycle.mkdir(mode=0o700)
        lifecycle_dir: Path | None = Path(os.path.realpath(lifecycle))
    else:
        control.mkdir(parents=True)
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
    return control, request_path, lifecycle_dir


async def _drain_cgroup(cgroup: CommandCleanup) -> None:
    """Kill, wait for, and remove one command cgroup without a new fault."""
    with contextlib.suppress(Exception):
        cgroup.kill()
    with contextlib.suppress(Exception):
        await cgroup.wait_empty(_CGROUP_CLEANUP_TIMEOUT_SECONDS)
    with contextlib.suppress(Exception):
        cgroup.remove()


async def _cleanup_failed_start(
    process: asyncio.subprocess.Process | None,
    request: CommandRequest,
    control: Path,
    cgroup: CommandCleanup,
    pidfd: int | None,
) -> None:
    """Remove every resource from a failed start without a new fault."""
    if process is not None:
        running = RunningNonoCommand(process, request, control, cgroup, pidfd)
        await running.stop()
        return
    await _await_cleanup(asyncio.create_task(_drain_cgroup(cgroup)))


def _create_command_cleanup() -> CommandCleanup:
    system = platform.system()
    if system == "Linux":
        return CommandCgroup.create()
    if system == "Darwin":
        return DarwinCommandTree.create()
    raise CommandCleanupUnavailableError(
        "Safe command cleanup requires Linux cgroup v2 or macOS process "
        f"cleanup; unsupported platform: {system}"
    )


class NonoProcessRunner:
    async def start(self, request: CommandRequest) -> RunningNonoCommand:
        if not request.argv:
            raise ValueError("A command argv is required")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        cgroup = _create_command_cleanup()
        process: asyncio.subprocess.Process | None = None
        pidfd: int | None = None
        control = request.stdout_path.parent
        try:
            control, request_path, _ = _prepare_control(request, platform.system())
            environment = {
                "PATH": os.environ.get("PATH", ""),
                "PYTHONPATH": str(PACKAGE_ROOT),
                "PYTHONDONTWRITEBYTECODE": "1",
                **cgroup.worker_environment(),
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
            cgroup.attach_worker(process)
            cgroup.start_monitoring()
            if platform.system() == "Linux" and not cgroup.owns_worker_kill:
                pidfd = _open_worker_pidfd(process)
        except BaseException:
            with contextlib.suppress(BaseException):
                await _cleanup_failed_start(process, request, control, cgroup, pidfd)
            raise
        return RunningNonoCommand(process, request, control, cgroup, pidfd)

    async def run(self, request: CommandRequest) -> CommandResult:
        running = await self.start(request)
        return await running.wait()
