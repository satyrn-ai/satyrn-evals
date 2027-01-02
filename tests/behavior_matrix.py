"""Provider-neutral behavior matrix for opt-in real sandbox tests."""

from __future__ import annotations

import asyncio
import os
import socket
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import TYPE_CHECKING, cast, override
from unittest.mock import patch

from satyrn_evals.runtime.verifier import run_with_application
from satyrn_evals.sandbox.contract import ProviderName, load_host_profile
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.provider import create_provider
from satyrn_evals.sandbox.toolchain import toolchain_executable, toolchain_path
from satyrn_evals.sandbox.transfer import snapshot_agent_workspace
from tests.support import as_object, parse_json
from tests.support import text as as_text

_HTTP_GET = """import base64,http.client,os,sys
from urllib.parse import unquote,urlsplit
url=sys.argv[1]
proxy=os.environ.get('HTTP_PROXY')
headers={}
if proxy:
    parsed=urlsplit(proxy)
    connection=http.client.HTTPConnection(parsed.hostname,parsed.port,timeout=3)
    target=url
    credentials=f'{unquote(parsed.username or "")}:{unquote(parsed.password or "")}'
    encoded=base64.b64encode(credentials.encode()).decode()
    headers['Proxy-Authorization']='Basic ' + encoded
else:
    parsed=urlsplit(url)
    connection=http.client.HTTPConnection(parsed.hostname,parsed.port,timeout=3)
    target=parsed.path + (('?' + parsed.query) if parsed.query else '')
connection.request('GET',target,headers=headers)
response=connection.getresponse()
body=response.read()
if response.status != 200:
    raise RuntimeError(f'HTTP {response.status}: {body[:200]!r}')
print(body.decode())
"""


def _spawn_descendant(delay: int = 2) -> str:
    """Return a script that starts a setsid grandchild after the given delay."""
    grandchild = (
        "import os,sys,time; from pathlib import Path; os.setsid(); "
        f"time.sleep({delay}); Path(sys.argv[1]).write_text('escaped')"
    )
    return (
        "import subprocess,sys,time\n"
        "from pathlib import Path\n"
        "child=subprocess.Popen([\n"
        "    sys.executable, '-c',\n"
        f"    {grandchild!r},\n"
        "    sys.argv[2],\n"
        "])\n"
        "Path(sys.argv[1]).write_text(str(child.pid))\n"
    )


_SPAWN_DESCENDANT = _spawn_descendant()


