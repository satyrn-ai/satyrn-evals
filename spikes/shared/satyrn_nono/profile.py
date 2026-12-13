"""Build trusted Nono declarations and convert them to SDK capabilities."""

from __future__ import annotations

import json
import platform
import sys
from importlib import metadata
from pathlib import Path

from nono_py import AccessMode, CapabilitySet, ProxyHandle

from satyrn_sandbox.contract import (
    HostProfile,
    NonoProviderConfig,
    ProviderConfigError,
)
from satyrn_sandbox.profile import PreflightResult, ProfileRequest, require_toolchains

_ACCESS = {
    "read": AccessMode.READ,
    "write": AccessMode.WRITE,
    "read_write": AccessMode.READ_WRITE,
}
_NVIDIA_FILES = (
    "/dev/nvidia0",
    "/dev/nvidiactl",
    "/dev/nvidia-uvm",
    "/dev/nvidia-uvm-tools",
)
_METAL_DIRECTORIES = (
    "/System/Library/Frameworks/Metal.framework",
    "/System/Library/PrivateFrameworks/MetalTools.framework",
)
# Equivalent to the Nono `--allow-gpu` flag. Metal compute needs the AGX
# device user client. Nono adds no other IOKit class on Apple Silicon.
_METAL_PLATFORM_RULES = (
    '(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))',
)


def _grant(path: Path | str, access: str, kind: str = "directory") -> dict:
    return {"path": str(path), "kind": kind, "access": access}


def _path_exists(path: str) -> bool:
    return Path(path).exists()


def _toolchain_grants(host: HostProfile, names: tuple[str, ...]) -> list[dict]:
    return [
        _grant(path, "read", "file" if path.is_file() else "directory")
        for name in names
        for path in host.toolchain_paths[name]
    ]


def _system() -> str:
    system = platform.system()
    if system not in ("Linux", "Darwin"):
        raise RuntimeError(f"Unsupported Nono platform: {system}")
    return system


def _base_grants() -> list[dict]:
    paths = {
        Path(sys.base_prefix),
        Path(sys.prefix),
        Path(sys.executable).resolve().parent.parent,
        Path("/usr"),
        Path("/lib"),
        Path("/lib64"),
        Path("/etc"),
        Path("/nix/store"),
        # The Bun runtime that carries the agent reads these before it runs
        # any user code; without them it aborts within a millisecond.
        Path("/dev"),
        Path("/proc"),
        Path("/sys"),
        Path("/run"),
        Path("/System/Library"),
        Path("/Library/Frameworks"),
    }
    grants = [
        _grant(path, "read") for path in sorted(paths) if path.is_dir()
    ]
    grants.extend((
        _grant("/dev/null", "read_write", "file"),
        _grant("/dev/urandom", "read", "file"),
    ))
    return grants


def _linux_hardware_grants() -> list[dict]:
    grants = [
        _grant("/proc", "read_write"),
        _grant("/sys/devices/system/cpu/online", "read", "file"),
        *(_grant(path, "read_write", "file") for path in _NVIDIA_FILES),
        _grant("/dev/nvidia-caps", "read"),
    ]
    if _path_exists("/run/opengl-driver"):
        grants.append(_grant("/run/opengl-driver", "read"))
    return grants


def _sandbox_path(host: HostProfile) -> str:
    """Return the search path the sandbox must use.

    Nono replaces the environment it is given, so every toolchain a phase
    grants must also appear here, or a command such as `uv` is not found.
    """
    parents = sorted(
        {
            str(path.parent)
            for paths in host.toolchain_paths.values()
            for path in paths
            if path.is_file()
        }
    )
    return ":".join([*parents, "/run/current-system/sw/bin", "/usr/bin", "/bin"])


