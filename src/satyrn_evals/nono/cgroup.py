"""Own one command process tree in a per-command cgroup v2 directory."""

from __future__ import annotations

import asyncio
import os
import platform
import signal
import time
import uuid
from pathlib import Path

from satyrn_evals.nono.cleanup import CommandCleanupUnavailableError
from satyrn_evals.nono.darwin import probe_darwin_command_cleanup
from satyrn_evals.nono.pidfd import open_pidfd

COMMAND_CGROUP_ENV: str = "SATYRN_NONO_CGROUP"
"""The environment variable that names a worker's command cgroup."""

_CGROUP_ROOT: Path = Path("/sys/fs/cgroup")
_PROC_CGROUP: Path = Path("/proc/self/cgroup")
_CGROUP_LINE_FIELDS: int = 3
_CGROUP_EVENT_FIELDS: int = 2
_POLL_SECONDS: float = 0.01


CgroupUnavailableError = CommandCleanupUnavailableError


def _current_cgroup_directory() -> Path:
    """Return the cgroup v2 directory that holds the runner process."""
    try:
        text = _PROC_CGROUP.read_text()
    except OSError as error:
        raise CgroupUnavailableError(
            f"Safe command cleanup requires cgroup v2 and /proc/self/cgroup: {error}"
        ) from error
    paths: list[str] = []
    for line in text.splitlines():
        fields = line.split(":", 2)
        if len(fields) == _CGROUP_LINE_FIELDS and fields[0] == "0" and fields[1] == "":
            paths.append(fields[2])
    if len(paths) != 1:
        raise CgroupUnavailableError(
            f"Safe command cleanup requires one cgroup v2 hierarchy in {_PROC_CGROUP}"
        )
    directory = _CGROUP_ROOT / paths[0].lstrip("/")
    if not directory.is_dir():
        raise CgroupUnavailableError(
            f"Safe command cleanup requires the cgroup v2 directory {directory}"
        )
    return directory


def join_command_cgroup(directory: Path) -> None:
    """Move the calling process into one host-owned command cgroup."""
    (directory / "cgroup.procs").write_text(f"{os.getpid()}\n")


class CommandCgroup:
    """One delegated cgroup v2 directory that holds a command process tree."""

    def __init__(self, path: Path) -> None:
        self.path = path

    @property
    def owns_worker_kill(self) -> bool:
        return False

    def worker_environment(self) -> dict[str, str]:
        """Return the worker environment that names this command cgroup."""
        return {COMMAND_CGROUP_ENV: str(self.path)}

    def attach_worker(self, process: asyncio.subprocess.Process) -> None:
        """The worker joins the cgroup itself through its environment."""
        del process

    def start_monitoring(self) -> None:
        """The kernel owns cgroup membership, so no monitor task is needed."""

    @classmethod
    def create(cls) -> CommandCgroup:
        """Create one empty command cgroup under the current cgroup directory."""
        base = _current_cgroup_directory()
        path = base / f"satyrn-{uuid.uuid4().hex}"
        try:
            path.mkdir()
        except OSError as error:
            raise CgroupUnavailableError(
                "Safe command cleanup requires a writable cgroup v2 delegation: "
                f"cannot create {path}: {error}. Enable cgroup v2 delegation "
                "for the user session and retry."
            ) from error
        return cls(path)

    @property
    def procs_path(self) -> Path:
        """The file that lists the processes in this cgroup."""
        return self.path / "cgroup.procs"

    @property
    def kill_path(self) -> Path:
        """The kernel file that kills every process in this cgroup."""
        return self.path / "cgroup.kill"

    @property
    def events_path(self) -> Path:
        """The kernel file that reports whether this cgroup is populated."""
        return self.path / "cgroup.events"

    def process_ids(self) -> list[int]:
        """Return the process ids that the kernel reports in this cgroup."""
        try:
            text = self.procs_path.read_text()
        except OSError as error:
            raise OSError(f"Cannot read {self.procs_path}: {error}") from error
        return [int(token) for token in text.split()]

    def kill(self) -> None:
        """Kill every process in the cgroup through the kernel cgroup object."""
        try:
            self.kill_path.write_text("1\n")
        except OSError as error:
            raise OSError(
                f"Cannot kill the command cgroup {self.path}: {error}"
            ) from error

    def _populated(self) -> bool | None:
        """Return the kernel population state, or None without cgroup.events."""
        try:
            text = self.events_path.read_text()
        except OSError:
            return None
        for line in text.splitlines():
            fields = line.split()
            if len(fields) == _CGROUP_EVENT_FIELDS and fields[0] == "populated":
                if fields[1] == "1":
                    return True
                if fields[1] == "0":
                    return False
        return None

    async def wait_empty(self, timeout_seconds: float) -> None:
        """Wait until the kernel reports an unpopulated cgroup with no processes."""
        deadline = time.monotonic() + timeout_seconds
        while True:
            remaining = self.process_ids()
            populated = self._populated()
            if not remaining and populated is not True:
                return
            if time.monotonic() >= deadline:
                if populated is True:
                    raise OSError(f"The command cgroup {self.path} is still populated")
                raise OSError(
                    f"The command cgroup {self.path} still has processes: "
                    f"{sorted(remaining)}"
                )
            await asyncio.sleep(_POLL_SECONDS)

    def remove(self) -> None:
        """Remove the empty command cgroup directory."""
        try:
            self.path.rmdir()
        except OSError as error:
            raise OSError(
                f"Cannot remove the command cgroup {self.path}: {error}"
            ) from error


def _probe_pidfd() -> None:
    """Prove that the host can open and close a pidfd."""
    try:
        pidfd = open_pidfd(os.getpid())
    except OSError as error:
        raise CgroupUnavailableError(
            "Safe command cleanup requires Linux pidfd support for the worker: "
            f"cannot open a pidfd: {error}"
        ) from error
    try:
        os.close(pidfd)
    except OSError as error:
        raise CgroupUnavailableError(
            "Safe command cleanup requires Linux pidfd support for the worker: "
            f"cannot close a pidfd: {error}"
        ) from error


def probe_command_cgroup() -> None:
    """Prove that the host can create, kill, remove, and signal safely."""
    system = platform.system()
    if system == "Darwin":
        probe_darwin_command_cleanup()
        return
    if system != "Linux":
        raise CgroupUnavailableError(
            "Safe command cleanup requires Linux cgroup v2 or macOS process "
            f"cleanup; unsupported platform: {system}"
        )
    if not hasattr(signal, "pidfd_send_signal"):
        raise CgroupUnavailableError(
            "Safe command cleanup requires Linux pidfd support for the worker"
        )
    _probe_pidfd()
    cgroup = CommandCgroup.create()
    failure: CgroupUnavailableError | None = None
    try:
        cgroup.kill()
    except OSError as error:
        failure = CgroupUnavailableError(
            f"Safe command cleanup cannot own its cgroup {cgroup.path}: {error}"
        )
    try:
        cgroup.remove()
    except OSError as error:
        if failure is None:
            failure = CgroupUnavailableError(
                f"Safe command cleanup cannot own its cgroup {cgroup.path}: {error}"
            )
    if failure is not None:
        raise failure
