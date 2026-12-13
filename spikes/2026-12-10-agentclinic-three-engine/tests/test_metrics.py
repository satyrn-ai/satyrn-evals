"""Tests for the run-metrics extractor.

The extractor turns one trial directory into the run capture metrics. These
tests guard two rules that a reviewer depends on:

1. A source that exists and holds zero is reported as zero.
2. A source that does not exist is reported as "missing", never as zero.
"""

from __future__ import annotations

import json
import tempfile
import unittest
from pathlib import Path

from agentclinic.metrics import run_metrics


def event(kind: str, **fields) -> str:
    return json.dumps({"type": kind, **fields}) + "\n"


def trace_text(*, turns: int = 2, tool_errors: int = 0) -> str:
    lines = [event("session", version=3), event("agent_start")]
    for index in range(turns):
        lines.append(event("turn_start"))
        lines.append(
            event(
                "message_end",
                message={
                    "role": "assistant",
                    "usage": {"input": 100, "output": 20, "totalTokens": 120},
                },
            )
        )
        lines.append(event("tool_execution_start", toolName="bash"))
        lines.append(
            event(
                "tool_execution_end",
                toolName="bash",
                isError=index < tool_errors,
                message={"isError": index < tool_errors},
            )
        )
        lines.append(event("turn_end"))
    lines.append(event("agent_end"))
    return "".join(lines)


INFERENCE = """\
prompt eval time =     345.17 ms /   354 tokens (    0.98 ms per token,  1025.59 tokens per second)
eval time =    1172.60 ms /    47 tokens (   24.95 ms per token,    40.08 tokens per second)
prompt eval time =     785.78 ms /   915 tokens (    0.86 ms per token,  1164.45 tokens per second)
eval time =    1168.37 ms /    47 tokens (   24.86 ms per token,    40.23 tokens per second)
"""


class EngineLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.run = Path(self.temporary.name) / "custom-trial"
        self.run.mkdir()

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_counts_turns_tools_and_tokens(self) -> None:
        (self.run / "agent.trace.jsonl").write_text(trace_text(turns=3, tool_errors=1))
        (self.run / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["turns"], 3)
        self.assertEqual(metrics["tool_calls"], 3)
        self.assertEqual(metrics["failed_tool_calls"], 1)
        self.assertEqual(metrics["tokens"]["total"], 360)
        self.assertEqual(metrics["tokens"]["input"], 300)
        self.assertEqual(metrics["tokens"]["output"], 60)

    def test_reads_the_rate_and_the_prompt_size_from_the_inference_log(self) -> None:
        (self.run / "agent.trace.jsonl").write_text(trace_text())
        (self.run / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["tokens_per_second"]["requests"], 2)
        self.assertAlmostEqual(metrics["tokens_per_second"]["output_median"], 40.155)
        self.assertEqual(metrics["budget"]["peak_prompt_tokens"], 915)
        self.assertEqual(metrics["budget"]["window"], 32000)
        self.assertAlmostEqual(metrics["budget"]["fraction"], 0.0286, places=3)

    def test_an_absent_inference_log_is_missing_not_zero(self) -> None:
        (self.run / "agent.trace.jsonl").write_text(trace_text())

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["tokens_per_second"], "missing")
        self.assertEqual(metrics["budget"], "missing")

    def test_no_failed_tool_calls_is_zero_not_missing(self) -> None:
        (self.run / "agent.trace.jsonl").write_text(trace_text(tool_errors=0))

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["failed_tool_calls"], 0)

    def test_compactions_are_counted_and_marked_unexercised(self) -> None:
        (self.run / "agent.trace.jsonl").write_text(trace_text())

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["compactions"], {"count": 0, "exercised": False})

    def test_a_compaction_event_marks_the_path_exercised(self) -> None:
        text = trace_text() + event("compaction_start", reason="threshold")
        text += event("compaction_end")
        (self.run / "agent.trace.jsonl").write_text(text)

        metrics = run_metrics(self.run)

        self.assertEqual(metrics["compactions"], {"count": 1, "exercised": True})


class HarborLayoutTests(unittest.TestCase):
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.trial = Path(self.temporary.name) / "agentclinic__abc123"
        metadata = self.trial / "nono-metadata"
        (metadata / "inference-logs" / "env" / "nono-42").mkdir(parents=True)
        (metadata / "agent-trajectory.jsonl").write_text(trace_text(turns=4))
        (metadata / "inference-logs" / "env" / "nono-42" / "inference.stderr.log").write_text(
            INFERENCE
        )
        # A worker result file must not be mistaken for the trial record.
        (metadata / "inference-logs" / "env" / "nono-42" / "result.json").write_text("{}")

    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_finds_the_trace_and_the_inference_log_below_the_trial_root(self) -> None:
        metrics = run_metrics(self.trial)

        self.assertEqual(metrics["turns"], 4)
        self.assertEqual(metrics["tokens_per_second"]["requests"], 2)

    def test_reports_missing_when_the_trial_holds_no_trace(self) -> None:
        for path in self.trial.rglob("agent-trajectory.jsonl"):
            path.unlink()

        metrics = run_metrics(self.trial)

        self.assertEqual(metrics["turns"], "missing")
        self.assertEqual(metrics["tokens"], "missing")
        self.assertEqual(metrics["failed_tool_calls"], "missing")


if __name__ == "__main__":
    unittest.main()
