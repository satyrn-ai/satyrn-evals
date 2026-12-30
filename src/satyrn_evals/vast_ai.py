"""Operate Satyrn Evals VMs through the Vast AI CLI."""

from __future__ import annotations

import argparse
import fcntl
import json
import os
import subprocess
import sys
import tempfile
import time
from contextlib import ExitStack, contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Generator, Mapping, Sequence

_MAX_PORT = 65535
_OFFER_QUERY = (
    "gpu_name=RTX_3090 num_gpus=1 vms_enabled=true cuda_max_good>=13.5 "
    "disk_space>=130 direct_port_count>0 rentable=true"
)
_REMOTE_SCRIPT = Path(__file__).resolve().parents[2] / "scripts" / "vast_ai_remote.sh"
_SSH_WAIT_SECONDS = 20 * 60
_STATUS_TIMEOUT_SECONDS = 30
_PROBE_TIMEOUT_SECONDS = 15
_RETRY_SECONDS = 10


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


def _capture(command: list[str], *, timeout: float | None = None) -> str:
    result = subprocess.run(  # noqa: S603 - arguments come from fixed CLI builders
        command,
        check=True,
        stdout=subprocess.PIPE,
        text=True,
        timeout=timeout,
    )
    return result.stdout


def _run(
    command: list[str],
    *,
    input_path: Path | None = None,
    quiet: bool = False,
    check: bool = True,
    timeout: float | None = None,
) -> int:
    output = subprocess.DEVNULL if quiet else None
    if input_path is None:
        result = subprocess.run(  # noqa: S603 - fixed CLI builders supply arguments
            command,
            stdin=None,
            stdout=output,
            stderr=output,
            check=check,
            timeout=timeout,
        )
        return result.returncode
    with input_path.open("rb") as stream:
        result = subprocess.run(  # noqa: S603 - fixed CLI builders supply arguments
            command,
            stdin=stream,
            stdout=output,
            stderr=output,
            check=check,
            timeout=timeout,
        )
    return result.returncode


def _sleep(seconds: float) -> None:
    time.sleep(seconds)


def _ssh_key_paths(state_file: Path) -> tuple[Path, Path]:
    private_key = state_file.with_name(f"{state_file.stem}-id_ed25519").resolve()
    return private_key, Path(f"{private_key}.pub")


def _account_public_keys() -> set[str]:
    payload = cast(
        "object", json.loads(_capture(["vastai", "show", "ssh-keys", "--raw"]))
    )
    if not isinstance(payload, list):
        raise TypeError("Vast AI SSH keys response must be a list")
    keys = set()
    for value in payload:
        data = _mapping(value, "Vast AI SSH key")
        public_key = data.get("public_key")
        if not isinstance(public_key, str) or not public_key:
            raise ValueError("Vast AI SSH key has no valid public key")
        keys.add(public_key.strip())
    return keys


def _read_public_key(path: Path) -> str:
    public_key = path.read_text(encoding="utf-8").strip()
    if not public_key.startswith("ssh-") or "PRIVATE KEY" in public_key:
        raise ValueError(f"Invalid public key in {path}")
    return public_key


def _ensure_ssh_key(state_file: Path) -> Path:
    private_key, public_key = _ssh_key_paths(state_file)
    if private_key.exists() != public_key.exists():
        raise ValueError(
            f"Incomplete dedicated SSH key pair for {state_file}; "
            "restore the missing file or use another state file"
        )
    registered_keys = _account_public_keys()
    if not private_key.exists():
        _run(
            [
                "ssh-keygen",
                "-q",
                "-t",
                "ed25519",
                "-f",
                str(private_key),
                "-N",
                "",
                "-C",
                "satyrn-evals",
            ]
        )
    private_key.chmod(0o600)
    public_key_contents = _read_public_key(public_key)
    if public_key_contents not in registered_keys:
        _run(["vastai", "create", "ssh-key", public_key_contents, "-y"])
        if public_key_contents not in _account_public_keys():
            raise RuntimeError("Vast AI did not register the dedicated SSH public key")
    return private_key


