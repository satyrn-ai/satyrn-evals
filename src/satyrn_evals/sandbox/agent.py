"""Freeze the coding agent, its command, and its declared toolchain."""

from __future__ import annotations

import hashlib
import json
import re
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import TYPE_CHECKING

from satyrn_evals.cases.acceptance import MANIFEST_FILENAME
from satyrn_evals.sandbox.pi_config import pi_model_id
from satyrn_evals.sandbox.pinned import pinned_block, pinned_string

if TYPE_CHECKING:
    from collections.abc import Callable, Mapping, Sequence

    from satyrn_evals.sandbox.model_profile import ModelSettings

PI_VERSION_ARGUMENT: str = "--version"
"""The one argument that asks the host Pi executable for its version."""

AGENT_VERSION_TIMEOUT_SECONDS: int = 60
"""The time limit for the one version probe of the host agent executable."""

_SEMANTIC_VERSION: re.Pattern[str] = re.compile(r"[0-9]+\.[0-9]+\.[0-9]+")
"""The complete semantic version that one agent version report must hold.

The whole report must be one `major.minor.patch` version. Pre-release
suffixes, a fourth part, and extra text name something other than the frozen
release, so the probe does not match a prefix of them.
"""


class AgentVersionError(ValueError):
    """The host agent executable did not report the pinned semantic version."""


def reported_pi_version(executable: Path) -> str:
    """Return the one semantic version that the host Pi executable reports.

    The supported `pi --version` output is one line on stdout with the version
    only. The probe reads stdout alone and refuses a non-empty stderr, because
    the two streams must not combine into one version. A suffix, a fourth part,
    or extra text is a fault and not a prefix match.
    """
    try:
        completed = subprocess.run(  # noqa: S603 - the host profile names the executable
            [str(executable), PI_VERSION_ARGUMENT],
            capture_output=True,
            text=True,
            timeout=AGENT_VERSION_TIMEOUT_SECONDS,
            check=False,
        )
    except (OSError, subprocess.SubprocessError) as error:
        raise AgentVersionError(
            f"The host profile agent executable does not run: {error}"
        ) from error
    if completed.returncode != 0:
        raise AgentVersionError(
            "The host profile agent executable exited "
            f"{completed.returncode} for {PI_VERSION_ARGUMENT}"
        )
    reported = completed.stdout.strip()
    diagnostic = completed.stderr.strip()
    if diagnostic:
        raise AgentVersionError(
            "The host profile agent executable writes text on stderr for "
            f"{PI_VERSION_ARGUMENT}, so the version report is ambiguous: "
            f"{diagnostic!r}"
        )
    if _SEMANTIC_VERSION.fullmatch(reported) is None:
        raise AgentVersionError(
            "The host profile agent executable reports no semantic version "
            f"for {PI_VERSION_ARGUMENT}: {reported!r}"
        )
    return reported


def require_satyrn_agent_version(executable: Path) -> str:
    """Require the host satyrn-agent executable to report the pinned version."""
    reported = reported_pi_version(executable)
    if reported != SATYRN_AGENT_VERSION:
        raise AgentVersionError(
            f"The host profile runs satyrn-agent {reported}, "
            f"and the record names satyrn-agent {SATYRN_AGENT_VERSION}"
        )
    return reported


def require_pi_version(executable: Path) -> str:
    """Require the host Pi executable to report the pinned version.

    The public record names the frozen agent version. A Pi executable that
    reports another version would make that record false, so the caller stops
    before it writes a profile or starts a trial.
    """
    reported = reported_pi_version(executable)
    if reported != PI_AGENT.version:
        raise AgentVersionError(
            f"The host profile runs {PI_AGENT.name} {reported}, "
            f"and the record names {PI_AGENT.name} {PI_AGENT.version}"
        )
    return reported


_SUBSTITUTE_SCRIPT: str = """import hashlib, json, sys
instruction = sys.argv[1]
print(json.dumps({
    "event": "start",
    "agent": "deterministic-substitute",
    "instruction_sha256": hashlib.sha256(instruction.encode()).hexdigest(),
}))
print(json.dumps({
    "event": "end",
    "workspace_available": True,
    "wrote_workspace": False,
}))
"""


