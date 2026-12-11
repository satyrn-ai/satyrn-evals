"""Qualify local Qwen CUDA inference through the real Nono SDK."""

from __future__ import annotations

import argparse
import hashlib
import json
import os
import signal
import socket
import subprocess
import sys
import tempfile
import time
import urllib.error
import urllib.request
from pathlib import Path

from nono_py import ProxyConfig, start_proxy

from nono_support import (
    base_capabilities,
    child_environment,
    descendant_process_groups,
    execute_python,
    signal_process_groups,
)


def sha256_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for block in iter(lambda: stream.read(8 * 1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def health(port: int) -> bool:
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:{port}/health", timeout=1) as response:
            return response.status == 200
    except (OSError, urllib.error.URLError):
        return False


def generate(workspace: Path, scratch: Path, state: Path, proxy, port: int) -> tuple[int, bytes, bytes]:
    caps = base_capabilities(workspace, scratch, state)
    caps.proxy_only(proxy)
    environment = child_environment(scratch, state)
    environment.update(dict(proxy.sandbox_env()))
    environment["NO_PROXY"] = ""
    environment["no_proxy"] = ""
    payload = {
        "model": "qwen3.8-27b",
        "messages": [{"role": "user", "content": "Reply with exactly SATYRN_CUDA_OK"}],
        "temperature": 0,
        "top_p": 1,
        "max_tokens": 64,
        "seed": 1,
        "chat_template_kwargs": {"enable_thinking": False},
    }
    code = """import json,sys,urllib.request
payload = json.loads(sys.argv[1])
request = urllib.request.Request(
    sys.argv[2], data=json.dumps(payload).encode(),
    headers={'Content-Type': 'application/json'}, method='POST',
)
with urllib.request.urlopen(request, timeout=120) as response:
    body = json.loads(response.read())
print(body['choices'][0]['message']['content'].strip())
"""
    result = execute_python(
        caps,
        code,
        json.dumps(payload),
        f"http://127.0.0.1:{port}/v1/chat/completions",
        cwd=workspace,
        env=environment,
        timeout=130,
    )
    return result.exit_code, result.stdout, result.stderr


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("host_profile", type=Path)
    parser.add_argument("output", type=Path)
    args = parser.parse_args()
    host = json.loads(args.host_profile.read_text())
    model = Path(host["model_path"])
    model_digest = sha256_file(model)
    if model_digest != host["model_sha256"]:
        raise RuntimeError("model digest mismatch")
    version = subprocess.run(
        [host["inference_executable"], "--version"],
        text=True,
        stdout=subprocess.PIPE,
        stderr=subprocess.STDOUT,
        check=True,
    ).stdout.strip()
    expected_commit = host["inference_package_revision"].split("+", 1)[1]
    if "9190" not in version or expected_commit[:7] not in version:
        raise RuntimeError(f"inference version mismatch: {version}")
    with socket.socket() as listener:
        listener.bind(("127.0.0.1", 0))
        port = listener.getsockname()[1]
    record = {
        "schema_version": 1,
        "kind": "nono-cuda-qualification",
        "nono_py": "0.16.0",
        "inference_package_revision": host["inference_package_revision"],
        "inference_version": version,
        "model_sha256": model_digest,
        "status": "failed",
    }
    with tempfile.TemporaryDirectory(prefix="satyrn-nono-cuda-") as temporary:
        root = Path(temporary)
        workspace = root / "workspace"
        scratch = root / "scratch"
        state = root / "state"
        for path in (workspace, scratch, state):
            path.mkdir(parents=True)
        worker = subprocess.Popen(
            [sys.executable, str(Path(__file__).with_name("cuda_worker.py")), str(args.host_profile), str(root), str(port)],
            cwd=Path(__file__).parent,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            start_new_session=True,
        )
        groups = set()
        proxy = None
        try:
            deadline = time.monotonic() + 600
            while time.monotonic() < deadline and worker.poll() is None and not health(port):
                time.sleep(0.25)
            if not health(port):
                raise RuntimeError(f"Qwen readiness failed; worker status {worker.poll()}")
            groups = descendant_process_groups(worker.pid)
            proxy = start_proxy(ProxyConfig(allowed_hosts=["127.0.0.1", "localhost"]))
            responses = []
            for _ in range(2):
                exit_code, stdout, stderr = generate(workspace, scratch, state, proxy, port)
                if exit_code != 0:
                    raise RuntimeError(f"sandboxed generation failed: {stderr.decode(errors='replace')[-2000:]}")
                responses.append(stdout.decode().strip())
            record["responses"] = {
                "marker_present": ["SATYRN_CUDA_OK" in value for value in responses],
                "identical": responses[0] == responses[1],
                "sha256": [sha256_bytes(value.encode()) for value in responses],
            }
            if responses[0] != responses[1] or "SATYRN_CUDA_OK" not in responses[0]:
                raise RuntimeError("deterministic response mismatch")
        except Exception as error:
            record["error"] = str(error)
        finally:
            if proxy is not None:
                proxy.shutdown()
            groups = groups or descendant_process_groups(worker.pid)
            signal_process_groups(groups - {worker.pid}, signal.SIGTERM)
            try:
                worker.wait(timeout=10)
            except subprocess.TimeoutExpired:
                signal_process_groups(groups, signal.SIGKILL)
                worker.wait(timeout=5)
            worker.communicate()
        logs = b""
        for name in ("server.stdout.log", "server.stderr.log"):
            path = root / name
            if path.exists():
                logs += path.read_bytes()
        text = logs.decode(errors="replace")
        if debug_path := os.environ.get("SATYRN_NONO_DEBUG_LOG"):
            Path(debug_path).write_bytes(logs)
        offload_lines = [
            line for line in text.splitlines()
            if any(term in line.lower() for term in ("offload", "cuda", "load_tensors", "model buffer"))
        ]
        record["runtime_log_sha256"] = sha256_bytes(logs)
        record["offload_evidence"] = offload_lines[-30:]
        exit_path = root / "server.exit_code"
        record["server_exit_code"] = int(exit_path.read_text()) if exit_path.exists() else None
        passed = (
            "error" not in record
            and record.get("responses", {}).get("identical") is True
            and all(record.get("responses", {}).get("marker_present", []))
            and any("cuda" in line.lower() for line in offload_lines)
            and any("offload" in line.lower() for line in offload_lines)
        )
        record["status"] = "passed" if passed else "failed"
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(record, indent=2) + "\n")
    print(json.dumps(record, indent=2))
    return 0 if record["status"] == "passed" else 1


if __name__ == "__main__":
    raise SystemExit(main())
