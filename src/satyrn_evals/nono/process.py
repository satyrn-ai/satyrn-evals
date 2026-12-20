"""Execute streamed commands through the Nono worker process."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from datetime import UTC, datetime
from pathlib import Path

from satyrn_evals.nono.process_groups import (
    kill_process_groups,
    kill_session_processes,
)
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.process import (
    CommandErrorStage,
    CommandRequest,
    CommandResult,
)

WORKER_EXIT_TIMEOUT_SECONDS: float = 5.0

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


def _worker_error_stage(result: dict[str, JsonValue]) -> CommandErrorStage:
    """Return the worker stage as a typed value, and name an absent one."""
    stage = result.get("error_stage")
    if stage == "proxy":
        return "proxy"
    if stage == "sandbox":
        return "sandbox"
    return "worker"


class RunningNonoCommand:
    """One worker and the host-owned session that holds its descendants."""

    def __init__(
        self,
        process: asyncio.subprocess.Process,
        request: CommandRequest,
        control: Path,
    ) -> None:
        self._process = process
        self._request = request
        self._control = control
        self._started_at = _utc_now()
        self._result: CommandResult | None = None
        self._cleanup_error: str | None = None
        self._error_stage: CommandErrorStage | None = None
        self._wait_lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()

    def _record_cleanup_error(self, error: BaseException | str) -> None:
        message = str(error)
        self._cleanup_error = "; ".join(filter(None, (self._cleanup_error, message)))

    async def stop(self) -> None:
        """Stop the child command and let the worker write its own result.

        The worker runs in its own session, so killing the worker group here
        would discard the result it reports for the stopped command.
        """
        async with self._stop_lock:
            try:
                kill_session_processes(
                    self._process.pid,
                    exclude_pids=frozenset({self._process.pid}),
                )
            except Exception as error:  # noqa: BLE001 - cleanup records every fault
                self._record_cleanup_error(error)
            if self._process.returncode is not None:
                await self._process.wait()
                return
            try:
                await asyncio.wait_for(
                    self._process.wait(), timeout=WORKER_EXIT_TIMEOUT_SECONDS
                )
            except TimeoutError:
                pass
            except Exception as error:  # noqa: BLE001 - cleanup records every fault
                self._record_cleanup_error(f"worker cleanup did not finish: {error}")
                return
            else:
                return
            try:
                kill_process_groups({self._process.pid})
            except Exception as error:  # noqa: BLE001 - cleanup records every fault
                self._record_cleanup_error(error)
            try:
                await asyncio.wait_for(
                    self._process.wait(), timeout=WORKER_EXIT_TIMEOUT_SECONDS
                )
            except Exception as error:  # noqa: BLE001 - cleanup records every fault
                self._record_cleanup_error(f"worker cleanup did not finish: {error}")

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
                worker_exit = await asyncio.wait_for(
                    asyncio.shield(self._process.wait()),
                    timeout=self._request.timeout_seconds,
                )
            except TimeoutError:
                await self.stop()
                return self._finish(125 if self._cleanup_error is not None else 124)
            except asyncio.CancelledError:
                await self._stop_after_cancellation()
                raise

            result = self._worker_result()
            if result is None:
                self._record_cleanup_error(
                    f"worker exited {worker_exit} without a result"
                )
                exit_code = 125
            else:
                exit_code = _worker_exit_code(result)
                error = result.get("error")
                if bool(error):
                    stage = _worker_error_stage(result)
                    self._error_stage = stage
                    self._record_cleanup_error(f"{stage}: {error}")
                    exit_code = 125
            await self.stop()
            if self._cleanup_error is not None:
                exit_code = 125
            return self._finish(exit_code)


def _prepare_control(request: CommandRequest) -> tuple[Path, Path]:
    """Create the output files and the control directory for one command."""
    request.stdout_path.parent.mkdir(parents=True, exist_ok=True)
    request.stderr_path.parent.mkdir(parents=True, exist_ok=True)
    request.stdout_path.touch(exist_ok=True)
    request.stderr_path.touch(exist_ok=True)
    control = request.stdout_path.parent / f"nono-{uuid.uuid4().hex}"
    control.mkdir(parents=True)
    worker_request: dict[str, JsonValue] = {
        "argv": list(request.argv),
        "cwd": str(request.cwd),
        "env": dict(request.env),
        "profile_path": str(request.profile_path),
        "stdout_path": str(request.stdout_path),
        "stderr_path": str(request.stderr_path),
        "result_path": str(control / "result.json"),
    }
    request_path = control / "request.json"
    request_path.write_text(json.dumps(worker_request, sort_keys=True) + "\n")
    (control / "result.json").touch()
    return control, request_path


class NonoProcessRunner:
    async def start(self, request: CommandRequest) -> RunningNonoCommand:
        if not request.argv:
            raise ValueError("A command argv is required")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        control, request_path = _prepare_control(request)
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(PACKAGE_ROOT),
            "PYTHONDONTWRITEBYTECODE": "1",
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
        return RunningNonoCommand(process, request, control)

    async def run(self, request: CommandRequest) -> CommandResult:
        running = await self.start(request)
        return await running.wait()