def _ssh_command(
    state: InstanceState, remote_command: str, private_key: Path
) -> list[str]:
    if state.public_ip is None or state.ssh_port is None:
        raise ValueError(f"Instance {state.instance_id} has no direct SSH endpoint")
    return [
        "ssh",
        "-i",
        str(private_key),
        "-o",
        "IdentitiesOnly=yes",
        "-p",
        str(state.ssh_port),
        "-o",
        "BatchMode=yes",
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ServerAliveInterval=30",
        "-o",
        "ServerAliveCountMax=40",
        "-o",
        "ConnectTimeout=15",
        f"root@{state.public_ip}",
        remote_command,
    ]


def _probe_ssh(
    state: InstanceState, private_key: Path, *, timeout: float | None = None
) -> bool:
    if state.public_ip is None or state.ssh_port is None:
        return False
    try:
        return (
            _run(
                _ssh_command(state, "true", private_key),
                quiet=True,
                check=False,
                timeout=timeout,
            )
            == 0
        )
    except subprocess.TimeoutExpired:
        return False


def _remote(state: InstanceState, mode: str, private_key: Path) -> None:
    _run(
        _ssh_command(state, f"bash -s -- {mode}", private_key),
        input_path=_REMOTE_SCRIPT,
    )


def _find_instance(instance_id: int, *, timeout: float | None = None) -> InstanceState:
    states = parse_instances(
        _capture(["vastai", "show", "instances", "--raw"], timeout=timeout)
    )
    for state in states:
        if state.instance_id == instance_id:
            return state
    raise ValueError(f"Vast AI instance {instance_id} does not exist")


def _wait_for_ssh(instance_id: int, private_key: Path) -> InstanceState:
    deadline = time.monotonic() + _SSH_WAIT_SECONDS
    while (remaining := deadline - time.monotonic()) > 0:
        try:
            state = _find_instance(
                instance_id, timeout=min(_STATUS_TIMEOUT_SECONDS, remaining)
            )
        except subprocess.TimeoutExpired:
            continue
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        if _probe_ssh(
            state, private_key, timeout=min(_PROBE_TIMEOUT_SECONDS, remaining)
        ):
            return state
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            break
        _sleep(min(_RETRY_SECONDS, remaining))
    raise TimeoutError(f"Instance {instance_id} did not accept SSH within 20 minutes")


@contextmanager
def _state_lock(path: Path) -> Generator[None]:
    path.parent.mkdir(parents=True, exist_ok=True)
    lock_path = Path(f"{path}.lock")
    with lock_path.open("a", encoding="utf-8") as stream:
        lock_path.chmod(0o600)
        try:
            fcntl.flock(stream.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError as error:
            raise ValueError(
                f"State file {path} is in use by another up command"
            ) from error
        try:
            yield
        finally:
            fcntl.flock(stream.fileno(), fcntl.LOCK_UN)


def _positive_int(value: str) -> int:
    number = int(value)
    if number <= 0:
        raise argparse.ArgumentTypeError("the value must be a positive integer")
    return number


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="vast-ai-evals",
        description="Create and operate a Satyrn Evals VM on Vast AI.",
    )
    parser.add_argument("--state-file", type=Path, help="The retained instance state.")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("offers", help="List compatible RTX 3090 VM offers.")
    up = commands.add_parser("up", help="Create, configure, and operate a VM.")
    up.add_argument("--offer-id", required=True, type=_positive_int)
    up.add_argument("--runs", type=_positive_int, default=1)
    run = commands.add_parser("run", help="Operate trials on the retained VM.")
    run.add_argument("--runs", type=_positive_int, default=1)
    commands.add_parser("stop", help="Stop the retained VM.")
    return parser


