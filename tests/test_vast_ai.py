"""Prove Vast AI response parsing and retained instance state."""

from __future__ import annotations

import json
import stat
from pathlib import Path

import pytest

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
