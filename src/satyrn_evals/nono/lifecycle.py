"""Probe and follow the status that the macOS Nono supervisor publishes."""

from __future__ import annotations

import asyncio
import ctypes
import errno
import json
import os
import shutil
import time
import uuid
from dataclasses import dataclass
from pathlib import Path

from nono_py import CapabilitySet, sandboxed_exec

from satyrn_evals.nono.cleanup import CommandCleanupUnavailableError
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_int, require_object

LIFECYCLE_TIMEOUT_SECONDS: float = 6.0

_STATUS_VERSION: int = 1
_STATES: frozenset[str] = frozenset(
    {"starting", "running", "cleaning", "succeeded", "failed"}
)
_POLL_SECONDS: float = 0.02
_PROBE_UNAVAILABLE: str = "Safe command cleanup requires macOS 14 or later"
_PROBE_COMMAND: tuple[str, ...] = ("/usr/bin/true",)
_PROBE_TIMEOUT_SECONDS: float = 5.0
_PROBE_DIRECTORY_PREFIX: str = "nono-probe-"
_UNSAFE_PROBE_ROOTS: tuple[Path, ...] = tuple(
    Path(os.path.realpath(path)) for path in (f"{os.sep}tmp", "/private/tmp")
)

# The Darwin structures from xnu's proc_info.h and proc_info_private.h.
_PROC_PIDT_BSDINFOWITHUNIQID: int = 18
_INCLUDE_ZOMBIES: int = 1
_BSD_INFO_SIZE: int = 136
_BSD_STATUS_OFFSET: int = 4
_BSD_START_SECONDS_OFFSET: int = 120
_BSD_START_MICROSECONDS_OFFSET: int = 128
_UNIQUE_ID_OFFSET: int = _BSD_INFO_SIZE + 16
_BSD_INFO_WITH_UNIQUE_ID_SIZE: int = _BSD_INFO_SIZE + 56
_ZOMBIE_STATUS: int = 5


class LifecycleError(RuntimeError):
    """The macOS supervisor cleanup status is missing or not successful."""


@dataclass(frozen=True, slots=True)
class SupervisorIdentity:
    """One supervisor process, independent of later reuse of its PID."""

    pid: int
    unique_id: int
    start_sec: int
    start_usec: int


@dataclass(frozen=True, slots=True)
class LifecycleStatus:
    """One validated version 1 lifecycle status document."""

    state: str
    supervisor: SupervisorIdentity
    error: str | None


def _malformed(path: Path, reason: str) -> LifecycleError:
    return LifecycleError(f"malformed lifecycle status {path}: {reason}")


def _read_state(value: JsonValue, path: Path) -> str:
    if isinstance(value, str) and value in _STATES:
        return value
    raise _malformed(path, f"unknown state {value!r}")


def _read_identity(value: JsonValue, path: Path) -> SupervisorIdentity:
    try:
        raw = require_object(value, "supervisor")
        return SupervisorIdentity(
            pid=require_int(raw.get("pid"), "supervisor.pid"),
            unique_id=require_int(raw.get("unique_id"), "supervisor.unique_id"),
            start_sec=require_int(raw.get("start_sec"), "supervisor.start_sec"),
            start_usec=require_int(raw.get("start_usec"), "supervisor.start_usec"),
        )
    except ValueError as error:
        raise _malformed(path, str(error)) from error


def _read_error(value: JsonValue, path: Path) -> str | None:
    if value is None or isinstance(value, str):
        return value
    raise _malformed(path, "error must be a string or null")


def read_lifecycle_status(path: Path) -> LifecycleStatus:
    """Parse one version 1 status document with a valid supervisor identity."""
    try:
        document = read_json(path)
    except (json.JSONDecodeError, UnicodeDecodeError) as error:
        raise _malformed(path, f"not valid JSON: {error}") from error
    try:
        raw = require_object(document, "lifecycle status")
        version = require_int(raw.get("version"), "version")
    except ValueError as error:
        raise _malformed(path, str(error)) from error
    if version != _STATUS_VERSION:
        raise _malformed(path, f"unsupported version {version}")
    return LifecycleStatus(
        state=_read_state(raw.get("state"), path),
        supervisor=_read_identity(raw.get("supervisor"), path),
        error=_read_error(raw.get("error"), path),
    )


def _little_endian(raw: bytes, offset: int, size: int) -> int:
    return int.from_bytes(raw[offset : offset + size], "little")


def _query_supervisor(pid: int) -> tuple[SupervisorIdentity, bool] | None:
    """Return one process identity and zombie state, or None when it is gone."""
    libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
    proc_pidinfo = libproc.proc_pidinfo
    proc_pidinfo.argtypes = [
        ctypes.c_int,
        ctypes.c_int,
        ctypes.c_uint64,
        ctypes.c_void_p,
        ctypes.c_int,
    ]
    proc_pidinfo.restype = ctypes.c_int
    buffer = ctypes.create_string_buffer(_BSD_INFO_WITH_UNIQUE_ID_SIZE)
    ctypes.set_errno(0)
    written = int(
        proc_pidinfo(
            pid,
            _PROC_PIDT_BSDINFOWITHUNIQID,
            _INCLUDE_ZOMBIES,
            buffer,
            _BSD_INFO_WITH_UNIQUE_ID_SIZE,
        )
    )
    if written == _BSD_INFO_WITH_UNIQUE_ID_SIZE:
        raw = buffer.raw
        identity = SupervisorIdentity(
            pid=pid,
            unique_id=_little_endian(raw, _UNIQUE_ID_OFFSET, 8),
            start_sec=_little_endian(raw, _BSD_START_SECONDS_OFFSET, 8),
            start_usec=_little_endian(raw, _BSD_START_MICROSECONDS_OFFSET, 8),
        )
        zombie = _little_endian(raw, _BSD_STATUS_OFFSET, 4) == _ZOMBIE_STATUS
        return identity, zombie
    error = ctypes.get_errno()
    if written == 0 and error in (errno.ESRCH, errno.EPERM):
        return None
    raise OSError(
        error or errno.EIO,
        f"proc_pidinfo returned {written} bytes for process {pid}",
    )


