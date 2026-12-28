"""Own one command process tree on Darwin with Mach ports and audit tokens."""

from __future__ import annotations

import asyncio
import contextlib
import ctypes
import errno
import os
import signal
import subprocess
import sys
import time
from dataclasses import dataclass
from typing import Protocol

from satyrn_evals.nono.cleanup import CommandCleanupUnavailableError

_MONITOR_SECONDS: float = 0.02
_POLL_SECONDS: float = 0.01
_PROBE_TIMEOUT_SECONDS: float = 2.0
_TASK_PORT_ATTEMPTS: int = 3
_PROC_PIDTBSDINFO: int = 3
_PROC_BSDINFO_SIZE: int = 136
_STATUS_OFFSET: int = 4
_ZOMBIE_STATUS: int = 5
_PID_OFFSET: int = 12
_PPID_OFFSET: int = 16
_START_SECONDS_OFFSET: int = 120
_START_MICROSECONDS_OFFSET: int = 128
_TASK_AUDIT_TOKEN: int = 15
_AUDIT_TOKEN_WORDS: int = 8
_AUDIT_TOKEN_SIZE: int = 32
_MAX_CHILD_CAPACITY: int = 4096
_MACH_SEND_INVALID_DEST: int = 0x10000003
_MACH_SEND_INVALID_RIGHT: int = 0x1000000A
_KERN_INVALID_ARGUMENT: int = 4
_DEAD_PORT_ERRORS: tuple[int, int, int] = (
    _MACH_SEND_INVALID_DEST,
    _MACH_SEND_INVALID_RIGHT,
    _KERN_INVALID_ARGUMENT,
)


class _AuditToken(ctypes.Structure):
    """The opaque 32-byte audit token in its by-value ABI form."""

    _fields_ = [("val", ctypes.c_uint32 * _AUDIT_TOKEN_WORDS)]


class _TaskPortDetached(OSError):
    """The process task is detaching during exit, so no task port can open."""


@dataclass(frozen=True, slots=True)
class _ProcessSnapshot:
    """One process instance as the kernel reports it."""

    pid: int
    ppid: int
    start_seconds: int
    start_microseconds: int
    status: int = 2


@dataclass(slots=True)
class _TrackedProcess:
    """One task-name port held for a tracked process."""

    port: int
    pid: int
    snapshot: _ProcessSnapshot


class _DarwinApi(Protocol):
    """Small boundary over the macOS process interfaces."""

    def list_children(self, pid: int) -> list[int]: ...

    def process_info(self, pid: int) -> _ProcessSnapshot | None: ...

    def open_task_port(self, pid: int) -> int | None: ...

    def audit_token(self, port: int) -> bytes | None: ...

    def token_pid(self, token: bytes) -> int: ...

    def signal_token(self, token: bytes, signal_number: int) -> int: ...

    def deallocate(self, port: int) -> None: ...


