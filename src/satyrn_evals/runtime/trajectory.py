"""Parse the agent trace into typed events.

The agent trace is JSON Lines. This module is the one reader of that trace.
`run_metrics` consumes the events and never parses the file again.
"""

from __future__ import annotations

import json
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING, Literal, cast

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.runtime.json import JsonValue


@dataclass(frozen=True)
class ToolMessage:
    """The message that a tool execution reports, including its failure flag."""

    isError: bool = False


@dataclass(frozen=True)
class MessageUsage:
    """The complete token counts that one assistant message reports."""

    input: int
    output: int
    total: int


@dataclass(frozen=True)
class AssistantMessage:
    """The role and the optional usage of one message event."""

    role: str
    usage: MessageUsage | None = None


@dataclass(frozen=True)
class TurnEnd:
    """The end of one agent turn."""

    type: Literal["turn_end"]


@dataclass(frozen=True)
class ToolExecutionEnd:
    """The end of one tool call, with the two failure forms that Pi writes."""

    type: Literal["tool_execution_end"]
    isError: bool = False
    message: ToolMessage | None = None


@dataclass(frozen=True)
class CompactionEnd:
    """The end of one completed context compaction."""

    type: Literal["compaction_end"]


@dataclass(frozen=True)
class MessageEnd:
    """The end of one message, with the usage that the message reports."""

    type: Literal["message_end"]
    message: AssistantMessage


@dataclass(frozen=True)
class TokenRateEvent:
    """Throughput values reported by an agent that owns its model process."""

    type: Literal["token_rate"]
    requests: int
    output_median: float
    prompt_median: float


@dataclass(frozen=True)
class BudgetPeakEvent:
    """The largest prompt size and its context window from the agent process."""

    type: Literal["budget_peak"]
    peak_prompt_tokens: int
    window: int


@dataclass(frozen=True)
class CapabilityRegisteredEvent:
    """One capability that the agent runtime registered for the trial."""

    type: Literal["capability_registered"]
    capability: str
    capability_type: str
    hosted: bool


@dataclass(frozen=True)
class GuardrailInterventionEvent:
    """One guardrail block or replacement reported by the agent trace."""

    type: Literal["guardrail_block", "guardrail_replace"]
    guardrail: str
    tool_name: str
    intervention: str
    fields: tuple[str, ...]


@dataclass(frozen=True)
class CompletionCheckEvent:
    """One completed reply classification from the completion follow-up rule."""

    type: Literal["completion_check"]
    reason: str


@dataclass(frozen=True)
class CompletionFollowupEvent:
    """One completion follow-up prompt sent by the agent."""

    type: Literal["completion_followup"]
    reason: str
    prompt: str
    count: int | None


@dataclass(frozen=True)
class VerificationRedirectEvent:
    """One RequireVerification redirect of a run."""

    type: Literal["verification_redirect"]
    attempt: int | None
    max_attempts: int | None


@dataclass(frozen=True)
class CompletionUnverifiedTraceEvent:
    """One RequireVerification unverified ending."""

    type: Literal["completion_unverified"]
    attempts: int | None
    failed_commands: tuple[str, ...]


@dataclass(frozen=True)
class AcceptanceCheckEvent:
    """One acceptance command result reported by the completion gate."""

    type: Literal["acceptance_check"]
    passed: bool
    exit_code: int | None
    timed_out: bool
    digest_ok: bool
    duration_seconds: float | None
    prompt_index: int | None = None


@dataclass(frozen=True)
class GoalEvent:
    """One completion goal acceptance, rejection, or exhaustion event."""

    type: Literal["goal_accepted", "goal_rejected", "goal_exhausted"]
    reason: str = ""
    prompt_index: int | None = None


@dataclass(frozen=True)
class OtherEvent:
    """An event that the metrics do not model. The type is still available."""

    type: str


