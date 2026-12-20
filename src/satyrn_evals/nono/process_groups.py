"""Stop processes in the host-owned worker session."""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path

_SESSION_KILL_TIMEOUT_SECONDS: float = 2.0
_SESSION_POLL_SECONDS: float = 0.01


def _proc_state_and_session(pid: int) -> tuple[str, int] | None:
    """Return the state and session id of one process, from procfs."""
    try:
        text = Path(f"/proc/{pid}/stat").read_text()
    except OSError:
        return None
    try:
        fields = text.rsplit(")", 1)[1].split()
        return fields[0], int(fields[3])
    except IndexError, ValueError:
        return None


def session_process_ids(session_id: int) -> set[int]:
    """Return the live process ids in one host-owned session."""
    if not Path("/proc").is_dir():
        raise OSError("Process cleanup requires /proc on this host")
    pids: set[int] = set()
    for entry in Path("/proc").iterdir():
        if not entry.name.isdigit():
            continue
        pid = int(entry.name)
        state = _proc_state_and_session(pid)
        if state is not None and state[1] == session_id and state[0] != "Z":
            pids.add(pid)
    return pids


def kill_session_processes(
    session_id: int, *, exclude_pids: frozenset[int] = frozenset()
) -> None:
    """Kill every live process in one session except the named exclusions."""
    if session_id <= 0:
        raise ValueError(f"Invalid session: {session_id}")
    if session_id in {os.getsid(0), os.getpgrp()}:
        raise ValueError("Refusing to kill the runner's own session")
    errors: list[str] = []
    deadline = time.monotonic() + _SESSION_KILL_TIMEOUT_SECONDS
    while True:
        pids = session_process_ids(session_id) - exclude_pids
        if not pids:
            break
        for pid in sorted(pids, reverse=True):
            try:
                os.kill(pid, signal.SIGKILL)
            except ProcessLookupError:
                pass
            except OSError as error:
                errors.append(f"process {pid}: {error}")
        if errors:
            break
        if time.monotonic() >= deadline:
            remaining = session_process_ids(session_id) - exclude_pids
            if remaining:
                errors.append(
                    f"session {session_id} still has processes: {sorted(remaining)}"
                )
            break
        time.sleep(_SESSION_POLL_SECONDS)
    if errors:
        raise OSError("; ".join(errors))


def kill_process_groups(groups: set[int]) -> None:
    """Kill each host-owned group and report cleanup failures together."""
    errors: list[str] = []
    current_group = os.getpgid(os.getpid())
    for group in sorted(groups, reverse=True):
        if group == current_group:
            raise ValueError("Refusing to kill the runner's own process group")
        try:
            os.killpg(group, signal.SIGKILL)
        except ProcessLookupError:
            pass
        except OSError as error:
            errors.append(f"process group {group}: {error}")
    if errors:
        raise OSError("; ".join(errors))
