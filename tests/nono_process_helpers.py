"""Shared test doubles for the Nono process and worker tests."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import override

from satyrn_evals.nono.cgroup import CommandCgroup
from satyrn_evals.runtime.json import JsonValue
from tests.support import as_object, parse_json
from tests.support import text as as_text


class FakeWorkerProcess:
    def __init__(self, result: JsonValue | None = None, hang: bool = False) -> None:
        self.result = result
        self.hang = hang
        self.returncode: int | None = None
        self.pid = 742001
        self.request_path: Path | None = None
        self.environment: dict[str, str] = {}
        self.finished = asyncio.Event()
        self.killed = False

    def kill(self) -> None:
        self.killed = True
        self.finish(-9)

    def finish(self, exit_code: int) -> None:
        if self.returncode is not None:
            return
        if self.result is not None and self.request_path is not None:
            request = as_object(parse_json(self.request_path.read_text()))
            Path(as_text(request["result_path"])).write_text(json.dumps(self.result))
        self.returncode = exit_code
        self.finished.set()

    async def wait(self) -> int:
        if not self.hang:
            self.finish(0)
        await self.finished.wait()
        assert self.returncode is not None
        return self.returncode


class FakeCgroup(CommandCgroup):
    """Record command cgroup cleanup without a real delegated cgroup."""

    def __init__(
        self,
        fake_process: FakeWorkerProcess,
        error: str | None = None,
        *,
        finish_on_kill: bool = True,
    ) -> None:
        super().__init__(Path("/sys/fs/cgroup/fake-command"))
        self.fake_process = fake_process
        self.error = error
        self.finish_on_kill = finish_on_kill
        self.kills = 0
        self.waits: list[float] = []
        self.removed = False
        self.entered = asyncio.Event()
        self.gate: asyncio.Event | None = None

    @override
    def kill(self) -> None:
        self.kills += 1
        if self.error is not None:
            raise OSError(self.error)
        if self.finish_on_kill and self.fake_process.returncode is None:
            self.fake_process.finish(-9)

    @override
    async def wait_empty(self, timeout_seconds: float) -> None:
        self.waits.append(timeout_seconds)
        self.entered.set()
        if self.gate is not None:
            await self.gate.wait()
        if self.error is not None:
            raise OSError(self.error)

    @override
    def remove(self) -> None:
        self.removed = True
        if self.error is not None:
            raise OSError(self.error)
