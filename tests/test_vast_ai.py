"""Prove Vast AI response parsing and retained instance state."""

from __future__ import annotations

import fcntl
import json
import stat
import subprocess
from pathlib import Path

import pytest

from satyrn_evals import vast_ai
from satyrn_evals.vast_ai import (
    InstanceState,
    default_state_file,
    parse_created_instance,
    parse_instances,
    read_state,
    write_state,
)


def _instance_payload() -> dict[str, object]:
    return {
        "id": 42,
        "actual_status": "running",
        "intended_status": "running",
        "public_ipaddr": "203.0.113.10",
        "gpu_name": "RTX 3090",
        "num_gpus": 1,
        "ports": {
            "22/tcp": [
                {"HostIp": "0.0.0.0", "HostPort": "41234"},
                {"HostIp": "::", "HostPort": "41234"},
            ]
        },
    }


def test_parse_created_instance_accepts_new_contract() -> None:
    payload = json.dumps({"success": True, "new_contract": 42})

    assert parse_created_instance(payload) == 42


def test_parse_created_instance_rejects_missing_id() -> None:
    with pytest.raises(ValueError, match="instance ID"):
        parse_created_instance('{"success": true}')


def test_parse_instances_accepts_list_and_wrapper() -> None:
    payload = _instance_payload()

    from_list = parse_instances(json.dumps([payload]))
    from_wrapper = parse_instances(json.dumps({"instances": [payload]}))

    assert from_list == from_wrapper
    assert len(from_list) == 1
    assert from_list[0].instance_id == 42
    assert from_list[0].status == "running"


def test_parse_instances_reads_direct_ssh_port() -> None:
    state = parse_instances(json.dumps([_instance_payload()]))[0]

    assert state.public_ip == "203.0.113.10"
    assert state.ssh_port == 41234


def test_state_round_trip_uses_private_permissions(tmp_path: Path) -> None:
    path = tmp_path / "nested" / "vast-ai.json"
    expected = InstanceState(
        instance_id=42,
        status="running",
        public_ip="203.0.113.10",
        ssh_port=41234,
    )

    write_state(path, expected)

    assert read_state(path) == expected
    assert stat.S_IMODE(path.stat().st_mode) == 0o600


def test_default_state_file_obeys_xdg_state_home() -> None:
    assert default_state_file({"XDG_STATE_HOME": "/tmp/state"}) == Path(
        "/tmp/state/satyrn-evals/vast-ai.json"
    )
    assert default_state_file({"HOME": "/home/agent"}) == Path(
        "/home/agent/.local/state/satyrn-evals/vast-ai.json"
    )


def _running_instance_payload(status: str = "running") -> str:
    payload = _instance_payload()
    payload["actual_status"] = status
    payload["intended_status"] = "running" if status == "running" else "stopped"
    return json.dumps([payload])


_SSH_PUBLIC_KEY = "ssh-ed25519 AAAATEST satyrn-evals"


def _fake_processes(
    monkeypatch: pytest.MonkeyPatch,
    responses: list[str],
    *,
    fail_remote_mode: str | None = None,
    registered_public_key: str | None = None,
    fail_ssh_key_registration: bool = False,
) -> tuple[list[list[str]], list[tuple[list[str], Path | None]]]:
    captures: list[list[str]] = []
    commands: list[tuple[list[str], Path | None]] = []
    registered_keys = (
        set() if registered_public_key is None else {registered_public_key}
    )

    def capture(command: list[str], *, timeout: float | None = None) -> str:
        captures.append(command)
        if command == ["vastai", "show", "ssh-keys", "--raw"]:
            return json.dumps([{"public_key": key} for key in registered_keys])
        if not responses:
            raise AssertionError(f"Unexpected capture command: {command}")
        return responses.pop(0)

    def run(
        command: list[str],
        *,
        input_path: Path | None = None,
        quiet: bool = False,
        check: bool = True,
        timeout: float | None = None,
    ) -> int:
        assert isinstance(quiet, bool)
        assert isinstance(check, bool)
        commands.append((command, input_path))
        if command[0] == "ssh-keygen":
            private_key = Path(command[command.index("-f") + 1])
            private_key.write_text("private test key", encoding="utf-8")
            private_key.chmod(0o600)
            Path(f"{private_key}.pub").write_text(
                f"{_SSH_PUBLIC_KEY}\n", encoding="utf-8"
            )
        if (
            command[:3]
            == [
                "vastai",
                "create",
                "ssh-key",
            ]
            and not fail_ssh_key_registration
        ):
            registered_keys.add(command[3])
        if fail_remote_mode is not None and command[-1] == (
            f"bash -s -- {fail_remote_mode}"
        ):
            raise subprocess.CalledProcessError(1, command)
        return 0

    monkeypatch.setattr(vast_ai, "_capture", capture)
    monkeypatch.setattr(vast_ai, "_run", run)
    monkeypatch.setattr(
        vast_ai, "_probe_ssh", lambda state, private_key, *, timeout=None: True
    )
    monkeypatch.setattr(vast_ai, "_sleep", lambda seconds: None)
    return captures, commands