class _CtypesDarwinApi:
    """The ctypes implementation of the Darwin process interfaces."""

    def __init__(self) -> None:
        libsystem = ctypes.CDLL("/usr/lib/libSystem.B.dylib", use_errno=True)
        libproc = ctypes.CDLL("/usr/lib/libproc.dylib", use_errno=True)
        libbsm = ctypes.CDLL("/usr/lib/libbsm.0.dylib", use_errno=True)

        self._mach_task_self = libsystem.mach_task_self
        self._mach_task_self.argtypes = []
        self._mach_task_self.restype = ctypes.c_uint

        self._task_name_for_pid = libsystem.task_name_for_pid
        self._task_name_for_pid.argtypes = [
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.POINTER(ctypes.c_uint),
        ]
        self._task_name_for_pid.restype = ctypes.c_int

        self._task_info = libsystem.task_info
        self._task_info.argtypes = [
            ctypes.c_uint,
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.POINTER(ctypes.c_uint),
        ]
        self._task_info.restype = ctypes.c_int

        self._mach_port_deallocate = libsystem.mach_port_deallocate
        self._mach_port_deallocate.argtypes = [ctypes.c_uint, ctypes.c_uint]
        self._mach_port_deallocate.restype = ctypes.c_int

        self._proc_listchildpids = libproc.proc_listchildpids
        self._proc_listchildpids.argtypes = [
            ctypes.c_int,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        self._proc_listchildpids.restype = ctypes.c_int

        self._proc_pidinfo = libproc.proc_pidinfo
        self._proc_pidinfo.argtypes = [
            ctypes.c_int,
            ctypes.c_int,
            ctypes.c_uint64,
            ctypes.c_void_p,
            ctypes.c_int,
        ]
        self._proc_pidinfo.restype = ctypes.c_int

        self._proc_signal_with_audittoken = libproc.proc_signal_with_audittoken
        self._proc_signal_with_audittoken.argtypes = [ctypes.c_void_p, ctypes.c_int]
        self._proc_signal_with_audittoken.restype = ctypes.c_int

        self._audit_token_to_pid = libbsm.audit_token_to_pid
        self._audit_token_to_pid.argtypes = [_AuditToken]
        self._audit_token_to_pid.restype = ctypes.c_int

        self._self_task = int(self._mach_task_self())

    def list_children(self, pid: int) -> list[int]:
        capacity = 64
        while capacity <= _MAX_CHILD_CAPACITY:
            buffer = (ctypes.c_int * capacity)()
            count = int(self._proc_listchildpids(pid, buffer, ctypes.sizeof(buffer)))
            if count < 0:
                error = ctypes.get_errno()
                raise OSError(error, f"proc_listchildpids failed for {pid}")
            if count < capacity:
                return [int(buffer[index]) for index in range(count)]
            capacity *= 2
        raise OSError(f"Too many children for process {pid}")

    def process_info(self, pid: int) -> _ProcessSnapshot | None:
        buffer = ctypes.create_string_buffer(_PROC_BSDINFO_SIZE)
        got = int(
            self._proc_pidinfo(
                pid,
                _PROC_PIDTBSDINFO,
                0,
                buffer,
                _PROC_BSDINFO_SIZE,
            )
        )
        if got == 0:
            return None
        if got < 0:
            error = ctypes.get_errno() or errno.EIO
            if error == errno.ESRCH:
                return None
            raise OSError(error, f"proc_pidinfo failed for process {pid}")
        if got != _PROC_BSDINFO_SIZE:
            raise OSError(
                errno.EIO,
                f"proc_pidinfo returned {got} bytes for process {pid}",
            )
        raw = buffer.raw
        return _ProcessSnapshot(
            pid=int.from_bytes(raw[_PID_OFFSET : _PID_OFFSET + 4], "little"),
            ppid=int.from_bytes(raw[_PPID_OFFSET : _PPID_OFFSET + 4], "little"),
            start_seconds=int.from_bytes(
                raw[_START_SECONDS_OFFSET : _START_SECONDS_OFFSET + 8], "little"
            ),
            start_microseconds=int.from_bytes(
                raw[_START_MICROSECONDS_OFFSET : _START_MICROSECONDS_OFFSET + 8],
                "little",
            ),
            status=int.from_bytes(raw[_STATUS_OFFSET : _STATUS_OFFSET + 4], "little"),
        )

    def open_task_port(self, pid: int) -> int | None:
        for _attempt in range(_TASK_PORT_ATTEMPTS):
            port = ctypes.c_uint(0)
            result = int(
                self._task_name_for_pid(self._self_task, pid, ctypes.byref(port))
            )
            if result == 0:
                if port.value != 0:
                    return int(port.value)
                # XNU returns KERN_SUCCESS with MACH_PORT_NULL while the task
                # detaches during exit, before p_stat becomes SZOMB. Retry so
                # a live task that still owns a port is tracked, not dropped.
                # A persistent empty port has no task to control.
                snapshot = self.process_info(pid)
                if snapshot is None or snapshot.status == _ZOMBIE_STATUS:
                    return None
                continue
            snapshot = self.process_info(pid)
            if snapshot is None or snapshot.status == _ZOMBIE_STATUS:
                return None
            raise OSError(
                errno.EIO,
                f"task_name_for_pid failed for process {pid}: {result}",
            )
        raise _TaskPortDetached(
            errno.EIO,
            f"task_name_for_pid returned an empty port for process {pid}",
        )

    def audit_token(self, port: int) -> bytes | None:
        buffer = ctypes.create_string_buffer(_AUDIT_TOKEN_SIZE)
        count = ctypes.c_uint(_AUDIT_TOKEN_WORDS)
        result = int(
            self._task_info(
                port,
                _TASK_AUDIT_TOKEN,
                buffer,
                ctypes.byref(count),
            )
        )
        if result in _DEAD_PORT_ERRORS:
            return None
        if result != 0:
            raise OSError(
                errno.EIO,
                f"task_info failed for port {port}: {result}",
            )
        return buffer.raw

    def token_pid(self, token: bytes) -> int:
        value = _AuditToken.from_buffer_copy(token)
        return int(self._audit_token_to_pid(value))

    def signal_token(self, token: bytes, signal_number: int) -> int:
        buffer = ctypes.create_string_buffer(token, len(token))
        result = int(
            self._proc_signal_with_audittoken(
                ctypes.cast(buffer, ctypes.c_void_p), signal_number
            )
        )
        if result not in (0, errno.ESRCH):
            raise OSError(result, os.strerror(result))
        return result

    def deallocate(self, port: int) -> None:
        result = int(self._mach_port_deallocate(self._self_task, port))
        if result != 0:
            raise OSError(f"mach_port_deallocate failed for port {port}: {result}")


def _load_api() -> _DarwinApi:
    return _CtypesDarwinApi()


def _unavailable(error: BaseException) -> CommandCleanupUnavailableError:
    return CommandCleanupUnavailableError(
        f"Safe command cleanup requires macOS process cleanup: {error}"
    )


class DarwinCommandTree:
    """One host-owned Darwin process tree tracked by task-name ports."""

    def __init__(self, api: _DarwinApi) -> None:
        self._api = api
        self._tracked: dict[int, _TrackedProcess] = {}
        self._worker_pid: int | None = None
        self._stopping = False
        self._removed = False
        self._monitor_task: asyncio.Task[None] | None = None
        self._monitor_error: BaseException | None = None

    @classmethod
    def create(cls) -> DarwinCommandTree:
        try:
            api = _load_api()
        except (AttributeError, OSError) as error:
            raise _unavailable(error) from error
        return cls(api)

    @property
    def owns_worker_kill(self) -> bool:
        return self._worker_pid is not None

    def worker_environment(self) -> dict[str, str]:
        return {}

    def _live_snapshot(self, pid: int) -> _ProcessSnapshot | None:
        snapshot = self._api.process_info(pid)
        if snapshot is None or snapshot.status == _ZOMBIE_STATUS:
            return None
        return snapshot

    @staticmethod
    def _same_instance(
        snapshot: _ProcessSnapshot | None, expected: _ProcessSnapshot
    ) -> bool:
        return (
            snapshot is not None
            and snapshot.pid == expected.pid
            and snapshot.start_seconds == expected.start_seconds
            and snapshot.start_microseconds == expected.start_microseconds
        )

    def _identity(
        self,
        pid: int,
        *,
        expected_ppid: int | None = None,
    ) -> _TrackedProcess | None:
        snapshot = self._live_snapshot(pid)
        if snapshot is None or (
            expected_ppid is not None and snapshot.ppid != expected_ppid
        ):
            return None
        try:
            port = self._api.open_task_port(pid)
        except _TaskPortDetached:
            return None
        if port is None:
            return None
        valid = False
        try:
            token = self._api.audit_token(port)
            after = self._live_snapshot(pid)
            if (
                token is not None
                and self._api.token_pid(token) == pid
                and after is not None
                and after.ppid == snapshot.ppid
                and self._same_instance(after, snapshot)
            ):
                valid = True
                return _TrackedProcess(port=port, pid=pid, snapshot=after)
            return None
        finally:
            if not valid:
                self._api.deallocate(port)

    def attach_worker(self, process: asyncio.subprocess.Process) -> None:
        pid = int(process.pid)
        try:
            snapshot = self._live_snapshot(pid)
        except OSError as error:
            raise _unavailable(error) from error
        if snapshot is None:
            return
        try:
            tracked = self._identity(pid)
        except (AttributeError, OSError) as error:
            raise _unavailable(error) from error
        if tracked is None:
            raise CommandCleanupUnavailableError(
                f"Safe command cleanup cannot identify the worker process {pid}"
            )
        self._tracked[tracked.pid] = tracked
        self._worker_pid = pid

    def _ensure_port(self, tracked: _TrackedProcess) -> bool:
        if self._api.audit_token(tracked.port) is not None:
            return True
        snapshot = self._live_snapshot(tracked.pid)
        if not self._same_instance(snapshot, tracked.snapshot):
            return False
        try:
            port = self._api.open_task_port(tracked.pid)
        except _TaskPortDetached:
            return False
        if port is None:
            if self._same_instance(self._live_snapshot(tracked.pid), tracked.snapshot):
                raise OSError(
                    f"Cannot reacquire the task port for process {tracked.pid}"
                )
            return False
        return self._adopt_port(tracked, port)

    def _adopt_port(self, tracked: _TrackedProcess, port: int) -> bool:
        valid = False
        try:
            token = self._api.audit_token(port)
            after = self._live_snapshot(tracked.pid)
            if after is None or not self._same_instance(after, tracked.snapshot):
                return False
            if token is None:
                if self._live_snapshot(tracked.pid) is None:
                    return False
                raise OSError(f"Cannot read the audit token for process {tracked.pid}")
            if self._api.token_pid(token) != tracked.pid:
                return False
            old_port = tracked.port
            tracked.port = port
            tracked.snapshot = after
            valid = True
            with contextlib.suppress(OSError):
                self._api.deallocate(old_port)
            return True
        finally:
            if not valid:
                self._api.deallocate(port)

    def _live_tracked(self) -> list[_TrackedProcess]:
        live: list[_TrackedProcess] = []
        for tracked in self._tracked.values():
            if self._ensure_port(tracked):
                live.append(tracked)
        return live

    def _retire(self, tracked: _TrackedProcess) -> None:
        with contextlib.suppress(OSError):
            self._api.deallocate(tracked.port)
        self._tracked.pop(tracked.pid, None)

    def _scan_children(self, *, freeze: bool) -> int:
        added = 0
        for parent in self._live_tracked():
            child_pids = self._api.list_children(parent.pid)
            if not self._ensure_port(parent):
                continue
            for child_pid in child_pids:
                existing = self._tracked.get(child_pid)
                if existing is not None:
                    if self._ensure_port(existing):
                        continue
                    self._retire(existing)
                child = self._identity(child_pid, expected_ppid=parent.pid)
                if child is None:
                    continue
                if not self._ensure_port(parent):
                    with contextlib.suppress(OSError):
                        self._api.deallocate(child.port)
                    continue
                self._tracked[child.pid] = child
                added += 1
                if freeze:
                    self._signal(child, signal.SIGSTOP)
        return added

    def scan_once(self) -> None:
        self._scan_children(freeze=False)

    def start_monitoring(self) -> None:
        if (
            self._monitor_task is not None
            or self._stopping
            or self._removed
            or self._worker_pid is None
        ):
            return
        try:
            loop = asyncio.get_running_loop()
        except RuntimeError:
            return
        self._monitor_task = loop.create_task(self._monitor())

    async def _monitor(self) -> None:
        while not self._stopping and not self._removed:
            try:
                self.scan_once()
            except Exception as error:  # noqa: BLE001 - recorded for cleanup
                self._monitor_error = error
                return
            await asyncio.sleep(_MONITOR_SECONDS)

    def _signal(self, tracked: _TrackedProcess, signal_number: int) -> bool:
        if not self._ensure_port(tracked):
            return False
        token = self._api.audit_token(tracked.port)
        if token is None:
            return False
        result = self._api.signal_token(token, signal_number)
        return result == 0

    def kill(self) -> None:
        if self._stopping:
            return
        self._stopping = True
        try:
            if self._worker_pid is not None:
                worker = self._tracked.get(self._worker_pid)
                if worker is not None:
                    self._signal(worker, signal.SIGSTOP)
            while True:
                live = self._live_tracked()
                if not live:
                    break
                for tracked in live:
                    self._signal(tracked, signal.SIGSTOP)
                if self._scan_children(freeze=True) == 0:
                    break
            for tracked in self._live_tracked():
                self._signal(tracked, signal.SIGKILL)
        except BaseException:
            self._stopping = False
            raise
        if self._monitor_error is not None:
            raise OSError(
                f"The command process tree monitor failed: {self._monitor_error}"
            )

    async def wait_empty(self, timeout_seconds: float) -> None:
        task = self._monitor_task
        if task is not None and not task.done():
            task.cancel()
            with contextlib.suppress(asyncio.CancelledError):
                await task
        deadline = time.monotonic() + timeout_seconds
        while True:
            remaining = sorted(tracked.pid for tracked in self._live_tracked())
            if not remaining:
                return
            if time.monotonic() >= deadline:
                raise OSError(
                    f"The command process tree still has processes: {remaining}"
                )
            await asyncio.sleep(_POLL_SECONDS)

    def remove(self) -> None:
        if self._removed:
            return
        remaining = sorted(tracked.pid for tracked in self._live_tracked())
        if remaining:
            raise OSError(
                f"Cannot remove the command process tree: processes still live: "
                f"{remaining}"
            )
        for tracked in self._tracked.values():
            self._api.deallocate(tracked.port)
        self._tracked.clear()
        self._worker_pid = None
        self._removed = True


def _probe_wait_for_child(api: _DarwinApi, pid: int) -> None:
    deadline = time.monotonic() + _PROBE_TIMEOUT_SECONDS
    while pid not in api.list_children(os.getpid()):
        if time.monotonic() >= deadline:
            raise OSError("proc_listchildpids did not list the probe helper")
        time.sleep(_POLL_SECONDS)


def _probe_signal_process(api: _DarwinApi, pid: int, port: int) -> None:
    token = api.audit_token(port)
    if token is None:
        raise OSError("cannot read the probe helper audit token")
    if api.token_pid(token) != pid:
        raise OSError("probe helper audit token names another process")
    if api.signal_token(token, signal.SIGSTOP) not in (0, errno.ESRCH):
        raise OSError("cannot stop the probe helper")
    token = api.audit_token(port)
    if token is None:
        raise OSError("probe helper port died before kill")
    if api.signal_token(token, signal.SIGKILL) not in (0, errno.ESRCH):
        raise OSError("cannot kill the probe helper")
    deadline = time.monotonic() + _PROBE_TIMEOUT_SECONDS
    while api.audit_token(port) is not None:
        if time.monotonic() >= deadline:
            raise OSError("probe helper did not exit")
        time.sleep(_POLL_SECONDS)


def _probe_process(api: _DarwinApi, pid: int) -> int:
    _probe_wait_for_child(api, pid)
    port = api.open_task_port(pid)
    if port is None:
        raise OSError("cannot open the probe helper task port")
    try:
        _probe_signal_process(api, pid, port)
    except BaseException:
        with contextlib.suppress(OSError):
            api.deallocate(port)
        raise
    return port


def _start_probe_helper() -> subprocess.Popen[bytes]:
    return subprocess.Popen(
        [sys.executable, "-c", "import time; time.sleep(30)"],
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
        start_new_session=True,
    )


def _cleanup_probe(
    api: _DarwinApi,
    helper: subprocess.Popen[bytes],
    port: int | None,
) -> None:
    if helper.poll() is None:
        with contextlib.suppress(OSError):
            helper.kill()
    with contextlib.suppress(subprocess.TimeoutExpired, OSError):
        helper.wait(timeout=_PROBE_TIMEOUT_SECONDS)
    if port is not None:
        with contextlib.suppress(OSError):
            api.deallocate(port)


def probe_darwin_command_cleanup() -> None:
    """Prove that Darwin can identify, freeze, kill, and wait for a process."""
    try:
        api = _load_api()
    except (AttributeError, OSError) as error:
        raise _unavailable(error) from error
    try:
        helper = _start_probe_helper()
    except (AttributeError, OSError, subprocess.SubprocessError) as error:
        raise _unavailable(error) from error
    try:
        port = _probe_process(api, helper.pid)
    except (AttributeError, OSError, subprocess.SubprocessError) as error:
        _cleanup_probe(api, helper, None)
        raise _unavailable(error) from error
    try:
        helper.wait(timeout=_PROBE_TIMEOUT_SECONDS)
    except (OSError, subprocess.SubprocessError) as error:
        _cleanup_probe(api, helper, port)
        raise _unavailable(error) from error
    _cleanup_probe(api, helper, port)
