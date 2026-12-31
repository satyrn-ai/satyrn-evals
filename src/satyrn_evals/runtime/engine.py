"""Run each approved case as one Pydantic Evals trial and return its record."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING, override

from pydantic_evals.evaluators import Evaluator, EvaluatorContext

from satyrn_evals.cases.loader import build_dataset, load_case
from satyrn_evals.cases.model import CaseInput, CaseMetadata
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import (
    close_attempt,
    error_block_for,
    grade_attempt_async,
    prepare_attempt,
    run_agent_async,
    write_public_record,
)
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.record import ErrorBlock, PublicRecord
from satyrn_evals.runtime.sandbox import AttemptStageError
from satyrn_evals.sandbox.agent import PI_AGENT
from satyrn_evals.sandbox.provider import create_provider

if TYPE_CHECKING:
    from collections.abc import Sequence

    from satyrn_evals.cases.loader import LoadedCase
    from satyrn_evals.cases.model import CaseId, EngineName
    from satyrn_evals.sandbox.agent import AgentSpec
    from satyrn_evals.sandbox.contract import HostProfile, ProviderName
    from satyrn_evals.sandbox.model_profile import ModelProfile
    from satyrn_evals.sandbox.provider import SandboxProvider

ENGINE_NAME: EngineName = "pydantic-evals"
"""The one engine that ships."""


@dataclass
class TrialEvaluator(Evaluator[CaseInput, PublicRecord, CaseMetadata]):
    """Run one trial for a case and evaluate the public record that it writes."""

    root: Path
    registry: Registry
    config: EngineConfig
    provider: SandboxProvider
    cases: tuple[LoadedCase, ...]

    def case_for(self, metadata: CaseMetadata) -> LoadedCase:
        """Resolve a case from metadata and refuse a hash that does not match."""
        entry = self.registry.entry(metadata.case)
        if entry.sha256 != metadata.sha256:
            raise ValueError(
                f"Case metadata does not match the approved hash: {metadata.case}"
            )
        case = load_case(entry, self.root)
        if case.sha256 != metadata.sha256:
            raise ValueError(
                f"Case metadata does not match the loaded hash: {metadata.case}"
            )
        return case

    def _case_for_inputs(self, inputs: CaseInput) -> LoadedCase:
        """Find the loaded case that owns one dataset input.

        The framework task callable receives only the inputs. The dataset and
        this tuple hold the same loaded cases, so the workspace selects the
        case without a second source of case identity.
        """
        for case in self.cases:
            if case.workspace == inputs.workspace:
                return case
        raise ValueError(f"Dataset inputs name no loaded case: {inputs.workspace}")

    async def __call__(self, inputs: CaseInput) -> PublicRecord:
        """Run the attempt lifecycle and return its public record."""
        case = self._case_for_inputs(inputs)
        attempt = prepare_attempt(
            ENGINE_NAME, self.config, case, agent=self.config.agent
        )
        try:
            await run_agent_async(attempt, self.provider)
            await grade_attempt_async(attempt, self.provider)
        except AttemptStageError as error:
            # Record the primary stage fault before cleanup, so a cleanup
            # fault cannot replace it in the public record.
            attempt.error = error_block_for(error)
        except Exception as error:  # noqa: BLE001 - an unknown fault becomes a record
            attempt.error = ErrorBlock(stage="engine", message=str(error))
        finally:
            await close_attempt(attempt)
        return write_public_record(attempt)

    @override
    def evaluate(
        self, ctx: EvaluatorContext[CaseInput, PublicRecord, CaseMetadata]
    ) -> bool:
        """Check the record identity and report whether the trial passed."""
        metadata = ctx.metadata
        if metadata is None:
            raise ValueError("The dataset case holds no metadata")
        case = self.case_for(metadata)
        record = ctx.output
        if record.case != metadata.case or record.case_sha256 != metadata.sha256:
            raise ValueError(
                f"The record does not match the case metadata: {metadata.case}"
            )
        if record.case_sha256 != case.sha256:
            raise ValueError(
                f"The record does not match the loaded case: {case.sha256}"
            )
        return record.status == "passed" and record.mechanical_status == "valid"


def evaluate(  # noqa: PLR0913 - the command line names every trial input
    case_ids: Sequence[CaseId],
    run_root: Path,
    host: HostProfile,
    provider: ProviderName,
    runs: int = 1,
    *,
    model: ModelProfile,
    agent: AgentSpec = PI_AGENT,
    arm: str | None = None,
    tool_allowlist: tuple[str, ...] | None = None,
    request_limit: int | None = None,
    prompt_limit: int | None = None,
    timeout_seconds: int | None = None,
    compaction_keep_recent_tokens: int | None = None,
    apply_model_profile: bool = False,
    completion_followups: bool = False,
    require_verification: bool = False,
    acceptance_goal: bool = False,
    gpu_device: str | None = None,
) -> tuple[PublicRecord, ...]:
    """Run the approved cases serially and return one record for each trial."""
    root = Path.cwd()
    registry = Registry.load(root)
    entries = tuple(registry.entry(case_id) for case_id in case_ids)
    cases = tuple(load_case(entry, root) for entry in entries)
    sandbox_provider = create_provider(provider, host)
    evaluator = TrialEvaluator(
        root=root,
        registry=registry,
        config=EngineConfig(
            sandbox_provider=provider,
            host_profile_path=host.source_path,
            run_root=run_root,
            model_profile=model,
            agent=agent,
            arm=arm,
            tool_allowlist=tool_allowlist,
            request_limit=request_limit,
            prompt_limit=prompt_limit,
            timeout_seconds=timeout_seconds,
            compaction_keep_recent_tokens=compaction_keep_recent_tokens,
            apply_model_profile=apply_model_profile,
            completion_followups=completion_followups,
            require_verification=require_verification,
            acceptance_goal=acceptance_goal,
            gpu_device=gpu_device,
        ),
        provider=sandbox_provider,
        cases=cases,
    )
    dataset = build_dataset(cases)
    dataset.evaluators.append(evaluator)
    report = asyncio.run(
        dataset.evaluate(evaluator, max_concurrency=1, progress=False, repeat=runs)
    )
    if report.failures:
        names = ", ".join(failure.name for failure in report.failures)
        raise RuntimeError(f"The evaluation did not complete for: {names}")
    for report_case in report.cases:
        if report_case.evaluator_failures:
            names = ", ".join(
                failure.name for failure in report_case.evaluator_failures
            )
            raise RuntimeError(
                f"The trial evaluator failed for {report_case.name}: {names}"
            )
    records = tuple(report_case.output for report_case in report.cases)
    expected = len(cases) * runs
    if len(records) != expected:
        raise RuntimeError(
            f"The evaluation returned {len(records)} records for {expected} trials"
        )
    return records
