"""Turn one trial directory into the run capture metrics.

Reads the agent trace and the inference log. Reports a value that no source
holds as "missing", never as zero, because zero is a measured result.
"""

from __future__ import annotations

import re
import statistics
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal

from pydantic import BaseModel, ConfigDict

from satyrn_evals.runtime.trajectory import (
    AcceptanceCheckEvent,
    BudgetPeakEvent,
    CapabilityRegisteredEvent,
    CompactionEnd,
    CompletionCheckEvent,
    CompletionFollowupEvent,
    CompletionUnverifiedTraceEvent,
    GoalEvent,
    GuardrailInterventionEvent,
    MessageEnd,
    TokenRateEvent,
    ToolExecutionEnd,
    TraceFormatError,
    TurnEnd,
    VerificationRedirectEvent,
    parse_trace,
)

if TYPE_CHECKING:
    from pathlib import Path

type Measured[T] = T | Literal["missing"]

_EVAL_TIME: re.Pattern[str] = re.compile(
    r"eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens "
    r"\(\s*[\d.]+ ms per token,\s*([\d.]+) tokens per second\)"
)
_PROMPT_TIME: re.Pattern[str] = re.compile(
    r"prompt eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens "
    r"\(\s*[\d.]+ ms per token,\s*([\d.]+) tokens per second\)"
)


class TokenCounts(BaseModel):
    """The input, output, and total tokens of one trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    input: int
    output: int
    total: int


class TokenRate(BaseModel):
    """The generation rates and request count from an inference log or trace."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    requests: int
    output_median: Measured[float]
    prompt_median: Measured[float]


class BudgetPeak(BaseModel):
    """The largest prompt and its fraction of the context window."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    peak_prompt_tokens: int
    window: int
    fraction: float


class Compactions(BaseModel):
    """How many compactions ran, and whether the path was exercised."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    count: Measured[int]
    exercised: Measured[bool]


type TraceState = Literal["measured", "missing", "corrupt"]
"""What the run trace gave the metrics.

`measured` names a trace that the harness read, `missing` a trace that does
not exist or is not trusted, and `corrupt` a trace that exists and cannot be
read. A reader of the record alone can then tell an absent trace from an
unreadable one.
"""


