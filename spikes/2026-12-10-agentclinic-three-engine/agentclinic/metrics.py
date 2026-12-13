"""Turn one trial directory into the run capture metrics.

Reads the agent trace and the inference log. Reports a value that no source
holds as "missing", never as zero, because zero is a measured result.
"""

from __future__ import annotations

import json
import re
import statistics
import sys
from pathlib import Path

WINDOW_TOKENS = 32000

_EVAL_TIME = re.compile(
    r"eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens "
    r"\(\s*[\d.]+ ms per token,\s*([\d.]+) tokens per second\)"
)
_PROMPT_TIME = re.compile(
    r"prompt eval time\s*=\s*([\d.]+) ms /\s*(\d+) tokens "
    r"\(\s*[\d.]+ ms per token,\s*([\d.]+) tokens per second\)"
)


def _find_trace(trial: Path) -> Path | None:
    direct = trial / "agent.trace.jsonl"
    if direct.is_file():
        return direct
    found = sorted(trial.rglob("agent-trajectory.jsonl"))
    return found[0] if found else None


def _find_inference_logs(trial: Path) -> list[Path]:
    """Return each inference log once, whichever layout the engine uses."""
    seen: dict[Path, None] = {}
    for path in trial.rglob("inference.*.log"):
        if path.is_file():
            seen[path.resolve()] = None
    return sorted(seen)


def _metrics_from_trace(path: Path) -> dict:
    turns = 0
    tool_calls = 0
    failed = 0
    compactions = 0
    compaction_seen = False
    tokens = {"input": 0, "output": 0, "total": 0}
    saw_usage = False

    for line in path.read_text().splitlines():
        if not line.strip():
            continue
        event = json.loads(line)
        kind = event.get("type")
        if kind == "turn_end":
            turns += 1
        elif kind == "tool_execution_end":
            tool_calls += 1
            message = event.get("message") or {}
            if event.get("isError") or message.get("isError"):
                failed += 1
        elif kind == "compaction_end":
            # One compaction writes a start event and an end event. Count the
            # completed cycle, and record that the path was exercised.
            compactions += 1
            compaction_seen = True
        elif kind == "compaction_start":
            compaction_seen = True
        elif kind == "message_end":
            message = event.get("message") or {}
            usage = message.get("usage")
            if message.get("role") == "assistant" and usage:
                saw_usage = True
                tokens["input"] += usage.get("input") or 0
                tokens["output"] += usage.get("output") or 0
                tokens["total"] += usage.get("totalTokens") or 0

    return {
        "turns": turns,
        "tool_calls": tool_calls,
        "failed_tool_calls": failed,
        "tokens": tokens if saw_usage else "missing",
        "compactions": {"count": compactions, "exercised": compaction_seen},
    }


def _metrics_from_inference(paths: list[Path]) -> tuple[dict | str, dict | str]:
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

    rate = {
        "output_median": round(statistics.median(output_rates), 3) if output_rates else "missing",
        "prompt_median": round(statistics.median(prompt_rates), 3) if prompt_rates else "missing",
        "requests": len(output_rates),
    }
    if not prompt_sizes:
        return rate, "missing"
    peak = max(prompt_sizes)
    return rate, {
        "peak_prompt_tokens": peak,
        "window": WINDOW_TOKENS,
        "fraction": round(peak / WINDOW_TOKENS, 4),
    }


def run_metrics(trial: Path) -> dict:
    """Return the run capture metrics for one trial directory."""
    trial = Path(trial)
    trace = _find_trace(trial)
    if trace is None:
        trace_metrics = {
            "turns": "missing",
            "tool_calls": "missing",
            "failed_tool_calls": "missing",
            "tokens": "missing",
            "compactions": {"count": "missing", "exercised": False},
        }
    else:
        trace_metrics = _metrics_from_trace(trace)

    rate, budget = _metrics_from_inference(_find_inference_logs(trial))
    return {"trial": trial.name, **trace_metrics,
            "tokens_per_second": rate, "budget": budget}


def main(argv: list[str]) -> int:
    if len(argv) != 2:
        print("usage: python -m agentclinic.metrics <trial-dir>", file=sys.stderr)
        return 2
    print(json.dumps(run_metrics(Path(argv[1])), indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main(sys.argv))
