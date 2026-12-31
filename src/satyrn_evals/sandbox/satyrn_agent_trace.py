"""Adapt satyrn-agent session events to the Pi trace event contract.

This is a spike prototype. The harness metrics read one JSON Lines trace with
Pi event types. satyrn-agent writes its own session events below DS4PY_HOME.
This module maps the two shapes so the rest of the harness can read a
satyrn-agent trial.

One model step is the closest counterpart of a Pi turn. A `model_usage` event,
or a `model_step` payload that holds usage, supplies the token counts. When the
events hold no usage, the adapter reports token metrics as missing.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING, cast

if TYPE_CHECKING:
    from collections.abc import Iterator
    from pathlib import Path

    from satyrn_evals.runtime.json import JsonValue


class SatyrnAgentEventError(ValueError):
    """A satyrn-agent session event log holds a line that is not one event."""


def _object(value: JsonValue) -> dict[str, JsonValue]:
    return value if isinstance(value, dict) else {}


def _string(value: JsonValue) -> str:
    return value if isinstance(value, str) else ""


def _int(value: JsonValue) -> int | None:
    if isinstance(value, int) and not isinstance(value, bool):
        return value
    return None


def _number(value: JsonValue) -> float | None:
    if isinstance(value, int | float) and not isinstance(value, bool):
        return float(value)
    return None


def _strings(value: JsonValue) -> tuple[str, ...]:
    if not isinstance(value, list):
        return ()
    return tuple(item for item in value if isinstance(item, str))


def _usage_event(payload: dict[str, JsonValue]) -> str | None:
    """Return the Pi usage event for one satyrn-agent model step, if present."""
    usage = _object(payload.get("usage"))
    input_tokens = _int(usage.get("input"))
    output_tokens = _int(usage.get("output"))
    total_tokens = _int(usage.get("totalTokens"))
    if input_tokens is None or output_tokens is None or total_tokens is None:
        return None
    return json.dumps(
        {
            "type": "message_end",
            "message": {
                "role": "assistant",
                "usage": {
                    "input": input_tokens,
                    "output": output_tokens,
                    "totalTokens": total_tokens,
                },
            },
        }
    )


def _session_event_paths(state_root: Path) -> tuple[Path, ...]:
    """Return trusted session event logs below one satyrn-agent home in time order.

    The agent phase writes the state root, so a session directory or an event
    log can be a symbolic link, a directory, or a device. The reader accepts
    one regular file below regular directories only, as the metrics reader
    does for the trace. A Pax run can write setup events in one session and
    the active run events in the next session, so merge every trusted log.
    """
    if state_root.is_symlink() or not state_root.is_dir():
        return ()
    candidates = [
        path
        for path in state_root.glob("sessions/*/events.jsonl")
        if not path.is_symlink()
        and path.is_file()
        and not path.parent.is_symlink()
        and not path.parent.parent.is_symlink()
    ]
    return tuple(
        sorted(candidates, key=lambda path: (path.stat().st_mtime_ns, path.name))
    )


def _line_body(line: str) -> tuple[str, bool]:
    """Return one line without its terminator and whether it was terminated."""
    if line.endswith("\r\n"):
        return line[:-2], True
    if line.endswith(("\n", "\r")):
        return line[:-1], True
    return line, False


def _records(events_path: Path) -> Iterator[dict[str, JsonValue]]:
    """Yield one session event for each complete line of one event log.

    A stopped process can leave an unterminated partial final line. That line
    is skipped, as the trace reader skips one too. Every other line must hold
    one JSON object, so a damaged session log stops the trial instead of
    becoming a trace that the metrics read as measured.
    """
    lines = events_path.read_text(encoding="utf-8").splitlines(keepends=True)
    for index, raw in enumerate(lines, start=1):
        body, terminated = _line_body(raw)
        last = index == len(lines)
        if not body.strip():
            if last:
                continue
            raise SatyrnAgentEventError(
                f"Session event line {index} of {len(lines)} is blank: {events_path}"
            )
        try:
            loaded = cast("JsonValue", json.loads(body))
        except json.JSONDecodeError as error:
            if last and not terminated:
                continue
            raise SatyrnAgentEventError(
                f"Session event line {index} of {len(lines)} is not JSON: {events_path}"
            ) from error
        if not isinstance(loaded, dict):
            raise SatyrnAgentEventError(
                f"Session event line {index} of {len(lines)} is not an object: "
                f"{events_path}"
            )
        yield loaded


def _model_profile(payload: dict[str, JsonValue]) -> dict[str, object] | None:
    """Return one complete effective model profile, if the payload has one."""
    raw = payload.get("model_profile")
    if not isinstance(raw, dict):
        return None
    context_window = _int(raw.get("context_window"))
    max_output_tokens = _int(raw.get("max_output_tokens"))
    seed_value = raw.get("seed")
    if seed_value is not None:
        seed = _int(seed_value)
        if seed is None:
            return None
    else:
        seed = None
    top_k = _int(raw.get("top_k"))
    numbers: dict[str, float] = {}
    for name in ("temperature", "top_p", "min_p", "presence_penalty"):
        value = raw.get(name)
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            return None
        numbers[name] = float(value)
    thinking = raw.get("thinking")
    if (
        context_window is None
        or max_output_tokens is None
        or top_k is None
        or not isinstance(thinking, str)
        or not thinking
    ):
        return None
    return {
        "context_window": context_window,
        "max_output_tokens": max_output_tokens,
        "seed": seed,
        "temperature": numbers["temperature"],
        "top_p": numbers["top_p"],
        "top_k": top_k,
        "min_p": numbers["min_p"],
        "presence_penalty": numbers["presence_penalty"],
        "thinking": thinking,
    }


def _completion_followups(payload: dict[str, JsonValue]) -> dict[str, object] | None:
    """Return one complete fixed completion-follow-up configuration, if present."""
    raw = payload.get("completion_followups")
    if not isinstance(raw, dict):
        return None
    empty_reply = _int(raw.get("empty_reply_continues"))
    refused_finish = _int(raw.get("refused_finish_continues"))
    question_skips = _int(raw.get("question_skips"))
    continue_prompt = _string(raw.get("continue_prompt"))
    skip_prompt = _string(raw.get("skip_questions_prompt"))
    if (
        empty_reply is None
        or refused_finish is None
        or question_skips is None
        or not continue_prompt
        or not skip_prompt
    ):
        return None
    return {
        "empty_reply_continues": empty_reply,
        "refused_finish_continues": refused_finish,
        "question_skips": question_skips,
        "continue_prompt": continue_prompt,
        "skip_questions_prompt": skip_prompt,
    }


def _acceptance_verification(payload: dict[str, JsonValue]) -> dict[str, object] | None:
    """Return one complete acceptance verification policy block, if present."""
    raw = payload.get("acceptance_verification")
    if not isinstance(raw, dict):
        return None
    require_verification = raw.get("require_verification")
    acceptance_goal = raw.get("acceptance_goal")
    verification_max_attempts = _int(raw.get("verification_max_attempts"))
    goal_output_retries = _int(raw.get("goal_output_retries"))
    acceptance_timeout_seconds = _int(raw.get("acceptance_timeout_seconds"))
    if (
        not isinstance(require_verification, bool)
        or not isinstance(acceptance_goal, bool)
        or verification_max_attempts is None
        or goal_output_retries is None
        or acceptance_timeout_seconds is None
    ):
        return None
    if "acceptance_steps" in raw or "acceptance_manifest_sha256" in raw:
        ordered = _ordered_acceptance_steps(raw)
        if ordered is None:
            return None
        manifest_sha256, steps = ordered
        return {
            "require_verification": require_verification,
            "acceptance_goal": acceptance_goal,
            "verification_max_attempts": verification_max_attempts,
            "goal_output_retries": goal_output_retries,
            "acceptance_manifest_sha256": manifest_sha256,
            "acceptance_steps": steps,
            "acceptance_timeout_seconds": acceptance_timeout_seconds,
        }
    acceptance_file = _string(raw.get("acceptance_file"))
    acceptance_sha256 = _string(raw.get("acceptance_sha256"))
    acceptance_command_sha256 = _string(raw.get("acceptance_command_sha256"))
    if not acceptance_file or not acceptance_sha256 or not acceptance_command_sha256:
        return None
    return {
        "require_verification": require_verification,
        "acceptance_goal": acceptance_goal,
        "verification_max_attempts": verification_max_attempts,
        "goal_output_retries": goal_output_retries,
        "acceptance_file": acceptance_file,
        "acceptance_sha256": acceptance_sha256,
        "acceptance_command_sha256": acceptance_command_sha256,
        "acceptance_timeout_seconds": acceptance_timeout_seconds,
    }


def _ordered_acceptance_steps(
    raw: dict[str, JsonValue],
) -> tuple[str, list[dict[str, object]]] | None:
    """Return the ordered manifest digest and steps, or None when malformed."""
    manifest_sha256 = _string(raw.get("acceptance_manifest_sha256"))
    raw_steps = raw.get("acceptance_steps")
    if not manifest_sha256 or not isinstance(raw_steps, list) or not raw_steps:
        return None
    steps: list[dict[str, object]] = []
    for item in raw_steps:
        if not isinstance(item, dict):
            return None
        file = _string(item.get("file"))
        sha256 = _string(item.get("sha256"))
        command_sha256 = _string(item.get("command_sha256"))
        if not file or not sha256 or not command_sha256:
            return None
        steps.append({"file": file, "sha256": sha256, "command_sha256": command_sha256})
    return manifest_sha256, steps


def _configuration_event(payload: dict[str, JsonValue]) -> dict[str, object]:
    """Return one mapped configuration event with an optional tool allowlist."""
    configuration: dict[str, object] = {
        "type": "configuration_effective",
        "remediations": _string(payload.get("remediations")),
        "context_files": payload.get("context_files"),
        "skills": payload.get("skills"),
        "skill_paths": _strings(payload.get("skill_paths")),
        "extension_paths": _strings(payload.get("extension_paths")),
    }
    tool_allowlist = payload.get("tool_allowlist")
    if isinstance(tool_allowlist, list) and all(
        isinstance(item, str) for item in tool_allowlist
    ):
        configuration["tool_allowlist"] = list(tool_allowlist)
    keep_recent = _int(payload.get("compaction_keep_recent_tokens"))
    if keep_recent is not None:
        configuration["compaction_keep_recent_tokens"] = keep_recent
    model_profile = _model_profile(payload)
    if model_profile is not None:
        configuration["model_profile"] = model_profile
    completion_followups = _completion_followups(payload)
    if completion_followups is not None:
        configuration["completion_followups"] = completion_followups
    acceptance_verification = _acceptance_verification(payload)
    if acceptance_verification is not None:
        configuration["acceptance_verification"] = acceptance_verification
    return configuration


def _lines(events_path: Path) -> list[str]:  # noqa: C901, PLR0912, PLR0915 - one branch per event kind
    """Return Pi trace lines for one satyrn-agent session event log."""
    lines: list[str] = []
    for record in _records(events_path):
        kind = _string(record.get("kind"))
        payload = _object(record.get("payload"))
        if kind == "run_start":
            lines.append(json.dumps({"type": "agent_start"}))
        elif kind == "model_step":
            lines.append(json.dumps({"type": "turn_end"}))
            usage_event = _usage_event(payload)
            if usage_event is not None:
                lines.append(usage_event)
        elif kind == "model_usage":
            usage_event = _usage_event(payload)
            if usage_event is not None:
                lines.append(usage_event)
        elif kind == "FunctionToolCallEvent":
            part = _object(payload.get("part"))
            lines.append(
                json.dumps(
                    {
                        "type": "tool_execution_start",
                        "toolName": _string(part.get("tool_name")),
                    }
                )
            )
        elif kind == "FunctionToolResultEvent":
            part = _object(payload.get("part"))
            is_error = part.get("outcome") != "success"
            lines.append(
                json.dumps(
                    {
                        "type": "tool_execution_end",
                        "toolName": _string(part.get("tool_name")),
                        "isError": is_error,
                        "message": {"isError": is_error},
                    }
                )
            )
        elif kind == "configuration_effective":
            lines.append(json.dumps(_configuration_event(payload)))
        elif kind == "capability_registered":
            lines.append(
                json.dumps(
                    {
                        "type": "capability_registered",
                        "capability": _string(payload.get("capability")),
                        "capability_type": _string(payload.get("capability_type")),
                        "hosted": payload.get("hosted") is True,
                    }
                )
            )
        elif kind in {"guardrail_block", "guardrail_replace"}:
            lines.append(
                json.dumps(
                    {
                        "type": kind,
                        "guardrail": _string(payload.get("guardrail")),
                        "toolName": _string(payload.get("tool")),
                        "reason": _string(payload.get("reason")),
                        "intervention": _string(payload.get("intervention")),
                        "fields": list(_strings(payload.get("fields"))),
                    }
                )
            )
        elif kind == "before_compact":
            lines.append(json.dumps({"type": "compaction_start"}))
        elif kind == "compaction_finished" and payload.get("outcome") == "compacted":
            lines.append(json.dumps({"type": "compaction_end"}))
        elif kind == "completion_check":
            lines.append(
                json.dumps(
                    {
                        "type": "completion_check",
                        "reason": _string(payload.get("reason")),
                    }
                )
            )
        elif kind == "completion_followup":
            lines.append(
                json.dumps(
                    {
                        "type": "completion_followup",
                        "reason": _string(payload.get("reason")),
                        "prompt": _string(payload.get("prompt")),
                        "count": _int(payload.get("count")),
                    }
                )
            )
        elif kind == "verification_redirect":
            lines.append(
                json.dumps(
                    {
                        "type": "verification_redirect",
                        "attempt": _int(payload.get("attempt")),
                        "max_attempts": _int(payload.get("max_attempts")),
                    }
                )
            )
        elif kind == "completion_unverified":
            lines.append(
                json.dumps(
                    {
                        "type": "completion_unverified",
                        "attempts": _int(payload.get("attempts")),
                        "failed_commands": list(
                            _strings(payload.get("failed_commands"))
                        ),
                    }
                )
            )
        elif kind == "acceptance_check":
            event: dict[str, object] = {
                "type": "acceptance_check",
                "passed": payload.get("passed") is True,
                "exit_code": _int(payload.get("exit_code")),
                "timed_out": payload.get("timed_out") is True,
                "digest_ok": payload.get("digest_ok") is True,
                "approved_sha256": _string(payload.get("approved_sha256")),
                "acceptance_sha256_before": _string(
                    payload.get("acceptance_sha256_before")
                ),
                "acceptance_sha256_after": _string(
                    payload.get("acceptance_sha256_after")
                ),
                "duration_seconds": _number(payload.get("duration_seconds")),
            }
            prompt_index = _int(payload.get("prompt_index"))
            if prompt_index is not None:
                event["prompt_index"] = prompt_index
            lines.append(json.dumps(event))
        elif kind in {"goal_accepted", "goal_rejected", "goal_exhausted"}:
            event = {
                "type": kind,
                "reason": _string(payload.get("reason")),
            }
            prompt_index = _int(payload.get("prompt_index"))
            if prompt_index is not None:
                event["prompt_index"] = prompt_index
            lines.append(json.dumps(event))
        elif kind == "run_end":
            lines.append(json.dumps({"type": "agent_end"}))
    return [f"{line}\n" for line in lines]


def write_satyrn_agent_trace(state_root: Path, destination: Path) -> bool:
    """Write the Pi trace for the trusted satyrn-agent session logs."""
    events_paths = _session_event_paths(state_root)
    if not events_paths:
        return False
    content = "".join("".join(_lines(path)) for path in events_paths)
    destination.parent.mkdir(parents=True, exist_ok=True)
    destination.write_text(content, encoding="utf-8")
    return True


def read_satyrn_agent_effective_configuration(
    state_root: Path,
) -> dict[str, object] | None:
    """Return the newest satyrn-agent effective configuration payload, if any."""
    events_paths = _session_event_paths(state_root)
    if not events_paths:
        return None
    configuration: dict[str, object] | None = None
    for events_path in events_paths:
        configuration = _latest_configuration(events_path, configuration)
    return configuration


def _latest_configuration(
    events_path: Path, configuration: dict[str, object] | None
) -> dict[str, object] | None:
    for record in _records(events_path):
        if _string(record.get("kind")) != "configuration_effective":
            continue
        payload = _object(record.get("payload"))
        remediations = _string(payload.get("remediations"))
        context_files = payload.get("context_files")
        skills = payload.get("skills")
        if (
            not remediations
            or not isinstance(context_files, bool)
            or not isinstance(skills, bool)
        ):
            continue
        configuration = {
            "remediations": remediations,
            "context_files": context_files,
            "skills": skills,
            "skill_paths": list(_strings(payload.get("skill_paths"))),
            "extension_paths": list(_strings(payload.get("extension_paths"))),
        }
        tool_allowlist = payload.get("tool_allowlist")
        if isinstance(tool_allowlist, list) and all(
            isinstance(item, str) for item in tool_allowlist
        ):
            configuration["tool_allowlist"] = list(tool_allowlist)
        keep_recent = _int(payload.get("compaction_keep_recent_tokens"))
        if keep_recent is not None:
            configuration["compaction_keep_recent_tokens"] = keep_recent
        model_profile = _model_profile(payload)
        if model_profile is not None:
            configuration["model_profile"] = model_profile
        completion_followups = _completion_followups(payload)
        if completion_followups is not None:
            configuration["completion_followups"] = completion_followups
        acceptance_verification = _acceptance_verification(payload)
        if acceptance_verification is not None:
            configuration["acceptance_verification"] = acceptance_verification
    return configuration


def read_satyrn_agent_offload_evidence(state_root: Path) -> str:
    """Return offload evidence from the trusted satyrn-agent session logs."""
    evidence = ""
    for events_path in _session_event_paths(state_root):
        for record in _records(events_path):
            if _string(record.get("kind")) != "offload_evidence":
                continue
            payload = _object(record.get("payload"))
            backend = _string(payload.get("backend"))
            gpu = _string(payload.get("gpu"))
            model = _string(payload.get("model"))
            offload_state = _string(payload.get("offload_state"))
            if not backend or not gpu or not model or not offload_state:
                continue
            evidence = f"{backend}; {gpu}; offload {offload_state}; model {model}"
    return evidence
