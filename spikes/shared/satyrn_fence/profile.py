"""Build Fence profiles and qualify the pinned executable on one host."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from satyrn_fence.contract import HostProfile


@dataclass(frozen=True)
class ProfileRequest:
    phase: Literal["agent", "verifier"]
    trial_root: Path
    workspace: Path
    verifier_root: Path | None
    scratch_root: Path
    pi_state: Path | None
    inference_port: int | None
    hardware: bool


@dataclass(frozen=True)
class PreflightResult:
    fence_version: str
    package_revision: str
    capabilities: tuple[str, ...]


def _paths(values: tuple[Path, ...]) -> list[str]:
    return [str(value) for value in values]


def build_profile(request: ProfileRequest, host: HostProfile) -> dict:
    """Build one least-privilege profile without engine-specific rules."""
    if request.phase not in ("agent", "verifier"):
        raise ValueError(f"Unsupported phase: {request.phase}")
    if request.phase == "agent" and (
        request.pi_state is None or request.inference_port is None
    ):
        raise ValueError("The agent requires Pi state and an inference port")
    if request.phase == "verifier" and request.verifier_root is None:
        raise ValueError("The verifier requires a verifier root")

    if request.phase == "agent":
        toolchain_names = ("pi", "python", "llama.cpp")
        allow_write = [
            str(request.workspace),
            str(request.scratch_root),
            str(request.pi_state),
        ]
        allow_read = [
            path
            for name in toolchain_names
            for path in _paths(host.toolchain_paths[name])
        ]
        if request.hardware:
            allow_read.append(str(host.model_path))
        deny_read = [str(request.verifier_root)] if request.verifier_root else []
        deny_write = [str(request.verifier_root)] if request.verifier_root else []
    else:
        allow_write = [
            str(request.verifier_root / "logs"),
            str(request.verifier_root / "results"),
            str(request.verifier_root / "tmp"),
        ]
        allow_read = _paths(host.toolchain_paths["python"]) + [
            str(request.verifier_root)
        ]
        deny_read = []
        deny_write = [str(request.workspace)]

    allow_execute = [
        path
        for name in (("pi", "python", "llama.cpp") if request.phase == "agent" else ("python",))
        for path in _paths(host.toolchain_paths[name])
    ]
    devices = []
    if request.phase == "agent" and request.hardware and platform.system() == "Linux":
        devices = [
            "/dev/nvidia0",
            "/dev/nvidiactl",
            "/dev/nvidia-uvm",
            "/dev/nvidia-uvm-tools",
            "/dev/nvidia-caps",
        ]
    is_agent = request.phase == "agent"
    return {
        "filesystem": {
            "defaultDenyRead": True,
            "strictDenyRead": True,
            "allowRead": allow_read,
            "allowExecute": allow_execute,
            "allowWrite": allow_write,
            "denyRead": deny_read,
            "denyWrite": deny_write,
            "allowGitConfig": False,
        },
        "network": {
            "allowedDomains": [],
            "deniedDomains": [],
            "defaultAction": "deny",
            "allowUnixSockets": [],
            "allowAllUnixSockets": False,
            "allowLocalBinding": is_agent,
            "allowLocalOutbound": is_agent,
            "allowLocalOutboundPorts": (
                [request.inference_port] if is_agent else []
            ),
        },
        "devices": {"mode": "minimal", "allow": devices},
    }


def write_profile(profile: dict, destination: Path) -> str:
    """Write canonical profile JSON and return its content digest."""
    content = (json.dumps(profile, indent=2, sort_keys=True) + "\n").encode()
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_bytes(content)
    return hashlib.sha256(content).hexdigest()


def _invoke(host: HostProfile, arguments: list[str]) -> subprocess.CompletedProcess[str]:
    if not host.fence_executable.is_absolute():
        raise ValueError("fence_executable must be absolute")
    env = os.environ.copy()
    env["PATH"] = str(host.fence_executable.parent) + os.pathsep + env.get("PATH", "")
    result = subprocess.run(
        [str(host.fence_executable), *arguments],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        env=env,
        check=False,
    )
    if result.returncode != 0:
        raise RuntimeError(
            f"Fence preflight exit {result.returncode}: {result.stderr.strip()}"
        )
    return result


def preflight(host: HostProfile) -> PreflightResult:
    """Reject package drift and missing platform capabilities before a trial."""
    source_path = Path(__file__).resolve().parents[1] / "SOURCE.json"
    source = json.loads(source_path.read_text())["fence"]
    expected_version = source["version"]
    expected_commit = source["source_commit"]
    expected_revision = f"{expected_version}+{expected_commit}"
    if host.fence_package_revision != expected_revision:
        raise RuntimeError(
            f"Fence package revision mismatch: {host.fence_package_revision}"
        )
    version_output = _invoke(host, ["--version"]).stdout
    version_match = re.search(r"Version:\s*(\S+)", version_output)
    commit_match = re.search(r"Commit:\s*(\S+)", version_output)
    actual_version = version_match.group(1) if version_match else "unknown"
    actual_commit = commit_match.group(1) if commit_match else "unknown"
    if actual_version != expected_version:
        raise RuntimeError(
            f"Fence version mismatch: expected {expected_version}, got {actual_version}"
        )
    if actual_commit != expected_commit:
        raise RuntimeError(
            f"Fence commit mismatch: expected {expected_commit}, got {actual_commit}"
        )

    system = platform.system()
    if system == "Linux":
        output = _invoke(host, ["--linux-features"]).stdout
        required = ("Bubblewrap", "Socat", "Network namespace", "Landlock")
        available = tuple(
            name
            for name in required
            if re.search(rf"^\s*{re.escape(name)}\s+.*\sok(?:\s|$)", output, re.MULTILINE)
        )
        missing = [name for name in required if name not in available]
        if missing:
            raise RuntimeError(
                "Fence Linux capabilities unavailable: " + ", ".join(missing)
            )
        capabilities = available
    elif system == "Darwin":
        with tempfile.TemporaryDirectory(prefix="satyrn-fence-preflight-") as temporary:
            profile = Path(temporary) / "profile.json"
            profile.write_text(json.dumps({
                "filesystem": {"defaultDenyRead": True, "allowWrite": []},
                "network": {
                    "allowedDomains": [],
                    "defaultAction": "deny",
                    "allowLocalOutbound": True,
                },
            }))
            _invoke(host, ["--settings", str(profile), "--", "/usr/bin/true"])
        capabilities = ("seatbelt", "loopback-only")
    else:
        raise RuntimeError(f"Unsupported Fence platform: {system}")
    return PreflightResult(
        fence_version=actual_version,
        package_revision=host.fence_package_revision,
        capabilities=capabilities,
    )
