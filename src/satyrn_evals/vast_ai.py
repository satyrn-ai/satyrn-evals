"""Operate Satyrn Evals VMs through the Vast AI CLI."""

from __future__ import annotations

import json
import tempfile
from contextlib import ExitStack
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Mapping

_MAX_PORT = 65535


@dataclass(frozen=True)
class InstanceState:
    """Describe the Vast AI instance that a command operates."""

    instance_id: int
    status: str = ""
    public_ip: str | None = None
    ssh_port: int | None = None


def _mapping(value: object, context: str) -> dict[str, object]:
    if not isinstance(value, dict):
        raise TypeError(f"{context} must be a JSON object")
    return cast("dict[str, object]", value)


def _instance_id(value: object) -> int:
    if type(value) is not int or value <= 0:
        raise ValueError("Vast AI response has no valid instance ID")
    return value


def _optional_text(value: object, field: str) -> str | None:
    if value is None:
        return None
    if not isinstance(value, str) or not value:
        raise ValueError(f"Vast AI response has an invalid {field}")
    return value


def _ssh_port(value: object) -> int | None:
    if value is None:
        return None
    ports = _mapping(value, "Vast AI ports")
    tcp = ports.get("22/tcp")
    if tcp is None:
        return None
    if not isinstance(tcp, list) or not tcp:
        return None
    first = _mapping(tcp[0], "Vast AI SSH port")
    port = first.get("HostPort")
    if isinstance(port, str) and port.isdecimal():
        port = int(port)
    if type(port) is not int or not 1 <= port <= _MAX_PORT:
        raise ValueError("Vast AI response has an invalid SSH port")
    return port


def _instance(value: object) -> InstanceState:
    data = _mapping(value, "Vast AI instance")
    status = data.get("actual_status") or data.get("status") or ""
    if not isinstance(status, str):
        raise TypeError("Vast AI response has an invalid instance status")
    return InstanceState(
        instance_id=_instance_id(data.get("id")),
        status=status,
        public_ip=_optional_text(data.get("public_ipaddr"), "public IP address"),
        ssh_port=_ssh_port(data.get("ports")),
    )


def parse_created_instance(payload: str) -> int:
    """Return the new instance ID from a Vast AI creation response."""
    data = _mapping(cast("object", json.loads(payload)), "Vast AI creation")
    return _instance_id(data.get("new_contract"))


def parse_instances(payload: str) -> list[InstanceState]:
    """Return instances from either Vast AI JSON response shape."""
    data = cast("object", json.loads(payload))
    if isinstance(data, list):
        items = cast("list[object]", data)
    else:
        wrapped = _mapping(data, "Vast AI instances").get("instances")
        if not isinstance(wrapped, list):
            raise TypeError("Vast AI instances response must contain a list")
        items = cast("list[object]", wrapped)
    return [_instance(item) for item in items]


def default_state_file(environ: Mapping[str, str]) -> Path:
    """Return the instance state path outside the repository."""
    xdg_state = environ.get("XDG_STATE_HOME")
    if xdg_state is not None and xdg_state != "":
        root = Path(xdg_state)
    else:
        root = Path(environ.get("HOME", str(Path.home()))) / ".local" / "state"
    return root / "satyrn-evals" / "vast-ai.json"


def read_state(path: Path) -> InstanceState:
    """Read one retained instance state file."""
    data = _mapping(
        cast("object", json.loads(path.read_text(encoding="utf-8"))),
        "Vast AI state",
    )
    status = data.get("status", "")
    if not isinstance(status, str):
        raise TypeError("Vast AI state has an invalid status")
    port = data.get("ssh_port")
    if port is not None and (type(port) is not int or not 1 <= port <= _MAX_PORT):
        raise ValueError("Vast AI state has an invalid SSH port")
    return InstanceState(
        instance_id=_instance_id(data.get("instance_id")),
        status=status,
        public_ip=_optional_text(data.get("public_ip"), "public IP address"),
        ssh_port=port,
    )


def write_state(path: Path, state: InstanceState) -> None:
    """Write instance state atomically with private permissions."""
    path.parent.mkdir(parents=True, exist_ok=True)
    payload = {
        "instance_id": state.instance_id,
        "status": state.status,
        "public_ip": state.public_ip,
        "ssh_port": state.ssh_port,
    }
    with ExitStack() as stack:
        stream = stack.enter_context(
            tempfile.NamedTemporaryFile(
                mode="w",
                encoding="utf-8",
                dir=path.parent,
                prefix=f".{path.name}.",
                delete=False,
            )
        )
        temporary = Path(stream.name)
        stack.callback(temporary.unlink, missing_ok=True)
        temporary.chmod(0o600)
        json.dump(payload, stream, sort_keys=True)
        stream.write("\n")
        temporary.replace(path)
