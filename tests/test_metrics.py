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
from typing import override
from unittest.mock import patch

from satyrn_evals.runtime.metrics import (
    BudgetPeak,
    Compactions,
    RunMetrics,
    TokenCounts,
    TokenRate,
    run_metrics,
)
from satyrn_evals.runtime.trajectory import MessageEnd, parse_trace

PINNED_WINDOW: int = 32768


def event(kind: str, **fields: object) -> str:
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


def tokens(metrics: RunMetrics) -> TokenCounts:
    value = metrics.tokens
    assert value != "missing"
    return value


def rate(metrics: RunMetrics) -> TokenRate:
    value = metrics.tokens_per_second
    assert value != "missing"
    return value


def output_median(metrics: RunMetrics) -> float:
    value = rate(metrics).output_median
    assert value != "missing"
    return value


def prompt_median(metrics: RunMetrics) -> float:
    value = rate(metrics).prompt_median
    assert value != "missing"
    return value


def budget(metrics: RunMetrics) -> BudgetPeak:
    value = metrics.budget
    assert value != "missing"
    return value


INFERENCE: str = """\
prompt eval time =     345.17 ms /   354 tokens (    0.98 ms per token,  1025.59 tokens per second)
eval time =    1172.60 ms /    47 tokens (   24.95 ms per token,    40.08 tokens per second)
prompt eval time =     785.78 ms /   915 tokens (    0.86 ms per token,  1164.45 tokens per second)
eval time =    1168.37 ms /    47 tokens (   24.86 ms per token,    40.23 tokens per second)
"""

FAKE_INFERENCE: str = """\
prompt eval time =    9990.00 ms /     999 tokens (   10.00 ms per token,  9990.00 tokens per second)
eval time =    9990.00 ms /     999 tokens (   10.00 ms per token,    99.90 tokens per second)
"""

FULL_CONTEXT_INFERENCE: str = """\
prompt eval time =    9990.00 ms /   32768 tokens (   10.00 ms per token,  9990.00 tokens per second)
eval time =    9990.00 ms /      47 tokens (   24.95 ms per token,    40.08 tokens per second)
"""


class EngineLayoutTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.trial = Path(self.temporary.name) / "custom-trial"
        self.trial.mkdir()

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_counts_turns_tools_and_tokens(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=3, tool_errors=1)
        )
        (self.trial / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.turns, 3)
        self.assertEqual(metrics.tool_calls, 3)
        self.assertEqual(metrics.failed_tool_calls, 1)
        self.assertEqual(tokens(metrics).total, 360)
        self.assertEqual(tokens(metrics).input, 300)
        self.assertEqual(tokens(metrics).output, 60)

    def test_trace_events_supply_rate_and_budget_without_inference_logs(
        self,
    ) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=1)
            + event(
                "token_rate",
                requests=2,
                output_median=40.0,
                prompt_median=1000.0,
            )
            + event("budget_peak", peak_prompt_tokens=16384, window=32768)
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(
            metrics.tokens_per_second,
            TokenRate(requests=2, output_median=40.0, prompt_median=1000.0),
        )
        self.assertEqual(
            metrics.budget,
            BudgetPeak(peak_prompt_tokens=16384, window=32768, fraction=0.5),
        )

    def test_trace_events_keep_the_largest_budget_and_log_wins(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=3)
            + event("token_rate", requests=2, output_median=40.0, prompt_median=1000.0)
            + event("budget_peak", peak_prompt_tokens=20000, window=32768)
            + event("budget_peak", peak_prompt_tokens=8000, window=32768)
            + event("token_rate", requests=9, output_median=99.0, prompt_median=99.0)
        )
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 20000)
        assert metrics.tokens_per_second != "missing"
        self.assertEqual(metrics.tokens_per_second.requests, 2)
        (self.trial / "inference.stderr.log").write_text(INFERENCE)
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)
        self.assertEqual(tokens(metrics).total, 360)
        self.assertEqual(output_median(metrics), 40.155)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)

    def test_malformed_trace_metric_events_do_not_break_the_trace(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=1)
            + '{"type": "token_rate"}\n'
            + event("token_rate", requests=1, output_median=40.0)
            + event("token_rate", requests=1, prompt_median=1000.0)
            + event("token_rate", requests=-1, output_median=40.0, prompt_median=1000.0)
            + event("token_rate", requests=1, output_median=-40.0, prompt_median=1000.0)
            + event("token_rate", requests=1, output_median=float("nan"))
            + '{"type": "token_rate", "requests": 1, "output_median": '
            + "1"
            + "0" * 400
            + ', "prompt_median": 1000.0}\n'
            + '{"type": "budget_peak", "peak_prompt_tokens": 10, "window": 0}\n'
            + '{"type": "budget_peak", "peak_prompt_tokens": 10}\n'
            + event("budget_peak", peak_prompt_tokens=-10, window=32768)
            + '{"type": "budget_peak", "peak_prompt_tokens": '
            + "1"
            + "0" * 400
            + ', "window": 32768}\n'
        )
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)
        self.assertEqual(metrics.turns, 1)
        self.assertEqual(metrics.trace, "measured")
        self.assertEqual(metrics.tokens_per_second, "missing")
        self.assertEqual(metrics.budget, "missing")

    def test_an_invalid_trace_metric_event_does_not_shadow_a_valid_one(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=1)
            + event("token_rate", requests=1, output_median=float("nan"))
            + event("budget_peak", peak_prompt_tokens=10, window=0)
            + event(
                "token_rate",
                requests=3,
                output_median=12.3456,
                prompt_median=1234.56789,
            )
            + event("budget_peak", peak_prompt_tokens=4096, window=8192)
        )
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)
        self.assertEqual(
            metrics.tokens_per_second,
            TokenRate(requests=3, output_median=12.346, prompt_median=1234.568),
        )
        self.assertEqual(
            metrics.budget,
            BudgetPeak(peak_prompt_tokens=4096, window=8192, fraction=0.5),
        )

    def test_a_malformed_non_final_line_reports_missing_trace_metrics(
        self,
    ) -> None:
        """A line before the end makes the whole trace unreadable.

        Only a partial final line may be skipped. A malformed line before it
        must not become measured zero activity, so every metric that comes
        from the trace is missing, while the inference log still reports what
        it measured. The trace state names the corruption, so a reader can
        tell it from a trace that does not exist.
        """
        (self.trial / "agent.trace.jsonl").write_text(
            trace_text(turns=2) + "{not json}\n" + event("turn_end")
        )
        (self.trial / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(metrics.tool_calls, "missing")
        self.assertEqual(metrics.failed_tool_calls, "missing")
        self.assertEqual(metrics.tokens, "missing")
        assert metrics.compactions.count == "missing"
        assert metrics.compactions.exercised == "missing"
        self.assertEqual(metrics.trace, "corrupt")
        self.assertEqual(rate(metrics).requests, 2)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)

    def test_a_malformed_terminated_final_line_is_corrupt(self) -> None:
        for ending in ("\n", "\r\n"):
            with self.subTest(ending=repr(ending)):
                (self.trial / "agent.trace.jsonl").write_text(
                    event("turn_end") + "{not json}" + ending
                )

                metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

                self.assertEqual(metrics.trace, "corrupt")
                self.assertEqual(metrics.turns, "missing")
                self.assertEqual(metrics.tool_calls, "missing")
                self.assertEqual(metrics.tokens, "missing")

    def test_blank_lines_are_allowed_only_at_the_end(self) -> None:
        path = self.trial / "agent.trace.jsonl"
        path.write_text(event("turn_end") + "\n")
        self.assertEqual(
            run_metrics(self.trial, context_window=PINNED_WINDOW).trace, "measured"
        )
        path.write_text(event("turn_end") + "\n" + event("turn_end"))
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)
        self.assertEqual(metrics.trace, "corrupt")
        self.assertEqual(metrics.turns, "missing")

    def test_invalid_trace_utf8_is_corrupt_and_keeps_inference_metrics(self) -> None:
        (self.trial / "agent.trace.jsonl").write_bytes(b'{"type":"turn_end"}\n\xff\n')
        (self.trial / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.trace, "corrupt")
        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(rate(metrics).requests, 2)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)

    def test_a_trace_read_error_is_corrupt_and_keeps_inference_metrics(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(event("turn_end"))
        (self.trial / "inference.stderr.log").write_text(INFERENCE)
        original = Path.read_bytes

        def fail_trace_read(path: Path) -> bytes:
            if path.name == "agent.trace.jsonl":
                raise PermissionError("trace read denied")
            return original(path)

        with patch.object(Path, "read_bytes", fail_trace_read):
            metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.trace, "corrupt")
        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(rate(metrics).requests, 2)

    def test_an_inference_log_read_error_is_not_hidden(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(event("turn_end"))
        (self.trial / "inference.stderr.log").write_text(INFERENCE)
        original = Path.read_text

        def fail_log_read(
            path: Path,
            encoding: str | None = None,
            errors: str | None = None,
            newline: str | None = None,
        ) -> str:
            if path.name == "inference.stderr.log":
                raise PermissionError("log read denied")
            return original(path, encoding=encoding, errors=errors, newline=newline)

        with (
            patch.object(Path, "read_text", fail_log_read),
            self.assertRaises(PermissionError),
        ):
            run_metrics(self.trial, context_window=PINNED_WINDOW)

    def test_reads_the_rate_and_the_prompt_size_from_the_inference_log(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.trace, "measured")

        self.assertEqual(rate(metrics).requests, 2)
        self.assertAlmostEqual(output_median(metrics), 40.155)
        self.assertAlmostEqual(prompt_median(metrics), 1095.02)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)
        self.assertEqual(budget(metrics).window, PINNED_WINDOW)
        self.assertAlmostEqual(budget(metrics).fraction, 0.0279, places=3)

    def test_the_token_budget_uses_the_selected_context_window(self) -> None:
        """The budget measures the peak prompt against the selected model.

        A model with another context window changes the reported fraction.
        """
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(INFERENCE)

        metrics = run_metrics(self.trial, context_window=915)

        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)
        self.assertEqual(budget(metrics).window, 915)
        self.assertEqual(budget(metrics).fraction, 1.0)

    def test_a_prompt_at_the_pinned_context_window_is_a_full_fraction(
        self,
    ) -> None:
        """The budget window is the pinned model context, so the peak fits it.

        The pinned model serves 32768 tokens of context. A prompt of that
        size fills the window exactly, so the reported fraction is 1.0.
        """
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(FULL_CONTEXT_INFERENCE)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(budget(metrics).peak_prompt_tokens, PINNED_WINDOW)
        self.assertEqual(budget(metrics).window, PINNED_WINDOW)
        self.assertEqual(budget(metrics).fraction, 1.0)

    def test_an_absent_inference_log_is_missing_not_zero(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.tokens_per_second, "missing")
        self.assertEqual(metrics.budget, "missing")

    def test_a_nested_or_linked_inference_log_cannot_change_the_metrics(
        self,
    ) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(INFERENCE)
        fake = self.trial / "scratch" / "inference.agent.log"
        fake.parent.mkdir()
        fake.write_text(FAKE_INFERENCE)
        (self.trial / "inference.stdout.log").symlink_to(fake)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(rate(metrics).requests, 2)
        self.assertAlmostEqual(prompt_median(metrics), 1095.02)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 915)

    def test_tokens_are_missing_when_the_trace_reports_no_usage(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            event("turn_end") + event("tool_execution_end", toolName="bash")
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.tokens, "missing")
        self.assertEqual(metrics.turns, 1)
        self.assertEqual(metrics.tool_calls, 1)

    def test_tokens_are_missing_when_usage_is_incomplete(self) -> None:
        for usage in (
            {"input": 10, "output": 5},
            {"input": "10", "output": 5, "totalTokens": 15},
        ):
            with self.subTest(usage=usage):
                (self.trial / "agent.trace.jsonl").write_text(
                    event(
                        "message_end",
                        message={"role": "assistant", "usage": usage},
                    )
                )

                metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

                self.assertEqual(metrics.tokens, "missing")

    def test_tokens_are_missing_when_any_usage_is_incomplete(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            event(
                "message_end",
                message={
                    "role": "assistant",
                    "usage": {"input": 10, "output": 5, "totalTokens": 15},
                },
            )
            + event(
                "message_end",
                message={"role": "assistant", "usage": {"input": 10, "output": 5}},
            )
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.tokens, "missing")

    def test_explicit_zero_usage_is_a_measured_zero(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(
            event(
                "message_end",
                message={
                    "role": "assistant",
                    "usage": {"input": 0, "output": 0, "totalTokens": 0},
                },
            )
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(
            tokens(metrics),
            TokenCounts(input=0, output=0, total=0),
        )

    def test_no_failed_tool_calls_is_zero_not_missing(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text(tool_errors=0))

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.failed_tool_calls, 0)

    def test_compactions_are_counted_and_marked_unexercised(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.compactions, Compactions(count=0, exercised=False))

    def test_a_compaction_event_marks_the_path_exercised(self) -> None:
        text = trace_text() + event("compaction_start", reason="threshold")
        text += event("compaction_end")
        (self.trial / "agent.trace.jsonl").write_text(text)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.compactions, Compactions(count=1, exercised=True))

    def test_parses_message_end_usage_into_a_typed_event(self) -> None:
        path = self.trial / "agent.trace.jsonl"
        path.write_text(trace_text(turns=1))

        message_ends = [
            parsed for parsed in parse_trace(path) if isinstance(parsed, MessageEnd)
        ]

        self.assertEqual(len(message_ends), 1)
        message = message_ends[0].message
        self.assertEqual(message.role, "assistant")
        assert message.usage is not None
        self.assertEqual(
            (message.usage.input, message.usage.output, message.usage.total),
            (100, 20, 120),
        )

    def test_reads_each_tool_failure_flag_form(self) -> None:
        for fields in (
            {"isError": True},
            {"message": {"isError": True}},
        ):
            with self.subTest(fields=fields):
                (self.trial / "agent.trace.jsonl").write_text(
                    event("tool_execution_end", toolName="bash", **fields)
                )

                metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

                self.assertEqual(metrics.failed_tool_calls, 1)

    def test_a_prompt_only_log_reports_a_request(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(
            "prompt eval time =     345.17 ms /   354 tokens "
            "(    0.98 ms per token,  1025.59 tokens per second)\n"
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(rate(metrics).requests, 1)
        self.assertEqual(rate(metrics).output_median, "missing")
        self.assertAlmostEqual(prompt_median(metrics), 1025.59)
        self.assertEqual(budget(metrics).peak_prompt_tokens, 354)

    def test_an_absent_rate_form_is_missing_on_its_own(self) -> None:
        (self.trial / "agent.trace.jsonl").write_text(trace_text())
        (self.trial / "inference.stderr.log").write_text(
            "eval time =    1172.60 ms /    47 tokens "
            "(   24.95 ms per token,    40.08 tokens per second)\n"
        )

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertAlmostEqual(output_median(metrics), 40.08)
        self.assertEqual(rate(metrics).prompt_median, "missing")
        self.assertEqual(metrics.budget, "missing")


class TrialLayoutTests(unittest.TestCase):
    @override
    def setUp(self) -> None:
        self.temporary = tempfile.TemporaryDirectory()
        self.trial = Path(self.temporary.name) / "agentclinic__abc123"
        metadata = self.trial / "nono-metadata"
        (metadata / "inference-logs" / "env" / "nono-42").mkdir(parents=True)
        (metadata / "agent-trajectory.jsonl").write_text(trace_text(turns=4))
        (
            metadata / "inference-logs" / "env" / "nono-42" / "inference.stderr.log"
        ).write_text(INFERENCE)
        # A worker result file must not be mistaken for the trial record.
        (metadata / "inference-logs" / "env" / "nono-42" / "result.json").write_text(
            "{}"
        )

    @override
    def tearDown(self) -> None:
        self.temporary.cleanup()

    def test_ignores_a_nested_trajectory(self) -> None:
        """Only the trusted root trace is measured, not a nested copy.

        The root trace holds the command output of the agent phase. A nested
        `agent-trajectory.jsonl` can come from the agent workspace, so the
        nested file must not supply the metrics.
        """
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.trace, "missing")
        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(metrics.tool_calls, "missing")
        self.assertEqual(metrics.tokens, "missing")

    def test_a_linked_trace_is_not_read(self) -> None:
        """A symbolic link at the root trace name must not be followed."""
        outside = Path(self.temporary.name) / "outside-trace.jsonl"
        outside.write_text(trace_text(turns=7))
        (self.trial / "agent.trace.jsonl").symlink_to(outside)

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(metrics.tool_calls, "missing")
        self.assertEqual(metrics.failed_tool_calls, "missing")
        self.assertEqual(metrics.tokens, "missing")
        assert metrics.compactions.count == "missing"
        assert metrics.compactions.exercised == "missing"

    def test_ignores_a_nested_inference_log(self) -> None:
        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.tokens_per_second, "missing")
        self.assertEqual(metrics.budget, "missing")

    def test_reports_missing_when_the_trial_holds_no_trace(self) -> None:
        for path in self.trial.rglob("agent-trajectory.jsonl"):
            path.unlink()

        metrics = run_metrics(self.trial, context_window=PINNED_WINDOW)

        self.assertEqual(metrics.turns, "missing")
        self.assertEqual(metrics.tool_calls, "missing")
        self.assertEqual(metrics.failed_tool_calls, "missing")
        self.assertEqual(metrics.tokens, "missing")
        assert metrics.compactions.count == "missing"
        assert metrics.compactions.exercised == "missing"


if __name__ == "__main__":
    unittest.main()
