"""Execute one structured argv and connect its output directly to files."""

from __future__ import annotations

import json
import os
import subprocess
import sys
from pathlib import Path


def main(request_path: Path) -> int:
    request = json.loads(request_path.read_text())
    argv = request["argv"]
    if not isinstance(argv, list) or not argv or not all(
        isinstance(value, str) for value in argv
    ):
        raise ValueError("launcher argv must be a non-empty string array")
    stdout_path = Path(request["stdout_path"])
    stderr_path = Path(request["stderr_path"])
    process_group_path = Path(request["process_group_path"])
    for path in (stdout_path, stderr_path, process_group_path):
        path.parent.mkdir(parents=True, exist_ok=True)
        path.touch(exist_ok=True)

    with stdout_path.open("ab") as stdout, stderr_path.open("ab") as stderr:
        try:
            process = subprocess.Popen(
                argv,
                cwd=request["cwd"],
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