def _values(argv: Sequence[str] | None) -> dict[str, object]:
    return cast("dict[str, object]", vars(_parser().parse_args(argv)))


def _text(values: dict[str, object], key: str) -> str:
    value = values.get(key)
    if not isinstance(value, str):
        raise TypeError(f"Command argument {key} must be text")
    return value


def _integer(values: dict[str, object], key: str) -> int:
    value = values.get(key)
    if type(value) is not int:
        raise TypeError(f"Command argument {key} must be an integer")
    return value


def _state_file(values: dict[str, object]) -> Path:
    value = values.get("state_file")
    if value is None:
        return default_state_file(os.environ)
    if not isinstance(value, Path):
        raise TypeError("Command argument state_file must be a path")
    return value


def _create_instance(state_file: Path, offer_id: int) -> tuple[int, Path]:
    with _state_lock(state_file):
        if state_file.exists():
            raise ValueError(
                f"State file {state_file} already exists; "
                "use run, stop, or another state file"
            )
        private_key = _ensure_ssh_key(state_file)
        payload = _capture(
            [
                "vastai",
                "create",
                "instance",
                str(offer_id),
                "--template_hash",
                "a2635cc5240d14343d426439238a152a",
                "--disk",
                "130",
                "--label",
                "satyrn-evals",
                "--raw",
            ]
        )
        instance_id = parse_created_instance(payload)
        try:
            write_state(state_file, InstanceState(instance_id=instance_id))
        except OSError as error:
            raise RuntimeError(
                f"Instance {instance_id} was created, but state persistence failed: "
                f"{error}. Stop it with: vastai stop instance {instance_id}"
            ) from error
    return instance_id, private_key


def _up(state_file: Path, offer_id: int, runs: int) -> None:
    instance_id, private_key = _create_instance(state_file, offer_id)
    print(f"Created Vast AI instance {instance_id}.")
    try:
        state = _wait_for_ssh(instance_id, private_key)
        write_state(state_file, state)
        _remote(state, "setup", private_key)
        _remote(state, f"run --runs {runs}", private_key)
    except (
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.CalledProcessError,
        TimeoutError,
    ) as error:
        raise RuntimeError(
            f"Instance {instance_id} remains active after: {error}. "
            "Inspect it or stop it with the stop command."
        ) from error


def _run_trials(state_file: Path, runs: int) -> None:
    retained = read_state(state_file)
    private_key, _public_key = _ssh_key_paths(state_file)
    if not private_key.is_file():
        raise ValueError(
            f"Dedicated SSH private key {private_key} is missing; "
            "restore it before operating the retained VM"
        )
    state = _find_instance(retained.instance_id)
    if state.status == "exited":
        _run(["vastai", "start", "instance", str(state.instance_id)])
    state = _wait_for_ssh(state.instance_id, private_key)
    write_state(state_file, state)
    _remote(state, f"run --runs {runs}", private_key)


def main(argv: Sequence[str] | None = None) -> int:
    """Operate the Vast AI VM lifecycle and return a process exit code."""
    values = _values(argv)
    command = _text(values, "command")
    try:
        if command == "offers":
            _run(["vastai", "search", "offers", _OFFER_QUERY])
            return 0
        state_file = _state_file(values)
        if command == "up":
            _up(state_file, _integer(values, "offer_id"), _integer(values, "runs"))
        elif command == "run":
            _run_trials(state_file, _integer(values, "runs"))
        elif command == "stop":
            retained = read_state(state_file)
            _run(["vastai", "stop", "instance", str(retained.instance_id)])
            print(f"Stop requested for Vast AI instance {retained.instance_id}.")
    except (
        OSError,
        RuntimeError,
        TypeError,
        ValueError,
        subprocess.CalledProcessError,
        TimeoutError,
    ) as error:
        print(f"vast-ai-evals: {error}", file=sys.stderr)
        return 1
    return 0
