"""Build and apply Nono capabilities inside the process that owns the sandbox."""

from __future__ import annotations

from typing import TYPE_CHECKING

import nono_py
from nono_py import AccessMode, CapabilitySet, ProxyHandle

from satyrn_evals.runtime.json import JsonValue, read_json

if TYPE_CHECKING:
    from pathlib import Path

_ACCESS: dict[str, AccessMode] = {
    "read": AccessMode.READ,
    "write": AccessMode.WRITE,
    "read_write": AccessMode.READ_WRITE,
}


def _array(value: JsonValue, field: str) -> list[JsonValue]:
    if isinstance(value, list):
        return value
    raise ValueError(f"{field} must be an array")


def _object(value: JsonValue, field: str) -> dict[str, JsonValue]:
    if isinstance(value, dict):
        return value
    raise ValueError(f"{field} must be an object")


def _string(value: JsonValue, field: str) -> str:
    if isinstance(value, str):
        return value
    raise ValueError(f"{field} must be a string")


def _integer(value: JsonValue, field: str) -> int:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    raise ValueError(f"{field} must contain only integers")


def _ports(value: JsonValue | None) -> list[int]:
    if value is None:
        return []
    return [
        _integer(port, "network.loopback_ports")
        for port in _array(value, "network.loopback_ports")
    ]


def _strings(value: JsonValue, field: str) -> list[str]:
    return [_string(item, field) for item in _array(value, field)]


def capabilities_from_declaration(
    profile: dict[str, JsonValue],
    proxy: ProxyHandle | None = None,
    proxy_port: int | None = None,
) -> CapabilitySet:
    """Build capabilities from one declaration in the current process."""
    if profile.get("schema_version") != 1:
        raise ValueError("Nono declaration schema_version must be 1")
    capabilities = CapabilitySet()
    for value in _array(profile.get("filesystem"), "filesystem"):
        grant = _object(value, "filesystem")
        method = (
            capabilities.allow_file
            if grant.get("kind") == "file"
            else capabilities.allow_path
        )
        access = _string(grant.get("access"), "filesystem.access")
        method(_string(grant.get("path"), "filesystem.path"), _ACCESS[access])
    network = _object(profile.get("network"), "network")
    mode = _string(network.get("mode"), "network.mode")
    if mode == "proxy_only":
        if proxy_port is not None:
            capabilities.block_network()
            capabilities.allow_localhost_port(proxy_port)
        elif proxy is not None:
            capabilities.proxy_only(proxy)
        else:
            raise ValueError("A proxy is required for an agent declaration")
    elif mode == "block_network":
        capabilities.block_network()
        for port in _ports(network.get("loopback_ports")):
            capabilities.allow_localhost_port(port)
    else:
        raise ValueError(f"Unsupported Nono network mode: {mode}")
    for rule in _strings(profile.get("platform_rules", []), "platform_rules"):
        capabilities.platform_rule(rule)
    return capabilities


def load_declaration(path: Path) -> dict[str, JsonValue]:
    """Read one Nono declaration file."""
    return _object(read_json(path), "Nono declaration")


def capabilities_from_profile(
    path: Path, proxy: ProxyHandle | None = None
) -> CapabilitySet:
    """Build capabilities from one declaration file."""
    return capabilities_from_declaration(load_declaration(path), proxy)


def apply_capabilities(capabilities: CapabilitySet, enforcement_mode: str) -> None:
    """Apply the pinned Nono SDK enforcement mode in this process."""
    if enforcement_mode == "seccomp":
        nono_py.apply_seccomp(capabilities)
    elif enforcement_mode == "landlock":
        nono_py.apply_landlock(capabilities)
    elif enforcement_mode == "auto":
        nono_py.apply(capabilities)
    else:
        raise ValueError(f"Unsupported Nono enforcement mode: {enforcement_mode}")