COMPLETION_FOLLOWUPS: dict[str, object] = {
    "empty_reply_continues": 3,
    "refused_finish_continues": 1,
    "question_skips": 1,
    "continue_prompt": "Continue.",
    "skip_questions_prompt": (
        "Skip the questions; the task requirements have the decisions. "
        "Continue and complete the task."
    ),
}
"""The fixed completion follow-up caps and prompts recorded in the trial."""


def completion_followups_config() -> dict[str, object]:
    """Return a fresh copy of the fixed completion follow-up configuration."""
    return dict(COMPLETION_FOLLOWUPS)


ACCEPTANCE_VERIFICATION_MAX_ATTEMPTS: int = 2
GOAL_OUTPUT_RETRIES: int = 2
ACCEPTANCE_CHECK_TIMEOUT_SECONDS: int = 60


def acceptance_command_sha256(command: tuple[str, ...]) -> str:
    """Return the stable digest of one declared acceptance command."""
    return hashlib.sha256("\0".join(command).encode()).hexdigest()


def acceptance_verification_config(  # noqa: PLR0913 - mirrors the case acceptance fields.
    *,
    require_verification: bool,
    acceptance_goal: bool,
    acceptance_file: str | None = None,
    acceptance_sha256: str | None = None,
    acceptance_command: tuple[str, ...] = (),
    acceptance_manifest_sha256: str | None = None,
    acceptance_steps: Sequence[tuple[str, str, tuple[str, ...]]] = (),
) -> dict[str, object]:
    """Return the fixed acceptance verification configuration evidence."""
    if acceptance_steps or acceptance_manifest_sha256 is not None:
        if acceptance_manifest_sha256 is None or not acceptance_steps:
            raise ValueError(
                "Acceptance verification requires the ordered manifest and steps"
            )
        return {
            "require_verification": require_verification,
            "acceptance_goal": acceptance_goal,
            "verification_max_attempts": ACCEPTANCE_VERIFICATION_MAX_ATTEMPTS,
            "goal_output_retries": GOAL_OUTPUT_RETRIES,
            "acceptance_manifest_sha256": acceptance_manifest_sha256,
            "acceptance_steps": [
                {
                    "file": file,
                    "sha256": sha256,
                    "command_sha256": acceptance_command_sha256(command),
                }
                for file, sha256, command in acceptance_steps
            ],
            "acceptance_timeout_seconds": ACCEPTANCE_CHECK_TIMEOUT_SECONDS,
        }
    if acceptance_file is None or acceptance_sha256 is None:
        raise ValueError("Acceptance verification requires an acceptance declaration")
    return {
        "require_verification": require_verification,
        "acceptance_goal": acceptance_goal,
        "verification_max_attempts": ACCEPTANCE_VERIFICATION_MAX_ATTEMPTS,
        "goal_output_retries": GOAL_OUTPUT_RETRIES,
        "acceptance_file": acceptance_file,
        "acceptance_sha256": acceptance_sha256,
        "acceptance_command_sha256": acceptance_command_sha256(acceptance_command),
        "acceptance_timeout_seconds": ACCEPTANCE_CHECK_TIMEOUT_SECONDS,
    }


@dataclass(frozen=True)
class AgentInputs:
    """Explicit case inputs and optional Satyrn Agent policy values."""

    extensions: tuple[str, ...] = ()
    skills: tuple[str, ...] = ()
    system_prefix: str | None = None
    tool_allowlist: tuple[str, ...] | None = None
    request_limit: int | None = None
    compaction_keep_recent_tokens: int | None = None
    apply_model_profile: bool = False
    completion_followups: bool = False
    require_verification: bool = False
    acceptance_goal: bool = False
    acceptance_file: str | None = None
    acceptance_sha256: str | None = None
    acceptance_command: tuple[str, ...] = ()
    acceptance_manifest_sha256: str | None = None

    @property
    def declared(self) -> bool:
        """Return whether the trial declared inputs or agent policy values."""
        return bool(
            self.extensions
            or self.skills
            or self.system_prefix is not None
            or self.tool_allowlist is not None
            or self.request_limit is not None
            or self.compaction_keep_recent_tokens is not None
            or self.apply_model_profile
            or self.completion_followups
            or self.require_verification
            or self.acceptance_goal
            or self.acceptance_file is not None
            or self.acceptance_manifest_sha256 is not None
        )


