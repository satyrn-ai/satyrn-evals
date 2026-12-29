"""Common interface implemented by each sandbox provider."""

from __future__ import annotations

from typing import TYPE_CHECKING, Protocol

if TYPE_CHECKING:
    from pathlib import Path

    from satyrn_evals.sandbox.contract import HostProfile, ProviderName
    from satyrn_evals.sandbox.process import ProcessRunner
    from satyrn_evals.sandbox.profile import PreflightResult, ProfileRequest


class SandboxProvider(Protocol):
    """Provider-specific preflight, profiles, and process execution."""

    def preflight(self, trial_root: Path) -> PreflightResult:
        """Qualify the selected provider on this host for one trial root."""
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
    if name == "nono":
        # The adapter loads the Nono SDK, so it loads only when selected.
        from satyrn_evals.nono.provider import NonoProvider  # noqa: PLC0415

        return NonoProvider(host)
    raise ValueError(f"Unsupported sandbox provider: {name}")