type TraceEvent = (
    TurnEnd
    | ToolExecutionEnd
    | CompactionEnd
    | MessageEnd
    | TokenRateEvent
    | BudgetPeakEvent
    | CapabilityRegisteredEvent
    | GuardrailInterventionEvent
    | CompletionCheckEvent
    | CompletionFollowupEvent
    | VerificationRedirectEvent
    | CompletionUnverifiedTraceEvent
    | AcceptanceCheckEvent
    | GoalEvent
    | OtherEvent
)


def _object(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def _int(value: JsonValue) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _number(value: JsonValue) -> float | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        try:
            number = float(value)
        except OverflowError:
            return None
        return number if math.isfinite(number) else None
    return None


def _strings(value: JsonValue) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _usage(message: dict[str, JsonValue]) -> MessageUsage | None:
    """Return a complete usage block, or None when a field is absent or wrong."""
    usage = message.get("usage")
    if not isinstance(usage, dict) or not usage:
        return None
    input_tokens = _int(usage.get("input"))
    output_tokens = _int(usage.get("output"))
    total_tokens = _int(usage.get("totalTokens"))
    if input_tokens is None or output_tokens is None or total_tokens is None:
        return None
    return MessageUsage(
        input=input_tokens,
        output=output_tokens,
        total=total_tokens,
    )


def _tool_message(event: dict[str, JsonValue]) -> ToolMessage | None:
    message = event.get("message")
    if not isinstance(message, dict):
        return None
    return ToolMessage(isError=message.get("isError") is True)


def _message(event: dict[str, JsonValue]) -> AssistantMessage:
    message = _object(event.get("message"))
    role = message.get("role")
    return AssistantMessage(
        role=role if isinstance(role, str) else "",
        usage=_usage(message),
    )


def _completion_event(
    name: str, event: dict[str, JsonValue]
) -> CompletionCheckEvent | CompletionFollowupEvent | None:
    """Return a completion follow-up trace event, or None for another name."""
    completion = _completion_event(name, event)
    if completion is not None:
        return completion
    return None


def _event(line: str) -> TraceEvent:  # noqa: C901, PLR0911, PLR0912 - one branch per trace event
    # json.loads returns Any. This cast is the one place where a trace line
    # enters the package, and every event below gets a typed class.
    data = cast("JsonValue", json.loads(line))
    event = _object(data)
    kind = event.get("type")
    name = kind if isinstance(kind, str) else ""
    if name == "turn_end":
        return TurnEnd(type="turn_end")
    if name == "tool_execution_end":
        return ToolExecutionEnd(
            type="tool_execution_end",
            isError=event.get("isError") is True,
            message=_tool_message(event),
        )
    if name == "compaction_end":
        return CompactionEnd(type="compaction_end")
    if name == "message_end":
        return MessageEnd(type="message_end", message=_message(event))
    if name == "token_rate":
        requests = _int(event.get("requests"))
        output_median = _number(event.get("output_median"))
        prompt_median = _number(event.get("prompt_median"))
        if (
            requests is not None
            and requests >= 0
            and output_median is not None
            and output_median >= 0
            and prompt_median is not None
            and prompt_median >= 0
        ):
            return TokenRateEvent(
                type="token_rate",
                requests=requests,
                output_median=output_median,
                prompt_median=prompt_median,
            )
    if name == "budget_peak":
        peak = _int(event.get("peak_prompt_tokens"))
        window = _int(event.get("window"))
        if (
            peak is not None
            and peak >= 0
            # Reject a peak that cannot divide as a float, so the fraction
            # calculation cannot raise OverflowError.
            and _number(peak) is not None
            and window is not None
            and window > 0
        ):
            return BudgetPeakEvent(
                type="budget_peak",
                peak_prompt_tokens=peak,
                window=window,
            )
    if name == "capability_registered":
        capability = event.get("capability")
        if isinstance(capability, str) and capability:
            capability_type = event.get("capability_type")
            return CapabilityRegisteredEvent(
                type="capability_registered",
                capability=capability,
                capability_type=capability_type
                if isinstance(capability_type, str)
                else "",
                hosted=event.get("hosted") is True,
            )
    if name == "completion_check":
        reason = event.get("reason")
        return CompletionCheckEvent(
            type="completion_check",
            reason=reason if isinstance(reason, str) else "",
        )
    if name == "completion_followup":
        reason = event.get("reason")
        prompt = event.get("prompt")
        return CompletionFollowupEvent(
            type="completion_followup",
            reason=reason if isinstance(reason, str) else "",
            prompt=prompt if isinstance(prompt, str) else "",
            count=_int(event.get("count")),
        )
    if name == "verification_redirect":
        return VerificationRedirectEvent(
            type="verification_redirect",
            attempt=_int(event.get("attempt")),
            max_attempts=_int(event.get("max_attempts")),
        )
    if name == "completion_unverified":
        return CompletionUnverifiedTraceEvent(
            type="completion_unverified",
            attempts=_int(event.get("attempts")),
            failed_commands=_strings(event.get("failed_commands")),
        )
    if name == "acceptance_check":
        return AcceptanceCheckEvent(
            type="acceptance_check",
            passed=event.get("passed") is True,
            exit_code=_int(event.get("exit_code")),
            timed_out=event.get("timed_out") is True,
            digest_ok=event.get("digest_ok") is True,
            duration_seconds=_number(event.get("duration_seconds")),
            prompt_index=_int(event.get("prompt_index")),
        )
    if name in {"goal_accepted", "goal_rejected", "goal_exhausted"}:
        goal_kind: Literal["goal_accepted", "goal_rejected", "goal_exhausted"] = (
            "goal_accepted"
            if name == "goal_accepted"
            else "goal_rejected"
            if name == "goal_rejected"
            else "goal_exhausted"
        )
        reason = event.get("reason")
        return GoalEvent(
            type=goal_kind,
            reason=reason if isinstance(reason, str) else "",
            prompt_index=_int(event.get("prompt_index")),
        )
    if name in {"guardrail_block", "guardrail_replace"}:
        guardrail = event.get("guardrail")
        tool_name = event.get("toolName")
        intervention = event.get("intervention")
        kind: Literal["guardrail_block", "guardrail_replace"] = (
            "guardrail_block" if name == "guardrail_block" else "guardrail_replace"
        )
        return GuardrailInterventionEvent(
            type=kind,
            guardrail=guardrail if isinstance(guardrail, str) else "",
            tool_name=tool_name if isinstance(tool_name, str) else "",
            intervention=intervention if isinstance(intervention, str) else "",
            fields=_strings(event.get("fields")),
        )
    return OtherEvent(type=name)


class TraceFormatError(ValueError):
    """A trace cannot be read, decoded, or parsed into complete lines."""


def _line_body(line: str) -> tuple[str, bool]:
    """Return one line without its terminator and whether it was terminated."""
    if line.endswith("\r\n"):
        return line[:-2], True
    if line.endswith(("\n", "\r")):
        return line[:-1], True
    return line, False


def parse_trace(path: Path) -> tuple[TraceEvent, ...]:
    """Read one JSON Lines agent trace into typed events.

    A timeout can leave a blank or partial final line. Such a line is
    skipped, so the measured events before it still reach the public record.
    Every other line is complete. A malformed terminated final line, a blank
    non-final line, and a trace that cannot be read or decoded raise
    `TraceFormatError`, so the caller reports the trace as unreadable instead
    of reporting the events that happened to parse.
    """
    try:
        text = path.read_bytes().decode("utf-8")
    except (OSError, UnicodeDecodeError) as error:
        raise TraceFormatError(f"Cannot read the trace {path}: {error}") from error
    lines = text.splitlines(keepends=True)
    events: list[TraceEvent] = []
    for index, raw in enumerate(lines):
        body, terminated = _line_body(raw)
        last = index == len(lines) - 1
        if not body.strip():
            if not last:
                raise TraceFormatError(
                    f"Trace line {index + 1} of {len(lines)} is blank"
                )
            continue
        try:
            events.append(_event(body))
        except json.JSONDecodeError as error:
            if last and not terminated:
                continue
            raise TraceFormatError(
                f"Trace line {index + 1} of {len(lines)} is not JSON: {error}"
            ) from error
    return tuple(events)
