"""Execute streamed commands through the Nono worker process."""

from __future__ import annotations

import asyncio
import json
import os
import sys
import uuid
from datetime import datetime, timezone
from pathlib import Path

from satyrn_nono.process_groups import kill_process_groups, read_process_group
from satyrn_sandbox.process import CommandRequest, CommandResult

WORKER_EXIT_TIMEOUT_SECONDS = 5.0


def _utc_now() -> str:
    return datetime.now(timezone.utc).isoformat()


class RunningNonoCommand:
    """One worker and its recorded descendant command group."""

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
        self._wait_lock = asyncio.Lock()
        self._stop_lock = asyncio.Lock()

    def _descendant_groups(self) -> set[int]:
        recorded = read_process_group(self._control / "process-group")
        return {recorded} if recorded is not None else set()

    def _record_cleanup_error(self, error: BaseException | str) -> None:
        message = str(error)
        self._cleanup_error = "; ".join(
            filter(None, (self._cleanup_error, message))
        )

    async def stop(self) -> None:
        """Stop the child command and let the worker write its own result.

        The worker runs in its own session, so killing the worker group here
        would discard the result it reports for the stopped command.
        """
        async with self._stop_lock:
            try:
                kill_process_groups(self._descendant_groups())
            except Exception as error:
                self._record_cleanup_error(error)
            if self._process.returncode is not None:
                await self._process.wait()
                return
            try:
                await asyncio.wait_for(
                    self._process.wait(), timeout=WORKER_EXIT_TIMEOUT_SECONDS
                )
                return
            except asyncio.TimeoutError:
                pass
            except Exception as error:
                self._record_cleanup_error(f"worker cleanup did not finish: {error}")
                return
            try:
                kill_process_groups({self._process.pid})
            except Exception as error:
                self._record_cleanup_error(error)
            try:
                await asyncio.wait_for(
                    self._process.wait(), timeout=WORKER_EXIT_TIMEOUT_SECONDS
                )
            except Exception as error:
                self._record_cleanup_error(f"worker cleanup did not finish: {error}")

    def _worker_result(self) -> dict | None:
        path = self._control / "result.json"
        try:
            content = path.read_text().strip()
        except FileNotFoundError:
            return None
        if not content:
            return None
        return json.loads(content)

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
                worker_exit = await asyncio.wait_for(
                    asyncio.shield(self._process.wait()),
                    timeout=self._request.timeout_seconds,
                )
            except asyncio.TimeoutError:
                await self.stop()
                return self._finish(125 if self._cleanup_error else 124)
            except asyncio.CancelledError:
                await self._stop_after_cancellation()
                raise

            result = self._worker_result()
            if result is None:
                self._record_cleanup_error(f"worker exited {worker_exit} without a result")
                exit_code = 125
            else:
                exit_code = int(result.get("exit_code", 125))
                if result.get("error"):
                    self._record_cleanup_error(
                        f"{result.get('error_stage', 'worker')}: {result['error']}"
                    )
                    exit_code = 125
            await self.stop()
            if self._cleanup_error is not None:
                exit_code = 125
            return self._finish(exit_code)


class NonoProcessRunner:
    async def start(self, request: CommandRequest) -> RunningNonoCommand:
        if not request.argv:
            raise ValueError("A command argv is required")
        if request.timeout_seconds <= 0:
            raise ValueError("timeout_seconds must be positive")
        request.stdout_path.parent.mkdir(parents=True, exist_ok=True)
        request.stderr_path.parent.mkdir(parents=True, exist_ok=True)
        request.stdout_path.touch(exist_ok=True)
        request.stderr_path.touch(exist_ok=True)
        control = request.stdout_path.parent / f"nono-{uuid.uuid4().hex}"
        control.mkdir(parents=True)
        worker_request = {
            "argv": list(request.argv),
            "cwd": str(request.cwd),
            "env": dict(request.env),
            "profile_path": str(request.profile_path),
            "stdout_path": str(request.stdout_path),
            "stderr_path": str(request.stderr_path),
            "process_group_path": str(control / "process-group"),
            "result_path": str(control / "result.json"),
        }
        request_path = control / "request.json"
        request_path.write_text(json.dumps(worker_request, sort_keys=True) + "\n")
        (control / "process-group").touch()
        (control / "result.json").touch()
        environment = {
            "PATH": os.environ.get("PATH", ""),
            "PYTHONPATH": str(Path(__file__).resolve().parents[1]),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        with (control / "worker.stdout").open("wb") as stdout, (
            control / "worker.stderr"
        ).open("wb") as stderr:
            process = await asyncio.create_subprocess_exec(
                sys.executable,
                "-m",
                "satyrn_nono.worker",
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
