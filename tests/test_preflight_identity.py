"""Prove preflight identity comes from the qualified case and loaded settings."""

from __future__ import annotations

import hashlib
import json
from pathlib import Path
from typing import cast

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.cli import main
from satyrn_evals.runtime.attempt import prepare_attempt
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.sandbox.agent import SATYRN_AGENT_PAX, select_agent
from satyrn_evals.sandbox.model_profile import load_model_profile
from tests.cases.conftest import write_case


def _write_model_profile(path: Path, weights: Path) -> Path:
    if not weights.exists():
        weights.write_bytes(b"model")
    path.write_text(
        json.dumps(
            {
                "schema_version": 1,
                "model": {
                    "id": "other-model",
                    "path": str(weights),
                    "sha256": hashlib.sha256(weights.read_bytes()).hexdigest(),
                    "context_window": 65536,
                    "max_output_tokens": 8192,
                    "seed": 9,
                    "temperature": 0.7,
                    "top_p": 0.9,
                },
            }
        )
        + "\n"
    )
    return path


def test_preflight_identity_matches_the_trial_identity(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    temporary_case = write_case(root)
    monkeypatch.chdir(root)
    model_path = _write_model_profile(tmp_path / "model.json", tmp_path / "model.gguf")

    exit_code = main(
        [
            "preflight-identity",
            "--case",
            temporary_case.entry.id,
            "--model-profile",
            str(model_path),
            "--agent",
            SATYRN_AGENT_PAX.name,
            "--arm",
            "E-04 Pax",
            "--tool-allowlist",
            "read_file,write_file,edit_file,run_command",
        ]
    )

    assert exit_code == 0
    payload = cast("dict[str, object]", json.loads(capsys.readouterr().out))
    registry = Registry.load(root)
    case = load_case(registry.entry(temporary_case.entry.id), root)
    model = load_model_profile(model_path)
    agent = select_agent(SATYRN_AGENT_PAX.name)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=tmp_path / "unused-host.json",
        run_root=tmp_path / "run",
        model_profile=model,
        agent=agent,
        arm="E-04 Pax",
        tool_allowlist=("read_file", "write_file", "edit_file", "run_command"),
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=agent)
    instruction = (attempt.artifacts / "instruction.md").read_bytes()

    assert payload["case"] == case.spec.id
    assert payload["case_sha256"] == case.sha256
    assert payload["instruction_sha256"] == hashlib.sha256(instruction).hexdigest()
    assert payload["arm"] == "E-04 Pax"
    assert cast("dict[str, object]", payload["agent"])["name"] == SATYRN_AGENT_PAX.name
    assert payload["command_sha256"] == attempt.command_sha256
    assert payload["inputs_sha256"] == attempt.inputs_sha256


def test_preflight_identity_matches_the_lp5c_acceptance_case(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = Path(__file__).parents[1]
    monkeypatch.chdir(root)
    model_path = _write_model_profile(tmp_path / "model.json", tmp_path / "model.gguf")
    case_id = "agentclinic-workshop-01-complaints-board-lp5c-acceptance-r2"
    exit_code = main(
        [
            "preflight-identity",
            "--case",
            case_id,
            "--model-profile",
            str(model_path),
            "--agent",
            "satyrn-agent",
            "--arm",
            "LP5c acceptance gate r2",
            "--require-verification",
            "--acceptance-goal",
        ]
    )
    assert exit_code == 0
    payload = cast("dict[str, object]", json.loads(capsys.readouterr().out))
    registry = Registry.load(root)
    entry = registry.entry(case_id)
    case = load_case(entry, root)
    assert payload["case"] == case_id
    assert payload["case_sha256"] == entry.sha256
    assert (
        payload["instruction_sha256"]
        == hashlib.sha256((case.instruction + "\n").encode()).hexdigest()
    )
    inputs = cast("dict[str, object]", payload["inputs"])
    acceptance = cast("dict[str, object]", inputs["acceptance"])
    assert case.acceptance_file is not None
    assert acceptance[case.acceptance_file] == case.acceptance_sha256
    assert (
        case.acceptance_sha256
        == hashlib.sha256(
            (case.workspace / case.acceptance_file).read_bytes()
        ).hexdigest()
    )


def test_preflight_identity_separates_stock_and_pax(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    root = tmp_path / "repo"
    write_case(root)
    monkeypatch.chdir(root)
    model_path = _write_model_profile(tmp_path / "model.json", tmp_path / "model.gguf")
    arguments = [
        "preflight-identity",
        "--case",
        "alpha",
        "--model-profile",
        str(model_path),
        "--agent",
    ]

    assert main([*arguments, "satyrn-agent"]) == 0
    stock = cast("dict[str, object]", json.loads(capsys.readouterr().out))
    assert main([*arguments, SATYRN_AGENT_PAX.name]) == 0
    pax = cast("dict[str, object]", json.loads(capsys.readouterr().out))

    assert stock["command_sha256"] != pax["command_sha256"]
    assert cast("dict[str, object]", stock["agent"])["name"] == "satyrn-agent"
    assert cast("dict[str, object]", pax["agent"])["name"] == SATYRN_AGENT_PAX.name