def parse_tool_allowlist(value: str | None) -> tuple[str, ...] | None:
    """Parse one comma-separated tool allowlist and reject empty or repeated names."""
    if value is None:
        return None
    names = tuple(name.strip() for name in value.split(","))
    if any(not name for name in names):
        raise ValueError("--tool-allowlist must name non-empty comma-separated tools")
    if len(set(names)) != len(names):
        raise ValueError("--tool-allowlist must not repeat a tool name")
    return names


def parse_keep_recent_tokens(value: str | None) -> int | None:
    """Parse one positive compaction window and reject other values."""
    if value is None:
        return None
    try:
        tokens = int(value)
    except ValueError as error:
        raise ValueError(
            "--compaction-keep-recent-tokens must be a positive integer"
        ) from error
    if tokens < 1:
        raise ValueError("--compaction-keep-recent-tokens must be a positive integer")
    return tokens


def _explicit_input_arguments(inputs: AgentInputs) -> tuple[str, ...]:
    """Return explicit Pi input flags; discovery and the tool list stay fixed."""
    if inputs.tool_allowlist is not None:
        raise ValueError(
            "Pi keeps its fixed read, bash, edit, and write tool allowlist"
        )
    if inputs.request_limit is not None:
        raise ValueError("Pi does not expose the Satyrn Agent request limit")
    if inputs.compaction_keep_recent_tokens is not None:
        raise ValueError("Pi does not expose the Satyrn Agent compaction window")
    if inputs.apply_model_profile:
        raise ValueError(
            "Pi keeps its fixed model profile settings; --apply-model-profile is supported only with --agent satyrn-agent"
        )
    if inputs.completion_followups:
        raise ValueError(
            "Pi does not support completion follow-ups; --completion-followups is supported only with --agent satyrn-agent"
        )
    if (
        inputs.require_verification
        or inputs.acceptance_goal
        or inputs.acceptance_file is not None
        or inputs.acceptance_manifest_sha256 is not None
    ):
        raise ValueError(
            "Pi does not support acceptance verification; --require-verification and --acceptance-goal are supported only with --agent satyrn-agent"
        )
    flags: list[str] = []
    for extension in inputs.extensions:
        flags.extend(("--extension", extension))
    for skill in inputs.skills:
        flags.extend(("--skill", skill))
    if inputs.system_prefix is not None:
        flags.extend(("--append-system-prompt", inputs.system_prefix))
    return tuple(flags)


def _pi_arguments(
    model: str,
    state_dir: Path | None = None,
    *,
    inputs: AgentInputs = AgentInputs(),
) -> tuple[str, ...]:
    """Return the frozen Pi arguments that name one model.

    A sequence gives one state directory, so Pi uses the named session ``eval``
    in that directory for each prompt. Without a state directory, Pi writes no
    session.
    """
    head: tuple[str, ...] = (
        ("--print", "--mode", "json")
        if state_dir is not None
        else ("--print", "--mode", "json", "--no-session")
    )
    arguments: tuple[str, ...] = (
        *head,
        "--model",
        model,
        "--no-extensions",
        "--no-skills",
        "--no-prompt-templates",
        "--no-themes",
        "--no-context-files",
        "--no-approve",
        "--no-mcp",
        *_explicit_input_arguments(inputs),
        "--tools",
        "read,bash,edit,write",
        "--thinking",
        "off",
    )
    if state_dir is None:
        return arguments
    return (*arguments, "--session-dir", str(state_dir), "--session-id", "eval")


type SequenceCommandFactory = Callable[
    [Path, tuple[str, ...], Path], tuple[tuple[str, ...], ...]
]
"""Build one command for each prompt, or one command for the whole sequence."""

type InputCommandFactory = Callable[[Path, str, AgentInputs], tuple[str, ...]]
"""Build one agent command with declared inputs."""

type InputSequenceCommandFactory = Callable[
    [Path, tuple[str, ...], Path, AgentInputs], tuple[tuple[str, ...], ...]
]
"""Build one prompt-sequence command with declared inputs."""


