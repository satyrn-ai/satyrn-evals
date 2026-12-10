"""Throwaway spike for Pydantic Evals timeouts, lifecycle hooks, and grading."""

from __future__ import annotations

import argparse
import asyncio
from dataclasses import dataclass
import importlib.metadata
import json
import os
from pathlib import Path
import platform
import re
import shutil
import signal
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any

import anyio
from pydantic_evals import Case, Dataset
from pydantic_evals.evaluators import EvaluationReason, Evaluator, EvaluatorContext
from pydantic_evals.lifecycle import CaseLifecycle
from pydantic_evals.reporting import EvaluationReportAdapter, ReportCase, ReportCaseFailure

TIMEOUT = 0.7
STUB_DATASET_VERSION = "1"
CHILD_PROGRAM = r"""
import json
import os
import subprocess
import sys
import time

grandchild = subprocess.Popen(
    [sys.executable, "-c", "import time; time.sleep(30)"],
)
print(json.dumps({"child": os.getpid(), "grandchild": grandchild.pid}), flush=True)
time.sleep(30)
"""


class RecordingLifecycle(CaseLifecycle[dict[str, str], Any, Any]):
    def __init__(self, case: Case, root: Path, events: list[dict[str, Any]]) -> None:
        super().__init__(case)
        self.root = root
        self.events = events
        self.workspace: Path | None = None

    async def setup(self) -> None:
        self.workspace = Path(tempfile.mkdtemp(prefix=f"{self.case.name}-", dir=self.root))
        self.case.inputs["workspace"] = str(self.workspace)
        self.events.append({"event": "setup", "case": self.case.name})

    async def teardown(self, result: ReportCase | ReportCaseFailure | None) -> None:
        event: dict[str, Any] = {
            "event": "teardown",
            "case": self.case.name,
            "result_type": type(result).__name__ if result is not None else None,
        }
        if isinstance(result, ReportCaseFailure):
            event["error_message"] = result.error_message
        self.events.append(event)
        if self.workspace is not None:
            shutil.rmtree(self.workspace)
            self.events[-1]["workspace_exists_after_cleanup"] = self.workspace.exists()


async def start_process_group() -> tuple[asyncio.subprocess.Process, dict[str, int]]:
    process = await asyncio.create_subprocess_exec(
        sys.executable,
        "-u",
        "-c",
        CHILD_PROGRAM,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
        start_new_session=True,
    )
    assert process.stdout is not None
    line = await asyncio.wait_for(process.stdout.readline(), timeout=2)
    pids = json.loads(line)
    return process, pids


def process_rows(pids: dict[str, int]) -> dict[str, Any]:
    rows: dict[str, Any] = {}
    for name, pid in pids.items():
        result = subprocess.run(
            ["ps", "-o", "pid=,ppid=,pgid=,stat=,command=", "-p", str(pid)],
            capture_output=True,
            text=True,
            check=False,
        )
        rows[name] = {"pid": pid, "present": bool(result.stdout.strip()), "ps": result.stdout.strip()}
    return rows


async def wait_until_gone(pids: dict[str, int]) -> dict[str, Any]:
    rows = process_rows(pids)
    for _ in range(20):
        if not any(row["present"] for row in rows.values()):
            break
        await asyncio.sleep(0.05)
        rows = process_rows(pids)
    return rows


async def async_timeout(root: Path) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    observed: dict[str, Any] = {}

    async def task(inputs: dict[str, str]) -> str:
        if inputs["mode"] == "fail":
            raise RuntimeError("ordinary failure")
        process, pids = await start_process_group()
        observed["pids"] = pids
        try:
            await process.wait()
        except asyncio.CancelledError:
            observed["cancellation_received"] = True
            with anyio.CancelScope(shield=True):
                os.killpg(process.pid, signal.SIGKILL)
                observed["group_kill_sent"] = True
                await process.wait()
                observed["group_kill_returncode"] = process.returncode
            raise
        raise AssertionError("the child must sleep past the deadline")

    dataset = Dataset[dict[str, str], str, Any](
        name="async-timeout",
        cases=[
            Case(name="stopped", inputs={"mode": "stop", "root": str(root)}),
            Case(name="failed", inputs={"mode": "fail", "root": str(root)}),
        ],
    )
    report = await dataset.evaluate(
        task,
        progress=False,
        max_concurrency=1,
        task_timeout=TIMEOUT,
        lifecycle=lambda case: RecordingLifecycle(case, root, events),
    )
    observed.update(
        failures=[{"name": failure.name, "error_message": failure.error_message} for failure in report.failures],
        successful_cases=[case.name for case in report.cases],
        lifecycle_events=events,
        processes_after_report=await wait_until_gone(observed["pids"]),
        rendered_report=report.render(),
    )
    return observed


