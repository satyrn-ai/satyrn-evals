"""Hold the explicit engine and sandbox configuration of one command."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from satyrn_evals.sandbox.agent import PI_AGENT

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.sandbox.agent import AgentSpec
    from satyrn_evals.sandbox.contract import ProviderName


@dataclass(frozen=True)
class EngineConfig:
    """The provider, the host profile, and the one run root of a command."""

    sandbox_provider: ProviderName
    host_profile_path: Path
    run_root: Path
    agent: AgentSpec = PI_AGENT