@dataclass(frozen=True)
class AgentSpec:
    """One frozen agent, its metadata, and its command contract."""

    name: str
    version: str
    model: str
    reasoning: str
    toolchain: str
    timeout_seconds: int
    command_factory: Callable[[Path, str], tuple[str, ...]]
    requires_inference: bool = True
    agent_hardware: bool = False
    sequence_commands: SequenceCommandFactory | None = None
    input_commands: InputCommandFactory | None = None
    input_sequence_commands: InputSequenceCommandFactory | None = None

    def commands_for(
        self,
        executable: Path,
        prompts: tuple[str, ...],
        state_dir: Path,
        *,
        inputs: AgentInputs = AgentInputs(),
    ) -> tuple[tuple[str, ...], ...]:
        """Return the commands for one prompt or one ordered prompt sequence."""
        if not prompts:
            raise ValueError("A trial needs at least one prompt")
        if inputs.declared:
            use_sequence = (
                len(prompts) > 1 or inputs.acceptance_manifest_sha256 is not None
            )
            if not use_sequence:
                if self.input_commands is None:
                    raise ValueError(
                        f"{self.name} does not support extensions or skills"
                    )
                return (self.input_commands(executable, prompts[0], inputs),)
            if self.input_sequence_commands is None:
                raise ValueError(
                    f"{self.name} does not support extensions or skills in sequences"
                )
            return self.input_sequence_commands(executable, prompts, state_dir, inputs)
        if len(prompts) == 1:
            return (self.command_factory(executable, prompts[0]),)
        if self.sequence_commands is None:
            raise ValueError(f"{self.name} does not support prompt sequences")
        return self.sequence_commands(executable, prompts, state_dir)

    def metadata(self) -> dict[str, str]:
        return {
            "name": self.name,
            "version": self.version,
            "model": self.model,
            "reasoning": self.reasoning,
        }

    def digest(
        self,
        *,
        inputs: AgentInputs = AgentInputs(),
        input_digests: Mapping[str, Mapping[str, str]] | None = None,
        extra_arguments: tuple[str, ...] = (),
    ) -> str:
        if inputs.declared:
            if self.input_commands is None:
                raise ValueError(f"{self.name} does not support extensions or skills")
            command = self.input_commands(Path("executable"), "instruction", inputs)
            sequence = (
                None
                if self.input_sequence_commands is None
                else self.input_sequence_commands(
                    Path("executable"),
                    ("first prompt", "second prompt"),
                    Path("state"),
                    inputs,
                )
            )
        else:
            command = self.command_factory(Path("executable"), "instruction")
            sequence = (
                None
                if self.sequence_commands is None
                else self.sequence_commands(
                    Path("executable"),
                    ("first prompt", "second prompt"),
                    Path("state"),
                )
            )
        extensions_digests = (
            input_digests.get("extensions", {}) if input_digests is not None else {}
        )
        skills_digests = (
            input_digests.get("skills", {}) if input_digests is not None else {}
        )
        document: dict[str, object] = {
            "metadata": self.metadata(),
            "command": list(command),
            "extra_arguments": list(extra_arguments),
            "inputs": {
                "extensions": [
                    {"path": path, "sha256": extensions_digests.get(path)}
                    for path in inputs.extensions
                ],
                "skills": [
                    {"path": path, "sha256": skills_digests.get(path)}
                    for path in inputs.skills
                ],
            },
        }
        if sequence is not None:
            document["sequence_commands"] = [list(item) for item in sequence]
        content = json.dumps(document, sort_keys=True).encode()
        return hashlib.sha256(content).hexdigest()


def _unselected_pi_command(_executable: Path, _instruction: str) -> tuple[str, ...]:
    raise ValueError("The Pi agent requires a selected model through agent_for_model")


def _pi_sequence_commands(model: ModelSettings) -> SequenceCommandFactory:
    def commands(
        executable: Path,
        prompts: tuple[str, ...],
        state_dir: Path,
    ) -> tuple[tuple[str, ...], ...]:
        arguments = _pi_arguments(pi_model_id(model), state_dir)
        return tuple((str(executable), *arguments, prompt) for prompt in prompts)

    return commands


