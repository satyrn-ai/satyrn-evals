"""Test helpers for real Nono SDK qualification."""

from __future__ import annotations

import os
import subprocess
import sys
import time
from pathlib import Path

from nono_py import AccessMode, CapabilitySet, sandboxed_exec


def base_capabilities(*writable_paths: Path) -> CapabilitySet:
    caps = CapabilitySet()
    for path in writable_paths:
        caps.allow_path(str(path), AccessMode.READ_WRITE)
    read_paths = {
        Path(sys.base_prefix),
        Path(sys.prefix),
        Path(sys.executable).resolve().parent.parent,
        Path("/usr"),
        Path("/lib"),
        Path("/lib64"),
        Path("/etc"),
        Path("/nix/store"),
        Path("/System/Library"),
        Path("/Library/Frameworks"),
    }
    for path in read_paths:
        if path.is_dir():
            caps.allow_path(str(path), AccessMode.READ)
    caps.allow_file("/dev/null", AccessMode.READ_WRITE)
    caps.allow_file("/dev/urandom", AccessMode.READ)
    return caps


def child_environment(scratch: Path, state: Path) -> dict[str, str]:
    environment = {
        "PATH": os.pathsep.join((str(Path(sys.executable).parent), "/usr/bin", "/bin")),
        "HOME": str(state),
        "TMPDIR": str(scratch),
        "PYTHONDONTWRITEBYTECODE": "1",
    }
    for name in ("NIX_LD", "NIX_LD_LIBRARY_PATH"):
        if value := os.environ.get(name):
            environment[name] = value
    return environment


# macOS: exec inside the sandbox fails with EPERM when the interpreter path
# crosses a symbolic link whose directory is not granted. Resolve the path
# before the sandboxed child starts.
INTERPRETER = os.path.realpath(sys.executable)


def execute_python(
    caps: CapabilitySet,
    code: str,
    *arguments: str,
    cwd: Path,
    env: dict[str, str],
    timeout: int = 10,
):
    return sandboxed_exec(
        caps,
        [INTERPRETER, "-c", code, *arguments],
        cwd=str(cwd),
        timeout_secs=timeout,
        env=list(env.items()),
        enforcement_mode="seccomp" if sys.platform.startswith("linux") else "auto",
    )


def process_running(pid: int) -> bool:
    if sys.platform.startswith("linux"):
        try:
            stat = Path(f"/proc/{pid}/stat").read_text()
        except FileNotFoundError:
            return False
        return stat.rsplit(")", 1)[1].strip().split()[0] != "Z"
    result = subprocess.run(
        ["ps", "-p", str(pid), "-o", "stat="],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.DEVNULL,
        check=False,
    )
    state = result.stdout.strip()
    return bool(state) and not state.startswith("Z")


def wait_for_process_exit(pid: int, timeout: float = 3.0) -> bool:
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if not process_running(pid):
            return True
        time.sleep(0.05)
    return not process_running(pid)


def descendant_process_groups(root_pid: int) -> set[int]:
    parent_by_pid = {}
    group_by_pid = {}
    if sys.platform.startswith("linux"):
        for entry in Path("/proc").iterdir():
            if not entry.name.isdigit():
                continue
            try:
                status = (entry / "status").read_text()
                stat = (entry / "stat").read_text()
                parent = int(next(line for line in status.splitlines() if line.startswith("PPid:")).split()[1])
                group = int(stat.rsplit(")", 1)[1].strip().split()[2])
            except (OSError, StopIteration, ValueError):
                continue
            pid = int(entry.name)
            parent_by_pid[pid] = parent
            group_by_pid[pid] = group
    else:
        output = subprocess.check_output(["ps", "-ax", "-o", "pid=,ppid=,pgid="], text=True)
        for line in output.splitlines():
            pid, parent, group = (int(value) for value in line.split())
            parent_by_pid[pid] = parent
            group_by_pid[pid] = group
    descendants = {root_pid}
    while True:
        children = {pid for pid, parent in parent_by_pid.items() if parent in descendants and pid not in descendants}
        if not children:
            break
        descendants.update(children)
    return {group_by_pid[pid] for pid in descendants if pid in group_by_pid}


def signal_process_groups(groups: set[int], signal_number: int) -> None:
    for group in sorted(groups, reverse=True):
        try:
            os.killpg(group, signal_number)
        except ProcessLookupError:
            pass
