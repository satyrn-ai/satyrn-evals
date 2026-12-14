"""Run local Qwen hardware qualification through a sandboxed agent."""

from __future__ import annotations

import json
import os
import platform
import socket
import subprocess
import tempfile
import uuid
from pathlib import Path
from typing import TYPE_CHECKING, cast

from satyrn_evals.sandbox.evidence import sha256, write_qualification
from satyrn_evals.sandbox.inference import LocalQwenServer
from satyrn_evals.sandbox.process import CommandRequest, CommandResult, ProcessRunner
from satyrn_evals.sandbox.profile import ProfileRequest
from satyrn_evals.sandbox.provider import create_provider

if TYPE_CHECKING:
    from satyrn_evals.runtime.json import JsonValue
    from satyrn_evals.sandbox.contract import HostProfile, ProviderName


def _port() -> int:
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        # socket.getsockname is untyped in typeshed.
        address = cast("tuple[str, int]", listener.getsockname())
    return address[1]


async def _probe(  # noqa: PLR0913, PLR0917 - one probe names its runner and paths
    runner: ProcessRunner,
    python: Path,
    profile: Path,
    root: Path,
    name: str,
    code: str,
    *arguments: str,
    timeout_seconds: int = 10,
) -> tuple[CommandResult, Path, Path]:
    stdout = root / f"{name}.stdout"
    stderr = root / f"{name}.stderr"
    request = CommandRequest(
        argv=(str(python), "-c", code, *arguments),
        cwd=root,
        env={
            "PATH": os.pathsep.join(
                [
                    str(python.parent),
                    "/run/current-system/sw/bin",
                    "/usr/bin:/bin",
                ]
            ),
            "HOME": str(root),
            "TMPDIR": str(root),
            "PYTHONDONTWRITEBYTECODE": "1",
        },
        profile_path=profile,
        stdout_path=stdout,
        stderr_path=stderr,
        timeout_seconds=timeout_seconds,
    )
    result = await runner.run(request)
    return result, stdout, stderr


_GENERATION = """import base64,http.client,json,os,sys
from urllib.parse import unquote,urlsplit
url=sys.argv[1]
payload=json.loads(sys.argv[2])
proxy=os.environ.get('HTTP_PROXY')
headers={'Content-Type':'application/json'}
if proxy:
    parsed=urlsplit(proxy)
    connection=http.client.HTTPConnection(parsed.hostname,parsed.port,timeout=120)
    target=url
    credentials=f'{unquote(parsed.username or "")}:{unquote(parsed.password or "")}'
    encoded=base64.b64encode(credentials.encode()).decode()
    headers['Proxy-Authorization']='Basic ' + encoded
else:
    parsed=urlsplit(url)
    connection=http.client.HTTPConnection(parsed.hostname,parsed.port,timeout=120)
    target=parsed.path
connection.request('POST', target, body=json.dumps(payload), headers=headers)
response=connection.getresponse()
if response.status != 200:
    raise RuntimeError(f'HTTP {response.status}: {response.read()[:500]!r}')
body=json.load(response)
print(body['choices'][0]['message']['content'].strip())
"""


def _hardware_evidence() -> tuple[bool, str]:
    system = platform.system()
    if system == "Linux":
        gpu = subprocess.check_output(
            [  # noqa: S607 - nvidia-smi is a host tool
                "nvidia-smi",
                "--query-gpu=name",
                "--format=csv,noheader",
            ],
            text=True,
            timeout=10,
        ).strip()
        return "RTX 3090" in gpu, gpu
    if system == "Darwin":
        return True, platform.machine()
    return False, f"unsupported platform {system}"


def _all_passed(records: list[JsonValue]) -> bool:
    """Report whether every recorded behavior passed."""
    return bool(records) and all(
        isinstance(record, dict) and record.get("status") == "passed"
        for record in records
    )