def pi_agent_for_model(model: ModelSettings) -> AgentSpec:
    """Return the Pi agent whose metadata, digest, and command name one model."""

    def command(executable: Path, instruction: str) -> tuple[str, ...]:
        return (str(executable), *_pi_arguments(pi_model_id(model)), instruction)

    def input_command(
        executable: Path, instruction: str, inputs: AgentInputs
    ) -> tuple[str, ...]:
        return (
            str(executable),
            *_pi_arguments(pi_model_id(model), inputs=inputs),
            instruction,
        )

    def input_sequence(
        executable: Path,
        prompts: tuple[str, ...],
        state_dir: Path,
        inputs: AgentInputs,
    ) -> tuple[tuple[str, ...], ...]:
        arguments = _pi_arguments(pi_model_id(model), state_dir, inputs=inputs)
        return tuple((str(executable), *arguments, prompt) for prompt in prompts)

    return AgentSpec(
        name=PI_AGENT.name,
        version=PI_AGENT.version,
        model=pi_model_id(model),
        reasoning=PI_AGENT.reasoning,
        toolchain=PI_AGENT.toolchain,
        timeout_seconds=PI_AGENT.timeout_seconds,
        command_factory=command,
        sequence_commands=_pi_sequence_commands(model),
        input_commands=input_command,
        input_sequence_commands=input_sequence,
    )


SATYRN_AGENT_REQUEST_LIMIT: int = 200
"""The satyrn-agent model request limit for one eval trial."""


def _thinking_arguments(thinking: str) -> tuple[str, ...]:
    if thinking == "off":
        return ("--nothink",)
    return ("--think", thinking)


def _satyrn_agent_input_arguments(  # noqa: PLR0912 - one block per explicit policy flag.
    inputs: AgentInputs,
    settings: ModelSettings | None = None,
    *,
    state_dir: Path | None = None,
) -> tuple[str, ...]:
    flags: list[str] = []
    for skill in inputs.skills:
        flags.extend(("--skill", skill))
    for extension in inputs.extensions:
        flags.extend(("--extension", extension))
    if inputs.system_prefix is not None:
        flags.extend(("--system-prefix", inputs.system_prefix))
    if inputs.tool_allowlist is not None:
        flags.extend(("--tool-allowlist", ",".join(inputs.tool_allowlist)))
    if inputs.compaction_keep_recent_tokens is not None:
        flags.extend(
            (
                "--compaction-keep-recent-tokens",
                str(inputs.compaction_keep_recent_tokens),
            )
        )
    if inputs.apply_model_profile and settings is not None:
        flags.extend(
            (
                "--record-model-profile",
                "--tokens",
                str(settings.max_output_tokens),
                "--seed",
                str(settings.seed),
                "--temp",
                str(settings.temperature),
                "--top-p",
                str(settings.top_p),
                "--top-k",
                str(settings.top_k),
            )
        )
    if inputs.completion_followups:
        flags.append("--completion-followups")
    if inputs.acceptance_file is not None:
        flags.extend(("--acceptance-file", inputs.acceptance_file))
    if inputs.acceptance_sha256 is not None:
        flags.extend(("--acceptance-sha256", inputs.acceptance_sha256))
    for token in inputs.acceptance_command:
        flags.append(f"--acceptance-command={token}")
    if inputs.require_verification:
        flags.append("--require-verification")
    if inputs.acceptance_goal:
        flags.append("--acceptance-goal")
    if inputs.acceptance_manifest_sha256 is not None:
        manifest = (
            Path("state") if state_dir is None else state_dir
        ) / MANIFEST_FILENAME
        flags.extend(
            (
                "--acceptance-manifest",
                str(manifest),
                "--acceptance-manifest-sha256",
                inputs.acceptance_manifest_sha256,
            )
        )
    return tuple(flags)


def _satyrn_agent_command(
    executable: Path,
    instruction: str,
    *,
    thinking: str = "off",
    frontend: str = "stock",
    request_limit: int = SATYRN_AGENT_REQUEST_LIMIT,
) -> tuple[str, ...]:
    pax_arguments = ("--ui", "pax") if frontend == "pax" else ()
    return (
        str(executable),
        *pax_arguments,
        "--non-interactive",
        "--prompt",
        instruction,
        *_thinking_arguments(thinking),
        "--request-limit",
        str(request_limit),
        "--no-context-files",
        "--no-skills",
    )