def _supervisor_alive(identity: SupervisorIdentity) -> bool:
    """Return true when the query reports the same non-zombie process."""
    try:
        current = _query_supervisor(identity.pid)
    except OSError:
        return False
    if current is None:
        return False
    observed, zombie = current
    return observed == identity and not zombie


def _claim_status(path: Path) -> bool:
    """Create the status file exclusively, or return false when it exists."""
    try:
        descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o600)
    except FileExistsError:
        return False
    os.close(descriptor)
    return True


def _sandbox_returned(worker_result: dict[str, JsonValue] | None) -> bool:
    """Only a normal worker result proves that sandboxed_exec() returned."""
    return worker_result is not None and worker_result.get("error_stage") is None


def _cleanup_failure(status: LifecycleStatus) -> LifecycleError:
    if status.error is not None and status.error != "":
        return LifecycleError(f"macOS command cleanup failed: {status.error}")
    return LifecycleError("macOS command cleanup failed")


def _dead_supervisor(path: Path) -> LifecycleError:
    return LifecycleError(f"the macOS supervisor is not alive and {path} is not final")


def _apply_fresh_status(path: Path) -> None:
    """Apply one terminal status that arrived during a liveness check."""
    try:
        fresh = read_lifecycle_status(path)
    except (FileNotFoundError, LifecycleError) as error:
        raise _dead_supervisor(path) from error
    if fresh.state == "succeeded":
        return
    if fresh.state == "failed":
        raise _cleanup_failure(fresh)
    raise _dead_supervisor(path)


async def finish_lifecycle(
    status_path: Path,
    worker_result: dict[str, JsonValue] | None,
    timeout_seconds: float = LIFECYCLE_TIMEOUT_SECONDS,
) -> None:
    """Confirm that the macOS supervisor finished cleanup of the command."""
    if _claim_status(status_path):
        if _sandbox_returned(worker_result):
            raise LifecycleError(
                f"the macOS supervisor published no status at {status_path}"
            )
        return
    deadline = time.monotonic() + timeout_seconds
    while True:
        status = read_lifecycle_status(status_path)
        if status.state == "succeeded":
            return
        if status.state == "failed":
            raise _cleanup_failure(status)
        if not _supervisor_alive(status.supervisor):
            _apply_fresh_status(status_path)
            return
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            raise LifecycleError(
                "macOS command cleanup did not reach a final state within "
                f"{timeout_seconds:g} seconds"
            )
        await asyncio.sleep(min(_POLL_SECONDS, remaining))


def _probe_unavailable(reason: object) -> CommandCleanupUnavailableError:
    return CommandCleanupUnavailableError(f"{_PROBE_UNAVAILABLE}: {reason}")


def _probe_control_root(control_root: Path) -> Path:
    """Return the resolved control root, or reject an unsafe /tmp location."""
    root = Path(os.path.realpath(control_root))
    for forbidden in _UNSAFE_PROBE_ROOTS:
        if root == forbidden or root.is_relative_to(forbidden):
            raise _probe_unavailable(
                f"the control root {root} must not be under {forbidden}"
            )
    return root


def _run_lifecycle_probe(lifecycle_dir: Path, capabilities: CapabilitySet) -> None:
    resolved = os.path.realpath(lifecycle_dir)
    try:
        executed = sandboxed_exec(
            capabilities,
            list(_PROBE_COMMAND),
            timeout_secs=_PROBE_TIMEOUT_SECONDS,
            inherit_env=False,
            lifecycle_dir=resolved,
        )
    except Exception as error:
        raise _probe_unavailable(error) from error
    if executed.exit_code != 0:
        raise _probe_unavailable(f"the probe command exited with {executed.exit_code}")
    try:
        status = read_lifecycle_status(Path(resolved) / "status.json")
    except (OSError, LifecycleError) as error:
        raise _probe_unavailable(error) from error
    if status.state != "succeeded":
        reason = (
            status.error
            if status.error is not None and status.error != ""
            else f"the supervisor reported {status.state}"
        )
        raise _probe_unavailable(reason)


def probe_darwin_lifecycle(control_root: Path, capabilities: CapabilitySet) -> None:
    """Prove that the macOS supervisor can clean up a sandboxed command."""
    root = _probe_control_root(control_root)
    lifecycle_dir = root / f"{_PROBE_DIRECTORY_PREFIX}{uuid.uuid4().hex}"
    try:
        lifecycle_dir.mkdir(mode=0o700)
    except OSError as error:
        raise _probe_unavailable(f"cannot create {lifecycle_dir}: {error}") from error
    try:
        _run_lifecycle_probe(lifecycle_dir, capabilities)
    finally:
        shutil.rmtree(lifecycle_dir, ignore_errors=True)
