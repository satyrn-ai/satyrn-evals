"""Run one launcher inside Nono and write a structured worker result."""

from __future__ import annotations

import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import TypedDict

from nono_py import AccessMode, ProxyConfig, sandboxed_exec, start_proxy

from satyrn_evals.nono.cgroup import COMMAND_CGROUP_ENV, join_command_cgroup
from satyrn_evals.nono.profile import capabilities_from_profile
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_object, require_string


class _SandboxOptions(TypedDict, total=False):
    """Keyword options that the worker passes to the pinned sandbox."""

    cwd: str
    env: list[tuple[str, str]]
    inherit_env: bool
    enforcement_mode: str
    lifecycle_dir: str


def _launcher_runtime(scratch: Path) -> Path:
    """Copy the launcher into a scratch package that the sandbox can import."""
    scratch.mkdir(parents=True, exist_ok=True)
    runtime = Path(tempfile.mkdtemp(prefix="nono-runtime-", dir=scratch))
    package = runtime / "satyrn_evals"
    module = package / "nono"
    runtime_package = package / "runtime"
    module.mkdir(parents=True)
    runtime_package.mkdir(parents=True)
    (package / "__init__.py").touch()
    source = Path(__file__).resolve().parent
    for name in ("__init__.py", "launcher.py", "capabilities.py"):
        shutil.copy2(source / name, module / name)
    runtime_source = source.parent / "runtime"
    for name in ("__init__.py", "json.py"):
        shutil.copy2(runtime_source / name, runtime_package / name)
    return runtime


def _text(value: JsonValue, field: str) -> str:
    """Return one JSON string, which a declaration may leave empty."""
    if isinstance(value, str):
        return value
    raise ValueError(f"{field} must be a string")


def _text_map(value: JsonValue, field: str) -> dict[str, str]:
    """Return one JSON object whose values are all strings."""
    return {
        key: _text(item, f"{field}.{key}")
        for key, item in require_object(value, field).items()
    }


def _string_list(value: JsonValue, field: str) -> list[str]:
    """Return one JSON array whose values are all strings."""
    if isinstance(value, list):
        return [require_string(item, field) for item in value]
    raise ValueError(f"{field} must be an array")


def _declared_environment(profile: dict[str, JsonValue]) -> dict[str, str]:
    """Return the environment that the trusted declaration adds."""
    declared = profile.get("environment")
    if declared is None:
        return {}
    return _text_map(declared, "environment")


def _lifecycle_dir(request: dict[str, JsonValue]) -> str | None:
    """Return the real lifecycle path when the request declares one."""
    if "lifecycle_dir" not in request:
        return None
    return os.path.realpath(require_string(request["lifecycle_dir"], "lifecycle_dir"))


def _run_launcher(command: list[str], cwd: str, environment: dict[str, str]) -> int:
    """Start the trusted launcher and wait for the exec'd command."""
    completed = subprocess.run(  # noqa: S603 - the worker builds the trusted argv
        command,
        cwd=cwd,
        env=environment,
        check=False,
        stdin=subprocess.DEVNULL,
        stdout=subprocess.DEVNULL,
        stderr=subprocess.DEVNULL,
    )
    return completed.returncode


def _launcher_failure(result_path: Path) -> dict[str, JsonValue] | None:
    """Read the launcher failure record, if the launcher wrote one."""
    error_path = result_path.with_name("launcher-error.json")
    try:
        raw = read_json(error_path)
    except FileNotFoundError, json.JSONDecodeError:
        return None
    if not isinstance(raw, dict):
        return {
            "exit_code": 125,
            "error_stage": "sandbox",
            "error": "launcher error record must be an object",
        }
    error = raw.get("error")
    stage = raw.get("stage")
    if stage != "sandbox":
        return {
            "exit_code": 125,
            "error_stage": "workspace",
            "error": str(error) if error is not None else "launcher failed",
        }
    return {
        "exit_code": 125,
        "error_stage": "sandbox",
        "error": str(error) if error is not None else "launcher sandbox failure",
    }


def _linux_sandbox_environment(
    declared: dict[str, str],
    profile: dict[str, JsonValue],
    proxy: object,
    runtime: Path,
) -> dict[str, str]:
    """Return the launcher environment for the Linux sandbox-apply path."""
    environment = dict(declared)
    environment.update(_declared_environment(profile))
    if proxy is not None:
        environment.update(proxy.sandbox_env())
    environment["NO_PROXY"] = ""
    environment["no_proxy"] = ""
    environment["SATYRN_NONO_LAUNCHER_APPLY_SANDBOX"] = "1"
    pythonpath = [str(runtime)]
    if bool(declared.get("PYTHONPATH")):
        pythonpath.append(declared["PYTHONPATH"])
    environment["PYTHONPATH"] = os.pathsep.join(pythonpath)
    return environment