def _satyrn_agent_input_command(
    executable: Path,
    instruction: str,
    inputs: AgentInputs,
    settings: ModelSettings | None = None,
    *,
    frontend: str = "stock",
) -> tuple[str, ...]:
    thinking = (
        settings.thinking
        if inputs.apply_model_profile and settings is not None
        else "off"
    )
    request_limit = (
        inputs.request_limit
        if inputs.request_limit is not None
        else SATYRN_AGENT_REQUEST_LIMIT
    )
    return (
        *_satyrn_agent_command(
            executable,
            instruction,
            thinking=thinking,
            frontend=frontend,
            request_limit=request_limit,
        ),
        *_satyrn_agent_input_arguments(inputs, settings),
    )


def _satyrn_agent_pax_command(executable: Path, instruction: str) -> tuple[str, ...]:
    return _satyrn_agent_command(executable, instruction, frontend="pax")


def _satyrn_agent_pax_input_command(
    executable: Path,
    instruction: str,
    inputs: AgentInputs,
) -> tuple[str, ...]:
    return _satyrn_agent_input_command(executable, instruction, inputs, frontend="pax")


def _satyrn_agent_sequence_commands(  # noqa: PLR0913 - mirrors the sequence command builder.
    executable: Path,
    prompts: tuple[str, ...],
    state_dir: Path,
    *,
    thinking: str = "off",
    frontend: str = "stock",
    request_limit: int = SATYRN_AGENT_REQUEST_LIMIT,
) -> tuple[tuple[str, ...], ...]:
    del prompts
    sequence_file = state_dir / "prompts.json"
    pax_arguments = ("--ui", "pax") if frontend == "pax" else ()
    return (
        (
            str(executable),
            *pax_arguments,
            "--non-interactive",
            "--prompt-sequence-file",
            str(sequence_file),
            *_thinking_arguments(thinking),
            "--request-limit",
            str(request_limit),
            "--no-context-files",
            "--no-skills",
        ),
    )


def _satyrn_agent_input_sequence_commands(  # noqa: PLR0913 - mirrors the sequence command builder.
    executable: Path,
    prompts: tuple[str, ...],
    state_dir: Path,
    inputs: AgentInputs,
    settings: ModelSettings | None = None,
    *,
    frontend: str = "stock",
) -> tuple[tuple[str, ...], ...]:
    thinking = (
        settings.thinking
        if inputs.apply_model_profile and settings is not None
        else "off"
    )
    request_limit = (
        inputs.request_limit
        if inputs.request_limit is not None
        else SATYRN_AGENT_REQUEST_LIMIT
    )
    command = _satyrn_agent_sequence_commands(
        executable,
        prompts,
        state_dir,
        thinking=thinking,
        frontend=frontend,
        request_limit=request_limit,
    )[0]
    return (
        (
            *command,
            *_satyrn_agent_input_arguments(inputs, settings, state_dir=state_dir),
        ),
    )


def _satyrn_agent_pax_sequence_commands(
    executable: Path,
    prompts: tuple[str, ...],
    state_dir: Path,
) -> tuple[tuple[str, ...], ...]:
    return _satyrn_agent_sequence_commands(
        executable, prompts, state_dir, frontend="pax"
    )


def _satyrn_agent_pax_input_sequence_commands(
    executable: Path,
    prompts: tuple[str, ...],
    state_dir: Path,
    inputs: AgentInputs,
) -> tuple[tuple[str, ...], ...]:
    return _satyrn_agent_input_sequence_commands(
        executable, prompts, state_dir, inputs, frontend="pax"
    )


def _substitute_command(executable: Path, instruction: str) -> tuple[str, ...]:
    return (str(executable), "-c", _SUBSTITUTE_SCRIPT, instruction)


def _substitute_sequence_commands(
    executable: Path,
    prompts: tuple[str, ...],
    state_dir: Path,
) -> tuple[tuple[str, ...], ...]:
    del state_dir
    return tuple(_substitute_command(executable, prompt) for prompt in prompts)


PI_AGENT: AgentSpec = AgentSpec(
    name="pi",
    version=pinned_string(pinned_block("pi"), "version"),
    model="",
    reasoning="off",
    toolchain="pi",
    timeout_seconds=600,
    command_factory=_unselected_pi_command,
)