def build_profile(request: ProfileRequest, host: HostProfile) -> dict:
    """Build one declaration with no engine-specific permissions."""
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
    system = _system()

    environment = {}
    if request.phase == "agent":
        filesystem = [
            *_base_grants(),
            _grant(request.workspace, "read_write"),
            _grant(request.scratch_root, "read_write"),
            _grant(request.pi_state, "read_write"),
            *_toolchain_grants(
                host,
                require_toolchains(
                    request, ("pi", "python", "shell"), host.toolchain_paths
                ),
            ),
        ]
        network = {
            "mode": "proxy_only",
            "allowed_hosts": ["127.0.0.1", "localhost"],
        }
        environment = {"NO_PROXY": "", "no_proxy": "", "PATH": _sandbox_path(host)}
    elif request.phase == "verifier":
        filesystem = [
            *_base_grants(),
            _grant(request.scratch_root, "read_write"),
            _grant(request.verifier_root, "read"),
            # The verifier reads the code under test from the workspace, so
            # it must be readable even though the tests live elsewhere.
            _grant(request.workspace, "read"),
            *(
                _grant(request.verifier_root / name, "read_write")
                for name in ("logs", "results", "tmp")
            ),
            *_toolchain_grants(
                host,
                require_toolchains(request, ("python",), host.toolchain_paths),
            ),
        ]
        network = {"mode": "block_network"}
    else:
        filesystem = [
            *_base_grants(),
            _grant(request.scratch_root, "read_write"),
            _grant(request.trial_root / "inference.stdout.log", "write", "file"),
            _grant(request.trial_root / "inference.stderr.log", "write", "file"),
            _grant(host.model_path, "read", "file"),
            *_toolchain_grants(
                host,
                require_toolchains(
                    request, ("llama.cpp", "python"), host.toolchain_paths
                ),
            ),
        ]
        if request.hardware:
            if system == "Linux":
                filesystem.extend(_linux_hardware_grants())
            else:
                filesystem.extend(
                    _grant(path, "read") for path in _METAL_DIRECTORIES
                )
        network = {
            "mode": "block_network",
            "loopback_ports": [request.inference_port],
        }

    profile = {
        "schema_version": 1,
        "phase": request.phase,
        "scratch_root": str(request.scratch_root),
        "enforcement_mode": "seccomp" if system == "Linux" else "auto",
        "filesystem": filesystem,
        "network": network,
    }
    if request.phase == "inference" and request.hardware and system == "Darwin":
        profile["platform_rules"] = list(_METAL_PLATFORM_RULES)
    if environment:
        profile["environment"] = environment
    return profile


def preflight(host: HostProfile) -> PreflightResult:
    """Check the installed SDK revision and platform without starting a child."""
    system = _system()
    provider = host.provider_config("nono")
    if not isinstance(provider, NonoProviderConfig):
        raise ProviderConfigError("The nono section has an invalid configuration")
    source = json.loads(
        (Path(__file__).resolve().parents[1] / "SOURCE.json").read_text()
    )
    expected = source["nono-py"]["version"]
    if provider.package_revision != expected:
        raise RuntimeError(
            f"Nono declared revision mismatch: {provider.package_revision}"
        )
    installed = metadata.version("nono-py")
    if installed != provider.package_revision:
        raise RuntimeError(
            "Nono installed revision mismatch: "
            f"expected {provider.package_revision}, got {installed}"
        )
    return PreflightResult(
        version=installed,
        package_revision=provider.package_revision,
        capabilities=(system.lower(), "python-sdk"),
    )


def capabilities_from_profile(
    path: Path, proxy: ProxyHandle | None = None
) -> CapabilitySet:
    """Convert a trusted declaration into the pinned SDK capability value."""
    profile = json.loads(path.read_text())
    if profile.get("schema_version") != 1:
        raise ValueError("Nono declaration schema_version must be 1")
    capabilities = CapabilitySet()
    for grant in profile["filesystem"]:
        method = (
            capabilities.allow_file
            if grant["kind"] == "file"
            else capabilities.allow_path
        )
        method(grant["path"], _ACCESS[grant["access"]])
    network = profile["network"]
    if network["mode"] == "proxy_only":
        if proxy is None:
            raise ValueError("A proxy is required for an agent declaration")
        capabilities.proxy_only(proxy)
    elif network["mode"] == "block_network":
        capabilities.block_network()
        for port in network.get("loopback_ports", []):
            capabilities.allow_localhost_port(port)
    else:
        raise ValueError(f"Unsupported Nono network mode: {network['mode']}")
    for rule in profile.get("platform_rules", []):
        capabilities.platform_rule(rule)
    return capabilities
