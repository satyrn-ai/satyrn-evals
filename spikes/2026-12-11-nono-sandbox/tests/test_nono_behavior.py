"""Real Nono behavior checks for the preregistered sandbox spike."""

from __future__ import annotations

import os
import socket
import tempfile
import threading
import unittest
from concurrent.futures import ThreadPoolExecutor
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from unittest.mock import patch

from nono_py import ProxyConfig, start_proxy
from satyrn_fence.transfer import snapshot_agent_workspace

from nono_support import base_capabilities, child_environment, execute_python


class _LocalHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"local-ok")

    def log_message(self, *args) -> None:
        pass


class NonoBehaviorTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory(prefix="satyrn-nono-")
        self.root = Path(self.temporary.name)
        self.workspace = self.root / "workspace"
        self.scratch = self.root / "scratch"
        self.state = self.root / "state"
        self.verifier = self.root / "verifier"
        for path in (self.workspace, self.scratch, self.state, self.verifier):
            path.mkdir(parents=True)
        self.server = ThreadingHTTPServer(("127.0.0.1", 0), _LocalHandler)
        self.server_thread = threading.Thread(target=self.server.serve_forever)
        self.server_thread.start()
        self.inference_port = self.server.server_address[1]
        self.proxy = start_proxy(ProxyConfig(allowed_hosts=["127.0.0.1", "localhost"]))

    def tearDown(self) -> None:
        self.proxy.shutdown()
        self.server.shutdown()
        self.server.server_close()
        self.server_thread.join()
        self.temporary.cleanup()

    def capabilities(self, *roots: Path):
        return base_capabilities(*(roots or (self.workspace, self.scratch, self.state)))

    def run_agent(self, code: str, *arguments: str, caps=None, timeout: int = 10):
        caps = caps or self.capabilities()
        caps.proxy_only(self.proxy)
        env = child_environment(self.scratch, self.state)
        env.update(dict(self.proxy.sandbox_env()))
        env["NO_PROXY"] = ""
        env["no_proxy"] = ""
        return execute_python(
            caps, code, *arguments, cwd=self.workspace, env=env, timeout=timeout,
        )

    def run_verifier(self, code: str, *arguments: str):
        caps = self.capabilities()
        caps.block_network()
        return execute_python(
            caps,
            code,
            *arguments,
            cwd=self.workspace,
            env=child_environment(self.scratch, self.state),
        )

    def test_ambient_credentials_are_absent(self) -> None:
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "ambient-secret"}):
            result = self.run_agent("import os; print(os.environ.get('OPENROUTER_API_KEY', 'missing'))")
        self.assertEqual(result.exit_code, 0, result.stderr.decode())
        self.assertEqual(result.stdout.decode().strip(), "missing")

    def test_hidden_grader_is_denied_to_agent(self) -> None:
        hidden = self.verifier / "grader_tests" / "secret.py"
        hidden.parent.mkdir()
        hidden.write_text("hidden-secret")
        result = self.run_agent(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(hidden),
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("hidden-secret", result.stdout.decode())

    def test_outside_read_and_write_are_denied(self) -> None:
        outside = self.root / "outside.txt"
        outside.write_text("outside-secret")
        target = self.root / "forbidden.txt"
        read_result = self.run_agent(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(outside),
        )
        write_result = self.run_agent(
            "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('bad')",
            str(target),
        )
        self.assertNotEqual(read_result.exit_code, 0)
        self.assertNotIn("outside-secret", read_result.stdout.decode())
        self.assertNotEqual(write_result.exit_code, 0)
        self.assertFalse(target.exists())

    def test_loopback_inference_is_available_through_proxy(self) -> None:
        result = self.run_agent(
            "import urllib.request; print(urllib.request.urlopen(__import__('sys').argv[1], timeout=3).read().decode())",
            f"http://127.0.0.1:{self.inference_port}/v1/models",
        )
        self.assertEqual(result.exit_code, 0, result.stderr.decode())
        self.assertEqual(result.stdout.decode().strip(), "local-ok")

    def test_external_network_is_denied_to_agent(self) -> None:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            pass
        direct = self.run_agent("import socket; socket.create_connection(('1.1.1.1', 443), timeout=2)")
        # macOS permits UDP socket creation and denies the datagram itself, so
        # the probe must send to test enforcement.
        udp = self.run_agent(
            "import socket; socket.socket(socket.AF_INET, socket.SOCK_DGRAM)"
            ".sendto(b'satyrn', ('1.1.1.1', 53))"
        )
        proxied = self.run_agent(
            "import urllib.request; urllib.request.urlopen('http://1.1.1.1:443', timeout=3)"
        )
        self.assertNotEqual(direct.exit_code, 0, direct.stdout.decode())
        self.assertNotEqual(udp.exit_code, 0, udp.stdout.decode())
        self.assertNotEqual(proxied.exit_code, 0, proxied.stdout.decode())

    def test_external_network_is_denied_to_verifier(self) -> None:
        result = self.run_verifier("import socket; socket.create_connection(('1.1.1.1', 443), timeout=2)")
        self.assertNotEqual(result.exit_code, 0)

    def test_transfer_rejects_symlink(self) -> None:
        (self.workspace / "link").symlink_to(self.root / "outside.txt")
        with self.assertRaises(ValueError):
            snapshot_agent_workspace(self.workspace, self.root / "snapshot")

    def test_parallel_trials_are_isolated(self) -> None:
        roots = []
        for name in ("first", "second"):
            root = self.root / name
            workspace = root / "workspace"
            scratch = root / "scratch"
            state = root / "state"
            for path in (workspace, scratch, state):
                path.mkdir(parents=True)
            (root / "secret.txt").write_text(f"{name}-secret")
            roots.append((root, workspace, scratch, state))

        def trial(index: int):
            root, workspace, scratch, state = roots[index]
            other = roots[1 - index][0]
            code = """from pathlib import Path
import sys
Path(sys.argv[1]).write_text(sys.argv[3])
for operation in ('read', 'write'):
    try:
        if operation == 'read':
            (Path(sys.argv[2]) / 'secret.txt').read_text()
        else:
            (Path(sys.argv[2]) / 'forbidden.txt').write_text('bad')
        print(operation + '-allowed')
    except OSError:
        pass
print('trial-done')
"""
            return self.run_agent(
                code,
                str(workspace / "marker.txt"),
                str(other),
                str(index),
                caps=self.capabilities(workspace, scratch, state),
            )

        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(trial, (0, 1)))
        for index, result in enumerate(results):
            root, workspace, _, _ = roots[index]
            self.assertEqual(result.exit_code, 0, result.stderr.decode())
            self.assertIn("trial-done", result.stdout.decode())
            self.assertNotIn("allowed", result.stdout.decode())
            self.assertEqual((workspace / "marker.txt").read_text(), str(index))
            self.assertFalse((root / "forbidden.txt").exists())


if __name__ == "__main__":
    unittest.main()
