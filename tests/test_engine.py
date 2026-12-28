"""Prove the Pydantic Evals engine runs one trial for each approved case."""

from __future__ import annotations

import asyncio
import hashlib
import json
from typing import TYPE_CHECKING, cast
from unittest.mock import AsyncMock, patch

import pytest
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluatorContext
from pydantic_evals.reporting import ReportCase

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import CaseInput, CaseMetadata
from satyrn_evals.cases.registry import Registry, UnapprovedCaseError
from satyrn_evals.runtime.attempt import write_public_record
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.engine import TrialEvaluator, evaluate
from satyrn_evals.runtime.record import PublicRecord
from satyrn_evals.sandbox.agent import PI_AGENT, SUBSTITUTE_AGENT
from satyrn_evals.sandbox.contract import HostProfile, load_host_profile
from tests.attempt_helpers import (
    CASE_CHECK,
    FakeProvider,
    FakeRunner,
    FakeServer,
    fixture_model_profile,
    grade_with,
    make_attempt,
    make_host_executables,
    sandbox_block,
)
from tests.cases.conftest import write_case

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


def _evaluator(root: Path, host_profile: Path, case: LoadedCase) -> TrialEvaluator:
    """Build one trial evaluator with a provider that must do no work."""
    return TrialEvaluator(
        root=root,
        registry=Registry.load(root),
        config=EngineConfig(
            sandbox_provider="nono",
            host_profile_path=host_profile,
            run_root=root / "run",
            model_profile=fixture_model_profile(root),
        ),
        provider=FakeProvider(FakeRunner()),
        cases=(case,),
    )


def _report_case(
    evaluator: TrialEvaluator,
    case: LoadedCase,
    metadata: CaseMetadata | None,
    record: PublicRecord,
) -> ReportCase[CaseInput, PublicRecord, CaseMetadata]:
    """Run the evaluator through the real dataset report boundary."""
    dataset = Dataset[CaseInput, PublicRecord, CaseMetadata](
        name="trial-evaluator-test",
        cases=[
            Case(
                name="trial",
                inputs=CaseInput(
                    instruction=case.instruction, workspace=case.workspace
                ),
                metadata=metadata,
            )
        ],
        evaluators=[evaluator],
    )

    def task(_: CaseInput) -> PublicRecord:
        return record

    report = asyncio.run(dataset.evaluate(task, progress=False))
    assert len(report.cases) == 1
    return report.cases[0]


def _record(case: LoadedCase, root: Path, *, check_exit_code: int = 0) -> PublicRecord:
    """Write one public record from a real attempt with a chosen check outcome."""
    attempt = make_attempt(
        case,
        root,
        grade=grade_with(CASE_CHECK, check_exit_code),
        sandbox_metadata=sandbox_block(),
    )
    return write_public_record(attempt)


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
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(
            list(CASE_IDS),
            run_root,
            host,
            "nono",
            model=fixture_model_profile(tmp_path),
        )

    factory.assert_called_once_with("nono", host)
    assert [record.case for record in records] == list(CASE_IDS)
    assert provider.preflight_calls == len(CASE_IDS)
    assert len(runner.requests) == 3 * len(CASE_IDS)
    for record in records:
        assert record.mechanical_status == "valid"
        assert record.status == "passed"
        assert (
            record.sandbox.host_profile_sha256
            == hashlib.sha256(host.source_path.read_bytes()).hexdigest()
        )
        path = run_root / record.artifacts.root / "result.json"
        assert path.is_file()
        stored = cast("dict[str, object]", json.loads(path.read_text()))
        assert stored["case"] == record.case
        assert stored["case_sha256"] == record.case_sha256


def test_engine_repeats_each_case_as_independent_trials(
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
    runs = 2

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(
            list(CASE_IDS),
            run_root,
            host,
            "nono",
            runs=runs,
            model=fixture_model_profile(tmp_path),
        )

    assert len(records) == len(CASE_IDS) * runs
    assert [record.case for record in records] == [
        case_id for case_id in CASE_IDS for _ in range(runs)
    ]
    assert provider.preflight_calls == len(CASE_IDS) * runs
    assert len(runner.requests) == 3 * len(CASE_IDS) * runs
    assert len({record.run_id for record in records}) == len(records)
    assert len({record.artifacts.root for record in records}) == len(records)
    for record in records:
        assert record.mechanical_status == "valid"
        assert record.status == "passed"
        path = run_root / record.artifacts.root / "result.json"
        assert path.is_file()
        assert (run_root / "workspaces" / record.run_id).is_dir()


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
        evaluate(
            ["ghost"],
            run_root,
            host,
            "nono",
            model=fixture_model_profile(tmp_path),
        )

    factory.assert_not_called()
    assert not run_root.exists()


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
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(
            ["alpha"],
            run_root,
            host,
            "nono",
            model=fixture_model_profile(tmp_path),
        )

    record = records[0]
    assert record.error is not None
    assert record.error.stage == "agent"
    assert record.error.message == "agent failed"
    assert record.sandbox.cleanup.complete is False
    assert record.mechanical_status == "invalid"


def _run_one_trial(
    root: Path, case: LoadedCase, config: EngineConfig, provider: FakeProvider
) -> PublicRecord:
    """Run one trial as the engine does, and return its public record."""
    evaluator = TrialEvaluator(
        root=root,
        registry=Registry.load(root),
        config=config,
        provider=provider,
        cases=(case,),
    )
    return asyncio.run(
        evaluator(CaseInput(instruction=case.instruction, workspace=case.workspace))
    )


def test_a_configured_substitute_agent_is_the_agent_that_runs(
    tmp_path: Path, host_profile: Path
) -> None:
    """A configured agent must reach the trial instead of the default.

    The engine passes the configured agent through to the trial. A caller
    that selects the deterministic substitute must get the substitute in the
    public record, and no command may name the local model.
    """
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    case = load_case(Registry.load(root).entry("alpha"), root)
    runner = FakeRunner()
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=_host(host_profile).source_path,
        run_root=tmp_path / "runs",
        model_profile=fixture_model_profile(tmp_path),
        agent=SUBSTITUTE_AGENT,
    )

    record = _run_one_trial(root, case, config, FakeProvider(runner))

    assert record.agent.name == SUBSTITUTE_AGENT.name
    assert record.agent.model == SUBSTITUTE_AGENT.model
    assert runner.requests
    assert all(
        "satyrn-local/qwen3.8-27b" not in request.argv for request in runner.requests
    )