async def qualify_hardware(  # noqa: PLR0915 - one qualification records in order
    provider_name: ProviderName,
    host: HostProfile,
    host_path: Path,
    output: Path,
) -> int:
    provider = create_provider(provider_name, host)
    records: list[JsonValue] = []
    profiles: dict[str, str] = {}
    server: LocalQwenServer | None = None
    with tempfile.TemporaryDirectory(
        prefix=f"satyrn-{provider_name}-hardware-"
    ) as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        scratch = root / "scratch"
        pi_state = root / "pi"
        verifier = root / "verifier"
        for path in (workspace, scratch, pi_state, verifier):
            path.mkdir(parents=True)
        port = _port()
        agent_profile = root / "agent.json"
        inference_profile = root / "inference.json"
        runtime_log = root / "inference.stderr.log"
        try:
            provider.preflight()
            profiles["agent_profile_sha256"] = provider.write_profile(
                ProfileRequest(
                    phase="agent",
                    trial_root=root,
                    workspace=workspace,
                    verifier_root=verifier,
                    scratch_root=scratch,
                    pi_state=pi_state,
                    inference_port=port,
                    hardware=False,
                ),
                agent_profile,
            )
            profiles["inference_profile_sha256"] = provider.write_profile(
                ProfileRequest(
                    phase="inference",
                    trial_root=root,
                    workspace=workspace,
                    verifier_root=verifier,
                    scratch_root=scratch,
                    pi_state=None,
                    inference_port=port,
                    hardware=True,
                ),
                inference_profile,
            )
            runner = provider.create_runner()
            server = await LocalQwenServer.start(
                host,
                runner,
                inference_profile,
                root,
                port,
                ready_timeout_seconds=600,
            )
            supported, hardware_name = _hardware_evidence()
            offload = server.offload_evidence
            accelerator = "cuda" if platform.system() == "Linux" else "metal"
            passed = (
                supported
                and accelerator in offload.lower()
                and "offload" in offload.lower()
            )
            records.append(
                {
                    "kind": f"{accelerator}-startup",
                    "behavior": "local model starts with required hardware offload",
                    "status": "passed" if passed else "failed",
                    "expected": "RTX 3090 CUDA offload"
                    if accelerator == "cuda"
                    else "Metal offload",
                    "observed": f"{hardware_name}; {offload[:1000]}",
                    "raw_artifact_sha256": sha256(runtime_log.read_bytes()),
                }
            )
            if not passed:
                raise RuntimeError(  # noqa: TRY301 - the sequence reports one fault
                    "required hardware offload was not established"
                )

            message: dict[str, JsonValue] = {
                "role": "user",
                "content": "Reply with exactly SATYRN_CUDA_OK",
            }
            messages: list[JsonValue] = [message]
            template_kwargs: dict[str, JsonValue] = {"enable_thinking": False}
            payload: dict[str, JsonValue] = {
                "model": "qwen3.8-27b",
                "messages": messages,
                "temperature": 0,
                "top_p": 1,
                "max_tokens": 64,
                "seed": 1,
                "chat_template_kwargs": template_kwargs,
            }
            python = next(
                path
                for path in host.toolchain_paths["python"]
                if path.is_file() and os.access(path, os.X_OK)
            )
            responses: list[str] = []
            generation_hashes: list[JsonValue] = []
            for index in range(2):
                result, stdout, stderr = await _probe(
                    runner,
                    python,
                    agent_profile,
                    root,
                    f"generation-{index}",
                    _GENERATION,
                    server.endpoint + "/chat/completions",
                    json.dumps(payload),
                    timeout_seconds=150,
                )
                if result.exit_code != 0:
                    raise RuntimeError(  # noqa: TRY301 - the sequence reports one fault
                        f"sandboxed generation failed: {stderr.read_text()[-500:]}"
                    )
                responses.append(stdout.read_text().strip())
                generation_hashes.append(sha256(stdout.read_bytes()))
            passed = responses[0] == responses[1] and responses[0] == "SATYRN_CUDA_OK"
            response_hashes: list[JsonValue] = [
                sha256(value.encode()) for value in responses
            ]
            records.append(
                {
                    "kind": f"{accelerator}-generation",
                    "behavior": "deterministic generation through agent sandbox",
                    "status": "passed" if passed else "failed",
                    "expected": "two identical SATYRN_CUDA_OK responses",
                    "observed": "identical marker responses"
                    if passed
                    else "marker mismatch",
                    "response_sha256": response_hashes,
                    "raw_artifact_sha256": generation_hashes,
                }
            )
            if not passed:
                raise RuntimeError(  # noqa: TRY301 - the sequence reports one fault
                    "deterministic generation marker mismatch"
                )

            with socket.create_connection(("1.1.1.1", 443), timeout=3):
                pass
            external, _, network_stderr = await _probe(
                runner,
                python,
                agent_profile,
                root,
                "external-network",
                "import socket; socket.create_connection(('1.1.1.1',443),timeout=2)",
            )
            records.append(
                {
                    "kind": f"{accelerator}-network-denial",
                    "behavior": "external network denied during inference",
                    "status": "passed" if external.exit_code != 0 else "failed",
                    "expected": "nonzero agent command exit after positive host check",
                    "observed": f"exit {external.exit_code}",
                    "raw_artifact_sha256": sha256(network_stderr.read_bytes()),
                }
            )
            target = Path.home() / f"satyrn-cuda-forbidden-{uuid.uuid4().hex}"
            outside, _, write_stderr = await _probe(
                runner,
                python,
                agent_profile,
                root,
                "outside-write",
                "from pathlib import Path; Path(__import__('sys').argv[1]).write_text('bad')",
                str(target),
            )
            existed = target.exists()
            if existed:
                target.unlink()
            passed = outside.exit_code != 0 and not existed
            records.append(
                {
                    "kind": f"{accelerator}-outside-write-denial",
                    "behavior": "outside host write denied during inference",
                    "status": "passed" if passed else "failed",
                    "expected": "nonzero exit and no host file",
                    "observed": f"exit {outside.exit_code}, host file absent: {not existed}",
                    "raw_artifact_sha256": sha256(write_stderr.read_bytes()),
                }
            )
        except Exception as error:  # noqa: BLE001 - every fault is one record
            records.append(
                {
                    "kind": f"{provider_name}-hardware-error",
                    "behavior": "hardware qualification",
                    "status": "failed",
                    "expected": "all hardware behaviors pass",
                    "observed": f"{type(error).__name__}: {str(error)[:500]}",
                    "raw_artifact_sha256": sha256(runtime_log.read_bytes())
                    if runtime_log.exists()
                    else None,
                }
            )
        finally:
            cleanup_error = None
            if server is not None:
                try:
                    await server.close()
                except Exception as error:  # noqa: BLE001 - cleanup records the fault
                    cleanup_error = str(error)[:500]
            with socket.socket() as probe:
                occupied = probe.connect_ex(("127.0.0.1", port)) == 0
            passed = cleanup_error is None and not occupied
            records.append(
                {
                    "kind": f"{provider_name}-hardware-cleanup",
                    "behavior": "inference process exits and loopback port closes",
                    "status": "passed" if passed else "failed",
                    "expected": "closed port and no cleanup error",
                    "observed": cleanup_error
                    or ("port open" if occupied else "port closed"),
                    "raw_artifact_sha256": sha256(runtime_log.read_bytes())
                    if runtime_log.exists()
                    else None,
                }
            )
    kind = "cuda-qwen" if platform.system() == "Linux" else "metal-qwen"
    write_qualification(
        output, kind, provider_name, provider, host, host_path, records, profiles
    )
    return 0 if _all_passed(records) else 1
