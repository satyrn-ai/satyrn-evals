"""Serve the pinned Qwen model inside Nono for one qualification run."""

from __future__ import annotations

import json
import sys
from pathlib import Path

from nono_py import AccessMode, sandboxed_exec

from nono_support import base_capabilities, child_environment


def main() -> int:
    host_path, root_value, port_value = sys.argv[1:]
    host = json.loads(Path(host_path).read_text())
    root = Path(root_value)
    port = int(port_value)
    workspace = root / "workspace"
    scratch = root / "scratch"
    state = root / "state"
    caps = base_capabilities(workspace, scratch, state)
    caps.allow_file(host["model_path"], AccessMode.READ)
    caps.allow_path("/proc", AccessMode.READ_WRITE)
    caps.allow_file("/sys/devices/system/cpu/online", AccessMode.READ)
    if Path("/run/opengl-driver").is_dir():
        caps.allow_path("/run/opengl-driver", AccessMode.READ)
    for path in ("/dev/nvidia0", "/dev/nvidiactl", "/dev/nvidia-uvm", "/dev/nvidia-uvm-tools"):
        caps.allow_file(path, AccessMode.READ_WRITE)
    caps.allow_path("/dev/nvidia-caps", AccessMode.READ)
    caps.block_network()
    caps.allow_localhost_port(port)
    executable = host["inference_executable"]
    command = [
        executable,
        "--model",
        host["model_path"],
        "--host",
        "127.0.0.1",
        "--port",
        str(port),
        "-ngl",
        "all",
        "--ctx-size",
        "32768",
        "--seed",
        "1",
        "--alias",
        "qwen3.8-27b",
        "-lv",
        "4",
    ]
    environment = child_environment(scratch, state)
    environment["PATH"] = str(Path(executable).parent) + ":/usr/bin:/bin"
    environment["CUDA_VISIBLE_DEVICES"] = "0"
    result = sandboxed_exec(
        caps,
        command,
        cwd=str(workspace),
        timeout_secs=3660,
        env=list(environment.items()),
        enforcement_mode="seccomp",
    )
    (root / "server.stdout.log").write_bytes(result.stdout)
    (root / "server.stderr.log").write_bytes(result.stderr)
    (root / "server.exit_code").write_text(str(result.exit_code))
    return 0 if result.exit_code in (0, 124) else 1


if __name__ == "__main__":
    raise SystemExit(main())