SATYRN_AGENT_VERSION: str = pinned_string(pinned_block("satyrn-agent"), "version")

SATYRN_AGENT: AgentSpec = AgentSpec(
    name="satyrn-agent",
    version=SATYRN_AGENT_VERSION,
    model="",
    reasoning="off",
    toolchain="satyrn-agent",
    timeout_seconds=1200,
    command_factory=_satyrn_agent_command,
    requires_inference=False,
    agent_hardware=True,
    sequence_commands=_satyrn_agent_sequence_commands,
    input_commands=_satyrn_agent_input_command,
    input_sequence_commands=_satyrn_agent_input_sequence_commands,
)

SATYRN_AGENT_PAX: AgentSpec = AgentSpec(
    name="satyrn-agent-pax",
    version=SATYRN_AGENT_VERSION,
    model="",
    reasoning="off",
    toolchain="satyrn-agent",
    timeout_seconds=1200,
    command_factory=_satyrn_agent_pax_command,
    requires_inference=False,
    agent_hardware=True,
    sequence_commands=_satyrn_agent_pax_sequence_commands,
    input_commands=_satyrn_agent_pax_input_command,
    input_sequence_commands=_satyrn_agent_pax_input_sequence_commands,
)
"""The spike agent. It owns its model process and needs no harness server.

The agent phase owns the GPU grants instead of the inference phase.
"""

SUBSTITUTE_AGENT: AgentSpec = AgentSpec(
    name="deterministic-substitute",
    version="1",
    model="none",
    reasoning="off",
    toolchain="python",
    timeout_seconds=60,
    command_factory=_substitute_command,
    requires_inference=False,
    sequence_commands=_substitute_sequence_commands,
)


AGENTS: dict[str, AgentSpec] = {
    "pi": PI_AGENT,
    "satyrn-agent": SATYRN_AGENT,
    "satyrn-agent-pax": SATYRN_AGENT_PAX,
    "deterministic-substitute": SUBSTITUTE_AGENT,
}


def satyrn_agent_for_model(
    model: ModelSettings, agent: AgentSpec = SATYRN_AGENT
) -> AgentSpec:
    """Return the satyrn-agent frontend spec with the selected model id."""
    frontend = "pax" if agent.name == SATYRN_AGENT_PAX.name else "stock"

    def command(executable: Path, instruction: str) -> tuple[str, ...]:
        return _satyrn_agent_command(executable, instruction, frontend=frontend)

    def sequence_command(
        executable: Path,
        prompts: tuple[str, ...],
        state_dir: Path,
    ) -> tuple[tuple[str, ...], ...]:
        return _satyrn_agent_sequence_commands(
            executable, prompts, state_dir, frontend=frontend
        )

    def input_command(
        executable: Path, instruction: str, inputs: AgentInputs
    ) -> tuple[str, ...]:
        return _satyrn_agent_input_command(
            executable, instruction, inputs, model, frontend=frontend
        )

    def input_sequence(
        executable: Path,
        prompts: tuple[str, ...],
        state_dir: Path,
        inputs: AgentInputs,
    ) -> tuple[tuple[str, ...], ...]:
        return _satyrn_agent_input_sequence_commands(
            executable, prompts, state_dir, inputs, model, frontend=frontend
        )

    return AgentSpec(
        name=agent.name,
        version=agent.version,
        model=pi_model_id(model),
        reasoning=agent.reasoning,
        toolchain=agent.toolchain,
        timeout_seconds=agent.timeout_seconds,
        command_factory=command,
        requires_inference=agent.requires_inference,
        agent_hardware=agent.agent_hardware,
        sequence_commands=sequence_command,
        input_commands=input_command,
        input_sequence_commands=input_sequence,
    )


def agent_for_model(model: ModelSettings, agent: AgentSpec = PI_AGENT) -> AgentSpec:
    """Return an agent for the selected model, and keep another agent as supplied."""
    if agent.toolchain == PI_AGENT.toolchain:
        return pi_agent_for_model(model)
    if agent.toolchain == SATYRN_AGENT.toolchain:
        return satyrn_agent_for_model(model, agent)
    return agent


def select_agent(name: str) -> AgentSpec:
    try:
        return AGENTS[name]
    except KeyError as error:
        raise ValueError(f"Unknown agent: {name}") from error