def test_offers_uses_vm_compatible_query(monkeypatch: pytest.MonkeyPatch) -> None:
    _captures, commands = _fake_processes(monkeypatch, [])

    assert vast_ai.main(["offers"]) == 0

    assert commands == [
        (
            [
                "vastai",
                "search",
                "offers",
                (
                    "gpu_name=RTX_3090 num_gpus=1 vms_enabled=true "
                    "cuda_max_good>=13.5 disk_space>=130 direct_port_count>0 "
                    "rentable=true"
                ),
            ],
            None,
        )
    ]


def test_up_refuses_existing_state(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    write_state(path, InstanceState(instance_id=42))
    _fake_processes(monkeypatch, [])

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert "already exists" in capsys.readouterr().err
    assert read_state(path).instance_id == 42


def test_up_refuses_when_state_lock_is_held(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    lock_path = Path(f"{path}.lock")
    captures, _commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
    )

    with lock_path.open("a") as lock:
        fcntl.flock(lock.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
        exit_code = vast_ai.main(
            ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
        )

    assert exit_code == 1
    assert captures == []
    assert "in use" in capsys.readouterr().err


def test_up_generates_registers_and_uses_dedicated_ssh_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "6"]
    )

    assert exit_code == 0
    private_key = tmp_path / "state-id_ed25519"
    assert captures[0] == ["vastai", "show", "ssh-keys", "--raw"]
    assert captures[1] == ["vastai", "show", "ssh-keys", "--raw"]
    assert captures[2] == [
        "vastai",
        "create",
        "instance",
        "99",
        "--template_hash",
        "a2635cc5240d14343d426439238a152a",
        "--disk",
        "130",
        "--label",
        "satyrn-evals",
        "--raw",
    ]
    assert captures[3] == ["vastai", "show", "instances", "--raw"]
    assert commands[0][0] == [
        "ssh-keygen",
        "-q",
        "-t",
        "ed25519",
        "-f",
        str(private_key),
        "-N",
        "",
        "-C",
        "satyrn-evals",
    ]
    assert commands[1][0] == [
        "vastai",
        "create",
        "ssh-key",
        _SSH_PUBLIC_KEY,
        "-y",
    ]
    remote_commands = commands[2:]
    assert [command[-1] for command, _input in remote_commands] == [
        "bash -s -- setup",
        "bash -s -- run --runs 6",
    ]
    assert all(
        command[1:3] == ["-i", str(private_key)] and "IdentitiesOnly=yes" in command
        for command, _input in remote_commands
    )
    assert all(
        input_path is not None and input_path.name == "vast_ai_remote.sh"
        for _command, input_path in remote_commands
    )
    assert stat.S_IMODE(private_key.stat().st_mode) == 0o600
    assert read_state(path).public_ip == "203.0.113.10"


def test_up_stops_when_vast_ai_does_not_register_ssh_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    captures, _commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
        fail_ssh_key_registration=True,
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert captures == [
        ["vastai", "show", "ssh-keys", "--raw"],
        ["vastai", "show", "ssh-keys", "--raw"],
    ]
    assert "did not register" in capsys.readouterr().err


def test_up_replaces_stale_path_registration_with_public_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    public_key = tmp_path / "state-id_ed25519.pub"
    captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
        registered_public_key=str(public_key),
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 0
    assert captures[:2] == [
        ["vastai", "show", "ssh-keys", "--raw"],
        ["vastai", "show", "ssh-keys", "--raw"],
    ]
    registrations = [
        command
        for command, _input in commands
        if command[:3] == ["vastai", "create", "ssh-key"]
    ]
    assert registrations == [["vastai", "create", "ssh-key", _SSH_PUBLIC_KEY, "-y"]]


@pytest.mark.parametrize("contents", ["", "not a public key"])
def test_up_rejects_invalid_public_key_contents(
    contents: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "state.json"
    private_key = tmp_path / "state-id_ed25519"
    public_key = Path(f"{private_key}.pub")
    private_key.write_text("private test key", encoding="utf-8")
    public_key.write_text(contents, encoding="utf-8")
    captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert captures == [["vastai", "show", "ssh-keys", "--raw"]]
    assert all(
        command[:3] != ["vastai", "create", "ssh-key"] for command, _ in commands
    )
    assert all(
        command[:3] != ["vastai", "create", "instance"] for command, _ in commands
    )
    assert "invalid public key" in capsys.readouterr().err.lower()


def test_up_reuses_registered_dedicated_ssh_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    private_key = tmp_path / "state-id_ed25519"
    public_key = Path(f"{private_key}.pub")
    private_key.write_text("existing private key", encoding="utf-8")
    private_key.chmod(0o600)
    public_key.write_text(f"{_SSH_PUBLIC_KEY}\n", encoding="utf-8")
    captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
        registered_public_key=_SSH_PUBLIC_KEY,
    )

    assert (
        vast_ai.main(
            ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
        )
        == 0
    )

    assert captures[0] == ["vastai", "show", "ssh-keys", "--raw"]
    assert all(command[0] != "ssh-keygen" for command, _input in commands)
    assert all(
        command[:3] != ["vastai", "create", "ssh-key"] for command, _ in commands
    )