def _execute(request_path: Path) -> dict[str, JsonValue]:
    request = require_object(read_json(request_path), "worker request")
    profile_path = Path(require_string(request.get("profile_path"), "profile_path"))
    profile = require_object(read_json(profile_path), "profile")
    network = require_object(profile.get("network"), "network")
    declared = _text_map(request.get("env"), "env")
    lifecycle_dir = _lifecycle_dir(request)
    proxy = None
    stage = "sandbox"
    result: dict[str, JsonValue] = {"exit_code": 125}
    result_path = Path(require_string(request.get("result_path"), "result_path"))
    try:
        if network.get("mode") == "proxy_only":
            stage = "proxy"
            proxy = start_proxy(
                ProxyConfig(
                    allowed_hosts=_string_list(
                        network.get("allowed_hosts"), "network.allowed_hosts"
                    )
                )
            )
        stage = "sandbox"
        runtime = _launcher_runtime(
            Path(require_string(profile.get("scratch_root"), "scratch_root"))
        )
        if platform.system() == "Linux":
            environment = _linux_sandbox_environment(declared, profile, proxy, runtime)
            command = [
                sys.executable,
                "-P",
                "-m",
                "satyrn_evals.nono.launcher",
                str(request_path),
            ]
            if proxy is not None:
                command.append(str(proxy.port))
            exit_code = _run_launcher(
                command=command,
                cwd=require_string(request.get("cwd"), "cwd"),
                environment=environment,
            )
            failure = _launcher_failure(result_path)
            result = failure or {"exit_code": exit_code}
        else:
            capabilities = capabilities_from_profile(profile_path, proxy)
            capabilities.allow_file(str(request_path), AccessMode.READ)
            for key in ("stdout_path", "stderr_path"):
                capabilities.allow_file(
                    require_string(request.get(key), key), AccessMode.READ_WRITE
                )
            environment = dict(declared)
            environment.update(_declared_environment(profile))
            if proxy is not None:
                environment.update(proxy.sandbox_env())
            environment["NO_PROXY"] = ""
            environment["no_proxy"] = ""
            pythonpath = [str(runtime)]
            if bool(declared.get("PYTHONPATH")):
                pythonpath.append(declared["PYTHONPATH"])
            environment["PYTHONPATH"] = os.pathsep.join(pythonpath)
            command = [
                sys.executable,
                "-P",
                "-m",
                "satyrn_evals.nono.launcher",
                str(request_path),
            ]
            options: _SandboxOptions = {
                "cwd": require_string(request.get("cwd"), "cwd"),
                "env": list(environment.items()),
                "inherit_env": False,
                "enforcement_mode": require_string(
                    profile.get("enforcement_mode"), "enforcement_mode"
                ),
            }
            if lifecycle_dir is not None:
                options["lifecycle_dir"] = lifecycle_dir
            executed = sandboxed_exec(capabilities, command, **options)
            result = {"exit_code": executed.exit_code}
    except Exception as error:  # noqa: BLE001 - the worker records every failure
        result = {
            "exit_code": 125,
            "error_stage": stage,
            "error": str(error),
        }
    finally:
        if proxy is not None:
            try:
                proxy.shutdown()
            except Exception as error:  # noqa: BLE001 - shutdown failure is a result
                result = {
                    "exit_code": 125,
                    "error_stage": "proxy",
                    "error": str(error),
                }
    return result


def _write_result(request_path: Path, result: dict[str, JsonValue]) -> None:
    request = require_object(read_json(request_path), "worker request")
    result_path = Path(require_string(request.get("result_path"), "result_path"))
    result_path.parent.mkdir(parents=True, exist_ok=True)
    result_path.write_text(json.dumps(result, sort_keys=True) + "\n")


def execute(request_path: Path) -> dict[str, JsonValue]:
    """Run the request and write the structured result that the runner reads."""
    result = _execute(request_path)
    _write_result(request_path, result)
    return result


def main(request_path: Path) -> None:
    """Join the host-owned cgroup before the worker can start any child."""
    cgroup = os.environ.get(COMMAND_CGROUP_ENV)
    if cgroup is not None and bool(cgroup):
        try:
            join_command_cgroup(Path(cgroup))
        except OSError as error:
            _write_result(
                request_path,
                {
                    "exit_code": 125,
                    "error_stage": "worker",
                    "error": f"cannot join the command cgroup: {error}",
                },
            )
            return
    execute(request_path)


if __name__ == "__main__":
    main(Path(sys.argv[1]))
