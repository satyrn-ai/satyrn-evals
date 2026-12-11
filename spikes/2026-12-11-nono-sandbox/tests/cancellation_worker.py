"""Run one blocking Nono child in a separate process-group session."""

from __future__ import annotations

import sys
from pathlib import Path

from nono_support import base_capabilities, child_environment, execute_python


def main() -> int:
    executable, root, pid_file = sys.argv[1:]
    root_path = Path(root)
    workspace = root_path / "workspace"
    scratch = root_path / "scratch"
    state = root_path / "state"
    caps = base_capabilities(workspace, scratch, state)
    caps.block_network()
    code = """import os,subprocess,sys,time
from pathlib import Path
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
Path(sys.argv[1]).write_text(f'{os.getpid()} {child.pid}')
time.sleep(60)
"""
    result = execute_python(
        caps,
        code,
        pid_file,
        cwd=workspace,
        env=child_environment(scratch, state),
        timeout=90,
    )
    print(result.stdout.decode(), end="")
    print(result.stderr.decode(), end="", file=sys.stderr)
    return result.exit_code


if __name__ == "__main__":
    raise SystemExit(main())
