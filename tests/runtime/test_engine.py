"""Prove the Pydantic Evals engine runs one trial for each approved case."""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast
from unittest.mock import AsyncMock, patch

import pytest

from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.model import CaseMetadata
from satyrn_evals.cases.registry import Registry, UnapprovedCaseError
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.engine import TrialEvaluator, evaluate
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from tests.cases.conftest import write_case
from tests.runtime.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    make_host_executables,
)

if TYPE_CHECKING:
    from pathlib import Path

CASE_IDS: tuple[str, ...] = ("alpha", "beta")


def _write_cases(root: Path, case_ids: tuple[str, ...]) -> None:
    """Write each case directory and one manifest that approves all of them."""
    entries = [write_case(root, case_id=case_id).entry for case_id in case_ids]
    (root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": entry.id,
                        "sha256": entry.sha256,
                        "approved_by": entry.approved_by,
                    }
                    for entry in entries
                ]
            }
        )
        + "\n"
    )


def _host(host_profile: Path) -> HostProfile:
    """Create the host executables and load the profile that names them."""
    make_host_executables(host_profile)
    return load_host_profile(host_profile)


def test_engine_builds_one_trial_per_case(
    tmp_path: Path, host_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    _write_cases(root, CASE_IDS)
    monkeypatch.chdir(root)
    host = _host(host_profile)
    run_root = tmp_path / "runs"
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ) as factory,
        patch(
            "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(list(CASE_IDS), run_root, host, "nono")

    factory.assert_called_once_with("nono", host)
    assert [record.case for record in records] == list(CASE_IDS)
    assert provider.preflight_calls == len(CASE_IDS)
    assert len(runner.requests) == 2 * len(CASE_IDS)
    for record in records:
        assert record.mechanical_status == "valid"
        assert record.status == "passed"
        path = run_root / record.artifacts.root / "result.json"
        assert path.is_file()
        stored = cast("dict[str, object]", json.loads(path.read_text()))
        assert stored["case"] == record.case
        assert stored["case_sha256"] == record.case_sha256


def test_engine_refuses_an_unapproved_case_before_provider_work(
    tmp_path: Path, host_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    monkeypatch.chdir(root)
    host = _host(host_profile)
    run_root = tmp_path / "runs"
    provider = FakeProvider(FakeRunner())

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ) as factory,
        pytest.raises(UnapprovedCaseError, match="ghost"),
    ):
        evaluate(["ghost"], run_root, host, "nono")

    factory.assert_not_called()
    assert not (run_root / "runs").exists()


def test_engine_records_the_primary_fault_before_cleanup(
    tmp_path: Path, host_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    monkeypatch.chdir(root)
    host = _host(host_profile)
    run_root = tmp_path / "runs"
    runner = FakeRunner()
    runner.fail_phase = "agent"
    provider = FakeProvider(runner)
    server = FakeServer()
    server.close_error = RuntimeError("cleanup failed")

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalQwenServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(["alpha"], run_root, host, "nono")

    record = records[0]
    assert record.error is not None
    assert record.error.stage == "agent"
    assert record.error.message == "agent failed"
    assert record.sandbox.cleanup.complete is False
    assert record.mechanical_status == "invalid"


def test_metadata_alone_resolves_the_loaded_case(
    tmp_path: Path, host_profile: Path
) -> None:
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    make_host_executables(host_profile)
    registry = Registry.load(root)
    case = load_case(registry.entry("alpha"), root)
    evaluator = TrialEvaluator(
        root=root,
        registry=registry,
        config=EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_profile,
            run_root=tmp_path / "runs",
        ),
        provider=FakeProvider(FakeRunner()),
        cases=(case,),
    )

    resolved = evaluator.case_for(CaseMetadata(case="alpha", sha256=case.sha256))

    assert resolved == case
    assert resolved.expected_checks == case.expected_checks
    with pytest.raises(ValueError, match="metadata"):
        evaluator.case_for(CaseMetadata(case="alpha", sha256="0" * 64))
