"""Prove ordered prompt sequences in one agent session."""

from __future__ import annotations

import asyncio
import hashlib
import json
import subprocess
import sys
from pathlib import Path
from typing import override
from unittest.mock import AsyncMock, patch

import pytest
from pydantic import TypeAdapter, ValidationError

from satyrn_evals.cases.loader import LoadedCase, load_case
from satyrn_evals.cases.model import Inputs, Sha256Hex, content_hash
from satyrn_evals.runtime.attempt import Attempt, prepare_attempt, run_agent_async
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.metrics import run_metrics
from satyrn_evals.runtime.sandbox import AttemptSandbox, AttemptStageError
from satyrn_evals.sandbox.agent import (
    PI_AGENT,
    SATYRN_AGENT,
    SATYRN_AGENT_PAX,
    SUBSTITUTE_AGENT,
    agent_for_model,
)
from satyrn_evals.sandbox.process import CommandRequest, CommandResult
from tests import attempt_helpers
from tests.attempt_helpers import (
    FakeProvider,
    FakeRunner,
    FakeServer,
    fixture_model_profile,
    make_host_executables,
)
from tests.cases.conftest import TemporaryCase, write_case
from tests.model_profile_helpers import model_settings

FIRST_PROMPT: str = "First prompt."
SECOND_PROMPT: str = "Second prompt."
THIRD_PROMPT: str = "Third prompt."


def _approve(temporary: TemporaryCase) -> Sha256Hex:
    """Approve the edited case by updating its manifest content hash."""
    sha256 = content_hash(temporary.case_dir)
    (temporary.root / "cases" / "manifest.json").write_text(
        json.dumps(
            {
                "cases": [
                    {
                        "id": temporary.entry.id,
                        "sha256": sha256,
                        "approved_by": temporary.entry.approved_by,
                    }
                ]
            }
        )
        + "\n"
    )
    return sha256


def _load_sequence_case(
    temporary: TemporaryCase,
    prompts: tuple[str, ...],
) -> LoadedCase:
    """Turn one written case into a case with a prompt directory input."""
    case_dir = temporary.case_dir
    (case_dir / "instruction.md").unlink()
    directory = case_dir / "prompts"
    directory.mkdir()
    for index, prompt in enumerate(prompts, start=1):
        (directory / f"{index:02d}.md").write_text(prompt + "\n")
    (case_dir / "case.yaml").write_text(
        (case_dir / "case.yaml")
        .read_text()
        .replace("  instruction: instruction.md\n", "  prompts: prompts\n")
    )
    sha256 = _approve(temporary)
    entry = temporary.entry.model_copy(update={"sha256": sha256})
    return load_case(entry, temporary.root)


def _sequence_case(
    tmp_path: Path,
    prompts: tuple[str, ...] = (FIRST_PROMPT, SECOND_PROMPT),
) -> LoadedCase:
    """Return one approved case whose input is an ordered prompt sequence."""
    return _load_sequence_case(write_case(tmp_path / "repo"), prompts)


def _start_agent(
    host_profile: Path,
    tmp_path: Path,
    case: LoadedCase,
    runner: FakeRunner,
) -> tuple[Attempt, FakeProvider]:
    """Prepare one trial and its sandbox for the agent phase."""
    make_host_executables(host_profile)
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_profile,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
    )
    attempt = prepare_attempt("pydantic-evals", config, case)
    provider = FakeProvider(runner)
    attempt.sandbox = AttemptSandbox(attempt, provider)
    return attempt, provider


def _run_agent(
    host_profile: Path,
    tmp_path: Path,
    case: LoadedCase,
    runner: FakeRunner,
) -> Attempt:
    """Run the agent phase of one trial against a fake sandbox provider."""
    attempt, provider = _start_agent(host_profile, tmp_path, case, runner)
    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=FakeServer()),
    ):
        asyncio.run(run_agent_async(attempt, provider))
    return attempt


INPUTS_ADAPTER: TypeAdapter[Inputs] = TypeAdapter(Inputs)


def test_inputs_require_exactly_one_prompt_source() -> None:
    with pytest.raises(ValidationError):
        INPUTS_ADAPTER.validate_python({"workspace": "workspace"})
    with pytest.raises(ValidationError):
        INPUTS_ADAPTER.validate_python(
            {
                "instruction": "instruction.md",
                "prompts": "prompts",
                "workspace": "workspace",
            }
        )


