"""Common interface implemented by each sandbox provider."""

from __future__ import annotations

from pathlib import Path
from typing import Protocol

from satyrn_sandbox.contract import HostProfile, ProviderName
from satyrn_sandbox.process import ProcessRunner
from satyrn_sandbox.profile import PreflightResult, ProfileRequest


class SandboxProvider(Protocol):
    """Provider-specific preflight, profiles, and process execution."""

    def preflight(self) -> PreflightResult:
        """Qualify the selected provider on this host."""
        ...

    def write_profile(self, request: ProfileRequest, destination: Path) -> str:
        """Write a trusted phase profile and return its digest."""
        ...

    def create_runner(self) -> ProcessRunner:
        """Create a runner for this provider."""
        ...

    def package_revision(self) -> str:
        """Return the selected provider package revision."""
        ...


def create_provider(name: ProviderName, host: HostProfile) -> SandboxProvider:
    """Create the explicitly selected provider without a default."""
    if name == "fence":
        from satyrn_fence.provider import FenceProvider

        return FenceProvider(host)
    if name == "nono":
        from satyrn_nono.provider import NonoProvider

        return NonoProvider(host)
    raise ValueError(f"Unsupported sandbox provider: {name}")
