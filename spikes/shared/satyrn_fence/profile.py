"""Build Fence profiles and qualify the pinned executable on one host."""

from __future__ import annotations

import hashlib
import json
import os
import platform
import re
import subprocess
import tempfile
from pathlib import Path

from satyrn_fence.contract import HostProfile
from satyrn_sandbox.profile import (
    PreflightResult,
    ProfileRequest,
    require_toolchains,
    write_profile,
)


_BASE_READ_PATHS: list[str] = [
    path
    for path in ("/bin", "/usr", "/lib", "/lib64", "/etc")
    if Path(path).is_dir()
]


def _paths(values: tuple[Path, ...]) -> list[str]:
    return [str(value) for value in values]


def build_profile(request: ProfileRequest, host: HostProfile) -> dict:
    """Build one least-privilege phase profile without engine-specific rules."""
    if request.phase not in ("agent", "verifier", "inference"):
        raise ValueError(f"Unsupported phase: {request.phase}")
    if request.hardware and request.phase != "inference":
        raise ValueError("Hardware grants are restricted to inference")
    if request.phase == "agent" and (
        request.pi_state is None or request.inference_port is None
    ):
        raise ValueError("The agent requires Pi state and an inference port")
    if request.phase == "inference" and request.inference_port is None:
        raise ValueError("Inference requires an inference port")
    if request.phase == "verifier" and request.verifier_root is None:
        raise ValueError("The verifier requires a verifier root")

    if request.phase == "agent":
        toolchain_names = require_toolchains(
            request, ("pi", "python", "shell"), host.toolchain_paths
        )
        allow_write = [
            str(request.workspace),
            str(request.scratch_root),
            str(request.pi_state),
        ]
        allow_read = [
            path
            for name in toolchain_names
            for path in _paths(host.toolchain_paths[name])
        ] + _BASE_READ_PATHS
        deny_read = [str(request.verifier_root)] if request.verifier_root else []
        deny_write = [str(request.verifier_root)] if request.verifier_root else []
    elif request.phase == "inference":
        toolchain_names = require_toolchains(
            request, ("llama.cpp",), host.toolchain_paths
        )
        allow_write = [
            str(request.scratch_root),
            str(request.trial_root / "inference.stdout.log"),
            str(request.trial_root / "inference.stderr.log"),
        ]
        allow_read = [
            path
            for name in toolchain_names
            for path in _paths(host.toolchain_paths[name])
        ] + [str(host.model_path)]
        deny_read = [str(request.verifier_root)] if request.verifier_root else []
        deny_write = [str(request.workspace)]
    else:
        toolchain_names = require_toolchains(
            request, ("python",), host.toolchain_paths
        )
        allow_write = [
            str(request.verifier_root / "logs"),
            str(request.verifier_root / "results"),
            str(request.verifier_root / "tmp"),
            # Late mounts expose these /tmp paths; denyWrite makes them read-only.
            str(request.verifier_root / "grader_tests"),
            str(request.verifier_root / "verifier-workspace"),
        ]
        allow_read = [
            path
            for name in toolchain_names
            for path in _paths(host.toolchain_paths[name])
        ] + [str(request.verifier_root)]
        deny_read = []
        deny_write = [
            str(request.workspace),
            str(request.verifier_root / "grader_tests"),
            str(request.verifier_root / "verifier-workspace"),
        ]

    allow_execute = [
        path
        for name in toolchain_names
        for path in _paths(host.toolchain_paths[name])
    ]
    devices = []
    if request.phase == "inference" and request.hardware and platform.system() == "Linux":
        allow_read.append("/sys")
        devices = [
            "/dev/nvidia0",
            "/dev/nvidiactl",
            "/dev/nvidia-uvm",
            "/dev/nvidia-uvm-tools",
            "/dev/nvidia-caps",
        ]
    local_binding = request.phase in ("agent", "inference")
    local_outbound = request.phase == "agent"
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
            "allowedDomains": ["127.0.0.1", "localhost"] if local_outbound else [],
            "deniedDomains": [],
            "defaultAction": "deny",
            "allowUnixSockets": [],
            "allowAllUnixSockets": False,
            "allowLocalBinding": local_binding,
            "allowLocalOutbound": local_outbound,
            "allowLocalOutboundPorts": (
                [request.inference_port] if local_outbound else []
            ),
        },
        "devices": {"mode": "minimal", "allow": devices},
        "command": {
            # Coreutils ships one binary with many aliases, and Fence denies that
            # binary because the same file implements `chroot`. Accept the
            # missing deny so the agent keeps cat, ls, head, and the rest.
            "acceptSharedBinaryCannotRuntimeDeny": ["chroot"],
        },
    }


def _invoke(host: HostProfile, arguments: list[str]) -> subprocess.CompletedProcess[str]:
    provider = host.provider_config("fence")
    if not provider.executable.is_absolute():
        raise ValueError("fence executable must be absolute")
    env = os.environ.copy()
    env["PATH"] = str(provider.executable.parent) + os.pathsep + env.get("PATH", "")
    result = subprocess.run(
        [str(provider.executable), *arguments],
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
    patch_revision = ""
    for patch in source.get("patches", []):
        patch_path = source_path.parent / patch["path"]
        actual_digest = hashlib.sha256(patch_path.read_bytes()).hexdigest()
        if actual_digest != patch["sha256"]:
            raise RuntimeError(f"Fence patch digest mismatch: {patch_path}")
        patch_revision += f"+patch.{actual_digest[:12]}"
    expected_revision = f"{expected_version}+{expected_commit}{patch_revision}"
    provider = host.provider_config("fence")
    if provider.package_revision != expected_revision:
        raise RuntimeError(
            f"Fence package revision mismatch: {provider.package_revision}"
        )
    version_output = _invoke(host, ["--version"]).stdout
    version_match = re.search(r"Version:\s*(\S+)", version_output)
    commit_match = re.search(r"Commit:\s*(\S+)", version_output)
    build_match = re.search(r"Built:\s*(\S+)", version_output)
    actual_version = version_match.group(1) if version_match else "unknown"
    actual_commit = commit_match.group(1) if commit_match else "unknown"
    actual_build = build_match.group(1) if build_match else "unknown"
    expected_build = f"source-pinned{patch_revision}"
    if actual_build != expected_build:
        raise RuntimeError(
            f"Fence build marker mismatch: expected {expected_build}, got {actual_build}"
        )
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
        version=actual_version,
        package_revision=provider.package_revision,
        capabilities=capabilities,
    )
