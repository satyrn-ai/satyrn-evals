"""Hold the explicit engine and sandbox configuration of one command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from satyrn_evals.sandbox.agent import PI_AGENT

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.sandbox.agent import AgentSpec
    from satyrn_evals.sandbox.contract import ProviderName
    from satyrn_evals.sandbox.model_profile import ModelProfile


@dataclass(frozen=True)
class EngineConfig:
    """The provider, the host profile, the model, and the run root of a command."""

    sandbox_provider: ProviderName
    host_profile_path: Path
    run_root: Path
    model_profile: ModelProfile
    agent: AgentSpec = PI_AGENT
    arm: str | None = None
    tool_allowlist: tuple[str, ...] | None = None
    request_limit: int | None = None
    prompt_limit: int | None = None
    timeout_seconds: int | None = None
    compaction_keep_recent_tokens: int | None = None
    apply_model_profile: bool = False
    completion_followups: bool = False
    require_verification: bool = False
    acceptance_goal: bool = False
    gpu_device: str | None = None
