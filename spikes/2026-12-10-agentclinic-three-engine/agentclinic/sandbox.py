"""Execute agent and grader commands under matching Docker limits."""

from __future__ import annotations

import os
import signal
import subprocess
import uuid
from pathlib import Path

IMAGE = os.environ.get("SATYRN_AGENTCLINIC_IMAGE", "satyrn-agentclinic-spike:latest")


def docker_command(
    workspace: Path,
    command: list[str],
    *,
    network: bool,
    writable_workspace: bool,
    extra: list[str] | None = None,
) -> list[str]:
    mount = "rw" if writable_workspace else "ro"
    return [
        "docker", "run", "--name", f"satyrn-agentclinic-{uuid.uuid4().hex}",
        "--rm", "--init", "--network", "bridge" if network else "none",
        "--cpus", "2", "--memory", "4g", "--pids-limit", "256",
        "--cap-drop", "ALL", "--security-opt", "no-new-privileges", "--read-only",
        "--tmpfs", "/tmp:rw,nosuid,nodev",
        "--user", f"{os.getuid()}:{os.getgid()}",
        "--volume", f"{workspace}:/app:{mount}", "--workdir", "/app",
        "--env", "HOME=/tmp/pi-home", "--env", "PYTHONDONTWRITEBYTECODE=1",
        "--env", "UV_PROJECT_ENVIRONMENT=/opt/venv", "--env", "UV_CACHE_DIR=/tmp/uv-cache",
        *(extra or []), IMAGE, *command,
    ]


def agent_command(workspace: Path, instruction: str, model: str) -> list[str]:
    return docker_command(
        workspace,
        [
            "pi", "--print", "--mode", "json", "--no-session",
            "--model", model, "--no-extensions", "--no-skills",
            "--no-prompt-templates", "--no-themes", "--no-context-files",
            "--no-approve", "--no-mcp", "--tools", "read,bash,edit,write",
            "--thinking", "off", instruction,
        ],
        network=True,
        writable_workspace=True,
        extra=["--env", "OPENROUTER_API_KEY", "--env", "NO_COLOR=1"],
    )


def run_command(command: list[str], stdout_path: Path, stderr_path: Path, timeout: int) -> int:
    container_name = None
    if "--name" in command:
        container_name = command[command.index("--name") + 1]
    with stdout_path.open("wb") as stdout, stderr_path.open("wb") as stderr:
        try:
            process = subprocess.Popen(
                command, stdout=stdout, stderr=stderr, start_new_session=True
            )
        except FileNotFoundError:
            return 127
        try:
            return process.wait(timeout=timeout)
        except subprocess.TimeoutExpired:
            os.killpg(process.pid, signal.SIGKILL)
            process.wait()
            if container_name:
                subprocess.run(
                    ["docker", "rm", "--force", container_name],
                    stdout=subprocess.DEVNULL,
                    stderr=subprocess.DEVNULL,
                    check=False,
                )
            return 124
