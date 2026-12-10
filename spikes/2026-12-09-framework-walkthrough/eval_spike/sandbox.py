"""Run agent and grader commands in the same Docker image."""

from __future__ import annotations

import os
import subprocess
from pathlib import Path

IMAGE = os.environ.get("SATYRN_SPIKE_IMAGE", "satyrn-eval-spike:latest")


def docker_command(
    workspace: Path,
    command: list[str],
    *,
    network: bool,
    writable_workspace: bool,
    include_openrouter: bool = False,
) -> list[str]:
    mount = "rw" if writable_workspace else "ro"
    return [
        "docker",
        "run",
        "--rm",
        "--init",
        "--network",
        "bridge" if network else "none",
        "--cpus",
        "2",
        "--memory",
        "4g",
        "--pids-limit",
        "256",
        "--cap-drop",
        "ALL",
        "--security-opt",
        "no-new-privileges",
        "--read-only",
        "--tmpfs",
        "/tmp:rw,nosuid,nodev",
        "--user",
        f"{os.getuid()}:{os.getgid()}",
        "--volume",
        f"{workspace}:/app:{mount}",
        "--workdir",
        "/app",
        "--env",
        "HOME=/tmp/pi-home",
        "--env",
        "PI_CODING_AGENT_DIR=/tmp/pi-home",
        "--env",
        "NO_COLOR=1",
        *(["--env", "OPENROUTER_API_KEY"] if include_openrouter else []),
        IMAGE,
        *command,
    ]


def run_command(
    command: list[str],
    *,
    stdout_path: Path,
    stderr_path: Path,
    timeout: int,
) -> int:
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        try:
            completed = subprocess.run(
                command,
                stdout=stdout,
                stderr=stderr,
                timeout=timeout,
                check=False,
            )
            return completed.returncode
        except FileNotFoundError:
            return 127
        except subprocess.TimeoutExpired:
            return 124
