"""Prove ordered prompt sequences in one agent session."""

from __future__ import annotations

import asyncio
import json
from pathlib import Path
from typing import override
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import ValidationError

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import Inputs, content_hash
from satyrn_evals.runtime.attempt import prepare_attempt, run_agent_async
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.sandbox import AttemptSandbox
from satyrn_evals.sandbox.agent import SATYRN_AGENT, agent_for_model
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests import attempt_helpers
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    fixture_model_profile,
    make_host_executables,
)
from tests.cases.conftest import write_case
from tests.model_profile_helpers import model_settings


def _sequence_case(tmp_path: Path) -> LoadedCase:
    temporary = write_case(tmp_path / "repo")
    case_dir = temporary.case_dir
    (case_dir / "instruction.md").unlink()
    prompts = case_dir / "prompts"
    prompts.mkdir()
    (prompts / "02.md").write_text("Second prompt.\n")
    (prompts / "01.md").write_text("First prompt.\n")
    (case_dir / "case.yaml").write_text(
        (case_dir / "case.yaml")
        .read_text()
        .replace("  instruction: instruction.md\n", "  prompts: prompts\n")
    )
    entry = temporary.entry.model_copy(update={"sha256": content_hash(case_dir)})
    (temporary.root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": entry.id,
                        "sha256": entry.sha256,
                        "approved_by": entry.approved_by,
                    }
                ]
            }
        )
        + "\n"
    )
    return load_case(entry, temporary.root)


def test_inputs_require_exactly_one_prompt_source() -> None:
    with pytest.raises(ValidationError, match="exactly one"):
        Inputs.model_validate({"workspace": "workspace"})
    with pytest.raises(ValidationError, match="exactly one"):
        Inputs.model_validate(
            {
                "instruction": "instruction.md",
                "prompts": "prompts",
                "workspace": "workspace",
            }
        )


def test_loader_reads_prompts_in_sorted_order(tmp_path: Path) -> None:
    case = _sequence_case(tmp_path)
    assert case.prompts == ("First prompt.", "Second prompt.")
    assert case.instruction == "First prompt.\n\nSecond prompt."


def test_loader_rejects_an_empty_prompt_directory(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    (temporary.case_dir / "instruction.md").unlink()
    (temporary.case_dir / "prompts").mkdir()
    (temporary.case_dir / "case.yaml").write_text(
        (temporary.case_dir / "case.yaml")
        .read_text()
        .replace("  instruction: instruction.md\n", "  prompts: prompts\n")
    )
    entry = temporary.entry.model_copy(
        update={"sha256": content_hash(temporary.case_dir)}
    )
    (temporary.root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": entry.id,
                        "sha256": entry.sha256,
                        "approved_by": entry.approved_by,
                    }
                ]
            }
        )
        + "\n"
    )
    with pytest.raises(ValueError, match="no markdown"):
        load_case(entry, temporary.root)


def test_pi_sequence_uses_one_persistent_session() -> None:
    selected = agent_for_model(model_settings())
    state = Path("/state")
    commands = selected.commands_for(Path("/toolchain/pi"), ("one", "two"), state)
    assert len(commands) == 2
    for index, command in enumerate(commands):
        assert command[-1] == ("one", "two")[index]
        assert "--no-session" not in command
        assert "--session-dir" in command
        assert command[command.index("--session-dir") + 1] == str(state)
        assert command[command.index("--session-id") + 1] == "eval"


def test_satyrn_agent_sequence_uses_one_process(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    state = tmp_path / "state"
    commands = selected.commands_for(
        Path("/toolchain/satyrn-agent"), ("one", "two"), state
    )
    assert len(commands) == 1
    command = commands[0]
    assert "--prompt-sequence-file" in command
    assert command[command.index("--prompt-sequence-file") + 1] == str(
        state / "prompts.json"
    )
    assert "--non-interactive" in command


class _TraceRunner(FakeRunner):
    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        request.stdout_path.write_text('{"type": "turn_end"}\n')
        return result


def test_pi_sequence_runs_prompts_and_combines_the_trace(
    host_profile: Path, tmp_path: Path
) -> None:
    make_host_executables(host_profile)
    case = _sequence_case(tmp_path)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, case)
    runner = _TraceRunner()
    provider = FakeProvider(runner)
    server = FakeServer()

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=server),
    ):
        attempt.sandbox = AttemptSandbox(attempt, provider)
        asyncio.run(run_agent_async(attempt, provider))

    assert len(runner.requests) == 2
    first, second = runner.requests
    assert "--no-session" not in first.argv
    assert "--session-dir" in first.argv
    assert first.argv[first.argv.index("--session-dir") + 1] == str(
        attempt.sandbox.pi_state / "sequence"
    )
    assert (
        first.argv[first.argv.index("--session-dir") + 1]
        == second.argv[second.argv.index("--session-dir") + 1]
    )
    assert first.argv[-1] == "First prompt."
    assert second.argv[-1] == "Second prompt."
    for prompt_index, request in enumerate((first, second), start=1):
        assert request.timeout_seconds == 600
        for flag in (
            "--no-extensions",
            "--no-skills",
            "--no-prompt-templates",
            "--no-approve",
            "--no-mcp",
        ):
            assert flag in request.argv
        trace_part = attempt.artifacts / f"agent.trace.{prompt_index}.jsonl"
        assert trace_part.read_text().count("turn_end") == 1
    trace = attempt.artifacts / "agent.trace.jsonl"
    assert trace.read_text().count("turn_end") == 2
    metrics = run_metrics(
        attempt.artifacts,
        context_window=config.model_profile.settings.context_window,
    )
    assert metrics.turns == 2
    assert (attempt.artifacts / "prompts" / "01.md").read_text() == ("First prompt.\n")
    assert (attempt.artifacts / "prompts" / "02.md").read_text() == ("Second prompt.\n")


def test_satyrn_agent_sequence_writes_the_prompt_file_and_trace(
    tmp_path: Path,
) -> None:
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    case = _sequence_case(tmp_path)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    sandbox = AttemptSandbox(attempt, provider)
    events = (
        attempt.artifacts
        / "pi"
        / "satyrn-agent"
        / "sessions"
        / "session-one"
        / "events.jsonl"
    )
    events.parent.mkdir(parents=True)
    events.write_text(
        json.dumps({"kind": "run_start", "payload": {}})
        + "\n"
        + json.dumps({"kind": "run_end", "payload": {}})
        + "\n"
    )

    asyncio.run(sandbox.start())
    asyncio.run(sandbox.run_agent(case.prompts))

    assert len(runner.requests) == 1
    request = runner.requests[0]
    assert "--prompt-sequence-file" in request.argv
    index = request.argv.index("--prompt-sequence-file")
    prompt_file = Path(request.argv[index + 1])
    assert json.loads(prompt_file.read_text()) == [
        "First prompt.",
        "Second prompt.",
    ]
    assert request.timeout_seconds == 1200
    assert (attempt.artifacts / "prompts" / "01.md").read_text() == ("First prompt.\n")
    assert (attempt.artifacts / "prompts" / "02.md").read_text() == ("Second prompt.\n")
    assert (attempt.artifacts / "agent.trace.jsonl").is_file()
    asyncio.run(sandbox.close())