class FeatureGateMetrics(BaseModel):
    """The gate event counts for one prompt index in one trial."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    prompt_index: int
    opportunities: int
    acceptance_checks: int
    acceptance_check_failures: int
    acceptance_check_timeouts: int
    goal_accepts: int
    goal_rejections: int
    goal_exhaustions: int


class RunMetrics(BaseModel):
    """The run capture metrics that the public record holds."""

    model_config = ConfigDict(frozen=True, extra="forbid")

    trace: TraceState = "missing"
    """The trace state. A record written before this field existed reads as
    `missing`, which claims neither a measurement nor a corruption."""

    turns: Measured[int]
    tool_calls: Measured[int]
    failed_tool_calls: Measured[int]
    guard_blocks: Measured[int] = "missing"
    guard_replacements: Measured[int] = "missing"
    timeout_replacements: Measured[int] = "missing"
    capability_registrations: Measured[int] = "missing"
    capability_ids: Measured[tuple[str, ...]] = "missing"
    followups: Measured[int] = "missing"
    empty_turns: Measured[int] = "missing"
    refused_finishes: Measured[int] = "missing"
    question_turns: Measured[int] = "missing"
    verification_redirects: Measured[int] = "missing"
    completion_unverified: Measured[int] = "missing"
    acceptance_checks: Measured[int] = "missing"
    acceptance_check_failures: Measured[int] = "missing"
    acceptance_check_timeouts: Measured[int] = "missing"
    goal_accepts: Measured[int] = "missing"
    goal_rejections: Measured[int] = "missing"
    goal_exhaustions: Measured[int] = "missing"
    feature_gates: Measured[tuple[FeatureGateMetrics, ...]] = "missing"
    tokens: Measured[TokenCounts]
    tokens_per_second: Measured[TokenRate]
    budget: Measured[BudgetPeak]
    compactions: Compactions


@dataclass(frozen=True)
class _TraceMetrics:
    state: TraceState
    turns: Measured[int]
    tool_calls: Measured[int]
    failed_tool_calls: Measured[int]
    tokens: Measured[TokenCounts]
    compactions: Compactions
    rate: Measured[TokenRate] = "missing"
    budget: Measured[BudgetPeak] = "missing"
    guard_blocks: Measured[int] = "missing"
    guard_replacements: Measured[int] = "missing"
    timeout_replacements: Measured[int] = "missing"
    capability_registrations: Measured[int] = "missing"
    capability_ids: Measured[tuple[str, ...]] = "missing"
    followups: Measured[int] = "missing"
    empty_turns: Measured[int] = "missing"
    refused_finishes: Measured[int] = "missing"
    question_turns: Measured[int] = "missing"
    verification_redirects: Measured[int] = "missing"
    completion_unverified: Measured[int] = "missing"
    acceptance_checks: Measured[int] = "missing"
    acceptance_check_failures: Measured[int] = "missing"
    acceptance_check_timeouts: Measured[int] = "missing"
    goal_accepts: Measured[int] = "missing"
    goal_rejections: Measured[int] = "missing"
    goal_exhaustions: Measured[int] = "missing"
    feature_gates: Measured[tuple[FeatureGateMetrics, ...]] = "missing"


_MISSING_TRACE: _TraceMetrics = _TraceMetrics(
    state="missing",
    turns="missing",
    tool_calls="missing",
    failed_tool_calls="missing",
    tokens="missing",
    compactions=Compactions(count="missing", exercised="missing"),
)

_CORRUPT_TRACE: _TraceMetrics = _TraceMetrics(
    state="corrupt",
    turns="missing",
    tool_calls="missing",
    failed_tool_calls="missing",
    tokens="missing",
    compactions=Compactions(count="missing", exercised="missing"),
)


def _find_trace(trial: Path) -> Path | None:
    """Return the trusted root trace, and no linked or nested trace.

    The agent phase writes the trace at the trial root. The agent workspace can
    hold a nested `agent-trajectory.jsonl`, and a symbolic link can stand at
    either name, so discovery accepts one regular file at the root name only.
    A trace that fails the rule reports `missing` metrics and does not stop the
    record.
    """
    trace = trial / "agent.trace.jsonl"
    if trace.is_symlink() or not trace.is_file():
        return None
    return trace


def _find_inference_logs(trial: Path) -> list[Path]:
    """Return the trusted root inference logs, and no nested or linked log.

    The agent, the verifier, and Pi can write below the trial root. Only the
    two logs that the inference phase writes at the root are measured, and a
    symbolic link at either name is refused.
    """
    logs: list[Path] = []
    for name in ("inference.stdout.log", "inference.stderr.log"):
        path = trial / name
        if path.is_symlink() or not path.is_file():
            continue
        logs.append(path)
    return logs


def _trace_metrics(trial: Path) -> _TraceMetrics:
    """Return the trace metrics, and the state of the trace that gave them.

    An absent or untrusted trace is missing. A trace with a malformed line
    before its partial final line is corrupt: it exists, and its metrics are
    not measured, because zero activity would claim that the harness saw no
    activity. The state keeps the two apart in the public record.
    """
    trace = _find_trace(trial)
    if trace is None:
        return _MISSING_TRACE
    try:
        return _metrics_from_trace(trace)
    except TraceFormatError:
        return _CORRUPT_TRACE


def _metrics_from_trace(path: Path) -> _TraceMetrics:  # noqa: C901, PLR0912, PLR0915 - one branch per source field
    turns = 0
    tool_calls = 0
    failed = 0
    guard_blocks = 0
    guard_replacements = 0
    timeout_replacements = 0
    capability_registrations = 0
    capability_ids: list[str] = []
    followups = 0
    empty_turns = 0
    refused_finishes = 0
    question_turns = 0
    verification_redirects = 0
    completion_unverified = 0
    acceptance_checks = 0
    acceptance_check_failures = 0
    acceptance_check_timeouts = 0
    goal_accepts = 0
    goal_rejections = 0
    goal_exhaustions = 0
    feature_groups: dict[int, dict[str, int]] = {}

    def feature_group(prompt_index: int | None) -> dict[str, int] | None:
        if prompt_index is None:
            return None
        return feature_groups.setdefault(
            prompt_index,
            {
                "opportunities": 1,
                "acceptance_checks": 0,
                "acceptance_check_failures": 0,
                "acceptance_check_timeouts": 0,
                "goal_accepts": 0,
                "goal_rejections": 0,
                "goal_exhaustions": 0,
            },
        )

    compactions = 0
    exercised = False
    input_tokens = 0
    output_tokens = 0
    total_tokens = 0
    saw_usage = False
    incomplete_usage = False
    rate: Measured[TokenRate] = "missing"
    budget: Measured[BudgetPeak] = "missing"

    for event in parse_trace(path):
        if isinstance(event, TurnEnd):
            turns += 1
        elif isinstance(event, ToolExecutionEnd):
            tool_calls += 1
            if event.isError or (event.message is not None and event.message.isError):
                failed += 1
        elif isinstance(event, GuardrailInterventionEvent):
            if event.type == "guardrail_block":
                guard_blocks += 1
            else:
                guard_replacements += 1
                if event.intervention == "timeout_replace" or "timeout" in event.fields:
                    timeout_replacements += 1
        elif isinstance(event, CapabilityRegisteredEvent):
            capability_registrations += 1
            capability_ids.append(event.capability)
        elif isinstance(event, CompletionCheckEvent):
            if event.reason == "empty_reply":
                empty_turns += 1
            elif event.reason == "refused_finish":
                refused_finishes += 1
            elif event.reason == "question":
                question_turns += 1
        elif isinstance(event, CompletionFollowupEvent):
            followups += 1
        elif isinstance(event, VerificationRedirectEvent):
            verification_redirects += 1
        elif isinstance(event, CompletionUnverifiedTraceEvent):
            completion_unverified += 1
        elif isinstance(event, AcceptanceCheckEvent):
            acceptance_checks += 1
            group = feature_group(event.prompt_index)
            if group is not None:
                group["acceptance_checks"] += 1
            if not event.passed:
                acceptance_check_failures += 1
                if group is not None:
                    group["acceptance_check_failures"] += 1
            if event.timed_out:
                acceptance_check_timeouts += 1
                if group is not None:
                    group["acceptance_check_timeouts"] += 1
        elif isinstance(event, GoalEvent):
            if event.type == "goal_accepted":
                goal_accepts += 1
                group = feature_group(event.prompt_index)
                if group is not None:
                    group["goal_accepts"] += 1
            elif event.type == "goal_rejected":
                goal_rejections += 1
                group = feature_group(event.prompt_index)
                if group is not None:
                    group["goal_rejections"] += 1
            else:
                goal_exhaustions += 1
                group = feature_group(event.prompt_index)
                if group is not None:
                    group["goal_exhaustions"] += 1
        elif isinstance(event, CompactionEnd):
            # One compaction writes a start event and an end event. Count the
            # completed cycle, and record that the path was exercised.
            compactions += 1
            exercised = True
        elif isinstance(event, MessageEnd):
            if event.message.role == "assistant":
                usage = event.message.usage
                if usage is None:
                    # An incomplete usage cannot be measured. Report the whole
                    # block as missing instead of summing the known fields.
                    incomplete_usage = True
                else:
                    saw_usage = True
                    input_tokens += usage.input
                    output_tokens += usage.output
                    total_tokens += usage.total
        elif event.type == "compaction_start":
            exercised = True
        elif isinstance(event, TokenRateEvent):
            # One token_rate event per trace defines the run rate.
            if rate == "missing":
                rate = TokenRate(
                    requests=event.requests,
                    output_median=round(event.output_median, 3),
                    prompt_median=round(event.prompt_median, 3),
                )
        elif isinstance(event, BudgetPeakEvent) and (
            budget == "missing" or event.peak_prompt_tokens > budget.peak_prompt_tokens
        ):
            budget = _budget_peak(event.peak_prompt_tokens, event.window)

    tokens: Measured[TokenCounts] = (
        TokenCounts(input=input_tokens, output=output_tokens, total=total_tokens)
        if saw_usage and not incomplete_usage
        else "missing"
    )
    feature_gates = tuple(
        FeatureGateMetrics(prompt_index=index, **values)
        for index, values in sorted(feature_groups.items())
    )
    return _TraceMetrics(
        state="measured",
        turns=turns,
        tool_calls=tool_calls,
        failed_tool_calls=failed,
        guard_blocks=guard_blocks,
        guard_replacements=guard_replacements,
        timeout_replacements=timeout_replacements,
        capability_registrations=capability_registrations,
        capability_ids=tuple(capability_ids),
        followups=followups,
        empty_turns=empty_turns,
        refused_finishes=refused_finishes,
        question_turns=question_turns,
        verification_redirects=verification_redirects,
        completion_unverified=completion_unverified,
        acceptance_checks=acceptance_checks,
        acceptance_check_failures=acceptance_check_failures,
        acceptance_check_timeouts=acceptance_check_timeouts,
        goal_accepts=goal_accepts,
        goal_rejections=goal_rejections,
        goal_exhaustions=goal_exhaustions,
        feature_gates=feature_gates,
        tokens=tokens,
        compactions=Compactions(count=compactions, exercised=exercised),
        rate=rate,
        budget=budget,
    )


def _budget_peak(peak_prompt_tokens: int, window: int) -> BudgetPeak:
    """Return one budget peak with its context fraction."""
    return BudgetPeak(
        peak_prompt_tokens=peak_prompt_tokens,
        window=window,
        fraction=round(peak_prompt_tokens / window, 4),
    )


def _metrics_from_inference(
    paths: list[Path], context_window: int
) -> tuple[Measured[TokenRate], Measured[BudgetPeak]]:
    output_rates: list[float] = []
    prompt_rates: list[float] = []
    prompt_sizes: list[int] = []
    for path in paths:
        for line in path.read_text(errors="replace").splitlines():
            # Check the prompt form first: "prompt eval time" also contains
            # the substring "eval time".
            if match := _PROMPT_TIME.search(line):
                prompt_rates.append(float(match.group(3)))
                prompt_sizes.append(int(match.group(2)))
            elif match := _EVAL_TIME.search(line):
                output_rates.append(float(match.group(3)))

    if not output_rates and not prompt_rates:
        return "missing", "missing"

    rate = TokenRate(
        requests=len(prompt_rates) if prompt_rates else len(output_rates),
        output_median=round(statistics.median(output_rates), 3)
        if output_rates
        else "missing",
        prompt_median=round(statistics.median(prompt_rates), 3)
        if prompt_rates
        else "missing",
    )
    if not prompt_sizes:
        return rate, "missing"
    peak = max(prompt_sizes)
    # The window is the selected model context, so the fraction names the real
    # headroom instead of a second copy of the context size.
    return rate, BudgetPeak(
        peak_prompt_tokens=peak,
        window=context_window,
        fraction=round(peak / context_window, 4),
    )


def run_metrics(trial: Path, *, context_window: int) -> RunMetrics:
    """Return the run capture metrics for one trial directory.

    The token budget measures the peak prompt against the selected model
    context window. The caller names that window; metrics read no package model
    setting. Inference logs take precedence over trace events when both are
    present.
    """
    trace_metrics = _trace_metrics(trial)
    rate, budget = _metrics_from_inference(_find_inference_logs(trial), context_window)
    if rate == "missing":
        rate = trace_metrics.rate
    if budget == "missing":
        budget = trace_metrics.budget
    return RunMetrics(
        trace=trace_metrics.state,
        turns=trace_metrics.turns,
        tool_calls=trace_metrics.tool_calls,
        failed_tool_calls=trace_metrics.failed_tool_calls,
        guard_blocks=trace_metrics.guard_blocks,
        guard_replacements=trace_metrics.guard_replacements,
        timeout_replacements=trace_metrics.timeout_replacements,
        capability_registrations=trace_metrics.capability_registrations,
        capability_ids=trace_metrics.capability_ids,
        followups=trace_metrics.followups,
        empty_turns=trace_metrics.empty_turns,
        refused_finishes=trace_metrics.refused_finishes,
        question_turns=trace_metrics.question_turns,
        verification_redirects=trace_metrics.verification_redirects,
        completion_unverified=trace_metrics.completion_unverified,
        acceptance_checks=trace_metrics.acceptance_checks,
        acceptance_check_failures=trace_metrics.acceptance_check_failures,
        acceptance_check_timeouts=trace_metrics.acceptance_check_timeouts,
        goal_accepts=trace_metrics.goal_accepts,
        goal_rejections=trace_metrics.goal_rejections,
        goal_exhaustions=trace_metrics.goal_exhaustions,
        feature_gates=trace_metrics.feature_gates,
        tokens=trace_metrics.tokens,
        tokens_per_second=rate,
        budget=budget,
        compactions=trace_metrics.compactions,
    )