def start_sync_process_group() -> tuple[subprocess.Popen[str], dict[str, int]]:
    process = subprocess.Popen(
        [sys.executable, "-u", "-c", CHILD_PROGRAM],
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        start_new_session=True,
    )
    assert process.stdout is not None
    pids = json.loads(process.stdout.readline())
    return process, pids


async def sync_timeout(root: Path) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    observed: dict[str, Any] = {}
    worker_done = threading.Event()
    process_holder: list[subprocess.Popen[str]] = []

    def task(inputs: dict[str, str]) -> str:
        process, pids = start_sync_process_group()
        process_holder.append(process)
        observed["pids"] = pids
        try:
            time.sleep(3)
            process.wait()
            return "late result"
        finally:
            worker_done.set()

    dataset = Dataset[dict[str, str], str, Any](
        name="sync-timeout",
        cases=[Case(name="sync-stopped", inputs={"root": str(root)})],
    )
    started = time.monotonic()
    report = await dataset.evaluate(
        task,
        progress=False,
        task_timeout=TIMEOUT,
        lifecycle=lambda case: RecordingLifecycle(case, root, events),
    )
    observed["seconds_to_report"] = round(time.monotonic() - started, 3)
    observed["worker_done_at_report"] = worker_done.is_set()
    observed["processes_at_report"] = process_rows(observed["pids"])
    observed["failures"] = [failure.error_message for failure in report.failures]
    observed["lifecycle_events"] = events

    process = process_holder[0]
    os.killpg(process.pid, signal.SIGKILL)
    process.wait()
    worker_finished = worker_done.wait(timeout=4)
    observed["manual_cleanup"] = {
        "worker_finished_after_abandon": worker_finished,
        "processes": await wait_until_gone(observed["pids"]),
    }
    return observed


async def repeated_timeout(root: Path) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    observed: dict[str, Any] = {"calls": []}
    calls = 0

    async def task(inputs: dict[str, str]) -> str:
        nonlocal calls
        calls += 1
        observed["calls"].append(calls)
        if calls > 1:
            return f"ok-{calls}"
        process, pids = await start_process_group()
        observed["pids"] = pids
        try:
            await process.wait()
        except asyncio.CancelledError:
            with anyio.CancelScope(shield=True):
                os.killpg(process.pid, signal.SIGKILL)
                await process.wait()
            raise
        raise AssertionError("the first child must sleep past the deadline")

    dataset = Dataset[dict[str, str], str, Any](
        name="repeated-timeout",
        cases=[Case(name="repeated", inputs={"root": str(root)})],
    )
    report = await dataset.evaluate(
        task,
        progress=False,
        repeat=3,
        max_concurrency=1,
        task_timeout=TIMEOUT,
        lifecycle=lambda case: RecordingLifecycle(case, root, events),
    )
    groups = report.case_groups()
    observed.update(
        successful_cases=[{"name": case.name, "output": case.output} for case in report.cases],
        failures=[{"name": failure.name, "error_message": failure.error_message} for failure in report.failures],
        lifecycle_events=events,
        group_runs=len(groups[0].runs) if groups else None,
        group_failures=len(groups[0].failures) if groups else None,
        processes_after_report=await wait_until_gone(observed["pids"]),
    )
    return observed