@pytest.mark.parametrize("incomplete_side", ["private", "public"])
def test_up_rejects_incomplete_dedicated_ssh_key_pair(
    incomplete_side: str,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    path = tmp_path / "state.json"
    private_key = tmp_path / "state-id_ed25519"
    public_key = Path(f"{private_key}.pub")
    existing = private_key if incomplete_side == "private" else public_key
    existing.write_text("incomplete pair", encoding="utf-8")
    captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert captures == []
    assert commands == []
    assert "incomplete" in capsys.readouterr().err.lower()
    assert existing.read_text(encoding="utf-8") == "incomplete pair"


def test_up_reports_direct_stop_when_initial_state_write_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    captures, commands = _fake_processes(
        monkeypatch, ['{"success": true, "new_contract": 42}']
    )

    def fail_write(path: Path, state: InstanceState) -> None:
        raise OSError("disk full")

    monkeypatch.setattr(vast_ai, "write_state", fail_write)

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert len(captures) == 3
    assert all(command[:3] != ["vastai", "stop", "instance"] for command, _ in commands)
    error = capsys.readouterr().err
    assert "disk full" in error
    assert "vastai stop instance 42" in error


def test_up_preserves_state_when_remote_setup_fails(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    _captures, commands = _fake_processes(
        monkeypatch,
        ['{"success": true, "new_contract": 42}', _running_instance_payload()],
        fail_remote_mode="setup",
    )

    exit_code = vast_ai.main(
        ["--state-file", str(path), "up", "--offer-id", "99", "--runs", "1"]
    )

    assert exit_code == 1
    assert read_state(path).instance_id == 42
    error = capsys.readouterr().err
    assert "42" in error
    assert "stop" in error
    assert all(command[:3] != ["vastai", "stop", "instance"] for command, _ in commands)


def test_run_rejects_missing_dedicated_private_key(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    path = tmp_path / "state.json"
    write_state(path, InstanceState(instance_id=42, status="exited"))
    captures, commands = _fake_processes(
        monkeypatch,
        [_running_instance_payload("exited"), _running_instance_payload()],
    )

    exit_code = vast_ai.main(["--state-file", str(path), "run", "--runs", "2"])

    assert exit_code == 1
    assert captures == []
    assert commands == []
    assert "private key" in capsys.readouterr().err.lower()


def test_run_starts_stopped_instance_before_remote_trial(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    write_state(path, InstanceState(instance_id=42, status="exited"))
    private_key = tmp_path / "state-id_ed25519"
    private_key.write_text("private test key", encoding="utf-8")
    private_key.chmod(0o600)
    _captures, commands = _fake_processes(
        monkeypatch,
        [_running_instance_payload("exited"), _running_instance_payload()],
    )

    assert vast_ai.main(["--state-file", str(path), "run", "--runs", "2"]) == 0

    assert commands[0][0] == ["vastai", "start", "instance", "42"]
    assert commands[1][0][-1] == "bash -s -- run --runs 2"
    assert read_state(path).status == "running"


def test_ssh_wait_enforces_twenty_minute_deadline(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    clock = [0.0]
    capture_timeouts: list[float | None] = []
    probe_timeouts: list[float | None] = []
    sleeps: list[float] = []

    def capture(command: list[str], *, timeout: float | None = None) -> str:
        assert command == ["vastai", "show", "instances", "--raw"]
        capture_timeouts.append(timeout)
        clock[0] += 5
        return _running_instance_payload()

    def probe(
        state: InstanceState, private_key: Path, *, timeout: float | None = None
    ) -> bool:
        assert state.instance_id == 42
        assert private_key == tmp_path / "state-id_ed25519"
        probe_timeouts.append(timeout)
        clock[0] += 15
        return False

    def sleep(seconds: float) -> None:
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr(vast_ai.time, "monotonic", lambda: clock[0])
    monkeypatch.setattr(vast_ai, "_capture", capture)
    monkeypatch.setattr(vast_ai, "_probe_ssh", probe)
    monkeypatch.setattr(vast_ai, "_sleep", sleep)

    with pytest.raises(TimeoutError, match="20 minutes"):
        vast_ai._wait_for_ssh(42, tmp_path / "state-id_ed25519")

    assert clock[0] == 1200
    assert all(
        timeout is not None and 0 < timeout <= 30 for timeout in capture_timeouts
    )
    assert all(timeout is not None and 0 < timeout <= 15 for timeout in probe_timeouts)
    assert len(sleeps) == 40
    assert all(0 < seconds <= 10 for seconds in sleeps)


def test_stop_uses_retained_instance(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    path = tmp_path / "state.json"
    write_state(path, InstanceState(instance_id=42))
    _captures, commands = _fake_processes(monkeypatch, [])

    assert vast_ai.main(["--state-file", str(path), "stop"]) == 0

    assert commands == [(["vastai", "stop", "instance", "42"], None)]
    assert read_state(path).instance_id == 42


def test_runs_rejects_zero() -> None:
    with pytest.raises(SystemExit, match="2"):
        vast_ai.main(["up", "--offer-id", "99", "--runs", "0"])
