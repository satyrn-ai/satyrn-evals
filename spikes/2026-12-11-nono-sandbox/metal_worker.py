"""Serve the pinned Qwen model with Metal inside Nono for one qualification run."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path

from nono_py import AccessMode, sandboxed_exec

from nono_support import base_capabilities, child_environment

# Seatbelt denies the GPU by default. Metal needs the AGX user client.
IOKIT_GPU_RULES = (
    '(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))',
    '(allow iokit-open (iokit-user-client-class "IOGPUDeviceUserClient"))',
)


def metal_capabilities(workspace: Path, scratch: Path, state: Path, port: int):
    caps = base_capabilities(workspace, scratch, state)
    caps.block_network()
    caps.allow_localhost_port(port)
    for rule in IOKIT_GPU_RULES:
        caps.platform_rule(rule)
    return caps


def read_only_inputs(host: dict) -> list[str]:
    executable = Path(host["inference_executable"])
    paths = {str(executable.parent)}
    if probe := host.get("metal_probe_executable"):
        paths.add(str(probe))
    for path in host.get("extra_read_paths", []):
        paths.add(str(path))
    return sorted(paths)


def grant_reads(caps, host: dict) -> None:
    for path in read_only_inputs(host):
        if Path(path).is_dir():
            caps.allow_path(path, AccessMode.READ)
        else:
            caps.allow_file(path, AccessMode.READ)


def sandbox_environment(host: dict, scratch: Path, state: Path) -> dict[str, str]:
    environment = child_environment(scratch, state)
    environment["PATH"] = os.pathsep.join(
        (str(Path(host["inference_executable"]).parent), "/usr/bin", "/bin")
    )
    return environment


def run_probe(host: dict, root: Path, caps) -> str:
    probe = host.get("metal_probe_executable")
    if not probe:
        return "probe=error=no metal_probe_executable in profile\n"
    environment = sandbox_environment(host, root / "scratch", root / "state")
    result = sandboxed_exec(
        caps,
        [str(probe)],
        cwd=str(root / "workspace"),
        timeout_secs=300,
        env=list(environment.items()),
        enforcement_mode="auto",
    )
    text = result.stdout.decode(errors="replace") + result.stderr.decode(errors="replace")
    return f"probe=exit_code={result.exit_code}\n" + text


def main() -> int:
    host_path, root_value, port_value = sys.argv[1:]
    host = json.loads(Path(host_path).read_text())
    root = Path(root_value)
    port = int(port_value)
    workspace = root / "workspace"
    scratch = root / "scratch"
    state = root / "state"

    probe_caps = metal_capabilities(workspace, scratch, state, port)
    grant_reads(probe_caps, host)
    (root / "metal_probe.log").write_text(run_probe(host, root, probe_caps))

    caps = metal_capabilities(workspace, scratch, state, port)
    caps.allow_file(host["model_path"], AccessMode.READ)
    grant_reads(caps, host)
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
    result = sandboxed_exec(
        caps,
        command,
        cwd=str(workspace),
        timeout_secs=3660,
        env=list(sandbox_environment(host, scratch, state).items()),
        enforcement_mode="auto",
    )
    (root / "server.stdout.log").write_bytes(result.stdout)
    (root / "server.stderr.log").write_bytes(result.stderr)
    (root / "server.exit_code").write_text(str(result.exit_code))
    return 0 if result.exit_code in (0, 124) else 1


if __name__ == "__main__":
    raise SystemExit(main())