@dataclass
class PytestGrader(Evaluator[dict[str, str], str, Any]):
    grader_file: str
    expected_ids: tuple[str, ...]

    async def evaluate(self, ctx: EvaluatorContext[dict[str, str], str, Any]) -> dict[str, EvaluationReason[bool]]:
        workspace = Path(ctx.inputs["workspace"])
        grader_file = Path(self.grader_file)
        env = dict(os.environ)
        env["SPIKE_WORKSPACE"] = str(workspace)
        env["PYTEST_DISABLE_PLUGIN_AUTOLOAD"] = "1"
        process = await asyncio.create_subprocess_exec(
            sys.executable,
            "-m",
            "pytest",
            "-q",
            "-rA",
            "--tb=short",
            "-p",
            "no:cacheprovider",
            f"--rootdir={grader_file.parent}",
            f"--confcutdir={grader_file.parent}",
            str(grader_file),
            cwd=grader_file.parent,
            env=env,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.STDOUT,
        )
        stdout_bytes, _ = await process.communicate()
        output = stdout_bytes.decode()
        passed_ids = set(re.findall(r"^PASSED\s+(\S+)", output, flags=re.MULTILINE))
        self.last_output = output
        self.last_returncode = process.returncode
        return {
            expected_id: EvaluationReason(
                value=expected_id in passed_ids,
                reason="PASSED in pytest output" if expected_id in passed_ids else "missing from pytest output",
            )
            for expected_id in self.expected_ids
        }


async def graded_trial(root: Path) -> dict[str, Any]:
    events: list[dict[str, Any]] = []
    grader_file = Path(__file__).with_name("grader_test.py")
    expected_ids = (
        "grader_test.py::test_artifact_exists",
        "grader_test.py::test_artifact_contents",
        "grader_test.py::test_intentionally_missing",
    )
    grader = PytestGrader(str(grader_file), expected_ids)

    async def task(inputs: dict[str, str]) -> str:
        workspace = Path(inputs["workspace"])
        artifact = workspace / "artifact.txt"
        artifact.write_text("satyrn\n", encoding="utf-8")
        return str(artifact)

    dataset = Dataset[dict[str, str], str, Any](
        name="graded-trial",
        cases=[Case(name="graded", inputs={"root": str(root)})],
        evaluators=[grader],
    )
    report = await dataset.evaluate(
        task,
        progress=False,
        lifecycle=lambda case: RecordingLifecycle(case, root, events),
    )
    run_json = root / "run.json"
    run_json.write_bytes(EvaluationReportAdapter.dump_json(report, indent=2) + b"\n")
    restored = EvaluationReportAdapter.validate_json(run_json.read_bytes())
    case = report.cases[0]
    return {
        "assertions": {name: {"value": result.value, "reason": result.reason} for name, result in case.assertions.items()},
        "evaluator_failures": case.evaluator_failures,
        "grader_returncode": grader.last_returncode,
        "grader_output": grader.last_output,
        "lifecycle_events": events,
        "run_json": str(run_json),
        "round_trip_cases": len(restored.cases),
    }


async def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("scenario", choices=["async", "sync", "repeat", "graded", "all"])
    parser.add_argument("--output-dir", type=Path, required=True)
    args = parser.parse_args()
    root = args.output_dir.resolve()
    root.mkdir(parents=True, exist_ok=True)

    observations: dict[str, Any] = {
        "environment": {
            "os": platform.platform(),
            "python": sys.version,
            "pydantic-evals": importlib.metadata.version("pydantic-evals"),
            "pydantic-ai-slim": importlib.metadata.version("pydantic-ai-slim"),
            "pytest": importlib.metadata.version("pytest"),
            "task_timeout_seconds": TIMEOUT,
            "stub_dataset_version": STUB_DATASET_VERSION,
        }
    }
    scenarios = {
        "async": async_timeout,
        "sync": sync_timeout,
        "repeat": repeated_timeout,
        "graded": graded_trial,
    }
    selected = list(scenarios) if args.scenario == "all" else [args.scenario]
    for name in selected:
        scenario_root = root / name
        scenario_root.mkdir(exist_ok=True)
        observations[name] = await scenarios[name](scenario_root)
    observations_file = root / "observations.json"
    observations_file.write_text(json.dumps(observations, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(observations, indent=2))


if __name__ == "__main__":
    asyncio.run(main())
