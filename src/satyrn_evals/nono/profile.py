"""Build trusted Nono declarations and convert them to SDK capabilities."""

from __future__ import annotations

import os
import platform
import sys
from importlib import metadata
from pathlib import Path

from nono_py import AccessMode, CapabilitySet, ProxyHandle

from satyrn_evals.nono.cgroup import probe_command_cgroup
from satyrn_evals.nono.lifecycle import probe_darwin_lifecycle
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.contract import (
    HostProfile,
    require_object,
    require_string,
)
from satyrn_evals.sandbox.pinned import pinned_block, pinned_string
from satyrn_evals.sandbox.profile import (
    AGENT_BIN_DIRECTORY,
    PreflightResult,
    ProfileRequest,
    agent_toolchains,
    require_toolchains,
)
from satyrn_evals.sandbox.toolchain import toolchain_path

_ACCESS: dict[str, AccessMode] = {
    "read": AccessMode.READ,
    "write": AccessMode.WRITE,
    "read_write": AccessMode.READ_WRITE,
}
_PROC_RUNTIME_GRANTS: tuple[tuple[str, str], ...] = (
    ("/proc/self", "directory"),
    ("/proc/cpuinfo", "file"),
    ("/proc/filesystems", "file"),
    ("/proc/loadavg", "file"),
    ("/proc/meminfo", "file"),
    ("/proc/stat", "file"),
    ("/proc/version", "file"),
)
"""The Linux proc entries that the Bun and Python runtimes need.

Nono's system_read_linux policy lists the same runtime entries. Granting the
whole /proc directory would let same-UID processes read each other's
environment through /proc/<pid>/environ.
"""
_NVIDIA_CONTROL_FILES: tuple[str, ...] = (
    "/dev/nvidiactl",
    "/dev/nvidia-uvm",
    "/dev/nvidia-uvm-tools",
)
_METAL_DIRECTORIES: tuple[str, ...] = (
    "/System/Library/Frameworks/Metal.framework",
    "/System/Library/PrivateFrameworks/MetalTools.framework",
)
_SYSTEM_TMP_DIRECTORIES: tuple[str, ...] = ("/private/tmp", f"{os.sep}tmp")
# Equivalent to the Nono `--allow-gpu` flag. Metal compute needs the AGX
# device user client. Nono adds no other IOKit class on Apple Silicon.
_METAL_PLATFORM_RULES: tuple[str, ...] = (
    '(allow iokit-open (iokit-user-client-class "AGXDeviceUserClient"))',
)


def _grant(
    path: Path | str, access: str, kind: str = "directory"
) -> dict[str, JsonValue]:
    return {"path": str(path), "kind": kind, "access": access}


def _path_exists(path: str) -> bool:
    return Path(path).exists()


def _toolchain_grants(host: HostProfile, names: tuple[str, ...]) -> list[JsonValue]:
    grants: list[JsonValue] = []
    for name in names:
        for path in host.toolchain_paths[name]:
            grants.append(
                _grant(path, "read", "file" if path.is_file() else "directory")
            )
    return grants


def _system() -> str:
    system = platform.system()
    if system not in ("Linux", "Darwin"):
        raise RuntimeError(f"Unsupported Nono platform: {system}")
    return system


def _base_grants(*, proc_self_write: bool = False) -> list[dict[str, JsonValue]]:
    paths = {
        Path(sys.base_prefix),
        Path(sys.prefix),
        Path(sys.executable).resolve().parent.parent,
        # The agent shell runs /bin/sh. macOS resolves it through /private/var/select.
        Path("/bin"),
        Path("/usr"),
        Path("/lib"),
        Path("/lib64"),
        Path("/etc"),
        Path("/nix/store"),
        # The Bun runtime that carries the agent reads these before it runs
        # any user code; without them it aborts within a millisecond.
        Path("/dev"),
        Path("/sys"),
        Path("/run"),
        Path("/System/Library"),
        Path("/Library/Frameworks"),
        Path("/private/var/select"),
    }
    grants: list[dict[str, JsonValue]] = []
    for path in sorted(paths):
        if path.is_dir():
            grants.append(_grant(path, "read"))
    grants.append(_grant("/dev/null", "read_write", "file"))
    grants.append(_grant("/dev/urandom", "read", "file"))
    for path, kind in _PROC_RUNTIME_GRANTS:
        if not _path_exists(path):
            continue
        access = "read_write" if path == "/proc/self" and proc_self_write else "read"
        grants.append(_grant(path, access, kind))
    return grants


def _allow_grant(capabilities: CapabilitySet, grant: dict[str, JsonValue]) -> None:
    method = (
        capabilities.allow_file
        if grant.get("kind") == "file"
        else capabilities.allow_path
    )
    access = require_string(grant.get("access"), "filesystem.access")
    method(require_string(grant.get("path"), "filesystem.path"), _ACCESS[access])