def test_the_default_agent_stays_the_pi_agent(
    tmp_path: Path, host_profile: Path
) -> None:
    """A configuration without an agent keeps the frozen Pi agent."""
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    host = _host(host_profile)
    case = load_case(Registry.load(root).entry("alpha"), root)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host.source_path,
        run_root=tmp_path / "runs",
        model_profile=fixture_model_profile(tmp_path),
    )

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=FakeServer()),
    ):
        record = _run_one_trial(root, case, config, FakeProvider(FakeRunner()))

    assert record.agent.name == PI_AGENT.name
    assert record.agent.model == "satyrn-local/qwen3.8-27b"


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
            model_profile=fixture_model_profile(tmp_path),
        ),
        provider=FakeProvider(FakeRunner()),
        cases=(case,),
    )

    resolved = evaluator.case_for(CaseMetadata(case="alpha", sha256=case.sha256))

    assert resolved == case
    assert resolved.expected_checks == case.expected_checks
    with pytest.raises(ValueError, match="metadata"):
        evaluator.case_for(CaseMetadata(case="alpha", sha256="0" * 64))


def test_trial_evaluator_passes_a_mechanically_valid_trial(
    tmp_path: Path, host_profile: Path, loaded_case: LoadedCase
) -> None:
    root = loaded_case.root.parent.parent
    case = load_case(Registry.load(root).entry(loaded_case.spec.id), root)
    evaluator = _evaluator(root, host_profile, case)
    metadata = CaseMetadata(case=case.spec.id, sha256=case.sha256)
    record = _record(case, tmp_path)

    report = _report_case(evaluator, case, metadata, record)

    assert not report.evaluator_failures
    assert report.assertions["TrialEvaluator"].value is True


def test_trial_evaluator_fails_a_failed_trial(
    tmp_path: Path, host_profile: Path, loaded_case: LoadedCase
) -> None:
    root = loaded_case.root.parent.parent
    case = load_case(Registry.load(root).entry(loaded_case.spec.id), root)
    evaluator = _evaluator(root, host_profile, case)
    metadata = CaseMetadata(case=case.spec.id, sha256=case.sha256)
    record = _record(case, tmp_path, check_exit_code=1)

    report = _report_case(evaluator, case, metadata, record)

    assert not report.evaluator_failures
    assert report.assertions["TrialEvaluator"].value is False


def test_trial_evaluator_rejects_a_record_that_does_not_match_metadata(
    tmp_path: Path, host_profile: Path, loaded_case: LoadedCase
) -> None:
    root = loaded_case.root.parent.parent
    case = load_case(Registry.load(root).entry(loaded_case.spec.id), root)
    evaluator = _evaluator(root, host_profile, case)
    metadata = CaseMetadata(case=case.spec.id, sha256=case.sha256)
    record = _record(case, tmp_path).model_copy(update={"case_sha256": "0" * 64})

    report = _report_case(evaluator, case, metadata, record)

    assert not report.assertions
    assert len(report.evaluator_failures) == 1
    assert "record" in report.evaluator_failures[0].error_message


def test_trial_evaluator_rejects_missing_metadata(
    tmp_path: Path, host_profile: Path, loaded_case: LoadedCase
) -> None:
    root = loaded_case.root.parent.parent
    case = load_case(Registry.load(root).entry(loaded_case.spec.id), root)
    evaluator = _evaluator(root, host_profile, case)
    record = _record(case, tmp_path)

    report = _report_case(evaluator, case, None, record)

    assert not report.assertions
    assert len(report.evaluator_failures) == 1
    assert "metadata" in report.evaluator_failures[0].error_message


def test_engine_registers_the_trial_evaluator(
    tmp_path: Path, host_profile: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    root = tmp_path / "repo"
    _write_cases(root, ("alpha",))
    monkeypatch.chdir(root)
    host = _host(host_profile)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    server = FakeServer()
    contexts: list[EvaluatorContext[CaseInput, PublicRecord, CaseMetadata]] = []
    original = TrialEvaluator.evaluate

    def recording_evaluate(
        self: TrialEvaluator,
        context: EvaluatorContext[CaseInput, PublicRecord, CaseMetadata],
    ) -> bool:
        contexts.append(context)
        return original(self, context)

    monkeypatch.setattr(TrialEvaluator, "evaluate", recording_evaluate)

    with (
        patch(
            "satyrn_evals.runtime.engine.create_provider",
            return_value=provider,
        ),
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=server),
        ),
    ):
        records = evaluate(
            ["alpha"],
            tmp_path / "runs",
            host,
            "nono",
            model=fixture_model_profile(tmp_path),
        )

    assert len(contexts) == len(records) == 1
    assert contexts[0].output == records[0]
