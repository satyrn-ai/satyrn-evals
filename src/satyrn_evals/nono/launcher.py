"""Execute one structured argv and connect its output directly to files."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    # The launcher runs from a scratch package inside the sandbox, so this
    # import exists for the type check only and never at runtime.
    from satyrn_evals.runtime.json import JsonValue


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


def main(request_path: Path) -> int:
    request = _object(
        cast("JsonValue", json.loads(request_path.read_text())), "request"
    )
    argv = _argv(request.get("argv"))
    stdout_path = Path(_string(request.get("stdout_path"), "stdout_path"))
    stderr_path = Path(_string(request.get("stderr_path"), "stderr_path"))
    process_group_path = Path(
        _string(request.get("process_group_path"), "process_group_path")
    )
    for path in (stdout_path, stderr_path, process_group_path):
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
                start_new_session=True,
            )
        except FileNotFoundError as error:
            stderr.write(f"command not found: {error}\n".encode())
            stderr.flush()
            return 127
        except OSError as error:
            stderr.write(f"command could not start: {error}\n".encode())
            stderr.flush()
            return 126
        process_group_path.write_text(str(os.getpgid(process.pid)) + "\n")
        return process.wait()


if __name__ == "__main__":
    raise SystemExit(main(Path(sys.argv[1])))
