"""Execute one structured argv and connect its output directly to files."""

from __future__ import annotations

import contextlib
import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

from nono_py import AccessMode

from satyrn_evals.nono.capabilities import (
    apply_capabilities,
    capabilities_from_declaration,
    load_declaration,
)

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue

_STDERR_FD = 2
_FIRST_EXTRA_FD = 3
_PROXY_PORT_INDEX = 2
_STAGE_SANDBOX = "sandbox"


def _object(value: JsonValue, field: str) -> dict[str, JsonValue]:
    if isinstance(value, dict):
        return value
    raise ValueError(f"{field} must be an object")


def _string(value: JsonValue, field: str) -> str:
    if isinstance(value, str) and value:
        return value
    raise ValueError(f"{field} must be a non-empty string")


def _optional_string(value: JsonValue, field: str) -> str | None:
    if value is None:
        return None
    if isinstance(value, str) and value:
        return value
    raise ValueError(f"{field} must be a non-empty string")


def _argv(value: JsonValue) -> list[str]:
    if isinstance(value, list) and value:
        return [_string(item, "argv") for item in value]
    raise ValueError("launcher argv must be a non-empty string array")


def _write_error(error_fd: int, stage: str, message: str) -> None:
    payload = json.dumps({"stage": stage, "error": message}).encode()
    with contextlib.suppress(OSError):
        os.write(error_fd, payload)


def _write_diagnostic(message: str) -> None:
    with contextlib.suppress(OSError):
        os.write(_STDERR_FD, message.encode())


def _redirect_output(stdout_path: Path, stderr_path: Path) -> None:
    null_fd = os.open(os.devnull, os.O_RDONLY)
    stdout_fd = os.open(stdout_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    stderr_fd = os.open(stderr_path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(null_fd, 0)
    os.dup2(stdout_fd, 1)
    os.dup2(stderr_fd, _STDERR_FD)
    for descriptor in (null_fd, stdout_fd, stderr_fd):
        if descriptor >= _FIRST_EXTRA_FD:
            os.close(descriptor)


def _exec_command(
    request: dict[str, JsonValue], request_path: Path, proxy_port: int | None
) -> int:
    argv = _argv(request.get("argv"))
    cwd = _string(request.get("cwd"), "cwd")
    stdout_path = Path(_string(request.get("stdout_path"), "stdout_path"))
    stderr_path = Path(_string(request.get("stderr_path"), "stderr_path"))
    result_value = _optional_string(request.get("result_path"), "result_path")
    error_path = (
        Path(result_value).with_name("launcher-error.json")
        if result_value is not None
        else request_path.with_name("launcher-error.json")
    )
    for path in (stdout_path, stderr_path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
    error_path.parent.mkdir(parents=True, exist_ok=True)
    error_fd = os.open(error_path, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    try:
        profile_path = Path(_string(request.get("profile_path"), "profile_path"))
        declaration = load_declaration(profile_path)
        enforcement_mode = _string(
            declaration.get("enforcement_mode"), "enforcement_mode"
        )
        capabilities = capabilities_from_declaration(declaration, proxy_port=proxy_port)
        capabilities.allow_file(str(request_path), AccessMode.READ)
        for path in (stdout_path, stderr_path):
            capabilities.allow_file(str(path), AccessMode.READ_WRITE)
        os.chdir(cwd)
        _redirect_output(stdout_path, stderr_path)
        try:
            apply_capabilities(capabilities, enforcement_mode)
        except Exception as error:  # noqa: BLE001 - report every sandbox fault
            _write_error(error_fd, _STAGE_SANDBOX, str(error))
            os.close(error_fd)
            _write_diagnostic(f"sandbox apply error: {error}\n")
            return 125
        try:
            os.execvpe(argv[0], argv, dict(os.environ))  # noqa: S606
        except FileNotFoundError as error:
            os.close(error_fd)
            _write_diagnostic(f"command not found: {error}\n")
            return 127
        except OSError as error:
            os.close(error_fd)
            _write_diagnostic(f"command could not start: {error}\n")
            return 126
    except (OSError, ValueError) as error:
        _write_error(error_fd, _STAGE_SANDBOX, str(error))
        os.close(error_fd)
        _write_diagnostic(f"command could not start: {error}\n")
        return 126


def _spawn_command(request: dict[str, JsonValue], request_path: Path) -> int:
    del request_path
    argv = _argv(request.get("argv"))
    stdout_path = Path(_string(request.get("stdout_path"), "stdout_path"))
    stderr_path = Path(_string(request.get("stderr_path"), "stderr_path"))
    for path in (stdout_path, stderr_path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)

    with stdout_path.open("ab") as stdout, stderr_path.open("ab") as stderr:
        try:
            process = subprocess.Popen(  # noqa: S603 - the request carries the argv
                argv,
                cwd=_string(request.get("cwd"), "cwd"),
                # The worker environment includes the request, profile, and proxy values.
                env=dict(os.environ),
                stdin=subprocess.DEVNULL,
                stdout=stdout,
                stderr=stderr,
            )
        except FileNotFoundError as error:
            stderr.write(f"command not found: {error}\n".encode())
            stderr.flush()
            return 127
        except OSError as error:
            stderr.write(f"command could not start: {error}\n".encode())
            stderr.flush()
            return 126
        return process.wait()


def main(request_path: Path, proxy_port: int | None = None) -> int:
    request = _object(
        cast("JsonValue", json.loads(request_path.read_text())), "request"
    )
    if os.environ.get("SATYRN_NONO_LAUNCHER_APPLY_SANDBOX") == "1":
        return _exec_command(request, request_path, proxy_port)
    return _spawn_command(request, request_path)


if __name__ == "__main__":
    proxy_port = (
        int(sys.argv[_PROXY_PORT_INDEX]) if len(sys.argv) > _PROXY_PORT_INDEX else None
    )
    raise SystemExit(main(Path(sys.argv[1]), proxy_port))
