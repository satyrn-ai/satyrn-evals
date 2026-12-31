"""The one command line: qualify a case without a model, or run its trials.

The run command writes one public record for each trial. It exits 0 only when
every trial is mechanically valid.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import sys
from pathlib import Path
from typing import TYPE_CHECKING, cast

from satyrn_evals.cases.fixture import ProofFault, prove
from satyrn_evals.cases.loader import load_case
from satyrn_evals.cases.registry import Registry
from satyrn_evals.runtime.attempt import preflight_identity
from satyrn_evals.runtime.config import EngineConfig
from satyrn_evals.runtime.engine import evaluate
from satyrn_evals.runtime.evidence import (
    index_evidence,
    manifest_text,
    write_evidence_index,
)
from satyrn_evals.runtime.pi_session import PiSessionError, convert_pi_session
from satyrn_evals.runtime.report import build_report
from satyrn_evals.sandbox.agent import (
    SATYRN_AGENT_PAX,
    parse_keep_recent_tokens,
    parse_tool_allowlist,
    select_agent,
)
from satyrn_evals.sandbox.contract import load_host_profile
from satyrn_evals.sandbox.gpu import available_nvidia_devices, select_nvidia_device
from satyrn_evals.sandbox.host_profile import (
    FRAGMENT_ENV,
    write_generated_host_profile,
)
from satyrn_evals.sandbox.inference_check import (
    check_inference as run_inference_check,
)
from satyrn_evals.sandbox.model_profile import (
    THINKING_LEVELS,
    load_model_profile,
    write_generated_model_profile,
)
from satyrn_evals.sandbox.provider import create_provider

if TYPE_CHECKING:
    from collections.abc import Callable, Sequence

    from satyrn_evals.cases.model import CaseId
    from satyrn_evals.sandbox.contract import ProviderName

PROVIDER: ProviderName = "nono"
"""The one provider that this command line builds."""

DEFAULT_RUN_ROOT: Path = Path("runs")
"""The run root below the current directory when the caller omits one."""

RECORD_FILE: str = "result.json"
"""The public record file name below one trial artifact directory."""


def _add_run_arguments(run: argparse.ArgumentParser) -> None:
    run.add_argument("--case", required=True, help="The approved case id.")
    run.add_argument(
        "--provider",
        required=True,
        choices=(PROVIDER,),
        help="The sandbox provider.",
    )
    run.add_argument(
        "--host-profile", required=True, type=Path, help="The host profile path."
    )
    run.add_argument(
        "--model-profile",
        required=True,
        type=Path,
        help="The schema version 1 model profile path.",
    )
    run.add_argument(
        "--run-root",
        type=Path,
        default=DEFAULT_RUN_ROOT,
        help="The directory that holds workspaces and records (default: runs/).",
    )
    run.add_argument(
        "--runs",
        type=_positive_int,
        default=1,
        help="The number of independent trials (default: 1).",
    )
    run.add_argument(
        "--agent",
        choices=("pi", "satyrn-agent", SATYRN_AGENT_PAX.name),
        default="pi",
        help="The coding agent to run (default: pi).",
    )
    run.add_argument(
        "--gpu-device",
        type=_non_negative_int,
        help="The Linux NVIDIA GPU device index to grant; default selects the only device or prompts on a terminal.",
    )
    run.add_argument(
        "--arm",
        help="The experiment arm label to record with the trial.",
    )
    run.add_argument(
        "--tool-allowlist",
        help="Expose only these comma-separated Satyrn Agent tools; default keeps the profile tool set.",
    )
    run.add_argument(
        "--request-limit",
        type=_positive_int,
        help="Override the Satyrn Agent model request limit; default is 200.",
    )
    run.add_argument(
        "--prompt-limit",
        type=_positive_int,
        help="Run only the first N prompts of a prompt-sequence case; default uses all prompts.",
    )
    run.add_argument(
        "--timeout-seconds",
        type=_positive_int,
        help="Override the agent command timeout for this trial; default uses the agent timeout.",
    )
    run.add_argument(
        "--compaction-keep-recent-tokens",
        help="Retain this many recent tokens after Satyrn Agent automatic compaction; default uses the ds4-py tail budget.",
    )
    run.add_argument(
        "--apply-model-profile",
        action="store_true",
        help="Apply the model profile output limit, seed, sampling, and thinking level to Satyrn Agent; default keeps its existing settings.",
    )
    run.add_argument(
        "--completion-followups",
        action="store_true",
        help="Run the fixed capped completion follow-up rule in Satyrn Agent; default off.",
    )
    run.add_argument(
        "--require-verification",
        action="store_true",
        help="Run Harness RequireVerification in Satyrn Agent; default off.",
    )
    run.add_argument(
        "--acceptance-goal",
        action="store_true",
        help="Run Harness Goal against the case acceptance check; default off.",
    )


def _add_preflight_arguments(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--case", required=True, help="The approved case id.")
    parser.add_argument(
        "--model-profile",
        required=True,
        type=Path,
        help="The schema version 1 model profile path.",
    )
    parser.add_argument(
        "--agent",
        choices=("pi", "satyrn-agent", SATYRN_AGENT_PAX.name),
        default="pi",
        help="The coding agent to run (default: pi).",
    )
    parser.add_argument("--arm", help="The experiment arm label to describe.")
    parser.add_argument(
        "--tool-allowlist", help="Expose only these comma-separated Satyrn Agent tools."
    )
    parser.add_argument(
        "--compaction-keep-recent-tokens",
        help="Retain this many recent tokens after Satyrn Agent compaction.",
    )
    parser.add_argument(
        "--apply-model-profile",
        action="store_true",
        help="Apply the model profile to Satyrn Agent.",
    )
    parser.add_argument(
        "--completion-followups",
        action="store_true",
        help="Enable Satyrn Agent completion follow-ups.",
    )
    parser.add_argument(
        "--require-verification",
        action="store_true",
        help="Enable Harness RequireVerification.",
    )
    parser.add_argument(
        "--acceptance-goal", action="store_true", help="Enable Harness Goal."
    )


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="satyrn-evals",
        description="Qualify a case, or run one or more trials.",
    )
    commands = parser.add_subparsers(dest="command", required=True)
    qualify = commands.add_parser(
        "qualify",
        help="Prove the grader with the case baselines, without a model.",
    )
    qualify.add_argument("--case", required=True, help="The approved case id.")
    qualify.add_argument(
        "--host-profile", required=True, type=Path, help="The host profile path."
    )
    check_inference = commands.add_parser(
        "check-inference",
        help="Start the selected inference server and model, then stop them.",
    )
    check_inference.add_argument(
        "--host-profile", required=True, type=Path, help="The host profile path."
    )
    check_inference.add_argument(
        "--model-profile",
        required=True,
        type=Path,
        help="The schema version 1 model profile path.",
    )
    host_profile = commands.add_parser(
        "host-profile",
        help="Write a schema version 3 host profile from the devenv fragment.",
    )
    host_profile.add_argument(
        "--output", required=True, type=Path, help="The host profile output path."
    )
    host_profile.add_argument(
        "--inference-executable",
        type=Path,
        help="Override the fragment inference server with a pinned executable.",
    )
    model_profile = commands.add_parser(
        "model-profile",
        help="Write a schema version 1 model profile from local weights.",
    )
    model_profile.add_argument(
        "--model-path",
        required=True,
        type=Path,
        help="The absolute path of the model weights.",
    )
    model_profile.add_argument("--model-id", required=True, help="The served model id.")
    model_profile.add_argument("--model-sha256", help="The expected weights digest.")
    model_profile.add_argument(
        "--context-window",
        required=True,
        type=int,
        help="The served context window.",
    )
    model_profile.add_argument(
        "--max-output-tokens",
        type=int,
        default=4096,
        help="The default output limit (default: 4096).",
    )
    model_profile.add_argument(
        "--seed", type=int, default=1, help="The sampling seed (default: 1)."
    )
    model_profile.add_argument(
        "--temperature",
        type=float,
        default=0.0,
        help="The temperature (default: 0).",
    )
    model_profile.add_argument(
        "--top-p", type=float, default=1.0, help="The top-p value (default: 1)."
    )
    model_profile.add_argument(
        "--top-k", type=int, default=0, help="The top-k value (default: 0)."
    )
    model_profile.add_argument(
        "--thinking",
        choices=THINKING_LEVELS,
        default="off",
        help="The thinking level (default: off).",
    )
    model_profile.add_argument(
        "--output", required=True, type=Path, help="The model profile output path."
    )
    pi_session = commands.add_parser(
        "pi-session",
        help="Convert one Pi JSONL session into a sanitized recorded-session input.",
    )
    pi_session.add_argument(
        "--session", required=True, type=Path, help="The Pi JSONL session file."
    )
    pi_session.add_argument(
        "--fixture",
        required=True,
        type=Path,
        help="The starting fixture file or directory.",
    )
    pi_session.add_argument(
        "--provenance",
        required=True,
        type=Path,
        help="The provenance JSON file with the redaction patterns.",
    )
    pi_session.add_argument(
        "--output",
        required=True,
        type=Path,
        help="The output directory for the sanitized recorded-session input.",
    )
    evidence = commands.add_parser(
        "evidence-index",
        help="Write a hash manifest for local raw evidence below a root.",
    )
    evidence.add_argument(
        "--root", required=True, type=Path, help="The local raw evidence root."
    )
    evidence.add_argument(
        "--output", type=Path, help="Write the manifest to this file."
    )
    report = commands.add_parser(
        "report",
        help="Compare trial records below a run root into a decision report.",
    )
    report.add_argument(
        "--run-root",
        type=Path,
        default=DEFAULT_RUN_ROOT,
        help="The run root that holds records (default: runs/).",
    )
    list_cases = commands.add_parser(
        "list-cases",
        help="List the approved cases, optionally for one suite.",
    )
    list_cases.add_argument("--suite", help="Only list the cases in this suite.")
    run = commands.add_parser(
        "run",
        help="Run one or more trials and write one public record for each trial.",
        description=(
            "Run one or more independent trials. Write one public record for "
            "each trial and print each record path as one JSON line. Exit 0 "
            "only when every trial is mechanically valid; exit 1 reports a "
            "mechanical fault."
        ),
    )
    _add_run_arguments(run)
    preflight = commands.add_parser(
        "preflight-identity",
        help="Print the expected configuration identity for one trial before it starts.",
    )
    _add_preflight_arguments(preflight)
    return parser


def _values(
    parser: argparse.ArgumentParser, argv: Sequence[str] | None
) -> dict[str, object]:
    namespace = parser.parse_args(argv)
    return cast("dict[str, object]", vars(namespace))


def _text(values: dict[str, object], key: str) -> str:
    value = values.get(key)
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value


def _path(values: dict[str, object], key: str) -> Path:
    value = values.get(key)
    if isinstance(value, Path):
        return value
    if isinstance(value, str) and value:
        return Path(value)
    raise TypeError(f"{key} must be a path")


def _positive_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a positive integer") from error
    if parsed < 1:
        raise argparse.ArgumentTypeError("must be a positive integer")
    return parsed


def _non_negative_int(value: str) -> int:
    try:
        parsed = int(value)
    except ValueError as error:
        raise argparse.ArgumentTypeError("must be a non-negative integer") from error
    if parsed < 0:
        raise argparse.ArgumentTypeError("must be a non-negative integer")
    return parsed


def _int(values: dict[str, object], key: str) -> int:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer")
    return value


def _optional_int(values: dict[str, object], key: str) -> int | None:
    value = values.get(key)
    if value is None:
        return None
    if isinstance(value, bool) or not isinstance(value, int):
        raise TypeError(f"{key} must be an integer")
    return value


def _validation_overrides(
    values: dict[str, object], *, satyrn_agent: bool
) -> tuple[int | None, int | None, int | None]:
    request_limit = _optional_int(values, "request_limit")
    if request_limit is not None and not satyrn_agent:
        raise ValueError("--request-limit is supported only with --agent satyrn-agent")
    return (
        request_limit,
        _optional_int(values, "prompt_limit"),
        _optional_int(values, "timeout_seconds"),
    )


def _case_id(values: dict[str, object]) -> CaseId:
    return _text(values, "case")


def _provider(values: dict[str, object]) -> ProviderName:
    name = _text(values, "provider")
    if name != PROVIDER:
        raise ValueError(f"Unsupported sandbox provider: {name}")
    return PROVIDER


def _print_json(value: dict[str, object]) -> None:
    print(json.dumps(value, sort_keys=True))


def _qualify(values: dict[str, object]) -> int:
    case_id = _case_id(values)
    host = load_host_profile(_path(values, "host_profile"))
    registry = Registry.load(Path.cwd())
    case = load_case(registry.entry(case_id), Path.cwd())
    provider = create_provider(PROVIDER, host)
    try:
        result = prove(case, provider)
    except ProofFault as error:
        _print_json(
            {
                "case": case_id,
                "passed": False,
                "fault": {"stage": error.stage, "message": str(error)},
            }
        )
        return 1
    _print_json({"case": case_id, "passed": result.passed})
    return 0 if result.passed else 1


def _check_inference(values: dict[str, object]) -> int:
    host = load_host_profile(_path(values, "host_profile"))
    model = load_model_profile(_path(values, "model_profile"))
    result = asyncio.run(run_inference_check(PROVIDER, host, model))
    _print_json({"model": result.model, "passed": True})
    return 0


def _host_profile(values: dict[str, object]) -> int:
    fragment_value = os.environ.get(FRAGMENT_ENV)
    if fragment_value is None or not fragment_value:
        raise ValueError(f"{FRAGMENT_ENV} must name the devenv toolchain fragment")
    fragment_path = Path(fragment_value)
    if not fragment_path.is_absolute():
        raise ValueError(f"{FRAGMENT_ENV} must be an absolute path: {fragment_path}")
    output = _path(values, "output").resolve()
    inference_value = values.get("inference_executable")
    inference_executable = (
        _path(values, "inference_executable").resolve()
        if inference_value is not None
        else None
    )
    written = write_generated_host_profile(
        fragment_path, output, inference_executable=inference_executable
    )
    _print_json({"host_profile": str(written)})
    return 0


def _optional_text(values: dict[str, object], key: str) -> str | None:
    value = values.get(key)
    if value is None:
        return None
    if not isinstance(value, str):
        raise TypeError(f"{key} must be a string")
    return value


def _float(values: dict[str, object], key: str) -> float:
    value = values.get(key)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise TypeError(f"{key} must be a number")
    return float(value)


def _model_profile(values: dict[str, object]) -> int:
    model_path = _path(values, "model_path")
    output = _path(values, "output").resolve()
    written = write_generated_model_profile(
        model_path,
        output,
        model_id=_text(values, "model_id"),
        context_window=_int(values, "context_window"),
        max_output_tokens=_int(values, "max_output_tokens"),
        seed=_int(values, "seed"),
        temperature=_float(values, "temperature"),
        top_p=_float(values, "top_p"),
        top_k=_int(values, "top_k"),
        thinking=_text(values, "thinking"),
        expected_sha256=_optional_text(values, "model_sha256"),
    )
    _print_json({"model_profile": str(written.resolve())})
    return 0


def _evidence_index(values: dict[str, object]) -> int:
    root = _path(values, "root")
    output_value = values.get("output")
    if output_value is None:
        print(manifest_text(index_evidence(root)), end="")
        return 0
    output = _path(values, "output")
    files = write_evidence_index(root, output)
    _print_json({"evidence_index": str(output.resolve()), "files": files})
    return 0


def _report(values: dict[str, object]) -> int:
    report = build_report(_path(values, "run_root"))
    print(json.dumps(report.model_dump(mode="json"), sort_keys=True))
    return 0


def _list_cases(values: dict[str, object]) -> int:
    registry = Registry.load(Path.cwd())
    suite = values.get("suite")
    if suite is None:
        _print_json({"cases": [entry.id for entry in registry.entries]})
        return 0
    suite_name = _text(values, "suite")
    entries = registry.suite(suite_name)
    _print_json({"suite": suite_name, "cases": [entry.id for entry in entries]})
    return 0


def _pi_session(values: dict[str, object]) -> int:
    destination = _path(values, "output").resolve()
    try:
        convert_pi_session(
            _path(values, "session"),
            _path(values, "fixture"),
            _path(values, "provenance"),
            destination,
        )
    except PiSessionError as error:
        print(f"satyrn-evals: {error}", file=sys.stderr)
        return 1
    _print_json({"recorded_session": str(destination)})
    return 0


def _selected_gpu_device(values: dict[str, object]) -> str | None:
    gpu_device_index = values.get("gpu_device")
    if gpu_device_index is not None and not isinstance(gpu_device_index, int):
        raise TypeError("gpu_device must be an integer")
    if platform.system() != "Linux":
        return None
    return select_nvidia_device(
        gpu_device_index,
        available_nvidia_devices(),
        stdin=sys.stdin,
    )


def _run(values: dict[str, object]) -> int:
    case_id = _case_id(values)
    provider = _provider(values)
    host = load_host_profile(_path(values, "host_profile"))
    run_root = _path(values, "run_root").resolve()
    runs = _int(values, "runs")
    model = load_model_profile(_path(values, "model_profile"))
    gpu_device = _selected_gpu_device(values)
    agent = select_agent(_text(values, "agent"))
    arm = _optional_text(values, "arm")
    if arm is not None and not arm.strip():
        raise ValueError("--arm must not be empty")
    tool_allowlist = parse_tool_allowlist(_optional_text(values, "tool_allowlist"))
    if tool_allowlist is not None and agent.toolchain != "satyrn-agent":
        raise ValueError("--tool-allowlist is supported only with --agent satyrn-agent")
    request_limit, prompt_limit, timeout_seconds = _validation_overrides(
        values, satyrn_agent=agent.toolchain == "satyrn-agent"
    )
    keep_recent_tokens = parse_keep_recent_tokens(
        _optional_text(values, "compaction_keep_recent_tokens")
    )
    if keep_recent_tokens is not None and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--compaction-keep-recent-tokens is supported only with --agent satyrn-agent"
        )
    if (
        keep_recent_tokens is not None
        and keep_recent_tokens >= model.settings.context_window
    ):
        raise ValueError(
            "--compaction-keep-recent-tokens must be smaller than the model context window"
        )
    apply_model_profile = bool(values.get("apply_model_profile"))
    if apply_model_profile and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--apply-model-profile is supported only with --agent satyrn-agent"
        )
    completion_followups = bool(values.get("completion_followups"))
    if completion_followups and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--completion-followups is supported only with --agent satyrn-agent"
        )
    if completion_followups and agent.name == SATYRN_AGENT_PAX.name:
        raise ValueError(
            "--completion-followups is not supported with --agent satyrn-agent-pax"
        )
    require_verification = bool(values.get("require_verification"))
    if require_verification and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--require-verification is supported only with --agent satyrn-agent"
        )
    acceptance_goal = bool(values.get("acceptance_goal"))
    if acceptance_goal and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--acceptance-goal is supported only with --agent satyrn-agent"
        )
    if require_verification or acceptance_goal:
        registry = Registry.load(Path.cwd())
        chosen = load_case(registry.entry(case_id), Path.cwd())
        if chosen.acceptance_file is None and not chosen.acceptance_steps:
            raise ValueError(
                "--require-verification and --acceptance-goal require a case with an acceptance declaration"
            )
    records = evaluate(
        [case_id],
        run_root,
        host,
        provider,
        runs=runs,
        model=model,
        agent=agent,
        arm=arm,
        tool_allowlist=tool_allowlist,
        request_limit=request_limit,
        prompt_limit=prompt_limit,
        timeout_seconds=timeout_seconds,
        compaction_keep_recent_tokens=keep_recent_tokens,
        apply_model_profile=apply_model_profile,
        completion_followups=completion_followups,
        require_verification=require_verification,
        acceptance_goal=acceptance_goal,
        gpu_device=gpu_device,
    )
    for record in records:
        record_path = run_root / record.artifacts.root / RECORD_FILE
        print(json.dumps(str(record_path)))
    return 0 if all(record.mechanical_status == "valid" for record in records) else 1


def _preflight_identity(values: dict[str, object]) -> int:
    case_id = _case_id(values)
    model = load_model_profile(_path(values, "model_profile"))
    agent = select_agent(_text(values, "agent"))
    arm = _optional_text(values, "arm")
    if arm is not None and not arm.strip():
        raise ValueError("--arm must not be empty")
    tool_allowlist = parse_tool_allowlist(_optional_text(values, "tool_allowlist"))
    if tool_allowlist is not None and agent.toolchain != "satyrn-agent":
        raise ValueError("--tool-allowlist is supported only with --agent satyrn-agent")
    keep_recent_tokens = parse_keep_recent_tokens(
        _optional_text(values, "compaction_keep_recent_tokens")
    )
    if keep_recent_tokens is not None and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--compaction-keep-recent-tokens is supported only with --agent satyrn-agent"
        )
    if (
        keep_recent_tokens is not None
        and keep_recent_tokens >= model.settings.context_window
    ):
        raise ValueError(
            "--compaction-keep-recent-tokens must be smaller than the model context window"
        )
    apply_model_profile = bool(values.get("apply_model_profile"))
    if apply_model_profile and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--apply-model-profile is supported only with --agent satyrn-agent"
        )
    completion_followups = bool(values.get("completion_followups"))
    if completion_followups and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--completion-followups is supported only with --agent satyrn-agent"
        )
    if completion_followups and agent.name == SATYRN_AGENT_PAX.name:
        raise ValueError(
            "--completion-followups is not supported with --agent satyrn-agent-pax"
        )
    require_verification = bool(values.get("require_verification"))
    acceptance_goal = bool(values.get("acceptance_goal"))
    if (require_verification or acceptance_goal) and agent.toolchain != "satyrn-agent":
        raise ValueError(
            "--require-verification and --acceptance-goal are supported only with --agent satyrn-agent"
        )
    registry = Registry.load(Path.cwd())
    case = load_case(registry.entry(case_id), Path.cwd())
    if (
        (require_verification or acceptance_goal)
        and case.acceptance_file is None
        and not case.acceptance_steps
    ):
        raise ValueError(
            "--require-verification and --acceptance-goal require a case with an acceptance declaration"
        )
    config = EngineConfig(
        sandbox_provider=PROVIDER,
        host_profile_path=Path("preflight-identity-unused.json"),
        run_root=Path("preflight-identity-unused"),
        model_profile=model,
        agent=agent,
        arm=arm,
        tool_allowlist=tool_allowlist,
        compaction_keep_recent_tokens=keep_recent_tokens,
        apply_model_profile=apply_model_profile,
        completion_followups=completion_followups,
        require_verification=require_verification,
        acceptance_goal=acceptance_goal,
    )
    _print_json(preflight_identity(case, config, agent))
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    """Run one subcommand and return its process exit code."""
    values = _values(_parser(), argv)
    handlers: dict[str, Callable[[dict[str, object]], int]] = {
        "qualify": _qualify,
        "check-inference": _check_inference,
        "host-profile": _host_profile,
        "model-profile": _model_profile,
        "pi-session": _pi_session,
        "list-cases": _list_cases,
        "report": _report,
        "evidence-index": _evidence_index,
        "preflight-identity": _preflight_identity,
        "run": _run,
    }
    try:
        handler = handlers.get(_text(values, "command"), _run)
        return handler(values)
    except Exception as error:  # noqa: BLE001 - the process boundary reports any fault
        print(f"satyrn-evals: {error}", file=sys.stderr)
        return 1