def _base_capabilities() -> CapabilitySet:
    """Build the read-only capabilities that every profile starts with."""
    capabilities = CapabilitySet()
    for grant in _base_grants():
        _allow_grant(capabilities, grant)
    capabilities.block_network()
    return capabilities


def _linux_hardware_grants(gpu_device: str | None) -> list[JsonValue]:
    grants: list[JsonValue] = [
        _grant("/sys/devices/system/cpu/online", "read", "file"),
    ]
    for path in ("/proc/devices", "/proc/sys/vm/mmap_min_addr"):
        if _path_exists(path):
            grants.append(_grant(path, "read", "file"))
    if _path_exists("/proc/driver"):
        grants.append(_grant("/proc/driver", "read_write"))
    selected_device = gpu_device or "/dev/nvidia0"
    for path in (selected_device, *_NVIDIA_CONTROL_FILES):
        grants.append(_grant(path, "read_write", "file"))
    if _path_exists("/dev/nvidia-caps"):
        grants.append(_grant("/dev/nvidia-caps", "read"))
    if _path_exists("/run/opengl-driver"):
        grants.append(_grant("/run/opengl-driver", "read"))
    return grants


def _present(value: Path | None, field: str) -> Path:
    """Return a path that the phase validation already requires."""
    if value is None:
        raise ValueError(f"{field} is required for this phase")
    return value


def _validate(request: ProfileRequest) -> None:
    """Reject a request that names a capability its phase cannot have."""
    if request.phase not in ("agent", "verifier", "application", "inference"):
        raise ValueError(f"Unsupported phase: {request.phase}")
    if request.hardware and request.phase not in ("agent", "inference"):
        raise ValueError(
            "Hardware grants are restricted to inference and the agent phase"
        )
    if request.phase == "agent" and (
        request.pi_state is None or request.inference_port is None
    ):
        raise ValueError("The agent requires Pi state and an inference port")
    if request.phase == "inference" and request.inference_port is None:
        raise ValueError("Inference requires an inference port")
    if request.phase == "verifier" and (
        request.verifier_root is None or request.application_port is None
    ):
        raise ValueError(
            "The verifier requires a verifier root and an application port"
        )
    if request.phase == "application" and request.application_port is None:
        raise ValueError("The application requires an application port")


def build_profile(  # noqa: PLR0912 - the phase branches are one ordered table
    request: ProfileRequest, host: HostProfile
) -> dict[str, JsonValue]:
    """Build one declaration with no engine-specific permissions."""
    _validate(request)
    system = _system()

    filesystem: list[JsonValue]
    network: dict[str, JsonValue]
    environment: dict[str, JsonValue] = {}
    hardware_linux = request.hardware and system == "Linux"
    if request.phase == "agent":
        filesystem = [
            *_base_grants(proc_self_write=hardware_linux),
            _grant(request.workspace, "read_write"),
            _grant(request.scratch_root, "read_write"),
            _grant(_present(request.pi_state, "pi_state"), "read_write"),
            *_toolchain_grants(
                host,
                agent_toolchains(request, host.toolchain_paths),
            ),
        ]
        if request.hardware:
            if request.model_path is None:
                raise ValueError("The agent hardware phase requires a model path")
            filesystem.append(_grant(request.model_path, "read", "file"))
            if system == "Linux":
                filesystem.extend(_linux_hardware_grants(request.gpu_device))
            else:
                filesystem.extend(_grant(path, "read") for path in _METAL_DIRECTORIES)
                # satyrn-agent stages the native session payload in /tmp.
                filesystem.extend(
                    _grant(path, "read_write") for path in _SYSTEM_TMP_DIRECTORIES
                )
                filesystem.append(_grant("/bin", "read"))
                filesystem.append(_grant("/private/var/select", "read"))
        network = {
            "mode": "proxy_only",
            "allowed_hosts": ["127.0.0.1", "localhost"],
        }
        # Nono replaces the environment it receives, so the agent profile
        # carries the one search path that every phase shares. The scratch bin
        # first exposes the seeded project tools to the agent shell.
        environment = {
            "NO_PROXY": "",
            "no_proxy": "",
            "PATH": os.pathsep.join(
                [str(request.scratch_root / AGENT_BIN_DIRECTORY), toolchain_path(host)]
            ),
        }
    elif request.phase == "verifier":
        verifier_root = _present(request.verifier_root, "verifier_root")
        filesystem = [
            *_base_grants(proc_self_write=hardware_linux),
            _grant(request.scratch_root, "read_write"),
            _grant(verifier_root, "read"),
            # The verifier reads the code under test from the workspace, so
            # it must be readable even though the tests live elsewhere.
            _grant(request.workspace, "read"),
            *(
                _grant(verifier_root / name, "read_write")
                for name in ("logs", "results", "tmp")
            ),
            *_toolchain_grants(
                host,
                require_toolchains(request, ("python",), host.toolchain_paths),
            ),
        ]
        application_port = request.application_port
        if application_port is None:
            raise ValueError("The verifier requires an application port")
        network = {
            "mode": "block_network",
            "loopback_ports": [application_port],
        }
    elif request.phase == "application":
        if request.application_port is None:
            raise ValueError("The application requires an application port")
        filesystem = [
            *_base_grants(proc_self_write=hardware_linux),
            _grant(request.workspace, "read_write"),
            _grant(request.scratch_root, "read_write"),
            *_toolchain_grants(
                host,
                require_toolchains(request, ("python",), host.toolchain_paths),
            ),
        ]
        network = {
            "mode": "block_network",
            "loopback_ports": [request.application_port],
        }
    else:
        filesystem = [
            *_base_grants(proc_self_write=hardware_linux),
            _grant(request.scratch_root, "read_write"),
            _grant(request.trial_root / "inference.stdout.log", "write", "file"),
            _grant(request.trial_root / "inference.stderr.log", "write", "file"),
            *(
                ()
                if request.model_path is None
                else (_grant(request.model_path, "read", "file"),)
            ),
            *_toolchain_grants(
                host,
                require_toolchains(
                    request, ("llama.cpp", "python"), host.toolchain_paths
                ),
            ),
        ]
        if request.hardware:
            if system == "Linux":
                filesystem.extend(_linux_hardware_grants(request.gpu_device))
            else:
                filesystem.extend(_grant(path, "read") for path in _METAL_DIRECTORIES)
        network = {
            "mode": "block_network",
            "loopback_ports": [request.inference_port],
        }

    profile: dict[str, JsonValue] = {
        "schema_version": 1,
        "phase": request.phase,
        "scratch_root": str(request.scratch_root),
        "enforcement_mode": "seccomp" if system == "Linux" else "auto",
        "filesystem": filesystem,
        "network": network,
    }
    if request.hardware and system == "Darwin":
        platform_rules: list[JsonValue] = [rule for rule in _METAL_PLATFORM_RULES]
        profile["platform_rules"] = platform_rules
    if environment:
        profile["environment"] = environment
    return profile


