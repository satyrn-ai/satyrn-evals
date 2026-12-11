"""Real Nono timeout and external-cancellation checks."""

from __future__ import annotations

import os
import signal
import subprocess
import sys
import tempfile
import time
import unittest
from pathlib import Path

from nono_support import (
    base_capabilities,
    child_environment,
    descendant_process_groups,
    execute_python,
    signal_process_groups,
    wait_for_process_exit,
)


class NonoLifecycleTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="satyrn-nono-lifecycle-")
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "workspace"
        self.scratch = self.root / "scratch"
        self.state = self.root / "state"
        for path in (self.workspace, self.scratch, self.state):
            path.mkdir(parents=True)

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_timeout_returns_124_and_stops_descendants(self) -> None:
        pid_file = self.workspace / "grandchild.pid"
        caps = base_capabilities(self.workspace, self.scratch, self.state)
        caps.block_network()
        code = """import subprocess,sys,time
from pathlib import Path
child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])
Path(sys.argv[1]).write_text(str(child.pid))
time.sleep(60)
"""
        result = execute_python(
            caps,
            code,
            str(pid_file),
            cwd=self.workspace,
            env=child_environment(self.scratch, self.state),
            timeout=1,
        )
        self.assertTrue(pid_file.exists(), (result.exit_code, result.stderr.decode()))
        grandchild = int(pid_file.read_text())
        try:
            self.assertEqual(result.exit_code, 124, result.stderr.decode())
            self.assertTrue(wait_for_process_exit(grandchild), f"grandchild {grandchild} remains")
        finally:
            if not wait_for_process_exit(grandchild, timeout=0):
                os.kill(grandchild, signal.SIGKILL)

    def test_external_cancellation_stops_child_and_grandchild(self) -> None:
        pid_file = self.workspace / "grandchild.pid"
        worker = Path(__file__).with_name("cancellation_worker.py")
        process = subprocess.Popen(
            [sys.executable, str(worker), sys.executable, str(self.root), str(pid_file)],
            cwd=Path(__file__).parent,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        deadline = time.monotonic() + 10
        while not pid_file.exists() and process.poll() is None and time.monotonic() < deadline:
            time.sleep(0.05)
        if not pid_file.exists():
            return_code = process.poll()
            stdout, stderr = process.communicate(timeout=1) if return_code is not None else (b"", b"")
            if return_code is None:
                signal_process_groups(descendant_process_groups(process.pid), signal.SIGKILL)
            self.fail((return_code, stdout.decode(), stderr.decode()))
        child, grandchild = (int(value) for value in pid_file.read_text().split())
        groups = descendant_process_groups(process.pid)
        try:
            signal_process_groups(groups, signal.SIGTERM)
            process.wait(timeout=5)
            process.communicate()
            self.assertTrue(wait_for_process_exit(process.pid), f"wrapper {process.pid} remains")
            self.assertTrue(wait_for_process_exit(child), f"child {child} remains")
            self.assertTrue(wait_for_process_exit(grandchild), f"grandchild {grandchild} remains")
        finally:
            signal_process_groups(groups, signal.SIGKILL)
            if not wait_for_process_exit(grandchild, timeout=0):
                os.kill(grandchild, signal.SIGKILL)


if __name__ == "__main__":
    unittest.main()