def test_loader_reads_prompts_in_sorted_order(tmp_path: Path) -> None:
    case = _sequence_case(tmp_path)
    assert case.prompts == (FIRST_PROMPT, SECOND_PROMPT)
    assert case.instruction == f"{FIRST_PROMPT}\n\n{SECOND_PROMPT}"


def test_loader_rejects_an_empty_prompt_directory(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    (temporary.case_dir / "instruction.md").unlink()
    (temporary.case_dir / "prompts").mkdir()
    (temporary.case_dir / "case.yaml").write_text(
        (temporary.case_dir / "case.yaml")
        .read_text()
        .replace("  instruction: instruction.md\n", "  prompts: prompts\n")
    )
    sha256 = _approve(temporary)
    entry = temporary.entry.model_copy(update={"sha256": sha256})
    with pytest.raises(ValueError, match="no markdown"):
        load_case(entry, temporary.root)


def test_loader_rejects_an_empty_prompt_file(tmp_path: Path) -> None:
    temporary = write_case(tmp_path / "repo")
    (temporary.case_dir / "instruction.md").unlink()
    directory = temporary.case_dir / "prompts"
    directory.mkdir()
    (directory / "01.md").write_text(FIRST_PROMPT + "\n")
    (directory / "02.md").write_text("\n")
    (temporary.case_dir / "case.yaml").write_text(
        (temporary.case_dir / "case.yaml")
        .read_text()
        .replace("  instruction: instruction.md\n", "  prompts: prompts\n")
    )
    sha256 = _approve(temporary)
    entry = temporary.entry.model_copy(update={"sha256": sha256})
    with pytest.raises(ValueError, match="prompt file is empty"):
        load_case(entry, temporary.root)


def test_pi_sequence_uses_one_persistent_session(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    state = tmp_path / "state"
    prompts = (FIRST_PROMPT, SECOND_PROMPT)
    commands = selected.commands_for(Path("/toolchain/pi"), prompts, state)
    assert len(commands) == 2
    for command, prompt in zip(commands, prompts, strict=True):
        assert command[-1] == prompt
        assert "--no-session" not in command
        assert command[command.index("--model") + 1] == "satyrn-local/qwen3.8-27b"
        assert command[command.index("--session-dir") + 1] == str(state)
        assert command[command.index("--session-id") + 1] == "eval"


def test_satyrn_agent_sequence_uses_one_process(tmp_path: Path) -> None:
    """The satyrn-agent adapter sends the whole sequence in one process."""
    selected = agent_for_model(model_settings(), SATYRN_AGENT)
    state = tmp_path / "state"
    commands = selected.commands_for(
        Path("/toolchain/satyrn-agent"), (FIRST_PROMPT, SECOND_PROMPT), state
    )
    assert len(commands) == 1
    command = commands[0]
    assert "--prompt-sequence-file" in command
    assert command[command.index("--prompt-sequence-file") + 1] == str(
        state / "prompts.json"
    )
    assert "--non-interactive" in command


def test_satyrn_agent_pax_sequence_keeps_the_pax_ui(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings(), SATYRN_AGENT_PAX)
    state = tmp_path / "state"
    commands = selected.commands_for(
        Path("/toolchain/satyrn-agent"), (FIRST_PROMPT, SECOND_PROMPT), state
    )
    assert len(commands) == 1
    command = commands[0]
    assert command[:3] == ("/toolchain/satyrn-agent", "--ui", "pax")
    assert command[command.index("--prompt-sequence-file") + 1] == str(
        state / "prompts.json"
    )


def test_pi_single_prompt_keeps_the_frozen_command(tmp_path: Path) -> None:
    selected = agent_for_model(model_settings())
    executable = Path("/toolchain/pi")
    commands = selected.commands_for(executable, (FIRST_PROMPT,), tmp_path)
    assert commands == (selected.command_factory(executable, FIRST_PROMPT),)
    assert "--no-session" in commands[0]


def test_an_agent_without_a_sequence_contract_refuses_a_sequence(
    tmp_path: Path,
) -> None:
    agent = PI_AGENT
    with pytest.raises(ValueError, match="does not support prompt sequences"):
        agent.commands_for(
            Path("/toolchain/pi"), (FIRST_PROMPT, SECOND_PROMPT), tmp_path
        )
    with pytest.raises(ValueError, match="at least one prompt"):
        agent.commands_for(Path("/toolchain/pi"), (), tmp_path)


class _TraceRunner(FakeRunner):
    """Write one response event to the trace path of each agent command."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        request.stdout_path.write_text('{"type": "turn_end"}\n')
        return result


class _StoppingRunner(_TraceRunner):
    """Fail the second agent command, so the third prompt must not run."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        if len(self.requests) == 2:
            return CommandResult(3, result.started_at, result.finished_at, None)
        return result


class _RaisingRunner(_TraceRunner):
    """Raise from the second agent command after it wrote its trace part."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        if len(self.requests) == 2:
            raise RuntimeError("worker died")
        return result


def test_pi_sequence_runs_prompts_and_combines_the_trace(
    host_profile: Path, tmp_path: Path
) -> None:
    case = _sequence_case(tmp_path)
    runner = _TraceRunner()

    attempt = _run_agent(host_profile, tmp_path, case, runner)

    assert attempt.sandbox is not None
    assert len(runner.requests) == 2
    first, second = runner.requests
    assert "--no-session" not in first.argv
    state_dir = str(attempt.sandbox.pi_state / "sequence")
    assert first.argv[first.argv.index("--session-dir") + 1] == state_dir
    assert second.argv[second.argv.index("--session-dir") + 1] == state_dir
    assert first.argv[-1] == FIRST_PROMPT
    assert second.argv[-1] == SECOND_PROMPT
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
    assert (
        run_metrics(
            attempt.artifacts,
            context_window=attempt.config.model_profile.settings.context_window,
        ).turns
        == 2
    )
    prompts = attempt.artifacts / "prompts"
    assert (prompts / "01.md").read_text() == FIRST_PROMPT + "\n"
    assert (prompts / "02.md").read_text() == SECOND_PROMPT + "\n"
    assert (attempt.artifacts / "instruction.md").read_text() == (
        f"{FIRST_PROMPT}\n\n{SECOND_PROMPT}\n"
    )
    agent_config = json.loads((attempt.artifacts / "agent-config.json").read_text())
    assert agent_config["session"] == "sequence"
    assert attempt.agent_exit_code == 0


def test_satyrn_agent_sequence_writes_the_prompt_file_and_trace(
    tmp_path: Path,
) -> None:
    """The satyrn-agent trial sends one prompt sequence file and one trace."""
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
    assert json.loads(prompt_file.read_text()) == [FIRST_PROMPT, SECOND_PROMPT]
    assert request.timeout_seconds == 1200
    prompts = attempt.artifacts / "prompts"
    assert (prompts / "01.md").read_text() == FIRST_PROMPT + "\n"
    assert (prompts / "02.md").read_text() == SECOND_PROMPT + "\n"
    assert (attempt.artifacts / "agent.trace.jsonl").is_file()
    asyncio.run(sandbox.close())


def test_validation_prompt_limit_slices_prompts_and_applies_overrides(
    tmp_path: Path,
) -> None:
    host_path = attempt_helpers.write_sandbox_host(tmp_path)
    case = _sequence_case(tmp_path, prompts=(FIRST_PROMPT, SECOND_PROMPT, THIRD_PROMPT))
    config = EngineConfig(
        sandbox_provider="nono",
        host_profile_path=host_path,
        run_root=tmp_path / "run",
        model_profile=fixture_model_profile(tmp_path),
        agent=SATYRN_AGENT,
        prompt_limit=1,
        request_limit=40,
        timeout_seconds=300,
    )
    attempt = prepare_attempt("pydantic-evals", config, case, agent=SATYRN_AGENT)
    runner = FakeRunner()
    provider = FakeProvider(runner)
    attempt.sandbox = AttemptSandbox(attempt, provider)

    assert attempt.prompts == (FIRST_PROMPT,)
    assert (attempt.artifacts / "instruction.md").read_text() == FIRST_PROMPT + "\n"
    assert not (attempt.artifacts / "prompts").exists()
    agent_config = json.loads((attempt.artifacts / "agent-config.json").read_text())
    assert agent_config["session"] == "disabled"
    assert agent_config["prompt_limit"] == 1
    assert agent_config["prompt_count"] == 1
    assert agent_config["request_limit"] == 40
    assert agent_config["timeout_seconds"] == 300
    assert attempt.agent.timeout_seconds == 300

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
    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=FakeServer()),
    ):
        asyncio.run(run_agent_async(attempt, provider))

    assert len(runner.requests) == 1
    request = runner.requests[0]
    assert request.timeout_seconds == 300
    assert request.argv[request.argv.index("--request-limit") + 1] == "40"
    assert request.argv[request.argv.index("--prompt") + 1] == FIRST_PROMPT
    assert "--prompt-sequence-file" not in request.argv


def test_sequence_stops_at_the_first_failed_prompt(
    host_profile: Path, tmp_path: Path
) -> None:
    case = _sequence_case(tmp_path, prompts=(FIRST_PROMPT, SECOND_PROMPT, THIRD_PROMPT))
    runner = _StoppingRunner()

    attempt = _run_agent(host_profile, tmp_path, case, runner)

    assert [request.argv[-1] for request in runner.requests] == [
        FIRST_PROMPT,
        SECOND_PROMPT,
    ]
    trace = attempt.artifacts / "agent.trace.jsonl"
    assert trace.read_text().count("turn_end") == 2
    assert not (attempt.artifacts / "agent.trace.3.jsonl").exists()
    assert attempt.agent_exit_code == 3


def test_a_raising_runner_keeps_the_partial_trace(
    host_profile: Path, tmp_path: Path
) -> None:
    case = _sequence_case(tmp_path)
    runner = _RaisingRunner()
    attempt, provider = _start_agent(host_profile, tmp_path, case, runner)

    with (
        patch(
            "satyrn_evals.runtime.sandbox.LocalModelServer.start",
            new=AsyncMock(return_value=FakeServer()),
        ),
        pytest.raises(AttemptStageError, match="worker died"),
    ):
        asyncio.run(run_agent_async(attempt, provider))

    assert len(runner.requests) == 2
    trace = attempt.artifacts / "agent.trace.jsonl"
    assert trace.read_text().count("turn_end") == 2


class _TimeoutRunner(_TraceRunner):
    """Time out the first agent command with exit 124 and a cleanup fault."""

    @override
    async def run(self, request: CommandRequest) -> CommandResult:
        result = await super().run(request)
        return CommandResult(
            124,
            result.started_at,
            result.finished_at,
            "kill: cleanup fault",
            timed_out=True,
        )


def test_sequence_timeout_merge_keeps_timed_out_and_cleanup_fault(
    host_profile: Path, tmp_path: Path
) -> None:
    case = _sequence_case(tmp_path)
    runner = _TimeoutRunner()
    attempt, _ = _start_agent(host_profile, tmp_path, case, runner)

    async def run_sequence() -> CommandResult:
        assert attempt.sandbox is not None
        await attempt.sandbox.start()
        return await attempt.sandbox.run_agent(case.prompts)

    with patch(
        "satyrn_evals.runtime.sandbox.LocalModelServer.start",
        new=AsyncMock(return_value=FakeServer()),
    ):
        result = asyncio.run(run_sequence())

    assert result.timed_out is True
    assert result.exit_code == 124
    assert result.cleanup_error == "kill: cleanup fault"
    assert len(runner.requests) == 1


def test_sequence_merge_keeps_earlier_timed_out_over_later_step() -> None:
    first = CommandResult(124, "t0", "t1", "kill: cleanup fault", timed_out=True)
    second = CommandResult(0, "t1", "t2", None)

    merged = AttemptSandbox._merge_agent_results([first, second])

    assert merged.timed_out is True
    assert merged.cleanup_error == "kill: cleanup fault"


def test_sequence_merge_without_timeout_keeps_timed_out_false() -> None:
    results = [
        CommandResult(0, "t0", "t1", None),
        CommandResult(0, "t1", "t2", None),
    ]

    merged = AttemptSandbox._merge_agent_results(results)

    assert merged.timed_out is False


def test_scripted_substitute_runs_a_prompt_sequence(tmp_path: Path) -> None:
    prompts = (FIRST_PROMPT, SECOND_PROMPT)
    commands = SUBSTITUTE_AGENT.commands_for(Path(sys.executable), prompts, tmp_path)
    assert len(commands) == 2
    for command, prompt in zip(commands, prompts, strict=True):
        completed = subprocess.run(
            command, cwd=tmp_path, text=True, capture_output=True, check=True
        )
        events = [json.loads(line) for line in completed.stdout.splitlines()]
        assert [event["event"] for event in events] == ["start", "end"]
        assert (
            events[0]["instruction_sha256"]
            == hashlib.sha256(prompt.encode()).hexdigest()
        )
    assert list(tmp_path.rglob("*")) == []