def preflight(host: HostProfile, trial_root: Path) -> PreflightResult:
    """Check the installed SDK revision and platform, and run the cleanup probe."""
    system = _system()
    provider = host.provider_config("nono")
    expected = pinned_string(pinned_block("nono-py"), "version")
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
    if system == "Linux":
        probe_command_cgroup()
    else:
        probe_darwin_lifecycle(trial_root, _base_capabilities())
    return PreflightResult(
        version=installed,
        package_revision=provider.package_revision,
        capabilities=(system.lower(), "python-sdk"),
    )


def _grants(profile: dict[str, JsonValue]) -> list[dict[str, JsonValue]]:
    """Return the filesystem grants that the declaration lists."""
    return [
        require_object(grant, "filesystem")
        for grant in _array(profile.get("filesystem"), "filesystem")
    ]


def _array(value: JsonValue, field: str) -> list[JsonValue]:
    """Return one JSON array, or raise when the field holds another type."""
    if isinstance(value, list):
        return value
    raise ValueError(f"{field} must be an array")


def _integer(value: JsonValue, field: str) -> int:
    """Return one JSON integer, or raise when the field holds another type."""
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(f"{field} must contain only integers")


def _strings(value: JsonValue, field: str) -> list[str]:
    """Return one JSON array whose values are all strings."""
    return [require_string(item, field) for item in _array(value, field)]


def capabilities_from_profile(
    path: Path, proxy: ProxyHandle | None = None
) -> CapabilitySet:
    """Convert a trusted declaration into the pinned SDK capability value."""
    profile = require_object(read_json(path), "Nono declaration")
    if profile.get("schema_version") != 1:
        raise ValueError("Nono declaration schema_version must be 1")
    capabilities = CapabilitySet()
    for grant in _grants(profile):
        _allow_grant(capabilities, grant)
    network = require_object(profile.get("network"), "network")
    mode = require_string(network.get("mode"), "network.mode")
    if mode == "proxy_only":
        if proxy is None:
            raise ValueError("A proxy is required for an agent declaration")
        capabilities.proxy_only(proxy)
    elif mode == "block_network":
        capabilities.block_network()
        for port in _ports(network.get("loopback_ports")):
            capabilities.allow_localhost_port(port)
    else:
        raise ValueError(f"Unsupported Nono network mode: {mode}")
    for rule in _strings(profile.get("platform_rules", []), "platform_rules"):
        capabilities.platform_rule(rule)
    return capabilities


def _ports(value: JsonValue | None) -> list[int]:
    """Return the loopback ports that the declaration allows."""
    if value is None:
        return []
    return [
        _integer(port, "network.loopback_ports")
        for port in _array(value, "network.loopback_ports")
    ]