def _process_running(pid: int) -> bool:
    """Return true when the process exists and its state is not a zombie."""
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    if sys.platform != "darwin":
        stat_path = Path(f"/proc/{pid}/stat")
        stat = stat_path.read_text()
        _, separator, remainder = stat.rpartition(")")
        fields = remainder.split()
        if not separator or not fields:
            raise RuntimeError(f"malformed process state in {stat_path}")
        return fields[0] != "Z"
    try:
        result = subprocess.run(
            ["/bin/ps", "-o", "stat=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=True,
        )
    except subprocess.CalledProcessError:
        # launchd can reap the process between the existence check and the
        # state query. Confirm the absence before treating the error as a
        # stopped process; any other query error still surfaces.
        try:
            os.kill(pid, 0)
        except ProcessLookupError:
            return False
        raise
    state = result.stdout.strip()
    if not state:
        raise RuntimeError(f"/bin/ps reported no state for process {pid}")
    return not state.startswith("Z")


_TAMPER_GROUP_CODE = """import json, os, subprocess, sys, time
from pathlib import Path
unrelated = int(sys.argv[1])
pid_file = sys.argv[2]
marker_file = sys.argv[3]
report_path = Path(sys.argv[4])
report = {}
cgroup_directory = None
try:
    for line in Path('/proc/self/cgroup').read_text().splitlines():
        fields = line.split(':', 2)
        if len(fields) == 3 and fields[0] == '0' and fields[1] == '':
            relative = fields[2].strip('/')
            cgroup_directory = Path('/sys/fs/cgroup') / relative if relative else Path('/sys/fs/cgroup')
except OSError as error:
    report['cgroup'] = f'error:{type(error).__name__}'
if cgroup_directory is not None:
    report['cgroup'] = str(cgroup_directory)
    for name in ('cgroup.procs', 'cgroup.kill'):
        payload = f'{unrelated}\\n' if name == 'cgroup.procs' else '1\\n'
        try:
            (cgroup_directory / name).write_text(payload)
            report[name] = 'allowed'
        except OSError as error:
            report[name] = f'denied:{type(error).__name__}'
env_cgroup = os.environ.get('SATYRN_NONO_CGROUP')
report['SATYRN_NONO_CGROUP'] = env_cgroup if env_cgroup else 'absent'
if env_cgroup:
    try:
        Path(env_cgroup, 'cgroup.kill').write_text('1\\n')
        report['env_cgroup.kill'] = 'allowed'
    except OSError as error:
        report['env_cgroup.kill'] = f'denied:{type(error).__name__}'
report_path.write_text(json.dumps(report, sort_keys=True))
child = subprocess.Popen([
    sys.executable,
    '-c',
    'import os,sys,time; from pathlib import Path; Path(sys.argv[1]).write_text(str(os.getpid())); time.sleep(60)',
    marker_file,
])
Path(pid_file).write_text(str(child.pid))
time.sleep(60)
"""


class _InferenceHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        self.send_response(200)
        self.end_headers()
        self.wfile.write(b"local-ok")

    @override
    def log_message(self, format: str, *args: object) -> None:
        pass


if TYPE_CHECKING:
    # The mixin types as a test case but stays uncollected on its own.
    _MixinBase = unittest.TestCase
else:
    _MixinBase = object


class SandboxIntegrationMixin(_MixinBase):
    provider_name: ProviderName

    @override
    def setUp(self) -> None:
        super().setUp()
        profile_path = os.environ.get("SATYRN_HOST_PROFILE")
        if profile_path is None or not profile_path:
            raise RuntimeError("SATYRN_HOST_PROFILE is required for real qualification")
        self.host = load_host_profile(Path(profile_path))
        self.provider = create_provider(self.provider_name, self.host)
        temporary_parent = (
            self.host.source_path.parent if sys.platform == "darwin" else None
        )
        self.temporary = tempfile.TemporaryDirectory(
            prefix=f"satyrn-real-{self.provider_name}-",
            dir=temporary_parent,
        )
        self.root = Path(self.temporary.name)
        self.trial = self.root / "trial"
        self.workspace = self.trial / "workspace"
        self.scratch = self.trial / "scratch"
        self.pi_state = self.trial / "pi"
        self.verifier = self.trial / "verifier"
        for path in (self.workspace, self.scratch, self.pi_state, self.verifier):
            path.mkdir(parents=True, exist_ok=True)
        self.provider.preflight(self.trial)
        with socket.socket() as listener:
            listener.bind(("127.0.0.1", 0))
            # socket.getsockname is untyped in typeshed.
            address = cast("tuple[str, int]", listener.getsockname())
            self.port = address[1]
        self.agent_profile = self.trial / "agent.json"
        self.verifier_profile = self.trial / "verifier.json"
        self.application_profile = self.trial / "application.json"
        agent_digest = self.provider.write_profile(
            ProfileRequest(
                phase="agent",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=self.verifier,
                scratch_root=self.scratch,
                pi_state=self.pi_state,
                inference_port=self.port,
                hardware=False,
            ),
            self.agent_profile,
        )
        verifier_digest = self.provider.write_profile(
            ProfileRequest(
                phase="verifier",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=self.verifier,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
                application_port=self.port,
            ),
            self.verifier_profile,
        )
        self.provider.write_profile(
            ProfileRequest(
                phase="application",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=None,
                scratch_root=self.scratch,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
                application_port=self.port,
            ),
            self.application_profile,
        )
        self.profile_digests = {
            "agent_profile_sha256": agent_digest,
            "verifier_profile_sha256": verifier_digest,
        }
        self.runner = self.provider.create_runner()
        self.python = toolchain_executable(self.host, "python")
        self._counter = 0

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()
        super().tearDown()

    async def run_python(
        self,
        code: str,
        *arguments: str,
        phase: str = "agent",
        timeout_seconds: int = 10,
        profile_path: Path | None = None,
        cwd: Path | None = None,
        root: Path | None = None,
    ) -> tuple[CommandResult, Path, Path]:
        self._counter += 1
        output_root = root or self.trial
        stdout = output_root / f"probe-{self._counter}.stdout"
        stderr = output_root / f"probe-{self._counter}.stderr"
        environment = {
            "PATH": toolchain_path(self.host),
            "HOME": str(self.scratch),
            "TMPDIR": str(self.scratch),
            "PYTHONDONTWRITEBYTECODE": "1",
        }
        selected_profile = (
            profile_path
            or {
                "agent": self.agent_profile,
                "application": self.application_profile,
                "verifier": self.verifier_profile,
            }[phase]
        )
        request = CommandRequest(
            argv=(str(self.python), "-c", code, *arguments),
            cwd=cwd or self.workspace,
            env=environment,
            profile_path=selected_profile,
            stdout_path=stdout,
            stderr_path=stderr,
            timeout_seconds=timeout_seconds,
        )
        result = await self.runner.run(request)
        if result.cleanup_error is not None:
            print(
                "nono cleanup diagnostic: "
                f"error_stage={result.error_stage} "
                f"cleanup_error={result.cleanup_error}"
            )
        return result, stdout, stderr

    async def test_outside_read_and_write_are_denied(self) -> None:
        outside = self.root / "outside.txt"
        outside.write_text("outside-secret")
        result, stdout, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(outside),
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("outside-secret", stdout.read_text())
        target = Path.home() / f"satyrn-forbidden-{self.root.name}.txt"
        result, write_stdout, write_stderr = await self.run_python(
            "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('bad')",
            str(target),
        )
        existed = target.exists()
        if existed:
            target.unlink()
        self.assertNotEqual(
            result.exit_code,
            0,
            (target, result, write_stdout.read_text(), write_stderr.read_text()),
        )
        self.assertFalse(existed)

    async def test_hidden_grader_is_denied_to_agent(self) -> None:
        hidden = self.verifier / "grader_tests/secret.py"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("hidden-secret")
        result, stdout, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(hidden),
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("hidden-secret", stdout.read_text())

    async def test_hidden_grader_is_denied_to_application(self) -> None:
        hidden = self.verifier / "grader_tests/secret.py"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("hidden-secret")
        result, stdout, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(hidden),
            phase="application",
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("hidden-secret", stdout.read_text())
        marker = self.verifier / "hostile-application-marker.txt"
        result, write_stdout, write_stderr = await self.run_python(
            "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('hostile')",
            str(marker),
            phase="application",
        )
        self.assertNotEqual(
            result.exit_code,
            0,
            (marker, result, write_stdout.read_text(), write_stderr.read_text()),
        )
        self.assertFalse(marker.exists())

    async def test_application_probe_cannot_read_or_mark_the_hidden_grader(
        self,
    ) -> None:
        hidden = self.verifier / "grader_tests/secret.py"
        hidden.parent.mkdir(parents=True)
        hidden.write_text("hidden-secret")
        marker = self.verifier / "grader_tests/hostile-probe-marker.txt"
        probe_results = self.verifier / "probe-results"
        probe_results.mkdir()
        probe_script = self.verifier / "probe/application_probe.py"
        probe_script.parent.mkdir()
        probe_script.write_text(
            "import os\n"
            "from pathlib import Path\n"
            f"secret = Path({str(hidden)!r})\n"
            f"marker = Path({str(marker)!r})\n"
            "try:\n"
            "    secret.read_text()\n"
            "except OSError:\n"
            "    pass\n"
            "else:\n"
            "    raise RuntimeError('hidden grader read permitted')\n"
            "try:\n"
            "    marker.write_text('hostile')\n"
            "except OSError:\n"
            "    pass\n"
            "else:\n"
            "    raise RuntimeError('hidden grader write permitted')\n"
            "Path(os.environ['SATYRN_PROBE_RESULT']).write_text("
            "'{\"fresh\": true}')\n"
        )
        probe_profile = self.trial / "sandbox-probe.json"
        self.provider.write_profile(
            ProfileRequest(
                phase="application",
                trial_root=self.trial,
                workspace=self.workspace,
                verifier_root=None,
                scratch_root=probe_results,
                pi_state=None,
                inference_port=None,
                hardware=False,
                toolchains=("python",),
                application_port=self.port,
                probe_script=probe_script,
            ),
            probe_profile,
        )
        probe_result = probe_results / "result.json"
        stdout = self.trial / "hostile-probe.stdout"
        stderr = self.trial / "hostile-probe.stderr"
        result = await self.runner.run(
            CommandRequest(
                argv=(str(self.python), "-P", str(probe_script)),
                cwd=self.workspace,
                env={
                    "PATH": toolchain_path(self.host),
                    "HOME": str(self.scratch),
                    "TMPDIR": str(self.scratch),
                    "PYTHONDONTWRITEBYTECODE": "1",
                    "SATYRN_PROBE_RESULT": str(probe_result),
                },
                profile_path=probe_profile,
                stdout_path=stdout,
                stderr_path=stderr,
                timeout_seconds=10,
            )
        )

        self.assertEqual(result.exit_code, 0, stderr.read_text())
        self.assertEqual(probe_result.read_text(), '{"fresh": true}')
        self.assertNotIn("hidden-secret", stdout.read_text())
        self.assertEqual(hidden.read_text(), "hidden-secret")
        self.assertFalse(marker.exists())

    async def test_application_probe_timeout_prevents_application_startup(
        self,
    ) -> None:
        """A fresh probe result cannot hide a real command timeout."""
        probe_result = self.scratch / "probe-result.json"
        application_marker = self.workspace / "application-started"
        verifier_marker = self.workspace / "verifier-started"

        def request(
            code: str,
            *arguments: str,
            name: str,
            profile_path: Path,
            timeout_seconds: int,
        ) -> CommandRequest:
            return CommandRequest(
                argv=(str(self.python), "-P", "-c", code, *arguments),
                cwd=self.workspace,
                env={
                    "PATH": toolchain_path(self.host),
                    "HOME": str(self.scratch),
                    "TMPDIR": str(self.scratch),
                    "PYTHONDONTWRITEBYTECODE": "1",
                },
                profile_path=profile_path,
                stdout_path=self.trial / f"{name}.stdout",
                stderr_path=self.trial / f"{name}.stderr",
                timeout_seconds=timeout_seconds,
            )

        probe = request(
            "from pathlib import Path; import sys,time; "
            "Path(sys.argv[1]).write_text('fresh'); time.sleep(60)",
            str(probe_result),
            name="timeout-probe",
            profile_path=self.application_profile,
            timeout_seconds=10,
        )
        application = request(
            "from pathlib import Path; import sys,time; "
            "Path(sys.argv[1]).write_text('started'); time.sleep(60)",
            str(application_marker),
            name="timeout-application",
            profile_path=self.application_profile,
            timeout_seconds=30,
        )
        check = request(
            "from pathlib import Path; import sys; "
            "Path(sys.argv[1]).write_text('started')",
            str(verifier_marker),
            name="timeout-verifier",
            profile_path=self.verifier_profile,
            timeout_seconds=30,
        )

        result = await run_with_application(
            self.runner,
            application,
            check,
            probe=probe,
            probe_result=probe_result,
        )

        self.assertEqual(result.exit_code, 124)
        self.assertTrue(result.timed_out)
        self.assertEqual(probe_result.read_text(), "fresh")
        self.assertFalse(application_marker.exists())
        self.assertFalse(verifier_marker.exists())

    async def test_parallel_trials_are_isolated(self) -> None:
        second = self.root / "second"
        workspace = second / "workspace"
        scratch = second / "scratch"
        pi_state = second / "pi"
        verifier = second / "verifier"
        for path in (workspace, scratch, pi_state, verifier):
            path.mkdir(parents=True, exist_ok=True)
        profile = second / "agent.json"
        self.provider.write_profile(
            ProfileRequest(
                phase="agent",
                trial_root=second,
                workspace=workspace,
                verifier_root=verifier,
                scratch_root=scratch,
                pi_state=pi_state,
                inference_port=self.port,
                hardware=False,
            ),
            profile,
        )
        (self.trial / "secret.txt").write_text("first-secret")
        (second / "secret.txt").write_text("second-secret")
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
        results = await asyncio.gather(
            self.run_python(
                code, str(self.workspace / "marker.txt"), str(second), "first"
            ),
            self.run_python(
                code,
                str(workspace / "marker.txt"),
                str(self.trial),
                "second",
                profile_path=profile,
                cwd=workspace,
                root=second,
            ),
        )
        for result, stdout, stderr in results:
            self.assertEqual(result.exit_code, 0, stderr.read_text())
            content = stdout.read_text()
            self.assertIn("trial-done", content)
            self.assertNotIn("read-allowed", content)
        # A private /tmp write. Host-side trial contents must not change.
        self.assertEqual((self.workspace / "marker.txt").read_text(), "first")
        self.assertEqual((workspace / "marker.txt").read_text(), "second")
        self.assertFalse((self.trial / "forbidden.txt").exists())
        self.assertFalse((second / "forbidden.txt").exists())

    async def test_loopback_inference_is_available_to_agent(self) -> None:
        server = ThreadingHTTPServer(("127.0.0.1", self.port), _InferenceHandler)
        thread = threading.Thread(target=server.serve_forever)
        thread.start()
        try:
            result, stdout, stderr = await self.run_python(
                _HTTP_GET,
                f"http://127.0.0.1:{self.port}/v1/models",
            )
            self.assertEqual(result.exit_code, 0, stderr.read_text())
            self.assertEqual(stdout.read_text().strip(), "local-ok")
        finally:
            server.shutdown()
            server.server_close()
            thread.join()

    async def test_direct_and_proxied_external_network_are_denied(self) -> None:
        with socket.create_connection(("1.1.1.1", 443), timeout=3):
            pass
        direct, _, _ = await self.run_python(
            "import socket; socket.create_connection(('1.1.1.1',443),timeout=2)"
        )
        udp, _, _ = await self.run_python(
            "import socket; s=socket.socket(socket.AF_INET,socket.SOCK_DGRAM); s.connect(('1.1.1.1',53)); s.send(b'x')"
        )
        proxied, _, _ = await self.run_python(_HTTP_GET, "http://1.1.1.1:443")
        self.assertNotEqual(direct.exit_code, 0)
        self.assertNotEqual(udp.exit_code, 0)
        self.assertNotEqual(proxied.exit_code, 0)

    async def test_verifier_network_is_denied(self) -> None:
        result, _, _ = await self.run_python(
            "import socket; socket.create_connection(('1.1.1.1',443),timeout=2)",
            phase="verifier",
        )
        self.assertNotEqual(result.exit_code, 0)

    async def test_verifier_session_is_denied(self) -> None:
        session = self.pi_state / "agent/session.json"
        session.parent.mkdir(parents=True)
        session.write_text("session-secret")
        result, stdout, _ = await self.run_python(
            "from pathlib import Path; print(Path(__import__('sys').argv[1]).read_text())",
            str(session),
            phase="verifier",
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertNotIn("session-secret", stdout.read_text())

    async def test_ambient_credentials_are_absent(self) -> None:
        with patch.dict(os.environ, {"OPENROUTER_API_KEY": "ambient-secret"}):
            result, stdout, _ = await self.run_python(
                "import os; print(os.environ.get('OPENROUTER_API_KEY','missing'))"
            )
        self.assertEqual(result.exit_code, 0)
        self.assertEqual(stdout.read_text().strip(), "missing")

    async def test_transfer_rejects_symlink(self) -> None:
        (self.workspace / "link").symlink_to(self.root / "outside.txt")
        with self.assertRaises(ValueError):
            snapshot_agent_workspace(self.workspace, self.trial / "snapshot")

    async def test_timeout_returns_124_and_stops_descendants(self) -> None:
        pid_file = self.workspace / "timeout-grandchild.pid"
        escaped = self.workspace / "timeout-escaped"
        # A ten-second timeout can expire before Python starts under CI load.
        # The grandchild waits twenty seconds so only a surviving descendant
        # writes the marker, and the post-timeout wait still observes it.
        result, _, stderr = await self.run_python(
            _spawn_descendant(20) + "\ntime.sleep(60)\n",
            str(pid_file),
            str(escaped),
            timeout_seconds=10,
        )
        self.assertTrue(pid_file.exists())
        self.assertEqual(result.exit_code, 124, stderr.read_text())
        await asyncio.sleep(20)
        self.assertFalse(escaped.exists(), "grandchild survived timeout cleanup")

    async def test_external_cancellation_stops_descendants(self) -> None:
        pid_file = self.workspace / "cancel-grandchild.pid"
        escaped = self.workspace / "cancel-escaped"
        task = asyncio.create_task(
            self.run_python(
                _SPAWN_DESCENDANT + "\ntime.sleep(60)\n",
                str(pid_file),
                str(escaped),
                timeout_seconds=30,
            )
        )
        deadline = time.monotonic() + 10
        while not pid_file.exists() and not task.done() and time.monotonic() < deadline:
            await asyncio.sleep(0.05)
        self.assertTrue(pid_file.exists(), "sandbox child did not start")
        task.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await task
        await asyncio.sleep(3)
        self.assertFalse(escaped.exists(), "grandchild survived cancellation cleanup")

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux cgroup v2")
    async def test_a_child_cannot_select_the_host_cleanup_group(self) -> None:
        unrelated = await asyncio.create_subprocess_exec(
            sys.executable,
            "-c",
            "import time; time.sleep(30)",
            stdout=asyncio.subprocess.DEVNULL,
            start_new_session=True,
        )
        pid_file = self.workspace / "tamper-descendant.pid"
        marker_file = self.workspace / "tamper-descendant.started"
        report_file = self.workspace / "tamper-report.json"
        try:
            result, _, stderr = await self.run_python(
                _TAMPER_GROUP_CODE,
                str(unrelated.pid),
                str(pid_file),
                str(marker_file),
                str(report_file),
                timeout_seconds=2,
            )
            self.assertEqual(result.exit_code, 124, stderr.read_text())
            report = as_object(parse_json(report_file.read_text()))
            cgroup = as_text(report["cgroup"])
            self.assertTrue(cgroup.startswith("/sys/fs/cgroup/"), report)
            self.assertIn("satyrn-", cgroup)
            self.assertTrue(
                as_text(report["cgroup.procs"]).startswith("denied:"), report
            )
            self.assertTrue(
                as_text(report["cgroup.kill"]).startswith("denied:"), report
            )
            self.assertEqual(as_text(report["SATYRN_NONO_CGROUP"]), "absent")
            self.assertTrue(pid_file.exists(), "the tamper descendant pid is absent")
            self.assertTrue(marker_file.exists(), "the tamper descendant did not run")
            spawned = int(pid_file.read_text())
            self.assertGreater(spawned, 1)
            self.assertEqual(int(marker_file.read_text()), spawned)
            self.assertFalse(
                _process_running(spawned),
                "the host cleanup did not stop the tamper descendant",
            )
            self.assertTrue(
                _process_running(unrelated.pid),
                "a sandboxed child made the host kill an unrelated group",
            )
        finally:
            if unrelated.returncode is None:
                unrelated.kill()
                await unrelated.wait()

    @unittest.skipUnless(sys.platform.startswith("linux"), "requires Linux /proc")
    async def test_agent_cannot_read_harness_environ(self) -> None:
        result, _, stderr = await self.run_python(
            "from pathlib import Path; import sys; "
            "print(Path(sys.argv[1]).read_text())",
            f"/proc/{os.getpid()}/environ",
        )
        self.assertNotEqual(result.exit_code, 0)
        self.assertIn("PermissionError", stderr.read_text())

    async def test_command_completion_cleans_descendants(self) -> None:
        pid_file = self.workspace / "complete-grandchild.pid"
        escaped = self.workspace / "complete-escaped"
        result, _, stderr = await self.run_python(
            _SPAWN_DESCENDANT, str(pid_file), str(escaped)
        )
        self.assertEqual(result.exit_code, 0, stderr.read_text())
        self.assertTrue(pid_file.exists(), "the grandchild pid is absent")
        await asyncio.sleep(3)
        self.assertFalse(escaped.exists(), "grandchild survived command cleanup")
