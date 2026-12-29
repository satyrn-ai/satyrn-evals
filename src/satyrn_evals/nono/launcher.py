"""Execute one structured argv in place and connect its output to files."""

from __future__ import annotations

import json
import os
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    # The launcher runs from a scratch package inside the sandbox, so this
    # import exists for the type check only and never at runtime.
    from satyrn_evals.runtime.json import JsonValue

_STDERR_FD = 2


def _object(value: JsonValue, field: str) -> dict[str, JsonValue]:
    if isinstance(value, dict):
        return value
    raise ValueError(f"{field} must be an object")


def _string(value: JsonValue, field: str) -> str:
    if isinstance(value, str) and value:
        return value
    raise ValueError(f"{field} must be a non-empty string")


def _argv(value: JsonValue) -> list[str]:
    if isinstance(value, list) and value:
        return [_string(item, "argv") for item in value]
    raise ValueError("launcher argv must be a non-empty string array")


def _redirect(stream: int, path: Path) -> int:
    descriptor = os.open(path, os.O_WRONLY | os.O_CREAT | os.O_APPEND, 0o600)
    os.dup2(descriptor, stream)
    return descriptor


def main(request_path: Path) -> int:
    request = _object(
        cast("JsonValue", json.loads(request_path.read_text())), "request"
    )
    argv = _argv(request.get("argv"))
    stdout_path = Path(_string(request.get("stdout_path"), "stdout_path"))
    stderr_path = Path(_string(request.get("stderr_path"), "stderr_path"))
    for path in (stdout_path, stderr_path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)
    os.chdir(_string(request.get("cwd"), "cwd"))
    os.dup2(os.open(os.devnull, os.O_RDONLY), 0)
    descriptors = [_redirect(1, stdout_path), _redirect(_STDERR_FD, stderr_path)]
    for descriptor in descriptors:
        if descriptor > _STDERR_FD:
            os.close(descriptor)
    try:
        os.execvpe(argv[0], argv, dict(os.environ))  # noqa: S606
    except FileNotFoundError as error:
        os.write(2, f"command not found: {error}\n".encode())
        return 127
    except OSError as error:
        os.write(2, f"command could not start: {error}\n".encode())
        return 126


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
