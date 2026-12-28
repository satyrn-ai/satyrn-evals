"""Run one launcher inside Nono and write a structured worker result."""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path

from nono_py import AccessMode, ProxyConfig, sandboxed_exec, start_proxy

from satyrn_evals.nono.cgroup import COMMAND_CGROUP_ENV, join_command_cgroup
from satyrn_evals.nono.profile import capabilities_from_profile
from satyrn_evals.runtime.json import JsonValue, read_json
from satyrn_evals.sandbox.fields import require_object, require_string


def _launcher_runtime(scratch: Path) -> Path:
    """Copy the launcher into a scratch package that the sandbox can import."""
    scratch.mkdir(parents=True, exist_ok=True)
    runtime = Path(tempfile.mkdtemp(prefix="nono-runtime-", dir=scratch))
    package = runtime / "satyrn_evals"
    module = package / "nono"
    module.mkdir(parents=True)
    (package / "__init__.py").touch()
    source = Path(__file__).resolve().parent
    for name in ("__init__.py", "launcher.py"):
        shutil.copy2(source / name, module / name)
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
        capabilities = capabilities_from_profile(profile_path, proxy)
        capabilities.allow_file(str(request_path), AccessMode.READ)
        for key in ("stdout_path", "stderr_path"):
            capabilities.allow_file(
                require_string(request.get(key), key), AccessMode.READ_WRITE
            )
        runtime = _launcher_runtime(
            Path(require_string(profile.get("scratch_root"), "scratch_root"))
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
            # The workspace is the cwd, so a safe path keeps it off sys.path
            # and an agent module cannot stand in for the trusted launcher.
            "-P",
            "-m",
            "satyrn_evals.nono.launcher",
            str(request_path),
        ]
        cwd = require_string(request.get("cwd"), "cwd")
        environment_values = list(environment.items())
        enforcement_mode = require_string(
            profile.get("enforcement_mode"), "enforcement_mode"
        )
        if lifecycle_dir is None:
            executed = sandboxed_exec(
                capabilities,
                command,
                cwd=cwd,
                env=environment_values,
                inherit_env=False,
                enforcement_mode=enforcement_mode,
            )
        else:
            executed = sandboxed_exec(
                capabilities,
                command,
                cwd=cwd,
                env=environment_values,
                inherit_env=False,
                enforcement_mode=enforcement_mode,
                lifecycle_dir=lifecycle_dir,
            )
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
